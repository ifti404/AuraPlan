"""Review: what the last seven days actually looked like."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout

from insights import week_overview
from page_base import Page, format_minutes, icon_label, label
from theme import px
from widgets import BarChart, Card, HBar, PillButton


class ReviewPage(Page):
    def build(self, layout, animate=False):
        shell = self.shell
        now = datetime.now()
        try:
            overview = week_overview(shell.repo.list_study_sessions(),
                                     shell.repo.list_tasks(), today=now)
        except Exception:
            overview = {"minutes": 0, "sittings": 0, "per_day": [0] * 7,
                        "finished_tasks": 0, "planned_minutes": 0,
                        "average_minutes": 0, "active_days": 0, "best_hours": []}
        subtitle = (f"{format_minutes(overview['minutes'])} across "
                    f"{overview['active_days']} day"
                    f"{'s' if overview['active_days'] != 1 else ''}")
        back = PillButton("Back to today", kind="ghost", height=38)
        back.clicked.connect(lambda: shell.navigate("today"))
        self.header("Last 7 days", "How the week went", subtitle, actions=[back])

        if not overview["sittings"]:
            self._empty(layout)
            return
        self._stats(layout, overview)
        self._chart(layout, overview)
        self._hours(layout, overview)
        self._shape(layout, overview)

    # -- pieces --------------------------------------------------------
    def _stats(self, layout, overview):
        row = QHBoxLayout()
        row.setSpacing(px(8))
        entries = (("Studied", format_minutes(overview["minutes"]), "clock", "accent"),
                   ("Sessions", str(overview["sittings"]), "target", "text"),
                   ("Finished", str(overview["finished_tasks"]), "check", "text"),
                   ("Average", format_minutes(overview["average_minutes"]), "calendar", "muted"))
        for caption, value, glyph, tone in entries:
            card = Card(fill="surface", padding=16)
            card.setMinimumHeight(px(92))
            head = QHBoxLayout()
            head.setSpacing(px(10))
            head.addWidget(icon_label(glyph, color=tone, size=16))
            head.addWidget(label(caption.upper(), "micro", "bold", "faint"))
            head.addStretch(1)
            card.body.addLayout(head)
            number = label(value, "lead", "black")
            card.body.addWidget(number)
            row.addWidget(card, 1)
        layout.addLayout(row)

    def _chart(self, layout, overview):
        days = overview["per_day"]
        peak = max(days + [1])
        card = Card(fill="surface", padding=20)
        head = QVBoxLayout()
        head.setSpacing(px(2))
        head.addWidget(label("Minutes per day", "emph", "bold"))
        head.addWidget(label(f"peak {format_minutes(peak)}", "micro", tone="faint"))
        card.body.addLayout(head)
        labels = [((date.today() - timedelta(days=len(days) - 1 - index))
                   .strftime("%a")[:2].upper()) for index in range(len(days))]
        chart = BarChart(height=140)
        chart.set_data(labels, days)
        card.body.addWidget(chart)
        layout.addSpacing(px(10))
        layout.addWidget(card)

    def _hours(self, layout, overview):
        hours = overview.get("best_hours") or []
        if not hours:
            return
        card = Card(fill="surface", padding=18)
        head = QHBoxLayout()
        head.setSpacing(px(10))
        head.addWidget(icon_label("target", color="accent", size=15))
        head.addWidget(label("When you actually work", "emph", "bold"))
        head.addStretch(1)
        card.body.addLayout(head)
        peak = max(hour["minutes"] for hour in hours) or 1
        for hour in hours:
            row = QHBoxLayout()
            row.setSpacing(px(10))
            stamp = label(f"{hour['hour']:02d}:00", "small", tone="muted")
            stamp.setFixedWidth(px(46))
            row.addWidget(stamp)
            row.addWidget(HBar(hour["minutes"] / peak), 1)
            row.addWidget(label(format_minutes(hour["minutes"]), "micro", tone="faint"))
            card.body.addLayout(row)
        layout.addSpacing(px(10))
        layout.addWidget(card)

    def _shape(self, layout, overview):
        planned = overview["planned_minutes"]
        finished = overview["finished_tasks"]
        message = (f"{format_minutes(planned)} of work was planned this week and "
                   f"{finished} task{'s' if finished != 1 else ''} finished.")
        if planned and not finished:
            message += " Worth splitting the big ones into smaller sittings."
        card = Card(fill="alt", padding=18)
        head = QHBoxLayout()
        head.setSpacing(px(10))
        head.addWidget(icon_label("spark", color="muted", size=15))
        head.addWidget(label("Planned versus finished", "emph", "bold"))
        head.addStretch(1)
        card.body.addLayout(head)
        card.body.addWidget(label(message, "body", tone="muted", wrap=True))
        layout.addSpacing(px(10))
        layout.addWidget(card)

    def _empty(self, layout):
        card = Card(fill="surface", padding=24)
        card.setMinimumHeight(px(190))
        row = QHBoxLayout()
        row.setSpacing(px(16))
        row.addWidget(icon_label("clock", color="faint", size=24), 0,
                      Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(px(6))
        copy.addWidget(label("Nothing to review yet", "lead", "bold"))
        copy.addWidget(label("Start a focus session from Today and this page fills itself "
                             "in: minutes per day, when you concentrate best, and how much "
                             "of your plan you actually finished.", "body", tone="muted",
                             wrap=True))
        button = PillButton("Go to today", kind="primary", height=38)
        button.clicked.connect(lambda: self.shell.navigate("today"))
        copy.addSpacing(px(4))
        copy.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        row.addLayout(copy, 1)
        card.body.addLayout(row)
        layout.addWidget(card)
        layout.addWidget(label("A session lasts as long as you keep it running — stopping is "
                               "saved too.", "small", tone="faint"))
