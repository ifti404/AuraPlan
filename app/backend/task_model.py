"""Shared task data model used by storage and scheduling modules."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Task:
    title: str
    deadline: str
    estimated_minutes: int
    description: str = ""
    load_level: str = "high"
    status: str = "pending"
    id: Optional[int] = None
    scheduled_date: Optional[str] = None
    # 1 when the student pinned the task to the top of the plan; 0 or None
    # otherwise. Stored as an integer so SQLite's CHECK can validate it.
    pinned: int = 0
    # A repeating task is a template: ``repeat_rule`` says how often, and the
    # copies it spawns point back at it through ``series_id``.
    repeat_rule: Optional[str] = None
    repeat_until: Optional[str] = None
    series_id: Optional[int] = None
