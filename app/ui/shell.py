"""Application shell: navigation rail, page host, focus timer and commands."""
from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QAbstractAnimation, QEasingCurve, QPropertyAnimation, QSize, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPixmap, QShortcut
from PyQt6.QtWidgets import QGraphicsOpacityEffect
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout,
                             QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

import focus_state
import icons
import preferences
import startup
import theme
from assistant import Assistant, Settings
from backup import backup as run_backup, folder_for
from diagnostics import get_logger
from history import UndoStack
from idle import idle_seconds
from onboarding import seed as seed_workspace
from page_assistant import AssistantPage
from page_review import ReviewPage
from page_tasks import TasksPage
from page_today import TodayPage
from page_week import WeekPage
from recurrence import materialize
from reminders import ReminderEngine
from scheduler import generate_schedule
from settings_sheet import SettingsSheet
from task_form import TaskForm
from timer_tools import CountdownTimer, Stopwatch
from time_tools_sheet import TimeToolsSheet
from theme import px
from timeline import build_day
from transfer import export_csv, export_json, import_csv, import_json
from widgets import ConfirmDialog, IconButton, PillButton, Toasts, label

logger = get_logger("shell")

NAV = (("today", "today", "Today"), ("week", "calendar", "Week"),
       ("tasks", "list", "Tasks"), ("review", "target", "Review"),
       ("assistant", "spark", "Assistant"))
PAGE_KEYS = ("today", "week", "tasks", "review", "assistant")
IDLE_PAUSE_SECONDS = 240      # 4 minutes without input pauses the timer


class LogoMark(QWidget):
    """Brand mark using the installed AuraPlan icon."""

    def __init__(self, size=34, parent=None):
        super().__init__(parent)
        self._size = px(size)
        self.setFixedSize(self._size, self._size)
        # Tinted with the theme's text colour: the pack's artwork is black, which
        # vanished against the dark theme's plate.
        self._logo = icons.asset_pixmap("main icon.png", "text", size)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.t("accent_soft")))
        painter.drawRoundedRect(0, 0, self._size, self._size, px(11), px(11))
        if not self._logo.isNull():
            inset = max(2, px(3))
            painter.drawPixmap(inset, inset, self._size - inset * 2,
                               self._size - inset * 2, self._logo)
        painter.end()


