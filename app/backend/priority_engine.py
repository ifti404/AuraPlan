"""Priority scoring for AuraPlan tasks. Higher scores should be scheduled first.

Scoring is deterministic and explainable: ``score_breakdown`` returns the
numeric components plus short human-readable reasons, and ``priority_score``
is the total used for ordering.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any, Mapping
from pattern_analyzer import analyze_patterns

DONE_STATUSES = frozenset({"done", "completed", "cancelled"})
URGENT_HOURS = 48             # tasks due inside this window are ranked by slack
# Hours of the day you can actually study. Deadlines are counted in this window
# only: a 4-hour task due at 08:00 tomorrow is not comfortable just because
# 20 clock hours remain, because most of them are night.
DEFAULT_STUDY_START = 8
DEFAULT_STUDY_END = 23


def _get(task: Mapping[str, Any] | Any, key: str, default=None):
    return task.get(key, default) if isinstance(task, Mapping) else getattr(task, key, default)


def _datetime(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def is_active(task) -> bool:
    return str(_get(task, "status", "pending")).casefold() not in DONE_STATUSES


def is_pinned(task) -> bool:
    """True when the student pinned the task to the top of the plan."""
    try:
        return bool(int(_get(task, "pinned", 0) or 0))
    except (TypeError, ValueError):
        return False


def task_minutes(task, default: int = 30) -> int:
    """Estimated duration in minutes, tolerant of bad data."""
    try:
        return max(0, int(_get(task, "estimated_minutes", _get(task, "estimated_duration", default))))
    except (TypeError, ValueError):
        return default


def task_load(task) -> str:
    return str(_get(task, "load_level", _get(task, "mental_load", "low"))).casefold()


def hours_until(deadline, now) -> float | None:
    """Hours from ``now`` to ``deadline``; naive values are read as local time."""
    deadline, now = _datetime(deadline), _datetime(now)
    if deadline is None:
        return None
    if now is None:
        now = datetime.now().astimezone()
    if deadline.tzinfo is None and now.tzinfo is not None:
        deadline = deadline.replace(tzinfo=now.tzinfo)
    elif now.tzinfo is None and deadline.tzinfo is not None:
        now = now.replace(tzinfo=deadline.tzinfo)
    return (deadline - now).total_seconds() / 3600


def _fmt_hours(hours: float) -> str:
    hours = abs(hours)
    if hours < 1:
        return f"{max(1, round(hours * 60))} min"
    if hours < 48:
        return f"{hours:.0f}h"
    return f"{hours / 24:.0f} days"


def _window(start_hour, end_hour) -> tuple[int, int]:
    """Validate the daily study window and return it as whole hours."""
    try:
        start, end = int(start_hour), int(end_hour)
    except (TypeError, ValueError):
        raise ValueError("study hours must be whole numbers") from None
    if not 0 <= start <= 23:
        raise ValueError("the study day must start between 00:00 and 23:00")
    if not 1 <= end <= 24:
        raise ValueError("the study day must end between 01:00 and 24:00")
    if end <= start:
        raise ValueError("the study day must end after it starts")
    return start, end


def study_hours_between(start, end, *, start_hour: int = DEFAULT_STUDY_START,
                        end_hour: int = DEFAULT_STUDY_END) -> float:
    """Hours inside the daily study window between two datetimes.

    Time outside the window does not count, so "tomorrow 08:00" is one usable
    hour away at 23:00 tonight rather than nine clock hours. A negative result
    means the deadline has passed; it is left signed so callers can tell.
    """
    start, end = _datetime(start), _datetime(end)
    if start is None or end is None:
        return 0.0
    start_hour, end_hour = _window(start_hour, end_hour)
    if start.tzinfo is None and end.tzinfo is not None:
        start = start.replace(tzinfo=end.tzinfo)
    elif end.tzinfo is None and start.tzinfo is not None:
        end = end.replace(tzinfo=start.tzinfo)
    total = 0.0
    day, limit = start.date(), 0
    last = end.date()
    while day <= last and limit < 400:      # more than a year is not a plan
        opens = datetime.combine(day, time(start_hour), tzinfo=start.tzinfo)
        closes = (datetime.combine(day, time(end_hour), tzinfo=start.tzinfo)
                  if end_hour < 24
                  else datetime.combine(day + timedelta(days=1), time(0, 0),
                                        tzinfo=start.tzinfo))
        low, high = max(opens, start), min(closes, end)
        total += (high - low).total_seconds() / 3600.0
        day += timedelta(days=1)
        limit += 1
    return total


def study_hours_until(deadline, now, *, start_hour: int = DEFAULT_STUDY_START,
                      end_hour: int = DEFAULT_STUDY_END) -> float | None:
    """Usable study hours from ``now`` to ``deadline``; ``None`` without one."""
    deadline = _datetime(deadline)
    if deadline is None:
        return None
    now = _datetime(now) if now is not None else datetime.now().astimezone()
    return study_hours_between(now, deadline, start_hour=start_hour, end_hour=end_hour)


def score_breakdown(task, *, now=None, energy: int = 3,
                    study_start: int = DEFAULT_STUDY_START,
                    study_end: int = DEFAULT_STUDY_END) -> dict:
    """Return ``{"score", "urgency", "reasons", "at_risk", ...}`` for a task.

    Urgency is based on *slack* (usable study time until the deadline minus the
    work still needed), not on the raw deadline: a 4-hour task due in 5 hours is
    far more urgent than a 20-minute task due in 5 hours. Only hours inside the
    ``study_start``-``study_end`` window count, so a deadline in the middle of
    the night is not credited with time you cannot use.
    Energy is an integer from 1 (very low) through 5 (high).
    """
    start_hour, end_hour = _window(study_start, study_end)
    if not 1 <= energy <= 5:
        raise ValueError("energy must be from 1 to 5")
    if not is_active(task):
        return {"score": float("-inf"), "urgency": 0.0, "reasons": [], "at_risk": False,
                "hours_left": None, "study_hours_left": None, "slack_hours": None}
    now = _datetime(now) if now is not None else datetime.now().astimezone()
    duration = task_minutes(task)
    load = task_load(task)
    deadline = _get(task, "deadline")
    hours = hours_until(deadline, now)
    study_hours = study_hours_until(deadline, now, start_hour=start_hour, end_hour=end_hour)
    slack = None if study_hours is None else study_hours - duration / 60.0
    reasons: list[str] = []
    at_risk = False

    if hours is None:
        urgency = 0.0
        reasons.append("no deadline")
    elif hours < 0:
        urgency = 125.0 + min(24.0, abs(hours) / 24.0)
        at_risk = True
        reasons.append(f"overdue by {_fmt_hours(hours)}")
    elif slack < 0:
        urgency = 113.0 + min(8.0, -slack)
        at_risk = True
        reasons.append(f"tight: needs {duration} min but only {_fmt_hours(hours)} left")
    elif slack <= 24:
        urgency = 100.0 + (24.0 - slack) / 24.0 * 12.0
        at_risk = slack <= 6
        reasons.append(f"due in {_fmt_hours(hours)}")
    elif slack <= 72:
        urgency = 70.0 + (72.0 - slack) / 48.0 * 30.0
        reasons.append(f"due in {_fmt_hours(hours)}")
    elif slack <= 168:
        urgency = 35.0 + (168.0 - slack) / 96.0 * 35.0
        reasons.append(f"due in {_fmt_hours(hours)}")
    else:
        urgency = max(0.0, 35.0 - (slack - 168.0) / 168.0 * 10.0)
        reasons.append(f"due in {_fmt_hours(hours)}")

    load_points = {"high": 16.0, "medium": 11.0, "low": 6.0}.get(load, 6.0)
    duration_points = min(duration, 240) / 60.0 * 2.0

    adjust = 0.0
    if str(_get(task, "status", "pending")).casefold() == "in_progress":
        adjust += 8.0
        reasons.append("already started, finish it")
    if load == "high":
        if energy == 1:
            adjust -= 12.0
            reasons.append("heavy task, but your energy is very low")
        elif energy == 2:
            adjust -= 7.0
            reasons.append("heavy task, but your energy is low")
        elif energy >= 4:
            adjust += 3.0
            reasons.append("heavy task suits your high energy")
    elif load == "medium":
        if energy == 1:
            adjust -= 5.0
            reasons.append("moderate task may feel harder at very low energy")
        elif energy == 2:
            adjust -= 2.0
            reasons.append("moderate task may take more effort at low energy")
        elif energy >= 4:
            adjust += 1.0
            reasons.append("moderate task fits your available energy")
    elif energy <= 2:
        adjust += 4.0
        reasons.append("light task suits your low energy")

    score = round(urgency + load_points + duration_points + adjust, 3)
    return {"score": score, "urgency": round(urgency, 3), "reasons": reasons,
            "at_risk": at_risk, "hours_left": hours, "study_hours_left": study_hours,
            "slack_hours": slack}


def priority_score(task, *, now=None, energy: int = 3,
                   study_start: int = DEFAULT_STUDY_START,
                   study_end: int = DEFAULT_STUDY_END) -> float:
    """Total priority score; ``-inf`` for finished or cancelled tasks."""
    return score_breakdown(task, now=now, energy=energy,
                           study_start=study_start, study_end=study_end)["score"]


def ordering_key(task, *, now=None, energy: int = 3,
                 study_start: int = DEFAULT_STUDY_START,
                 study_end: int = DEFAULT_STUDY_END):
    """Sort key shared by the daily scheduler and the week planner.

    A pinned task always goes first: the student asked for it in so many words.
    Inside the urgent window the task with the least slack (usable hours left
    minus work left) is ordered next, so the duration bonus can never let a
    longer task further out jump ahead of a nearer deadline. Outside the window
    the total score decides, with a stable identifier as the final tie-break.
    """
    info = score_breakdown(task, now=now, energy=energy,
                           study_start=study_start, study_end=study_end)
    identifier = str(_get(task, "id", _get(task, "title", "")))
    rank = 0 if is_pinned(task) else 1
    hours = info["hours_left"]
    if hours is not None and hours <= URGENT_HOURS:
        slack = info["slack_hours"]
        return (rank, 0, slack if slack is not None else float("inf"),
                -info["score"], identifier)
    return (rank, 1, -info["score"], identifier)


def explain_priority(task, *, now=None, energy: int = 3,
                     study_start: int = DEFAULT_STUDY_START,
                     study_end: int = DEFAULT_STUDY_END) -> str:
    """One short sentence on why a task ranks where it does."""
    reasons = score_breakdown(task, now=now, energy=energy, study_start=study_start,
                              study_end=study_end)["reasons"]
    text = "; ".join(reasons)
    return text[:1].upper() + text[1:] if text else ""


def behavioral_insights(sessions, *, min_sessions=4) -> dict:
    """Return personal study recommendations separately from numeric scoring."""
    return analyze_patterns(sessions, min_sessions=min_sessions)
