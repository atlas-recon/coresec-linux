#!/usr/bin/env python3
"""Generate the CoreSec Linux 'Liquid Glass' visual assets.

Outputs (all relative to the project root):
  wallpapers/static/coresec-earth.png       desktop wallpaper (Earth horizon + logo)
  wallpapers/static/coresec-lock.jpg        legacy lock-screen wallpaper (superseded by generate_coresec_lock_landscape.py)
  wallpapers/static/coresec-lock-fg.png     lock-screen foreground layer (RGBA parallax)
  wallpapers/static/coresec-lock-mask.png   lock-screen foreground depth mask
  themes/sddm/coresec/{background.jpg,foreground.png,depth-mask.png}
  themes/sddm/coresec/logo.png              emblem for the greeter
  themes/grub/coresec/background.png        boot menu background (1920x1080)
  icons/CoreSec/apps/<size>/coresec-*.png   refreshed smoky-glass CoreSec app icons
  icons/CoreSec/apps/<size>/coresec-tool-*.png  generated tool icons
  applications/icons/coresec-*.png          256px window icons

Run with the host python (Pillow + numpy + scipy-free). Deterministic (fixed seeds).
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/opt/coresec/project").resolve()
FONTS = ROOT / "branding" / "fonts"
W, H = 2560, 1440

SPACE_TOP = (3, 4, 7)
SPACE_BOT = (8, 10, 14)
BLUE = (47, 140, 255)
PEARL = (232, 239, 246)
ICE = (240, 244, 249)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def value_noise(shape, cells, rng):
    """Bilinear-upsampled value noise in [0,1]."""
    h, w = shape
    gh, gw = max(2, int(cells)), max(2, int(cells * w / h))
    grid = rng.random((gh + 1, gw + 1)).astype(np.float32)
    ys = np.linspace(0, gh, h, endpoint=False)
    xs = np.linspace(0, gw, w, endpoint=False)
    y0 = np.floor(ys).astype(int); x0 = np.floor(xs).astype(int)
    fy = (ys - y0)[:, None]; fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = grid[y0][:, x0]; b = grid[y0][:, x0 + 1]
    c = grid[y0 + 1][:, x0]; d = grid[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(shape, base_cells, octaves, rng, persistence=0.55):
    out = np.zeros(shape, dtype=np.float32)
    amp = 1.0; norm = 0.0; cells = base_cells
    for _ in range(octaves):
        out += amp * value_noise(shape, cells, rng)
        norm += amp
        amp *= persistence; cells *= 2.0
    return out / norm


def compose_space(w, h, seed=7):
    """Deep space gradient + stars + faint nebula."""
    rng = np.random.default_rng(seed)
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    base = np.zeros((h, w, 3), dtype=np.float32)
    top = np.array(SPACE_TOP, dtype=np.float32)
    bot = np.array(SPACE_BOT, dtype=np.float32)
    t = (yy ** 1.4)[..., None]
    base[:] = top * (1 - t) + bot * t
    # faint blue nebula wisps
    neb = fbm((h, w), 3, 5, rng, 0.6)
    neb = smoothstep(0.48, 0.85, neb) * 0.16
    base += neb[..., None] * np.array([16, 18, 22], dtype=np.float32)
    # milky-way style diagonal dust
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    band = np.exp(-((xx * 0.55 + (1 - yy) * 0.45 - 0.62) ** 2) / 0.045)
    dust = fbm((h, w), 7, 5, rng, 0.62)
    base += (band * smoothstep(0.35, 0.9, dust) * 0.22)[..., None] * np.array([24, 26, 30], dtype=np.float32)
    return base


def add_stars(img, n=1500, seed=11, region=None, bright=1.0):
    rng = np.random.default_rng(seed)
    h, w, _ = img.shape
    for _ in range(n):
        x = rng.integers(1, w - 1); y = rng.integers(1, h - 1)
        if region is not None and not region(x, y):
            continue
        mag = rng.random() ** 6.0
        sz = 0.35 + mag * 2.4
        inten = (0.25 + mag * 2.2) * bright
        tint = rng.random()
        col = np.array([0.82 + 0.18 * tint, 0.9, 1.0], dtype=np.float32)
        rad = int(math.ceil(sz * 3))
        x0, x1 = max(0, x - rad), min(w, x + rad + 1)
        y0, y1 = max(0, y - rad), min(h, y + rad + 1)
        gy, gx = np.mgrid[y0:y1, x0:x1]
        d2 = (gx - x) ** 2 + (gy - y) ** 2
        glow = np.exp(-d2 / (2 * (sz * 0.8 + 0.25) ** 2)) * inten
        img[y0:y1, x0:x1] += glow[..., None] * col * 0.9
        if mag > 0.55:  # diffraction cross for the brightest stars
            cross = np.exp(-np.abs(gx - x) / (sz * 3.0)) * np.exp(-((gy - y) ** 2) / (2 * (0.6) ** 2))
            cross += np.exp(-np.abs(gy - y) / (sz * 3.0)) * np.exp(-((gx - x) ** 2) / (2 * (0.6) ** 2))
            img[y0:y1, x0:x1] += cross[..., None] * np.array([0.55, 0.8, 1.0], dtype=np.float32) * inten * 0.35
    return img


def render_earth(img, cx, cy, R, seed=23, light_dir=(-0.45, -0.70, 0.55), atmo=1.0, limb_blur=7.0):
    """Draw a photoreal-leaning Earth sphere with clouds, atmosphere and limb glow."""
    h, w, _ = img.shape
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - cx) / R
    dy = (yy - cy) / R
    r = np.sqrt(dx * dx + dy * dy)

    # --- surface (only where r <= 1) ---
    inside = r <= 1.0
    z = np.sqrt(np.clip(1.0 - r * r, 0.0, 1.0))
    # pseudo spherical coordinates
    lon = np.arctan2(dx, z + 0.25)
    lat = np.arcsin(np.clip(dy, -1, 1))

    def sphere_noise(base, oct_, sx=1.0, sy=1.0, ox=0.0, oy=0.0):
        # sample fBm at shifted/rotated coords to avoid polar stretching
        n = fbm((h, w), base, oct_, rng, 0.56)
        return np.roll(np.roll(n, int(ox), axis=1), int(oy), axis=0)

    land_n = sphere_noise(4, 6, ox=180, oy=60)
    land = smoothstep(0.50, 0.56, land_n)
    detail = fbm((h, w), 14, 5, rng, 0.55)
    # neutral pearl-glass planet: smoke / pewter / silver, no electric blue
    ocean_deep = np.array([15, 18, 23], dtype=np.float32)
    ocean_shal = np.array([42, 47, 55], dtype=np.float32)
    ocean = ocean_deep * (1 - detail[..., None]) + ocean_shal * detail[..., None]
    # land colours: muted slate / pewter / pale stone
    land_col = np.array([54, 59, 66], dtype=np.float32) * (0.55 + 0.7 * detail[..., None])
    land_col = land_col * (1 - smoothstep(0.62, 0.8, detail)[..., None]) + np.array([104, 101, 94], dtype=np.float32) * smoothstep(0.62, 0.8, detail)[..., None]
    surf = ocean * (1 - land[..., None]) + land_col * land[..., None]

    # clouds: two layers with swirl
    c1 = fbm((h, w), 5, 6, rng, 0.58)
    c2 = fbm((h, w), 11, 5, rng, 0.55)
    swirl = fbm((h, w), 3, 4, rng, 0.6)
    clouds = smoothstep(0.50, 0.74, c1 * 0.72 + c2 * 0.28 + (swirl - 0.5) * 0.25)
    clouds = np.clip(clouds * (0.75 + 0.5 * detail), 0, 1)
    cloud_col = np.array([236, 240, 245], dtype=np.float32)
    surf = surf * (1 - clouds[..., None] * 0.92) + cloud_col * clouds[..., None] * 0.92

    # lighting from the sun direction
    L = np.array(light_dir, dtype=np.float32)
    L = L / np.linalg.norm(L)
    nx, ny, nz = dx, dy, z
    ndl = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0.0, 1.0)
    diffuse = 0.10 + 0.95 * (ndl ** 0.85)
    # soft silver mist across the terminator
    lit = surf * diffuse[..., None]
    lit += np.array([46, 52, 62], dtype=np.float32) * ((1 - ndl) ** 2)[..., None] * 0.55

    # pearlescent scattering near the limb (inside)
    limb = (1.0 - z) ** 2.4
    scatter = np.array([188, 198, 210], dtype=np.float32) * 0.95 + np.array([240, 246, 252], dtype=np.float32) * 0.45 * ((1.0 - z) ** 6)[..., None]
    lit = lit * (1 - limb[..., None] * 0.35) + scatter * (limb * 0.85)[..., None]
    # pearl haze on the sunlit limb
    lit += np.array([170, 184, 200], dtype=np.float32) * (limb * (0.35 + 0.65 * ndl))[..., None] * 0.55

    out = img
    out[inside] = out[inside] * 0.08 + lit[inside]

    # --- atmosphere glow outside the sphere (screen/additive) ---
    d = (r - 1.0) * R  # pixels outside limb
    outside = ~inside
    dd = np.where(outside, d, 0.0)
    glow_wide = np.exp(-dd / (150.0 * atmo)) * 0.34
    glow_mid = np.exp(-dd / (46.0 * atmo)) * 0.75
    glow_thin = np.exp(-np.abs(dd) / (limb_blur * atmo)) * 0.95
    # modulate glow around the circle by sun direction for a natural falloff
    ang = np.arctan2(dy, dx)
    sun = np.clip(np.cos(ang + 2.25) * 0.5 + 0.62, 0.0, 1.0)
    am = outside.astype(np.float32)
    col_wide = np.array([72, 82, 98], dtype=np.float32)
    col_mid = np.array([160, 174, 190], dtype=np.float32)
    col_thin = np.array([235, 242, 250], dtype=np.float32)
    out += (am * glow_wide * (0.55 + 0.45 * sun))[..., None] * col_wide * 0.9
    out += (am * glow_mid * (0.45 + 0.55 * sun))[..., None] * col_mid * 0.95
    out += (am * glow_thin * (0.35 + 0.65 * sun) * atmo)[..., None] * col_thin * 0.85
    return out


def tonemap(img):
    # soft filmic shoulder, keeps deep blacks
    x = np.clip(img / 255.0, 0.0, None)
    x = 1.0 - np.exp(-x * 1.25)
    x = np.clip(x * 1.12, 0, 1) ** (1 / 1.06)
    return np.clip(x * 255.0, 0, 255).astype(np.uint8)


def vignette(img, strength=0.42, power=2.2):
    h, w, _ = img.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / w - 0.5) * 2; ny = (yy / h - 0.5) * 2
    d = np.sqrt(nx * nx + ny * ny) / 1.414
    v = 1.0 - strength * (d ** power)
    return img * v[..., None]


def draw_tracked(draw, xy, text, fnt, fill, tracking=0, anchor_center_x=None, shadow=None):
    """Draw text with letter spacing; returns (x0,y0,x1,y1)."""
    widths = []
    for ch in text:
        bb = draw.textbbox((0, 0), ch, font=fnt)
        widths.append(draw.textlength(ch, font=fnt))
    total = sum(widths) + tracking * (len(text) - 1)
    x, y = xy
    if anchor_center_x is not None:
        x = anchor_center_x - total / 2
    x0 = x
    for ch, cw in zip(text, widths):
        if shadow:
            draw.text((x, y), ch, font=fnt, fill=shadow)
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += cw + tracking
    return (x0, y, x, y + fnt.size)


def emblem_rgba(target_h: int, tint=None):
    em = Image.open(ROOT / "branding/derived/coresec-emblem-color.png").convert("RGBA")
    w = int(em.width * target_h / em.height)
    em = em.resize((w, target_h), Image.LANCZOS)
    return em


def glow_layer(size, painter, blur, color):
    """Create an RGBA glow layer: painter(draw) draws white mask; colorize + blur."""
    layer = Image.new("L", size, 0)
    painter(ImageDraw.Draw(layer))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    arr = np.asarray(layer, dtype=np.float32) / 255.0
    rgba = np.zeros((size[1], size[0], 4), dtype=np.uint8)
    rgba[..., 0] = color[0]; rgba[..., 1] = color[1]; rgba[..., 2] = color[2]
    rgba[..., 3] = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def build_desktop_wallpaper():
    seed = 31
    img = compose_space(W, H, seed)
    img = add_stars(img, n=2200, seed=5, bright=1.0)
    cx, cy, R = 1280.0, 2770.0, 1940.0
    img = render_earth(img, cx, cy, R, seed=seed, atmo=1.0)
    # brighten and shape a soft central halo behind logo, keep contrast delow
    img = vignette(img, 0.30, 2.4)
    # lift the upper area slightly with a smoky pearl mist behind the brand block
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    halo = np.exp(-(((xx - 1280) / 760) ** 2 + ((yy - 430) / 400) ** 2))
    img += halo[..., None] * np.array([38, 46, 58], dtype=np.float32) * 0.55
    base = Image.fromarray(tonemap(img), "RGB").convert("RGBA")

    # ---- brand block ----
    block = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    em = emblem_rgba(236)
    ex, ey = (W - em.width) // 2, 166
    # emblem glow
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g.paste(em, (ex, ey), em)
    ga = np.asarray(g, dtype=np.float32)
    glow = np.asarray(g.filter(ImageFilter.GaussianBlur(26)), dtype=np.float32)
    glm = (glow[..., :3] * (glow[..., 3:4] / 255.0)) * 0.85
    base_arr = np.asarray(base, dtype=np.float32)
    base_arr[..., :3] += glm
    base = Image.fromarray(np.clip(base_arr, 0, 255).astype(np.uint8), "RGBA")
    # composite the real CoreSec emblem above the wordmark
    base.alpha_composite(em, (ex, ey))

    f_title = font("SpaceGrotesk.ttf", 168)
    f_linux = font("SpaceGrotesk.ttf", 82)
    f_tag = font("Inter.ttf", 35)

    # measure & draw onto a separate layer for crisp glow
    tmp = ImageDraw.Draw(block)
    title_y = ey + em.height + 8
    tag_y = title_y + 186 + 118 + 34

    def paint_text(d, fill, off=(0, 0)):
        draw_tracked(d, (off[0], title_y + off[1]), "CoreSec", f_title, fill, tracking=-2, anchor_center_x=W / 2)
        draw_tracked(d, (off[0], title_y + 186 + off[1]), "Linux", f_linux, fill, tracking=26, anchor_center_x=W / 2)
        draw_tracked(d, (off[0], tag_y + off[1]), "Hack  •  Secure  •  Innovate", f_tag, fill, tracking=9, anchor_center_x=W / 2)

    # glow behind text
    txt_glow_mask = Image.new("L", (W, H), 0)
    paint_text(ImageDraw.Draw(txt_glow_mask), 255)
    blurm = np.asarray(txt_glow_mask.filter(ImageFilter.GaussianBlur(22)), dtype=np.float32) / 255.0
    ba = np.asarray(base, dtype=np.float32)
    ba[..., :3] += blurm[..., None] * np.array([170, 186, 204], dtype=np.float32) * 0.45
    base = Image.fromarray(np.clip(ba, 0, 255).astype(np.uint8), "RGBA")

    d = ImageDraw.Draw(base)
    # subtle pearl sheen on the title
    # Title (stroke widens the variable font's light default instance for a premium bold look)
    def tracked_bold(text, y, f, fill, tracking, sw):
        widths = [d.textlength(c, font=f) for c in text]
        total = sum(widths) + tracking * (len(text) - 1)
        x = W / 2 - total / 2
        for c, cw in zip(text, widths):
            d.text((x, y), c, font=f, fill=fill, stroke_width=sw, stroke_fill=fill)
            x += cw + tracking
    tracked_bold("CoreSec", title_y, f_title, (246, 250, 255, 255), -2, 3)
    tracked_bold("Linux", title_y + 186, f_linux, (206, 218, 230, 255), 26, 1)
    # divider lines around the tagline
    tag_w = 700
    ly = tag_y - 22
    for sx, ex2 in ((W / 2 - tag_w, W / 2 - 64), (W / 2 + 64, W / 2 + tag_w)):
        grad = Image.new("RGBA", (int(ex2 - sx), 2), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for i in range(grad.width):
            a = int(140 * math.sin(math.pi * i / max(1, grad.width - 1)))
            gd.point((i, 0), fill=(206, 216, 228, a))
            gd.point((i, 1), fill=(206, 216, 228, a))
        base.alpha_composite(grad, (int(sx), int(ly)))
    draw_tracked(d, (0, tag_y), "Hack  •  Secure  •  Innovate", f_tag, (220, 229, 238, 240), tracking=9, anchor_center_x=W / 2)

    out = base.convert("RGB")
    out.save(ROOT / "wallpapers/static/coresec-earth.png", optimize=True)
    small = out.resize((1920, 1080), Image.LANCZOS)
    small.save(ROOT / "wallpapers/static/coresec-earth-1080p.jpg", quality=93, subsampling=1)
    print("desktop wallpaper written")


# --------------------------------------------------------------------------
# Lock screen: painting the rider on the ridge
# --------------------------------------------------------------------------
def mountain_profile(xs, base_y, amp, seed, rough=1.0):
    rng = np.random.default_rng(seed)
    n = len(xs)
    y = np.full(n, base_y, dtype=np.float32)
    # large scale shape
    for k, a in ((1, 0.55), (2, 0.3), (3, 0.22), (5, 0.12)):
        ph = rng.random() * 6.28
        y += amp * a * np.sin(xs / W * 6.283 * k + ph)
    # mid + fine roughness
    for cells, a in ((9, 0.10), (23, 0.05), (61, 0.022), (151, 0.008)):
        grid = rng.random(cells + 2)
        xi = xs / W * cells
        i0 = np.floor(xi).astype(int); f = xi - i0
        f = f * f * (3 - 2 * f)
        v = grid[i0] * (1 - f) + grid[i0 + 1] * f
        y += amp * a * rough * (v - 0.5) * 2.4
    return y


def figure_mask(size, cx, seat_y):
    """Back-view silhouette of a person sitting on the ridge, hugging knees."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    s = 1.12
    # seated back view, hugging knees: broad shoulders tapering to the waist,
    # hips resting on the rock, knees peeking out at both sides
    torso = [
        (cx - 60 * s, seat_y - 176 * s), (cx - 36 * s, seat_y - 190 * s),
        (cx + 36 * s, seat_y - 190 * s), (cx + 60 * s, seat_y - 176 * s),
        (cx + 54 * s, seat_y - 120 * s), (cx + 46 * s, seat_y - 52 * s),
        (cx + 64 * s, seat_y + 12 * s), (cx - 64 * s, seat_y + 12 * s),
        (cx - 46 * s, seat_y - 52 * s), (cx - 54 * s, seat_y - 120 * s),
    ]
    d.polygon(torso, fill=255)
    d.ellipse([cx - 64 * s, seat_y - 194 * s, cx + 64 * s, seat_y - 150 * s], fill=255)  # shoulders
    d.ellipse([cx - 64 * s, seat_y - 74 * s, cx + 64 * s, seat_y + 14 * s], fill=255)   # hips
    # arms resting around the knees
    d.ellipse([cx - 82 * s, seat_y - 150 * s, cx - 44 * s, seat_y - 20 * s], fill=255)
    d.ellipse([cx + 44 * s, seat_y - 150 * s, cx + 82 * s, seat_y - 20 * s], fill=255)
    # knees
    d.ellipse([cx - 88 * s, seat_y - 92 * s, cx - 40 * s, seat_y + 8 * s], fill=255)
    d.ellipse([cx + 40 * s, seat_y - 92 * s, cx + 88 * s, seat_y + 8 * s], fill=255)
    # neck + head with a slight tilt toward the planet
    d.rectangle([cx - 17 * s, seat_y - 214 * s, cx + 15 * s, seat_y - 180 * s], fill=255)
    d.ellipse([cx - 31 * s, seat_y - 258 * s, cx + 25 * s, seat_y - 198 * s], fill=255)
    d.ellipse([cx - 40 * s, seat_y - 240 * s, cx - 8 * s, seat_y - 196 * s], fill=255)  # hair / headphone bump
    return m


