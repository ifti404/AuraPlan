"""Compact task sheet used to add or edit one task."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QPushButton, QScrollArea, QTextEdit, QVBoxLayout,
                             QWidget)

import theme
from page_base import label
from task_classifier import classify_task_detail
from theme import px
from widgets import (Card, ConfirmDialog, IconButton, MiniCalendar, PillButton,
                     Segmented, Stepper, TextInput)

TIMES = ((9, 0), (12, 0), (18, 0), (21, 0))
REPEAT_LABELS = {"Daily": "daily", "Weekdays": "weekdays", "Weekly": "weekly",
                 "Monthly": "monthly"}


class TaskForm(QDialog):
    """A focused sheet: title, when, how long, how demanding."""

    def __init__(self, parent, on_save, task=None, initial_title="", on_delete=None):
        super().__init__(parent)
        self.on_save = on_save
        self.on_delete = on_delete
        self.task = task
        self.setWindowTitle("Edit task" if task else "New task")
        self.setModal(True)
        screen = self.screen()
        area = screen.availableGeometry() if screen is not None else None
        host = parent.window() if parent is not None else None
        host_width = host.width() - px(32) if host is not None else px(560)
        host_height = host.height() - px(64) if host is not None else px(720)
        available_width = min(area.width(), host_width) if area is not None else host_width
        available_height = min(area.height(), host_height) if area is not None else host_height
        width = max(px(320), min(px(560), available_width))
        height = max(px(360), min(px(780), available_height))
        min_width = min(px(500), width)
        min_height = min(px(520), height)
        self._compact_layout = area is not None and area.width() < px(760)
        self._body_width = max(px(220), width - px(52))
        self._calendar_width = min(300, int(self._body_width / theme.scale()))
        self.setMinimumSize(min_width, min_height)
        self.resize(width, height)

        self._pinned = bool(getattr(task, "pinned", 0) or 0) if task else False
        self._load = "Auto"
        self._date = date.today() + timedelta(days=1)
        self._hour, self._minute = 18, 0
        self._repeat = "Never"
        self._initialize_from_task(task, initial_title)
        self._build()
        self._update_preview()

    # -- setup ---------------------------------------------------------
    def _initialize_from_task(self, task, initial_title):
        if task is not None and getattr(task, "repeat_rule", None):
            self._repeat = {"daily": "Daily", "weekdays": "Weekdays",
                            "weekly": "Weekly", "monthly": "Monthly"}.get(
                task.repeat_rule, "Never")
        self._title = task.title if task else (initial_title or "")
        self._description = task.description if task and task.description else ""
        self._minutes = int(task.estimated_minutes) if task else 45
        if task and task.load_level:
            self._load = {"high": "High", "medium": "Medium", "low": "Low"}.get(
                str(task.load_level).casefold(), "Auto")
        if task and task.deadline:
            try:
                moment = datetime.fromisoformat(str(task.deadline).replace("Z", "+00:00"))
                if moment.tzinfo is not None:
                    moment = moment.astimezone()
                self._date = moment.date()
                self._hour, self._minute = moment.hour, moment.minute
            except (TypeError, ValueError):
                pass

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        footer = QWidget()
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(px(26), px(8), px(26), px(16))
        footer_row.setSpacing(px(8))
        outer.addWidget(footer)

        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setFrameShape(QFrame.Shape.NoFrame)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("pagebody")
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(px(26), px(20), px(26), px(6))
        self.body.setSpacing(px(8))
        scroller.setWidget(body)
        outer.insertWidget(0, scroller, 1)

        head = QHBoxLayout()
        copy = QVBoxLayout()
        copy.setSpacing(px(2))
        copy.addWidget(label("EDIT TASK" if self.task else "NEW TASK", "micro", "bold", "faint"))
        copy.addWidget(label("What's on your mind?", "title", "black"))
        head.addLayout(copy, 1)
        close = IconButton("x", kind="ghost", size=34)
        close.clicked.connect(self.close)
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(head)

        self.title_field = TextInput("Task title", height=50, size="lead")
        self.title_field.setText(self._title)
        self.title_field.textChanged.connect(self._update_preview)
        self.body.addWidget(self.title_field)

        self.deadline_caption = self._section("Deadline", self._deadline_caption())
        self.calendar = MiniCalendar(self._date, width=self._calendar_width, height=252)
        self.calendar.selectionChanged.connect(self._date_changed)
        self.body.addWidget(self.calendar)

        times = QGridLayout() if self._compact_layout else QHBoxLayout()
        times.setSpacing(px(6))
        self._time_group = QButtonGroup(self)
        self._time_group.setExclusive(True)
        self._time_buttons: dict[QPushButton, tuple[int, int]] = {}
        for hour, minute in TIMES:
            stamp = datetime(2000, 1, 1, hour, minute).strftime("%I:%M %p").lstrip("0")
            chip = QPushButton(stamp)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setFont(theme.font("small", "bold"))
            chip.setFixedHeight(px(32))
            chip.setMinimumWidth(px(74))
            chip.setChecked((hour, minute) == (self._hour, self._minute))
            chip.clicked.connect(lambda _checked, h=hour, m=minute: self._set_time(h, m))
            self._time_group.addButton(chip)
            if self._compact_layout:
                index = len(self._time_buttons)
                times.addWidget(chip, index // 2, index % 2)
            else:
                times.addWidget(chip)
            self._time_buttons[chip] = (hour, minute)
        if not self._compact_layout:
            times.addStretch(1)
        self.body.addLayout(times)

        custom = QHBoxLayout()
        custom.setSpacing(px(8))
        custom.addWidget(label("Or type a time", "small", tone="muted"))
        self.time_field = TextInput("HH:MM", width=100, height=36)
        self.time_field.submit(self._apply_custom_time)
        custom.addWidget(self.time_field)
        set_button = PillButton("Set", kind="ghost", height=36, size="small")
        set_button.clicked.connect(self._apply_custom_time)
        custom.addWidget(set_button)
        custom.addStretch(1)
        self.body.addLayout(custom)

        metrics = QVBoxLayout() if self._compact_layout else QHBoxLayout()
        metrics.setSpacing(px(16))
        left = QVBoxLayout()
        left.setSpacing(px(6))
        left.addWidget(label("How long", "emph", "bold"))
        self.duration = Stepper(self._minutes, step=15, minimum=15, maximum=600,
                                on_change=self._minutes_changed,
                                formatter=lambda value: f"{value} min")
        left.addWidget(self.duration)
        left.addStretch(1)
        metrics.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(px(6))
        right.addWidget(label("Mental load", "emph", "bold"))
        self.load_control = Segmented(["Auto", "Low", "Medium", "High"], self._load,
                                      on_change=self._load_changed, width=248, height=34)
        right.addWidget(self.load_control)
        right.addStretch(1)
        metrics.addLayout(right, 0)
        self.body.addLayout(metrics)

        self._section("Repeat", "auto-created for two weeks")
        repeat_width = min(px(446), self._body_width)
        self.repeat_control = Segmented(["Never", "Daily", "Weekdays", "Weekly", "Monthly"],
                                        self._repeat, on_change=self._repeat_changed,
                                        width=max(px(250), repeat_width), height=34)
        self.body.addWidget(self.repeat_control)

        # Wrapping keeps the sheet at its designed width: an unwrapped preview
        # line was wider than the dialog and pushed the rows to the right.
        self.preview = label("", "small", tone="muted", wrap=True)
        self.body.addWidget(self.preview)

        self._section("Notes", "optional")
        notes = Card(fill="surface", padding=2)
        notes.setFixedHeight(px(112))
        self.description = QTextEdit()
        self.description.setObjectName("notes")
        self.description.setPlaceholderText("Anything worth remembering about this task")
        if self._description:
            self.description.setPlainText(self._description)
        self.description.textChanged.connect(self._update_preview)
        notes.body.addWidget(self.description)
        self.body.addWidget(notes)

        self.error = label("", "small", tone="danger", wrap=True)
        self.body.addWidget(self.error)

        if self.task and self.on_delete is not None:
            delete = PillButton("Delete", kind="danger", height=42)
            delete.clicked.connect(self._delete)
            footer_row.addWidget(delete)
        if self.task:
            self.pin_button = PillButton("Unpin" if self._pinned else "Pin", kind="ghost",
                                         height=42)
            self.pin_button.clicked.connect(self._toggle_pin)
            footer_row.addWidget(self.pin_button)
        footer_row.addStretch(1)
        cancel = PillButton("Cancel", kind="ghost", height=42)
        cancel.clicked.connect(self.close)
        footer_row.addWidget(cancel)
        save = PillButton("Save task", kind="primary", height=42)
        save.setDefault(True)
        save.clicked.connect(self.save)
        footer_row.addWidget(save)

    def _section(self, title, caption=None):
        strip = QHBoxLayout()
        strip.setSpacing(px(8))
        strip.addWidget(label(title, "emph", "bold"))
        caption_widget = None
        if caption:
            # One line: a wrapping label in a horizontal row is handed only its
            # longest word's width, which broke "Tomorrow · 6:00 PM" in two.
            caption_widget = label(caption, "micro", tone="faint")
            strip.addWidget(caption_widget, alignment=Qt.AlignmentFlag.AlignBottom)
        strip.addStretch(1)
        self.body.addSpacing(px(6))
        self.body.addLayout(strip)
        return caption_widget

    # -- interaction ---------------------------------------------------
    def _deadline_caption(self):
        moment = datetime.combine(self._date, time(self._hour, self._minute))
        days = (self._date - date.today()).days
        prefix = ("Today" if days == 0 else "Tomorrow" if days == 1
                  else moment.strftime("%A") if days < 7 else moment.strftime("%b %d"))
        return f"{prefix} · {moment.strftime('%I:%M %p').lstrip('0')}"

    def _date_changed(self):
        self._date = self.calendar.selected()
        if self.deadline_caption is not None:
            self.deadline_caption.setText(self._deadline_caption())
        self._update_preview()

    def _select_chip(self, hour, minute):
        self._time_group.setExclusive(False)
        for button, value in self._time_buttons.items():
            button.setChecked(value == (hour, minute))
        self._time_group.setExclusive(True)

    def _set_time(self, hour, minute):
        self._hour, self._minute = hour, minute
        self._select_chip(hour, minute)
        if self.deadline_caption is not None:
            self.deadline_caption.setText(self._deadline_caption())
        self._update_preview()

    def _apply_custom_time(self):
        value = self.time_field.text().strip().replace(".", ":")
        try:
            moment = datetime.strptime(value, "%H:%M")
        except ValueError:
            self.error.setText("Enter a time as HH:MM, for example 17:30.")
            return
        self.error.setText("")
        self._set_time(moment.hour, moment.minute)
        self.time_field.clear()

    def _minutes_changed(self, value):
        self._minutes = value
        self._update_preview()

    def _load_changed(self, value):
        self._load = value
        self._update_preview()

    def _repeat_changed(self, value):
        self._repeat = value
        self._update_preview()

    def _toggle_pin(self):
        self._pinned = not self._pinned
        self.pin_button.setText("Unpin" if self._pinned else "Pin")

    def _update_preview(self):
        title = self.title_field.text().strip() if hasattr(self, "title_field") else self._title
        level = self._resolved_level(title or "This task")
        repeat = "" if self._repeat == "Never" else f"  ·  repeats {self._repeat.casefold()}"
        self.preview.setText(f"{level.title()} load  ·  {self.duration.value} min  ·  "
                             f"{self._deadline_caption()}" + repeat)

    def _resolved_level(self, title):
        if self._load != "Auto":
            return self._load.casefold()
        return classify_task_detail(title, self.description.toPlainText().strip(),
                                    estimated_minutes=self.duration.value)["level"]

    # -- save ----------------------------------------------------------
    def save(self):
        title = self.title_field.text().strip()
        if not title:
            self.error.setText("Give the task a title first.")
            self.title_field.setFocus()
            return
        moment = datetime.combine(self._date, time(self._hour, self._minute)).astimezone()
        values = {
            "title": title,
            "description": self.description.toPlainText().strip(),
            "deadline": moment.isoformat(),
            "estimated_minutes": int(self.duration.value),
            "load_level": self._resolved_level(title),
            "repeat_rule": REPEAT_LABELS.get(self._repeat),
        }
        if self.task is not None:
            values["pinned"] = 1 if self._pinned else 0
        try:
            saved = self.on_save(values, self.task)
        except Exception as exc:      # the shell reports save failures itself
            self.error.setText(str(exc))
            return
        if saved is False:
            self.error.setText("The task could not be saved. Please try again.")
            self.title_field.setFocus()
            return
        self.accept()

    def _delete(self):
        if self.task is None or self.on_delete is None:
            return
        dialog = ConfirmDialog(self, "Delete this task?",
                               f"Delete “{self.task.title}”?",
                               detail="You can bring it back with Ctrl+Z.",
                               confirm="Delete", tone="danger")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.on_delete(self.task)
        self.accept()
