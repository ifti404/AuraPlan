"""A gentle first run: two example tasks instead of four empty screens."""
from __future__ import annotations

from datetime import datetime, time, timedelta

def _at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute)).astimezone()


def sample_tasks(now=None) -> list[dict]:
    """Two tasks that show the planner working without inventing homework."""
    current = now or datetime.now().astimezone()
    today = current.date()
    hour = current.hour + 1
    if hour > 23:
        first_day = today + timedelta(days=1)
        first_hour = 10
    else:
        first_day = today
        first_hour = max(hour, 10)
    return [
        {"title": "Read the AuraPlan guide",
         "description": "Ten minutes: add a real task, start a focus session, "
                        "then try “what's next?” in Assistant.",
         "deadline": _at(first_day, first_hour).isoformat(),
         "estimated_minutes": 10, "load_level": "low"},
        {"title": "Plan this week",
         "description": "Add your real deadlines. AuraPlan will keep the week balanced.",
         "deadline": _at(today + timedelta(days=1), 18).isoformat(),
         "estimated_minutes": 20, "load_level": "medium"},
    ]


def needs_seed(repository) -> bool:
    """True for a workspace that has never held a task."""
    try:
        return not repository.list_tasks()
    except Exception:
        return False


def seed(repository, *, now=None) -> int:
    """Create the sample tasks; returns how many were added."""
    if not needs_seed(repository):
        return 0
    created = 0
    for values in sample_tasks(now):
        try:
            repository.create_task(**values)
            created += 1
        except (ValueError, TypeError):
            continue
    return created
