"""Reminder timing tests."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

from task_model import Task  # noqa: E402
from reminders import ReminderEngine, collect, due_soon, overdue, starting  # noqa: E402

NOW = datetime(2026, 3, 4, 10, 0, tzinfo=timezone.utc)


def task(title, *, minutes_from_now, status="pending", identifier=1):
    return Task(title=title, deadline=(NOW + timedelta(minutes=minutes_from_now)).isoformat(),
                estimated_minutes=30, id=identifier, status=status)


class ReminderTests(unittest.TestCase):
    def test_due_soon_window(self):
        tasks = [task("Soon", minutes_from_now=30, identifier=1),
                 task("Later", minutes_from_now=180, identifier=2)]
        found = due_soon(tasks, now=NOW, lead_minutes=60)
        self.assertEqual([reminder.title for reminder in found], ["Soon"])
        self.assertEqual(found[0].kind, "due")
        self.assertIn("30 min", found[0].message)

    def test_completed_tasks_are_ignored(self):
        tasks = [task("Done", minutes_from_now=10, status="completed")]
        self.assertEqual(due_soon(tasks, now=NOW), [])

    def test_missing_deadline_is_ignored(self):
        bare = Task(title="No date", deadline=None, estimated_minutes=30, id=3)
        self.assertEqual(due_soon([bare], now=NOW), [])

    def test_overdue_reports_age(self):
        tasks = [task("Late", minutes_from_now=-180)]
        found = overdue(tasks, now=NOW)
        self.assertEqual(found[0].kind, "overdue")
        self.assertIn("3h ago", found[0].message)

    def test_starting_blocks(self):
        blocks = [{"id": 7, "title": "Physics", "minutes": 45,
                   "starts_at": NOW + timedelta(minutes=5)}]
        found = starting(blocks, now=NOW, lead_minutes=10)
        self.assertEqual(found[0].kind, "starting")
        self.assertIn("Physics", found[0].message)

    def test_collect_orders_starting_before_due(self):
        tasks = [task("Due", minutes_from_now=20)]
        blocks = [{"id": 7, "title": "Physics", "minutes": 45,
                   "starts_at": NOW + timedelta(minutes=2)}]
        found = collect(tasks, now=NOW, blocks=blocks)
        self.assertEqual([reminder.kind for reminder in found], ["starting", "due"])

    def test_engine_raises_each_reminder_once(self):
        engine = ReminderEngine(lead_minutes=60)
        tasks = [task("Soon", minutes_from_now=20)]
        first = engine.poll(tasks, now=NOW)
        second = engine.poll(tasks, now=NOW + timedelta(minutes=1))
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_engine_forgets_at_midnight(self):
        engine = ReminderEngine(lead_minutes=60)
        tasks = [task("Soon", minutes_from_now=20)]
        engine.poll(tasks, now=NOW)
        tomorrow = NOW + timedelta(days=1)
        tasks = [task("Soon", minutes_from_now=20)]
        self.assertEqual(len(engine.poll(tasks, now=tomorrow)), 1)



if __name__ == "__main__":
    unittest.main()
