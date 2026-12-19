"""Multi-command, disambiguation, undo and repeat tests for the assistant."""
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

from assistant import (Assistant, Settings, extract_repeat, interpret,  # noqa: E402
                       rank_matches, split_commands)
from history import UndoStack  # noqa: E402
from task_repository import TaskRepository  # noqa: E402

NOW = datetime(2026, 3, 4, 10, 0, tzinfo=timezone.utc)


class RepositoryCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = TaskRepository(Path(temporary.name) / "tasks.sqlite3")

    def make(self, title, *, days=1, minutes=45, **extra):
        return self.repo.create_task(
            title=title, deadline=(NOW + timedelta(days=days)).isoformat(),
            estimated_minutes=minutes, load_level="medium", **extra)

    def assistant(self, **kwargs):
        return Assistant(self.repo, settings=lambda: Settings(minutes=180), now=NOW,
                         **kwargs)


class RepeatParsingTests(unittest.TestCase):
    def test_every_day(self):
        rule, text = extract_repeat("read chapter every day")
        self.assertEqual(rule, "daily")
        self.assertEqual(text, "read chapter")

    def test_every_weekday_keeps_the_weekday(self):
        rule, text = extract_repeat("lab every tuesday")
        self.assertEqual(rule, "weekly")
        self.assertIn("tuesday", text)
        self.assertNotIn("every", text)

    def test_no_repeat(self):
        self.assertEqual(extract_repeat("essay tomorrow"), (None, "essay tomorrow"))

    def test_interpret_sets_the_rule(self):
        command = interpret("add lab every tuesday for 2 hours", now=NOW)
        self.assertEqual(command.intent, "add_task")
        self.assertEqual(command.params["repeat_rule"], "weekly")
        self.assertEqual(command.params["minutes"], 120)
        self.assertEqual(command.params["title"], "lab")


class SplitTests(unittest.TestCase):
    def test_two_commands(self):
        parts = split_commands("add essay tomorrow for 30 minutes and add lab friday",
                               now=NOW)
        self.assertEqual(len(parts), 2)

    def test_title_with_and_is_left_alone(self):
        parts = split_commands("add essay for mom and dad tomorrow", now=NOW)
        self.assertEqual(parts, ["add essay for mom and dad tomorrow"])

    def test_single_command(self):
        self.assertEqual(split_commands("what's next?", now=NOW), ["what's next?"])

    def test_unrelated_and_is_left_alone(self):
        parts = split_commands("i'm tired and i have two hours", now=NOW)
        self.assertEqual(len(parts), 1)


class MultiCommandTests(RepositoryCase):
    def test_two_tasks_in_one_sentence(self):
        reply = self.assistant().handle(
            "add essay tomorrow for 30 minutes and add lab friday for 45 minutes")
        self.assertTrue(reply.changed)
        self.assertEqual(len(self.repo.list_tasks()), 2)
        self.assertIn("\n", reply.message)

    def test_query_then_action(self):
        self.make("Essay", days=0)
        reply = self.assistant().handle(
            "what's due today and add reading tomorrow for 20 minutes")
        self.assertEqual(len(self.repo.list_tasks()), 2)
        self.assertIn("Essay", reply.message)


class DisambiguationTests(RepositoryCase):
    def test_ambiguous_finish_asks_which(self):
        self.make("Lab report")
        second = self.make("Lab report draft")
        assistant = self.assistant()
        reply = assistant.handle("finish lab")
        self.assertIn("Which one", reply.message)
        self.assertIn("2)", reply.message)
        self.assertEqual(self.repo.list_tasks()[0].status, "pending")

        reply = assistant.handle("2")
        self.assertIn("draft", reply.message)
        self.assertEqual(self.repo.get_task(second.id).status, "completed")

    def test_unclear_answer_falls_back_to_help(self):
        self.make("Lab report")
        self.make("Lab report draft")
        assistant = self.assistant()
        assistant.handle("finish lab")
        reply = assistant.handle("never mind")
        self.assertNotIn("Which one", reply.message)

    def test_unambiguous_completion(self):
        task = self.make("Statistics revision")
        reply = self.assistant().handle("finish statistics revision")
        self.assertIn("done", reply.message)
        self.assertEqual(self.repo.get_task(task.id).status, "completed")

    def test_rank_matches_prefers_an_exact_title(self):
        self.make("Lab")
        other = self.make("Laboratory report")
        ranked = rank_matches([self.repo.list_tasks()[0], other], "lab")
        self.assertEqual(ranked[0][0], 1.0)


class UndoTests(RepositoryCase):
    def test_undo_adding_a_task(self):
        assistant = self.assistant(history=UndoStack())
        assistant.handle("add essay tomorrow for 45 minutes")
        self.assertEqual(len(self.repo.list_tasks()), 1)
        reply = assistant.handle("undo")
        self.assertIn("Undid", reply.message)
        self.assertEqual(self.repo.list_tasks(), [])

    def test_undo_completing_a_task(self):
        task = self.make("Chemistry lab")
        assistant = self.assistant(history=UndoStack())
        assistant.handle("finish chemistry lab")
        self.assertEqual(self.repo.get_task(task.id).status, "completed")
        assistant.handle("undo that")
        self.assertEqual(self.repo.get_task(task.id).status, "pending")

    def test_undo_without_history_is_honest(self):
        reply = self.assistant().handle("undo")
        self.assertIn("nothing", reply.message.casefold())

    def test_undo_with_empty_stack(self):
        reply = self.assistant(history=UndoStack()).handle("undo")
        self.assertIn("Nothing to undo", reply.message)


class ReplyShapeTests(RepositoryCase):
    def test_actions_are_marked_for_speech_policy(self):
        reply = self.assistant().handle("add essay tomorrow for 30 minutes")
        self.assertEqual(reply.speech_kind, "action")
        self.assertTrue(reply.action.get("refresh"))

    def test_answers_are_marked(self):
        self.make("Essay")
        reply = self.assistant().handle("what's next?")
        self.assertEqual(reply.speech_kind, "answer")

    def test_repeat_task_is_stored(self):
        self.assistant().handle("add lab every tuesday for 2 hours")
        stored = self.repo.list_tasks()[0]
        self.assertEqual(stored.repeat_rule, "weekly")

    def test_review_without_sessions(self):
        reply = self.assistant().handle("weekly review")
        self.assertIn("No sessions", reply.message)
        self.assertEqual(reply.action, {"navigate": "review"})

    def test_review_with_a_session(self):
        self.repo.record_study_session(actual_minutes=40, completed=1,
                                       started_at=(NOW - timedelta(hours=1)).isoformat())
        reply = self.assistant().handle("how was my week")
        self.assertIn("40m", reply.message.replace("40 min", "40m"))
        self.assertEqual(reply.action, {"navigate": "review"})


if __name__ == "__main__":
    unittest.main()
