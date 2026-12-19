"""Focus persistence, idle detection and first-run seeding tests."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

import preferences  # noqa: E402
import focus_state  # noqa: E402
from idle import idle_seconds  # noqa: E402
from onboarding import needs_seed, sample_tasks, seed  # noqa: E402
from task_repository import TaskRepository  # noqa: E402

NOW = datetime(2026, 3, 4, 10, 0, tzinfo=timezone.utc)


class FocusStateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        original = preferences.path
        preferences.path = lambda: self.root / "ui.json"
        self.addCleanup(setattr, preferences, "path", original)

    def test_round_trip(self):
        focus_state.save({"task_id": 7, "started": NOW, "elapsed_seconds": 95,
                          "planned_minutes": 45, "paused": True})
        state = focus_state.load()
        self.assertEqual(state["task_id"], 7)
        self.assertEqual(state["elapsed_seconds"], 95)
        self.assertEqual(state["planned_minutes"], 45)
        self.assertTrue(state["paused"])
        self.assertEqual(state["started"], NOW)

    def test_clear(self):
        focus_state.save({"task_id": 1, "started": NOW})
        focus_state.clear()
        self.assertIsNone(focus_state.load())

    def test_missing_state_is_none(self):
        self.assertIsNone(focus_state.load())

    def test_resumable_only_today_and_recent(self):
        self.assertTrue(focus_state.resumable({"started": NOW - timedelta(minutes=30)},
                                              now=NOW))
        self.assertTrue(focus_state.resumable({"started": NOW}, now=NOW))
        self.assertFalse(focus_state.resumable({"started": NOW - timedelta(hours=9)},
                                               now=NOW))
        self.assertFalse(focus_state.resumable({"started": NOW - timedelta(days=1)},
                                               now=NOW))
        self.assertFalse(focus_state.resumable(None, now=NOW))

    def test_idle_seconds_is_never_negative(self):
        self.assertGreaterEqual(idle_seconds(), 0)


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = TaskRepository(Path(temporary.name) / "tasks.sqlite3")

    def test_seed_only_for_an_empty_workspace(self):
        self.assertTrue(needs_seed(self.repo))
        self.assertEqual(seed(self.repo, now=NOW), 2)
        self.assertFalse(needs_seed(self.repo))
        self.assertEqual(seed(self.repo, now=NOW), 0)

    def test_samples_are_valid_tasks(self):
        for values in sample_tasks(NOW):
            self.assertTrue(values["title"])
            self.assertGreater(values["estimated_minutes"], 0)
            datetime.fromisoformat(values["deadline"])


if __name__ == "__main__":
    unittest.main()
