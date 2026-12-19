"""The installed image pack stays usable by buttons and packaged builds."""
import os
import struct
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for part in ("app/backend", "app/ui"):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

from PyQt6.QtWidgets import QApplication  # noqa: E402

import icons  # noqa: E402
import theme  # noqa: E402


class IconAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_control_icon_assets_load_and_tint(self):
        for filename in ("theme-toggle.png", "setting.png", "voice record.png",
                         "record stop.png", "ai voice bubble.png"):
            with self.subTest(filename=filename):
                pixmap = icons.asset_pixmap(filename, "accent", 20)
                self.assertFalse(pixmap.isNull())
                self.assertEqual(pixmap.size().width(), 20)
                self.assertTrue(any(pixmap.toImage().pixelColor(x, y).alpha() > 0
                                    for x in range(20) for y in range(20)))
                self.assertFalse(icons.asset_icon(filename, "accent", 20).isNull())

    def test_window_icon_files_match_the_packaging_spec(self):
        self.assertTrue((icons.ASSET_DIR / "main icon.ico").is_file())
        self.assertTrue((icons.ASSET_DIR / "main icon.png").is_file())
        spec = (ROOT / "AuraPlan.spec").read_text(encoding="utf-8")
        self.assertIn('"main icon.ico"', spec)

    def test_window_icon_carries_the_sizes_windows_asks_for(self):
        """A single 32px image leaves the title bar and taskbar unbranded."""
        data = (icons.ASSET_DIR / "main icon.ico").read_bytes()
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind), (0, 1))
        sizes = set()
        for index in range(count):
            entry = data[6 + index * 16: 6 + (index + 1) * 16]
            width, height = entry[0] or 256, entry[1] or 256
            sizes.add((width, height))
        for size in ((16, 16), (32, 32), (48, 48), (256, 256)):
            with self.subTest(size=size):
                self.assertIn(size, sizes)

    def test_window_icon_is_drawn_on_a_plate_that_survives_dark_taskbars(self):
        """Line art on transparency is invisible over a dark taskbar."""
        from PyQt6.QtCore import QSize

        icon = icons.app_icon()
        self.assertFalse(icon.isNull())
        pixmap = icon.pixmap(QSize(32, 32))
        image = pixmap.toImage()
        self.assertEqual(image.size().width(), 32)
        for x, y in ((2, 2), (29, 2), (2, 29), (16, 16)):
            with self.subTest(pixel=(x, y)):
                self.assertGreater(image.pixelColor(x, y).alpha(), 200)

    def test_named_asset_icons_exist_and_render_in_both_themes(self):
        for mode in ("dark", "light"):
            theme.set_mode(mode)
            for name, filename in icons._ASSET_NAMES.items():
                with self.subTest(mode=mode, icon=name):
                    self.assertTrue((icons.ASSET_DIR / filename).is_file())
                    self.assertFalse(icons.icon(name, "muted", 20).isNull())


if __name__ == "__main__":
    unittest.main()
