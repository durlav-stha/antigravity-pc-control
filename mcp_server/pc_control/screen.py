"""Multi-monitor & per-window screenshot capture with DPI coordinate metadata and numbered UI overlays."""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

import mss
from PIL import Image, ImageDraw, ImageFont

from pc_control.dpi import (
    get_dpi_method,
    get_system_dpi,
    get_virtual_screen_bounds,
    list_monitors,
)
from pc_control.uia import inspect_window_ui
from pc_control.windows import get_active_window_info, resolve_target_window

_BADGE_PALETTE: tuple[tuple[int, int, int], ...] = (
    (220, 38, 38),    # Red
    (37, 99, 235),    # Blue
    (5, 150, 105),    # Emerald
    (217, 119, 6),    # Amber
    (147, 51, 234),   # Purple
    (219, 39, 119),   # Pink
    (8, 145, 178),    # Cyan
)


def _load_badge_font(size: int = 14) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for font_name in ("segoeui.ttf", "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(font_name, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _draw_ui_annotations(
    img: Image.Image,
    elements: list[dict[str, Any]],
    capture_left: int,
    capture_top: int,
) -> Image.Image:
    """Render high-contrast bounding boxes and numbered ID badges onto a full-res RGB image."""
    annotated = img.convert("RGBA")
    overlay = Image.new("RGBA", annotated.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _load_badge_font(size=13)
    img_w, img_h = annotated.size

    for elem in elements:
        elem_id = int(elem["id"])
        b = elem["bounds"]
        x1 = max(0, min(img_w - 1, int(b["left"]) - capture_left))
        y1 = max(0, min(img_h - 1, int(b["top"]) - capture_top))
        x2 = max(0, min(img_w - 1, int(b["right"]) - capture_left))
        y2 = max(0, min(img_h - 1, int(b["bottom"]) - capture_top))
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue

        r, g, bl = _BADGE_PALETTE[(elem_id - 1) % len(_BADGE_PALETTE)]
        draw.rectangle([x1, y1, x2, y2], outline=(r, g, bl, 235), width=2)

        label = str(elem_id)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pad_x, pad_y = 5, 2
        bw = tw + pad_x * 2
        bh = th + pad_y * 2

        bx1 = x1
        by1 = y1 - bh if y1 >= bh else y1
        bx2 = min(img_w - 1, bx1 + bw)
        by2 = min(img_h - 1, by1 + bh)

        draw.rectangle([bx1, by1, bx2, by2], fill=(r, g, bl, 240), outline=(255, 255, 255, 255), width=1)
        draw.text((bx1 + pad_x, by1 + pad_y - bbox[1]), label, fill=(255, 255, 255, 255), font=font)

    combined = Image.alpha_composite(annotated, overlay)
    return combined.convert("RGB")


def capture_screenshot(
    target: str = "full_screen",
    monitor: int | None = None,
    window_title: str | None = None,
    hwnd: int | None = None,
    max_width: int | None = 1600,
    scale: float | None = None,
    annotate_ui: bool = False,
    max_annotated_elements: int = 50,
    image_format: str = "png",
    save_path: str | None = None,
) -> tuple[dict[str, Any], bytes, str]:
    """Capture a DPI-aware screenshot of the desktop, a specific monitor, or a window.

    Returns `(metadata_dict, encoded_image_bytes, mime_type)`.
    All `capture_region` and `annotated_elements[*].center` coordinates are in 1:1
    physical screen pixels ready for `mouse_action(x, y)`.
    """
    norm_target = (target or "full_screen").strip().lower()
    if window_title or hwnd is not None:
        norm_target = "window"
    elif monitor is not None:
        norm_target = "monitor"

    if norm_target not in ("full_screen", "monitor", "window", "active_window"):
        raise ValueError(
            f"Invalid take_screenshot target {target!r}. Expected 'full_screen', 'monitor', 'window', or 'active_window'."
        )

    fmt = (image_format or "png").strip().lower()
    if fmt == "jpg":
        fmt = "jpeg"
    if fmt not in ("png", "jpeg"):
        raise ValueError(f"Invalid image_format {image_format!r}. Expected 'png' or 'jpeg'.")

    vs = get_virtual_screen_bounds()
    monitors = list_monitors()
    target_window_info: dict[str, Any] | None = None

    with mss.mss() as sct:
        if norm_target in ("window", "active_window"):
            target_window_info = resolve_target_window(
                hwnd=hwnd,
                title=window_title,
                fallback_to_active=(norm_target == "active_window" or (hwnd is None and not window_title)),
            )
            wb = target_window_info["bounds"]
            left = max(vs.left, int(wb["left"]))
            top = max(vs.top, int(wb["top"]))
            right = min(vs.right, int(wb["right"]))
            bottom = min(vs.bottom, int(wb["bottom"]))
            if right - left <= 2 or bottom - top <= 2:
                raise ValueError(
                    f"Target window {target_window_info['title']!r} is minimized or off-screen (bounds={wb}). "
                    "Restore or focus it before taking a window screenshot."
                )
            grab_box = {"left": left, "top": top, "width": right - left, "height": bottom - top}
        elif norm_target == "monitor":
            mon_idx = 1 if monitor is None else int(monitor)
            # sct.monitors[0] is all-monitors virtual screen; [1..N] are individual displays
            if mon_idx < 1 or mon_idx >= len(sct.monitors):
                raise ValueError(
                    f"Monitor index {mon_idx} out of range. Connected monitors: 1..{len(sct.monitors) - 1}."
                )
            m_box = sct.monitors[mon_idx]
            grab_box = {
                "left": int(m_box["left"]),
                "top": int(m_box["top"]),
                "width": int(m_box["width"]),
                "height": int(m_box["height"]),
            }
        else:
            m_box = sct.monitors[0]
            grab_box = {
                "left": int(m_box["left"]),
                "top": int(m_box["top"]),
                "width": int(m_box["width"]),
                "height": int(m_box["height"]),
            }

        raw_shot = sct.grab(grab_box)
        pil_img = Image.frombytes("RGB", raw_shot.size, raw_shot.bgra, "raw", "BGRX")

    orig_w, orig_h = pil_img.size
    annotated_elements: list[dict[str, Any]] = []

    if annotate_ui:
        try:
            ui_hwnd = int(target_window_info["hwnd"]) if target_window_info else None
            ui_result = inspect_window_ui(
                hwnd=ui_hwnd,
                max_depth=16,
                max_elements=max(1, min(int(max_annotated_elements), 120)),
                interactive_only=True,
            )
            annotated_elements = ui_result["elements"]
            if target_window_info is None:
                target_window_info = ui_result["window"]
            if annotated_elements:
                pil_img = _draw_ui_annotations(
                    pil_img,
                    annotated_elements,
                    capture_left=grab_box["left"],
                    capture_top=grab_box["top"],
                )
        except Exception as exc:
            annotated_elements = []
            annotation_warning = f"UI annotation skipped: {exc}"
        else:
            annotation_warning = ""
    else:
        annotation_warning = ""

    # Determine optional preview downscale factor while preserving 1:1 physical coordinates in metadata
    effective_scale = 1.0
    if scale is not None:
        if not (0.1 <= float(scale) <= 1.0):
            raise ValueError(f"scale must be between 0.1 and 1.0, got {scale}.")
        effective_scale = float(scale)
    elif max_width is not None and int(max_width) > 0 and orig_w > int(max_width):
        effective_scale = int(max_width) / float(orig_w)

    if effective_scale < 0.999:
        out_w = max(1, round(orig_w * effective_scale))
        out_h = max(1, round(orig_h * effective_scale))
        effective_scale = out_w / float(orig_w)
        pil_img = pil_img.resize((out_w, out_h), Image.Resampling.LANCZOS)
    else:
        effective_scale = 1.0
        out_w, out_h = orig_w, orig_h

    buf = io.BytesIO()
    if fmt == "png":
        pil_img.save(buf, format="PNG", compress_level=6)
        mime_type = "image/png"
    else:
        pil_img.save(buf, format="JPEG", quality=85, optimize=True)
        mime_type = "image/jpeg"

    image_bytes = buf.getvalue()

    saved_to: str | None = None
    if save_path:
        out_file = Path(save_path).expanduser().resolve()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_bytes(image_bytes)
        saved_to = str(out_file)

    metadata: dict[str, Any] = {
        "target": norm_target,
        "dpi_awareness": get_dpi_method(),
        "system_dpi": get_system_dpi(),
        "coordinate_space": "physical_screen_pixels",
        "capture_region": {
            "left": grab_box["left"],
            "top": grab_box["top"],
            "width": orig_w,
            "height": orig_h,
            "right": grab_box["left"] + orig_w,
            "bottom": grab_box["top"] + orig_h,
        },
        "image_dimensions": {
            "width": out_w,
            "height": out_h,
        },
        "scale_factor": round(effective_scale, 6),
        "coordinate_mapping_formula": (
            "screen_x = capture_region.left + round(image_x / scale_factor); "
            "screen_y = capture_region.top + round(image_y / scale_factor)"
        ),
        "virtual_screen": vs.to_dict(),
        "monitors": [m.to_dict() for m in monitors],
        "active_window": target_window_info or get_active_window_info(),
        "mime_type": mime_type,
        "byte_length": len(image_bytes),
    }
    if saved_to:
        metadata["saved_path"] = saved_to
    if annotate_ui:
        metadata["annotated_element_count"] = len(annotated_elements)
        metadata["annotated_elements"] = [
            {
                "id": el["id"],
                "name": el["name"],
                "control_type": el["control_type"],
                "center": el["center"],
                "bounds": el["bounds"],
            }
            for el in annotated_elements
        ]
    if annotation_warning:
        metadata["annotation_warning"] = annotation_warning

    return metadata, image_bytes, mime_type


def encode_image_base64(image_bytes: bytes) -> str:
    """Return standard ASCII base64 string for MCP `ImageContent`."""
    return base64.b64encode(image_bytes).decode("ascii")
