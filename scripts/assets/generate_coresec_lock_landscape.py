#!/usr/bin/env python3
"""CoreSec Linux — liquid-glass lock screen landscape.

Paints a serene, neutral pearl-dawn alpine lake scene (no neon / no electric blue):
  * soft slate-to-pearl-to-peach sky with lit cloud strata and a hazy low sun
  * layered mountain ranges with snow caps and atmospheric haze
  * a mirror lake reflecting the whole scene with gentle ripples and sun glitter
  * pine headlands / shore in a separate RGBA foreground layer + depth mask (parallax)

Outputs:
  wallpapers/static/coresec-lock.jpg
  wallpapers/static/coresec-lock-fg.png
  wallpapers/static/coresec-lock-mask.png
  themes/sddm/coresec/{background.jpg,background.png,foreground.png,depth-mask.png}
"""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
W, H = 2560, 1440
HORIZON = 0.575 * H          # lake horizon line


# --------------------------------------------------------------------------- helpers
def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-9), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def value_noise(h, w, cells_x, cells_y, seed):
    """Smooth 2D value noise in [0,1]."""
    r = np.random.default_rng(seed)
    grid = r.random((cells_y + 2, cells_x + 2)).astype(np.float32)
    ys = np.linspace(0, cells_y, h, endpoint=False)
    xs = np.linspace(0, cells_x, w, endpoint=False)
    y0 = ys.astype(int); fy = ys - y0; fy = fy * fy * (3 - 2 * fy)
    x0 = xs.astype(int); fx = xs - x0; fx = fx * fx * (3 - 2 * fx)
    g00 = grid[y0][:, x0]; g01 = grid[y0][:, x0 + 1]
    g10 = grid[y0 + 1][:, x0]; g11 = grid[y0 + 1][:, x0 + 1]
    top = g00 * (1 - fx)[None, :] + g01 * fx[None, :]
    bot = g10 * (1 - fx)[None, :] + g11 * fx[None, :]
    return top * (1 - fy)[:, None] + bot * fy[:, None]


def fbm(h, w, seed, cells_x=6, cells_y=4, octaves=5, gain=0.52):
    out = np.zeros((h, w), dtype=np.float32)
    amp, tot = 1.0, 0.0
    cx, cy = float(cells_x), float(cells_y)
    for o in range(octaves):
        out += amp * value_noise(h, w, max(1, int(cx)), max(1, int(cy)), seed + o * 17)
        tot += amp
        amp *= gain
        cx *= 2
        cy *= 2
    return out / tot


def blur1d(arr, sigma):
    r = int(sigma * 3)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(arr, (r, r), mode="edge")
    return np.convolve(pad, k, mode="valid").astype(np.float32)


def ridge_from_peaks(w, base_y, peaks, seed=1, crag=0.16):
    """Silhouette y(x) from explicit peaks: list of (centre 0..1, height px, half-width 0..1, sharpness)."""
    xs = np.linspace(0, 1, w, dtype=np.float32)
    y = np.zeros(w, dtype=np.float32)          # height above base
    r = np.random.default_rng(seed)
    for (c, hgt, wid, sharp) in peaks:
        d = np.abs(xs - c) / wid
        prof = np.clip(1 - d, 0, 1) ** sharp
        # slightly asymmetric shoulder so peaks don't look like perfect cones
        skew = 1.0 + 0.22 * np.tanh((xs - c) / (wid * 0.45))
        y = np.maximum(y, hgt * prof * skew * (xs > c) + hgt * prof * (xs <= c))
    # craggy detail weighted by local height so valley floors stay calm
    env = y / max(1.0, y.max())
    for k, a in ((11, 0.11), (23, 0.075), (47, 0.05), (97, 0.032), (173, 0.016)):
        grid = r.random(k + 2)
        xi = xs * k
        i0 = np.floor(xi).astype(int); f = xi - i0; f = f * f * (3 - 2 * f)
        n = grid[i0] * (1 - f) + grid[i0 + 1] * f
        y += (n - 0.5) * 2.0 * crag * a * (0.35 + 0.65 * env) * max(1.0, y.max())
    return (base_y - y).astype(np.float32)


