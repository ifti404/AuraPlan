"""Today: one hero card with the next block, then the day's plan."""
from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

import theme
from insights import minutes_today, streak
from page_base import Page, due_text, format_minutes, icon_label, label, \
    task_meta
from planner import plan_week
from scheduler import generate_schedule
from theme import px
from timeline import build_day, minutes_until
from widgets import Card, PillButton, Ring, Segmented, Stepper, TaskTile, hr


class TodayPage(Page):
    def __init__(self, shell):
        super().__init__(shell)
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_label = None

    def showEvent(self, event):
        super().showEvent(event)
        self._clock_timer.start()
        self._update_clock()

    def hideEvent(self, event):
        self._clock_timer.stop()
        super().hideEvent(event)

    def _update_clock(self):
        widget = self._clock_label
        if widget is None:
            return
        try:
            from PyQt6 import sip
            if sip.isdeleted(widget):
                self._clock_label = None
                return
        except Exception:
            pass
        widget.setText(datetime.now().astimezone().strftime("%I:%M %p"))

    def build(self, layout, animate=False):
        shell = self.shell
        now = datetime.now()
        tasks = shell.repo.list_tasks()
        pending = [task for task in tasks
                   if str(task.status).casefold() not in {"completed", "cancelled"}]
        minutes = shell.minutes
        energy = shell.energy_value()
        try:
            plan = generate_schedule(pending, available_minutes=minutes, energy=energy,
                                     study_start=shell.study_start,
                                     study_end=shell.study_end)
            week = plan_week(pending, daily_minutes=minutes, energy=energy,
                             study_start=shell.study_start, study_end=shell.study_end)
            risks = week["late"] + week["at_risk"]
            day = build_day(plan["scheduled"], now=now, start=f"{shell.study_start:02d}:00")
        except Exception:
            plan = {"scheduled": [], "deferred": [], "at_risk": []}
            risks = []
            day = {"blocks": []}

        studied = minutes_today(shell.repo.list_study_sessions(), today=now)
        days = streak(shell.repo.list_study_sessions(), today=now)
        self.header("Dashboard", "Today", now.strftime("%A, %B %d"),
                    actions=[self.new_task_button()])
        self._summary_stats(layout, studied, len(pending), days)
        self._patterns(layout)

        if shell.focus is not None:
            self._focus_card(layout)

        self._hero(layout, plan, minutes, risks, day)

        scheduled = plan["scheduled"]
        blocks = day["blocks"]
        planned = sum(int(item.get("scheduled_minutes") or 0) for item in scheduled)
        leftover = max(0, minutes - planned)
        span = f"  ·  {blocks[0]['start']}–{blocks[-1]['end']}" if blocks else ""
        self.section("Today",
                     (f"{len(blocks)} block{'s' if len(blocks) != 1 else ''}"
                      f"  ·  {format_minutes(planned)}" + span) if scheduled else None,
                     right=f"{format_minutes(leftover)} free" if leftover else None)
        if scheduled:
            task_grid = QGridLayout()
            task_grid.setHorizontalSpacing(px(10))
            task_grid.setVerticalSpacing(px(10))
            columns = 2 if self.width() < px(900) else 3
            tile_index = 0
            layout.addLayout(task_grid)
            for index, item in enumerate(scheduled):
                task = next((candidate for candidate in pending
                             if candidate.id == item.get("id")), None)
                if task is None:
                    continue
                block = next((candidate for candidate in blocks
                              if candidate.get("id") == item.get("id")), None)
                tile = TaskTile(task, meta=task_meta(task, minutes=item.get("scheduled_minutes")),
                                when=f"{block['start']}–{block['end']}" if block else "")
                tile.opened.connect(shell.open_task)
                tile.toggled.connect(shell.complete_task)
                task_grid.addWidget(tile, tile_index // columns, tile_index % columns)
                tile_index += 1
        elif pending:
            self._empty("Nothing fits today",
                        "Your tasks need more time than you have. Add half an hour, "
                        "or finish one of the smaller blocks first.")
        else:
            self._empty("A clear day",
                        "Add a task and AuraPlan will place it in the best slot it can find.")

        deferred = plan["deferred"]
        if deferred:
            self.section("Later", f"{len(deferred)} waiting for another day", top=14)
            for item in deferred[:4]:
                card = Card(fill="alt", padding=12)
                card.setFixedHeight(px(46))
                row = QHBoxLayout()
                row.setSpacing(px(10))
                row.addWidget(label(item.get("title", ""), "body", tone="muted"), 1)
                stamp = ""
                try:
                    moment = datetime.fromisoformat(
                        str(item.get("deadline")).replace("Z", "+00:00"))
                    stamp = moment.strftime("%a %d %b")
                except (TypeError, ValueError):
                    pass
                if item.get("repeat_rule"):
                    row.addWidget(label(f"repeats {item['repeat_rule']}", "micro",
                                        tone="faint"))
                if stamp:
                    row.addWidget(label(stamp, "small", tone="muted"))
                row.addWidget(label(format_minutes(item.get("estimated_minutes")), "small",
                                    tone="faint"))
                card.body.addLayout(row)
                layout.addWidget(card)
                layout.addSpacing(px(6))


    # -- hero ----------------------------------------------------------
    def _hero(self, layout, plan, minutes, risks, day):
        shell = self.shell
        scheduled = plan["scheduled"]
        next_item = scheduled[0] if scheduled else None
        task = None
        if next_item is not None:
            task = next((candidate for candidate in shell.repo.list_tasks()
                         if candidate.id == next_item.get("id")), None)
        planned = sum(int(item.get("scheduled_minutes") or 0) for item in scheduled)

        card = Card(fill="surface", padding=24)
        compact = self.window().width() < px(1000)
        top = QVBoxLayout() if compact else QHBoxLayout()
        top.setSpacing(px(16 if compact else 24))
        ring = Ring(150)
        fraction = planned / minutes if minutes else 0
        ring.set_data(fraction, f"{round(min(fraction, 1) * 100)}%",
                      f"of {format_minutes(minutes)}", animate=False)
        top.addWidget(ring, 0, Qt.AlignmentFlag.AlignHCenter if compact
                      else Qt.AlignmentFlag.AlignTop)

        info = QVBoxLayout()
        info.setSpacing(px(4))
        info.addWidget(label("UP NEXT" if task is not None else "ALL CLEAR", "micro",
                             "bold", "accent" if task is not None else "faint"))
        if task is not None:
            title = label(task.title, "title", "black", wrap=True)
            info.addWidget(title)
            blocks = day.get("blocks") or []
            block = blocks[0] if blocks else None
            clock = f"{block['start']}–{block['end']}  ·  " if block else ""
            due = due_text(task.deadline)
            meta = (f"{clock}{str(task.load_level).title()} load  ·  "
                    f"{format_minutes(next_item.get('scheduled_minutes'))}  ·  "
                    + (due if due.startswith("overdue") else f"due {due}"))
            info.addWidget(label(meta, "small", tone="muted", wrap=True))
            if block is not None:
                starts_in = minutes_until(block["starts_at"])
                if starts_in is not None and 0 < starts_in <= 90:
                    info.addWidget(label(f"starts in {starts_in} min", "micro", tone="accent"))
            actions = QHBoxLayout()
            actions.setSpacing(px(8))
            start = PillButton("Start focus", kind="primary", icon_name="play", height=40)
            start.clicked.connect(lambda: shell.start_focus(task))
            done = PillButton("Done", kind="soft", icon_name="check", height=40)
            done.clicked.connect(lambda: shell.complete_task(task))
            actions.addWidget(start)
            actions.addWidget(done)
            if len(scheduled) > 1:
                actions.addWidget(label(f"+{len(scheduled) - 1} more after this",
                                        "small", tone="faint"))
            actions.addStretch(1)
            info.addSpacing(px(6))
            info.addLayout(actions)
        else:
            info.addWidget(label("Nothing scheduled", "title", "black", wrap=True))
            info.addWidget(label("Your schedule is clear. Use New task to plan something.",
                                 "small", tone="muted", wrap=True))
        top.addLayout(info, 1)
        card.body.addLayout(top)
        card.body.addWidget(hr())

        time_controls = QHBoxLayout()
        time_controls.setSpacing(px(10))
        time_controls.addWidget(label("Study time", "small", tone="muted"))
        stepper = Stepper(shell.minutes, step=30, minimum=15, maximum=720)

        def change_minutes(value):
            # A declined long-day confirmation leaves the study budget alone, so
            # the control has to show the real value again.
            if shell.set_minutes(value) is False:
                stepper.restore(shell.minutes)

        stepper.on_change = change_minutes
        time_controls.addWidget(stepper)
        time_controls.addStretch(1)
        energy_controls = QHBoxLayout()
        energy_controls.setSpacing(px(10))
        energy_controls.addWidget(label("Energy", "small", tone="muted"))
        segmented = Segmented(["Low", "Medium", "High"], shell.energy,
                              on_change=shell.set_energy, width=190, height=32)
        energy_controls.addWidget(segmented)
        energy_controls.addStretch(1)
        if compact:
            card.body.addLayout(time_controls)
            card.body.addLayout(energy_controls)
        else:
            controls = QHBoxLayout()
            controls.setSpacing(px(10))
            controls.addLayout(time_controls)
            controls.addSpacing(px(14))
            controls.addLayout(energy_controls)
            card.body.addLayout(controls)
        layout.addWidget(card)

        if risks:
            self._risk_line(layout, risks)

    def _risk_line(self, layout, risks):
        first = risks[0]
        card = Card(fill="warn", padding=14)
        row = QHBoxLayout()
        row.setSpacing(px(10))
        row.addWidget(icon_label("warning", color="warn", size=16))
        message = (f"{first.get('title')} needs more time before its deadline"
                   if len(risks) == 1 else
                   f"{len(risks)} tasks need more time before their deadlines")
        row.addWidget(label(message, "body", "bold", "warn", wrap=True), 1)
        pill = PillButton("+30 min", kind="warn", height=30, size="small")
        pill.clicked.connect(lambda: self.shell.set_minutes(self.shell.minutes + 30))
        row.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
        card.body.addLayout(row)
        layout.addSpacing(px(10))
        layout.addWidget(card)

    def _focus_card(self, layout):
        shell = self.shell
        compact = self.window().width() < px(1000)
        card = Card(fill="accent", padding=16)
        row = QVBoxLayout() if compact else QHBoxLayout()
        row.setSpacing(px(8 if compact else 12))
        copy = QVBoxLayout()
        copy.setSpacing(px(2))
        copy.addWidget(label("FOCUSING", "micro", "bold", "accent"))
        copy.addWidget(label(shell.focus["task"].title, "emph", "bold"))
        if compact:
            heading = QHBoxLayout()
            heading.addLayout(copy, 1)
        else:
            heading = row
            heading.addLayout(copy, 1)
        clock = QLabel(shell.clock_text)
        clock.setFont(theme.font("lead", "black"))
        clock.setStyleSheet(f"color: {theme.t('accent')}; background: transparent;")
        heading.addWidget(clock, 0, Qt.AlignmentFlag.AlignVCenter)
        heading.addWidget(label("remaining", "small", tone="muted"),
                           0, Qt.AlignmentFlag.AlignVCenter)
        if compact:
            row.addLayout(heading)
            actions = QHBoxLayout()
            actions.addStretch(1)
        else:
            actions = row
        try:
            shell.clock_changed.disconnect()
        except (TypeError, RuntimeError):
            pass
        shell.clock_changed.connect(clock.setText)
        if shell.focus["paused"]:
            resume = PillButton("Resume", kind="primary", height=34)
            resume.clicked.connect(shell.resume_focus)
            actions.addWidget(resume)
            actions.addWidget(label("PAUSED", "micro", "bold", "warn"))
        else:
            pause = PillButton("Pause", kind="ghost", height=34)
            pause.clicked.connect(shell.pause_focus)
            actions.addWidget(pause)
        finish = PillButton("Finish", kind="primary", height=34)
        finish.clicked.connect(lambda: shell.finish_focus(True))
        actions.addWidget(finish)
        stop = PillButton("Stop", kind="ghost", height=34)
        stop.clicked.connect(lambda: shell.finish_focus(False))
        actions.addWidget(stop)
        if compact:
            row.addLayout(actions)
        card.body.addLayout(row)
        layout.addSpacing(px(12))
        layout.addWidget(card)

    def _empty(self, title, caption):
        card = Card(fill="surface", padding=22)
        card.setMinimumHeight(px(140))
        row = QHBoxLayout()
        row.setSpacing(px(16))
        row.addWidget(icon_label("spark", color="faint", size=22), 0,
                      Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(px(4))
        copy.addWidget(label(title, "lead", "bold"))
        copy.addWidget(label(caption, "body", tone="muted", wrap=True))
        row.addLayout(copy, 1)
        card.body.addLayout(row)
        self.layout.addWidget(card)

    def _summary_stats(self, layout, studied, open_tasks, days):
        row = QHBoxLayout()
        row.setSpacing(px(10))
        time_card = Card(fill="accent", padding=14, spacing=4)
        time_card.body.addWidget(label("LOCAL TIME", "micro", "bold", "accent"))
        self._clock_label = label("", "display", "black")
        self._clock_label.setMinimumWidth(px(150))
        time_card.body.addWidget(self._clock_label)
        self._update_clock()
        row.addWidget(time_card, 2)
        for caption, value, glyph in (
                ("STUDIED TODAY", format_minutes(studied), "clock"),
                ("TASKS OPEN", str(open_tasks), "list"),
                ("STUDY STREAK", f"{days} day{'s' if days != 1 else ''}", "flame")):
            card = Card(fill="surface", padding=14, spacing=4)
            head = QHBoxLayout()
            head.setSpacing(px(6))
            head.addWidget(icon_label(glyph, color="accent", size=14))
            head.addWidget(label(caption, "micro", "bold", "faint"))
            card.body.addLayout(head)
            card.body.addWidget(label(value, "lead", "black"))
            row.addWidget(card, 1)
        layout.addLayout(row)
        layout.addSpacing(px(10))

    def _patterns(self, layout):
        try:
            insights = self.shell.repo.study_recommendations()
        except Exception:
            return
        sessions = int(insights.get("sessions_analyzed") or 0)
        if not sessions:
            return
        recommendations = insights.get("recommendations") or []
        card = Card(fill="surface", padding=18)
        head = QHBoxLayout()
        head.setSpacing(px(10))
        head.addWidget(icon_label("target", color="accent", size=15))
        head.addWidget(label("What your sessions show", "emph", "bold"))
        head.addStretch(1)
        card.body.addLayout(head)
        text = (recommendations[0]["recommendation"] if recommendations else
                "Keep recording focus sessions — patterns appear after a few more.")
        card.body.addWidget(label(text, "body", tone="muted", wrap=True))
        layout.addSpacing(px(18))
        layout.addWidget(card)
