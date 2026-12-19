"""Remember a running focus session across restarts.

The timer belongs to the window, so without this a crash or a closed laptop
loses the sitting. The state lives in ``ui.json``: one small object, written
only when the session starts, pauses, resumes or ends.
"""
from __future__ import annotations

from datetime import datetime

import preferences

KEY = "focus_session"
MAX_AGE_HOURS = 6


def _moment(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def save(state: dict | None) -> None:
    """Persist ``state``; ``None`` removes it."""
    if state is None:
        preferences.set_value(KEY, None)
        return
    started = state.get("started")
    session_started = state.get("session_started", started)
    clean = {
        "task_id": state.get("task_id"),
        "profile": state.get("profile"),
        "started": started.isoformat() if isinstance(started, datetime) else started,
        "session_started": (session_started.isoformat()
                            if isinstance(session_started, datetime) else session_started),
        "elapsed_seconds": int(state.get("elapsed_seconds") or 0),
        "planned_minutes": int(state.get("planned_minutes") or 0),
        "paused": bool(state.get("paused")),
    }
    preferences.set_value(KEY, clean)


def load() -> dict | None:
    raw = preferences.get(KEY)
    if not isinstance(raw, dict):
        return None
    started = _moment(raw.get("started"))
    if started is None:
        return None
    session_started = _moment(raw.get("session_started")) or started
    return {
        "task_id": raw.get("task_id"),
        "profile": raw.get("profile"),
        "started": started,
        "session_started": session_started,
        "elapsed_seconds": max(0, int(raw.get("elapsed_seconds") or 0)),
        "planned_minutes": max(1, int(raw.get("planned_minutes") or 1)),
        "paused": bool(raw.get("paused")),
    }


def clear() -> None:
    save(None)


def resumable(state, *, now=None, max_age_hours: float = MAX_AGE_HOURS) -> bool:
    """A session is worth resuming only if it started recently, today."""
    if not isinstance(state, dict):
        return False
    started = _moment(state.get("session_started")) or _moment(state.get("started"))
    if started is None:
        return False
    current = now or datetime.now().astimezone()
    if started.tzinfo is None and current.tzinfo is not None:
        started = started.replace(tzinfo=current.tzinfo)
    if started.date() != current.date():
        return False
    age = (current - started).total_seconds() / 3600
    return 0 <= age <= max(0.1, float(max_age_hours))
