"""A small undo stack for task edits.

Every mutation the interface or the assistant performs can register the action
that reverses it. The stack keeps the most recent entries, so a misheard voice
command or a wrong click is one keystroke from being undone.
"""
from __future__ import annotations

from typing import Callable


class UndoStack:
    """Most-recent-first stack of reversible actions."""

    def __init__(self, limit: int = 40):
        self.limit = max(1, int(limit))
        self._items: list[tuple[str, Callable[[], None]]] = []

    def push(self, label: str, undo: Callable[[], None]) -> None:
        """Register ``undo`` so it can be run later under ``label``."""
        if not callable(undo):
            raise TypeError("undo must be callable")
        self._items.append((str(label), undo))
        if len(self._items) > self.limit:
            del self._items[0]

    def undo(self) -> str | None:
        """Run the newest action and return its label, or ``None`` if empty."""
        if not self._items:
            return None
        label, action = self._items.pop()
        action()
        return label

    def __len__(self) -> int:
        return len(self._items)
