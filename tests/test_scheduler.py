"""Daily scheduler tests (Gamma)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from scheduler import generate_schedule  # noqa: E402

TZ = timezone(timedelta(hours=6))
NOW = datetime(2026, 3, 2, 9, 0, tzinfo=TZ)


def task(**overrides):
    values = {"id": 1, "title": "Task",
              "deadline": (NOW + timedelta(days=3)).isoformat(),
              "estimated_minutes": 60, "load_level": "high",
              "status": "pending"}
    values.update(overrides)
    return values


class SchedulerTests(unittest.TestCase):
    def test_a_task_that_fits_is_scheduled(self):
        plan = generate_schedule([task(estimated_minutes=45)],
                                 available_minutes=60, now=NOW)
        self.assertEqual(len(plan["scheduled"]), 1)
        self.assertEqual(plan["scheduled"][0]["scheduled_minutes"], 45)
        self.assertEqual(plan["remaining_minutes"], 15)

    def test_short_urgent_task_uses_leftover_time(self):
        long_task = task(id=1, title="Essay", estimated_minutes=120,
                         deadline=(NOW + timedelta(days=6)).isoformat())
        urgent = task(id=2, title="Quiz", estimated_minutes=20,
                      deadline=(NOW + timedelta(hours=20)).isoformat())
        plan = generate_schedule([long_task, urgent], available_minutes=60, now=NOW)
        titles = [item["title"] for item in plan["scheduled"]]
        self.assertIn("Quiz", titles)
        self.assertNotIn("Essay", titles)

    def test_urgent_task_gets_a_partial_block_and_is_flagged(self):
        plan = generate_schedule([task(estimated_minutes=120,
                                       deadline=(NOW + timedelta(hours=10)).isoformat())],
                                 available_minutes=45, now=NOW)
        item = plan["scheduled"][0]
        self.assertTrue(item["partial"])
        self.assertEqual(item["scheduled_minutes"], 45)
        self.assertEqual(plan["at_risk"][0]["title"], "Task")

    def test_offsets_are_contiguous(self):
        tasks = [task(id=1, title="A", estimated_minutes=30),
                 task(id=2, title="B", estimated_minutes=30)]
        plan = generate_schedule(tasks, available_minutes=120, now=NOW)
        offsets = [(item["start_offset_minutes"], item["scheduled_minutes"])
                   for item in plan["scheduled"]]
        self.assertEqual(offsets, [(0, 30), (30, 30)])

    def test_finished_tasks_are_ignored(self):
        plan = generate_schedule([task(status="completed")], available_minutes=60, now=NOW)
        self.assertEqual(plan["scheduled"], [])

    def test_negative_budget_is_rejected(self):
        with self.assertRaises(ValueError):
            generate_schedule([], available_minutes=-1, now=NOW)


if __name__ == "__main__":
    unittest.main()
