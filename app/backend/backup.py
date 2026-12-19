"""Daily local backups of the task database.

One copy per day is taken at startup with SQLite's own backup API, so a copy is
never torn while a write is in flight. Old copies are pruned to ``keep``.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

from diagnostics import get_logger

logger = get_logger("backup")

DEFAULT_KEEP = 7


def folder_for(db_path, folder=None) -> Path:
    target = Path(folder) if folder is not None else Path(db_path).parent / "backups"
    return target


def name_for(day: date) -> str:
    return f"auraplan-{day.isoformat()}.sqlite3"


def list_backups(db_path, *, folder=None) -> list[Path]:
    directory = folder_for(db_path, folder)
    if not directory.is_dir():
        return []
    return sorted(directory.glob("auraplan-*.sqlite3"))


def _prune(db_path, *, keep, folder=None) -> None:
    for old in list_backups(db_path, folder=folder)[:-max(1, int(keep))]:
        try:
            old.unlink()
        except OSError:
            logger.warning("could not remove old backup %s", old)


def backup(db_path, *, keep: int = DEFAULT_KEEP, folder=None, now=None,
           force: bool = False) -> Path | None:
    """Copy the database once per day; returns the copy, or ``None`` if fresh.

    ``force`` overwrites the same day's copy, which is what the "Back up now"
    action uses.
    """
    source = Path(db_path)
    if not source.is_file() or source.stat().st_size == 0:
        return None
    current = now or datetime.now()
    directory = folder_for(source, folder)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name_for(current.date())
    if target.exists() and not force:
        return None
    temporary = target.with_suffix(".tmp")
    source_conn = sqlite3.connect(str(source), timeout=10)
    try:
        destination = sqlite3.connect(str(temporary))
        try:
            with destination:
                source_conn.backup(destination)
        finally:
            destination.close()
    finally:
        source_conn.close()
    temporary.replace(target)
    _prune(source, keep=keep, folder=folder)
    return target
