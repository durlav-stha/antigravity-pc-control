"""High-DPI 4x-supersampled Kumari Goddess Icon & vector glyph generator.

Design motif (zero emojis):
- Royal obsidian-velvet squircle (`#14060A`) with Antique Temple Gold (`#D4AF37`) rim.
- Sacred geometric Golden Mukut (Lotus Crown) arch above the iconic
  Agni Chakshu (Vertical Fire Third-Eye) in Temple Gold (`#FDE047`) with a
  luminous Sindoor Crimson (`#E11D48`) iris jewel core and subtle kohl wing accents.
"""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


def _new_canvas(size: int, scale: int = 4) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _downsample(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 24,
) -> list[tuple[float, float]]:
    """Sample a smooth cubic Bézier curve."""
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _tapered_ribbon_poly(
    center_pts: list[tuple[float, float]],
    max_half_w: float,
    min_half_w: float = 0.8,
) -> list[tuple[float, float]]:
    """Build a smoothly tapered calligraphic ribbon polygon along a curve."""
    n = len(center_pts)
    upper: list[tuple[float, float]] = []
    lower: list[tuple[float, float]] = []
    for i in range(n):
        t = i / max(1, n - 1)
        # Graceful taper: slim start, fuller mid-sweep, needle tip
        w = min_half_w + (max_half_w - min_half_w) * (math.sin(math.pi * t) ** 0.72)
        p_prev = center_pts[max(0, i - 1)]
        p_next = center_pts[min(n - 1, i + 1)]
        dx, dy = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        px, py = center_pts[i]
        upper.append((px + nx * w, py + ny * w))
        lower.append((px - nx * w, py - ny * w))
    return upper + list(reversed(lower))


def _lotus_petal_poly(
    px: float,
    base_y: float,
    h: float,
    half_w: float,
    steps: int = 16,
) -> list[tuple[float, float]]:
    """Graceful curved Nepali lotus-crown petal silhouette."""
    right: list[tuple[float, float]] = []
    left: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        y = base_y - h * t
        # Rounded full belly tapering into an elegant lotus spire
        w = half_w * math.sin(math.pi * (1.0 - t) ** 0.72) * (1.0 - 0.18 * t)
        if i == steps:
            w = 0.0
        right.append((px + w, y))
        left.append((px - w, y))
    return right + list(reversed(left))


def _flame_eye_points(
    cx: float,
    top_y: float,
    bot_y: float,
    half_w: float,
    steps: int = 32,
) -> list[tuple[float, float]]:
    """Generate a graceful symmetric Agni Chakshu (vertical flame/teardrop eye) polygon."""
    pts: list[tuple[float, float]] = []
    h = bot_y - top_y
    # Right side: top flame apex down to bottom tip
    for i in range(steps + 1):
        t = i / steps
        # Fullest around 64% down, gracefully tapered into a flame point at top
        width_curve = math.sin(math.pi * (t ** 0.82)) * (0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 1.15)))
        # Subtle S-tip pinch at very top
        if t < 0.22:
            width_curve *= 0.62 + 0.38 * (t / 0.22)
        x = cx + half_w * width_curve
        y = top_y + h * t
        pts.append((x, y))
    # Left side: bottom tip back up to top apex
    for i in range(steps, -1, -1):
        t = i / steps
        width_curve = math.sin(math.pi * (t ** 0.82)) * (0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 1.15)))
        if t < 0.22:
            width_curve *= 0.62 + 0.38 * (t / 0.22)
        x = cx - half_w * width_curve
        y = top_y + h * t
        pts.append((x, y))
    return pts


