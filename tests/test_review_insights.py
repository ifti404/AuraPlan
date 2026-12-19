"""Weekly review metrics."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

from insights import average_session, best_hours, week_overview  # noqa: E402
from task_model import Task  # noqa: E402

NOW = datetime(2026, 3, 4, 18, 0, tzinfo=timezone.utc)


def session(minutes, *, hours_ago, completed=1):
    return {"actual_minutes": minutes, "completed": completed,
            "started_at": (NOW - timedelta(hours=hours_ago)).isoformat()}


class ReviewTests(unittest.TestCase):
    def test_week_overview_totals(self):
        sessions = [session(30, hours_ago=1), session(45, hours_ago=26),
                    session(60, hours_ago=200)]
        tasks = [Task(title="A", deadline=NOW.isoformat(), estimated_minutes=60,
                      id=1, status="completed"),
                 Task(title="B", deadline=(NOW + timedelta(days=2)).isoformat(),
                      estimated_minutes=45, id=2)]
        overview = week_overview(sessions, tasks, today=NOW)
        # the third sitting is older than the window, so it is not counted
        self.assertEqual(overview["minutes"], 75)
        self.assertEqual(overview["sittings"], 2)
        self.assertEqual(overview["average_minutes"], 45)
        self.assertEqual(overview["planned_minutes"], 105)
        self.assertEqual(overview["finished_tasks"], 1)
        self.assertEqual(len(overview["per_day"]), 7)
        self.assertGreaterEqual(overview["active_days"], 2)

    def test_old_tasks_are_excluded(self):
        old = Task(title="Old", deadline=(NOW - timedelta(days=40)).isoformat(),
                   estimated_minutes=90, id=3)
        overview = week_overview([], [old], today=NOW)
        self.assertEqual(overview["planned_minutes"], 0)

    def test_best_hours_ranks_by_minutes(self):
        sessions = [session(20, hours_ago=0), session(60, hours_ago=2),
                    session(30, hours_ago=26)]
        ranked = best_hours(sessions)
        # 16:00 collects 60 + 30 minutes; 18:00 only 20
        self.assertEqual(ranked[0], {"hour": 16, "minutes": 90})
        self.assertEqual([row["minutes"] for row in ranked],
                         sorted((row["minutes"] for row in ranked), reverse=True))

    def test_empty_inputs(self):
        self.assertEqual(best_hours([]), [])
        self.assertEqual(average_session([]), 0)
        overview = week_overview([], [], today=NOW)
        self.assertEqual(overview["minutes"], 0)
        self.assertEqual(overview["sittings"], 0)


if __name__ == "__main__":
    unittest.main()