def build_lock_wallpaper():
    seed = 57
    Wl, Hl = W, H
    # ---- background: space + big earth + far ridge ----
    bg = compose_space(Wl, Hl, seed)
    bg = add_stars(bg, n=2600, seed=13, bright=0.95)
    cx, cy, R = 1520.0, 3290.0, 2420.0
    bg = render_earth(bg, cx, cy, R, seed=seed, atmo=1.05, light_dir=(-0.35, -0.62, 0.70))
    bg = vignette(bg, 0.50, 1.8)
    # blue haze above horizon to seat the composition
    yy, xx = np.mgrid[0:Hl, 0:Wl].astype(np.float32)
    haze = np.exp(-(((xx - 1500) / 1250) ** 2 + ((yy - 620) / 430) ** 2))
    bg += haze[..., None] * np.array([8, 26, 70], dtype=np.float32) * 0.55

    # far ridge (part of the background layer) - dim, bluish
    xs = np.arange(Wl, dtype=np.float32)
    far_y = mountain_profile(xs, 1140, 95, seed=101, rough=0.8)
    far_mask = (yy >= far_y[None, :]).astype(np.float32)
    far_fog = np.array([8, 20, 44], dtype=np.float32) * (0.9 + 0.25 * ((yy / Hl) - 0.75))[..., None]
    # add subtle atmospheric glow on far ridge top
    top_glow = np.exp(-np.clip(yy - far_y[None, :], 0, None) / 26.0)
    far_col = far_fog + np.array([16, 48, 110], dtype=np.float32) * (top_glow * 0.7)[..., None]
    bg = bg * (1 - far_mask[..., None]) + far_col * far_mask[..., None]

    base_rgb = Image.fromarray(tonemap(bg), "RGB")

    # ---- foreground layer: near ridge + person, RGBA with alpha ----
    # near ridge: rises to a lookout platform around cx=1290
    near_y = mountain_profile(xs, 1175, 120, seed=202, rough=1.25)
    # flatten the seat area around the person
    seat_center = 1290.0
    seat_level = 1016.0
    seat_w = 190.0
    flat = np.exp(-((xs - seat_center) / seat_w) ** 4)
    near_y = near_y * (1 - flat) + seat_level * flat
    # ridge falls away steeply on the right of the seat
    drop = smoothstep(seat_center + 150, seat_center + 520, xs)
    near_y = near_y + drop * 95
    # left shoulder rises gently
    left_rise = smoothstep(seat_center - 160, seat_center - 900, xs)
    near_y = near_y - left_rise * 64

    fg_mask = Image.new("L", (Wl, Hl), 0)
    fd = ImageDraw.Draw(fg_mask)
    pts = [(0, Hl)] + [(int(x), int(min(Hl, max(0, y)))) for x, y in zip(xs[::2], near_y[::2])] + [(Wl, Hl)]
    fd.polygon(pts, fill=255)
    # person silhouette sitting on the seat
    seat_y = float(near_y[int(seat_center)])
    fig = figure_mask((Wl, Hl), seat_center, seat_y + 8)
    fg_mask = Image.fromarray(np.maximum(np.asarray(fg_mask), np.asarray(fig)), "L")

    # foreground colours: near-black with cool blue rim light on the top edges (from Earth glow)
    fm = np.asarray(fg_mask, dtype=np.float32) / 255.0
    ridge_line = near_y[None, :]
    depth_in = yy - ridge_line
    # rim light: strongest on pixels just inside the top silhouette
    rim_ridge = np.exp(-np.clip(depth_in, 0, None) / 14.0) * (depth_in >= -1)
    # person rim: light from above/behind using shifted mask
    fig_a = np.asarray(fig, dtype=np.float32) / 255.0
    fig_blur = np.asarray(Image.fromarray((fig_a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(10)), dtype=np.float32) / 255.0
    up_shift = np.roll(fig_a, 5, axis=0); edge = np.clip(fig_a - up_shift, 0, 1)
    rim_fig = np.asarray(Image.fromarray((edge * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.4)), dtype=np.float32) / 255.0
    rim_fig = np.clip(rim_fig * 0.95 + fig_blur * 0.10 * fig_a, 0, 1)

    fg_rgb = np.zeros((Hl, Wl, 3), dtype=np.float32)
    fg_rgb[:] = np.array([2, 5, 14], dtype=np.float32)
    # slight texture/snow glints on the ridge
    tex = fbm((Hl, Wl), 30, 4, np.random.default_rng(9), 0.55)
    fg_rgb += (tex * 9.0 * smoothstep(0, 130, depth_in))[..., None] * np.array([0.45, 0.65, 1.0], dtype=np.float32)
    rim_col = np.array([64, 152, 255], dtype=np.float32)
    hot_col = np.array([170, 222, 255], dtype=np.float32)
    rim_total = np.clip(rim_ridge * 0.95 * (1 - fig_blur * 0.6), 0, 1)
    fg_rgb += rim_total[..., None] * rim_col * 0.78 + (rim_total ** 4)[..., None] * hot_col * 0.55
    fg_rgb += rim_fig[..., None] * rim_col * 1.15 + (rim_fig ** 3)[..., None] * hot_col * 0.75

    fg_arr = np.zeros((Hl, Wl, 4), dtype=np.uint8)
    fg_arr[..., :3] = np.clip(fg_rgb, 0, 255).astype(np.uint8)
    fg_arr[..., 3] = np.clip(fm * 255.0, 0, 255).astype(np.uint8)
    fg_img = Image.fromarray(fg_arr, "RGBA")

    # composite final lock image
    final = base_rgb.convert("RGBA")
    final.alpha_composite(fg_img)
    final = final.convert("RGB")

    # Save
    out_dir = ROOT / "wallpapers/static"
    final.save(out_dir / "coresec-lock.jpg", quality=94, subsampling=1, optimize=True)
    fg_img.save(out_dir / "coresec-lock-fg.png", optimize=True)
    mask = fg_mask
    mask.save(out_dir / "coresec-lock-mask.png", optimize=True)

    sddm_dir = ROOT / "themes/sddm/coresec"
    sddm_dir.mkdir(parents=True, exist_ok=True)
    final.save(sddm_dir / "background.jpg", quality=94, subsampling=1, optimize=True)
    fg_img.save(sddm_dir / "foreground.png", optimize=True)
    mask.save(sddm_dir / "depth-mask.png", optimize=True)
    # greeter emblem
    emblem_rgba(220).save(sddm_dir / "logo.png")
    print("lock wallpaper written; seat_y=", seat_y)


def build_grub_background():
    gw, gh = 1920, 1080
    img = compose_space(gw, gh, 71)
    img = add_stars(img, n=900, seed=21, bright=0.85)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    # electric blue radial glow bottom-centre
    halo = np.exp(-(((xx - gw / 2) / 560) ** 2 + ((yy - gh * 0.52) / 330) ** 2))
    ring = np.exp(-(((np.sqrt((xx - gw / 2) ** 2 + (yy - gh * 0.52) ** 2) - 250) / 42) ** 2))
    img += halo[..., None] * np.array([34, 36, 40], dtype=np.float32) * 1.0
    img += ring[..., None] * np.array([150, 156, 164], dtype=np.float32) * 0.35
    img = vignette(img, 0.55, 1.9)
    base = Image.fromarray(tonemap(img), "RGB").convert("RGBA")
    # emblem centered slightly above center
    em = emblem_rgba(250)
    ex, ey = (gw - em.width) // 2, int(gh * 0.52) - 200
    glow_src = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    glow_src.paste(em, (ex, ey), em)
    gl = np.asarray(glow_src.filter(ImageFilter.GaussianBlur(24)), dtype=np.float32)
    ba = np.asarray(base, dtype=np.float32)
    ba[..., :3] += gl[..., :3] * (gl[..., 3:4] / 255.0) * 1.1
    base = Image.fromarray(np.clip(ba, 0, 255).astype(np.uint8), "RGBA")
    base.alpha_composite(em, (ex, ey))
    d = ImageDraw.Draw(base)
    f1 = font("SpaceGrotesk.ttf", 76)
    f2 = font("Inter.ttf", 22)
    ty = ey + em.height + 22
    draw_tracked(d, (0, ty), "CoreSec Linux", f1, (244, 250, 255, 255), tracking=4, anchor_center_x=gw / 2)
    draw_tracked(d, (0, ty + 104), "Hack  •  Secure  •  Innovate", f2, (214, 220, 228, 235), tracking=8, anchor_center_x=gw / 2)
    # bottom tagline
    draw_tracked(d, (0, gh - 74), "CORESEC LINUX", font("Inter.ttf", 18), (172, 180, 190, 210), tracking=8, anchor_center_x=gw / 2)
    out = base.convert("RGB")
    out.save(ROOT / "themes/grub/coresec/background.png", optimize=True)
    out.save(ROOT / "branding/boot/coresec-grub.png", optimize=True)
    print("grub background written")


# --------------------------------------------------------------------------
# Icon generation
# --------------------------------------------------------------------------
def rounded_tile(size, top=(62, 73, 88), bottom=(14, 19, 27), radius_frac=0.22, border=(255, 255, 255, 118), glow=True):
    """Blue liquid-glass rounded tile as RGBA at high res (supersampled)."""
    S = size * 2
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    t = (yy / S)
    top_c = np.array(top, dtype=np.float32); bot_c = np.array(bottom, dtype=np.float32)
    grad = top_c * (1 - t[..., None]) + bot_c * t[..., None]
    # diagonal light streak
    streak = np.exp(-(((xx / S) * 0.9 + (1 - yy / S) * 0.6 - 0.72) ** 2) / 0.012) * 0.35
    grad += streak[..., None] * np.array([226, 233, 240], dtype=np.float32)
    # radial inner glow top-left
    rg = np.exp(-(((xx / S - 0.3) ** 2 + (yy / S - 0.22) ** 2) / 0.12)) * 0.35
    grad += rg[..., None] * np.array([228, 234, 241], dtype=np.float32)
    r = radius_frac * S
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=r, fill=255)
    alpha = np.asarray(mask, dtype=np.float32) / 255.0
    arr = np.zeros((S, S, 4), dtype=np.float32)
    arr[..., :3] = np.clip(grad, 0, 255)
    arr[..., 3] = alpha * 255.0
    img = Image.fromarray(arr.astype(np.uint8), "RGBA")
    # border: rounded outline
    d = ImageDraw.Draw(img)
    bw = max(2, int(S * 0.018))
    d.rounded_rectangle([bw // 2, bw // 2, S - 1 - bw // 2, S - 1 - bw // 2], radius=r, outline=border, width=bw)
    # inner highlight line at top
    hl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([bw * 2, bw * 1.4, S - 1 - bw * 2, S - 1 - bw * 2], radius=max(1, r - bw), outline=(255, 255, 255, 92), width=max(1, bw // 2))
    img = Image.alpha_composite(img, hl)
    return img.resize((size, size), Image.LANCZOS)


def fit_text(draw, text, fnt_name, max_w, start_size, min_size=10, tracking=0):
    size = start_size
    while size > min_size:
        f = font(fnt_name, size)
        w = sum(draw.textlength(c, font=f) for c in text) + tracking * (len(text) - 1)
        if w <= max_w:
            return f
        size -= 2
    return font(fnt_name, min_size)


def make_app_icon(label, emblem=True, glyph=None, size=256, accent=PEARL):
    tile = rounded_tile(size, radius_frac=0.235)
    S = tile.width
    d = ImageDraw.Draw(tile)
    if emblem:
        em = emblem_rgba(int(S * 0.44))
        ex, ey = (S - em.width) // 2, int(S * 0.14)
        # glow
        g = Image.new("RGBA", (S, S), (0, 0, 0, 0)); g.paste(em, (ex, ey), em)
        garr = np.asarray(g.filter(ImageFilter.GaussianBlur(S * 0.035)), dtype=np.float32)
        tarr = np.asarray(tile, dtype=np.float32)
        tarr[..., :3] = np.clip(tarr[..., :3] + garr[..., :3] * (garr[..., 3:4] / 255.0) * 1.1, 0, 255)
        tile = Image.fromarray(tarr.astype(np.uint8), "RGBA"); d = ImageDraw.Draw(tile)
        tile.alpha_composite(em, (ex, ey))
    elif glyph is not None:
        glyph(tile, d, S)
    # label
    max_w = S * 0.80
    fnt = fit_text(d, label.upper(), "SpaceGrotesk.ttf", max_w, int(S * 0.135), int(S * 0.062), tracking=max(0, int(S * 0.01)))
    tw = sum(d.textlength(c, font=fnt) for c in label.upper()) + int(S * 0.01) * max(0, len(label) - 1)
    ty = int(S * 0.74) if emblem else int(S * 0.74)
    x = (S - tw) / 2
    for c in label.upper():
        d.text((x + 1, ty + 2), c, font=fnt, fill=(0, 0, 0, 150))
        d.text((x, ty), c, font=fnt, fill=(244, 248, 252, 255))
        x += d.textlength(c, font=fnt) + int(S * 0.01)
    # underline accent
    uy = int(S * 0.905); uw = S * 0.34
    d.rounded_rectangle([(S - uw) / 2, uy, (S + uw) / 2, uy + max(2, S * 0.018)], radius=S * 0.01, fill=accent + (230,))
    return tile


def glyph_rings(tile, d, S, col=(240, 245, 250, 255)):
    cx, cy = S / 2, S * 0.40
    for rr, w in ((S * 0.26, S * 0.02), (S * 0.17, S * 0.018), (S * 0.08, S * 0.02)):
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=max(2, int(w)))
    d.line([cx - S * 0.24, cy + S * 0.20, cx + S * 0.24, cy - S * 0.20], fill=(210, 218, 228, 255), width=max(2, int(S * 0.02)))


def glyph_wave(tile, d, S, col=(240, 245, 250, 255)):
    import random
    rnd = random.Random(4)
    cx, cy = S / 2, S * 0.38
    pts = []
    for i in range(41):
        x = cx - S * 0.30 + i * (S * 0.60 / 40)
        amp = math.exp(-((i - 20) / 9) ** 2) * S * 0.16
        pts.append((x, cy - amp * math.sin(i * 1.1 + rnd.random() * 0.2)))
    d.line(pts, fill=col, width=max(3, int(S * 0.03)), joint="curve")


def glyph_crosshair(tile, d, S, col=(240, 245, 250, 255)):
    cx, cy = S / 2, S * 0.38
    rr = S * 0.22
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=max(3, int(S * 0.024)))
    d.line([cx - rr * 1.35, cy, cx + rr * 1.35, cy], fill=col, width=max(3, int(S * 0.02)))
    d.line([cx, cy - rr * 1.35, cx, cy + rr * 1.35], fill=col, width=max(3, int(S * 0.02)))
    d.ellipse([cx - S * 0.03, cy - S * 0.03, cx + S * 0.03, cy + S * 0.03], fill=(210, 218, 228, 255))


def glyph_key(tile, d, S, col=(240, 245, 250, 255)):
    cx, cy = S * 0.42, S * 0.37
    rr = S * 0.13
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=max(4, int(S * 0.035)))
    d.line([cx + rr * 0.7, cy + rr * 0.7, S * 0.78, S * 0.66], fill=col, width=max(4, int(S * 0.04)))
    d.line([S * 0.68, S * 0.56, S * 0.74, S * 0.62], fill=col, width=max(4, int(S * 0.035)))
    d.line([S * 0.62, S * 0.62, S * 0.67, S * 0.67], fill=col, width=max(4, int(S * 0.035)))


def glyph_wifi(tile, d, S, col=(240, 245, 250, 255)):
    cx, cy = S / 2, S * 0.53
    for rr in (S * 0.30, S * 0.21, S * 0.12):
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], start=225, end=315, fill=col, width=max(3, int(S * 0.028)))
    d.ellipse([cx - S * 0.035, cy - S * 0.06, cx + S * 0.035, cy + S * 0.01], fill=col)


