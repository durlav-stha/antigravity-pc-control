"""Apple Intelligence Siri x Kumari Glowing Aura & Audio-Reactive Orb Engine.

CPU-light (<2% CPU) Pillow RGBA renderer:
- Pre-caches a 24-frame Siri perimeter aura loop at startup (idle, active, halted)
  cycling smoothly through Kumari's sacred palette:
  Sindoor Crimson (#E11D48) -> Kumkum Vermilion (#F97316) ->
  Temple Gold (#FACC15) -> Lotus Rose (#FB7185) -> Royal Ruby (#9F1239).
- Dynamically renders the audio-reactive 36px Apple Siri x Kumari Orb with
  layered glowing translucent petals and a centered sacred Agni Chakshu spark.
"""

from __future__ import annotations

import math
from typing import Optional
from PIL import Image, ImageDraw, ImageFilter

# Kumari Sacred Velvet Palette
BG_STAGE_RGB = (17, 9, 13)      # #11090D warm velvet-obsidian glass interior
BG_FOOTER_RGB = (11, 6, 9)      # #0B0609 recessed footer surface
DIVIDER_RGB = (44, 21, 29)      # #2C151D delicate crimson-tinted hairline

# Flowing Apple-Intelligence-style Kumari gradient stops
KUMARI_STOPS: tuple[tuple[int, int, int], ...] = (
    (225, 29, 72),   # Sindoor Crimson  #E11D48
    (249, 115, 22),  # Kumkum Vermilion #F97316
    (250, 204, 21),  # Temple Gold      #FACC15
    (251, 113, 133), # Lotus Rose       #FB7185
    (159, 18, 57),   # Royal Ruby       #9F1239
)

# Precomputed 256-step smooth cyclic RGB LUT
def _build_gradient_lut(
    stops: tuple[tuple[int, int, int], ...],
    steps: int = 256,
) -> list[tuple[int, int, int]]:
    n = len(stops)
    lut: list[tuple[int, int, int]] = []
    for i in range(steps):
        pos = (i / steps) * n
        idx0 = int(pos) % n
        idx1 = (idx0 + 1) % n
        frac = pos - int(pos)
        # Smoothstep easing for silkier transitions
        frac = frac * frac * (3.0 - 2.0 * frac)
        c0, c1 = stops[idx0], stops[idx1]
        r = int(round(c0[0] + (c1[0] - c0[0]) * frac))
        g = int(round(c0[1] + (c1[1] - c0[1]) * frac))
        b = int(round(c0[2] + (c1[2] - c0[2]) * frac))
        lut.append((r, g, b))
    return lut


_GRADIENT_LUT = _build_gradient_lut(KUMARI_STOPS, 256)


def _sample_lut(t: float) -> tuple[int, int, int]:
    idx = int((t % 1.0) * 256) & 255
    return _GRADIENT_LUT[idx]


def _make_conic_gradient_image(
    width: int,
    height: int,
    phase: float,
    grid_w: int = 140,
    grid_h: int = 24,
) -> Image.Image:
    """Fast conic/flowing perimeter gradient upscaled smoothly with BICUBIC."""
    buf = bytearray(grid_w * grid_h * 3)
    cx = (grid_w - 1) * 0.5
    cy = (grid_h - 1) * 0.5
    # Stretch aspect so the gradient flows evenly along the wide capsule edges
    aspect_y = 2.6
    p_shift = phase % 1.0
    two_pi = 2.0 * math.pi
    k = 0
    for y in range(grid_h):
        dy = (y - cy) * aspect_y
        for x in range(grid_w):
            dx = x - cx
            angle = (math.atan2(dy, dx) / two_pi) + 0.5
            # Subtle harmonic wave for Apple Intelligence liquid shimmer
            wave = 0.045 * math.sin(angle * two_pi * 2.0 + p_shift * two_pi * 2.0)
            r, g, b = _sample_lut(angle + p_shift + wave)
            buf[k] = r
            buf[k + 1] = g
            buf[k + 2] = b
            k += 3
    low = Image.frombytes("RGB", (grid_w, grid_h), bytes(buf))
    return low.resize((width, height), Image.Resampling.BICUBIC)


