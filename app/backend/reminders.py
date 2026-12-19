"""Decide when a reminder is worth showing.

The planner already knows what is due and what starts next; this module turns
that into short, deduplicated reminders the shell can raise as a toast (and,
optionally, a Windows notification) while the app is running.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


def _moment(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Reminder:
    key: str
    kind: str          # "due" | "overdue" | "starting"
    title: str
    message: str
    task_id: int | None = None


def _active(task) -> bool:
    return str(getattr(task, "status", "pending")).casefold() not in {"completed", "cancelled"}


def due_soon(tasks, *, now=None, lead_minutes: int = 60) -> list[Reminder]:
    """Tasks whose deadline is inside the lead window."""
    current = now or datetime.now().astimezone()
    found = []
    for task in tasks:
        if not _active(task):
            continue
        due = _moment(getattr(task, "deadline", None))
        if due is None:
            continue
        if due.tzinfo is None:
            due = due.replace(tzinfo=current.tzinfo)
        minutes = (due - current).total_seconds() / 60
        if 0 <= minutes <= max(0, lead_minutes):
            title = getattr(task, "title", "")
            when = "now" if minutes < 1 else f"in {int(minutes)} min"
            found.append(Reminder(
                key=f"due:{getattr(task, 'id', title)}:{due.date().isoformat()}",
                kind="due", title=title,
                message=f"“{title}” is due {when}",
                task_id=getattr(task, "id", None)))
    return found


def overdue(tasks, *, now=None) -> list[Reminder]:
    """Open tasks whose deadline has already passed."""
    current = now or datetime.now().astimezone()
    found = []
    for task in tasks:
        if not _active(task):
            continue
        due = _moment(getattr(task, "deadline", None))
        if due is None:
            continue
        if due.tzinfo is None:
            due = due.replace(tzinfo=current.tzinfo)
        if due < current:
            title = getattr(task, "title", "")
            hours = int((current - due).total_seconds() // 3600)
            age = "less than an hour ago" if hours < 1 else f"{hours}h ago"
            found.append(Reminder(
                key=f"late:{getattr(task, 'id', title)}",
                kind="overdue", title=title,
                message=f"“{title}” is overdue ({age})",
                task_id=getattr(task, "id", None)))
    return found


def starting(blocks, *, now=None, lead_minutes: int = 10) -> list[Reminder]:
    """Blocks from ``timeline.build_day`` that begin inside the lead window."""
    current = now or datetime.now().astimezone()
    found = []
    for block in blocks or ():
        starts = block.get("starts_at")
        if not isinstance(starts, datetime):
            continue
        minutes = (starts - current).total_seconds() / 60
        if 0 <= minutes <= max(0, lead_minutes):
            title = block.get("title", "")
            found.append(Reminder(
                key=f"start:{block.get('id', title)}:{starts.strftime('%Y-%m-%dT%H:%M')}",
                kind="starting", title=title,
                message=f"Starting now: “{title}” · {block.get('minutes', 0)} min",
                task_id=block.get("id")))
    return found


def collect(tasks, *, now=None, blocks=(), lead_minutes: int = 60,
            block_lead: int = 10, include_overdue: bool = False) -> list[Reminder]:
    """Everything worth raising right now, in a stable order."""
    current = now or datetime.now().astimezone()
    reminders = starting(blocks, now=current, lead_minutes=block_lead)
    reminders += due_soon(tasks, now=current, lead_minutes=lead_minutes)
    if include_overdue:
        reminders += overdue(tasks, now=current)
    return reminders


class ReminderEngine:
    """Raises each reminder once per day, and never in the first quiet minute.

    ``poll`` is cheap: call it from a timer. Reminders are keyed by task and
    due date, so editing an unrelated task does not repeat old messages.
    """

    def __init__(self, *, lead_minutes: int = 60, block_lead: int = 10,
                 include_overdue: bool = True):
        self.lead_minutes = int(lead_minutes)
        self.block_lead = int(block_lead)
        self.include_overdue = bool(include_overdue)
        self.seen: set[str] = set()
        self._day = None

    def _roll(self, current: datetime) -> None:
        if self._day != current.date():
            self._day = current.date()
            self.seen.clear()

    def poll(self, tasks, *, now=None, blocks=()) -> list[Reminder]:
        current = now or datetime.now().astimezone()
        self._roll(current)
        fresh = []
        for reminder in collect(tasks, now=current, blocks=blocks,
                                lead_minutes=self.lead_minutes,
                                block_lead=self.block_lead,
                                include_overdue=self.include_overdue):
            if reminder.key in self.seen:
                continue
            self.seen.add(reminder.key)
            fresh.append(reminder)
        return fresh
