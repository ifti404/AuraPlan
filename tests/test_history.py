"""Undo stack tests."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

from history import UndoStack  # noqa: E402


class UndoStackTests(unittest.TestCase):
    def test_undo_runs_the_newest_action(self):
        calls = []
        stack = UndoStack()
        stack.push("first", lambda: calls.append("first"))
        stack.push("second", lambda: calls.append("second"))
        self.assertEqual(stack.undo(), "second")
        self.assertEqual(calls, ["second"])
        self.assertEqual(stack.undo(), "first")
        self.assertEqual(calls, ["second", "first"])

    def test_empty_undo_returns_none(self):
        self.assertIsNone(UndoStack().undo())

    def test_limit_drops_the_oldest(self):
        stack = UndoStack(limit=2)
        for index in range(3):
            stack.push(f"step {index}", lambda: None)
        self.assertEqual(len(stack), 2)
        self.assertEqual(stack.undo(), "step 2")
        self.assertEqual(stack.undo(), "step 1")
        self.assertIsNone(stack.undo())
        self.assertEqual(len(stack), 0)

    def test_non_callable_is_rejected(self):
        with self.assertRaises(TypeError):
            UndoStack().push("bad", "not a function")


if __name__ == "__main__":
    unittest.main()
