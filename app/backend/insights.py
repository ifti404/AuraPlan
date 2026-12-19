"""Local daily numbers used by the dashboard and the assistant."""
from __future__ import annotations

from datetime import datetime, timedelta


def _moment(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _local(value, reference):
    moment = _moment(value)
    if moment is None:
        return None
    if moment.tzinfo is None and reference.tzinfo is not None:
        moment = moment.replace(tzinfo=reference.tzinfo)
    return moment


def minutes_on(sessions, day, *, now=None) -> int:
    """Minutes actually studied on a calendar day."""
    reference = _local(now, datetime.now().astimezone()) or datetime.now().astimezone()
    target = day
    total = 0
    for row in sessions:
        moment = _local(row.get("started_at"), reference) or _local(row.get("created_at"), reference)
        if moment is None or moment.date() != target:
            continue
        minutes = row.get("actual_minutes")
        try:
            total += max(0, int(minutes or 0))
        except (TypeError, ValueError):
            continue
    return total


def minutes_today(sessions, *, today=None) -> int:
    reference = _local(today, datetime.now().astimezone()) or datetime.now().astimezone()
    return minutes_on(sessions, reference.date(), now=reference)


def streak(sessions, *, today=None) -> int:
    """Consecutive days with at least one recorded session, ending today."""
    reference = _local(today, datetime.now().astimezone()) or datetime.now().astimezone()
    days = set()
    for row in sessions:
        moment = _local(row.get("started_at"), reference) or _local(row.get("created_at"), reference)
        if moment is not None:
            days.add(moment.date())
    if not days:
        return 0
    cursor = reference.date()
    if cursor not in days:
        cursor -= timedelta(days=1)
        if cursor not in days:
            return 0
    count = 0
    while cursor in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


def best_hours(sessions, *, limit: int = 3) -> list[dict]:
    """The clock hours with the most recorded minutes, busiest first."""
    reference = datetime.now().astimezone()
    totals: dict[int, int] = {}
    for row in sessions:
        moment = _local(row.get("started_at"), reference) or _local(row.get("created_at"), reference)
        if moment is None:
            continue
        try:
            minutes = max(0, int(row.get("actual_minutes") or 0))
        except (TypeError, ValueError):
            continue
        if not minutes:
            continue
        totals[moment.hour] = totals.get(moment.hour, 0) + minutes
    ranked = sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))
    return [{"hour": hour, "minutes": minutes} for hour, minutes in ranked[:max(1, limit)]]


def average_session(sessions) -> int:
    """Mean length of a recorded sitting, in minutes."""
    lengths = []
    for row in sessions:
        try:
            minutes = int(row.get("actual_minutes") or 0)
        except (TypeError, ValueError):
            continue
        if minutes > 0:
            lengths.append(minutes)
    return round(sum(lengths) / len(lengths)) if lengths else 0


def week_overview(sessions, tasks, *, today=None, days=7) -> dict:
    """Numbers for the review screen: minutes, sittings, what got done.

    ``planned_minutes`` comes from the tasks added in the window, which is the
    closest honest measure of intent the app stores.
    """
    reference = _local(today, datetime.now().astimezone()) or datetime.now().astimezone()
    start = reference.date() - timedelta(days=days - 1)
    per_day = week_minutes(sessions, today=reference, days=days)
    total = sum(per_day)
    sittings = 0
    for row in sessions:
        moment = _local(row.get("started_at"), reference) or _local(row.get("created_at"), reference)
        if moment is not None and moment.date() >= start:
            sittings += 1
    planned = 0
    finished_tasks = 0
    for task in tasks:
        deadline = _local(getattr(task, "deadline", None), reference)
        if deadline is not None and deadline.date() < start:
            continue
        planned += int(getattr(task, "estimated_minutes", 0) or 0)
        if str(getattr(task, "status", "")).casefold() == "completed":
            finished_tasks += 1
    return {
        "minutes": total,
        "per_day": per_day,
        "sittings": sittings,
        "average_minutes": average_session(sessions),
        "planned_minutes": planned,
        "finished_tasks": finished_tasks,
        "active_days": sum(1 for value in per_day if value > 0),
        "best_hours": best_hours(sessions),
    }


def week_minutes(sessions, *, today=None, days=7) -> list[int]:
    """Minutes per day for the last ``days`` days, oldest first."""
    reference = _local(today, datetime.now().astimezone()) or datetime.now().astimezone()
    start = reference.date() - timedelta(days=days - 1)
    return [minutes_on(sessions, start + timedelta(days=offset), now=reference)
            for offset in range(days)]
