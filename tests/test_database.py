"""Schema and migration tests (Omega)."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# ``connection`` (not ``connect``) is used deliberately: it closes the handle,
# and Windows will not let TemporaryDirectory delete a sqlite file still open.
from database import (SCHEMA_VERSION, TASK_COLUMNS, TASKS_TABLE_SQL,  # noqa: E402
                      connection, initialize_database)

# The tasks table exactly as an early AuraPlan build created it.
LEGACY_TASKS_DDL = """
CREATE TABLE tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK(length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    deadline TEXT,
    estimated_minutes INTEGER NOT NULL DEFAULT 30 CHECK(estimated_minutes >= 0),
    load_level TEXT NOT NULL DEFAULT 'high' CHECK(load_level IN ('high', 'low')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'in_progress', 'completed', 'cancelled')),
    scheduled_date TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX idx_tasks_deadline ON tasks(deadline);
CREATE INDEX idx_tasks_status ON tasks(status);
"""


class SchemaTests(unittest.TestCase):
    def setUp(self):
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.db_path = Path(tempdir.name) / "auraplan.sqlite3"

    def test_fresh_database_has_both_tables(self):
        initialize_database(self.db_path)
        with connection(self.db_path) as conn:
            tables = {row["name"] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
            self.assertIn("tasks", tables)
            self.assertIn("study_sessions", tables)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],
                             SCHEMA_VERSION)

    def test_schema_sql_agrees_with_the_migration_definition(self):
        schema_sql = (BACKEND / "schema.sql").read_text(encoding="utf-8")
        initialize_database(self.db_path)
        with connection(self.db_path) as conn:
            installed = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}
        self.assertEqual(sorted(installed), sorted(TASK_COLUMNS))
        for column in TASK_COLUMNS:
            self.assertIn(column, schema_sql)
            self.assertIn(column, TASKS_TABLE_SQL)
        self.assertIn("'medium'", schema_sql)
        self.assertIn("'medium'", TASKS_TABLE_SQL)

    def test_legacy_database_is_migrated_without_losing_rows(self):
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.executescript(LEGACY_TASKS_DDL)
            conn.execute("INSERT INTO tasks (title, load_level) VALUES ('Old task', 'high')")
            conn.commit()
        finally:
            conn.close()

        initialize_database(self.db_path)

        with connection(self.db_path) as conn:
            rows = conn.execute("SELECT title, load_level FROM tasks").fetchall()
            self.assertEqual([(row["title"], row["load_level"]) for row in rows],
                             [("Old task", "high")])
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],
                             SCHEMA_VERSION)
            self.assertIsNone(conn.execute(
                "SELECT name FROM sqlite_master WHERE name = 'tasks_before_load_migration'"
            ).fetchone())
            # The rebuilt table accepts the level the old CHECK rejected.
            conn.execute("INSERT INTO tasks (title, load_level) VALUES ('New', 'medium')")

    def test_pinned_column_is_added_to_an_existing_database(self):
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.executescript(LEGACY_TASKS_DDL)
            conn.execute("INSERT INTO tasks (title) VALUES ('Old task')")
            conn.commit()
        finally:
            conn.close()

        initialize_database(self.db_path)

        with connection(self.db_path) as conn:
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}
            self.assertIn("pinned", columns)
            self.assertEqual(conn.execute("SELECT pinned FROM tasks").fetchone()[0], 0)
            conn.execute("INSERT INTO tasks (title, pinned) VALUES ('Pinned', 1)")
            self.assertEqual(conn.execute("SELECT pinned FROM tasks").fetchone()[0], 0)

    def test_repeated_initialization_is_a_no_op(self):
        initialize_database(self.db_path)
        with connection(self.db_path) as conn:
            conn.execute("INSERT INTO tasks (title) VALUES ('Once')")
        initialize_database(self.db_path)
        initialize_database(self.db_path)
        with connection(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
