"""Sidebar timer and stopwatch controls."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel, QSpinBox,
                             QStackedWidget, QVBoxLayout, QWidget)

import theme
from page_base import label
from theme import px
from widgets import Card, IconButton, PillButton, Segmented

PRESETS = ((5, "5 min"), (10, "10 min"), (15, "15 min"), (30, "30 min"),
           (60, "1 hour"), (120, "2 hours"), (180, "3 hours"), (300, "5 hours"))


def _time_text(seconds):
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


class TimeToolsSheet(QDialog):
    def __init__(self, shell, *, initial="timer"):
        super().__init__(shell)
        self.shell = shell
        self.countdown = shell.countdown
        self.stopwatch = shell.stopwatch
        self.setWindowTitle("Time tools")
        self.setModal(True)
        self.resize(px(430), px(590))
        self.setMinimumSize(px(360), px(500))
        self.laps = []
        self._build(initial)

    def _build(self, initial):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(px(22), px(18), px(22), px(18))
        outer.setSpacing(px(12))
        head = QHBoxLayout()
        head.addWidget(label("TIME TOOLS", "micro", "bold", "faint"), 1)
        close = IconButton("x", kind="ghost", size=34)
        close.clicked.connect(self.accept)
        head.addWidget(close)
        outer.addLayout(head)
        outer.addWidget(label("Keep your time", "title", "black"))
        self.tabs = Segmented(["Timer", "Stopwatch"],
                              "Timer" if initial == "timer" else "Stopwatch",
                              on_change=self._tab_changed, height=36)
        outer.addWidget(self.tabs)
        self.stack = QStackedWidget()
        self.timer_page = self._timer_page()
        self.stopwatch_page = self._stopwatch_page()
        self.stack.addWidget(self.timer_page)
        self.stack.addWidget(self.stopwatch_page)
        outer.addWidget(self.stack, 1)
        self._tab_changed("Timer" if initial == "timer" else "Stopwatch")
        self.countdown.changed.connect(self._refresh_timer)
        self.stopwatch.changed.connect(self._refresh_stopwatch)
        self.countdown.finished.connect(self._refresh_timer)
        self._refresh_timer()
        self._refresh_stopwatch()

    def _timer_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, px(8), 0, 0)
        layout.setSpacing(px(12))
        card = Card(fill="accent", padding=18, spacing=4)
        card.body.addWidget(label("TIME REMAINING", "micro", "bold", "accent"))
        self.timer_display = label("00:00", "display", "black")
        self.timer_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self.timer_display)
        self.timer_status = label("Choose a preset or set a custom time.", "small", tone="muted")
        self.timer_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self.timer_status)
        layout.addWidget(card)

        layout.addWidget(label("QUICK PRESETS", "micro", "bold", "faint"))
        presets = QGridLayout()
        presets.setSpacing(px(7))
        self.preset_buttons = []
        for index, (minutes, caption) in enumerate(PRESETS):
            button = PillButton(caption, kind="soft", height=36, size="small")
            button.clicked.connect(lambda _checked=False, value=minutes: self._choose_minutes(value))
            presets.addWidget(button, index // 4, index % 4)
            self.preset_buttons.append(button)
        layout.addLayout(presets)

        custom = QHBoxLayout()
        custom.addWidget(label("Custom", "small", "bold"))
        self.custom_minutes = QSpinBox()
        self.custom_minutes.setRange(1, 300)
        self.custom_minutes.setValue(25)
        self.custom_minutes.setObjectName("timerMinutes")
        self.custom_minutes.setSuffix(" min")
        self.custom_minutes.setFixedHeight(px(36))
        self.custom_minutes.setCursor(Qt.CursorShape.PointingHandCursor)
        custom.addWidget(self.custom_minutes, 1)
        set_custom = PillButton("Set", kind="ghost", height=36, size="small")
        set_custom.clicked.connect(lambda: self._choose_minutes(self.custom_minutes.value()))
        custom.addWidget(set_custom)
        layout.addLayout(custom)

        actions = QHBoxLayout()
        self.timer_action = PillButton("Start timer", kind="primary", height=42)
        self.timer_action.clicked.connect(self._toggle_timer)
        actions.addWidget(self.timer_action, 1)
        reset = PillButton("Reset", kind="ghost", height=42)
        reset.clicked.connect(self.countdown.reset)
        actions.addWidget(reset)
        layout.addLayout(actions)
        layout.addStretch(1)
        return page

    def _stopwatch_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, px(8), 0, 0)
        layout.setSpacing(px(12))
        card = Card(fill="surface", padding=18, spacing=4)
        card.body.addWidget(label("ELAPSED TIME", "micro", "bold", "faint"))
        self.stopwatch_display = label("00:00", "display", "black")
        self.stopwatch_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self.stopwatch_display)
        layout.addWidget(card)

        actions = QHBoxLayout()
        self.stopwatch_action = PillButton("Start", kind="primary", height=42)
        self.stopwatch_action.clicked.connect(self._toggle_stopwatch)
        actions.addWidget(self.stopwatch_action, 1)
        lap = PillButton("Lap", kind="soft", height=42)
        lap.clicked.connect(self._add_lap)
        actions.addWidget(lap)
        reset = PillButton("Reset", kind="ghost", height=42)
        reset.clicked.connect(self._reset_stopwatch)
        actions.addWidget(reset)
        layout.addLayout(actions)
        self.lap_list = QVBoxLayout()
        self.lap_list.setSpacing(px(4))
        layout.addLayout(self.lap_list)
        layout.addStretch(1)
        return page

    def _tab_changed(self, tab):
        if hasattr(self, "stack"):
            self.stack.setCurrentIndex(0 if tab == "Timer" else 1)

    def _choose_minutes(self, minutes):
        self.countdown.set_duration(int(minutes) * 60)

    def _toggle_timer(self):
        if self.countdown.running:
            self.countdown.pause()
        else:
            self.countdown.start()
        self._refresh_timer()

    def _refresh_timer(self):
        if not hasattr(self, "timer_display"):
            return
        self.timer_display.setText(_time_text(self.countdown.remaining_seconds))
        if self.countdown.running:
            self.timer_action.setText("Pause")
            self.timer_status.setText("Timer is running")
        elif self.countdown.remaining_seconds:
            self.timer_action.setText("Resume")
            self.timer_status.setText("Timer paused")
        else:
            self.timer_action.setText("Start timer")
            self.timer_status.setText("Choose a preset or set a custom time.")
        for button in self.preset_buttons:
            button.setEnabled(not self.countdown.running)
        self.custom_minutes.setEnabled(not self.countdown.running)

    def _toggle_stopwatch(self):
        if self.stopwatch.running:
            self.stopwatch.pause()
        else:
            self.stopwatch.start()
        self._refresh_stopwatch()

    def _refresh_stopwatch(self):
        if not hasattr(self, "stopwatch_display"):
            return
        self.stopwatch_display.setText(_time_text(self.stopwatch.elapsed_seconds))
        self.stopwatch_action.setText("Pause" if self.stopwatch.running else "Start")

    def _add_lap(self):
        if not self.stopwatch.running:
            return
        self.laps.append(self.stopwatch.elapsed_seconds)
        while self.lap_list.count():
            item = self.lap_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for index, seconds in enumerate(reversed(self.laps[-5:]), 1):
            self.lap_list.addWidget(label(f"Lap {len(self.laps) - index + 1}  ·  "
                                          f"{_time_text(seconds)}", "small", tone="muted"))

    def _reset_stopwatch(self):
        self.stopwatch.reset()
        self.laps.clear()
        while self.lap_list.count():
            item = self.lap_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
