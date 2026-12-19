"""Validated CRUD interface for academic tasks; scheduling stays elsewhere."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Mapping

from database import DEFAULT_DB_PATH, connection, initialize_database
from task_model import Task

_FIELDS = {"title", "description", "deadline", "estimated_minutes", "load_level",
           "status", "scheduled_date", "pinned", "repeat_rule", "repeat_until",
           "series_id"}
_STATUSES = {"pending", "in_progress", "completed", "cancelled"}


def _timestamp(value, name, *, date_only=False):
    if value is None or value == "":
        return None
    if isinstance(value, (datetime, date)):
        if date_only and isinstance(value, datetime):
            return value.date().isoformat()
        return value.isoformat()
    text = str(value)
    try:
        date.fromisoformat(text) if date_only else datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO {'date' if date_only else 'datetime'}") from exc
    return text


def _validate(data: Mapping[str, Any], *, creating=False) -> dict:
    unknown = set(data) - _FIELDS
    if unknown:
        raise ValueError(f"unsupported task field(s): {', '.join(sorted(unknown))}")
    result = dict(data)
    if creating and not str(result.get("title", "")).strip():
        raise ValueError("title is required")
    if "title" in result:
        result["title"] = str(result["title"]).strip()
        if not result["title"]:
            raise ValueError("title cannot be blank")
    if "description" in result:
        result["description"] = str(result["description"] or "")
    if "estimated_minutes" in result:
        duration = result["estimated_minutes"]
        if isinstance(duration, bool) or not isinstance(duration, int) or duration < 0:
            raise ValueError("estimated_minutes must be a non-negative integer")
    if "load_level" in result:
        result["load_level"] = str(result["load_level"]).casefold()
        if result["load_level"] not in {"high", "medium", "low"}:
            raise ValueError("load_level must be 'high', 'medium', or 'low'")
    if "status" in result:
        result["status"] = str(result["status"]).casefold()
        if result["status"] not in _STATUSES:
            raise ValueError(f"status must be one of {', '.join(sorted(_STATUSES))}")
    if "deadline" in result:
        result["deadline"] = _timestamp(result["deadline"], "deadline")
    if "scheduled_date" in result:
        result["scheduled_date"] = _timestamp(result["scheduled_date"], "scheduled_date", date_only=True)
    if "pinned" in result:
        value = result["pinned"]
        if value not in (True, False, 0, 1):
            raise ValueError("pinned must be a boolean")
        result["pinned"] = int(bool(value))
    if "repeat_rule" in result:
        from recurrence import normalise
        result["repeat_rule"] = normalise(result["repeat_rule"])
    if "repeat_until" in result:
        result["repeat_until"] = _timestamp(result["repeat_until"], "repeat_until")
    if "series_id" in result:
        value = result["series_id"]
        if value in (None, ""):
            result["series_id"] = None
        else:
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError("series_id must be a positive integer")
            result["series_id"] = int(value)
    return result


def _task(row) -> Task | None:
    keys = row.keys()
    return Task(title=row["title"], deadline=row["deadline"],
                estimated_minutes=row["estimated_minutes"], description=row["description"],
                load_level=row["load_level"], status=row["status"], id=row["id"],
                scheduled_date=row["scheduled_date"], pinned=row["pinned"],
                repeat_rule=row["repeat_rule"] if "repeat_rule" in keys else None,
                repeat_until=row["repeat_until"] if "repeat_until" in keys else None,
                series_id=row["series_id"] if "series_id" in keys else None)


class TaskRepository:
    """Task CRUD repository. Each operation uses its own short-lived connection."""
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = str(db_path)
        # initialize_database applies schema.sql, which owns the tasks and
        # study_sessions definitions; no DDL is issued from this layer.
        initialize_database(self.db_path)

    def create_task(self, *, title: str, deadline: str | None = None, estimated_minutes: int,
                    description: str = "", load_level: str = "high",
                    status: str = "pending", scheduled_date=None, pinned: int = 0,
                    repeat_rule=None, repeat_until=None, series_id=None) -> Task:
        data = _validate({"title": title, "description": description,
                          "deadline": deadline, "estimated_minutes": estimated_minutes,
                          "load_level": load_level, "status": status,
                          "scheduled_date": scheduled_date, "pinned": pinned,
                          "repeat_rule": repeat_rule, "repeat_until": repeat_until,
                          "series_id": series_id}, creating=True)
        columns = list(data)
        marks = ", ".join("?" for _ in columns)
        with connection(self.db_path) as conn:
            cur = conn.execute(f"INSERT INTO tasks ({', '.join(columns)}) VALUES ({marks})",
                                [data[c] for c in columns])
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
            return _task(row)

    def get_task(self, task_id: int) -> Task | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return _task(row) if row else None

    def list_tasks(self, *, status: str | None = None, include_completed: bool = True) -> list[Task]:
        clauses, params = [], []
        if status is not None:
            validated = _validate({"status": status})["status"]
            clauses.append("status = ?")
            params.append(validated)
        elif not include_completed:
            clauses.append("status NOT IN ('completed', 'cancelled')")
        query = "SELECT * FROM tasks" + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY id"
        with connection(self.db_path) as conn:
            return [_task(row) for row in conn.execute(query, params).fetchall()]

    def update_task(self, task_id: int, **changes) -> Task | None:
        data = _validate(changes)
        if not data:
            return self.get_task(task_id)
        # created_at is written by SQLite as UTC with a trailing Z; keep
        # updated_at in the same shape so stored rows never mix time zones.
        data["updated_at"] = (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
                              + "Z")
        assignments = ", ".join(f"{field} = ?" for field in data)
        with connection(self.db_path) as conn:
            cur = conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?",
                               [*data.values(), task_id])
            if not cur.rowcount:
                return None
            return _task(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())

    def delete_task(self, task_id: int) -> bool:
        with connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    def record_study_session(self, *, task_id=None, energy=None, load_level=None,
                             planned_minutes=None, actual_minutes=None, completed=None,
                             perceived_difficulty=None, interrupted=None, started_at=None):
        """Persist one locally observed study session; optional fields may be omitted."""
        if energy is not None and (isinstance(energy, bool) or not isinstance(energy, int)
                                   or not 1 <= energy <= 5):
            raise ValueError("energy must be an integer from 1 to 5")
        if load_level is not None and str(load_level).casefold() not in {"high", "medium", "low"}:
            raise ValueError("load_level must be high, medium, or low")
        for name, value in (("planned_minutes", planned_minutes), ("actual_minutes", actual_minutes)):
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise ValueError(f"{name} must be a non-negative integer")
        if task_id is not None and (isinstance(task_id, bool) or not isinstance(task_id, int) or task_id < 1):
            raise ValueError("task_id must be a positive integer")
        if perceived_difficulty is not None and (
                isinstance(perceived_difficulty, bool) or not isinstance(perceived_difficulty, int)
                or not 1 <= perceived_difficulty <= 5):
            raise ValueError("perceived_difficulty must be an integer from 1 to 5")
        for name, value in (("completed", completed), ("interrupted", interrupted)):
            if value is not None and value not in (True, False, 0, 1):
                raise ValueError(f"{name} must be a boolean")
        if started_at is not None:
            started_at = _timestamp(started_at, "started_at")
        values = (task_id, energy, str(load_level).casefold() if load_level else None,
                  planned_minutes, actual_minutes, None if completed is None else int(completed),
                  perceived_difficulty, None if interrupted is None else int(interrupted), started_at)
        with connection(self.db_path) as conn:
            cur = conn.execute("""INSERT INTO study_sessions
                (task_id,energy,load_level,planned_minutes,actual_minutes,completed,
                 perceived_difficulty,interrupted,started_at) VALUES (?,?,?,?,?,?,?,?,?)""", values)
            return cur.lastrowid

    def list_study_sessions(self, *, limit=500):
        """Return recent session evidence as dictionaries for local analysis."""
        with connection(self.db_path) as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM study_sessions ORDER BY started_at DESC, id DESC LIMIT ?",
                (max(1, int(limit)),)).fetchall()]

    def study_recommendations(self, *, min_sessions=4):
        from priority_engine import behavioral_insights
        return behavioral_insights(self.list_study_sessions(), min_sessions=min_sessions)

