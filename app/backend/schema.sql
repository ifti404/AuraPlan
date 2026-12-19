PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK(length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    deadline TEXT,
    estimated_minutes INTEGER NOT NULL DEFAULT 30 CHECK(estimated_minutes >= 0),
    load_level TEXT NOT NULL DEFAULT 'high' CHECK(load_level IN ('high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'in_progress', 'completed', 'cancelled')),
    scheduled_date TEXT,
    pinned INTEGER NOT NULL DEFAULT 0 CHECK(pinned IN (0, 1)),
    repeat_rule TEXT,
    repeat_until TEXT,
    series_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_tasks_deadline ON tasks(deadline);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

CREATE TABLE IF NOT EXISTS study_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    energy INTEGER CHECK(energy BETWEEN 1 AND 5),
    load_level TEXT CHECK(load_level IN ('high', 'medium', 'low')),
    planned_minutes INTEGER CHECK(planned_minutes >= 0),
    actual_minutes INTEGER CHECK(actual_minutes >= 0),
    completed INTEGER CHECK(completed IN (0, 1)),
    perceived_difficulty INTEGER CHECK(perceived_difficulty BETWEEN 1 AND 5),
    interrupted INTEGER CHECK(interrupted IN (0, 1)),
    started_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_study_sessions_task ON study_sessions(task_id);