def create_badge_image(stopped: bool = False, size: int = 128) -> Image.Image:
    """Render the 4x-supersampled Kumari Living Goddess squircle icon (or crimson halt badge)."""
    img, draw, s = _new_canvas(size, scale=4)
    cx = s / 2.0
    pad = int(s * 0.055)
    radius = int(s * 0.235)

    if stopped:
        # Bold crimson-ruby halt shield with crisp white stop square
        draw.rounded_rectangle(
            [pad, pad, s - pad, s - pad],
            radius=radius,
            fill=(116, 16, 26, 255),
            outline=(239, 68, 68, 255),
            width=max(4, int(s * 0.036)),
        )
        # Inner subtle highlight ring
        ip = pad + max(3, int(s * 0.025))
        draw.rounded_rectangle(
            [ip, ip, s - ip, s - ip],
            radius=max(4, radius - int(s * 0.025)),
            outline=(252, 165, 165, 90),
            width=max(2, int(s * 0.012)),
        )
        inner = int(s * 0.33)
        draw.rounded_rectangle(
            [inner, inner, s - inner, s - inner],
            radius=int(s * 0.065),
            fill=(254, 242, 242, 255),
        )
        return _downsample(img, size)

    # ── Base Royal Obsidian-Velvet Squircle (#14060A) ──
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill=255)

    base = Image.new("RGBA", (s, s), (20, 6, 10, 255))

    # Ambient radial sacred glow behind the Third-Eye (clipped to squircle)
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse(
        [int(s * 0.16), int(s * 0.24), int(s * 0.84), int(s * 0.90)],
        fill=(190, 18, 60, 118),
    )
    gdraw.ellipse(
        [int(s * 0.27), int(s * 0.35), int(s * 0.73), int(s * 0.81)],
        fill=(250, 204, 21, 72),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=s * 0.095))
    base = Image.alpha_composite(base, glow)
    img.paste(base, (0, 0), mask)

    draw = ImageDraw.Draw(img)

    # Antique Temple Gold (#D4AF37) outer border ring
    border_w = max(4, int(s * 0.032))
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=radius,
        outline=(212, 175, 55, 255),
        width=border_w,
    )
    # Delicate inner champagne highlight rim
    inset = pad + border_w + max(2, int(s * 0.012))
    draw.rounded_rectangle(
        [inset, inset, s - inset, s - inset],
        radius=max(4, radius - border_w - int(s * 0.012)),
        outline=(253, 224, 71, 68),
        width=max(2, int(s * 0.008)),
    )

    # ── Subtle Golden Mukut (Sacred Lotus Crown) Arch ──
    crown_base_y = s * 0.375
    crown_color_gold = (212, 175, 55, 255)
    crown_bright = (253, 224, 71, 255)
    crown_deep = (180, 128, 30, 255)

    # Curved temple base band (crescent arch over the eye)
    band_pts_top: list[tuple[float, float]] = []
    band_pts_bot: list[tuple[float, float]] = []
    span = s * 0.31
    for i in range(25):
        u = -1.0 + 2.0 * (i / 24.0)
        x = cx + u * span
        y_arch = crown_base_y + (u * u) * (s * 0.055)
        thick = s * (0.036 - 0.014 * (u * u))
        band_pts_top.append((x, y_arch - thick))
        band_pts_bot.append((x, y_arch))
    band_poly = band_pts_top + list(reversed(band_pts_bot))
    draw.polygon(band_poly, fill=crown_color_gold, outline=crown_deep)

    # 5 Sacred Lotus-Crown Petals rising from the Mukut arch (smooth curved Bézier contours)
    _draw_petal_outer = _lotus_petal_poly(cx - s * 0.212, crown_base_y + s * 0.015, s * 0.118, s * 0.054)
    _draw_petal_outer_r = _lotus_petal_poly(cx + s * 0.212, crown_base_y + s * 0.015, s * 0.118, s * 0.054)
    _draw_petal_flank_l = _lotus_petal_poly(cx - s * 0.112, crown_base_y - s * 0.005, s * 0.160, s * 0.062)
    _draw_petal_flank_r = _lotus_petal_poly(cx + s * 0.112, crown_base_y - s * 0.005, s * 0.160, s * 0.062)
    _draw_petal_center = _lotus_petal_poly(cx, crown_base_y - s * 0.016, s * 0.212, s * 0.074)

    draw.polygon(_draw_petal_outer, fill=crown_color_gold, outline=crown_deep)
    draw.polygon(_draw_petal_outer_r, fill=crown_color_gold, outline=crown_deep)
    draw.polygon(_draw_petal_flank_l, fill=(245, 198, 60, 255), outline=crown_deep)
    draw.polygon(_draw_petal_flank_r, fill=(245, 198, 60, 255), outline=crown_deep)
    draw.polygon(_draw_petal_center, fill=crown_bright, outline=crown_color_gold)

    # Subtle inner luminous highlight inside central spire petal (opaque champagne-gold)
    inner_spire = _lotus_petal_poly(cx, crown_base_y - s * 0.036, s * 0.150, s * 0.036)
    draw.polygon(inner_spire, fill=(254, 246, 205, 255))

    # Tiny Sindoor ruby finials crowning the Mukut band
    for fx, fy, fr in (
        (cx, crown_base_y - s * 0.032, s * 0.018),
        (cx - s * 0.112, crown_base_y - s * 0.018, s * 0.013),
        (cx + s * 0.112, crown_base_y - s * 0.018, s * 0.013),
    ):
        draw.ellipse([fx - fr, fy - fr, fx + fr, fy + fr], fill=(225, 29, 72, 255))

    # Apex golden bindu bead above central spire
    bead_r = s * 0.018
    bead_y = crown_base_y - s * 0.242
    draw.ellipse([cx - bead_r, bead_y - bead_r, cx + bead_r, bead_y + bead_r], fill=crown_bright)

    # ── Smooth Calligraphic Kohl / Gold Wing Accents (Kumari painted eyes motif) ──
    eye_cy = s * 0.635
    for side in (-1.0, 1.0):
        upper_curve = _cubic_bezier(
            (cx + side * s * 0.155, eye_cy - s * 0.018),
            (cx + side * s * 0.225, eye_cy - s * 0.072),
            (cx + side * s * 0.305, eye_cy - s * 0.010),
            (cx + side * s * 0.368, eye_cy - s * 0.068),
            steps=28,
        )
        draw.polygon(
            _tapered_ribbon_poly(upper_curve, max_half_w=s * 0.013, min_half_w=s * 0.002),
            fill=(232, 192, 68, 230),
        )

        lower_curve = _cubic_bezier(
            (cx + side * s * 0.165, eye_cy + s * 0.048),
            (cx + side * s * 0.225, eye_cy + s * 0.088),
            (cx + side * s * 0.285, eye_cy + s * 0.065),
            (cx + side * s * 0.328, eye_cy + s * 0.025),
            steps=24,
        )
        draw.polygon(
            _tapered_ribbon_poly(lower_curve, max_half_w=s * 0.0085, min_half_w=s * 0.0015),
            fill=(249, 115, 22, 175),
        )

    # ── Iconic Agni Chakshu (Vertical Fire Third-Eye) ──
    eye_top = s * 0.435
    eye_bot = s * 0.840
    outer_eye = _flame_eye_points(cx, eye_top, eye_bot, s * 0.145, steps=36)

    # Soft luminous gold-crimson halo around the vertical eye
    eye_glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(eye_glow).polygon(outer_eye, fill=(250, 204, 21, 150))
    eye_glow = eye_glow.filter(ImageFilter.GaussianBlur(radius=s * 0.032))
    img = Image.alpha_composite(img, eye_glow)
    draw = ImageDraw.Draw(img)

    # Outer Temple Gold flame outline
    draw.polygon(outer_eye, fill=(253, 224, 71, 255))

    # Inner deep obsidian-velvet recess for crisp contrast even at 16x16
    inner_eye = _flame_eye_points(cx, eye_top + s * 0.036, eye_bot - s * 0.032, s * 0.106, steps=32)
    draw.polygon(inner_eye, fill=(24, 5, 11, 255))

    # Sindoor Crimson (#E11D48) vertical iris jewel
    iris_rx = s * 0.062
    iris_ry = s * 0.095
    iris_cy = eye_cy + s * 0.016
    draw.ellipse(
        [cx - iris_rx, iris_cy - iris_ry, cx + iris_rx, iris_cy + iris_ry],
        fill=(225, 29, 72, 255),
        outline=(251, 113, 133, 255),
        width=max(2, int(s * 0.010)),
    )

    # Inner golden flame pupil spark
    spark_rx = s * 0.025
    spark_ry = s * 0.048
    draw.ellipse(
        [cx - spark_rx, iris_cy - spark_ry, cx + spark_rx, iris_cy + spark_ry],
        fill=(254, 243, 199, 255),
    )

    # Tiny specular glint offset upper-left for jewel depth
    gl_r = s * 0.015
    draw.ellipse(
        [cx - s * 0.028 - gl_r, iris_cy - s * 0.048 - gl_r, cx - s * 0.028 + gl_r, iris_cy - s * 0.048 + gl_r],
        fill=(255, 255, 255, 235),
    )

    return _downsample(img, size)


