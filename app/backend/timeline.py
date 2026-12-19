"""Turn a study plan into clock times for the day.

The scheduler answers "what, in what order, for how long". A student still needs
"14:05–14:50, Physics". This module places the planned blocks on the clock, with
a short break between them, and reports when the day actually ends.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any, Mapping, Sequence

DEFAULT_START = "09:00"
DEFAULT_BREAK = 10       # minutes between blocks
ROUND_MINUTES = 5        # blocks start on a tidy clock time


def _clock(moment: datetime) -> str:
    return moment.strftime("%H:%M")


def _parse_start(value) -> time:
    if isinstance(value, time):
        return value
    if isinstance(value, datetime):
        return value.time()
    text = str(value or DEFAULT_START).strip().replace(".", ":")
    try:
        return datetime.strptime(text, "%H:%M").time()
    except ValueError:
        return time(9, 0)


def _next_slot(moment: datetime, step: int = ROUND_MINUTES) -> datetime:
    """The same moment, moved forward to the next ``step``-minute mark."""
    remainder = moment.minute % step
    if remainder or moment.second or moment.microsecond:
        moment += timedelta(minutes=(step - remainder) % step)
        moment = moment.replace(second=0, microsecond=0)
    return moment


def build_day(scheduled: Sequence[Mapping[str, Any]], *, start=DEFAULT_START,
              break_minutes: int = DEFAULT_BREAK, now=None) -> dict:
    """Place ``scheduled`` blocks on the clock.

    ``scheduled`` is ``generate_schedule()["scheduled"]``: each item carries
    ``scheduled_minutes``. The first block never starts in the past when the
    plan is for today, and blocks are spaced by ``break_minutes``.

    Returns ``{"blocks": [...]}``. Each block adds ``start``/``end`` clock
    strings, ``start_iso``/``end_iso``, ``starts_at``/``ends_at`` datetimes and
    keeps the original keys.
    """
    moment = now or datetime.now().astimezone()
    tz = moment.tzinfo
    if break_minutes < 0:
        raise ValueError("break_minutes cannot be negative")
    day_start = datetime.combine(moment.date(), _parse_start(start), tzinfo=tz)
    cursor = max(_next_slot(moment), day_start)
    blocks = []
    for index, item in enumerate(scheduled or ()):
        minutes = int(item.get("scheduled_minutes") or 0)
        if minutes <= 0:
            continue
        if index:
            cursor += timedelta(minutes=max(0, int(break_minutes)))
        finish = cursor + timedelta(minutes=minutes)
        block = dict(item)
        block.update({
            "minutes": minutes,
            "start": _clock(cursor), "end": _clock(finish),
            "start_iso": cursor.isoformat(), "end_iso": finish.isoformat(),
            "starts_at": cursor, "ends_at": finish,
        })
        blocks.append(block)
        cursor = finish
    return {"blocks": blocks}


def minutes_until(moment, *, now=None) -> int | None:
    """Whole minutes from ``now`` to ``moment``; negative when in the past."""
    if moment is None:
        return None
    current = now or datetime.now().astimezone()
    try:
        target = moment if isinstance(moment, datetime) else datetime.fromisoformat(
            str(moment).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if target.tzinfo is None and current.tzinfo is not None:
        target = target.replace(tzinfo=current.tzinfo)
    return int((target - current).total_seconds() // 60)
