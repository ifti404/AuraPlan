"""Pinning tests: a pinned task outranks the score (Gamma)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from planner import plan_week  # noqa: E402
from priority_engine import is_pinned, ordering_key, priority_score  # noqa: E402
from scheduler import generate_schedule  # noqa: E402

TZ = timezone(timedelta(hours=6))
NOW = datetime(2026, 3, 2, 9, 0, tzinfo=TZ)


def task(**overrides):
    values = {"id": 1, "title": "Task", "deadline": (NOW + timedelta(days=3)).isoformat(),
              "estimated_minutes": 60, "load_level": "high", "status": "pending",
              "pinned": 0}
    values.update(overrides)
    return values


class PinningTests(unittest.TestCase):
    def test_is_pinned_reads_truthy_values(self):
        self.assertFalse(is_pinned(task()))
        self.assertTrue(is_pinned(task(pinned=1)))
        self.assertTrue(is_pinned(task(pinned=True)))
        self.assertFalse(is_pinned(task(pinned="not a number")))

    def test_pinned_ranks_first_even_though_it_scores_lower(self):
        pinned = task(id=1, title="Pinned", pinned=1,
                      deadline=(NOW + timedelta(days=6)).isoformat())
        urgent = task(id=2, title="Urgent", deadline=(NOW + timedelta(hours=2)).isoformat())
        self.assertGreater(priority_score(urgent, now=NOW), priority_score(pinned, now=NOW))
        self.assertLess(ordering_key(pinned, now=NOW), ordering_key(urgent, now=NOW))

    def test_daily_schedule_starts_with_the_pinned_task(self):
        pinned = task(id=1, title="Pinned", pinned=1, estimated_minutes=30,
                      deadline=(NOW + timedelta(days=6)).isoformat())
        urgent = task(id=2, title="Urgent", estimated_minutes=60,
                      deadline=(NOW + timedelta(hours=3)).isoformat())
        plan = generate_schedule([urgent, pinned], available_minutes=60, now=NOW)
        self.assertEqual(plan["scheduled"][0]["title"], "Pinned")

    def test_week_plan_starts_with_the_pinned_task(self):
        pinned = task(id=1, title="Pinned", pinned=1, estimated_minutes=60,
                      deadline=(NOW + timedelta(days=6)).isoformat())
        urgent = task(id=2, title="Urgent", estimated_minutes=120,
                      deadline=(NOW + timedelta(hours=5)).isoformat())
        plan = plan_week([urgent, pinned], daily_minutes=60, days=1, now=NOW)
        self.assertEqual(plan["days"][0]["blocks"][0]["title"], "Pinned")


if __name__ == "__main__":
    unittest.main()
