#!/usr/bin/env python3
"""
CoreSec Linux brand asset generator.

Reads the REAL supplied CoreSec logo (branding/source/coresec-logo-original.png)
and derives every brand asset from it. No replacement logo is invented.

Run: python3 scripts/assets/generate_brand_assets.py
Requires: Pillow, numpy (installed in the WSL build environment).
"""
from __future__ import annotations

import math
import random
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
SRC_LOGO = ROOT / "branding" / "source" / "coresec-logo-original.png"
DERIVED = ROOT / "branding" / "derived"
WALLPAPERS = ROOT / "wallpapers" / "static"
ICON_THEME = ROOT / "icons" / "CoreSec"
CURSOR_SRC = ROOT / "animations" / "cursor-src"
BOOT = ROOT / "branding" / "boot"
SDDM = ROOT / "themes" / "sddm" / "coresec"
APP_SRC = ROOT / "applications" / "icons"

FONTS = {
    "space": ROOT / "branding" / "fonts" / "SpaceGrotesk.ttf",
    "inter": ROOT / "branding" / "fonts" / "Inter.ttf",
    "mono": ROOT / "branding" / "fonts" / "JetBrainsMono.ttf",
}

# Brand palette
BLACK = (5, 5, 5)
WHITE = (255, 255, 255)
PURPLE = (139, 92, 246)
PURPLE_LIGHT = (185, 167, 255)
VIOLET = (192, 132, 252)
GREEN = (57, 255, 20)
GREEN_SOFT = (124, 255, 110)
CHARCOAL = (17, 17, 17)
INK = (12, 10, 20)
MUTED = (161, 161, 170)


def ensure_dirs() -> None:
    for d in (DERIVED, WALLPAPERS, ICON_THEME, CURSOR_SRC, BOOT, SDDM, APP_SRC):
        d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
def font(kind: str, size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS[kind]), size)
    try:
        axes = f.get_variation_axes()
        values = []
        for axis in axes:
            name = axis.get("name", b"")
            if isinstance(name, bytes):
                name = name.decode("utf-8", "ignore")
            if "weight" in name.lower():
                values.append(float(weight))
            elif "optical" in name.lower() or "opsz" in name.lower():
                values.append(float(min(32, max(14, size * 0.6))))
            elif "italic" in name.lower():
                values.append(0.0)
            else:
                values.append(float(axis.get("default", 0)))
        if values:
            f.set_variation_by_axes(values)
    except Exception:
        pass
    return f


def text_width(fnt: ImageFont.FreeTypeFont, text: str, tracking: float = 0) -> float:
    return sum(fnt.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


def draw_tracked(draw: ImageDraw.ImageDraw, xy, text, fnt, fill, tracking=0.0, anchor="l"):
    x, y = xy
    w = text_width(fnt, text, tracking)
    if anchor == "m":
        x -= w / 2
    elif anchor == "r":
        x -= w
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill, anchor="ls")
        x += fnt.getlength(ch) + tracking
    return w


# ---------------------------------------------------------------------------
# Real logo derivation
# ---------------------------------------------------------------------------
def derive_logo():
    """Remove the supplied logo's white background and create a light lockup variant."""
    rgb = np.asarray(Image.open(SRC_LOGO).convert("RGB")).astype(np.float32)
    mn = rgb.min(axis=2)
    alpha = np.clip(1.0 - mn / 255.0, 0.0, 1.0)
    alpha[alpha < 0.045] = 0.0
    alpha[alpha > 0.965] = 1.0
    un = (rgb - 255.0 * (1.0 - alpha[..., None])) / np.maximum(alpha[..., None], 1e-4)
    un = np.clip(un, 0, 255)

    # Locate the emblem vs wordmark by the horizontal whitespace gap.
    rows = np.where((alpha > 0.35).sum(axis=1) > 0)[0]
    gaps = np.diff(rows)
    split_idx = int(np.argmax(gaps))
    split_row = int(rows[split_idx]) + 1
    gap_size = int(gaps[split_idx])
    if gap_size < 3:  # safety fallback based on the supplied artwork geometry
        split_row = int(round(alpha.shape[0] * 0.545))
    print(f"[logo] source={alpha.shape[1]}x{alpha.shape[0]} split_row={split_row} gap={gap_size}")

    # Color variant (transparent, original navy + cyan)
    color = np.dstack([un, alpha * 255.0]).round().astype(np.uint8)
    Image.fromarray(color, "RGBA").save(DERIVED / "coresec-logo-color.png")

    # Light variant: emblem keeps its original colors; wordmark becomes white.
    light_rgb = un.copy()
    light_rgb[split_row:, :, :] = np.array([245, 243, 255], dtype=np.float32)
    light = np.dstack([light_rgb, alpha * 255.0]).round().astype(np.uint8)
    light_img = Image.fromarray(light, "RGBA")
    light_img.save(DERIVED / "coresec-logo-light.png")

    # Emblem-only crop (top region, same pixels as actual logo emblem).
    a_top = alpha[: max(1, split_row - 2)]
    ys, xs = np.where(a_top > 0.15)
    x0, x1 = max(0, xs.min() - 2), min(alpha.shape[1], xs.max() + 3)
    y0, y1 = max(0, ys.min() - 2), min(alpha.shape[0], ys.max() + 3)
    color_img = Image.fromarray(color, "RGBA")
    light_img.crop((x0, y0, x1, y1)).save(DERIVED / "coresec-emblem-light.png")
    color_img.crop((x0, y0, x1, y1)).save(DERIVED / "coresec-emblem-color.png")

    # Original supplied file (untouched) is also placed at the installed branding path later.
    return {
        "split_row": split_row,
        "light": light_img,
        "color": color_img,
        "emblem": Image.open(DERIVED / "coresec-emblem-light.png").convert("RGBA"),
        "emblem_color": Image.open(DERIVED / "coresec-emblem-color.png").convert("RGBA"),
    }


# ---------------------------------------------------------------------------
# Numpy compositing helpers
# ---------------------------------------------------------------------------
def to_arr(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("RGB")).astype(np.float32)


def over(arr: np.ndarray, rgba: Image.Image, blur: float = 0.0, strength: float = 1.0) -> np.ndarray:
    """Alpha-over composite an RGBA image onto a float RGB array."""
    if rgba.mode != "RGBA":
        rgba = rgba.convert("RGBA")
    a_img = rgba.getchannel("A")
    if blur > 0:
        a_img = a_img.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(a_img).astype(np.float32) / 255.0 * strength
    src = np.asarray(rgba.convert("RGB")).astype(np.float32)
    return src * a[..., None] + arr * (1.0 - a[..., None])


