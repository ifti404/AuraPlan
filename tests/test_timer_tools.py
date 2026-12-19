"""Countdown and stopwatch clocks are based on monotonic time."""
import os
import sys
import unittest
from pathlib import Path
from time import monotonic

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "ui"))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from timer_tools import CountdownTimer, Stopwatch  # noqa: E402


class TimerToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_countdown_pauses_resumes_and_finishes(self):
        timer = CountdownTimer()
        finished = []
        timer.finished.connect(lambda: finished.append(True))
        timer.set_duration(10)
        self.assertTrue(timer.start())
        timer.pause()
        self.assertGreater(timer.remaining_seconds, 0)
        timer.start()
        timer._deadline = monotonic() - 1
        timer._tick()
        self.assertFalse(timer.running)
        self.assertEqual(timer.remaining_seconds, 0)
        self.assertEqual(finished, [True])

    def test_stopwatch_keeps_elapsed_time_when_paused(self):
        watch = Stopwatch()
        watch.start()
        watch._started = monotonic() - 2.1
        watch.pause()
        saved = watch.elapsed_seconds
        self.assertGreaterEqual(saved, 2)
        self.assertFalse(watch.running)
        watch.reset()
        self.assertEqual(watch.elapsed_seconds, 0)


if __name__ == "__main__":
    unittest.main()