def tonemap(img):
    x = np.clip(img, 0, None) / 255.0
    x = x / (1.0 + 0.30 * x) * 1.16
    return (np.clip(x, 0, 1) ** 0.98 * 255.0).astype(np.float32)


# --------------------------------------------------------------------------- scene
def build():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    t_y = yy / H
    t_x = xx / W
    hor = HORIZON

    # ---------------------------------------------------------------- sky gradient
    stops = [
        (0.00, (74, 86, 104)),
        (0.16, (108, 120, 136)),
        (0.32, (152, 160, 170)),
        (0.44, (202, 198, 194)),
        (0.53, (236, 220, 204)),
        (0.575, (246, 226, 204)),
    ]
    sky = np.zeros((H, W, 3), dtype=np.float32)
    filled = np.zeros((H, W), dtype=bool)
    for (p0, c0), (p1, c1) in zip(stops[:-1], stops[1:]):
        f = smoothstep(p0, p1, t_y)
        m = (t_y >= p0) & ~filled
        for ch in range(3):
            sky[..., ch] = np.where(m, lerp(c0[ch], c1[ch], f), sky[..., ch])
        filled |= m

    # low hazy sun, just above the horizon; composition keeps a valley under it
    sx, sy = 0.365 * W, hor - 62
    d_sun = np.sqrt(((xx - sx) / 1.0) ** 2 + ((yy - sy) * 1.55) ** 2)
    glow_wide = np.exp(-(d_sun / 760.0) ** 1.55)
    glow_mid = np.exp(-(d_sun / 300.0) ** 1.5)
    glow_core = np.exp(-(d_sun / 58.0) ** 2.0)
    sky += glow_wide[..., None] * np.array([40, 30, 20], dtype=np.float32)
    sky += glow_mid[..., None] * np.array([54, 40, 24], dtype=np.float32)
    sky += glow_core[..., None] * np.array([110, 96, 74], dtype=np.float32)
    # gentle rose band low in the sky opposite the sun
    rose = np.exp(-((yy - (hor - 120)) / 150.0) ** 2) * np.exp(-((xx - 0.78 * W) / (0.34 * W)) ** 2)
    sky += rose[..., None] * np.array([16, 2, -4], dtype=np.float32)

    # cloud strata: many cells horizontally, few vertically -> long horizontal bands
    n1 = fbm(H, W, 101, cells_x=3, cells_y=16, octaves=4, gain=0.55)
    n2 = fbm(H, W, 211, cells_x=6, cells_y=34, octaves=3, gain=0.55)
    cloud = smoothstep(0.50, 0.78, n1 * 0.70 + n2 * 0.30)
    cloud *= smoothstep(0.01, 0.14, t_y) * (1 - smoothstep(hor - 360, hor - 30, yy))
    lit = np.exp(-((np.abs(xx - sx) / 1050.0) ** 2))
    c_top = np.array([116, 124, 138], dtype=np.float32)
    c_lit = np.array([255, 238, 218], dtype=np.float32)
    tint = (0.25 + 0.75 * lit)[..., None]
    ccol = c_top * (1 - tint) + c_lit * tint
    sky = sky * (1 - cloud[..., None] * 0.66) + ccol * (cloud * 0.66)[..., None]
    # thin high cirrus
    cir = smoothstep(0.58, 0.84, fbm(H, W, 307, cells_x=2, cells_y=9, octaves=3, gain=0.5))
    cir *= (1 - smoothstep(0.26, 0.44, t_y)) * 0.30
    sky = sky * (1 - cir[..., None]) + np.array([196, 198, 202], dtype=np.float32) * cir[..., None]

    # ---------------------------------------------------------------- mountains (back -> front)
    # (peaks, base_y, body_top, body_bottom, haze colour, haze base mix, snow, crag)
    hh = H
    far_peaks = [
        (0.05, 300, 0.16, 1.9), (0.19, 460, 0.15, 1.7), (0.31, 330, 0.10, 1.95),
        (0.43, 300, 0.12, 1.85), (0.545, 270, 0.09, 2.0), (0.655, 490, 0.17, 1.6),
        (0.80, 410, 0.14, 1.8), (0.945, 350, 0.15, 1.9),
    ]
    mid_peaks = [
        (0.015, 230, 0.12, 2.0), (0.12, 310, 0.12, 1.9), (0.255, 235, 0.10, 2.05),
        (0.555, 150, 0.10, 2.1), (0.70, 285, 0.13, 1.9), (0.825, 205, 0.11, 2.0),
        (0.935, 300, 0.12, 1.85),
    ]
    near_peaks = [
        (0.0, 125, 0.17, 2.1), (0.095, 155, 0.13, 2.1), (0.19, 100, 0.10, 2.2),
        (0.47, 86, 0.10, 2.2), (0.585, 112, 0.11, 2.1), (0.71, 145, 0.12, 2.0),
        (0.84, 120, 0.10, 2.15), (0.95, 165, 0.11, 2.0),
    ]
    ranges = [
        dict(peaks=far_peaks, base_y=hor - 18, top=(92, 106, 128), bot=(150, 157, 168),
             haze=(232, 218, 204), mix=0.36, snow=0.95, crag=0.46, seed=11, snowline=0.86, depth_fog=0.40),
        dict(peaks=mid_peaks, base_y=hor - 2, top=(60, 73, 94), bot=(112, 121, 134),
             haze=(206, 196, 188), mix=0.20, snow=0.85, crag=0.42, seed=23, snowline=0.84, depth_fog=0.33),
        dict(peaks=near_peaks, base_y=hor + 10, top=(36, 44, 58), bot=(66, 75, 90),
             haze=(130, 134, 142), mix=0.08, snow=0.35, crag=0.34, seed=37, snowline=0.90, depth_fog=0.25),
    ]
    scene = sky.copy()
    lowfreq = fbm(H, W, 777, cells_x=10, cells_y=6, octaves=3, gain=0.5)
    rock_tex = fbm(H, W, 888, cells_x=48, cells_y=28, octaves=4, gain=0.55)
    for rg in ranges:
        ry = ridge_from_peaks(W, rg["base_y"], rg["peaks"], seed=rg["seed"], crag=rg["crag"])
        depth = yy - ry[None, :]
        inside = depth >= 0
        dy = np.clip(depth, 0, None)
        # vertical body gradient (lighter toward the ridge, darker toward the base) + haze
        vfade = np.exp(-dy / (rg["depth_fog"] * H * 0.55))
        col = np.zeros((H, W, 3), dtype=np.float32)
        for ch in range(3):
            base_col = lerp(rg["top"][ch], rg["bot"][ch], 1 - vfade)
            col[..., ch] = lerp(base_col, rg["haze"][ch], rg["mix"] + (1 - rg["mix"]) * (1 - vfade) * 0.30)
        # large-scale sun-side warmth + rock variation (2D, never columnar)
        sunside = np.exp(-((xx - sx) / (0.34 * W)) ** 2)
        col *= (0.94 + 0.10 * sunside)[..., None]
        col += ((rock_tex - 0.5) * 16.0 + (lowfreq - 0.5) * 20.0)[..., None] * (0.30 + 0.70 * vfade[..., None])
        # snow: altitude-based caps on each peak, ragged edge from 2D noise
        peak_h = (rg["base_y"] - ry)[None, :]
        rel_h = dy / np.maximum(peak_h, 1.0)               # 0 at ridge -> 1 at base
        ragged = (fbm(H, W, rg["seed"] + 400, cells_x=36, cells_y=26, octaves=4) - 0.5)
        # snow cap: only near the ridge crest of genuinely high peaks, with a ragged 2D lower edge
        snow_field = 1.0 - rel_h + ragged * 0.26
        snow_mask = smoothstep(rg["snowline"] - 0.035, rg["snowline"] + 0.035, snow_field) * smoothstep(160, 300, peak_h)
        snow_mask = np.asarray(Image.fromarray(np.clip(snow_mask * 255, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
        # snow lit by sun: warm on the left faces, cooler grey on the far side
        snow_lit = np.array([255, 246, 234], dtype=np.float32) * (0.80 + 0.24 * sunside + 0.08 * (rock_tex - 0.5))[..., None]
        snow_shadow = np.array([176, 184, 196], dtype=np.float32)
        snow_col = snow_lit * (0.35 + 0.65 * lit[..., None]) + snow_shadow * (0.65 * (1 - lit[..., None]))
        mixs = (snow_mask * rg["snow"])[..., None]
        col = col * (1 - mixs) + snow_col * mixs
        # thin luminous rim along the ridge crest (sun catches the ridge line)
        rim = np.exp(-dy / 2.2) * (0.30 + 0.55 * sunside) * 0.42
        col += rim[..., None] * np.array([255, 240, 220], dtype=np.float32)
        m = inside[..., None]
        scene = scene * (1 - m) + col * m

    # valley mist band above the horizon
    mist_n = 0.55 + 0.45 * fbm(H, W, 401, cells_x=10, cells_y=3, octaves=3)
    mist = np.exp(-((yy - (hor - 14)) / 42.0) ** 2) * mist_n * 0.62
    scene = scene * (1 - mist[..., None]) + np.array([242, 230, 216], dtype=np.float32) * mist[..., None]

    # ---------------------------------------------------------------- lake reflection
    hor_i = int(round(hor))
    lake_h = H - hor_i
    src_rows = np.clip((hor_i - np.arange(lake_h) * 1.04).astype(int), 0, hor_i - 1)
    refl = scene[src_rows, :, :].copy()
    dist = (np.arange(lake_h, dtype=np.float32)[:, None] + 1) / lake_h      # 0 at shore -> 1 bottom
    # ripples: horizontal displacement growing toward the viewer
    wn = value_noise(lake_h, W, 8, 44, 501)
    shift = np.sin(dist * 52.0 + wn * 10.0) * (0.8 + 13.0 * dist ** 1.3) + (value_noise(lake_h, W, 5, 70, 502) - 0.5) * (2.0 + 26.0 * dist)
    idx = np.clip((np.arange(W, dtype=np.float32)[None, :] + shift).astype(int), 0, W - 1)
    refl = np.take_along_axis(refl, idx[..., None].repeat(3, axis=2), axis=1)
    refl_img = Image.fromarray(np.clip(refl, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(1.1))
    refl = np.asarray(refl_img, dtype=np.float32)
    # slightly desaturated, cooler & deeper toward the bottom
    lum = refl.mean(axis=2, keepdims=True)
    refl = refl * 0.88 + lum * 0.12
    water_deep = np.array([52, 64, 80], dtype=np.float32)
    tf = (0.10 + 0.54 * dist ** 1.05)[..., None]
    refl = refl * (1 - tf) + water_deep * tf
    # long soft vertical light column from the sun
    col_col = np.exp(-((np.arange(W, dtype=np.float32) - sx) / (60.0 + 260.0 * dist)) ** 2) * (0.16 * np.exp(-dist * 1.1) + 0.05)
    refl += col_col[..., None] * np.array([255, 236, 210], dtype=np.float32)
    # sun glitter: soft horizontal dashes concentrated under the sun
    glit = np.zeros((lake_h, W), dtype=np.float32)
    r_g = np.random.default_rng(77)
    for _ in range(520):
        gy = int(r_g.random() ** 1.8 * (lake_h - 6)) + 1
        spread = 14 + gy * 0.34
        gx = int(sx + r_g.normal(0, spread))
        gl = int(6 + r_g.random() * (9 + gy * 0.085))
        gh = 1 if gy < 160 else 2
        x0, x1 = max(0, gx - gl), min(W, gx + gl)
        if x1 <= x0:
            continue
        glit[gy:gy + gh, x0:x1] += (0.30 + 0.70 * r_g.random()) * np.exp(-((np.arange(x0, x1) - gx) / (gl * 0.52 + 1e-6)) ** 2)
    glit = np.asarray(Image.fromarray((np.clip(glit, 0, 1.5) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32) / 255.0
    glit_soft = glit * (0.35 + 0.65 * np.exp(-dist * 1.6))
    refl += glit_soft[..., None] * np.array([255, 240, 218], dtype=np.float32) * 0.85
    # quiet sheen bands
    band = value_noise(lake_h, W, 4, 60, 909)
    sheen = smoothstep(0.62, 0.90, band) * 0.10 * (0.3 + 0.7 * dist)
    refl += sheen[..., None] * np.array([250, 244, 236], dtype=np.float32)

    scene[hor_i:, :, :] = refl
    # bright shoreline seam
    shore = np.exp(-((yy - hor) / 2.2) ** 2) * 0.5
    scene = scene * (1 - shore[..., None] * 0.55) + np.array([252, 240, 224], dtype=np.float32) * (shore[..., None] * 0.55)

    # gentle vignette
    vg = 1.0 - 0.28 * smoothstep(0.55, 1.15, np.sqrt(((t_x - 0.5) * 1.12) ** 2 + ((t_y - 0.52) * 1.02) ** 2) * 1.32)
    scene *= vg[..., None]

    base = Image.fromarray(np.clip(tonemap(scene), 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # ---------------------------------------------------------------- foreground layer (parallax)
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)

    def pine(d, x, base_y_, h_, w_, col):
        tiers = max(7, int(h_ / 22))
        trunk_w = max(3, int(w_ * 0.09))
        d.rectangle([x - trunk_w // 2, base_y_ - h_ * 0.14, x + trunk_w // 2, base_y_], fill=col)
        for i in range(tiers):
            f = i / (tiers - 1)
            ty = base_y_ - h_ * (0.09 + 0.90 * (1 - f))
            half = w_ * (0.5 * (1 - f) ** 0.9 + 0.03)
            th = h_ / tiers * 1.9
            # droop the branch tips slightly
            d.polygon([(x - half, ty + th * 0.66), (x + half, ty + th * 0.66), (x, ty - th * 0.60)], fill=col)

    def headland(side, start_frac_x, baseline_frac_y, inner_frac, slope_rise, seed, n_pines, h_max, h_min, depth_frac):
        """Draw a sloping headland from the screen edge inward, with a cluster of pines."""
        r = np.random.default_rng(seed)
        n = 30
        pts = []
        ts = np.linspace(0, 1, n)
        if side == "right":
            ex = W + 30
        else:
            ex = -30
        edge_x = start_frac_x * W
        span = abs(edge_x - ex)
        ry_ = []
        for t in ts:
            px = lerp(ex, edge_x, t)
            # irregular top edge: undulates, rises slightly toward the inner tip then dips
            py = baseline_frac_y * H - slope_rise * H * np.sin(t * 2.4) + 16 * np.sin(t * 13.0 + r.random() * 0.5) + r.normal(0, 3.2)
            ry_.append((px, py))
        sgn = -1 if side == "right" else 1
        tip_y = ry_[-1][1]
        # inner tip tapers down into the water like a natural point instead of a cut edge
        tip = [
            (edge_x + sgn * 46, tip_y + 46), (edge_x + sgn * 88, tip_y + 128),
            (edge_x + sgn * 116, tip_y + 236), (edge_x + sgn * 132, H + 40),
        ]
        poly = [(ex, H + 40)] + [(int(px), int(py)) for px, py in ry_] + [(int(px), int(py)) for px, py in tip]
        fd.polygon(poly, fill=(22, 27, 34, 255))
        # pines: concentrated toward the inner 80% of the headland, overlapping
        for i in range(n_pines):
            t = 0.06 + 0.86 * (i / max(1, n_pines - 1)) + r.normal(0, 0.02)
            t = min(0.93, max(0.03, t))
            k = int(t * (n - 1))
            px = lerp(ex, edge_x, t) + r.normal(0, 14)
            py = ry_[k][1] + 16 + r.random() * 20
            f = i / max(1, n_pines - 1)
            hgt = lerp(h_max, h_min, f ** 0.8) * (0.70 + r.random() * 0.55)
            wid = hgt * (0.32 + r.random() * 0.09)
            col = (14, 18, 24, 255) if r.random() < 0.55 else (20, 25, 32, 255)
            pine(fd, int(px), int(py), int(hgt), int(wid), col)

    # a softer, further tree-line strip behind the headlands for depth
    pines_far = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pfd = ImageDraw.Draw(pines_far)
    rf = np.random.default_rng(808)
    for (x0, x1, by, cnt, hm) in ((W * 0.74, W * 0.99, H * 0.665, 26, 92), (0.0, W * 0.155, H * 0.735, 20, 70)):
        for i in range(cnt):
            px = lerp(x0, x1, rf.random())
            hgt = hm * (0.55 + rf.random() * 0.7)
            pine(pfd, int(px), int(by + rf.normal(0, 8)), int(hgt), int(hgt * 0.36), (58, 68, 82, 190))
    pines_far = pines_far.filter(ImageFilter.GaussianBlur(1.4))
    fg.alpha_composite(pines_far)

    headland("right", 0.795, 0.735, 0.0, 0.035, 303, 30, 330, 150, None)
    headland("left", 0.175, 0.795, 0.0, 0.028, 404, 24, 235, 110, None)

    # low foreground bank (shore) with a few rocks
    rb = np.random.default_rng(505)
    bank = [(0, H + 2)]
    for xb in np.linspace(0, W, 110):
        edge = 0.962 - 0.018 * np.sin(xb / W * 3.1 + 0.4) - 0.010 * np.sin(xb / W * 9.5 + 1.0) + rb.normal(0, 0.0028)
        bank.append((int(xb), int(H * edge)))
    bank.append((W, H + 2))
    fd.polygon(bank, fill=(15, 19, 25, 255))
    for _ in range(26):
        bx = rb.random() * W
        bw = 30 + rb.random() * 80
        bh = 8 + rb.random() * 16
        by = H * 0.962 - 0.018 * H * np.sin(bx / W * 3.1 + 0.4)
        fd.ellipse([bx - bw / 2, by - bh, bx + bw / 2, by + bh], fill=(19, 24, 31, 255))

    fg = fg.filter(ImageFilter.GaussianBlur(0.6))
    fg_arr = np.asarray(fg, dtype=np.float32)
    alpha = fg_arr[..., 3] / 255.0

    # soft pearl rim light on top edges of near silhouettes
    a_shift = np.roll(alpha, 5, axis=0)
    edge = np.clip(alpha - a_shift, 0, 1) * alpha
    edge_blur = np.asarray(Image.fromarray((edge * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32) / 255.0
    sun_fall = 0.30 + 0.70 * np.exp(-((np.abs(xx - sx) / 1250.0) ** 2)) * (1 - 0.5 * smoothstep(0.55, 1.0, t_y))
    rim = np.clip(edge_blur * 2.2, 0, 1) * sun_fall
    fg_rgb = fg_arr[..., :3].copy()
    fg_rgb += rim[..., None] * np.array([226, 222, 214], dtype=np.float32) * 0.55
    fg_rgb += ((fbm(H, W, 606, cells_x=12, cells_y=8, octaves=3) - 0.5) * 7.0 * alpha)[..., None]

    fg_arr2 = np.zeros((H, W, 4), dtype=np.uint8)
    fg_arr2[..., :3] = np.clip(fg_rgb, 0, 255).astype(np.uint8)
    fg_arr2[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    fg_img = Image.fromarray(fg_arr2, "RGBA")
    mask = Image.fromarray(fg_arr2[..., 3], "L")

    final = base.copy()
    final.alpha_composite(fg_img)
    final_rgb = final.convert("RGB")

    out_dir = ROOT / "wallpapers/static"
    out_dir.mkdir(parents=True, exist_ok=True)
    final_rgb.save(out_dir / "coresec-lock.jpg", quality=93, subsampling=1, optimize=True)
    fg_img.save(out_dir / "coresec-lock-fg.png", optimize=True)
    mask.save(out_dir / "coresec-lock-mask.png", optimize=True)

    sddm_dir = ROOT / "themes/sddm/coresec"
    sddm_dir.mkdir(parents=True, exist_ok=True)
    final_rgb.save(sddm_dir / "background.jpg", quality=93, subsampling=1, optimize=True)
    final_rgb.save(sddm_dir / "background.png", optimize=True)
    fg_img.save(sddm_dir / "foreground.png", optimize=True)
    mask.save(sddm_dir / "depth-mask.png", optimize=True)
    print("lock landscape written:", final_rgb.size)


if __name__ == "__main__":
    build()
