"""In-app countdown and stopwatch state that survives closing the sheet."""
from __future__ import annotations

from math import ceil
from time import monotonic

from PyQt6.QtCore import QObject, QTimer, pyqtSignal


class CountdownTimer(QObject):
    changed = pyqtSignal()
    finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._remaining = 0
        self._deadline = None
        self.running = False
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._tick)

    @property
    def remaining_seconds(self):
        if self.running and self._deadline is not None:
            return max(0, ceil(self._deadline - monotonic()))
        return max(0, int(self._remaining))

    def set_duration(self, seconds):
        self._timer.stop()
        self.running = False
        self._deadline = None
        self._remaining = max(0, int(seconds))
        self.changed.emit()

    def start(self):
        if self.running or self.remaining_seconds <= 0:
            return False
        self._remaining = self.remaining_seconds
        self._deadline = monotonic() + self._remaining
        self.running = True
        self._timer.start()
        self.changed.emit()
        return True

    def pause(self):
        if not self.running:
            return False
        self._remaining = self.remaining_seconds
        self._deadline = None
        self.running = False
        self._timer.stop()
        self.changed.emit()
        return True

    def reset(self):
        self.set_duration(0)

    def _tick(self):
        self.changed.emit()
        if self.remaining_seconds <= 0:
            self._remaining = 0
            self._deadline = None
            self.running = False
            self._timer.stop()
            self.changed.emit()
            self.finished.emit()


class Stopwatch(QObject):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._elapsed = 0.0
        self._started = None
        self.running = False
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self.changed.emit)

    @property
    def elapsed_seconds(self):
        current = self._elapsed
        if self.running and self._started is not None:
            current += monotonic() - self._started
        return max(0, int(current))

    def start(self):
        if self.running:
            return
        self._started = monotonic()
        self.running = True
        self._timer.start()
        self.changed.emit()

    def pause(self):
        if not self.running:
            return
        self._elapsed += monotonic() - self._started
        self._started = None
        self.running = False
        self._timer.stop()
        self.changed.emit()

    def reset(self):
        self._elapsed = 0.0
        self._started = monotonic() if self.running else None
        self.changed.emit()
