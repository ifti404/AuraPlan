"""Week planner tests (Gamma)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from planner import plan_week  # noqa: E402

TZ = timezone(timedelta(hours=6))
NOW = datetime(2026, 3, 2, 9, 0, tzinfo=TZ)


def task(**overrides):
    values = {"id": 1, "title": "Task",
              "deadline": (NOW + timedelta(days=5)).isoformat(),
              "estimated_minutes": 60, "load_level": "high",
              "status": "pending"}
    values.update(overrides)
    return values


class PlannerTests(unittest.TestCase):
    def test_long_task_fills_a_short_day(self):
        # Regression: a task longer than the day used to be skipped entirely,
        # leaving the day's study time unused.
        plan = plan_week([task(estimated_minutes=240)],
                         daily_minutes=60, days=1, now=NOW)
        day = plan["days"][0]
        self.assertEqual(day["used_minutes"], 60)
        self.assertEqual([block["minutes"] for block in day["blocks"]], [60])

    def test_sittings_are_capped_by_max_session(self):
        plan = plan_week([task(estimated_minutes=300)],
                         daily_minutes=200, days=1, now=NOW, max_session=90)
        self.assertEqual([block["minutes"] for block in plan["days"][0]["blocks"]],
                         [90, 90, 20])
        self.assertEqual(plan["days"][0]["blocks"][0]["parts"], 3)

    def test_work_is_spread_across_days(self):
        plan = plan_week([task(estimated_minutes=120)],
                         daily_minutes=60, days=3, now=NOW)
        self.assertEqual([day["used_minutes"] for day in plan["days"]], [60, 60, 0])

    def test_nothing_is_planned_after_the_deadline_day(self):
        plan = plan_week([task(estimated_minutes=180,
                               deadline=(NOW + timedelta(days=2)).isoformat())],
                         daily_minutes=30, days=5, now=NOW)
        days_with_blocks = [day for day in plan["days"] if day["blocks"]]
        self.assertEqual(len(days_with_blocks), 3)
        self.assertEqual(plan["at_risk"][0]["short_minutes"], 90)

    def test_urgent_long_task_is_planned_first(self):
        # Regression: ranking by score alone let the shorter, later task jump
        # ahead because its urgency band scored higher.
        long_soon = task(id=1, title="Long report", estimated_minutes=240,
                         deadline=(NOW + timedelta(hours=29)).isoformat())
        short_tighter = task(id=2, title="Short quiz", estimated_minutes=30,
                             deadline=(NOW + timedelta(hours=24.5)).isoformat())
        plan = plan_week([long_soon, short_tighter], daily_minutes=60, days=1, now=NOW)
        self.assertEqual(plan["days"][0]["blocks"][0]["title"], "Short quiz")

    def test_overdue_work_is_reported_as_late(self):
        plan = plan_week([task(estimated_minutes=120,
                               deadline=(NOW - timedelta(days=1)).isoformat())],
                         daily_minutes=30, days=1, now=NOW)
        self.assertEqual(len(plan["late"]), 1)
        self.assertEqual(plan["late"][0]["short_minutes"], 90)

    def test_per_day_budgets_are_honoured(self):
        plan = plan_week([task(estimated_minutes=90)],
                         daily_minutes=[30, 60], days=2, now=NOW)
        self.assertEqual([day["available_minutes"] for day in plan["days"]], [30, 60])
        self.assertEqual([day["used_minutes"] for day in plan["days"]], [30, 60])

    def test_invalid_arguments_are_rejected(self):
        with self.assertRaises(ValueError):
            plan_week([], days=0, now=NOW)
        with self.assertRaises(ValueError):
            plan_week([], max_session=0, now=NOW)


if __name__ == "__main__":
    unittest.main()
