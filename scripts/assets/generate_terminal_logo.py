#!/usr/bin/env python3
"""Render the real CoreSec light logo as 24-bit ANSI half-block art for the terminal."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
src = Image.open(ROOT / "branding" / "derived" / "coresec-logo-light.png").convert("RGBA")
W = 46
H = max(1, round(src.height * W / src.width))
img = src.resize((W, H), Image.Resampling.LANCZOS)
px = img.load()

def is_opaque(p):
    return p[3] >= 110

lines = []
for y in range(0, H, 2):
    out = []
    for x in range(W):
        top = px[x, y] if y < H else (0, 0, 0, 0)
        bot = px[x, y + 1] if y + 1 < H else (0, 0, 0, 0)
        t = is_opaque(top)
        b = is_opaque(bot)
        if not t and not b:
            out.append("\x1b[0m ")
        elif t and b:
            out.append(f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m\x1b[48;2;{bot[0]};{bot[1]};{bot[2]}m▀")
        elif t:
            out.append(f"\x1b[0m\x1b[38;2;{top[0]};{top[1]};{top[2]}m▀")
        else:
            out.append(f"\x1b[0m\x1b[38;2;{bot[0]};{bot[1]};{bot[2]}m▄")
    lines.append("".join(out) + "\x1b[0m")
out = "\n".join(lines) + "\n"
dst = ROOT / "configuration" / "shell" / "coresec-logo.ansi"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(out, encoding="utf-8")
print(f"wrote {dst} ({W}x{H} px, {len(lines)} rows, {len(out)} bytes)")
