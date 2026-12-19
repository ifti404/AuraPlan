"""Study-window tests: deadlines are measured in hours you can actually work (Gamma)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from planner import plan_week  # noqa: E402
from priority_engine import score_breakdown, study_hours_between  # noqa: E402

TZ = timezone(timedelta(hours=6))
NINE = datetime(2026, 3, 2, 9, 0, tzinfo=TZ)


def task(**overrides):
    values = {"id": 1, "title": "Task", "deadline": (NINE + timedelta(days=3)).isoformat(),
              "estimated_minutes": 60, "load_level": "high", "status": "pending"}
    values.update(overrides)
    return values


class StudyWindowTests(unittest.TestCase):
    def test_hours_inside_one_day_count(self):
        self.assertAlmostEqual(study_hours_between(NINE, NINE.replace(hour=12)), 3.0)

    def test_night_hours_do_not_count(self):
        # 22:00 -> 08:00 keeps one usable hour (22:00-23:00) and drops the night.
        late = NINE.replace(hour=22, minute=0)
        self.assertAlmostEqual(study_hours_between(late, late + timedelta(hours=10)), 1.0)

    def test_a_full_day_is_fifteen_hours(self):
        # 09:00 today -> 09:00 tomorrow: 14h before 23:00 plus 1h from 08:00.
        self.assertAlmostEqual(study_hours_between(NINE, NINE + timedelta(days=1)), 15.0)

    def test_custom_window(self):
        self.assertAlmostEqual(
            study_hours_between(NINE, NINE.replace(hour=12), start_hour=10, end_hour=12), 2.0)

    def test_past_deadline_is_negative(self):
        self.assertLess(study_hours_between(NINE, NINE - timedelta(hours=2)), 0)

    def test_invalid_windows_are_rejected(self):
        for start, end in ((12, 12), (13, 12), (-1, 10), (10, 25)):
            with self.assertRaises(ValueError):
                study_hours_between(NINE, NINE, start_hour=start, end_hour=end)

    def test_deadline_tonight_is_urgent(self):
        # 45 minutes of clock time remain but the study day ends at 23:00, so a
        # one-hour task cannot fit any more.
        late = datetime(2026, 3, 2, 22, 45, tzinfo=TZ)
        info = score_breakdown(task(deadline=late.replace(hour=23, minute=30).isoformat(),
                                    estimated_minutes=60), now=late)
        self.assertTrue(info["at_risk"])
        self.assertGreater(info["urgency"], 100)

    def test_a_morning_deadline_gets_no_credit_for_the_night(self):
        evening = datetime(2026, 3, 2, 21, 0, tzinfo=TZ)
        subject = task(deadline=(evening + timedelta(hours=11)).isoformat(),
                       estimated_minutes=240)
        strict = score_breakdown(subject, now=evening)
        round_the_clock = score_breakdown(subject, now=evening,
                                         study_start=0, study_end=24)
        self.assertLess(strict["slack_hours"], round_the_clock["slack_hours"])
        self.assertGreater(strict["urgency"], round_the_clock["urgency"])

    def test_score_exposes_usable_hours(self):
        self.assertIsNotNone(score_breakdown(task(), now=NINE)["study_hours_left"])

    def test_planner_accepts_a_window(self):
        plan = plan_week([task(estimated_minutes=60)], daily_minutes=60, days=1, now=NINE,
                         study_start=9, study_end=17)
        self.assertEqual(plan["days"][0]["used_minutes"], 60)


if __name__ == "__main__":
    unittest.main()