def glyph_bug(tile, d, S, col=(240, 245, 250, 255)):
    cx, cy = S / 2, S * 0.41
    d.ellipse([cx - S * 0.17, cy - S * 0.15, cx + S * 0.17, cy + S * 0.22], fill=col)
    d.ellipse([cx - S * 0.24, cy - S * 0.20, cx + S * 0.24, cy + S * 0.2], outline=col, width=max(3, int(S * 0.025)))
    for dx in (-0.26, -0.30):
        d.line([cx + dx * S * 0.7, cy - S * 0.02, cx + dx * S * 1.25, cy - S * 0.12], fill=col, width=max(3, int(S * 0.022)))
        d.line([cx - dx * S * 0.7, cy - S * 0.02, cx - dx * S * 1.25, cy - S * 0.12], fill=col, width=max(3, int(S * 0.022)))
    for yy_ in (0.05, 0.13):
        d.line([cx - S * 0.20, cy + S * yy_, cx - S * 0.34, cy + S * (yy_ + 0.06)], fill=col, width=max(3, int(S * 0.022)))
        d.line([cx + S * 0.20, cy + S * yy_, cx + S * 0.34, cy + S * (yy_ + 0.06)], fill=col, width=max(3, int(S * 0.022)))


def glyph_code(tile, d, S, col=(240, 245, 250, 255)):
    cx, cy = S / 2, S * 0.39
    w = max(4, int(S * 0.04))
    d.line([(cx - S * 0.14, cy - S * 0.14), (cx - S * 0.28, cy), (cx - S * 0.14, cy + S * 0.14)], fill=col, width=w, joint="curve")
    d.line([(cx + S * 0.14, cy - S * 0.14), (cx + S * 0.28, cy), (cx + S * 0.14, cy + S * 0.14)], fill=col, width=w, joint="curve")
    d.line([(cx + S * 0.06, cy - S * 0.20), (cx - S * 0.06, cy + S * 0.20)], fill=(210, 218, 228, 255), width=w)


