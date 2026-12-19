"""Shared page scaffolding, headers and small formatting helpers."""
from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
                             QWidget)

import theme
from theme import px
from widgets import PillButton, label

SIDE_PAD = 38


def greeting(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    if hour < 5:
        return "Still up?"
    if hour < 12:
        return "Good morning"
    if hour < 18:
        return "Good afternoon"
    return "Good evening"


def format_minutes(minutes, *, compact=False) -> str:
    try:
        total = max(0, int(round(float(minutes or 0))))
    except (TypeError, ValueError):
        total = 0
    hours, rest = divmod(total, 60)
    if compact:
        if hours and not rest:
            return f"{hours}h"
        return f"{total}m" if not hours else f"{hours}h{rest:02d}"
    if hours and rest:
        return f"{hours}h {rest:02d}m"
    if hours:
        return f"{hours}h"
    return f"{total}m"


def due_text(value, now: datetime | None = None) -> str:
    """Short, human deadline: 'due 6 pm', 'tomorrow', 'overdue 2d'."""
    now = now or datetime.now().astimezone()
    if not value:
        return "no deadline"
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(value)
    if moment.tzinfo is not None:
        moment = (moment.astimezone(now.tzinfo) if now.tzinfo is not None
                  else moment.astimezone().replace(tzinfo=None))
    if moment.tzinfo is None and now.tzinfo is not None:
        moment = moment.replace(tzinfo=now.tzinfo)
    delta = moment - now
    days = (moment.date() - now.date()).days
    clock = moment.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    if delta.total_seconds() < 0:
        if days <= -1:
            return "overdue"
        hours = int(abs(delta.total_seconds()) // 3600)
        return f"overdue {hours}h" if hours else "overdue"
    if days == 0:
        hours = int(delta.total_seconds() // 3600)
        return f"in {hours}h" if hours >= 1 else "soon"
    if days == 1:
        return f"tomorrow {clock}"
    if days < 7:
        return moment.strftime("%a")
    return moment.strftime("%b %d")


def task_meta(task, *, minutes=None, show_due=True) -> str:
    due = due_text(task.deadline) if show_due else ""
    due_part = ("" if not due else due if due.startswith(("overdue", "no deadline"))
                else f"due {due}")
    parts = [f"{str(task.load_level).title()} load",
             format_minutes(minutes if minutes is not None else task.estimated_minutes),
             due_part]
    text = " · ".join(part for part in parts if part)
    if task.pinned:
        text = "Pinned · " + text
    if getattr(task, "repeat_rule", None):
        text += f"  ·  repeats {task.repeat_rule}"
    return text


def ellipsize(value: str, *, size="emph", weight="bold", width=400) -> str:
    metrics = QFontMetrics(theme.font(size, weight))
    return metrics.elidedText(str(value or ""), Qt.TextElideMode.ElideRight, px(width))


class Page(QWidget):
    """A scrollable screen with a fresh body widget on every refresh."""

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroll)
        self.body = QWidget()
        self.body.setObjectName("pagebody")
        self.layout = QVBoxLayout(self.body)
        self.scroll.setWidget(self.body)

    def refresh(self, animate=False):
        position = self.scroll.verticalScrollBar().value()
        body = QWidget()
        body.setObjectName("pagebody")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(px(SIDE_PAD), px(26), px(SIDE_PAD), px(36))
        layout.setSpacing(0)
        self.body = body
        self.layout = layout
        self.build(layout, animate=animate)
        layout.addStretch(1)
        self.scroll.setWidget(body)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(position))

    def build(self, layout, animate=False):
        raise NotImplementedError

    # -- pieces --------------------------------------------------------
    def header(self, overline, title, subtitle=None, *, actions=()):
        strip = QWidget()
        row = QHBoxLayout(strip)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(10))
        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(px(2))
        if overline:
            copy.addWidget(label(overline.upper(), "micro", "bold", "faint"))
        copy.addWidget(label(title, "display", "black"))
        if subtitle:
            copy.addWidget(label(subtitle, "body", tone="muted"))
        row.addLayout(copy, 1)
        for widget in actions:
            row.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
        row.setContentsMargins(0, 0, 0, px(18))
        self.layout.addWidget(strip)
        return strip

    def section(self, title, caption=None, *, right=None, top=6, bottom=10):
        strip = QWidget()
        row = QHBoxLayout(strip)
        row.setContentsMargins(0, px(top), 0, px(bottom))
        row.setSpacing(px(10))
        heading = label(title, "lead", "bold")
        row.addWidget(heading)
        if caption:
            row.addWidget(label(caption, "small", tone="faint"),
                          alignment=Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        if right:
            row.addWidget(label(right, "small", tone="muted"))
        self.layout.addWidget(strip)
        return strip

    def new_task_button(self, height=38):
        button = PillButton("New task", kind="primary", icon_name="plus",
                            height=height, parent=self)
        button.clicked.connect(self.shell.open_new_task)
        return button


def empty_card(title, caption, *, icon_name="spark", action=None, height=None):
    """A simple centred empty state; returns the card."""
    from widgets import Card, IconButton  # local import keeps the kit one-way
    card = Card(fill="surface", padding=24)
    if height:
        card.setMinimumHeight(px(height))
    header = QHBoxLayout()
    header.setSpacing(px(14))
    glyph = QLabel()
    glyph.setPixmap(_glyph(icon_name, "faint", 22))
    header.addWidget(glyph, 0, Qt.AlignmentFlag.AlignTop)
    copy = QVBoxLayout()
    copy.setSpacing(px(4))
    copy.addWidget(label(title, "lead", "bold"))
    copy.addWidget(label(caption, "body", tone="muted", wrap=True))
    header.addLayout(copy, 1)
    card.body.addLayout(header)
    if action is not None:
        card.body.addWidget(action, 0, Qt.AlignmentFlag.AlignLeft)
    return card


def _glyph(name, color, size):
    import icons
    # Prefer the installed artwork; the painter is the fallback, so a renamed
    # or replaced icon in app/assets/icons shows up without a code change.
    return icons.pixmap(name, color, size)


def icon_label(name, *, color="muted", size=16) -> QLabel:
    widget = QLabel()
    widget.setPixmap(_glyph(name, color, size))
    widget.setFixedSize(px(size), px(size))
    return widget