def draw_kumari_third_eye_glyph(
    size: int = 20,
    color: tuple[int, int, int, int] = (253, 224, 71, 255),
    iris_color: tuple[int, int, int, int] = (225, 29, 72, 255),
) -> Image.Image:
    """Minimal sacred Agni Chakshu (vertical flame third-eye) vector glyph."""
    img, draw, s = _new_canvas(size, scale=4)
    cx = s / 2.0
    outer = _flame_eye_points(cx, s * 0.08, s * 0.92, s * 0.34, steps=28)
    draw.polygon(outer, fill=color)
    inner = _flame_eye_points(cx, s * 0.22, s * 0.80, s * 0.20, steps=24)
    draw.polygon(inner, fill=(17, 9, 13, 255))
    rx, ry = s * 0.11, s * 0.16
    cy = s * 0.54
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=iris_color)
    sr = s * 0.045
    draw.ellipse([cx - sr, cy - sr * 1.4, cx + sr, cy + sr * 1.4], fill=(254, 243, 199, 255))
    return _downsample(img, size)


def draw_brand_glyph(size: int = 20, color: tuple[int, int, int, int] = (253, 224, 71, 255)) -> Image.Image:
    """Brand mark glyph delegating to the sacred Kumari Agni Chakshu emblem."""
    return draw_kumari_third_eye_glyph(size=size, color=color)