def build_icons():
    apps = ROOT / "icons/CoreSec/apps"
    sizes = [256, 128, 64, 48, 32, 24]
    core_apps = {
        "coresec-launcher": ("CoreSec", True, None),
        "coresec-settings": ("Settings", True, None),
        "coresec-terminal": ("Terminal", False, glyph_code),
        "coresec-files": ("Files", True, None),
        "coresec-theme": ("Theme", True, None),
        "coresec-effects": ("Effects", True, None),
        "coresec-monitor": ("Monitor", True, None),
        "coresec-network": ("Network", False, glyph_wifi),
        "coresec-update": ("Update", True, None),
        "coresec-welcome": ("Welcome", True, None),
        "coresec-installer": ("Install", True, None),
        "coresec-about": ("About", True, None),
        "coresec-customize": ("Customize", True, None),
        "coresec-emblem": ("CoreSec", True, None),
    }
    for name, (label, emblem, glyph) in core_apps.items():
        big = make_app_icon(label, emblem=emblem, glyph=glyph, size=1024)
        for s in sizes:
            d = apps / str(s)
            d.mkdir(parents=True, exist_ok=True)
            big.resize((s, s), Image.LANCZOS).save(d / f"{name}.png", optimize=True)
        if emblem or name in ("coresec-settings", "coresec-terminal", "coresec-launcher", "coresec-theme", "coresec-effects", "coresec-monitor", "coresec-network", "coresec-update", "coresec-welcome", "coresec-installer", "coresec-about", "coresec-files"):
            p = ROOT / "applications/icons" / f"{name}.png"
            if p.parent.exists():
                big.resize((256, 256), Image.LANCZOS).save(p, optimize=True)

    # tool monogram icons
    tools = {
        # security
        "nmap": ("Nmap", glyph_crosshair), "wireshark": ("Wireshark", glyph_wave),
        "metasploit": ("Metasploit", glyph_bug), "zap": ("ZAP", glyph_crosshair),
        "sqlmap": ("SQLMap", None), "gobuster": ("Gobuster", None), "nikto": ("Nikto", None),
        "whois": ("WHOIS", None), "dns": ("DNS", glyph_wifi), "tcpdump": ("tcpdump", glyph_wave),
        "netcat": ("Netcat", None), "mtr": ("MTR", glyph_wave), "traceroute": ("Trace", glyph_wave),
        "searchsploit": ("ExploitDB", glyph_bug), "gdb": ("GDB", glyph_bug),
        "john": ("John", glyph_key), "hashcat": ("Hashcat", glyph_key), "hydra": ("Hydra", glyph_key),
        "aircrack": ("Aircrack", glyph_wifi), "kismet": ("Kismet", glyph_wifi), "iw": ("iw", glyph_wifi),
        "sleuthkit": ("Sleuth", None), "binwalk": ("Binwalk", None), "scapy": ("Scapy", None),
        # development
        "code": ("VS Code", glyph_code), "git": ("Git", glyph_code), "github": ("GitHub", glyph_code),
        "docker": ("Docker", None), "podman": ("Podman", None), "jdk": ("Java", glyph_code),
        "gradle": ("Gradle", None), "kotlin": ("Kotlin", None), "android": ("Android", None),
        "go": ("Go", glyph_code), "rust": ("Rust", glyph_code), "php": ("PHP", glyph_code),
        "node": ("Node", glyph_code), "typescript": ("TS", glyph_code), "python": ("Python", glyph_code),
        "postgres": ("Postgres", None), "sqlite": ("SQLite", None), "valkey": ("Valkey", None),
        "qemu": ("QEMU", None), "virt": ("Virt", None), "dbeaver": ("DBeaver", None),
        # daily
        "obsidian": ("Obsidian", None), "gimp": ("GIMP", None), "libreoffice": ("Office", None),
        "firefox": ("Firefox", None), "archive": ("Archive", None), "filezilla": ("FileZilla", None),
        "remmina": ("Remmina", None), "docs": ("Docs", None),
    }
    for key, (label, glyph) in tools.items():
        big = make_app_icon(label, emblem=False, glyph=glyph, size=1024)
        for s in sizes:
            d = apps / str(s); d.mkdir(parents=True, exist_ok=True)
            big.resize((s, s), Image.LANCZOS).save(d / f"coresec-tool-{key}.png", optimize=True)
    print("icons written")


def main():
    build_desktop_wallpaper()
    build_lock_wallpaper()
    build_grub_background()
    build_icons()


if __name__ == "__main__":
    main()
