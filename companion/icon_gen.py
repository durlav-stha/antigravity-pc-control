"""High-DPI 4x-supersampled vector icon generator for the Companion Command Bar & System Tray."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw


def _new_canvas(size: int, scale: int = 4) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _downsample(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), Image.Resampling.LANCZOS)


def create_badge_image(stopped: bool = False, size: int = 128) -> Image.Image:
    """Render a refined obsidian squircle app icon (or crimson halt badge) for Tray & .ico."""
    img, draw, s = _new_canvas(size, scale=4)

    pad = int(s * 0.06)
    bg_color = (127, 29, 29, 255) if stopped else (16, 16, 20, 255)
    ring_color = (220, 38, 38, 255) if stopped else (52, 52, 62, 255)

    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=int(s * 0.24),
        fill=bg_color,
        outline=ring_color,
        width=max(4, int(s * 0.035)),
    )

    if stopped:
        inner = int(s * 0.32)
        draw.rounded_rectangle(
            [inner, inner, s - inner, s - inner],
            radius=int(s * 0.06),
            fill=(254, 226, 226, 255),
        )
    else:
        # Crisp geometric monochrome prism / directional delta mark (Linear/Raycast aesthetic)
        cx = s // 2
        top_y = int(s * 0.23)
        bot_y = int(s * 0.75)
        left_x = int(s * 0.26)
        right_x = int(s * 0.74)
        notch_y = int(s * 0.61)

        draw.polygon(
            [(cx, top_y), (right_x, bot_y), (cx, notch_y), (left_x, bot_y)],
            fill=(244, 244, 246, 255),
        )
        # Inner dark cut for precision depth
        draw.polygon(
            [
                (cx, int(s * 0.38)),
                (int(s * 0.59), int(s * 0.63)),
                (cx, int(s * 0.56)),
                (int(s * 0.41), int(s * 0.63)),
            ],
            fill=(16, 16, 20, 255),
        )

    return _downsample(img, size)


def draw_brand_glyph(size: int = 20, color: tuple[int, int, int, int] = (236, 236, 240, 255)) -> Image.Image:
    """Minimalist geometric delta brand mark for the left side of the command bar."""
    img, draw, s = _new_canvas(size, scale=4)
    cx = s // 2
    draw.polygon(
        [
            (cx, int(s * 0.12)),
            (int(s * 0.86), int(s * 0.84)),
            (cx, int(s * 0.65)),
            (int(s * 0.14), int(s * 0.84)),
        ],
        fill=color,
    )
    return _downsample(img, size)


def draw_mic_glyph(size: int = 16, color: tuple[int, int, int, int] = (212, 212, 220, 255)) -> Image.Image:
    """Crisp vector studio microphone glyph (zero emoji)."""
    img, draw, s = _new_canvas(size, scale=4)
    stroke = max(4, int(s * 0.095))
    cx = s // 2

    # Capsule head
    cap_w = int(s * 0.16)
    draw.rounded_rectangle(
        [cx - cap_w, int(s * 0.12), cx + cap_w, int(s * 0.54)],
        radius=cap_w,
        outline=color,
        width=stroke,
    )
    # U-cradle arc
    arc_r = int(s * 0.30)
    draw.arc(
        [cx - arc_r, int(s * 0.22), cx + arc_r, int(s * 0.70)],
        start=0,
        end=180,
        fill=color,
        width=stroke,
    )
    # Stem & base
    draw.line([(cx, int(s * 0.70)), (cx, int(s * 0.86))], fill=color, width=stroke)
    base_w = int(s * 0.17)
    draw.line([(cx - base_w, int(s * 0.86)), (cx + base_w, int(s * 0.86))], fill=color, width=stroke)
    return _downsample(img, size)


def draw_waveform_glyph(size: int = 16, color: tuple[int, int, int, int] = (248, 113, 113, 255)) -> Image.Image:
    """Crisp 4-bar audio waveform glyph shown while actively listening."""
    img, draw, s = _new_canvas(size, scale=4)
    bar_w = max(4, int(s * 0.095))
    xs = [int(s * 0.22), int(s * 0.41), int(s * 0.60), int(s * 0.79)]
    heights = [0.30, 0.66, 0.50, 0.26]
    cy = s // 2
    for x, h_ratio in zip(xs, heights):
        hh = int(s * h_ratio * 0.5)
        draw.rounded_rectangle(
            [x - bar_w // 2, cy - hh, x + bar_w // 2, cy + hh],
            radius=bar_w // 2,
            fill=color,
        )
    return _downsample(img, size)


def draw_arrow_up_glyph(size: int = 15, color: tuple[int, int, int, int] = (11, 11, 14, 255)) -> Image.Image:
    """Crisp upward submit arrow glyph (Linear / OpenAI style)."""
    img, draw, s = _new_canvas(size, scale=4)
    stroke = max(5, int(s * 0.125))
    cx = s // 2
    top_y = int(s * 0.18)
    bot_y = int(s * 0.82)
    wing_x = int(s * 0.26)
    wing_y = int(s * 0.44)

    # Vertical shaft
    draw.line([(cx, top_y + stroke // 2), (cx, bot_y)], fill=color, width=stroke)
    # Left & right chevron wings
    draw.line([(cx - wing_x, wing_y), (cx, top_y)], fill=color, width=stroke)
    draw.line([(cx + wing_x, wing_y), (cx, top_y)], fill=color, width=stroke)
    # Round cap at apex
    r = stroke // 2
    draw.ellipse([cx - r, top_y - r, cx + r, top_y + r], fill=color)
    return _downsample(img, size)


def draw_stop_square_glyph(size: int = 12, color: tuple[int, int, int, int] = (248, 113, 113, 255)) -> Image.Image:
    """Crisp rounded stop square glyph."""
    img, draw, s = _new_canvas(size, scale=4)
    pad = int(s * 0.18)
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=int(s * 0.12),
        fill=color,
    )
    return _downsample(img, size)


def draw_play_glyph(size: int = 12, color: tuple[int, int, int, int] = (52, 211, 153, 255)) -> Image.Image:
    """Crisp resume triangle glyph."""
    img, draw, s = _new_canvas(size, scale=4)
    draw.polygon(
        [
            (int(s * 0.24), int(s * 0.16)),
            (int(s * 0.82), int(s * 0.50)),
            (int(s * 0.24), int(s * 0.84)),
        ],
        fill=color,
    )
    return _downsample(img, size)


def draw_status_dot(size: int = 8, color: tuple[int, int, int, int] = (16, 185, 129, 255)) -> Image.Image:
    """Anti-aliased status indicator dot."""
    img, draw, s = _new_canvas(size, scale=4)
    pad = int(s * 0.12)
    draw.ellipse([pad, pad, s - pad, s - pad], fill=color)
    return _downsample(img, size)


def draw_plus_glyph(size: int = 12, color: tuple[int, int, int, int] = (161, 161, 170, 255)) -> Image.Image:
    """Clean hairline '+' glyph for starting a new session."""
    img, draw, s = _new_canvas(size, scale=4)
    stroke = max(4, int(s * 0.11))
    c = s // 2
    pad = int(s * 0.18)
    draw.line([(c, pad), (c, s - pad)], fill=color, width=stroke)
    draw.line([(pad, c), (s - pad, c)], fill=color, width=stroke)
    return _downsample(img, size)


def ensure_ico_file(target_path: Path | None = None) -> Path:
    """Generate `companion/assets/app_icon.ico` and return its path."""
    if target_path is None:
        target_path = Path(__file__).resolve().parent / "assets" / "app_icon.ico"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    base = create_badge_image(stopped=False, size=256)
    base.save(
        target_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return target_path
