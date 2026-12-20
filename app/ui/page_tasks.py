"""All tasks: search, filter and open any task's sheet."""
from __future__ import annotations

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout

from page_base import Page, icon_label, label, task_meta
from theme import px
from widgets import Card, Segmented, TaskTile, TextInput

FILTERS = ["All", "Open", "Done"]


class TasksPage(Page):
    def __init__(self, shell):
        self.query = ""
        self.mode = "All"
        super().__init__(shell)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)

    def build(self, layout, animate=False):
        shell = self.shell
        tasks = shell.repo.list_tasks()
        open_count = sum(1 for task in tasks
                         if str(task.status).casefold() not in {"completed", "cancelled"})
        done_count = sum(1 for task in tasks if str(task.status).casefold() == "completed")
        self.header("Your work", "All tasks", f"{open_count} open  ·  {done_count} done",
                    actions=[self.new_task_button()])

        toolbar = QHBoxLayout()
        toolbar.setSpacing(px(10))
        search = TextInput("Search tasks", glyph="search", height=42)
        search.setText(self.query)
        search.textChanged.connect(self._search_changed)
        toolbar.addWidget(search, 1)
        filters = Segmented(FILTERS, self.mode, on_change=self._filter_changed, width=200,
                            height=36)
        toolbar.addWidget(filters, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(toolbar)
        layout.addSpacing(px(16))

        visible = [task for task in tasks if self._matches(task)]
        visible.sort(key=lambda task: (str(task.status).casefold() == "completed",
                                       str(task.load_level).casefold() != "high"))
        if not visible:
            card = Card(fill="surface", padding=22)
            card.setMinimumHeight(px(150))
            row = QHBoxLayout()
            row.setSpacing(px(16))
            row.addWidget(icon_label("search" if self.query else "list",
                                     color="faint", size=22), 0,
                          Qt.AlignmentFlag.AlignTop)
            copy = QVBoxLayout()
            copy.setSpacing(px(4))
            title = ("No matches" if self.query else "Nothing here yet" if not tasks
                     else f"No {self.mode.lower()} tasks")
            copy.addWidget(label(title, "lead", "bold"))
            copy.addWidget(label("Try a different word, or add a new task." if self.query else
                                 "Add your first task and it will show up here.",
                                 "body", tone="muted", wrap=True))
            row.addLayout(copy, 1)
            card.body.addLayout(row)
            layout.addWidget(card)
            return

        grid = QGridLayout()
        grid.setHorizontalSpacing(px(10))
        grid.setVerticalSpacing(px(10))
        columns = 2 if self.width() < px(900) else 3
        for index, task in enumerate(visible):
            tile = TaskTile(task, meta=task_meta(task))
            tile.opened.connect(shell.open_task)
            tile.toggled.connect(shell.complete_task)
            grid.addWidget(tile, index // columns, index % columns)
        layout.addLayout(grid)
        layout.addWidget(label(f"{len(visible)} shown", "small", tone="faint"))
        layout.itemAt(layout.count() - 1).widget().setContentsMargins(0, px(8), 0, 0)

    def _matches(self, task):
        status = str(task.status).casefold()
        if self.mode == "Open" and status in {"completed", "cancelled"}:
            return False
        if self.mode == "Done" and status != "completed":
            return False
        if not self.query:
            return True
        haystack = f"{task.title} {task.description or ''}".casefold()
        return all(word in haystack for word in self.query.casefold().split())

    def _filter_changed(self, value):
        self.mode = value
        self.refresh()

    def _search_changed(self, value):
        self.query = value
        self._debounce.start()