def draw_mic_glyph(size: int = 16, color: tuple[int, int, int, int] = (232, 218, 224, 255)) -> Image.Image:
    """Crisp vector studio microphone glyph (zero emoji)."""
    img, draw, s = _new_canvas(size, scale=4)
    stroke = max(4, int(s * 0.095))
    cx = s // 2

    cap_w = int(s * 0.16)
    draw.rounded_rectangle(
        [cx - cap_w, int(s * 0.12), cx + cap_w, int(s * 0.54)],
        radius=cap_w,
        outline=color,
        width=stroke,
    )
    arc_r = int(s * 0.30)
    draw.arc(
        [cx - arc_r, int(s * 0.22), cx + arc_r, int(s * 0.70)],
        start=0,
        end=180,
        fill=color,
        width=stroke,
    )
    draw.line([(cx, int(s * 0.70)), (cx, int(s * 0.86))], fill=color, width=stroke)
    base_w = int(s * 0.17)
    draw.line([(cx - base_w, int(s * 0.86)), (cx + base_w, int(s * 0.86))], fill=color, width=stroke)
    return _downsample(img, size)


def draw_waveform_glyph(size: int = 16, color: tuple[int, int, int, int] = (253, 224, 71, 255)) -> Image.Image:
    """Crisp 4-bar audio waveform glyph shown while actively listening."""
    img, draw, s = _new_canvas(size, scale=4)
    bar_w = max(4, int(s * 0.095))
    xs = [int(s * 0.22), int(s * 0.41), int(s * 0.60), int(s * 0.79)]
    heights = [0.30, 0.72, 0.52, 0.26]
    cy = s // 2
    for x, h_ratio in zip(xs, heights):
        hh = int(s * h_ratio * 0.5)
        draw.rounded_rectangle(
            [x - bar_w // 2, cy - hh, x + bar_w // 2, cy + hh],
            radius=bar_w // 2,
            fill=color,
        )
    return _downsample(img, size)


def draw_arrow_up_glyph(size: int = 15, color: tuple[int, int, int, int] = (20, 6, 10, 255)) -> Image.Image:
    """Crisp upward submit arrow glyph."""
    img, draw, s = _new_canvas(size, scale=4)
    stroke = max(5, int(s * 0.125))
    cx = s // 2
    top_y = int(s * 0.18)
    bot_y = int(s * 0.82)
    wing_x = int(s * 0.26)
    wing_y = int(s * 0.44)

    draw.line([(cx, top_y + stroke // 2), (cx, bot_y)], fill=color, width=stroke)
    draw.line([(cx - wing_x, wing_y), (cx, top_y)], fill=color, width=stroke)
    draw.line([(cx + wing_x, wing_y), (cx, top_y)], fill=color, width=stroke)
    r = stroke // 2
    draw.ellipse([cx - r, top_y - r, cx + r, top_y + r], fill=color)
    return _downsample(img, size)


def draw_stop_square_glyph(size: int = 12, color: tuple[int, int, int, int] = (251, 113, 133, 255)) -> Image.Image:
    """Crisp rounded stop square glyph."""
    img, draw, s = _new_canvas(size, scale=4)
    pad = int(s * 0.18)
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=int(s * 0.12),
        fill=color,
    )
    return _downsample(img, size)


def draw_play_glyph(size: int = 12, color: tuple[int, int, int, int] = (110, 231, 183, 255)) -> Image.Image:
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


def draw_plus_glyph(size: int = 12, color: tuple[int, int, int, int] = (182, 160, 169, 255)) -> Image.Image:
    """Clean hairline '+' glyph for starting a new session."""
    img, draw, s = _new_canvas(size, scale=4)
    stroke = max(4, int(s * 0.11))
    c = s // 2
    pad = int(s * 0.18)
    draw.line([(c, pad), (c, s - pad)], fill=color, width=stroke)
    draw.line([(pad, c), (s - pad, c)], fill=color, width=stroke)
    return _downsample(img, size)


def ensure_ico_file(target_path: Path | None = None) -> Path:
    """Generate `companion/assets/kumari.ico` (and mirror `app_icon.ico` for compatibility)."""
    assets_dir = Path(__file__).resolve().parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    ico_sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base = create_badge_image(stopped=False, size=256)

    if target_path is None:
        kumari_ico = assets_dir / "kumari.ico"
        legacy_ico = assets_dir / "app_icon.ico"
        base.save(kumari_ico, format="ICO", sizes=ico_sizes)
        base.save(legacy_ico, format="ICO", sizes=ico_sizes)
        return kumari_ico

    target_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(target_path, format="ICO", sizes=ico_sizes)
    if target_path.name.lower() == "kumari.ico":
        legacy_ico = target_path.parent / "app_icon.ico"
        base.save(legacy_ico, format="ICO", sizes=ico_sizes)
    return target_path
