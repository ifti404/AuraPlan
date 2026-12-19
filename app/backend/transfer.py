"""Move tasks in and out of AuraPlan as plain files.

Export is a readable JSON document (or a spreadsheet-friendly CSV); import
validates every row through the repository, so a hand-edited file cannot store
a broken task. Both formats round-trip the fields the interface uses.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

EXPORT_FIELDS = ("id", "title", "description", "deadline", "estimated_minutes",
                 "load_level", "status", "scheduled_date", "pinned",
                 "repeat_rule", "repeat_until", "series_id")
CREATE_FIELDS = ("title", "description", "deadline", "estimated_minutes",
                 "load_level", "status", "scheduled_date", "pinned",
                 "repeat_rule", "repeat_until", "series_id")
CSV_FIELDS = ("title", "description", "deadline", "estimated_minutes",
              "load_level", "status", "pinned", "repeat_rule")
FORMAT = "auraplan.tasks"
VERSION = 1


def task_dict(task) -> dict:
    row = {name: getattr(task, name, None) for name in EXPORT_FIELDS}
    if row.get("description") is None:
        row["description"] = ""
    return row


def export_json(repository, path, *, now=None) -> int:
    """Write every task to ``path``; returns how many were written."""
    tasks = repository.list_tasks()
    payload = {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": (now or datetime.now().astimezone()).isoformat(),
        "tasks": [task_dict(task) for task in tasks],
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return len(tasks)


def export_csv(repository, path) -> int:
    tasks = repository.list_tasks()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for task in tasks:
            row = task_dict(task)
            row["pinned"] = "yes" if row.get("pinned") else "no"
            writer.writerow({key: row.get(key) for key in CSV_FIELDS})
    return len(tasks)


def _existing_keys(repository) -> set[tuple[str, str]]:
    return {(str(task.title).casefold(), str(task.deadline or ""))
            for task in repository.list_tasks()}


def _clean(row) -> dict:
    data = {}
    for key in CREATE_FIELDS:
        value = row.get(key)
        if key in ("pinned", "estimated_minutes") and isinstance(value, str):
            text = value.strip().casefold()
            if key == "pinned":
                value = text in {"1", "yes", "true", "y"}
            else:
                try:
                    value = int(float(text or 0))
                except ValueError:
                    value = 0
        if key == "pinned" and value in (None, ""):
            value = 0
        if key == "estimated_minutes" and value in (None, ""):
            value = 30
        if key == "load_level" and not value:
            value = "medium"
        if key == "status" and not value:
            value = "pending"
        if key == "repeat_rule" and value in ("", None):
            continue
        if key == "series_id" and value in ("", None):
            continue
        if key in ("deadline", "scheduled_date", "repeat_until") and not value:
            continue
        data[key] = value
    return data


def _import_rows(repository, rows) -> dict:
    created = skipped = invalid = 0
    existing = _existing_keys(repository)
    for row in rows:
        if not isinstance(row, dict) or not str(row.get("title") or "").strip():
            invalid += 1
            continue
        data = _clean(row)
        key = (data["title"].strip().casefold(), str(data.get("deadline") or ""))
        if key in existing:
            skipped += 1
            continue
        try:
            repository.create_task(**data)
        except (ValueError, TypeError):
            invalid += 1
            continue
        existing.add(key)
        created += 1
    return {"created": created, "skipped": skipped, "invalid": invalid}


def import_json(repository, path) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    payload = json.loads(text)
    rows = payload.get("tasks") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("this file does not contain an AuraPlan task list")
    return _import_rows(repository, rows)


def import_csv(repository, path) -> dict:
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError("the CSV file has no rows")
    return _import_rows(repository, rows)
