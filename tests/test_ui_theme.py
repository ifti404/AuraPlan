"""Tests for the Qt theme layer: palettes, fonts, px and the interface scale."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
for part in ("app/backend", "app/ui"):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

import preferences  # noqa: E402

from PyQt6.QtGui import QFont  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import theme  # noqa: E402
import icons  # noqa: E402


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.preferences_path = preferences.path
        cls.addClassCleanup(setattr, preferences, "path", cls.preferences_path)
        preferences.path = lambda: Path(cls.temporary.name) / "ui.json"

    def tearDown(self):
        theme.set_choice("Auto")
        theme.set_mode("dark")
        theme.set_ui_scale(1.0)

    def test_dark_and_light_have_every_key(self):
        dark = dict(theme.PALETTES["dark"])
        light = dict(theme.PALETTES["light"])
        self.assertEqual(set(dark), set(light))
        for key in ("bg", "surface", "text", "accent", "track", "warn", "danger"):
            self.assertIn(key, dark)
        self.assertEqual(dark["warn"], dark["danger"])
        self.assertEqual(light["warn"], light["danger"])
        theme.set_mode("light")
        self.assertEqual(theme.t("bg"), light["bg"])
        theme.set_mode("dark")
        self.assertEqual(theme.t("bg"), dark["bg"])

    def test_installed_icon_art_loads_for_both_themes(self):
        for mode in ("dark", "light"):
            theme.set_mode(mode)
            pixmap = icons.asset_pixmap("calendar.png", "muted", 20)
            self.assertFalse(pixmap.isNull())
            self.assertGreater(pixmap.width(), 0)

    def test_requested_green_palette(self):
        light = theme.PALETTES["light"]
        self.assertEqual(light["bg"], "#E8F5E9")
        self.assertEqual(light["surface_alt"], "#A5D6A7")
        self.assertEqual(light["accent_mid"], "#66BB6A")
        self.assertEqual(light["accent"], "#1B5E20")

    def test_unknown_mode_falls_back_to_dark(self):
        theme.set_mode("sepia")
        self.assertEqual(theme.mode(), "dark")

    def test_choice_is_stored_and_applied(self):
        stored = theme.set_choice("150%")
        self.assertEqual(stored, "150%")
        self.assertEqual(preferences.get(theme.KEY), "150%")
        self.assertAlmostEqual(theme.scale(), 1.5)
        self.assertEqual(theme.px(100), 150)

    def test_invalid_choice_becomes_auto(self):
        self.assertEqual(theme.set_choice("everything"), "Auto")
        self.assertEqual(theme.scale(), 1.0)
        self.assertEqual(theme.px(40), 40)

    def test_fonts_grow_with_the_scale(self):
        theme.set_ui_scale(1.0)
        base = theme.font("body").pointSize()
        theme.set_ui_scale(1.5)
        scaled = theme.font("body").pointSize()
        self.assertGreaterEqual(scaled, round(base * 1.5) - 1)
        self.assertEqual(theme.font("display", "black").weight(), QFont.Weight.Bold)

    def test_stylesheet_contains_the_palette_and_is_regenerated(self):
        theme.set_mode("dark")
        dark = theme.stylesheet()
        self.assertIn(theme.PALETTES["dark"]["bg"], dark)
        self.assertIn("QFrame#card", dark)
        theme.set_mode("light")
        light = theme.stylesheet()
        self.assertIn(theme.PALETTES["light"]["bg"], light)
        self.assertNotEqual(dark, light)

    def test_stylesheet_scales_spacing(self):
        theme.set_ui_scale(1.0)
        base = theme.stylesheet()
        theme.set_ui_scale(1.5)
        scaled = theme.stylesheet()
        self.assertNotEqual(base, scaled)

    def test_mix_interpolates(self):
        self.assertEqual(theme.mix("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(theme.mix("#000000", "#ffffff", 0.0), "#000000")
        self.assertEqual(theme.mix("#000000", "#ffffff", 1.0), "#ffffff")


if __name__ == "__main__":
    unittest.main()
