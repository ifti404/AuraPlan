"""Priority scoring tests (Gamma)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from priority_engine import (ordering_key, priority_score,  # noqa: E402
                             score_breakdown)

TZ = timezone(timedelta(hours=6))
NOW = datetime(2026, 3, 2, 9, 0, tzinfo=TZ)


def task(**overrides):
    values = {"id": 1, "title": "Task",
              "deadline": (NOW + timedelta(days=3)).isoformat(),
              "estimated_minutes": 60, "load_level": "high",
              "status": "pending"}
    values.update(overrides)
    return values


class PriorityTests(unittest.TestCase):
    def test_score_is_deterministic(self):
        subject = task()
        self.assertEqual(priority_score(subject, now=NOW),
                         priority_score(subject, now=NOW))

    def test_overdue_task_is_at_risk_and_very_urgent(self):
        info = score_breakdown(task(deadline=(NOW - timedelta(hours=5)).isoformat()),
                               now=NOW)
        self.assertTrue(info["at_risk"])
        self.assertGreater(info["urgency"], 100)

    def test_tight_deadline_outranks_a_roomy_one(self):
        tight = task(deadline=(NOW + timedelta(hours=2)).isoformat())
        roomy = task(deadline=(NOW + timedelta(days=4)).isoformat())
        self.assertGreater(priority_score(tight, now=NOW), priority_score(roomy, now=NOW))

    def test_low_energy_does_not_bury_a_near_deadline(self):
        subject = task(deadline=(NOW + timedelta(hours=3)).isoformat())
        self.assertGreater(priority_score(subject, now=NOW, energy=1), 100)

    def test_light_task_is_preferred_at_low_energy(self):
        heavy = task(load_level="high", deadline=None)
        light = task(load_level="low", deadline=None)
        self.assertGreater(priority_score(light, now=NOW, energy=1),
                           priority_score(heavy, now=NOW, energy=1))

    def test_finished_tasks_score_negative_infinity(self):
        self.assertEqual(priority_score(task(status="completed"), now=NOW), float("-inf"))

    def test_invalid_energy_is_rejected(self):
        with self.assertRaises(ValueError):
            priority_score(task(), now=NOW, energy=9)

    def test_ordering_key_prefers_least_slack_inside_the_urgent_window(self):
        # The long task scores higher (duration bonus) but has more slack, so
        # the short task with the nearer deadline must still be ordered first.
        long_soon = task(id=1, title="Long report", estimated_minutes=240,
                         deadline=(NOW + timedelta(hours=29)).isoformat())
        short_tighter = task(id=2, title="Short quiz", estimated_minutes=30,
                             deadline=(NOW + timedelta(hours=24.5)).isoformat())
        self.assertGreater(priority_score(long_soon, now=NOW),
                           priority_score(short_tighter, now=NOW))
        self.assertLess(ordering_key(short_tighter, now=NOW),
                        ordering_key(long_soon, now=NOW))


if __name__ == "__main__":
    unittest.main()
