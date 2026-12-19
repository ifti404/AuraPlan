"""The next seven days: a week strip, risk notice and one card per day."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout

from page_base import Page, format_minutes, icon_label, label
from planner import plan_week
from theme import px
from widgets import Card, Meter, PillButton


class WeekPage(Page):
    def build(self, layout, animate=False):
        shell = self.shell
        tasks = [task for task in shell.repo.list_tasks()
                 if str(task.status).casefold() not in {"completed", "cancelled"}]
        try:
            plan = plan_week(tasks, daily_minutes=shell.minutes, energy=shell.energy_value(),
                             days=7, study_start=shell.study_start,
                             study_end=shell.study_end)
        except Exception:
            plan = {"days": [], "at_risk": [], "late": []}
        total = sum(day["used_minutes"] for day in plan["days"])
        risks = len(plan["at_risk"]) + len(plan["late"])
        subtitle = f"{format_minutes(total)} of study planned"
        if risks:
            subtitle += f"  ·  {risks} at risk"
        self.header("Next 7 days", "The week ahead", subtitle)
        self._strip(layout, plan["days"])

        if plan["late"] + plan["at_risk"]:
            card = Card(fill="warn", padding=14)
            row = QHBoxLayout()
            row.setSpacing(px(10))
            row.addWidget(icon_label("warning", color="warn", size=15))
            row.addWidget(label("Some work cannot fit before its deadline. Try a longer "
                                "day or a lighter week.", "body", "bold", "warn", wrap=True), 1)
            pill = PillButton("Add 30 min", kind="warn", height=30, size="small")
            pill.clicked.connect(lambda: shell.set_minutes(shell.minutes + 30))
            row.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
            card.body.addLayout(row)
            layout.addSpacing(px(12))
            layout.addWidget(card)

        empty_days = 0
        for day in plan["days"]:
            blocks = day["blocks"]
            if not blocks:
                empty_days += 1
                continue
            card = Card(fill="surface", padding=16)
            moment = date.fromisoformat(day["date"])
            head = QHBoxLayout()
            head.setSpacing(px(8))
            head.addWidget(label(moment.strftime("%A"), "emph", "bold"))
            head.addWidget(label(moment.strftime("%b %d"), "small", tone="faint"),
                           alignment=Qt.AlignmentFlag.AlignBottom)
            head.addStretch(1)
            head.addWidget(label(format_minutes(day["used_minutes"]), "small", "bold",
                                 "accent"))
            card.body.addLayout(head)
            for block in blocks:
                line = QHBoxLayout()
                line.setSpacing(px(10))
                dot = label("•", "body", tone="faint")
                dot.setFixedWidth(px(8))
                line.addWidget(dot)
                line.addWidget(label(block["title"], "body"), 1)
                line.addWidget(label(format_minutes(block["minutes"]), "small", tone="muted"))
                card.body.addLayout(line)
            layout.addSpacing(px(8))
            layout.addWidget(card)

        if empty_days:
            layout.addWidget(label(f"{empty_days} day{'s' if empty_days != 1 else ''} with no "
                                   "study blocks.", "small", tone="faint"))
            layout.itemAt(layout.count() - 1).widget().setContentsMargins(0, px(12), 0, 0)

    def _strip(self, layout, days):
        card = Card(fill="surface", padding=16)
        row = QHBoxLayout()
        row.setSpacing(px(4))
        peak = max([day["used_minutes"] for day in days] + [1])
        today = datetime.now().date()
        for index, day in enumerate(days):
            column = QVBoxLayout()
            column.setSpacing(px(4))
            column.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            moment = date.fromisoformat(day["date"]) if day["date"] else today
            is_today = index == 0 or moment == today
            column.addWidget(label(moment.strftime("%a").upper(), "micro", "bold",
                                   "accent" if is_today else "faint"))
            column.itemAt(0).widget().setAlignment(Qt.AlignmentFlag.AlignHCenter)
            number = label(moment.strftime("%d"), "emph", "bold",
                           "text" if is_today else "muted")
            number.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(number)
            meter = Meter(vertical=True, thickness=8, length=54)
            meter.set_fraction(day["used_minutes"] / peak, animate=False)
            column.addWidget(meter, 0, Qt.AlignmentFlag.AlignHCenter)
            caption = label(format_minutes(day["used_minutes"], compact=True), "micro",
                            tone="muted" if day["used_minutes"] else "faint")
            caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(caption)
            row.addLayout(column, 1)
        card.body.addLayout(row)
        layout.addWidget(card)