def _render_base_glass(
    width: int,
    height: int,
    footer_height: int,
    corner_radius: int,
) -> Image.Image:
    """Render the deep velvet-obsidian glass interior, recessed footer, and divider."""
    img = Image.new("RGBA", (width, height), (*BG_STAGE_RGB, 255))
    draw = ImageDraw.Draw(img)

    split_y = height - footer_height
    # Recessed dark footer strip (#0B0609)
    draw.rectangle([0, split_y, width, height], fill=(*BG_FOOTER_RGB, 255))

    # Subtle top specular glass whisper (Apple dark glass elevation)
    spec = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(spec)
    sdraw.ellipse(
        [int(width * 0.10), int(-height * 0.65), int(width * 0.90), int(height * 0.30)],
        fill=(255, 224, 195, 16),
    )
    spec = spec.filter(ImageFilter.GaussianBlur(radius=max(6.0, height * 0.10)))
    img = Image.alpha_composite(img, spec)

    # 1px hairline divider between command stage and footer
    draw = ImageDraw.Draw(img)
    draw.line([(0, split_y), (width, split_y)], fill=(*DIVIDER_RGB, 255), width=1)
    # Soft warm-gold center accent whisper along the divider
    center_w = int(width * 0.42)
    x0 = (width - center_w) // 2
    for dx in range(center_w):
        t = dx / max(1, center_w - 1)
        alpha = int(58 * math.sin(math.pi * t))
        if alpha > 0:
            draw.point((x0 + dx, split_y), fill=(250, 204, 21, alpha))

    return img


