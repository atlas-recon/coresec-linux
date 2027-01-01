from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "applications"))
from corelib.wallpaper_safety import normalize_wallpaper_image


class WallpaperSafetyTests(unittest.TestCase):
    def test_large_photo_is_scaled_to_4k_before_plasma_loads_it(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "day.jpg"
            Image.new("RGB", (5000, 3000), (80, 120, 160)).save(source)
            with patch.dict(os.environ, {"HOME": str(root / "home")}):
                normalized = normalize_wallpaper_image(source)
                with Image.open(normalized) as result:
                    self.assertLessEqual(result.width, 3840)
                    self.assertLessEqual(result.height, 2160)
                    self.assertEqual(result.format, "JPEG")

    def test_transparent_image_keeps_alpha(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "daily.png"
            Image.new("RGBA", (80, 60), (40, 90, 130, 120)).save(source)
            with patch.dict(os.environ, {"HOME": str(root / "home")}):
                normalized = normalize_wallpaper_image(source)
                with Image.open(normalized) as result:
                    self.assertEqual(result.format, "PNG")
                    self.assertEqual(result.mode, "RGBA")

    def test_rejects_huge_dimensions_before_decoding_pixels(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "huge.jpg"
            source.write_bytes(b"valid source path for mocked image")
            opened = MagicMock()
            opened.width = 10000
            opened.height = 5000
            opened.__enter__.return_value = opened
            with patch.dict(os.environ, {"HOME": str(root / "home")}), patch("PIL.Image.open", return_value=opened):
                with self.assertRaisesRegex(ValueError, "40-megapixel"):
                    normalize_wallpaper_image(source)
            opened.thumbnail.assert_not_called()

    def test_rejects_non_image_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "not-image.jpg"
            source.write_text("not an image", encoding="utf-8")
            with self.assertRaises(ValueError):
                normalize_wallpaper_image(source)


if __name__ == "__main__":
    unittest.main()
