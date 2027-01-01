#!/usr/bin/env python3
"""Safe image preparation for wallpaper imports."""
from __future__ import annotations

import hashlib
from pathlib import Path


def normalize_wallpaper_image(path: str | Path) -> Path:
    """Normalize a chosen image to a display-sized local copy before Plasma loads it."""
    from PIL import Image, ImageOps

    source = Path(path).expanduser().resolve(strict=True)
    if source.stat().st_size > 250 * 1024 * 1024:
        raise ValueError("Image is larger than the 250 MiB import limit.")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    target_dir = Path.home() / ".local" / "share" / "coresec" / "wallpapers"
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(source) as opened:
            if opened.width * opened.height > 40_000_000:
                raise ValueError("Image dimensions exceed the 40-megapixel import limit.")
            image = ImageOps.exif_transpose(opened)
            image.thumbnail((3840, 2160), Image.Resampling.LANCZOS)
            has_alpha = image.mode in ("RGBA", "LA") or "transparency" in image.info
            image_format = "PNG" if has_alpha else "JPEG"
            suffix = ".png" if has_alpha else ".jpg"
            target = target_dir / f"{digest.hexdigest()[:20]}{suffix}"
            if target.exists():
                return target
            temporary = target.with_name(target.name + ".tmp")
            try:
                if has_alpha:
                    image.convert("RGBA").save(temporary, format=image_format, optimize=True)
                else:
                    image.convert("RGB").save(temporary, format=image_format, quality=90, optimize=True)
                temporary.replace(target)
            finally:
                if temporary.exists():
                    temporary.unlink()
            return target
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Could not safely read this image: {exc}") from exc
