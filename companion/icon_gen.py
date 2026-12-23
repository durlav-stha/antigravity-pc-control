"""Luxury 4x-supersampled Kumari Silk-Aurora & Lotus Mandala Icon Generator."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def _new_canvas(size: int, scale: int = 4) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _downsample(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _radial_blob(
    canvas_size: int,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, int, int],
    peak_alpha: int,
) -> Image.Image:
    """Create a smooth radial light lobe using supersampled concentric falloff + Gaussian blur."""
    layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    steps = 28
    for i in range(steps, 0, -1):
        t = i / steps
        r = radius * t
        # Smooth cubic falloff
        alpha = int(peak_alpha * ((1.0 - t) ** 1.75 + 0.12 * (1.0 - t)))
        alpha = max(0, min(255, alpha))
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            fill=(color[0], color[1], color[2], alpha),
        )
    blur_r = max(1, int(radius * 0.16))
    return layer.filter(ImageFilter.GaussianBlur(blur_r))


def create_badge_image(stopped: bool = False, size: int = 128) -> Image.Image:
    """Render an Apple-grade Kumari Silk-Aurora & Golden Lotus Mandala squircle icon."""
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    pad = int(s * 0.055)
    sq_radius = int(s * 0.235)

    # Squircle mask
    sq_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(sq_mask).rounded_rectangle(
        [pad, pad, s - pad, s - pad], radius=sq_radius, fill=255
    )

    # Base deep velvet-obsidian surface
    bg = Image.new("RGBA", (s, s), (12, 6, 8, 255) if not stopped else (36, 8, 13, 255))

    if stopped:
        glow = _radial_blob(s, s * 0.5, s * 0.45, s * 0.46, (220, 38, 48), 165)
        bg = Image.alpha_composite(bg, glow)
        clipped = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        clipped.paste(bg, (0, 0), sq_mask)

        draw = ImageDraw.Draw(clipped)
        draw.rounded_rectangle(
            [pad, pad, s - pad, s - pad],
            radius=sq_radius,
            outline=(232, 54, 79, 235),
            width=max(3, int(s * 0.022)),
        )
        inner = int(s * 0.33)
        draw.rounded_rectangle(
            [inner, inner, s - inner, s - inner],
            radius=int(s * 0.055),
            fill=(255, 238, 240, 255),
        )
        return _downsample(clipped, size)

    cx = cy = s * 0.5

    # Warm ambient temple-dusk radial glow inside squircle
    bg = Image.alpha_composite(bg, _radial_blob(s, cx, cy, s * 0.44, (158, 24, 52), 115))
    bg = Image.alpha_composite(bg, _radial_blob(s, cx * 0.86, cy * 0.82, s * 0.28, (240, 182, 77), 55))

    # 8-petal filigree Newari golden lotus mandala ring around the central jewel
    lotus_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(lotus_layer)
    orb_r = s * 0.265
    petals = 8
    stroke_lotus = max(2, int(s * 0.011))
    for i in range(petals):
        a0 = (i / petals) * math.tau
        amid = a0 + (math.tau / petals) * 0.5
        a1 = a0 + (math.tau / petals)
        r_in = orb_r * 0.96
        r_tip = orb_r * 1.27
        pts: list[tuple[float, float]] = []
        p0 = (cx + math.cos(a0) * r_in, cy + math.sin(a0) * r_in)
        pm = (cx + math.cos(amid) * r_tip, cy + math.sin(amid) * r_tip)
        p1 = (cx + math.cos(a1) * r_in, cy + math.sin(a1) * r_in)
        for step in range(17):
            u = step / 16.0
            # Quadratic Bezier p0 -> pm -> p1
            bx = (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * pm[0] + u ** 2 * p1[0]
            by = (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * pm[1] + u ** 2 * p1[1]
            pts.append((bx, by))
        ldraw.line(pts, fill=(244, 198, 122, 145), width=stroke_lotus, joint="curve")

    bg = Image.alpha_composite(bg, lotus_layer)

    # Central dark-ruby crystal cabochon sphere with Apple-Siri silk aurora lobes
    orb_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(orb_mask).ellipse(
        [cx - orb_r, cy - orb_r, cx + orb_r, cy + orb_r], fill=255
    )

    orb_img = Image.new("RGBA", (s, s), (16, 4, 8, 255))
    # Deep garnet & temple-gold translucent silk lobes (keeps rich dark-jewel contrast for the central star)
    lobes = [
        (cx - orb_r * 0.24, cy - orb_r * 0.16, orb_r * 0.98, (214, 34, 64), 150),   # Deep Sindoor ruby
        (cx + orb_r * 0.28, cy + orb_r * 0.24, orb_r * 0.86, (218, 84, 24), 115),   # Warm Kumkum
        (cx - orb_r * 0.08, cy + orb_r * 0.30, orb_r * 0.72, (224, 158, 52), 95),   # Temple gold
        (cx - orb_r * 0.38, cy - orb_r * 0.42, orb_r * 0.55, (255, 240, 218), 52),  # Subtle top-left crystal sheen
    ]
    for lx, ly, lr, lcol, lalpha in lobes:
        blob = _radial_blob(s, lx, ly, lr, lcol, lalpha)
        orb_img = Image.alpha_composite(orb_img, blob)

    # Soft ruby halo right behind the central Jyoti star so the ivory star pops crisply
    orb_img = Image.alpha_composite(
        orb_img, _radial_blob(s, cx, cy, orb_r * 0.58, (232, 54, 79), 135)
    )

    # Sacred 4-point golden Jyoti star floating at the center of the jewel
    star_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(star_layer)
    sr = orb_r * 0.42
    sw = sr * 0.78
    k = sr * 0.20
    star_pts: list[tuple[float, float]] = []
    anchors = [
        ((cx, cy - sr), (cx + k, cy - k), (cx + sw, cy)),
        ((cx + sw, cy), (cx + k, cy + k), (cx, cy + sr)),
        ((cx, cy + sr), (cx - k, cy + k), (cx - sw, cy)),
        ((cx - sw, cy), (cx - k, cy - k), (cx, cy - sr)),
    ]
    for p0, pm, p1 in anchors:
        for step in range(12):
            u = step / 12.0
            bx = (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * pm[0] + u ** 2 * p1[0]
            by = (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * pm[1] + u ** 2 * p1[1]
            star_pts.append((bx, by))
    sdraw.polygon(star_pts, fill=(255, 246, 224, 245))
    star_glow = star_layer.filter(ImageFilter.GaussianBlur(max(2, int(s * 0.018))))
    orb_img = Image.alpha_composite(orb_img, star_glow)
    orb_img = Image.alpha_composite(orb_img, star_layer)

    orb_clipped = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    orb_clipped.paste(orb_img, (0, 0), orb_mask)
    bg = Image.alpha_composite(bg, orb_clipped)

    # Fine antique-gold bezel around the crystal cabochon
    bdraw = ImageDraw.Draw(bg)
    bdraw.ellipse(
        [cx - orb_r, cy - orb_r, cx + orb_r, cy + orb_r],
        outline=(250, 214, 148, 185),
        width=max(2, int(s * 0.012)),
    )

    # Clip to squircle and draw razor-fine antique-gold outer rim
    final = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    final.paste(bg, (0, 0), sq_mask)
    fdraw = ImageDraw.Draw(final)
    fdraw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=sq_radius,
        outline=(218, 174, 102, 165),
        width=max(2, int(s * 0.015)),
    )
    return _downsample(final, size)


def ensure_ico_file(target_path: Path | None = None) -> Path:
    """Generate `companion/assets/kumari.ico` (and mirror `app_icon.ico`) and return path."""
    assets_dir = Path(__file__).resolve().parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    kumari_ico = target_path if target_path is not None else (assets_dir / "kumari.ico")
    legacy_ico = assets_dir / "app_icon.ico"

    base = create_badge_image(stopped=False, size=256)
    ico_sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(kumari_ico, format="ICO", sizes=ico_sizes)
    if kumari_ico.resolve() != legacy_ico.resolve():
        base.save(legacy_ico, format="ICO", sizes=ico_sizes)
    return kumari_ico
