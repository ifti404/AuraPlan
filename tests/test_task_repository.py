"""Repository CRUD, validation and persistence tests (Omega)."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from task_repository import TaskRepository  # noqa: E402


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.db_path = Path(tempdir.name) / "auraplan.sqlite3"
        self.repo = TaskRepository(self.db_path)
        self.deadline = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()

    def make(self, **overrides):
        values = {"title": "Write essay", "deadline": self.deadline,
                  "estimated_minutes": 60, "load_level": "high"}
        values.update(overrides)
        return self.repo.create_task(**values)

    def test_create_and_read(self):
        task = self.make(description="Draft the intro")
        self.assertIsNotNone(task.id)
        self.assertEqual(task.title, "Write essay")
        self.assertEqual(self.repo.get_task(task.id).description, "Draft the intro")

    def test_medium_load_level_is_stored(self):
        # Regression: schema.sql used to allow only 'high' and 'low'.
        task = self.make(load_level="medium")
        self.assertEqual(self.repo.get_task(task.id).load_level, "medium")

    def test_update_keeps_other_fields(self):
        task = self.make()
        updated = self.repo.update_task(task.id, status="completed")
        self.assertEqual(updated.status, "completed")
        self.assertEqual(updated.title, "Write essay")

    def test_delete(self):
        task = self.make()
        self.assertTrue(self.repo.delete_task(task.id))
        self.assertIsNone(self.repo.get_task(task.id))
        self.assertFalse(self.repo.delete_task(task.id))

    def test_survives_reopen(self):
        task = self.make()
        reopened = TaskRepository(self.db_path)
        self.assertEqual([row.id for row in reopened.list_tasks()], [task.id])

    def test_filters(self):
        keep = self.make(title="Keep me")
        done = self.make(title="Done already")
        self.repo.update_task(done.id, status="completed")
        self.assertEqual(len(self.repo.list_tasks()), 2)
        self.assertEqual([row.id for row in self.repo.list_tasks(include_completed=False)],
                         [keep.id])
        self.assertEqual([row.id for row in self.repo.list_tasks(status="completed")],
                         [done.id])

    def test_validation(self):
        with self.assertRaises(ValueError):
            self.repo.create_task(title="   ", deadline=self.deadline, estimated_minutes=10)
        with self.assertRaises(ValueError):
            self.make(load_level="urgent")
        with self.assertRaises(ValueError):
            self.make(estimated_minutes=-5)
        with self.assertRaises(ValueError):
            self.make(deadline="next tuesday")
        task = self.make()
        with self.assertRaises(ValueError):
            self.repo.update_task(task.id, colour="green")

    def test_pin_round_trip(self):
        task = self.make()
        self.assertEqual(task.pinned, 0)
        self.assertEqual(self.repo.update_task(task.id, pinned=1).pinned, 1)
        self.assertEqual(self.repo.get_task(task.id).pinned, 1)
        self.assertEqual(self.repo.update_task(task.id, pinned=0).pinned, 0)

    def test_pin_can_be_set_on_create(self):
        task = self.make(title="Pinned at birth", pinned=True)
        self.assertEqual(task.pinned, 1)

    def test_pin_rejects_a_non_boolean(self):
        task = self.make()
        with self.assertRaises(ValueError):
            self.repo.update_task(task.id, pinned=5)

    def test_study_sessions_round_trip(self):
        task = self.make()
        session_id = self.repo.record_study_session(
            task_id=task.id, energy=2, load_level="medium", planned_minutes=45,
            actual_minutes=30, completed=True, perceived_difficulty=3,
            interrupted=False, started_at=self.deadline,
        )
        self.assertIsInstance(session_id, int)
        sessions = self.repo.list_study_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["energy"], 2)
        self.assertIn("recommendations", self.repo.study_recommendations())


if __name__ == "__main__":
    unittest.main()
