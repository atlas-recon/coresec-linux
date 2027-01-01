#!/usr/bin/env python3
"""Generate CoreSec GRUB 2 theme 9-slice pixmaps (no grub-mkfont dependency).

Run after generate_brand_assets.py:  python3 scripts/assets/generate_grub_theme.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
THEME = ROOT / "themes" / "grub" / "coresec"
BOOT = ROOT / "branding" / "boot" / "coresec-grub.png"
S = 16


def nine_slice(
    fill: tuple[int, int, int, int],
    border: tuple[int, int, int, int],
    radius: int = 10,
    border_width: int = 1,
    size: int = S,
    left_accent: tuple[int, int, int, int] | None = None,
) -> dict[str, Image.Image]:
    """Build a proper 9-slice pixmap set (nw, n, ne, w, c, e, sw, s, se).

    Draws a rounded rectangle spanning the full 3*size x 3*size canvas so the
    corners live in nw/ne/sw/se, the edges live in n/s/e/w, and the interior
    lives in c. GRUB scales n/s horizontally, e/w vertically, and c both ways.
    """
    n = size
    dim = n * 3
    # Render at 4x for crisp anti-aliased rounded corners, then downsample.
    scale = 4
    hi = Image.new("RGBA", (dim * scale, dim * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    d.rounded_rectangle(
        (0, 0, dim * scale - 1, dim * scale - 1),
        radius=radius * scale,
        fill=fill,
        outline=border,
        width=max(1, border_width * scale),
    )
    if left_accent is not None:
        # Slim vertical accent bar inside the left edge (only touches nw/w/sw).
        ax0 = 2 * scale
        ax1 = 5 * scale - 1
        ay0 = 5 * scale
        ay1 = (dim - 5) * scale - 1
        d.rounded_rectangle((ax0, ay0, ax1, ay1), radius=scale, fill=left_accent)

    big = hi.resize((dim, dim), Image.Resampling.LANCZOS)
    coords = {
        "nw": (0, 0), "n": (n, 0), "ne": (n * 2, 0),
        "w": (0, n), "c": (n, n), "e": (n * 2, n),
        "sw": (0, n * 2), "s": (n, n * 2), "se": (n * 2, n * 2),
    }
    return {k: big.crop((x, y, x + n, y + n)) for k, (x, y) in coords.items()}


def save_style(prefix: str, parts: dict[str, Image.Image]) -> None:
    for suffix, im in parts.items():
        im.save(THEME / f"{prefix}_{suffix}.png")


def main() -> None:
    THEME.mkdir(parents=True, exist_ok=True)
    art = Image.open(BOOT).convert("RGB")
    art.save(THEME / "background.png")

    # Menu backing: sleek dark glass panel with subtle violet border
    menu_parts = nine_slice(
        fill=(10, 8, 20, 195),
        border=(92, 64, 158, 185),
        radius=12,
        border_width=1,
    )
    save_style("menu", menu_parts)

    # Selected menu item: translucent violet pill + razor-sharp neon-green left stripe
    sel_parts = nine_slice(
        fill=(139, 92, 246, 95),
        border=(167, 139, 250, 225),
        radius=8,
        border_width=1,
        left_accent=(57, 255, 20, 255),
    )
    save_style("select", sel_parts)

    # Boot menu console box (shown only when editing entries / on errors)
    term_parts = nine_slice(
        fill=(6, 6, 12, 232),
        border=(139, 92, 246, 200),
        radius=10,
        border_width=1,
    )
    save_style("terminal_box", term_parts)

    print(f"[grub] wrote theme pixmaps and background.png to {THEME}")


if __name__ == "__main__":
    main()
