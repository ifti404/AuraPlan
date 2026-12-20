"""Multi-day planning: spread work across days so deadlines are met.

``generate_schedule`` answers "what should I do now?". ``plan_week`` answers
"will everything get done in time, and when should I do each part?" It splits
long tasks into sessions, never schedules work after a task's deadline day,
and reports tasks that cannot fit as ``at_risk`` with how many minutes short.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any, Mapping, Sequence

from priority_engine import (DEFAULT_STUDY_END, DEFAULT_STUDY_START, _datetime,
                             explain_priority, is_active, ordering_key, task_load,
                             task_minutes)

DEFAULT_MAX_SESSION = 90   # minutes; the longest single sitting taken per pass
MIN_SESSION = 20           # shortest sitting worth taking while another task can use the day


def _get(task: Mapping[str, Any] | Any, key: str, default=None):
    return task.get(key, default) if isinstance(task, Mapping) else getattr(task, key, default)


def _per_day(value, index, default):
    if value is None:
        return default
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return value[index] if index < len(value) else value[-1] if value else default
    return value


def _deadline_date(task, tz):
    dt = _datetime(_get(task, "deadline"))
    if dt is None:
        return None
    if dt.tzinfo is not None and tz is not None:
        dt = dt.astimezone(tz)
    return dt.date()


def plan_week(tasks, *, daily_minutes=180, days: int = 7, energy=3, now=None,
              max_session: int = DEFAULT_MAX_SESSION,
              min_session: int = MIN_SESSION,
              study_start: int = DEFAULT_STUDY_START,
              study_end: int = DEFAULT_STUDY_END) -> dict:
    """Plan ``days`` days starting today.

    ``max_session`` caps a single sitting; a long task is split into as many
    sittings as it needs, even on the same day. A day is only left with unused
    time when every remaining task is finished.

    ``daily_minutes`` and ``energy`` may be a single value or a list with one
    entry per day (the last entry repeats). Returns::

        {"days": [{"date", "energy", "available_minutes", "used_minutes",
                   "blocks": [{"id", "title", "minutes", "part", "parts",
                               "load_level", "deadline", "reason"}]}],
         "at_risk": [{"id", "title", "deadline", "short_minutes", "reason"}],
         "late": [...]}   # work that has to happen after its deadline
    """
    if days < 1:
        raise ValueError("days must be at least 1")
    if max_session < 1:
        raise ValueError("max_session must be positive")
    if min_session < 1:
        raise ValueError("min_session must be positive")
    now = _datetime(now) if now is not None else datetime.now().astimezone()
    tz = now.tzinfo
    active = [t for t in tasks if is_active(t)]
    # Indexes, not id(), key the working state so each task is tracked by its
    # position in ``active`` for the whole plan.
    remaining = [task_minutes(task) for task in active]
    parts_done = [0 for _ in active]
    deadline_day = [_deadline_date(task, tz) for task in active]
    plan_days = []

    for d in range(days):
        day = (now + timedelta(days=d)).date()
        day_energy = int(_per_day(energy, d, 3))
        budget = max(0, int(_per_day(daily_minutes, d, 180)))
        stamp = now if d == 0 else datetime.combine(day, time(8, 0), tzinfo=tz)
        entry = {"date": day.isoformat(), "energy": day_energy,
                 "available_minutes": budget, "used_minutes": 0, "blocks": []}
        left = budget
        candidates = [index for index, task in enumerate(active)
                      if remaining[index] > 0
                      and (deadline_day[index] is None or deadline_day[index] >= day
                           or deadline_day[index] < now.date())]
        # Same ordering rule as the daily scheduler: inside 48 hours the task
        # with the least slack wins, so a longer later deadline cannot jump the
        # queue. Ranking by score alone inverted those bands.
        ranked = sorted(candidates,
                        key=lambda index: ordering_key(active[index], now=stamp,
                                                       energy=day_energy,
                                                       study_start=study_start,
                                                       study_end=study_end))
        progress = True
        while left > 0 and progress:      # extra passes let urgent work fill the day
            progress = False
            for index in ranked:
                if left <= 0:
                    break
                if remaining[index] <= 0:
                    continue
                chunk = min(remaining[index], left, max_session)
                if chunk <= 0:
                    continue
                # Prefer a full sitting. Only skip a sliver when a different
                # task can still take a proper block today, so a long task is
                # never dropped just because the day is nearly full.
                if chunk < remaining[index] and chunk < min_session:
                    others_can_use_time = any(
                        remaining[other] > 0 and (
                            remaining[other] <= left
                            or min(remaining[other], left, max_session) >= min_session)
                        for other in ranked if other != index
                    )
                    if others_can_use_time:
                        continue
                remaining[index] -= chunk
                left -= chunk
                progress = True
                parts_done[index] += 1
                task = active[index]
                entry["blocks"].append({
                    "id": _get(task, "id"), "title": _get(task, "title", ""),
                    "minutes": chunk, "part": parts_done[index], "parts": 0,
                    "_index": index,
                    "load_level": task_load(task), "deadline": _get(task, "deadline"),
                    "reason": explain_priority(task, now=stamp, energy=day_energy,
                                               study_start=study_start,
                                               study_end=study_end),
                })
        entry["used_minutes"] = budget - left
        plan_days.append(entry)

    for entry in plan_days:
        for block in entry["blocks"]:
            block["parts"] = parts_done[block.pop("_index")]

    at_risk, late = [], []
    for index, task in enumerate(active):
        short = remaining[index]
        if short <= 0:
            continue
        dd = deadline_day[index]
        info = {"id": _get(task, "id"), "title": _get(task, "title", ""),
                "deadline": _get(task, "deadline"), "short_minutes": short}
        if dd is not None and dd < now.date():
            info["reason"] = "already overdue and doesn't fit the plan"
            late.append(info)
        elif dd is not None and dd < now.date() + timedelta(days=days):
            info["reason"] = f"{short} min won't fit before its deadline"
            at_risk.append(info)
    return {"days": plan_days, "at_risk": at_risk, "late": late}
