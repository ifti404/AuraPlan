"""Repeating-task tests (Omega storage + Gamma-free rules)."""
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for part in ("app/backend",):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

from recurrence import (materialize, normalise, occurrences, step)  # noqa: E402
from task_repository import TaskRepository  # noqa: E402

NOW = datetime(2026, 3, 4, 9, 0, tzinfo=timezone.utc)


class RuleTests(unittest.TestCase):
    def test_normalise(self):
        self.assertEqual(normalise("every week"), "weekly")
        self.assertEqual(normalise("Weekday"), "weekdays")
        self.assertEqual(normalise("daily"), "daily")
        self.assertIsNone(normalise(None))
        self.assertIsNone(normalise(""))
        with self.assertRaises(ValueError):
            normalise("every other tuesday")

    def test_steps(self):
        wednesday = date(2026, 3, 4)
        self.assertEqual(step(wednesday, "daily"), date(2026, 3, 5))
        self.assertEqual(step(date(2026, 3, 6), "weekdays"), date(2026, 3, 9))
        self.assertEqual(step(wednesday, "weekly"), date(2026, 3, 11))
        self.assertEqual(step(date(2026, 1, 31), "monthly"), date(2026, 2, 28))

    def test_weekly_occurrences_skip_the_past(self):
        start = datetime(2026, 2, 4, 9, 0, tzinfo=timezone.utc)
        found = occurrences(start, "weekly", today=date(2026, 3, 4), horizon_days=28)
        self.assertEqual([moment.date().isoformat() for moment in found],
                         ["2026-03-04", "2026-03-11", "2026-03-18", "2026-03-25",
                          "2026-04-01"])
        self.assertEqual(found[0].hour, 9)

    def test_until_stops_the_series(self):
        start = datetime(2026, 3, 4, 9, 0, tzinfo=timezone.utc)
        until = datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc)
        found = occurrences(start, "daily", today=date(2026, 3, 4), horizon_days=30,
                            until=until)
        self.assertEqual(len(found), 7)

    def test_no_rule_means_no_occurrences(self):
        self.assertEqual(occurrences(NOW, None), [])


class MaterializeTests(unittest.TestCase):
    def setUp(self):
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.repo = TaskRepository(Path(tempdir.name) / "tasks.sqlite3")

    def test_weekly_task_spawns_copies_once(self):
        template = self.repo.create_task(
            title="Lab report", deadline=(NOW + timedelta(days=1)).isoformat(),
            estimated_minutes=60, load_level="medium", repeat_rule="weekly")
        created = materialize(self.repo, now=NOW, horizon_days=14)
        # The template is its own first occurrence, so only the next weekly
        # slot inside the horizon is created.
        self.assertEqual(created, 1)
        again = materialize(self.repo, now=NOW, horizon_days=14)
        self.assertEqual(again, 0)            # idempotent
        copies = [task for task in self.repo.list_tasks() if task.series_id]
        self.assertEqual(len(copies), 1)
        self.assertTrue(all(task.id != template.id for task in copies))
        self.assertTrue(all(task.repeat_rule is None for task in copies))
        self.assertTrue(all(task.series_id == template.id for task in copies))
        self.assertIsNone(self.repo.get_task(template.id).series_id)

    def test_the_template_day_is_not_duplicated(self):
        deadline = (NOW + timedelta(days=1)).isoformat()
        template = self.repo.create_task(
            title="Daily reading", deadline=deadline, estimated_minutes=20,
            load_level="low", repeat_rule="daily")
        materialize(self.repo, now=NOW, horizon_days=7)
        same_day = [task for task in self.repo.list_tasks()
                    if task.deadline == deadline]
        self.assertEqual(len(same_day), 1)
        self.assertEqual(same_day[0].id, template.id)

    def test_a_completed_occurrence_is_not_created_again(self):
        deadline = NOW.isoformat()
        template = self.repo.create_task(
            title="Morning review", deadline=deadline, estimated_minutes=15,
            load_level="low", repeat_rule="daily")
        copy = self.repo.create_task(
            title="Morning review", deadline=deadline, estimated_minutes=15,
            load_level="low", series_id=template.id, status="completed")
        materialize(self.repo, now=NOW, horizon_days=7)
        same_day = [task for task in self.repo.list_tasks()
                    if task.deadline == deadline]
        self.assertEqual([task.id for task in same_day], [template.id, copy.id])

    def test_non_repeating_tasks_are_left_alone(self):
        self.repo.create_task(title="One off", deadline=NOW.isoformat(),
                              estimated_minutes=30)
        self.assertEqual(materialize(self.repo, now=NOW), 0)

    def test_completed_template_is_ignored(self):
        self.repo.create_task(title="Old lab", deadline=(NOW + timedelta(days=1)).isoformat(),
                              estimated_minutes=60, repeat_rule="daily",
                              status="completed")
        self.assertEqual(materialize(self.repo, now=NOW), 0)

    def test_repository_validates_the_rule(self):
        with self.assertRaises(ValueError):
            self.repo.create_task(title="Bad", deadline=NOW.isoformat(),
                                  estimated_minutes=10, repeat_rule="sometimes")

    def test_series_id_must_be_positive(self):
        with self.assertRaises(ValueError):
            self.repo.create_task(title="Bad", deadline=NOW.isoformat(),
                                  estimated_minutes=10, series_id=0)


if __name__ == "__main__":
    unittest.main()