def render_aura_frame(
    width: int,
    height: int,
    phase: float,
    mode: str = "idle",
    footer_height: int = 40,
    corner_radius: int = 10,
    scale: float = 1.0,
) -> Image.Image:
    """Render one crisp Siri-style Kumari glowing perimeter aura backdrop frame.

    Args:
        width, height: Exact physical pixel size of the Tk canvas.
        phase: Cycle position in `[0.0, 1.0)`.
        mode: `"idle"`, `"active"`, `"thinking"`, or `"halted"`.
        footer_height: Physical height of the recessed footer strip.
        corner_radius: Physical corner radius matching Win11 DWM rounding.
        scale: DPI scale factor (1.0 at 96dpi, 1.25 at 120dpi, etc.).
    """
    base = _render_base_glass(width, height, footer_height, corner_radius)

    if mode == "halted":
        # Crisp ruby-crimson warning border + restrained red inner edge bloom
        bloom_mask = Image.new("L", (width, height), 0)
        bdraw = ImageDraw.Draw(bloom_mask)
        bdraw.rounded_rectangle(
            [0, 0, width - 1, height - 1],
            radius=corner_radius,
            outline=155,
            width=max(4, int(round(6 * scale))),
        )
        bloom_mask = bloom_mask.filter(ImageFilter.GaussianBlur(radius=7.0 * scale))
        red_fill = Image.new("RGBA", (width, height), (220, 38, 38, 255))
        red_bloom = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        red_bloom.paste(red_fill, (0, 0), bloom_mask)
        base = Image.alpha_composite(base, red_bloom)

        rim = ImageDraw.Draw(base)
        rim.rounded_rectangle(
            [0, 0, width - 1, height - 1],
            radius=corner_radius,
            outline=(220, 38, 38, 255),
            width=max(2, int(round(2.5 * scale))),
        )
        return base

    # Build flowing Kumari gradient layer
    if mode == "thinking":
        # Shift emphasis toward radiant Temple Gold / Saffron shimmer
        grad_rgb = _make_conic_gradient_image(width, height, phase + 0.35)
        gold_tint = Image.new("RGB", (width, height), (250, 204, 21))
        grad_rgb = Image.blend(grad_rgb, gold_tint, 0.28)
    else:
        grad_rgb = _make_conic_gradient_image(width, height, phase)

    grad_rgba = grad_rgb.convert("RGBA")

    # Breathing sine envelope
    breath = 0.5 + 0.5 * math.sin(phase * 2.0 * math.pi)

    if mode == "idle":
        bloom_alpha = 0.34 + 0.16 * breath
        bloom_width = max(6, int(round(8.5 * scale)))
        bloom_blur = 9.5 * scale
        rim_alpha = 0.72 + 0.20 * breath
        rim_width = max(2, int(round(2.2 * scale)))
    elif mode == "thinking":
        bloom_alpha = 0.66 + 0.16 * breath
        bloom_width = max(9, int(round(13 * scale)))
        bloom_blur = 13.0 * scale
        rim_alpha = 0.98
        rim_width = max(2, int(round(2.8 * scale)))
    else:  # "active" (listening Siri aura)
        bloom_alpha = 0.72 + 0.20 * breath
        bloom_width = max(10, int(round(15 * scale)))
        bloom_blur = 14.0 * scale
        rim_alpha = 1.0
        rim_width = max(3, int(round(3.0 * scale)))

    # 1. Soft inward ambient Siri edge bloom
    inner_mask = Image.new("L", (width, height), 0)
    idraw = ImageDraw.Draw(inner_mask)
    idraw.rounded_rectangle(
        [1, 1, width - 2, height - 2],
        radius=corner_radius,
        outline=int(255 * bloom_alpha),
        width=bloom_width,
    )
    inner_mask = inner_mask.filter(ImageFilter.GaussianBlur(radius=bloom_blur))

    bloom_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bloom_layer.paste(grad_rgba, (0, 0), inner_mask)
    base = Image.alpha_composite(base, bloom_layer)

    # 2. Razor-sharp 2x-like glowing outer Siri perimeter rim
    rim_mask = Image.new("L", (width, height), 0)
    rdraw = ImageDraw.Draw(rim_mask)
    rdraw.rounded_rectangle(
        [0, 0, width - 1, height - 1],
        radius=corner_radius,
        outline=int(255 * rim_alpha),
        width=rim_width,
    )
    # Tiny feather for anti-aliased optical softness
    rim_mask = rim_mask.filter(ImageFilter.GaussianBlur(radius=0.6 * scale))

    rim_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    rim_layer.paste(grad_rgba, (0, 0), rim_mask)
    base = Image.alpha_composite(base, rim_layer)

    # 3. Delicate inner specular white-gold hairline on active listening for Apple polish
    if mode in ("active", "thinking"):
        spec_rim = ImageDraw.Draw(base)
        inset = max(1, int(round(1.5 * scale)))
        spec_rim.rounded_rectangle(
            [inset, inset, width - 1 - inset, height - 1 - inset],
            radius=max(2, corner_radius - inset),
            outline=(254, 243, 199, 68),
            width=1,
        )

    return base


