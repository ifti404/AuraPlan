"""Settings sheet: appearance, speech, reminders, startup and local data."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QScrollArea, QVBoxLayout,
                             QWidget)

import theme
from page_base import label
from theme import px
from widgets import Card, IconButton, PillButton, Segmented


class SettingsSheet(QDialog):
    """One small window for everything the interface does not show inline."""

    def __init__(self, parent, shell):
        super().__init__(parent)
        self.shell = shell
        self.setWindowTitle("Settings")
        self.setModal(True)
        screen = self.screen()
        area = screen.availableGeometry() if screen is not None else None
        host = parent.window() if parent is not None else None
        host_width = host.width() - px(32) if host is not None else px(560)
        host_height = host.height() - px(64) if host is not None else px(720)
        available_width = min(area.width(), host_width) if area is not None else host_width
        available_height = min(area.height(), host_height) if area is not None else host_height
        width = max(px(320), min(px(560), available_width))
        height = max(px(360), min(px(820), available_height))
        min_width = min(px(500), width)
        min_height = min(px(480), height)
        self.setMinimumSize(min_width, min_height)
        self.resize(width, height)
        self._build()

    # -- layout --------------------------------------------------------
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        footer = QWidget()
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(px(26), px(8), px(26), px(16))
        footer_row.addStretch(1)
        close = PillButton("Close", kind="primary", height=42)
        close.clicked.connect(self.accept)
        footer_row.addWidget(close)
        outer.addWidget(footer)

        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setFrameShape(QFrame.Shape.NoFrame)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("pagebody")
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(px(26), px(22), px(26), px(6))
        self.body.setSpacing(px(6))
        scroller.setWidget(body)
        outer.insertWidget(0, scroller, 1)

        head = QHBoxLayout()
        copy = QVBoxLayout()
        copy.setSpacing(px(2))
        copy.addWidget(label("SETTINGS", "micro", "bold", "faint"))
        copy.addWidget(label("How AuraPlan behaves", "title", "black"))
        head.addLayout(copy, 1)
        close_icon = IconButton("x", kind="ghost", size=34)
        close_icon.clicked.connect(self.accept)
        head.addWidget(close_icon, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(head)

        self._section("Appearance")
        card = Card(fill="surface", padding=16)
        self._row(card, "Theme", "Switches instantly — nothing is lost.",
                  Segmented(["Dark", "Light"], str(theme.mode()).title(),
                            on_change=self._theme_changed, width=150, height=32))
        self._row(card, "Reduce motion", "No slides or fades; everything stays put.",
                  Segmented(["Off", "On"], "On" if self.shell.reduce_motion else "Off",
                            on_change=self._motion_changed, width=112, height=32))
        self._row(card, "Interface scale", "Auto follows Windows; a bigger interface "
                  "redraws at that size.",
                  Segmented(list(theme.CHOICES), theme.choice(),
                            on_change=self._scale_changed, width=300, height=32))
        self.body.addWidget(card)

        self._section("Assistant")
        card = Card(fill="surface", padding=16)
        self._row(card, "Spoken replies", "What the assistant says out loud.",
                  Segmented(["Off", "Answers", "Everything"],
                            {"off": "Off", "answers": "Answers",
                             "always": "Everything"}.get(self.shell.speech_mode, "Off"),
                            on_change=self._speech_changed, width=250, height=32))
        self._row(card, "Reminders", "Due dates and the next block, while the app is open.",
                  Segmented(["Off", "On"], "On" if self.shell.reminders_on else "Off",
                            on_change=self._reminders_changed, width=112, height=32))
        self.body.addWidget(card)

        self._section("Startup")
        card = Card(fill="surface", padding=16)
        self._row(card, "Start with Windows", self.shell.startup_hint(),
                  Segmented(["Off", "On"], "On" if self.shell.startup_enabled() else "Off",
                            on_change=self._startup_changed, width=112, height=32))
        self.body.addWidget(card)

        self._section("Your data")
        card = Card(fill="surface", padding=16)
        backup = PillButton("Back up now", kind="soft", height=32, size="small")
        backup.clicked.connect(self._backup)
        self._row(card, "Backups", "One copy a day, kept for a week.", backup)
        transfer = QWidget()
        transfer_row = QHBoxLayout(transfer)
        transfer_row.setContentsMargins(0, 0, 0, 0)
        transfer_row.setSpacing(px(6))
        export = PillButton("Export", kind="soft", height=32, size="small")
        export.clicked.connect(self._export)
        import_button = PillButton("Import", kind="soft", height=32, size="small")
        import_button.clicked.connect(self._import)
        transfer_row.addWidget(export)
        transfer_row.addWidget(import_button)
        self._row(card, "Move tasks", "JSON keeps every field; CSV opens in a spreadsheet.",
                  transfer)
        self.body.addWidget(card)

        self.status = label(self.shell.data_folder(), "micro", tone="faint", wrap=True)
        self.body.addWidget(self.status)

    def _section(self, title):
        strip = label(title.upper(), "micro", "bold", "faint")
        strip.setContentsMargins(0, px(12), 0, px(2))
        self.body.addWidget(strip)

    def _row(self, card, title, caption, control):
        row = QHBoxLayout()
        row.setSpacing(px(12))
        copy = QVBoxLayout()
        copy.setSpacing(px(1))
        copy.addWidget(label(title, "body", "bold"))
        copy.addWidget(label(caption, "micro", tone="faint", wrap=True))
        row.addLayout(copy, 1)
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        card.body.addLayout(row)

    def _say(self, message, *, error=False):
        self.status.setText(message)
        self.status.setObjectName("danger" if error else "faint")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # -- actions -------------------------------------------------------
    def _theme_changed(self, value):
        self.accept()
        self.shell.apply_theme(value.casefold())

    def _motion_changed(self, value):
        self.shell.set_reduce_motion(value == "On")

    def _scale_changed(self, value):
        self.accept()
        self.shell.set_interface_scale(value)

    def _speech_changed(self, value):
        self.shell.set_speech_mode({"Off": "off", "Answers": "answers",
                                    "Everything": "always"}[value])

    def _reminders_changed(self, value):
        self.shell.set_reminders(value == "On")

    def _startup_changed(self, value):
        ok, message = self.shell.set_startup(value == "On")
        self._say(message, error=not ok)
        if not ok:
            self.shell.notify(message, kind="error")

    def _backup(self):
        path = self.shell.backup_now()
        if path:
            self._say(f"Backed up to {path}")

    def _export(self):
        result = self.shell.export_tasks()
        if result:
            self._say(f"Exported {result[1]} tasks to {result[0]}")

    def _import(self):
        result = self.shell.import_tasks()
        if result:
            self._say(f"Imported {result['created']} tasks "
                      f"({result['skipped']} already there)")
