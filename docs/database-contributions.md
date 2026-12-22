# Omega — database

Owner of `app/backend/schema.sql`, `database.py`, `task_repository.py` and the
storage tests.

## Tier 1 pass — the pin flag (schema version 2)

`tasks.pinned INTEGER NOT NULL DEFAULT 0 CHECK(pinned IN (0, 1))` in
`schema.sql`, and `SCHEMA_VERSION` raised to 2 with a second migration entry in
the header comment.

The migration is additive and needs no table rebuild:
`_add_pinned_column()` checks `PRAGMA table_info(tasks)` and, only when the
column is missing, runs `ALTER TABLE tasks ADD COLUMN pinned INTEGER NOT NULL
DEFAULT 0`. Every existing row becomes unpinned, indexes are untouched, and
running it twice is a no-op. It runs *after* the load-level rebuild, because
that rebuild already creates the column on an old database — the check inside
the function is what keeps the order safe.

`TaskRepository` accepts `pinned` like any other field (`create_task(pinned=1)`,
`update_task(id, pinned=0)`), validates it as a boolean and stores 0/1, and
`Task` carries it back as `pinned`.

Verified against the real development database: it reported `user_version 1`
and no `pinned` column, and after one app start reported `user_version 2` with
`pinned` present and all three tasks intact.

Tests: one new case in `tests/test_database.py` (column added, existing row
defaults to 0, CHECK still rejects junk) and three in
`tests/test_task_repository.py` (round trip, set on create, non-boolean
rejected).

## Bugs fixed

### 1. `schema.sql` rejected the `medium` load level

`schema.sql` declared `CHECK(load_level IN ('high', 'low'))` while
`task_repository._validate` accepted `high`/`medium`/`low` and the classifier
returned `medium` as its most common answer. A fresh database therefore refused
the value the app's own classifier produced; only databases that had already
gone through the ad-hoc rebuild worked.

`schema.sql` now declares `('high', 'medium', 'low')`, so a new install and a
migrated install finally agree.

### 2. The migration trusted a substring instead of a version

`initialize_database()` decided whether to rebuild `tasks` by searching the
stored DDL for the string `"medium"`. Any unrelated column later containing that
word would have skipped a needed migration, and there was no record of what had
already been applied.

`initialize_database()` now applies numbered migrations and records the result
with `PRAGMA user_version` (`SCHEMA_VERSION`). The load-level rebuild is the
first migration, still detected from the stored DDL so existing developer
databases convert on next open.

### 3. The rebuild ran inside an implicit transaction with an explicit `BEGIN`

The old code called `conn.execute("BEGIN IMMEDIATE")` on a connection that
`sqlite3` may already have put in a transaction, which raises
`cannot start a transaction within a transaction` on some paths.

`_migrate_load_level()` takes its own connection in autocommit mode, so
`BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK` happen exactly once, and `PRAGMA
foreign_keys = OFF` actually takes effect (it is silently ignored inside a
transaction).

### 4. Foreign keys could cascade into `study_sessions`

With foreign keys enabled, renaming or dropping `tasks` rewrites or cascades
into any table referencing it. The rebuild now runs with `PRAGMA foreign_keys =
OFF`, which is the documented procedure for rebuilding a SQLite table, and
`study_sessions` keeps referencing `tasks`.

### 5. `study_sessions` was created by the repository, not the schema

`TaskRepository.__init__` issued DDL on every construction, so the table existed
only if a repository had been built — and the schema file did not describe the
database it was supposed to own.

Both tables and all four indexes now live in `schema.sql`; the repository runs
no DDL at all.

### 6. `updated_at` was written in local time while `created_at` was UTC

`created_at` defaults to `strftime('%Y-%m-%dT%H:%M:%fZ','now')` (UTC, trailing
`Z`) but `update_task` wrote `datetime.now().astimezone().isoformat()` (local, a
numeric offset). Two timestamps on the same row could therefore mean different
instants depending on the time zone they were written in.

`updated_at` is now written as UTC with a `Z` suffix, matching `created_at`.

## Tests added

`tests/test_task_repository.py` (8 cases) and `tests/test_database.py` (4 cases):

- CRUD, filters, delete-missing, reopen persistence.
- `medium` load level stored and read back — the regression for fix 1.
- A legacy database built from the old `high`/`low` DDL is migrated with its
  rows intact, `tasks_before_load_migration` gone, `user_version` bumped, and
  `medium` accepted afterwards.
- Repeated `initialize_database()` calls are a no-op.
- `schema.sql` and the migration's `TASKS_TABLE_SQL` declare the same columns.

```powershell
python -m unittest discover -s tests -v
```

## Data I did not touch

`app/backend/auraplan.sqlite3` holds three real tasks from development. It was
inspected read-only during the review and left exactly as it was; it is now
covered by `.gitignore` so future changes to a user's tasks are not committed.
Move it to the recycle bin yourself if you want a clean first run — the app
recreates the database and the `Default` profile.

## Known limits

- The migration is forward-only; a downgrade would need its own script.
- `study_sessions` is still written only from `TaskRepository` methods that the
  UI does not call yet, so the behavioural-insight feature has storage and
  analysis but no capture screen.

All of the above is now executed: `python -m unittest discover -s tests` runs
68 tests with no failures on Python 3.12.10, and the migration was confirmed on
the real development database.

## This pass — `preferences.py`

Added `app/backend/preferences.py`: a tiny JSON store beside the database that
remembers the theme, today's study minutes, the energy choice and whether spoken
replies are on. It writes through a temporary file and `os.replace`, so a
half-written file can never break startup, and every read is guarded — a missing
or corrupt file just returns defaults. It is storage, so it belongs here rather
than in the UI layer.

## This pass — schema v3 and the data tools

- **Schema version 3** adds `repeat_rule`, `repeat_until` and `series_id` to
  `tasks` with three `ALTER TABLE ... ADD COLUMN` statements, so an existing
  database keeps every row and index. The `series_id` index is created in
  `initialize_database` rather than `schema.sql`: a legacy table reaches that
  script before the column exists, which the first test run caught.
- **`recurrence.py`** validates rules, steps dates (month-end clamps to the last
  valid day), lists occurrences inside a horizon and materialises upcoming
  copies idempotently, keyed by `(series_id, date)`.
- **`history.py`** is the undo stack: labelled closures, bounded at 40.
- **`backup.py`** copies the database with SQLite's backup API once a day into
  `backups/`, keeping seven, writing a temporary file and replacing it.
- **`transfer.py`** exports JSON (every field) or CSV (spreadsheet-friendly) and
  imports through the repository so hand-edited files cannot store broken rows;
  duplicates are skipped by title and deadline.
- **`focus_state.py`** keeps a running session in `ui.json` so a restart
  resumes it, and **`onboarding.py`** seeds two example tasks for a brand-new
  workspace.

Tests: `test_database.py` (still green on the new columns), `test_recurrence.py`
(15), `test_storage_tools.py` (13), `test_history.py` (5), `test_focus_state.py`
(7) including the seed and idle helpers.