def screen(arr: np.ndarray, rgba: Image.Image, blur: float = 0.0, strength: float = 1.0) -> np.ndarray:
    """Screen-blend an RGBA image (good for glows and light)."""
    if rgba.mode != "RGBA":
        rgba = rgba.convert("RGBA")
    a_img = rgba.getchannel("A")
    if blur > 0:
        a_img = a_img.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(a_img).astype(np.float32) / 255.0
    src = np.asarray(rgba.convert("RGB")).astype(np.float32) * a[..., None] * strength
    src = np.clip(src, 0, 255)
    return 255.0 - (255.0 - arr) * (1.0 - src / 255.0)


def add_radial(arr: np.ndarray, cx: float, cy: float, rx: float, ry: float, color, strength: float, power: float = 1.0) -> None:
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    g = np.exp(-d * 1.8) ** power * strength
    add = g[..., None] * np.array(color, dtype=np.float32)[None, None, :]
    arr[:] = 255.0 - (255.0 - arr) * (1.0 - np.clip(add, 0, 255) / 255.0)


def vignette(arr: np.ndarray, strength: float = 0.55, power: float = 2.2) -> np.ndarray:
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    x = (xx - w / 2) / (w / 2)
    y = (yy - h / 2) / (h / 2)
    r = np.sqrt(x * x + y * y) / math.sqrt(2)
    v = 1.0 - strength * np.clip(r, 0, 1) ** power
    return arr * v[..., None]