class Shell(QWidget):
    """Owns navigation, shared planning settings and the focus session."""

    clock_changed = pyqtSignal(str)

    def __init__(self, *, repository, profile, on_switch_profile, on_toggle_theme,
                 on_interface_scale=None, voice=None, voice_error=None,
                 voice_loading=False, speaker=None, parent=None):
        super().__init__(parent)
        self.repo = repository
        self.profile = profile
        self.first_name = (profile.get("name") or "there").split()[0]
        self.on_switch_profile = on_switch_profile
        self.on_toggle_theme = on_toggle_theme
        self.on_interface_scale = on_interface_scale
        self.voice = voice
        self.voice_error = voice_error
        self.voice_loading = voice_loading
        self.speaker = speaker
        self.speech_mode = self._initial_speech_mode(speaker)
        self.reminders_on = bool(preferences.get("reminders", True))
        self.reduce_motion = bool(preferences.get("reduce_motion", False))
        self.minutes = int(preferences.get("minutes", 180) or 180)
        self.energy = preferences.get("energy", "Medium")
        if self.energy not in {"Low", "Medium", "High"}:
            self.energy = "Medium"
        self.study_start, self.study_end = 8, 23
        self.focus = None
        self.undo_stack = UndoStack()
        self.reminders = ReminderEngine(lead_minutes=60)
        self.countdown = CountdownTimer(self)
        self.stopwatch = Stopwatch(self)
        self.countdown.finished.connect(self._timer_finished)
        self.assistant = Assistant(repository, settings=self._settings,
                                   history=self.undo_stack)
        self.settings_sheet = None
        self._current = None
        self._built = set()

        self._focus_timer = QTimer(self)
        self._focus_timer.setInterval(1000)
        self._focus_timer.timeout.connect(self._tick_focus)
        self._reminder_timer = QTimer(self)
        self._reminder_timer.setInterval(60000)
        self._reminder_timer.timeout.connect(self._poll_reminders)

        self._prepare_workspace()
        self._build()
        self.toasts.set_reduce_motion(self.reduce_motion)
        self._bind_keys()
        self._restore_focus()
        if self.reminders_on:
            QTimer.singleShot(12000, self._poll_reminders)
        self.navigate("today", build=True)

    @staticmethod
    def _initial_speech_mode(speaker):
        if speaker is None:
            return "off"
        saved = preferences.get("speech_mode")
        if saved in {"off", "answers", "always"}:
            return saved
        return "always" if preferences.get("speech", True) else "off"

    @property
    def speech_enabled(self):
        return self.speech_mode != "off" and self.speaker is not None

    # -- construction --------------------------------------------------
    def _prepare_workspace(self):
        """First-run sample tasks, then the repeating tasks that are due."""
        try:
            if not preferences.get("seeded", False):
                created = seed_workspace(self.repo)
                preferences.set_value("seeded", True)
                if created:
                    logger.info("seeded %s sample tasks for a new workspace", created)
        except Exception:
            logger.warning("could not seed the workspace", exc_info=True)
        self.materialize_repeats()

    def materialize_repeats(self):
        try:
            created = materialize(self.repo)
        except Exception:
            logger.warning("could not create repeating tasks", exc_info=True)
            return 0
        if created:
            logger.info("created %s repeating task(s)", created)
        return created

    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._build_rail(root)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.pages = {"today": TodayPage(self), "week": WeekPage(self),
                      "tasks": TasksPage(self), "review": ReviewPage(self),
                      "assistant": AssistantPage(self)}
        for key in PAGE_KEYS:
            self.stack.addWidget(self.pages[key])
        self.toasts = Toasts(self)

    def _build_rail(self, root):
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(px(232))
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(px(14), px(22), px(14), px(16))
        rail_layout.setSpacing(px(2))
        root.addWidget(rail)
        self.rail = rail

        brand = QHBoxLayout()
        brand.setContentsMargins(px(4), 0, 0, px(22))
        brand.setSpacing(px(10))
        brand.addWidget(LogoMark(34))
        title = label("AuraPlan", "emph", "bold")
        brand.addWidget(title, 1)
        rail_layout.addLayout(brand)

        self.nav_buttons = {}
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for key, glyph, caption in NAV:
            button = QPushButton(f"  {caption}")
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(px(42))
            button.setFont(theme.font("body", "bold"))
            button.setIcon(icons.icon(glyph, "muted", px(17)))
            button.setIconSize(QSize(px(17), px(17)))
            button.clicked.connect(lambda _checked, name=key: self.navigate(name))
            self.nav_group.addButton(button)
            rail_layout.addWidget(button)
            self.nav_buttons[key] = (button, glyph)

        rail_layout.addStretch(1)
        tools = QFrame()
        tools.setObjectName("quicktools")
        tools_layout = QVBoxLayout(tools)
        tools_layout.setContentsMargins(px(10), px(10), px(10), px(10))
        tools_layout.setSpacing(px(6))
        tools_layout.addWidget(label("TIME TOOLS", "micro", "bold", "faint"))
        timer_button = PillButton("Timer", kind="soft", icon_name="clock",
                                  height=34, size="small")
        timer_button.clicked.connect(self.open_timer)
        tools_layout.addWidget(timer_button)
        stopwatch_button = PillButton("Stopwatch", kind="soft", icon_name="target",
                                      height=34, size="small")
        stopwatch_button.clicked.connect(self.open_stopwatch)
        tools_layout.addWidget(stopwatch_button)
        rail_layout.addWidget(tools)
        rail_layout.addSpacing(px(10))
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background: {theme.t('line')};")
        rail_layout.addWidget(divider)
        rail_layout.addSpacing(px(12))

        profile_row = QHBoxLayout()
        profile_row.setSpacing(px(10))
        avatar = QLabel((self.first_name[:1] or "A").upper())
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFont(theme.font("emph", "bold"))
        avatar.setFixedSize(px(34), px(34))
        avatar.setStyleSheet(
            f"background: {theme.t('accent_soft')}; color: {theme.t('accent')};"
            f"border-radius: {px(17)}px;")
        profile_row.addWidget(avatar)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(self.profile.get("name", "Profile"), "body", "bold"))
        names.addWidget(label("Local profile", "micro", tone="faint"))
        profile_row.addLayout(names, 1)
        rail_layout.addLayout(profile_row)
        rail_layout.addSpacing(px(12))

        actions = QHBoxLayout()
        actions.setSpacing(px(6))
        moon = "sun" if theme.mode() == "dark" else "moon"
        theme_button = IconButton(moon, kind="ghost", size=34)
        theme_button.set_asset("theme-toggle.png", "muted")
        theme_button.clicked.connect(self.on_toggle_theme)
        theme_button.setToolTip("Switch theme")
        actions.addWidget(theme_button)
        settings_button = IconButton("more", kind="ghost", size=34)
        settings_button.set_asset("setting.png", "muted")
        settings_button.clicked.connect(self.open_settings)
        settings_button.setToolTip("Settings (Ctrl+,)")
        actions.addWidget(settings_button)
        actions.addStretch(1)
        switch = PillButton("Switch profile", kind="ghost", height=30, size="small")
        switch.clicked.connect(self.on_switch_profile)
        actions.addWidget(switch)
        rail_layout.addLayout(actions)

    def _bind_keys(self):
        # QShortcut objects are owned by Qt, but the Python wrapper is what
        # keeps the binding alive for the shell's whole lifetime.
        self._shortcuts = []
        for index, key in enumerate(PAGE_KEYS, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda name=key: self.navigate(name))
            self._shortcuts.append(shortcut)
        bindings = (("Ctrl+N", self.open_new_task), ("Ctrl+K", lambda: self.navigate("assistant")),
                    ("Ctrl+F", lambda: self.navigate("tasks")),
                    ("Ctrl+Z", self.undo), ("Ctrl+,", self.open_settings))
        for sequence, callback in bindings:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

    # -- pages ---------------------------------------------------------
    @property
    def current(self):
        return self._current

    def navigate(self, name, *, build=True):
        name = name if name in self.pages else "today"
        self._current = name
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        if not self.reduce_motion:
            effect = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(effect)
            effect.setOpacity(0.0)
            animation = QPropertyAnimation(effect, b"opacity", page)
            animation.setDuration(180)
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.finished.connect(lambda: page.setGraphicsEffect(None))
            animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
        for key, (button, glyph) in self.nav_buttons.items():
            active = key == name
            button.setChecked(active)
            button.setIcon(icons.icon(glyph, "accent" if active else "muted", px(17)))
        if build or name not in self._built:
            if hasattr(page, "refresh"):
                page.refresh()
            self._built.add(name)

    def refresh(self):
        page = self.pages.get(self._current)
        if page is not None and hasattr(page, "refresh"):
            page.refresh()

    def show_page(self, name):
        self.navigate(name)

    # -- planning settings --------------------------------------------
    def _settings(self):
        return Settings(minutes=self.minutes, energy=self.energy_value(),
                        study_start=self.study_start, study_end=self.study_end)

    def energy_value(self):
        return {"Low": 1, "Medium": 3, "High": 5}.get(self.energy, 3)

    def set_minutes(self, value):
        value = max(15, min(720, int(value)))
        if value > 360 and value > self.minutes:
            dialog = ConfirmDialog(
                self.window(), "That is a long study day",
                "You've set more than 6 hours of study time for today.",
                detail="Breaks, meals and everything else still have to fit around it.",
                confirm="Continue", cancel="Cancel")
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
        self.minutes = value
        preferences.set_value("minutes", self.minutes)
        self.refresh()
        return True

    def set_energy(self, value):
        if value not in {"Low", "Medium", "High"}:
            return
        self.energy = value
        preferences.set_value("energy", value)
        self.refresh()

    # -- focus session -------------------------------------------------
    @property
    def clock_text(self):
        focus = self.focus
        if focus is None:
            return "00:00"
        seconds = max(0, int(focus["planned"] * 60 - self.focus_seconds()))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def start_focus(self, task):
        if self.focus is not None:
            self.notify("Finish the current session first", kind="warn")
            return
        if task is None:
            return
        started = datetime.now().astimezone()
        self.focus = {"task": task, "started": started, "session_started": started,
                      "elapsed": 0, "paused": False, "auto_paused": False,
                      "planned": max(1, int(task.estimated_minutes or 0))}
        if task.id:
            try:
                self.repo.update_task(task.id, status="in_progress")
                self._remember(f"starting “{task.title}”",
                               lambda task_id=task.id: self.repo.update_task(
                                   task_id, status="pending"))
            except Exception:
                logger.warning("could not mark the task in progress", exc_info=True)
        self._save_focus_state()
        self._focus_timer.start()
        self._tick_focus()
        self.refresh()

    def focus_seconds(self):
        focus = self.focus
        if focus is None:
            return 0
        now = datetime.now().astimezone()
        started = focus["started"]
        if started.tzinfo is None:
            started = started.replace(tzinfo=now.tzinfo)
        live = 0 if focus["paused"] else max(
            0, int((now - started).total_seconds()))
        return int(focus.get("elapsed") or 0) + live

    def _tick_focus(self):
        if self.focus is None:
            return
        # Only idleness inside the session counts: the computer may have been
        # untouched for hours before the timer was started, and that must not
        # pause a session that has just begun.
        session = self.focus.get("session_started") or self.focus["started"]
        since_start = max(0, int((datetime.now().astimezone() - session).total_seconds()))
        idle = min(idle_seconds(), since_start)
        if not self.focus["paused"] and idle > IDLE_PAUSE_SECONDS:
            self.pause_focus(auto=True)
        elif self.focus.get("auto_paused") and idle < 5:
            # A pause the user chose stays until the user resumes it.
            self.resume_focus(auto=True)
        if self.focus is not None and not self.focus["paused"] and self.focus_seconds() >= self.focus["planned"] * 60:
            self.finish_focus(True)
            return
        self.clock_changed.emit(self.clock_text)

    def pause_focus(self, *, auto=False):
        focus = self.focus
        if focus is None or focus["paused"]:
            return
        focus["elapsed"] = self.focus_seconds()
        focus["started"] = datetime.now().astimezone()
        focus["paused"] = True
        focus["auto_paused"] = bool(auto)
        self._save_focus_state()
        self.notify("Timer paused — no activity" if auto else "Timer paused",
                    kind="warn" if auto else "info")
        self.refresh()

    def resume_focus(self, *, auto=False):
        focus = self.focus
        if focus is None or not focus["paused"]:
            return
        focus["started"] = datetime.now().astimezone()
        focus["paused"] = False
        focus["auto_paused"] = False
        self._save_focus_state()
        if auto:
            self.notify("Timer resumed")
        self.refresh()

    def _focus_snapshot(self):
        focus = self.focus
        if focus is None:
            return None
        return {"task_id": focus["task"].id, "started": focus["started"],
                "session_started": focus.get("session_started", focus["started"]),
                "elapsed_seconds": self.focus_seconds(),
                "planned_minutes": focus["planned"], "paused": focus["paused"],
                "profile": self.profile.get("id")}

    def _save_focus_state(self):
        try:
            focus_state.save(self._focus_snapshot())
        except Exception:
            logger.warning("could not save the focus state", exc_info=True)

    def _restore_focus(self):
        try:
            state = focus_state.load()
        except Exception:
            logger.warning("could not read the focus state", exc_info=True)
            state = None
        # A session belongs to the profile that started it: task ids repeat
        # across workspaces, so restoring blindly could resume another
        # profile's task.
        if state and state.get("profile") not in (None, self.profile.get("id")):
            self._clear_focus_state()
            return
        if not state or not focus_state.resumable(state):
            self._clear_focus_state()
            return
        task = None
        if state.get("task_id") is not None:
            try:
                task = self.repo.get_task(int(state["task_id"]))
            except Exception:
                task = None
        if task is None or str(task.status).casefold() in {"completed", "cancelled"}:
            focus_state.clear()
            return
        self.focus = {"task": task, "started": state["started"],
                      "session_started": state.get("session_started", state["started"]),
                      "elapsed": int(state["elapsed_seconds"]),
                      "paused": bool(state["paused"]),
                      "planned": max(1, int(state["planned_minutes"]))}
        self._focus_timer.start()
        self.notify(f"Resumed “{task.title}”", kind="success")

    def finish_focus(self, completed):
        focus = self.focus
        if focus is None:
            return
        seconds = self.focus_seconds()
        planned = max(1, int(focus["planned"] or 0))
        # Floor, never round up. Stopping after twenty seconds used to record a
        # full minute, and repeating start/stop farmed minutes nobody studied.
        minutes = min(planned, int(seconds // 60))
        paused = bool(focus["paused"])
        task = focus["task"]
        if minutes >= 1:
            try:
                self.repo.record_study_session(
                    task_id=task.id, energy=self.energy_value(),
                    load_level=task.load_level, planned_minutes=planned,
                    actual_minutes=minutes, completed=bool(completed),
                    interrupted=not completed or paused,
                    started_at=focus.get("session_started",
                                         focus["started"]).astimezone().isoformat())
            except Exception:
                logger.warning("could not record the focus session", exc_info=True)
        task_id = task.id
        if task_id:
            try:
                current = self.repo.get_task(task_id)
                changes = {}
                if minutes >= 1:
                    changes["estimated_minutes"] = max(
                        0, int(task.estimated_minutes or planned) - minutes)
                if completed:
                    changes["status"] = "completed"
                elif (current is not None
                      and str(current.status).casefold() == "in_progress"):
                    # The task object predates start_focus's own update, so ask
                    # the database rather than trusting its cached status.
                    changes["status"] = "pending"
                if changes:
                    self.repo.update_task(task_id, **changes)
                if completed and current is not None:
                    self._remember(f"finishing “{task.title}”",
                                   lambda old=current: self.repo.update_task(
                                       task_id, status=old.status,
                                       estimated_minutes=old.estimated_minutes))
            except Exception:
                logger.warning("could not update the task", exc_info=True)
        self._focus_timer.stop()
        self.focus = None
        self.clock_changed.emit("00:00")
        self._clear_focus_state()
        if minutes < 1:
            self.notify("Session too short — nothing recorded", kind="warn")
            self.speak("Session stopped.", kind="action")
        else:
            self.notify(f"Session saved · {minutes} min", kind="success")
            self.speak("Nice work. Session saved." if completed
                       else "Session stopped and saved.", kind="action")
        self.refresh()

    def _clear_focus_state(self):
        try:
            focus_state.clear()
        except Exception:
            logger.warning("could not clear the focus state", exc_info=True)

    def open_timer(self):
        sheet = TimeToolsSheet(self, initial="timer")
        sheet.show()
        return sheet

    def open_stopwatch(self):
        sheet = TimeToolsSheet(self, initial="stopwatch")
        sheet.show()
        return sheet

    def _timer_finished(self):
        self.notify("Timer finished", kind="success")
        self.speak("Your timer is finished.", kind="answer")

    # -- tasks ---------------------------------------------------------
    def open_new_task(self):
        form = TaskForm(self, self._save_task)
        form.show()

    def open_task(self, task):
        form = TaskForm(self, self._save_task, task=task, on_delete=self.delete_task)
        form.show()

    def _save_task(self, values, task):
        try:
            if task is not None and task.id:
                before = {name: getattr(task, name) for name in
                          ("title", "description", "deadline", "estimated_minutes",
                           "load_level", "status", "scheduled_date", "pinned",
                           "repeat_rule", "repeat_until", "series_id")}
                updated = self.repo.update_task(task.id, **values)
                if updated is None:
                    raise ValueError("that task no longer exists")
                self._remember(f"editing “{task.title}”",
                               lambda task_id=task.id, old=before:
                               self.repo.update_task(task_id, **old))
                self.notify("Task updated", kind="success")
            else:
                created = self.repo.create_task(**values)
                self._remember(f"adding “{created.title}”",
                               lambda task_id=created.id: self.repo.delete_task(task_id))
                self.notify("Task added", kind="success")
        except Exception as exc:
            logger.warning("could not save the task: %s", exc)
            self.notify(f"Could not save: {exc}", kind="error")
            return False
        self.materialize_repeats()
        self.refresh()
        return True

    def complete_task(self, task):
        done = str(task.status).casefold() == "completed"
        try:
            self.repo.update_task(task.id, status="pending" if done else "completed")
            self._remember(("reopening " if done else "completing ") + f"“{task.title}”",
                           lambda task_id=task.id, status="completed" if done else "pending":
                           self.repo.update_task(task_id, status=status))
        except Exception as exc:
            self.notify(f"Could not update: {exc}", kind="error")
            return
        if done:
            self.notify("Reopened", kind="success")
        else:
            self.notify(f"Done · {task.title[:40]}", kind="success")
            self.speak(f"{task.title} is done.", kind="action")
        self.refresh()

    def delete_task(self, task):
        try:
            if not self.repo.delete_task(task.id):
                self.notify("That task no longer exists", kind="warn")
                return
        except Exception as exc:
            self.notify(f"Could not delete: {exc}", kind="error")
            return
        copy = {name: getattr(task, name) for name in
                ("title", "description", "deadline", "estimated_minutes",
                 "load_level", "status", "scheduled_date", "pinned",
                 "repeat_rule", "repeat_until", "series_id")}
        self._remember(f"deleting “{task.title}”",
                       lambda values=copy: self.repo.create_task(**values))
        self.notify("Task deleted", kind="success")
        self.refresh()

    def undo(self):
        """Reverse the newest change, from the interface or the assistant."""
        try:
            label_text = self.undo_stack.undo()
        except Exception as exc:
            logger.warning("undo failed: %s", exc)
            self.notify(f"Could not undo: {exc}", kind="error")
            return None
        if label_text is None:
            self.notify("Nothing to undo")
            return None
        self.notify(f"Undid {label_text}", kind="success")
        self.refresh()
        return label_text

    def _remember(self, label_text, undo):
        try:
            self.undo_stack.push(label_text, undo)
        except (TypeError, ValueError):
            pass

    # -- assistant -----------------------------------------------------
    def speak(self, text, *, kind="answer"):
        if self.speaker is None or not text:
            return
        if self.speech_mode == "off":
            return
        if self.speech_mode == "answers" and kind != "answer":
            return
        self.speaker.say(text)

    def set_speech_mode(self, mode):
        if mode not in {"off", "answers", "always"}:
            return
        self.speech_mode = mode if self.speaker is not None else "off"
        preferences.set_value("speech_mode", self.speech_mode)
        preferences.set_value("speech", self.speech_mode != "off")
        if not self.speech_enabled and self.speaker is not None:
            self.speaker.stop()
        self.notify({"off": "Spoken replies off", "answers": "Spoken answers only",
                     "always": "Everything is spoken"}[self.speech_mode])
        self.pages["assistant"].refresh_speech_button()

    def toggle_speech(self):
        self.set_speech_mode("off" if self.speech_enabled else "always")

    # -- settings ------------------------------------------------------
    def open_settings(self):
        self.settings_sheet = SettingsSheet(self, self)
        self.settings_sheet.show()
        return self.settings_sheet

    def apply_theme(self, mode):
        if mode == theme.mode():
            return
        self.on_toggle_theme()

    def set_interface_scale(self, value):
        """Save a new interface scale and rebuild the window at that size."""
        stored = theme.set_choice(value)
        if self.on_interface_scale is not None:
            self.on_interface_scale()
        else:
            self.notify(f"Interface scale {stored} applies on the next launch")

    def set_reduce_motion(self, value):
        self.reduce_motion = bool(value)
        preferences.set_value("reduce_motion", self.reduce_motion)
        self.pages["assistant"].set_reduce_motion(self.reduce_motion)
        self.toasts.set_reduce_motion(self.reduce_motion)
        self.notify("Reduced motion on" if value else "Animations on")

    def set_reminders(self, value):
        self.reminders_on = bool(value)
        preferences.set_value("reminders", self.reminders_on)
        if self._reminder_timer.isActive():
            self._reminder_timer.stop()
        if self.reminders_on:
            self._reminder_timer.start()
        self.reminders.seen.clear()
        self.notify("Reminders on" if value else "Reminders off")

    def data_folder(self):
        db_path = self.repo.db_path
        return f"Data: {db_path}  ·  Backups: {folder_for(db_path)}"

    def backup_now(self):
        try:
            path = run_backup(self.repo.db_path, force=True)
        except Exception as exc:
            logger.warning("backup failed: %s", exc)
            self.notify(f"Backup failed: {exc}", kind="error")
            return None
        if path:
            self.notify("Backup saved", kind="success")
        return path

    def export_tasks(self):
        target, selected = QFileDialog.getSaveFileName(
            self, "Export tasks", "auraplan-tasks.json",
            "AuraPlan JSON (*.json);;Spreadsheet CSV (*.csv)")
        if not target:
            return None
        try:
            if str(target).casefold().endswith(".csv") or "CSV" in selected:
                if not str(target).casefold().endswith(".csv"):
                    target += ".csv"
                count = export_csv(self.repo, target)
            else:
                count = export_json(self.repo, target)
        except Exception as exc:
            logger.warning("export failed: %s", exc)
            self.notify(f"Export failed: {exc}", kind="error")
            return None
        self.notify(f"Exported {count} tasks", kind="success")
        return target, count

    def import_tasks(self):
        target, _selected = QFileDialog.getOpenFileName(
            self, "Import tasks", "", "AuraPlan JSON or CSV (*.json *.csv);;All files (*.*)")
        if not target:
            return None
        try:
            if str(target).casefold().endswith(".csv"):
                result = import_csv(self.repo, target)
            else:
                result = import_json(self.repo, target)
        except Exception as exc:
            logger.warning("import failed: %s", exc)
            self.notify(f"Import failed: {exc}", kind="error")
            return None
        self.refresh()
        self.notify(f"Imported {result['created']} tasks", kind="success")
        return result

    # -- autostart -----------------------------------------------------
    def startup_enabled(self):
        try:
            return startup.is_enabled()
        except OSError:
            return False

    def startup_hint(self):
        if not startup.is_supported():
            return "Only available on Windows."
        return ("A shortcut in your Startup folder." if not self.startup_enabled()
                else "On — AuraPlan opens with Windows.")

    def set_startup(self, value):
        try:
            if value:
                startup.enable()
                return True, "AuraPlan will start with Windows."
            startup.disable()
            return True, "No longer starts with Windows."
        except (OSError, FileNotFoundError) as exc:
            logger.warning("startup shortcut failed: %s", exc)
            return False, f"Could not change startup: {exc}"

    # -- reminders -----------------------------------------------------
    def _poll_reminders(self):
        fresh = []
        if self.reminders_on:
            try:
                now = datetime.now().astimezone()
                pending = list(self.repo.list_tasks(include_completed=False))
                plan = generate_schedule(pending, available_minutes=self.minutes,
                                         energy=self.energy_value())
                day = build_day(plan["scheduled"], now=now,
                                start=f"{self.study_start:02d}:00")
                fresh = self.reminders.poll(pending, now=now, blocks=day["blocks"])
            except Exception:
                logger.warning("reminder poll failed", exc_info=True)
                fresh = []
        for reminder in fresh[:2]:
            self.notify(reminder.message,
                        kind="warn" if reminder.kind != "due" else "info")
            self.speak(reminder.message, kind="answer")
        if self.reminders_on and not self._reminder_timer.isActive():
            self._reminder_timer.start()

    def handle_action(self, action):
        if not action:
            return
        if "minutes" in action:
            self.set_minutes(action["minutes"])
        if "energy" in action:
            self.set_energy(action["energy"])
        if action.get("stop_focus"):
            self.finish_focus(False)
        if action.get("focus") is not None:
            task = self.repo.get_task(int(action["focus"]))
            if task is not None:
                self.start_focus(task)
        if action.get("focus_next"):
            pending = [task for task in self.repo.list_tasks()
                       if str(task.status).casefold() not in {"completed", "cancelled"}]
            plan = generate_schedule(pending, available_minutes=self.minutes,
                                     energy=self.energy_value())
            if plan["scheduled"]:
                self.start_focus(self.repo.get_task(plan["scheduled"][0]["id"]))
        if action.get("refresh"):
            self.refresh()
        if action.get("navigate"):
            self.navigate(action["navigate"])
            return
        if action.get("navigate") is None and any(
                key in action for key in ("minutes", "energy", "focus", "focus_next")):
            self.refresh()

    def set_voice(self, voice, error=None):
        self.voice = voice
        self.voice_error = error
        self.voice_loading = False
        self.pages["assistant"].voice_changed()

    def notify(self, message, kind="info"):
        if getattr(self, "toasts", None) is not None:
            self.toasts.show(message, kind=kind)

    # -- teardown ------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "toasts", None) is not None:
            self.toasts.reposition()

    def shutdown(self):
        self._focus_timer.stop()
        self._reminder_timer.stop()
        self._save_focus_state()
        page = self.pages.get("assistant")
        if page is not None:
            page.stop_listening()
