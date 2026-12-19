"""Windows autostart shortcut tests (skipped elsewhere)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

import startup  # noqa: E402


@unittest.skipUnless(startup.is_supported(), "Windows only")
class StartupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        # Never touch the real Startup folder in tests.
        startup.disable(folder=self.folder)

    def test_command_targets_main_py(self):
        target, arguments, workdir = startup.command()
        self.assertIn("python", Path(target).name.casefold())
        self.assertIn("main.py", arguments)
        self.assertTrue(Path(workdir).is_dir())

    def test_enable_and_disable(self):
        self.assertFalse(startup.is_enabled(folder=self.folder))
        link = startup.enable(folder=self.folder)
        self.assertTrue(link.is_file())
        self.assertTrue(startup.is_enabled(folder=self.folder))
        self.assertEqual(link.name, "AuraPlan.lnk")
        self.assertTrue(startup.disable(folder=self.folder))
        self.assertFalse(startup.is_enabled(folder=self.folder))
        self.assertFalse(startup.disable(folder=self.folder))

    def test_enable_is_idempotent(self):
        first = startup.enable(folder=self.folder)
        second = startup.enable(folder=self.folder)
        self.assertEqual(first, second)
        self.assertTrue(second.is_file())


if __name__ == "__main__":
    unittest.main()
