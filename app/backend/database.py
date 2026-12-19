"""SQLite connection and initialization helpers for AuraPlan."""
from __future__ import annotations

import sqlite3
import os
import sys
from contextlib import contextmanager
from pathlib import Path

# Bump this whenever schema.sql changes shape. ``initialize_database`` applies
# every migration needed for a database that reports an older version.
#
#   1 - load_level accepts 'medium'
#   2 - tasks.pinned (a task the student pinned to the top of the plan)
#   3 - tasks.repeat_rule / repeat_until / series_id (repeating tasks)
SCHEMA_VERSION = 3

# SQLite cannot change a CHECK constraint in place, so the load-level migration
# rebuilds ``tasks``. Keep this definition in sync with schema.sql;
# tests/test_database.py asserts that both declare the same columns.
TASKS_TABLE_SQL = """
CREATE TABLE tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK(length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    deadline TEXT,
    estimated_minutes INTEGER NOT NULL DEFAULT 30 CHECK(estimated_minutes >= 0),
    load_level TEXT NOT NULL DEFAULT 'high'
        CHECK(load_level IN ('high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN ('pending', 'in_progress', 'completed', 'cancelled')),
    scheduled_date TEXT,
    pinned INTEGER NOT NULL DEFAULT 0 CHECK(pinned IN (0, 1)),
    repeat_rule TEXT,
    repeat_until TEXT,
    series_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
)
"""

TASK_COLUMNS = ("id", "title", "description", "deadline", "estimated_minutes",
                "load_level", "status", "scheduled_date", "pinned",
                "repeat_rule", "repeat_until", "series_id",
                "created_at", "updated_at")


def _default_db_path() -> Path:
    """Keep development data beside the backend, and packaged data in AppData."""
    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        # A portable bundle carries this marker next to AuraPlan.exe so its
        # profiles and tasks travel with the USB folder.
        if (executable_dir / "portable.mode").is_file():
            return executable_dir / "data" / "auraplan.sqlite3"
        app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return app_data / "AuraPlan" / "auraplan.sqlite3"
    return Path(__file__).with_name("auraplan.sqlite3")


DEFAULT_DB_PATH = _default_db_path()


def connect(db_path=DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a configured connection. Pass ``:memory:`` for an in-memory DB."""
    path = str(db_path)
    if path != ":memory:":
        Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def connection(db_path=DEFAULT_DB_PATH):
    """Yield a connection, commit/rollback its transaction, and always close it."""
    conn = connect(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _read_schema() -> str:
    schema_path = Path(__file__).with_name("schema.sql")
    if not schema_path.is_file() and getattr(sys, "frozen", False):
        # The backend modules are bundled into PyInstaller's PYZ archive,
        # while schema.sql is a data file under app/backend inside _internal.
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        schema_path = bundle_root / "app" / "backend" / "schema.sql"
    return schema_path.read_text(encoding="utf-8")


def _tasks_ddl(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'tasks'"
    ).fetchone()
    return (row["sql"] if row else "") or ""


def _needs_load_level_migration(conn: sqlite3.Connection) -> bool:
    """True when the stored ``tasks`` table predates the 'medium' load level."""
    ddl = _tasks_ddl(conn)
    return bool(ddl) and "medium" not in ddl.casefold()


def _needs_pinned_column(conn: sqlite3.Connection) -> bool:
    """True when ``tasks`` predates the pin flag."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}
    return "pinned" not in columns


def _needs_recurrence_columns(conn: sqlite3.Connection) -> bool:
    """True when ``tasks`` predates repeating tasks."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}
    return "repeat_rule" not in columns


def _add_recurrence_columns(db_path=DEFAULT_DB_PATH) -> None:
    """Migration 3: add the repeating-task columns in place.

    Nothing has to be rebuilt: existing tasks simply get NULL in all three
    columns, which is exactly "does not repeat".
    """
    with connection(db_path) as conn:
        if not _needs_recurrence_columns(conn):
            return
        conn.execute("ALTER TABLE tasks ADD COLUMN repeat_rule TEXT")
        conn.execute("ALTER TABLE tasks ADD COLUMN repeat_until TEXT")
        conn.execute("ALTER TABLE tasks ADD COLUMN series_id INTEGER")


def _add_pinned_column(db_path=DEFAULT_DB_PATH) -> None:
    """Migration 2: add ``pinned`` in place; existing tasks default to unpinned.

    Unlike the load-level check this needs no rebuild, so it is a plain
    ``ALTER TABLE ... ADD COLUMN`` that keeps every row and index untouched.
    """
    with connection(db_path) as conn:
        if _needs_pinned_column(conn):
            conn.execute("ALTER TABLE tasks ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")


def _migrate_load_level(db_path=DEFAULT_DB_PATH) -> None:
    """Rebuild ``tasks`` so ``load_level`` also accepts 'medium'.

    Foreign keys are switched off for the rebuild: with them enabled, renaming
    or dropping the old table would rewrite or cascade into ``study_sessions``.
    The connection is put in autocommit mode so BEGIN/COMMIT and the pragma are
    issued exactly when intended instead of being folded into an implicit
    transaction opened by the DML statements.
    """
    conn = connect(db_path)
    try:
        conn.isolation_level = None
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("ALTER TABLE tasks RENAME TO tasks_before_load_migration")
            conn.execute(TASKS_TABLE_SQL)
            existing = {column["name"] for column in
                        conn.execute("PRAGMA table_info(tasks_before_load_migration)")}
            columns = [column for column in TASK_COLUMNS if column in existing]
            quoted = ", ".join(f'"{column}"' for column in columns)
            conn.execute(f"INSERT INTO tasks ({quoted}) SELECT {quoted} "
                         "FROM tasks_before_load_migration")
            conn.execute("DROP TABLE tasks_before_load_migration")
            # Renaming the old table carried its indexes with it, and dropping
            # it removed them; recreate both on the new table.
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_deadline ON tasks(deadline)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_series ON tasks(series_id)")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


def initialize_database(db_path=DEFAULT_DB_PATH) -> None:
    """Create or update the local database schema without losing task rows."""
    schema = _read_schema()
    with connection(db_path) as conn:
        conn.executescript(schema)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        migrate_load_level = version < SCHEMA_VERSION and _needs_load_level_migration(conn)
    if migrate_load_level:
        _migrate_load_level(db_path)
    # Runs on its own connection and checks again, because the rebuild above
    # already creates the column on a legacy database.
    _add_pinned_column(db_path)
    _add_recurrence_columns(db_path)
    with connection(db_path) as conn:
        # Created here rather than in schema.sql: a legacy database reaches
        # that script before the column exists. See _add_recurrence_columns.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_series ON tasks(series_id)")
        conn.execute(f"PRAGMA user_version = {int(SCHEMA_VERSION)}")
