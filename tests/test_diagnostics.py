"""Diagnostics tests: the log file and the crash hooks (Alpha)."""
import logging
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import diagnostics  # noqa: E402
from diagnostics import (LOGGER_NAME, install_exception_hooks,  # noqa: E402
                         log_path, log_startup, setup_logging)


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.log_dir = Path(tempdir.name)
        # Redirect the log into the temporary folder for this test only.
        original = diagnostics.log_directory
        diagnostics.log_directory = lambda: self.log_dir
        self.addCleanup(setattr, diagnostics, "log_directory", original)
        original_hook = sys.excepthook
        self.addCleanup(setattr, sys, "excepthook", original_hook)
        self._clear_handlers()
        self.addCleanup(self._clear_handlers)

    @staticmethod
    def _clear_handlers():
        logger = logging.getLogger(LOGGER_NAME)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

    def test_setup_logging_writes_a_file(self):
        path = setup_logging()
        log_startup(database="fake.sqlite3")
        self.assertTrue(path.is_file())
        self.assertIn("fake.sqlite3", path.read_text(encoding="utf-8"))

    def test_setup_logging_is_idempotent(self):
        setup_logging()
        setup_logging()
        self.assertEqual(len(logging.getLogger(LOGGER_NAME).handlers), 2)  # file + console

    def test_crash_hook_logs_and_notifies_once(self):
        setup_logging()
        notices = []
        install_exception_hooks(notify=notices.append)
        try:
            raise ValueError("boom")
        except ValueError:
            sys.excepthook(*sys.exc_info())
        self.assertEqual(len(notices), 1)
        self.assertIn("boom", notices[0])
        self.assertIn("ValueError: boom", log_path().read_text(encoding="utf-8"))

    def test_keyboard_interrupt_is_not_reported_as_a_crash(self):
        setup_logging()
        notices = []
        install_exception_hooks(notify=notices.append)
        sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
        self.assertEqual(notices, [])

    def test_window_callback_hook_is_installed(self):
        class FakeWindow:
            pass

        window = FakeWindow()
        install_exception_hooks(window)
        self.assertTrue(callable(window.report_callback_exception))


if __name__ == "__main__":
    unittest.main()
