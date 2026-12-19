"""Repeating tasks: rules, occurrence dates and materialisation.

A task with ``repeat_rule`` is a template. Future copies are created lazily
(``materialize``) with ``series_id`` pointing at the template, so the plan can
show "Lab report" every Tuesday without the student retyping it.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

RULES = ("daily", "weekdays", "weekly", "monthly")
MAX_HORIZON = 60


def normalise(rule) -> str | None:
    """Return a canonical rule name, ``None`` for no repeat, or raise."""
    if rule in (None, "", False):
        return None
    text = str(rule).strip().casefold().replace("_", " ")
    aliases = {"every day": "daily", "day": "daily", "every weekday": "weekdays",
               "weekday": "weekdays", "weekly": "weekly", "every week": "weekly",
               "monthly": "monthly", "every month": "monthly"}
    text = aliases.get(text, text)
    if text not in RULES:
        raise ValueError(f"repeat rule must be one of {', '.join(RULES)}")
    return text


def _moment(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def step(day: date, rule: str) -> date:
    """The occurrence after ``day`` for ``rule``."""
    rule = normalise(rule)
    if rule == "daily":
        return day + timedelta(days=1)
    if rule == "weekdays":
        nxt = day + timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        return nxt
    if rule == "weekly":
        return day + timedelta(days=7)
    if rule == "monthly":
        month = day.month + 1
        year = day.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        for candidate in range(day.day, 0, -1):
            try:
                return date(year, month, candidate)
            except ValueError:
                continue
        return date(year, month, 1)
    raise ValueError(f"unknown repeat rule: {rule!r}")


def occurrences(deadline, rule, *, today: date | None = None, horizon_days: int = 14,
                until=None) -> list[datetime]:
    """All future occurrence moments of ``rule`` within the horizon.

    The first occurrence is ``deadline`` itself; only moments after today's
    start of day (so today's remaining occurrence still counts) and on or
    before ``until`` are returned.
    """
    rule = normalise(rule)
    start = _moment(deadline)
    if rule is None or start is None:
        return []
    today = today or date.today()
    horizon_days = max(1, min(MAX_HORIZON, int(horizon_days)))
    limit_day = today + timedelta(days=horizon_days)
    stop = _moment(until)
    # A date-only repeat limit means the whole date. Keep comparisons safe
    # when the deadline carries a timezone and the imported limit does not.
    if stop is not None and isinstance(until, str) and len(until.strip()) == 10:
        stop = datetime.combine(stop.date(), time.max)
    if stop is not None and start.tzinfo is not None and stop.tzinfo is None:
        stop = stop.replace(tzinfo=start.tzinfo)
    elif stop is not None and start.tzinfo is None and stop.tzinfo is not None:
        stop = stop.replace(tzinfo=None)
    clock = start.time()
    day = start.date()
    found = []
    # A template whose first occurrence is far in the past still has to catch
    # up to the horizon one step at a time; cap the loop so a corrupt date can
    # never spin here.
    for _ in range(4000):
        if day > limit_day:
            break
        if day >= today:
            moment = datetime.combine(day, clock)
            if start.tzinfo is not None:
                moment = moment.replace(tzinfo=start.tzinfo)
            if stop is None or moment <= stop:
                found.append(moment)
        day = step(day, rule)
    return found


def materialize(repository, *, now=None, horizon_days: int = 14) -> int:
    """Create the upcoming occurrences of every repeating task.

    Templates are tasks that carry ``repeat_rule`` and no ``series_id``.
    Occurrences already present (same ``series_id`` and same deadline day) are
    skipped, so calling this on every start is safe. Returns how many tasks
    were created.
    """
    moment = now or datetime.now().astimezone()
    today = moment.date()
    try:
        # Completed copies count too: otherwise finishing today's occurrence and
        # restarting would recreate it, and the task would come back.
        tasks = repository.list_tasks()
    except Exception:
        return 0
    templates = [task for task in tasks if getattr(task, "repeat_rule", None)
                 and getattr(task, "series_id", None) in (None, "")
                 and str(getattr(task, "status", "pending")).casefold()
                 not in {"completed", "cancelled"}]
    if not templates:
        return 0
    existing: set[tuple[int, str]] = set()
    for task in tasks:
        series = getattr(task, "series_id", None)
        if series is not None and task.deadline:
            day = _moment(task.deadline)
            if day is not None:
                existing.add((int(series), day.date().isoformat()))
    created = 0
    for template in templates:
        rule = normalise(template.repeat_rule)
        if rule is None or not template.deadline:
            continue
        # The template is its own first occurrence. Without this the copy for
        # the template's own day is created too, and the task shows up twice.
        own_day = _moment(template.deadline)
        if own_day is not None:
            existing.add((int(template.id), own_day.date().isoformat()))
        for occurrence in occurrences(template.deadline, rule, today=today,
                                      horizon_days=horizon_days,
                                      until=getattr(template, "repeat_until", None)):
            key = (int(template.id), occurrence.date().isoformat())
            if key in existing:
                continue
            repository.create_task(
                title=template.title,
                description=template.description or "",
                deadline=occurrence.astimezone().isoformat()
                if occurrence.tzinfo is not None else occurrence.isoformat(),
                estimated_minutes=int(template.estimated_minutes or 0),
                load_level=template.load_level or "medium",
                series_id=int(template.id),
            )
            existing.add(key)
            created += 1
    return created