def grain(arr: np.ndarray, amount: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = rng.normal(0, amount, (arr.shape[0], arr.shape[1], 1)).astype(np.float32)
    return np.clip(arr + n, 0, 255)


def save(arr: np.ndarray, path: Path, quality: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(np.clip(arr, 0, 255).round().astype(np.uint8), "RGB")
    if path.suffix.lower() in (".jpg", ".jpeg"):
        img.save(path, quality=quality or 92, subsampling=0, optimize=True)
    else:
        img.save(path, optimize=True)
    print(f"[asset] {path.relative_to(ROOT)} {img.size[0]}x{img.size[1]} {path.stat().st_size/1024:.0f} KiB")


def rotated_ellipse_points(cx, cy, rx, ry, angle_deg, t0=0.0, t1=2 * math.pi, n=260):
    pts = []
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / n
        x = rx * math.cos(t)
        y = ry * math.sin(t)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


def draw_glow_polyline(arr: np.ndarray, pts, color, width=3, glow=18, strength=0.8, glow_strength=0.7):
    layer = Image.new("RGBA", (arr.shape[1], arr.shape[0]), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.line([(int(x), int(y)) for x, y in pts], fill=color + (255,), width=width, joint="curve")
    arr = screen(arr, layer, blur=glow, strength=glow_strength)
    arr = screen(arr, layer, blur=0.6, strength=strength)
    return arr


def compose_logo(arr_img: Image.Image, logo_rgba: Image.Image, center_xy, width: int, glow_color=PURPLE,
                 glow_strength=0.65, glow_blur=46) -> None:
    """Composite actual CoreSec logo with a soft colored glow onto an RGBA/RGB PIL image in-place."""
    w, h = logo_rgba.size
    new_h = max(1, int(round(h * width / w)))
    logo = logo_rgba.resize((width, new_h), Image.Resampling.LANCZOS)
    x = int(round(center_xy[0] - width / 2))
    y = int(round(center_xy[1] - new_h / 2))

    # Soft glow layer from the logo's alpha
    glow = Image.new("RGBA", arr_img.size, (0, 0, 0, 0))
    alpha = logo.getchannel("A").point(lambda v: int(v * 0.9))
    solid = Image.new("RGBA", logo.size, glow_color + (0,))
    solid.putalpha(alpha)
    glow.paste(solid, (x, y), solid)
    glow = glow.filter(ImageFilter.GaussianBlur(glow_blur))
    if glow_strength > 0:
        # screen onto base image
        # screen-blend the glow using its alpha (black outside the glow, never a full-screen tint)
        base = arr_img.convert("RGB")
        glow_a = glow.getchannel("A").point(lambda v: int(v * glow_strength))
        masked_glow = Image.new("RGB", glow.size, (0, 0, 0))
        masked_glow.paste(Image.new("RGB", glow.size, glow_color), (0, 0), glow_a)
        scr = ImageChops.screen(base, masked_glow)
        arr_img.paste(scr, (0, 0))
    arr_img.paste(logo, (x, y), logo)


def gradient_layer(size, c0, c1, horizontal=True) -> Image.Image:
    w, h = size
    if horizontal:
        g = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
        arr = np.array(c0, np.float32)[None, None, :] * (1 - g) + np.array(c1, np.float32)[None, None, :] * g
        arr = np.repeat(arr, h, axis=0)
    else:
        g = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        arr = np.array(c0, np.float32)[None, None, :] * (1 - g) + np.array(c1, np.float32)[None, None, :] * g
        arr = np.repeat(arr, w, axis=1)
    return Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")


# ---------------------------------------------------------------------------
# Wallpapers
# ---------------------------------------------------------------------------
def wallpaper_minimal(logo, W=2560, H=1440):
    arr = np.zeros((H, W, 3), np.float32)
    arr[:] = np.array([5, 5, 7], np.float32)
    add_radial(arr, W * 0.5, H * 0.43, W * 0.52, H * 0.60, (72, 38, 150), 0.34)
    add_radial(arr, W * 0.53, H * 0.42, W * 0.25, H * 0.34, (130, 84, 246), 0.12)
    add_radial(arr, W * 0.82, H * 0.82, W * 0.25, H * 0.28, (25, 170, 45), 0.055)
    arr = vignette(arr, 0.62, 2.4)

    cx, cy = W // 2, int(H * 0.46)
    # thin orbital arcs (premium, subtle)
    arc_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(arc_layer)
    for r, col, a0, a1, wdt in [
        (600, PURPLE + (95,), 200, 338, 2),
        (680, PURPLE_LIGHT + (55,), 208, 322, 1),
        (805, GREEN + (85,), 232, 300, 2),
    ]:
        box = [cx - r, cy - r, cx + r, cy + r]
        d.arc(box, a0, a1, fill=col, width=wdt)
    arr = screen(arr, arc_layer, blur=10, strength=0.55)
    arr = screen(arr, arc_layer, blur=0.5, strength=0.8)

    # tiny constellation dots
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    rng = random.Random(41)
    for _ in range(34):
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(720, 1120)
        x = cx + math.cos(ang) * rad * 1.15
        y = cy + math.sin(ang) * rad * 0.72
        if 90 < x < W - 90 and 90 < y < H - 90:
            col = GREEN if rng.random() < 0.28 else PURPLE_LIGHT
            rr = rng.choice([2, 2, 3, 4])
            dd.ellipse((x - rr, y - rr, x + rr, y + rr), fill=col + (rng.randint(70, 170),))
    arr = screen(arr, dots, blur=1.6, strength=0.7)

    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGB")
    # logo actual light lockup
    compose_logo(base, logo["light"], (cx, cy - 30), 580, glow_color=PURPLE, glow_strength=0.55, glow_blur=54)
    d = ImageDraw.Draw(base)
    f_small = font("mono", 25, 500)
    f_tag = font("space", 54, 400)
    f_tiny = font("mono", 20, 400)
    draw_tracked(d, (cx, cy - 372), "CORESEC LINUX", f_small, (185, 167, 255), tracking=12, anchor="m")
    d.line([(cx - 54, cy - 398), (cx + 54, cy - 398)], fill=GREEN + (255,), width=3)
    draw_tracked(d, (cx, cy + 380), "Protecting What Matters.", f_tag, (244, 241, 255), tracking=1.5, anchor="m")
    draw_tracked(d, (cx, H - 70), "ARCH LINUX BASE   •   CORESEC SOLUTIONS", f_tiny, (150, 145, 170), tracking=5, anchor="m")
    out = grain(to_arr(base), 1.25, 101)
    save(out, WALLPAPERS / "coresec-minimal.png")


def wallpaper_neon_abstract(logo, W=2560, H=1440):
    arr = np.zeros((H, W, 3), np.float32)
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    arr[:] = np.array([7, 6, 13], np.float32) * (1 - yy) + np.array([14, 8, 27], np.float32) * yy
    add_radial(arr, W * 0.25, H * 0.72, W * 0.55, H * 0.6, (88, 40, 190), 0.30)
    add_radial(arr, W * 0.78, H * 0.25, W * 0.45, H * 0.55, (30, 130, 70), 0.14)
    add_radial(arr, W * 0.55, H * 0.48, W * 0.3, H * 0.35, (160, 80, 255), 0.10)

    xs = np.arange(0, W + 1, 10, dtype=np.float32)
    ribbons = [
        # base, amp, freq, phase, slope, w0, w1, wfreq, color_a, color_b, strength
        (1030, 210, 1.25, 0.55, -0.155, 110, 55, 1.6, (86, 46, 210), (196, 95, 255), 0.95),
        (1110, 150, 1.55, 2.25, -0.185, 42, 26, 2.1, (139, 92, 246), (192, 132, 252), 0.85),
        (1140, 120, 1.9, 4.1, -0.205, 16, 10, 2.7, (205, 180, 255), (139, 92, 246), 0.75),
        (1010, 190, 1.35, 1.05, -0.16, 9, 6, 3.1, (57, 255, 20), (100, 255, 160), 0.72),
        (880, 140, 0.95, 3.5, -0.13, 22, 15, 2.2, (120, 60, 240), (70, 220, 110), 0.35),
    ]
    for base, amp, freq, phase, slope, w0, w1, wfreq, ca, cb, strength in ribbons:
        top, bot, mid = [], [], []
        for x in xs:
            t = x / W
            yc = base + amp * math.sin(2 * math.pi * freq * t + phase) + slope * x + 60 * math.sin(2 * math.pi * 0.7 * t + phase * 2)
            half = max(1.0, (w0 + w1 * math.sin(2 * math.pi * wfreq * t + phase * 1.7)) / 2)
            top.append((x, yc - half))
            bot.append((x, yc + half))
            mid.append((x, yc))
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).polygon(top + bot[::-1], fill=255)
        # gradient along x; colorize and use mask for premultiplied-style glow layers
        grad = gradient_layer((W, H), ca, cb, horizontal=True).convert("RGB")
        rgba = grad.convert("RGBA")
        rgba.putalpha(mask)
        arr = screen(arr, rgba, blur=85, strength=0.50 * strength)
        arr = screen(arr, rgba, blur=22, strength=0.38 * strength)
        arr = screen(arr, rgba, blur=1.2, strength=0.55 * strength)
        highlight = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(highlight)
        accent = (240, 235, 255, 200) if ca[0] < 200 else (225, 255, 220, 190)
        hd.line([(int(x), int(y)) for x, y in mid], fill=accent, width=2, joint="curve")
        arr = screen(arr, highlight, blur=9, strength=0.9 * strength)
        arr = screen(arr, highlight, blur=0.6, strength=0.7 * strength)

    # bokeh particles along ribbons
    bokeh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bokeh)
    rng = random.Random(77)
    for _ in range(150):
        x = rng.uniform(0, W)
        t = x / W
        yc = 1040 + 190 * math.sin(2 * math.pi * 1.25 * t + 0.55) - 0.155 * x
        y = yc + rng.gauss(0, 150)
        r = rng.choice([2, 2, 3, 4, 5, 7])
        col = GREEN if rng.random() < 0.30 else VIOLET
        bd.ellipse((x - r, y - r, x + r, y + r), fill=col + (rng.randint(35, 110),))
    arr = screen(arr, bokeh, blur=2.0, strength=0.65)

    arr = vignette(arr, 0.50, 2.0)
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    compose_logo(base, logo["light"], (W - 360, H - 210), 250, glow_color=PURPLE, glow_strength=0.35, glow_blur=36)
    d = ImageDraw.Draw(base)
    f = font("mono", 21, 400)
    d.line([(W - 805, H - 100), (W - 518, H - 100)], fill=PURPLE + (200,), width=2)
    draw_tracked(d, (W - 805, H - 82), "CORESEC LINUX", f, (216, 208, 240), tracking=7)
    draw_tracked(d, (W - 518, H - 82), "PROTECTING WHAT MATTERS.", f, (168, 160, 190), tracking=3)
    out = grain(to_arr(base), 1.5, 202)
    save(out, WALLPAPERS / "coresec-neon-abstract.png")


def gradient_text(text, fnt, c0, c1, tracking=0.0):
    """Return an RGBA image of text with horizontal gradient fill."""
    tmp = Image.new("RGBA", (10, 10))
    dd = ImageDraw.Draw(tmp)
    w = int(text_width(fnt, text, tracking)) + 8
    asc, desc = fnt.getmetrics()
    h = asc + desc + 12
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    x = 2
    for ch in text:
        md.text((x, asc + 2), ch, font=fnt, fill=255, anchor="ls")
        x += fnt.getlength(ch) + tracking
    grad = gradient_layer((w, h), c0, c1, horizontal=True).convert("RGB")
    out = grad.convert("RGBA")
    out.putalpha(mask)
    return out


def wallpaper_orbital(logo, W=2560, H=1440):
    arr = np.zeros((H, W, 3), np.float32)
    arr[:] = np.array([5, 5, 8], np.float32)
    add_radial(arr, W * 0.72, H * 0.50, W * 0.40, H * 0.58, (74, 38, 150), 0.42)
    add_radial(arr, W * 0.71, H * 0.50, W * 0.22, H * 0.36, (139, 92, 246), 0.18)
    add_radial(arr, W * 0.93, H * 0.80, W * 0.22, H * 0.28, (30, 180, 60), 0.10)
    arr = vignette(arr, 0.55, 2.2)

    cx, cy = int(W * 0.71), int(H * 0.50)
    # subtle dot grid behind text block
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for gy in range(130, 760, 44):
        for gx in range(140, 1080, 44):
            fade = max(0.0, 1.0 - (gx - 140) / 1000.0)
            gd.ellipse((gx, gy, gx + 3, gy + 3), fill=(185, 167, 255, int(38 * fade)))
    arr = screen(arr, grid, blur=0.4, strength=0.8)

    # Orbital rings around the CoreSec emblem
    rings = [
        (540, 540, -24, 0, 2 * math.pi, PURPLE + (190,), 3, 18, 0.85),
        (610, 470, 32, 0.35, 1.75 * math.pi, PURPLE_LIGHT + (120,), 2, 14, 0.6),
        (700, 430, -38, -0.15, 1.55 * math.pi, VIOLET + (115,), 2, 16, 0.55),
        (790, 590, -16, 0.85, 1.85 * math.pi, GREEN + (185,), 3, 18, 0.8),
        (900, 690, -16, 1.2, 1.5 * math.pi, PURPLE + (70,), 2, 20, 0.45),
    ]
    for rx, ry, ang, t0, t1, col, width, glow, strength in rings:
        pts = rotated_ellipse_points(cx, cy, rx, ry, ang, t0, t1, 420)
        arr = draw_glow_polyline(arr, pts, col[:3], width=width, glow=glow, strength=col[3] / 255.0 * 0.9, glow_strength=strength)

    # orbit nodes
    nodes = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    nd = ImageDraw.Draw(nodes)
    node_specs = [(cx + 500, cy - 210, GREEN, 10), (cx - 380, cy + 330, PURPLE_LIGHT, 8), (cx + 190, cy - 520, (230, 225, 255), 6),
                  (cx - 560, cy - 130, PURPLE, 7), (cx + 520, cy + 360, GREEN, 5)]
    for nx, ny, col, rr in node_specs:
        nd.ellipse((nx - rr * 2.6, ny - rr * 2.6, nx + rr * 2.6, ny + rr * 2.6), fill=col + (50,))
        nd.ellipse((nx - rr, ny - rr, nx + rr, ny + rr), fill=col + (255,))
    arr = screen(arr, nodes, blur=12, strength=0.7)
    arr = screen(arr, nodes, blur=0.7, strength=1.0)

    # faint stars
    stars = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    rng = random.Random(303)
    for _ in range(110):
        x, y = rng.uniform(1000, W - 80), rng.uniform(60, H - 80)
        if math.hypot(x - cx, y - cy) < 330:
            continue
        rr = rng.choice([1, 1, 2, 2, 3])
        col = GREEN if rng.random() < 0.2 else (230, 225, 255)
        sd.ellipse((x - rr, y - rr, x + rr, y + rr), fill=col + (rng.randint(40, 150),))
    arr = screen(arr, stars, blur=0.7, strength=0.75)

    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    # Actual CoreSec lockup in the ring centre
    compose_logo(base, logo["light"], (cx, cy), 430, glow_color=PURPLE, glow_strength=0.55, glow_blur=48)

    # Left brand typography
    d = ImageDraw.Draw(base)
    f_kicker = font("mono", 27, 500)
    f_tiny = font("mono", 21, 400)
    f_sub = font("space", 37, 400)

    d.ellipse((150, 360, 166, 376), fill=GREEN + (255,))
    draw_tracked(d, (190, 378), "CORESEC LINUX", f_kicker, (190, 174, 255), tracking=10)
    # gradient headline
    head1 = gradient_text("Built for", font("space", 126, 700), (255, 255, 255), (221, 212, 255), tracking=-2)
    head2 = gradient_text("clarity.", font("space", 126, 700), (192, 132, 252), (57, 255, 20), tracking=-2)
    base.paste(head1, (136, 430), head1)
    base.paste(head2, (136, 566), head2)
    d = ImageDraw.Draw(base)
    d.line([(146, 748), (250, 748)], fill=GREEN + (255,), width=4)
    d.text((140, 792), "A focused Arch Linux desktop", font=f_sub, fill=(235, 230, 250))
    d.text((140, 842), "crafted by CoreSec Solutions.", font=f_sub, fill=(170, 162, 195))
    draw_tracked(d, (146, 986), "ARCH LINUX   /   KDE PLASMA   /   CORESEC", f_tiny, (145, 138, 170), tracking=4.5)
    draw_tracked(d, (146, 1026), "Protecting What Matters.", f_kicker, (210, 203, 232), tracking=2)

    out = grain(to_arr(base), 1.35, 303)
    save(out, WALLPAPERS / "coresec-orbital.jpg", quality=93)


def wallpaper_professional_light(logo, W=2560, H=1440):
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    xx = np.linspace(0, 1, W, dtype=np.float32)[None, :, None]
    arr = np.zeros((H, W, 3), np.float32)
    arr[:] = np.array([251, 250, 255], np.float32) * (1 - yy) + np.array([237, 232, 251], np.float32) * yy
    # soft tinted orbs
    add_radial(arr, W * 0.84, H * 0.22, W * 0.42, H * 0.55, (150, 115, 255), 0.20)
    add_radial(arr, W * 0.92, H * 0.88, W * 0.32, H * 0.42, (80, 230, 100), 0.10)
    add_radial(arr, W * 0.12, H * 0.10, W * 0.34, H * 0.45, (255, 255, 255), 0.55)

    # delicate dot grid top-right
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    for gy in range(90, 520, 36):
        for gx in range(1500, W - 60, 36):
            dd.ellipse((gx, gy, gx + 3, gy + 3), fill=(90, 60, 170, 46))
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    base.alpha_composite(dots)

    # clean glass ribbons on the right
    ribbons = [
        ([(1560, -40), (1920, -40), (1100, H + 60), (800, H + 60)], (109, 66, 224, 44), 0),
        ([(1860, -40), (1960, -40), (1160, H + 60), (1080, H + 60)], (139, 92, 246, 70), 0),
        ([(2290, -40), (2340, -40), (1500, H + 60), (1450, H + 60)], (57, 255, 20, 150), 0),
        ([(2140, -40), (2152, -40), (1312, H + 60), (1300, H + 60)], (23, 20, 42, 70), 0),
    ]
    for pts, col, _ in ribbons:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon(pts, fill=col)
        base.alpha_composite(layer)

    # concentric thin technology rings on right
    ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rcx, rcy = 2030, 690
    for r, col, ang0, ang1, wdt in [
        (430, PURPLE + (65,), 0, 360, 2), (490, PURPLE + (46,), -50, 240, 2),
        (560, (20, 20, 40, 46), 0, 360, 1), (640, GREEN + (150,), 150, 250, 5),
        (640, PURPLE + (42,), 250, 510, 2),
    ]:
        rd.ellipse((rcx - r, rcy - r, rcx + r, rcy + r), outline=col, width=wdt)
    rd.arc((rcx - 640, rcy - 640, rcx + 640, rcy + 640), 150, 250, fill=GREEN + (190,), width=5)
    rd.ellipse((rcx - 8, rcy - 8, rcx + 8, rcy + 8), fill=PURPLE + (220,))
    base.alpha_composite(ring)
    # nodes on ring
    nd = ImageDraw.Draw(base)
    for ang, col, rr in [(205, GREEN, 10), (330, PURPLE, 9), (65, PURPLE, 7), (140, PURPLE, 6)]:
        nx = rcx + 490 * math.cos(math.radians(ang))
        ny = rcy + 490 * math.sin(math.radians(ang))
        nd.ellipse((nx - rr, ny - rr, nx + rr, ny + rr), fill=col + (230,))

    # Actual color logo + typography
    compose_logo(base, logo["color"], (520, 610), 560, glow_color=(139, 92, 246), glow_strength=0.15, glow_blur=50)
    d = ImageDraw.Draw(base)
    f_kick = font("mono", 27, 600)
    f_tag = font("space", 58, 500)
    f_body = font("space", 32, 400)
    f_tiny = font("mono", 21, 400)
    d.line([(140, 300), (200, 300)], fill=PURPLE + (255,), width=5)
    draw_tracked(d, (222, 312), "CORESEC LINUX", f_kick, (80, 52, 165), tracking=10)
    draw_tracked(d, (140, 980), "Protecting What Matters.", f_tag, (24, 20, 48), tracking=0.5)
    d.text((144, 1062), "A calm, professional Arch Linux desktop.", font=f_body, fill=(76, 68, 104))
    draw_tracked(d, (144, H - 96), "ARCH LINUX   •   KDE PLASMA   •   CORESEC SOLUTIONS", f_tiny, (105, 95, 135), tracking=4.5)

    # fine frame border + corner accents
    d.rounded_rectangle((44, 44, W - 44, H - 44), radius=26, outline=(40, 30, 80, 40), width=2)
    d.line([(44, 150), (44, 44), (150, 44)], fill=PURPLE + (210,), width=5)
    d.line([(W - 150, H - 44), (W - 44, H - 44), (W - 44, H - 150)], fill=GREEN + (220,), width=5)

    out = grain(to_arr(base.convert("RGB")), 0.9, 404)
    save(out, WALLPAPERS / "coresec-professional-light.png")


def wallpaper_letter_rain(logo, W=2560, H=1440):
    arr = np.zeros((H, W, 3), np.float32)
    arr[:] = np.array([5, 5, 8], np.float32)
    add_radial(arr, W * 0.5, H * 0.5, W * 0.5, H * 0.6, (60, 30, 130), 0.20)
    rng = random.Random(909)
    glyphs = "CORESECOSARCHLINUX01ABCDEF"
    chars = "CORESECOS0123456789ABCDEF#%&"
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f_big = font("mono", 34, 600)
    f_small = font("mono", 26, 500)
    col_w = 48
    heads = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(heads)
    for ci, gx in enumerate(range(-20, W + 40, col_w)):
        col_rng = random.Random(1000 + ci)
        trail = col_rng.randint(8, 24)
        head_y = col_rng.randint(-200, H - 40)
        speed_gap = col_rng.randint(36, 48)
        is_green = col_rng.random() < 0.22
        for k in range(trail):
            cy = head_y - k * speed_gap
            if cy < -60 or cy > H + 60:
                continue
            ch = col_rng.choice(chars)
            alpha = int(235 * (1 - k / trail) ** 1.5) + 10
            if k == 0:
                fill = (215, 255, 205, 255) if is_green else (245, 235, 255, 255)
                col = GREEN if is_green else VIOLET
                hd.text((gx, cy), ch, font=f_big, fill=fill, anchor="ls")
                d.text((gx, cy), ch, font=f_big, fill=col + (alpha,), anchor="ls")
            else:
                col = GREEN if (is_green and k < 5) else (PURPLE if (k % 3) else PURPLE_LIGHT)
                d.text((gx, cy), ch, font=f_big if k < 3 else f_small, fill=col + (alpha,), anchor="ls")
    arr = screen(arr, heads, blur=16, strength=0.55)
    arr = screen(arr, layer, blur=1.0, strength=0.85)
    arr = screen(arr, layer, blur=0.2, strength=0.55)
    arr = vignette(arr, 55, 2.2) if False else vignette(arr, 0.55, 2.2)

    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    # dark glass halo so actual logo stays legible over the rain
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd2 = ImageDraw.Draw(halo)
    hd2.ellipse((W // 2 - 760, H // 2 - 400, W // 2 + 760, H // 2 + 400), fill=(5, 5, 8, 190))
    halo = halo.filter(ImageFilter.GaussianBlur(120))
    base_rgba = base.convert("RGBA")
    base_rgba.alpha_composite(halo)
    base = base_rgba.convert("RGB")
    compose_logo(base, logo["light"], (W // 2, H // 2 - 28), 520, glow_color=PURPLE, glow_strength=0.6, glow_blur=54)
    d = ImageDraw.Draw(base)
    draw_tracked(d, (W // 2, H // 2 - 336), "CORESEC LETTER RAIN", font("mono", 24, 500), (190, 174, 255), tracking=11, anchor="m")
    draw_tracked(d, (W // 2, H // 2 + 342), "Protecting What Matters.", font("space", 48, 400), (240, 236, 255), tracking=1, anchor="m")
    out = grain(to_arr(base), 1.25, 505)
    save(out, WALLPAPERS / "coresec-letter-rain.png")


def boot_background(logo, W=1920, H=1080):
    arr = np.zeros((H, W, 3), np.float32)
    arr[:] = np.array([5, 5, 7], np.float32)
    add_radial(arr, W * 0.5, H * 0.36, W * 0.48, H * 0.55, (76, 40, 156), 0.36)
    add_radial(arr, W * 0.5, H * 0.36, W * 0.20, H * 0.30, (139, 92, 246), 0.12)
    add_radial(arr, W * 0.82, H * 0.82, W * 0.22, H * 0.25, (25, 170, 50), 0.08)
    arr = vignette(arr, 0.6, 2.2)
    cx, cy = W // 2, int(H * 0.34)
    arc = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc)
    for r, col, a0, a1, wdt in [(290, PURPLE + (120,), 200, 340, 2), (330, PURPLE_LIGHT + (65,), 206, 330, 1),
                                (385, GREEN + (110,), 232, 300, 2)]:
        ad.arc((cx - r, cy - r, cx + r, cy + r), a0, a1, fill=col, width=wdt)
    arr = screen(arr, arc, blur=8, strength=0.6)
    arr = screen(arr, arc, blur=0.5, strength=0.8)
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    compose_logo(base, logo["light"], (cx, cy), 300, glow_color=PURPLE, glow_strength=0.55, glow_blur=38)
    d = ImageDraw.Draw(base)
    draw_tracked(d, (cx, cy - 214), "CORESEC LINUX", font("mono", 21, 500), (188, 172, 255), tracking=11, anchor="m")
    d.line([(cx - 34, cy - 234), (cx + 34, cy - 234)], fill=GREEN + (255,), width=2)
    draw_tracked(d, (cx, cy + 214), "Protecting What Matters.", font("space", 34, 400), (240, 236, 255), tracking=1, anchor="m")
    # subtle bottom footer line where GRUB draws its menu; keep it dark and calm
    d.line([(cx - 330, int(H * 0.615)), (cx + 330, int(H * 0.615))], fill=(139, 92, 246, 90), width=1)
    out = grain(to_arr(base), 1.1, 606)
    save(out, BOOT / "coresec-grub.png")


def sddm_background(W=2560, H=1440):
    arr = np.zeros((H, W, 3), np.float32)
    arr[:] = np.array([5, 5, 9], np.float32)
    add_radial(arr, W * 0.24, H * 0.46, W * 0.42, H * 0.60, (74, 38, 160), 0.44)
    add_radial(arr, W * 0.26, H * 0.44, W * 0.22, H * 0.36, (139, 92, 246), 0.20)
    add_radial(arr, W * 0.80, H * 0.24, W * 0.32, H * 0.46, (37, 22, 78), 0.50)
    add_radial(arr, W * 0.90, H * 0.90, W * 0.28, H * 0.36, (25, 160, 50), 0.14)
    # soft diagonal glass beams
    beams = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beams)
    bd.polygon([(1500, -80), (1680, -80), (620, H + 80), (440, H + 80)], fill=(139, 92, 246, 20))
    bd.polygon([(1900, -80), (1960, -80), (900, H + 80), (840, H + 80)], fill=(192, 132, 252, 30))
    bd.polygon([(2390, -80), (2404, -80), (1344, H + 80), (1330, H + 80)], fill=(57, 255, 20, 80))
    beams = beams.filter(ImageFilter.GaussianBlur(2.0))
    arr = screen(arr, beams, strength=0.9)
    arr = vignette(arr, 0.5, 2.2)

    # very subtle particle dust
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    rng = random.Random(808)
    for _ in range(130):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.choice([1, 1, 2, 2, 3, 4])
        col = GREEN if rng.random() < 0.22 else (200, 186, 255)
        dd.ellipse((x - r, y - r, x + r, y + r), fill=col + (rng.randint(30, 100),))
    arr = screen(arr, dots, blur=1.2, strength=0.7)

    # concentric arcs around left logo anchor
    cx, cy = int(W * 0.255), int(H * 0.44)
    arc = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc)
    for r, col, wdt in [(430, PURPLE + (56,), 2), (500, PURPLE_LIGHT + (36,), 1), (574, GREEN + (70,), 2)]:
        ad.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=wdt)
    ad.arc((cx - 574, cy - 574, cx + 574, cy + 574), 134, 206, fill=GREEN + (140,), width=3)
    ad.arc((cx - 430, cy - 430, cx + 430, cy + 430), 208, 330, fill=PURPLE + (120,), width=3)
    arr = screen(arr, arc, blur=8, strength=0.55)
    arr = screen(arr, arc, blur=0.5, strength=0.8)

    out = grain(arr, 1.3, 707)
    save(out, SDDM / "background.png")


# ---------------------------------------------------------------------------
# Icons
# ---------------------------------------------------------------------------
APP_ICON_LABELS = {
    "coresec-launcher": "COMMAND",
    "coresec-monitor": "MONITOR",
    "coresec-settings": "SETTINGS",
    "coresec-terminal": "TERMINAL",
    "coresec-files": "FILES",
    "coresec-network": "NETWORK",
    "coresec-update": "UPDATES",
    "coresec-theme": "APPEARANCE",
    "coresec-effects": "EFFECTS",
    "coresec-welcome": "WELCOME",
    "coresec-installer": "INSTALL",
    "coresec-about": "ABOUT",
}


def make_app_icon(name: str, label: str, emblem: Image.Image) -> Image.Image:
    S = 1024
    tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # rounded tile mask
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((40, 40, S - 40, S - 40), radius=208, fill=255)
    # background gradient + radial glow
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None, None]
    xx = np.linspace(0, 1, S, dtype=np.float32)[None, :, None]
    bg = np.zeros((S, S, 3), np.float32)
    bg[:] = np.array([38, 25, 72], np.float32) * (1 - yy) + np.array([8, 7, 13], np.float32) * yy
    add_radial(bg, S * 0.5, S * 0.36, S * 0.55, S * 0.5, (139, 92, 246), 0.38)
    add_radial(bg, S * 0.82, S * 0.84, S * 0.35, S * 0.35, (57, 255, 20), 0.10)
    bg_img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    tile.paste(bg_img, (0, 0), mask)

    # glass sheen
    sheen = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.polygon([(40, 40), (640, 40), (300, S - 40), (40, S - 40)], fill=(255, 255, 255, 14))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), mask))
    tile.alpha_composite(sheen)

    # inner gold? no: purple/green accents only
    # actual emblem, high-quality upscale
    ew = 500
    eh = int(round(emblem.height * ew / emblem.width))
    em = emblem.resize((ew, eh), Image.Resampling.LANCZOS)
    # glow beneath emblem
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ga = Image.new("L", (S, S), 0)
    ga.paste(em.getchannel("A"), (S // 2 - ew // 2, 150), em.getchannel("A"))
    ga = ga.filter(ImageFilter.GaussianBlur(46)).point(lambda v: int(v * 0.75))
    gp = Image.new("RGBA", (S, S), PURPLE + (0,))
    gp.putalpha(ga)
    tile.alpha_composite(gp)
    tile.alpha_composite(em, (S // 2 - ew // 2, 150))

    d = ImageDraw.Draw(tile)
    # label
    # shrink font to fit
    fsize = 68
    while fsize > 36:
        fnt = font("space", fsize, 700)
        tw = text_width(fnt, label, 7)
        if tw <= 760:
            break
        fsize -= 2
    draw_tracked(d, (S // 2, 742), label, fnt, (246, 243, 255), tracking=7, anchor="m")
    # accent bar purple -> green
    bar = gradient_layer((340, 12), PURPLE, GREEN, horizontal=True)
    tile.alpha_composite(bar, (S // 2 - 170, 812))
    d.ellipse((S // 2 - 6, 838, S // 2 + 6, 850), fill=(57, 255, 20, 210))

    # border
    border = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle((48, 48, S - 48, S - 48), radius=200, outline=(185, 167, 255, 115), width=5)
    bd.arc((48, 48, S - 48, S - 48), 200, 300, fill=PURPLE + (230,), width=7)
    bd.arc((48, 48, S - 48, S - 48), 110, 165, fill=GREEN + (200,), width=6)
    # apply mask so border doesn't leak
    border.putalpha(ImageChops.multiply(border.getchannel("A"), mask))
    tile.alpha_composite(border)
    return tile


def icon_theme(emblem, emblem_color):
    sizes = [256, 128, 64, 48, 32, 24]
    # app icons
    for name, label in APP_ICON_LABELS.items():
        icon = make_app_icon(name, label, emblem)
        src = APP_SRC / f"{name}.png"
        icon.save(src, optimize=True)
        for s in sizes:
            d = ICON_THEME / "apps" / str(s)
            d.mkdir(parents=True, exist_ok=True)
            icon.resize((s, s), Image.Resampling.LANCZOS).save(d / f"{name}.png", optimize=True)
    # transparent emblem icon for panel / menu
    for s in sizes:
        d = ICON_THEME / "apps" / str(s)
        ew = int(s * 0.86)
        eh = int(round(emblem.height * ew / emblem.width))
        em = emblem.resize((ew, eh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        canvas.alpha_composite(em, ((s - ew) // 2, (s - eh) // 2))
        canvas.save(d / "coresec-emblem.png", optimize=True)

    # places (folders) – custom CoreSec look
    folder_specs = {
        "folder": (None, "C"),
        "folder-home": (None, "H"),
        "folder-desktop": (None, "D"),
        "folder-documents": (None, "D"),
        "folder-downloads": (None, "↓"),
        "folder-download": (None, "↓"),
        "folder-music": (None, "♪"),
        "folder-pictures": (None, "P"),
        "folder-videos": (None, "V"),
        "folder-templates": (None, "T"),
        "folder-publicshare": (None, "S"),
        "user-home": (None, "H"),
        "user-desktop": (None, "D"),
        "user-trash-empty": (None, "X"),
    }

    def make_folder(symbol=None, use_emblem=False):
        S = 1024
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # back tab
        d.rounded_rectangle((120, 196, 520, 420), radius=56, fill=(43, 28, 82, 255))
        # back plate
        d.rounded_rectangle((90, 286, 934, 836), radius=74, fill=(30, 19, 58, 255))
        # front body gradient via mask
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle((64, 356, 960, 864), radius=86, fill=255)
        grad = gradient_layer((S, S), (70, 44, 132), (21, 15, 38), horizontal=True).convert("RGB")
        img.paste(grad, (0, 0), mask)
        # sheen
        sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(90, 372), (520, 372), (310, 842), (90, 842)], fill=(255, 255, 255, 18))
        sh.putalpha(ImageChops.multiply(sh.getchannel("A"), mask))
        img.alpha_composite(sh)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((64, 356, 960, 864), radius=86, outline=(170, 135, 255, 220), width=9)
        d.line([(122, 380), (902, 380)], fill=(205, 190, 255, 110), width=5)
        # green status dot
        d.ellipse((844, 420, 892, 468), fill=(57, 255, 20, 255))
        d.ellipse((854, 430, 882, 458), fill=(210, 255, 200, 255))
        if use_emblem:
            ew = 300
            eh = int(round(emblem.height * ew / emblem.width))
            em = emblem.resize((ew, eh), Image.Resampling.LANCZOS)
            img.alpha_composite(em, (S // 2 - ew // 2, 636 - eh // 2))
        elif symbol:
            fnt = font("space", 250, 700)
            d.text((S // 2, 640), symbol, font=fnt, fill=(240, 235, 255, 230), anchor="ms")
        return img

    for fname, (_, symbol) in folder_specs.items():
        use_emblem = fname in ("folder", "folder-home", "user-home")
        base_icon = make_folder(symbol=symbol, use_emblem=use_emblem)
        for s in sizes:
            d = ICON_THEME / "places" / str(s)
            d.mkdir(parents=True, exist_ok=True)
            base_icon.resize((s, s), Image.Resampling.LANCZOS).save(d / f"{fname}.png", optimize=True)

    # custom folder color accents used by Dolphin/KDE for standard XDG dirs
    index = ["[Icon Theme]", "Name=CoreSec", "Comment=CoreSec Linux icon theme (inherits Breeze Dark)", "Inherits=breeze-dark,breeze,hicolor", "Hidden=false"]
    dirs = []
    for ctx, sub in (("Applications", "apps"), ("Places", "places")):
        for s in sizes:
            dirs.append(f"{sub}/{s}")
    index.append("Directories=" + ",".join(dirs))
    for sub in ("apps", "places"):
        for s in sizes:
            index += ["", f"[{sub}/{s}]", f"Size={s}", "Scale=1", "Context=" + ("Applications" if sub == "apps" else "Places"),
                      "Type=Fixed", "MaxSize=" + str(s), "MinSize=" + str(min(s, 16))]
    (ICON_THEME / "index.theme").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"[icons] wrote CoreSec icon theme ({len(APP_ICON_LABELS)} app icons, {len(folder_specs)} folder types)")


# ---------------------------------------------------------------------------
# Cursor source frames (packed to XCursor inside the Arch build root)
# ---------------------------------------------------------------------------
def render_cursor_shape(shape: str, S: int = 256) -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    scale = S / 64.0
    white = (250, 249, 255, 255)
    dark = (14, 11, 24, 255)
    purple = (139, 92, 246, 255)
    green = (57, 255, 20, 255)

    def sc(pts):
        return [(x * scale, y * scale) for x, y in pts]

    if shape == "left_ptr":
        pts = [(5, 3), (5, 46), (15, 37), (24, 57), (33, 53), (24, 34), (40, 34)]
        d.polygon(sc(pts), fill=dark)
        d.line(sc(pts + [pts[0]]), fill=white, width=int(3.4 * scale), joint="curve")
        inner = [(9, 12), (9, 37), (17, 31), (27, 50), (29, 49), (20, 30), (33, 30)]
        d.line(sc(inner + [inner[0]]), fill=purple, width=int(1.1 * scale), joint="curve")
        d.ellipse((5.2 * scale, 4.0 * scale, 9.8 * scale, 8.6 * scale), fill=green)
    elif shape == "xterm":
        d.rounded_rectangle((28 * scale, 8 * scale, 36 * scale, 56 * scale), radius=2 * scale, fill=dark, outline=white, width=int(2.4 * scale))
        d.rectangle((16 * scale, 8 * scale, 48 * scale, 12 * scale), fill=white)
        d.rectangle((16 * scale, 52 * scale, 48 * scale, 56 * scale), fill=white)
        d.rectangle((30.5 * scale, 11 * scale, 33.5 * scale, 53 * scale), fill=purple)
    elif shape == "crosshair":
        d.line(sc([(32, 12), (32, 52)]), fill=white, width=int(3 * scale))
        d.line(sc([(12, 32), (52, 32)]), fill=white, width=int(3 * scale))
        d.ellipse((25 * scale, 25 * scale, 39 * scale, 39 * scale), fill=dark, outline=white, width=int(2.5 * scale))
        d.ellipse((30 * scale, 30 * scale, 34 * scale, 34 * scale), fill=green)
    elif shape == "hand2":
        # stylised pointer hand, dark fill with white outline and purple crease
        palm = [(22, 56), (18, 46), (12, 38), (9, 32), (12, 28), (18, 31), (22, 36), (22, 10), (24, 7), (27, 10), (27, 30), (29, 24), (32, 22), (35, 25), (35, 30), (38, 26), (41, 28), (42, 33), (45, 31), (48, 34), (48, 50), (44, 56)]
        d.polygon(sc(palm), fill=dark)
        d.line(sc(palm + [palm[0]]), fill=white, width=int(2.6 * scale), joint="curve")
        for x0, y0, x1, y1 in [(27, 30, 27, 40), (35, 30, 35, 40), (42, 33, 42, 42)]:
            d.line(sc([(x0, y0), (x1, y1)]), fill=purple, width=int(1.1 * scale))
    elif shape == "sb_h_double_arrow":
        pts = [(8, 32), (20, 18), (20, 27), (44, 27), (44, 18), (56, 32), (44, 46), (44, 37), (20, 37), (20, 46)]
        d.polygon(sc(pts), fill=dark)
        d.line(sc(pts + [pts[0]]), fill=white, width=int(2.6 * scale), joint="curve")
    elif shape == "sb_v_double_arrow":
        pts = [(32, 8), (46, 20), (37, 20), (37, 44), (46, 44), (32, 56), (18, 44), (27, 44), (27, 20), (18, 20)]
        d.polygon(sc(pts), fill=dark)
        d.line(sc(pts + [pts[0]]), fill=white, width=int(2.6 * scale), joint="curve")
    elif shape == "fleur":
        d.line(sc([(32, 10), (32, 54)]), fill=white, width=int(3 * scale))
        d.line(sc([(10, 32), (54, 32)]), fill=white, width=int(3 * scale))
        for cx, cy in [(32, 8), (32, 56), (8, 32), (56, 32)]:
            d.ellipse(((cx - 5) * scale, (cy - 5) * scale, (cx + 5) * scale, (cy + 5) * scale), fill=dark, outline=white, width=int(2.4 * scale))
        d.ellipse((28 * scale, 28 * scale, 36 * scale, 36 * scale), fill=green)
    elif shape == "pencil":
        pts = [(12, 50), (16, 38), (42, 12), (52, 22), (26, 48)]
        d.polygon(sc(pts), fill=dark)
        d.line(sc(pts + [pts[0]]), fill=white, width=int(2.6 * scale), joint="curve")
        d.line(sc([(36, 18), (46, 28)]), fill=purple, width=int(2 * scale))
    elif shape == "watch_base":
        d.ellipse((12 * scale, 12 * scale, 52 * scale, 52 * scale), outline=dark, width=int(9 * scale))
        d.ellipse((12 * scale, 12 * scale, 52 * scale, 52 * scale), outline=white, width=int(4.2 * scale))
        d.ellipse((28 * scale, 28 * scale, 36 * scale, 36 * scale), fill=green)
    else:
        d.ellipse((22 * scale, 22 * scale, 42 * scale, 42 * scale), fill=dark, outline=white, width=int(3 * scale))
    return img


def cursor_frames():
    shapes = ["left_ptr", "xterm", "crosshair", "hand2", "sb_h_double_arrow", "sb_v_double_arrow", "fleur", "pencil"]
    for shape in shapes:
        img = render_cursor_shape(shape, 256).resize((64, 64), Image.Resampling.LANCZOS)
        img.save(CURSOR_SRC / f"{shape}.png")
    # watch: 12 frames of rotating arc
    for i in range(12):
        img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((48, 48, 208, 208), outline=(14, 11, 24, 200), width=34)
        d.arc((48, 48, 208, 208), start=-90 + i * 30, end=-90 + i * 30 + 210, fill=(250, 249, 255, 255), width=22)
        d.arc((48, 48, 208, 208), start=-90 + i * 30, end=-90 + i * 30 + 90, fill=(57, 255, 20, 255), width=22)
        d.ellipse((112, 112, 144, 144), fill=(139, 92, 246, 255))
        img.resize((64, 64), Image.Resampling.LANCZOS).save(CURSOR_SRC / f"watch_{i:02d}.png")
    print("[cursor] wrote custom cursor source frames")


def main():
    ensure_dirs()
    logo = derive_logo()
    wallpaper_minimal(logo)
    wallpaper_neon_abstract(logo)
    wallpaper_orbital(logo)
    wallpaper_professional_light(logo)
    wallpaper_letter_rain(logo)
    boot_background(logo)
    sddm_background()
    icon_theme(logo["emblem"], logo["emblem_color"])
    cursor_frames()
    print("BRAND_ASSETS_DONE")


if __name__ == "__main__":
    main()
