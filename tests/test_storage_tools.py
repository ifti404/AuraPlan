"""Backup, export and import tests."""
import csv
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

from backup import backup, list_backups  # noqa: E402
from task_repository import TaskRepository  # noqa: E402
from transfer import export_csv, export_json, import_csv, import_json  # noqa: E402

NOW = datetime(2026, 3, 4, 10, 0, tzinfo=timezone.utc)


class StorageToolsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.db_path = self.root / "tasks.sqlite3"
        self.repo = TaskRepository(self.db_path)
        self.repo.create_task(title="Essay", deadline=NOW.isoformat(),
                              estimated_minutes=60, load_level="medium",
                              pinned=1, repeat_rule="weekly")
        self.repo.create_task(title="Lab", deadline=(NOW + timedelta(days=1)).isoformat(),
                              estimated_minutes=45, load_level="high")

    # -- backup --------------------------------------------------------
    def test_backup_once_per_day(self):
        first = backup(self.db_path, now=NOW)
        self.assertIsNotNone(first)
        self.assertTrue(first.is_file())
        self.assertIsNone(backup(self.db_path, now=NOW + timedelta(hours=3)))

    def test_force_overwrites_todays_copy(self):
        first = backup(self.db_path, now=NOW)
        self.repo.create_task(title="Added later", deadline=NOW.isoformat(),
                              estimated_minutes=10)
        forced = backup(self.db_path, now=NOW, force=True)
        self.assertEqual(first, forced)
        self.assertGreater(forced.stat().st_mtime, 0)

    def test_old_copies_are_pruned(self):
        for offset in range(4):
            backup(self.db_path, now=NOW + timedelta(days=offset), keep=2, force=True)
        self.assertEqual(len(list_backups(self.db_path)), 2)

    def test_missing_database_is_ignored(self):
        self.assertIsNone(backup(self.root / "nope.sqlite3", now=NOW))

    # -- export/import -------------------------------------------------
    def test_json_round_trip(self):
        target = self.root / "out" / "tasks.json"
        self.assertEqual(export_json(self.repo, target), 2)
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["format"], "auraplan.tasks")
        self.assertEqual(len(payload["tasks"]), 2)

        fresh = TaskRepository(self.root / "fresh.sqlite3")
        result = import_json(fresh, target)
        self.assertEqual(result["created"], 2)
        titles = sorted(task.title for task in fresh.list_tasks())
        self.assertEqual(titles, ["Essay", "Lab"])
        restored = next(task for task in fresh.list_tasks() if task.title == "Essay")
        self.assertEqual(restored.repeat_rule, "weekly")
        self.assertEqual(restored.pinned, 1)

    def test_importing_twice_skips_duplicates(self):
        target = self.root / "tasks.json"
        export_json(self.repo, target)
        fresh = TaskRepository(self.root / "fresh.sqlite3")
        import_json(fresh, target)
        again = import_json(fresh, target)
        self.assertEqual(again["created"], 0)
        self.assertEqual(again["skipped"], 2)

    def test_invalid_rows_are_counted_not_saved(self):
        target = self.root / "bad.json"
        target.write_text(json.dumps({"tasks": [{"title": "  "}, {"title": "Good",
                                                                  "deadline": NOW.isoformat(),
                                                                  "estimated_minutes": 30}]}),
                          encoding="utf-8")
        fresh = TaskRepository(self.root / "fresh.sqlite3")
        result = import_json(fresh, target)
        self.assertEqual(result["invalid"], 1)
        self.assertEqual(result["created"], 1)

    def test_json_without_tasks_is_rejected(self):
        target = self.root / "empty.json"
        target.write_text(json.dumps({"nope": True}), encoding="utf-8")
        with self.assertRaises(ValueError):
            import_json(self.repo, target)

    def test_csv_round_trip(self):
        target = self.root / "tasks.csv"
        self.assertEqual(export_csv(self.repo, target), 2)
        with target.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["title"], "Essay")
        self.assertEqual(rows[0]["pinned"], "yes")

        fresh = TaskRepository(self.root / "fresh.sqlite3")
        result = import_csv(fresh, target)
        self.assertEqual(result["created"], 2)
        essay = next(task for task in fresh.list_tasks() if task.title == "Essay")
        self.assertEqual(essay.estimated_minutes, 60)
        self.assertEqual(essay.pinned, 1)

    def test_empty_csv_is_rejected(self):
        target = self.root / "empty.csv"
        target.write_text("title\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            import_csv(self.repo, target)


if __name__ == "__main__":
    unittest.main()