class KumariAuraCache:
    """Pre-caches 24-frame Siri perimeter aura loops once at startup for <2% CPU playback."""

    def __init__(
        self,
        width: int,
        height: int,
        footer_height: int = 40,
        corner_radius: int = 10,
        scale: float = 1.0,
        frame_count: int = 24,
    ) -> None:
        self.width = width
        self.height = height
        self.frame_count = frame_count

        self.idle_pil: list[Image.Image] = [
            render_aura_frame(
                width, height, i / frame_count, mode="idle",
                footer_height=footer_height, corner_radius=corner_radius, scale=scale,
            )
            for i in range(frame_count)
        ]
        self.active_pil: list[Image.Image] = [
            render_aura_frame(
                width, height, i / frame_count, mode="active",
                footer_height=footer_height, corner_radius=corner_radius, scale=scale,
            )
            for i in range(frame_count)
        ]
        self.thinking_pil: list[Image.Image] = [
            render_aura_frame(
                width, height, i / frame_count, mode="thinking",
                footer_height=footer_height, corner_radius=corner_radius, scale=scale,
            )
            for i in range(frame_count)
        ]
        self.halted_pil: Image.Image = render_aura_frame(
            width, height, 0.0, mode="halted",
            footer_height=footer_height, corner_radius=corner_radius, scale=scale,
        )

        # Tk PhotoImages (populated lazily via attach_tk() on main thread)
        self.idle_tk: list[object] = []
        self.active_tk: list[object] = []
        self.thinking_tk: list[object] = []
        self.halted_tk: Optional[object] = None

    def build_tk_images(self) -> None:
        """Convert pre-rendered Pillow RGBA frames to ImageTk.PhotoImage on the Tk thread."""
        from PIL import ImageTk

        self.idle_tk = [ImageTk.PhotoImage(im) for im in self.idle_pil]
        self.active_tk = [ImageTk.PhotoImage(im) for im in self.active_pil]
        self.thinking_tk = [ImageTk.PhotoImage(im) for im in self.thinking_pil]
        self.halted_tk = ImageTk.PhotoImage(self.halted_pil)

    def get_tk_frame(self, mode: str, frame_idx: int) -> Optional[object]:
        if mode == "halted":
            return self.halted_tk
        if mode == "active" and self.active_tk:
            return self.active_tk[frame_idx % self.frame_count]
        if mode == "thinking" and self.thinking_tk:
            return self.thinking_tk[frame_idx % self.frame_count]
        if self.idle_tk:
            return self.idle_tk[frame_idx % self.frame_count]
        return None


def _draw_mini_third_eye(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    half_w: float,
    half_h: float,
    outer_col: tuple[int, int, int, int],
    core_col: tuple[int, int, int, int],
) -> None:
    """Crisp sacred Agni Chakshu spark centered inside the Siri orb."""
    pts: list[tuple[float, float]] = []
    steps = 16
    for i in range(steps + 1):
        t = i / steps
        w = math.sin(math.pi * (t ** 0.85))
        pts.append((cx + half_w * w, cy - half_h + (2.0 * half_h) * t))
    for i in range(steps, -1, -1):
        t = i / steps
        w = math.sin(math.pi * (t ** 0.85))
        pts.append((cx - half_w * w, cy - half_h + (2.0 * half_h) * t))
    draw.polygon(pts, fill=outer_col)

    ir_x = half_w * 0.44
    ir_y = half_h * 0.42
    draw.ellipse([cx - ir_x, cy - ir_y, cx + ir_x, cy + ir_y], fill=core_col)


