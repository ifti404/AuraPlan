"""Voice assistant and daily insights tests (Theta)."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for part in ("app/backend", "app/voices"):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

from assistant import (Assistant, Settings, interpret, parse_duration,  # noqa: E402
                       parse_when)
from insights import minutes_today, streak  # noqa: E402
from task_repository import TaskRepository  # noqa: E402

NOW = datetime(2026, 3, 4, 10, 0, tzinfo=timezone.utc)   # a Wednesday morning


class ParsingTests(unittest.TestCase):
    def test_durations(self):
        cases = {
            "for 90 minutes": 90,
            "45 min": 45,
            "two hours": 120,
            "an hour and a half": 90,
            "half an hour": 30,
            "a couple of hours": 120,
            "75m": 75,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_duration(text)[0], expected)

    def test_no_duration(self):
        self.assertIsNone(parse_duration("read the chapter")[0])

    def test_when_tomorrow_with_time(self):
        when, rest = parse_when("essay tomorrow at 3pm", NOW)
        self.assertEqual(when.date(), (NOW + timedelta(days=1)).date())
        self.assertEqual((when.hour, when.minute), (15, 0))
        self.assertEqual(rest.strip(), "essay")

    def test_when_weekday_is_the_next_one(self):
        when, _rest = parse_when("lab report friday", NOW)
        self.assertEqual(when.date(), NOW.date() + timedelta(days=2))
        self.assertEqual(when.hour, 18)

    def test_when_relative_days(self):
        when, _rest = parse_when("in 3 days review notes", NOW)
        self.assertEqual(when.date(), NOW.date() + timedelta(days=3))

    def test_when_time_only_rolls_to_tomorrow(self):
        when, _rest = parse_when("call the tutor at 8am", NOW)
        self.assertEqual(when.date(), (NOW + timedelta(days=1)).date())
        self.assertEqual(when.hour, 8)

    def test_no_deadline_leaves_text_alone(self):
        self.assertEqual(parse_when("read chapter 12", NOW), (None, "read chapter 12"))


class InterpretTests(unittest.TestCase):
    def test_basic_chat_routes(self):
        self.assertEqual(interpret("hello", now=NOW).intent, "chat")
        self.assertEqual(interpret("who are you?", now=NOW).params["topic"], "identity")

    def test_add_task(self):
        command = interpret("add essay tomorrow for 90 minutes", now=NOW)
        self.assertEqual(command.intent, "add_task")
        self.assertEqual(command.params["title"], "essay")
        self.assertEqual(command.params["minutes"], 90)
        self.assertEqual(command.params["when"].day, 5)

    def test_remind_me(self):
        command = interpret("remind me to call the dentist tomorrow at 3pm", now=NOW)
        self.assertEqual(command.intent, "add_task")
        self.assertEqual(command.params["title"], "call the dentist")
        self.assertEqual(command.params["when"].hour, 15)

    def test_complete(self):
        self.assertEqual(interpret("finish chemistry lab", now=NOW).intent, "complete_task")
        self.assertEqual(interpret("mark history essay as done", now=NOW).params["title"],
                         "history essay")

    def test_queries(self):
        self.assertEqual(interpret("what's next?", now=NOW).intent, "query_next")
        self.assertEqual(interpret("what's due today", now=NOW).intent, "query_today")
        self.assertEqual(interpret("what's due this week", now=NOW).intent, "query_week")
        self.assertEqual(interpret("what's overdue", now=NOW).intent, "query_overdue")

    def test_study_time(self):
        command = interpret("i have two hours", now=NOW)
        self.assertEqual(command.intent, "set_time")
        self.assertEqual(command.params["minutes"], 120)

    def test_energy(self):
        self.assertEqual(interpret("i'm exhausted", now=NOW).params["level"], "Low")
        self.assertEqual(interpret("i feel great", now=NOW).params["level"], "High")

    def test_focus_and_stop(self):
        command = interpret("start focus on statistics revision", now=NOW)
        self.assertEqual(command.intent, "start_focus")
        self.assertEqual(command.params["title"], "statistics revision")
        self.assertEqual(interpret("stop", now=NOW).intent, "stop_focus")

    def test_navigate_and_help(self):
        self.assertEqual(interpret("open tasks", now=NOW).params["view"], "tasks")
        self.assertEqual(interpret("help", now=NOW).intent, "help")
        self.assertEqual(interpret("", now=NOW).intent, "unknown")


class AssistantTests(unittest.TestCase):
    def setUp(self):
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.repo = TaskRepository(Path(tempdir.name) / "assistant.sqlite3")
        self.assistant = Assistant(self.repo, settings=lambda: Settings(minutes=120),
                                   now=NOW)

    def test_add_task_persists_and_replies(self):
        reply = self.assistant.handle("add chemistry problem set tomorrow for 45 minutes")
        self.assertTrue(reply.changed)
        self.assertIn("Added", reply.message)
        tasks = self.repo.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].estimated_minutes, 45)
        self.assertEqual(tasks[0].deadline[:10], "2026-03-05")

    def test_add_two_hour_task(self):
        self.assistant.handle("add statistics revision tomorrow for two hours")
        self.assertEqual(self.repo.list_tasks()[0].estimated_minutes, 120)

    def test_complete_by_partial_title(self):
        self.repo.create_task(title="Chemistry lab report", deadline=NOW.isoformat(),
                              estimated_minutes=60, load_level="high")
        reply = self.assistant.handle("finish chemistry lab report")
        self.assertTrue(reply.changed)
        self.assertEqual(self.repo.list_tasks()[0].status, "completed")

    def test_complete_unknown_task_is_honest(self):
        reply = self.assistant.handle("finish quantum mechanics")
        self.assertFalse(reply.changed)
        self.assertIn("didn't understand", reply.message)

    def test_next_task_action_points_at_a_task(self):
        self.repo.create_task(title="History essay", deadline=NOW.isoformat(),
                              estimated_minutes=45, load_level="high")
        reply = self.assistant.handle("what should i do now")
        self.assertEqual(reply.action["focus"], self.repo.list_tasks()[0].id)
        self.assertIn("History essay", reply.message)

    def test_set_time_and_energy_return_actions(self):
        reply = self.assistant.handle("i have three hours")
        self.assertEqual(reply.action, {"minutes": 180})
        self.assertEqual(self.assistant.handle("i'm tired").action, {"energy": "Low"})

    def test_stop_without_session(self):
        reply = self.assistant.handle("stop")
        self.assertIsNone(reply.action)
        self.assertIn("no focus session", reply.message)

    def test_help_lists_capabilities(self):
        message = self.assistant.handle("help").message
        self.assertIn("focus", message.lower())

    def test_basic_chat_is_contextual_and_does_not_create_tasks(self):
        self.assertIn("ready to help", self.assistant.handle("hello").message)
        self.assertIn("first step", self.assistant.handle("I'm overwhelmed").message)
        self.assertEqual(self.repo.list_tasks(), [])


class InsightTests(unittest.TestCase):
    def session(self, when, minutes=30):
        return {"started_at": when.isoformat(), "actual_minutes": minutes, "completed": 1}

    def test_minutes_today_ignores_other_days(self):
        sessions = [self.session(NOW), self.session(NOW - timedelta(days=1), 45)]
        self.assertEqual(minutes_today(sessions, today=NOW), 30)

    def test_streak_counts_consecutive_days(self):
        sessions = [self.session(NOW),
                    self.session(NOW - timedelta(days=1)),
                    self.session(NOW - timedelta(days=2)),
                    self.session(NOW - timedelta(days=4))]
        self.assertEqual(streak(sessions, today=NOW), 3)

    def test_streak_allows_yesterday_as_the_end(self):
        sessions = [self.session(NOW - timedelta(days=1))]
        self.assertEqual(streak(sessions, today=NOW), 1)

    def test_empty_history(self):
        self.assertEqual(streak([], today=NOW), 0)
        self.assertEqual(minutes_today([], today=NOW), 0)


if __name__ == "__main__":
    unittest.main()
