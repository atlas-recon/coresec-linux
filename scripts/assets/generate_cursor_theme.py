#!/usr/bin/env python3
"""Build the CoreSec XCursor theme from animations/cursor-src PNG frames.

Pure Python + Pillow, no xcursorgen required. Writes standard Xcursor binary files
(little-endian, image type 0xfffd0002) for sizes 24/32/48/64 and duplicates the
files under the standard cursor names so the theme also works from Windows-hosted
project checkouts where symlinks are unreliable.

Usage: python3 scripts/assets/generate_cursor_theme.py [--out DIR]
"""
from __future__ import annotations

import argparse
import struct
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "animations" / "cursor-src"
DEFAULT_OUT = ROOT / "icons" / "CoreSec" / "cursors"

# Hotspots in the 64x64 source coordinates.
HOTSPOTS = {
    "left_ptr": (5, 3),
    "xterm": (32, 32),
    "crosshair": (32, 32),
    "hand2": (24, 8),
    "sb_h_double_arrow": (32, 32),
    "sb_v_double_arrow": (32, 32),
    "fleur": (32, 32),
    "pencil": (12, 50),
    "watch": (32, 32),
}

SIZES = (24, 32, 48, 64)
IMAGE_TYPE = 0xFFFD0002
MAGIC = b"Xcur"
HEADER_LEN = 16
TOC_LEN = 12
CHUNK_HEADER_LEN = 36


def xcursor_image_chunk(img: Image.Image, nominal: int, hot_x: int, hot_y: int, delay: int) -> bytes:
    """One Xcursor image chunk: 36-byte header + premultiplied ARGB uint32 pixels."""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    pixels = bytearray(w * h * 4)
    off = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a < 255:
                r = (r * a + 127) // 255
                g = (g * a + 127) // 255
                b = (b * a + 127) // 255
            argb = (a << 24) | (r << 16) | (g << 8) | b
            struct.pack_into("<I", pixels, off, argb)
            off += 4
    header = struct.pack(
        "<IIIIIIIII", CHUNK_HEADER_LEN, IMAGE_TYPE, nominal, 1, w, h, hot_x, hot_y, delay
    )
    return header + bytes(pixels)


def build_cursor(frames: list[Path], hotspot: tuple[int, int], sizes: tuple[int, ...]) -> bytes:
    images: list[bytes] = []
    for size in sizes:
        scale = size / 64.0
        hx = max(0, min(size - 1, int(round(hotspot[0] * scale))))
        hy = max(0, min(size - 1, int(round(hotspot[1] * scale))))
        for idx, frame in enumerate(frames):
            im = Image.open(frame).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
            delay = 60 if len(frames) > 1 else 0  # milliseconds per animation frame
            images.append(xcursor_image_chunk(im, size, hx, hy, delay))
    ntoc = len(images)
    header = MAGIC + struct.pack("<III", HEADER_LEN, 0x10000, ntoc)
    pos = HEADER_LEN + ntoc * TOC_LEN
    toc = bytearray()
    for idx, chunk in enumerate(images):
        nominal = sizes[idx // len(frames)]
        toc += struct.pack("<III", IMAGE_TYPE, nominal, pos)
        pos += len(chunk)
    return header + bytes(toc) + b"".join(images)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    shapes: dict[str, bytes] = {}
    for name, (hx, hy) in HOTSPOTS.items():
        if name == "watch":
            frames = [SRC / f"watch_{i:02d}.png" for i in range(12)]
        else:
            frames = [SRC / f"{name}.png"]
        missing = [f for f in frames if not f.exists()]
        if missing:
            raise SystemExit(f"missing cursor source frames: {missing}")
        shapes[name] = build_cursor(frames, (hx, hy), SIZES)

    # Standard Xcursor names -> CoreSec shape. Duplicated (not symlinked) for portability.
    aliases = {
        "left_ptr": "left_ptr", "default": "left_ptr", "arrow": "left_ptr", "top_left_arrow": "left_ptr",
        "top_left_corner": "left_ptr", "right_ptr": "left_ptr", "draft_large": "left_ptr",
        "draft_small": "left_ptr", "context_menu": "left_ptr", "help": "left_ptr", "question_arrow": "left_ptr",
        "left_side": "left_ptr", "right_side": "left_ptr", "wayland-cursor": "left_ptr",
        "xterm": "xterm", "ibeam": "xterm", "text": "xterm",
        "crosshair": "crosshair", "cross": "crosshair", "tcross": "crosshair", "plus": "crosshair",
        "cell": "crosshair", "target": "crosshair", "dnd-no-drop": "crosshair", "not-allowed": "crosshair",
        "no-drop": "crosshair", "forbidden": "crosshair", "circle": "crosshair",
        "hand2": "hand2", "hand1": "hand2", "hand": "hand2", "pointing_hand": "hand2", "pointer": "hand2",
        "openhand": "hand2", "closedhand": "hand2", "grab": "hand2", "grabbing": "hand2",
        "alias": "hand2", "copy": "hand2", "link": "hand2", "dnd-link": "hand2", "dnd-copy": "hand2",
        "sb_h_double_arrow": "sb_h_double_arrow", "h_double_arrow": "sb_h_double_arrow",
        "e-resize": "sb_h_double_arrow", "w-resize": "sb_h_double_arrow", "ew-resize": "sb_h_double_arrow",
        "col-resize": "sb_h_double_arrow", "split_h": "sb_h_double_arrow", "size_hor": "sb_h_double_arrow",
        "sb_v_double_arrow": "sb_v_double_arrow", "v_double_arrow": "sb_v_double_arrow",
        "n-resize": "sb_v_double_arrow", "s-resize": "sb_v_double_arrow", "ns-resize": "sb_v_double_arrow",
        "row-resize": "sb_v_double_arrow", "split_v": "sb_v_double_arrow", "size_ver": "sb_v_double_arrow",
        "fleur": "fleur", "move": "fleur", "all-scroll": "fleur", "size_all": "fleur",
        "nesw-resize": "fleur", "nwse-resize": "fleur", "size_fdiag": "fleur", "size_bdiag": "fleur",
        "bd_double_arrow": "fleur", "fd_double_arrow": "fleur",
        "pencil": "pencil", "dnd-move": "pencil",
        "wait": "watch", "watch": "watch", "progress": "watch", "half-busy": "watch", "left_ptr_watch": "watch",
    }
    for alias, shape in aliases.items():
        (out / alias).write_bytes(shapes[shape])
        (out / f"{alias}.core").write_bytes(shapes[shape])
        (out / f"{alias}.core").chmod(0o644)
    # Fix primary names (aliases dict already contains them, but ensure exact)
    (out / "index.theme").write_text(
        "[Icon Theme]\n"
        "Name=CoreSec\n"
        "Comment=CoreSec Linux cursor theme — original violet/neon-green cursors\n"
        "Example=default\n"
        "Inherits=breeze_cursors,Adwaita\n"
        "\n"
        "[X-Cursor-Theme]\n"
        "Name=CoreSec\n",
        encoding="utf-8",
    )
    print(f"[cursor] wrote CoreSec Xcursor theme to {out} ({len(aliases)} cursor names, sizes {SIZES})")


if __name__ == "__main__":
    main()