def render_siri_orb(
    phase: float,
    rms_level: float = 0.0,
    state: str = "idle",
    size: int = 36,
    bg_rgb: tuple[int, int, int] = BG_STAGE_RGB,
) -> Image.Image:
    """Render one 2x-supersampled Apple Intelligence Siri x Kumari audio-reactive orb.

    Args:
        phase: Continuous angle/time phase in radians (or cycles scaled by `2*pi`).
        rms_level: Normalized microphone energy `0.0..1.0`.
        state: `"idle"`, `"listening"`, `"transcribing"`, or `"halted"`.
        size: Output pixel width/height (square).
        bg_rgb: Background surface behind the orb for clean seamless compositing.
    """
    ss = 2
    s = size * ss
    cx = s * 0.5
    cy = s * 0.5
    rms = max(0.0, min(1.0, float(rms_level)))

    canvas = Image.new("RGBA", (s, s), (*bg_rgb, 255))

    if state == "halted":
        r = s * 0.37
        d = ImageDraw.Draw(canvas)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(42, 12, 18, 255), outline=(220, 38, 38, 240), width=max(2, ss * 2))
        sq = s * 0.14
        d.rounded_rectangle([cx - sq, cy - sq, cx + sq, cy + sq], radius=ss * 2, fill=(252, 165, 165, 255))
        return canvas.resize((size, size), Image.Resampling.LANCZOS)

    # Energy-driven orb breathing & expansion
    if state == "listening":
        pulse = 0.90 + 0.14 * math.sin(phase * 1.8) + 0.24 * rms
        glow_boost = 1.0 + 0.45 * rms
        speed = 1.65
    elif state == "transcribing":
        pulse = 0.95 + 0.08 * math.sin(phase * 3.0)
        glow_boost = 1.25
        speed = 2.65
    else:
        pulse = 0.88 + 0.05 * math.sin(phase * 0.9)
        glow_boost = 0.72
        speed = 0.55

    outer_r = min(s * 0.46, s * 0.36 * pulse)

    # Layer 1: Dark velvet orb core silhouette
    d_base = ImageDraw.Draw(canvas)
    core_r = outer_r * 0.98
    d_base.ellipse(
        [cx - core_r, cy - core_r, cx + core_r, cy + core_r],
        fill=(28, 10, 16, 255),
    )

    # Layer 2: Soft translucent Apple Siri layered petals (Kumari palette)
    petals = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    pd = ImageDraw.Draw(petals)

    if state == "transcribing":
        palette = [
            (250, 204, 21),  # Temple Gold
            (249, 115, 22),  # Kumkum Saffron
            (254, 243, 199), # Luminous Ivory Gold
            (225, 29, 72),   # Sindoor Crimson
        ]
    else:
        palette = [
            (225, 29, 72),   # Sindoor Crimson
            (249, 115, 22),  # Kumkum Vermilion
            (250, 204, 21),  # Temple Gold
            (251, 113, 133), # Lotus Rose
        ]

    orbit = outer_r * (0.30 if state != "listening" else (0.32 + 0.14 * rms))
    p_rx = outer_r * (0.58 if state == "idle" else (0.62 + 0.12 * rms))
    p_ry = outer_r * (0.40 if state == "idle" else (0.44 + 0.10 * rms))
    base_alpha = int(min(235, 138 * glow_boost))

    for idx, rgb in enumerate(palette):
        ang = phase * speed + idx * (math.pi * 0.5)
        ox = cx + math.cos(ang) * orbit
        oy = cy + math.sin(ang) * orbit
        # Draw tilted translucent petal ellipse on small overlay
        pd.ellipse(
            [ox - p_rx, oy - p_ry, ox + p_rx, oy + p_ry],
            fill=(*rgb, base_alpha),
        )

    # Smooth optical blend of glowing petals
    petals = petals.filter(ImageFilter.GaussianBlur(radius=s * 0.085))
    canvas = Image.alpha_composite(canvas, petals)

    # Layer 3: Crisp luminous rim ring (subtle gold-crimson Siri glass sphere edge)
    rim_layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim_layer)
    rim_col = (
        (253, 224, 71, 220)
        if state == "transcribing"
        else (251, 191, 36, int(min(240, 125 + 95 * rms)))
        if state == "listening"
        else (212, 175, 55, 145)
    )
    rd.ellipse(
        [cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r],
        outline=rim_col,
        width=max(2, int(ss * (1.2 if state == "idle" else 1.6))),
    )
    canvas = Image.alpha_composite(canvas, rim_layer)

    # Layer 4: Centered sacred Agni Chakshu spark inside the Siri orb
    sd = ImageDraw.Draw(canvas)
    spark_scale = 1.0 + (0.24 * rms if state == "listening" else 0.06 * math.sin(phase * 2.0))
    _draw_mini_third_eye(
        sd,
        cx,
        cy,
        half_w=s * 0.095 * spark_scale,
        half_h=s * 0.195 * spark_scale,
        outer_col=(254, 243, 199, 250),
        core_col=(225, 29, 72, 255) if state != "transcribing" else (249, 115, 22, 255),
    )

    return canvas.resize((size, size), Image.Resampling.LANCZOS)
