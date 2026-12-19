"""How long since the student last touched the computer.

Used by the focus timer: a sitting with no input for several minutes is not
study time, so the timer pauses itself instead of inflating the streak. On
platforms without the API this reports zero and nothing changes.
"""
from __future__ import annotations

import sys


def idle_seconds() -> float:
    """Seconds since the last keyboard or mouse input (0 when unknown)."""
    if sys.platform != "win32":
        return 0.0
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        millis = ctypes.windll.kernel32.GetTickCount() - info.dwTime
        # A negative difference means the tick counter wrapped (49.7 days).
        if millis < 0:
            return 0.0
        return millis / 1000.0
    except (AttributeError, OSError, ValueError):
        return 0.0
