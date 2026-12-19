# AuraPlan — full project FAQ

This document answers, in detail, how every part of AuraPlan works: the data model,
the planning maths, the focus timer, the offline assistant, voice in and out,
storage, packaging and the app's known limits. Numbers and rules here are taken
from the current source code, not from earlier drafts.

**Contents**

1. [What AuraPlan is](#1-what-auraplan-is)
2. [Technology and architecture](#2-technology-and-architecture)
3. [Running, building and packaging](#3-running-building-and-packaging)
4. [Startup sequence](#4-startup-sequence)
5. [Data model](#5-data-model)
6. [Adding and editing tasks](#6-adding-and-editing-tasks)
7. [Mental-load classification](#7-mental-load-classification)
8. [Priority scoring](#8-priority-scoring)
9. [Daily schedule](#9-daily-schedule)
10. [Seven-day planner](#10-seven-day-planner)
11. [Clock times and breaks](#11-clock-times-and-breaks)
12. [Focus sessions](#12-focus-sessions)
13. [Review, streaks and pattern analysis](#13-review-streaks-and-pattern-analysis)
14. [The assistant](#14-the-assistant)
15. [Voice input](#15-voice-input)
16. [Spoken replies](#16-spoken-replies)
17. [Reminders](#17-reminders)
18. [Repeating tasks](#18-repeating-tasks)
19. [Undo](#19-undo)
20. [Profiles, storage and logs](#20-profiles-storage-and-logs)
21. [Backups, export and import](#21-backups-export-and-import)
22. [Start with Windows](#22-start-with-windows)
23. [Settings and appearance](#23-settings-and-appearance)
24. [Keyboard shortcuts](#24-keyboard-shortcuts)
25. [Icons and the app mark](#25-icons-and-the-app-mark)
26. [Testing and verification](#26-testing-and-verification)
27. [Troubleshooting](#27-troubleshooting)
28. [Known limits and design decisions](#28-known-limits-and-design-decisions)
29. [Likely evaluation questions](#29-likely-evaluation-questions)
30. [Glossary](#30-glossary)

---

## 1. What AuraPlan is

AuraPlan is a **local, offline desktop study planner** for students. A student
enters tasks with a deadline, an estimated duration and a mental-load level; the
app then answers three questions:

* **"What should I do right now?"** — a ranked, time-budgeted daily schedule.
* **"Will everything fit before the deadline?"** — a seven-day plan with at-risk work.
* **"What did I actually do?"** — focus sessions, a weekly review and simple
  evidence-based observations.

Everything runs on the machine: SQLite storage, rule-based planning, Vosk for
speech recognition and the Windows voice for spoken replies. No account, no
server and no network call is required at any point.

The planner is **deterministic and explainable**. Given the same tasks, time and
energy it always produces the same order, and every score can be broken down
into deadline urgency, load, duration and energy fit.

---

## 2. Technology and architecture

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.12 (64-bit) | Prebuilt Vosk/PyAudio wheels exist for it; no compiler needed |
| Interface | PyQt6 widgets + QSS | Native widgets, HiDPI, one theme sheet for the whole app |
| Storage | SQLite (`schema.sql`) | Single local file, transactional, no server |
| Planning | Pure Python, rule based | Deterministic, testable, explainable |
| Speech in | Vosk (offline Kaldi models) + PyAudio | Works with no internet |
| Speech out | Windows `System.Speech` via PowerShell | No package to install, no cloud voice |
| Packaging | PyInstaller (onedir) + a portable ZIP | Large Vosk model lives beside the EXE |

### Module map

| Area | Files | Responsibility |
|---|---|---|
| Entry point | `main.py` | Import paths, Windows taskbar identity, `--voice-check` |
| Window | `app/ui/main_window.py` | Splash, profile picker, background loading, theme, app icon |
| Shell | `app/ui/shell.py` | Navigation, shared settings, focus timer, undo, reminders, toast |
| Pages | `app/ui/page_today.py`, `page_week.py`, `page_tasks.py`, `page_review.py`, `page_assistant.py` | One file per screen |
| Sheets | `app/ui/task_form.py`, `settings_sheet.py`, `time_tools_sheet.py` | Task editor, settings, timer/stopwatch |
| Kit | `app/ui/theme.py`, `icons.py`, `widgets.py` | Palette, type scale, QSS, glyphs, cards, pills, steppers, toasts |
| Planning | `app/backend/task_classifier.py`, `priority_engine.py`, `scheduler.py`, `planner.py` | Load rules, scoring, daily schedule, weekly plan |
| Time | `app/backend/timeline.py`, `reminders.py` | Clock placement, reminder decisions |
| History | `app/backend/insights.py`, `pattern_analyzer.py` | Daily/weekly numbers, session patterns |
| Data | `app/backend/task_model.py`, `database.py`, `task_repository.py`, `schema.sql` | Dataclass, migrations, validated CRUD |
| Local state | `preferences.py`, `profile_store.py`, `focus_state.py`, `idle.py`, `history.py` | UI settings, profiles, resumable timer, idle time, undo |
| Data tools | `backup.py`, `transfer.py`, `startup.py` | Daily copies, JSON/CSV, Startup shortcut |
| Assistant | `app/voices/assistant.py`, `speech.py` | Command parsing/execution, spoken replies |
| Voice | `app/voices/voice_input.py`, `voice_session.py` | Vosk model, microphone capture, stoppable session |

---

## 3. Running, building and packaging

### From source

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

`main.py` adds `app/backend`, `app/ui` and `app/voices` to `sys.path`, so the
individual modules import by bare name (`import theme`, `from planner import plan_week`).

### The portable build

* `build_windows.ps1` creates a build environment, installs `requirements-build.txt`,
  runs PyInstaller from `AuraPlan.spec`, copies `model\` and the preserved `data\`
  folder next to the EXE, writes `portable.mode`, and calls `make_portable_zip.py`.
* The result is an **onedir** bundle: `dist/AuraPlan/AuraPlan.exe`, `_internal\`
  (Python runtime, Qt plugins, `app/assets`, `schema.sql`), `model\`, `data\`,
  `portable.mode`.
* `dist/AuraPlan-portable.zip` is about 2.78 GiB because it carries the English
  Vosk model (2.7 GB). Model files are **stored** rather than deflated: compressing
  them costs several minutes and saves almost nothing.
* The icon is embedded in the EXE resource as one icon group with seven images
  (16/24/32/48/64/128/256 px), and the same pack is copied into `_internal`.

`python make_icon.py` rebuilds `app/assets/icons/main icon.ico` from
`main icon.png`; see [section 25](#25-icons-and-the-app-mark).

---

## 4. Startup sequence

1. `main.py` redirects missing console streams (a windowed EXE has none) and sets
   a Windows AppUserModelID (`AuraPlan.Desktop`) so the taskbar groups the window
   under the app's own icon instead of Python's.
2. Logging starts and the environment is recorded (`python=… platform=… frozen=… database=…`).
3. `AuraPlanApp` applies the saved theme and interface scale, builds the window,
   installs the app icon and sizes the window to the screen.
4. A splash is shown while `ProfileStore` reads `profiles.json`; the picker is
   shown as soon as that read finishes (no artificial wait), and it is skipped if
   a profile is already opening.
5. Choosing a profile runs `TaskRepository(path)` in a worker thread, then the
   once-a-day database backup, then the PyAudio/Vosk and model-folder checks.
   Each step reports its real percentage and message, and the splash bar only
   moves towards the last reported value — it is a progress display, not an
   animation.
6. A second worker loads the Vosk model; the shell is built and polled for
   results through queues, so the interface never blocks on I/O or model loading.
7. The shell seeds sample tasks on a brand-new workspace, materialises repeating
   tasks, restores a resumable focus session, and shows **Today**.

Any unhandled exception is logged to `logs/auraplan.log` and shown in one dialog
naming that file.

---

## 5. Data model

### `tasks`

| Column | Type / rule | Meaning |
|---|---|---|
| `id` | integer, autoincrement | Primary key |
| `title` | text, non-empty after trimming | What to do |
| `description` | text, default `''` | Notes; also used by the classifier |
| `deadline` | ISO datetime or `NULL` | Due moment (local time, with offset) |
| `estimated_minutes` | integer ≥ 0 | Remaining estimated work |
| `load_level` | `high` / `medium` / `low` | Mental load |
| `status` | `pending` / `in_progress` / `completed` / `cancelled` | Lifecycle |
| `scheduled_date` | ISO date or `NULL` | Reserved; not written by the planner yet |
| `pinned` | 0 or 1 | Student asked for this task to go first |
| `repeat_rule` | `daily` / `weekdays` / `weekly` / `monthly` / `NULL` | Template rule |
| `repeat_until` | ISO datetime or `NULL` | Last allowed occurrence |
| `series_id` | integer or `NULL` | Points at the template task |
| `created_at`, `updated_at` | UTC ISO text | Bookkeeping |

Indexes exist on `deadline`, `status` and `series_id`.

### `study_sessions`

| Column | Meaning |
|---|---|
| `task_id` | Task worked on (`NULL` if later deleted) |
| `energy` | 1–5, the app's Low/Medium/High = 1/3/5 |
| `load_level` | Load of the task at the time |
| `planned_minutes` | Session length the task asked for |
| `actual_minutes` | Minutes actually recorded |
| `completed` | 0/1 — finished vs stopped |
| `perceived_difficulty` | 1–5, optional (import/analysis only) |
| `interrupted` | 0/1 — stopped early or paused |
| `started_at` | When the sitting began |

### Validation

`TaskRepository` validates everything before SQL sees it: titles cannot be blank,
`load_level`/`status` must be in the allowed set, durations non-negative,
`deadline` must parse as ISO, `pinned` must be boolean-ish, `repeat_rule` is
normalised, and unknown fields are rejected. SQL `CHECK` constraints repeat the
same rules so a hand-edited database cannot break the app.

### Migrations

`database.py` keeps `SCHEMA_VERSION = 3` and upgrades in place:

* v1 — `load_level` also accepts `medium`: the table is rebuilt inside a
  transaction (foreign keys off, rename, copy, drop, recreate indexes).
* v2 — `pinned` added with `ALTER TABLE`.
* v3 — `repeat_rule`, `repeat_until`, `series_id` added with `ALTER TABLE`.

No migration deletes task rows.

---

## 6. Adding and editing tasks

The task sheet (`task_form.py`) holds: title, a mini calendar with its own month
header (the pack's arrows sit beside the month name, not at the window edges),
four quick time chips (09:00, 12:00, 18:00, 21:00), a custom `HH:MM` field, a duration stepper
(15-minute steps, 15–600), the load control (**Auto / Low / Medium / High**), a
repeat row, a live preview line, and notes.

* A new task defaults to **tomorrow 18:00, 45 minutes, Auto load**.
* **Auto** runs the classifier on the title and notes every time either changes;
  the preview shows the resulting level, so the choice is never hidden.
* **Save** requires a title; the deadline is built from the chosen date and time
  with the local timezone. If the repository rejects the row, the sheet shows the
  message and stays open.
* Editing keeps every other field; **Pin/Unpin** toggles `pinned`; **Delete**
  asks for confirmation.
* Completion is a toggle on any task tile, in the sheet, or through the assistant.

Every save triggers `materialize_repeats()` so a new repeating task immediately
creates its upcoming copies.

---

## 7. Mental-load classification

`task_classifier.classify_task_detail(title, description, estimated_minutes, default)`
returns `{level, confidence, reason}` using fixed keyword groups:

* **High:** essay, research, analysis, proof, derivation, exam, study for,
  programming, coding, design, presentation, project, thesis, report, problem set,
  calculus, lab, algorithm, debug, solve, write, draft, outline, revise, memorize,
  chapter, case study, midterm, final, quiz prep…
* **Medium:** read, study, summarize, practice, prepare, worksheet, take notes,
  study guide, discussion, language exercise.
* **Low:** review notes, flashcards, organize, format, submit, upload, email,
  print, citation, bibliography, proofread, copy, schedule, tidy, download,
  register, book, reply.

Rules that matter in practice:

1. Matching is whole-word or whole-phrase, with an optional plural `s`, so
   `exam` does not match `examined`.
2. When a longer matched phrase contains a shorter one (`study guide` vs `study`),
   the longer, more specific phrase wins and the shorter is dropped.
3. Title matches weigh double; description matches that are not already in the
   title weigh once. A matched phrase counts 2, a single word 1.
4. High wins when `high ≥ medium` and `high ≥ low − 1`; low wins when
   `low > high + 1` and `low ≥ medium`; mixed evidence becomes **medium**.
5. With no keywords, duration is weak evidence: **≥ 90 min → high**,
   **≥ 45 min → medium**, otherwise the caller's default (the form uses medium,
   the library default is low).
6. `confidence` is a rule label (`high`/`medium`/`low`), **not** a probability.

Examples: "Write history essay" → high (matches: essay, write). "Study guide for
biology" → medium (the phrase beats the word "study"). "Upload lab report" → low
(upload) versus high (lab, report) — the weights decide. "Clean desk for 120
minutes" → high by the duration fallback, confidence low.

---

## 8. Priority scoring

`priority_engine.score_breakdown(task, now, energy, study_start, study_end)`
returns `score`, `urgency`, `reasons`, `at_risk`, `hours_left`,
`study_hours_left`, `slack_hours`. Finished and cancelled tasks score `-inf`.

### Slack, not just the deadline

```
usable_hours   = hours between now and the deadline that fall inside the study window
slack          = usable_hours − estimated_minutes / 60
```

The study window defaults to **08:00–23:00** and is currently fixed. Time
between 23:00 and 08:00 does not count, so a 4-hour task due at 08:00 tomorrow is
**not** comfortable at 23:00 tonight: it has one usable hour and a slack of −3.

### Urgency bands

| Condition | Urgency |
|---|---:|
| Overdue (`hours_left < 0`) | `125 + min(24, overdue_hours / 24)` |
| Cannot finish (`slack < 0`) | `113 + min(8, −slack)` |
| `slack ≤ 24 h` | `100 + (24 − slack) / 24 × 12` |
| `slack ≤ 72 h` | `70 + (72 − slack) / 48 × 30` |
| `slack ≤ 168 h` | `35 + (168 − slack) / 96 × 35` |
| `slack > 168 h` | `max(0, 35 − (slack − 168) / 168 × 10)` |
| No deadline | `0` |

### Additions and adjustments

| Component | Points |
|---|---|
| Load: high / medium / low | 16 / 11 / 6 |
| Duration | `min(minutes, 240) / 60 × 2` (capped at 8) |
| Already `in_progress` | +8 |
| High load at energy 1 / 2 / ≥4 | −12 / −7 / +3 |
| Medium load at energy 1 / 2 / ≥4 | −5 / −2 / +1 |
| Low load at energy ≤ 2 | +4 |

Energy is an integer: **Low = 1, Medium = 3, High = 5**.

### At risk

A task is flagged `at_risk` when it is overdue, when the estimate no longer fits
before the deadline (`slack < 0`), or when slack is **≤ 6 hours** inside the
24-hour band. This flag drives the "needs more time" banner and the week page.

### Worked example

High-load 90-minute task, due in 6 hours, energy Medium (3), both timestamps well
inside the study window:

* usable hours = 6, slack = 6 − 1.5 = **4.5 h**
* urgency = `100 + (24 − 4.5) / 24 × 12` = **109.75**
* load **16**, duration `1.5 × 2` = **3**, energy/status **0**
* **score = 128.75**, `at_risk = True` (slack ≤ 6)

### Ordering key

`ordering_key()` is shared by the daily scheduler and the week planner:

1. **Pinned tasks always come first** (rank 0 before rank 1).
2. Inside 48 hours, **smallest slack first** — the duration bonus can never let a
   longer, later task jump a nearer deadline.
3. Outside that window, **highest score first**.
4. Ties fall back to the task id/title, so ordering is stable.

---

## 9. Daily schedule

`scheduler.generate_schedule(tasks, available_minutes, energy, now, allow_partial,
study_start, study_end)`:

1. Drop completed/cancelled tasks and score the rest.
2. Sort with the ordering key above.
3. **Allocate:** a task that fits whole takes its full estimate; otherwise, if it
   is **urgent (≤ 48 h)** and at least **20 minutes** remain, it takes a
   **partial** block and is marked at risk; otherwise it is deferred and the loop
   continues, so a shorter task can still use the leftover time.
4. **Sequence** the chosen tasks for doing: pinned first, then anything due within
   **24 hours**, then energy fit (high energy → heavy work first; low energy →
   light work first; medium → score order), then score.
5. Assign sequential `start_offset_minutes` and return
   `{scheduled, deferred, at_risk, available_minutes, remaining_minutes, energy}`.

Each scheduled item keeps its original fields plus `priority_score`,
`study_hours_left`, `scheduled_minutes`, `partial`, `reason` (a readable sentence
built from the scoring reasons) and `start_offset_minutes`.

The study budget comes from the Today page stepper (**15–720 min**, default 180,
+30 min steps) and is saved in `ui.json`. Values above 6 hours ask for
confirmation first; declining restores the old number.

The plan is generated on demand — it does not reserve calendar events.

---

## 10. Seven-day planner

`planner.plan_week()` answers "will it all fit, and when?". Defaults: 7 days,
180 minutes per day, sessions capped at **90 minutes**, floor of **20 minutes**
before it will take a sliver.

* Each day is scored at that day's 08:00 (today uses the current time).
* A task is eligible until its **deadline day**; overdue work stays eligible so it
  can appear as late work.
* Long tasks are split across days **and within a day** (repeated passes), so a day
  is only left partly empty when nothing remains to schedule.
* Blocks carry `minutes`, `part`, `parts`, `load_level`, `deadline` and a reason.
* At the end, leftover work is reported as **at_risk** (deadline inside the
  horizon) or **late** (deadline already passed), with `short_minutes`.
* `daily_minutes` and `energy` may be a single value or one per day.

The result is a proposal only; nothing is written to the database. There is a
`scheduled_date` column reserved for saving plans, but the interface does not use
it yet.

---

## 11. Clock times and breaks

`timeline.build_day(scheduled, start, break_minutes, now)` turns durations into
real times:

* The day starts at the given start time (Today passes the study window start,
  i.e. 08:00); the default is 09:00.
* The first block never begins in the past: it is pushed to the next
  **5-minute** mark, and to the day start if that is later.
* Blocks are separated by **10 minutes**.
* Each block gains `start`/`end` (`"14:05"`), `start_iso`/`end_iso` and
  `starts_at`/`ends_at` datetimes.

Today also shows "starts in N min" when the next block begins within 90 minutes.

---

## 12. Focus sessions

**Start** (Today hero, a task sheet, or "start focus") sets
`{task, started, session_started, elapsed, paused, auto_paused, planned}`, where
`planned` is the task's estimate (at least 1 minute). The task is marked
`in_progress` and an undo entry is pushed.

**Countdown** = `planned × 60 − seconds elapsed`, refreshed every second as
`MM:SS`. Elapsed time is the sum of completed stretches plus the current run.

**Pausing**

* The Pause button pauses manually and stores the elapsed seconds.
* The timer also pauses itself after **240 seconds** with no keyboard or mouse
  input (`idle.py` uses `GetLastInputInfo`), and resumes only sessions that were
  **auto-paused**, once input returns. A pause you chose stays until you resume.
* Idle is capped at the time since the session started, so a computer that was
  untouched for hours before the timer began does not pause a fresh session.

**Restarts:** the state is written to `ui.json` on start/pause/resume/stop. On
launch, a session is restored if it started **today** and is at most **6 hours**
old; otherwise it is discarded.

**Finish vs Stop**

* *Finish*: a sitting of at least one minute is recorded, the task becomes
  **completed**, and its estimate is reduced by the minutes spent
  (`max(0, estimate − minutes)`).
* *Stop*: the sitting is recorded as interrupted, the estimate is reduced the
  same way, and `in_progress` returns to `pending`.

A study session row records `energy` (1/3/5), the task's load, planned and actual
minutes, `completed`, `interrupted` and the session's start time. Actual minutes
are `min(planned, floor(seconds / 60))`. A sitting shorter than a full minute is
**not recorded at all**: the timer closes, the task's estimate is left unchanged,
and the toast says nothing was recorded. Rounding up used to let a repeated
start/stop add minutes that were never studied. Finishing is undoable.

There is one focus session at a time; starting another asks you to finish the
current one first.

---

## 13. Review, streaks and pattern analysis

`insights.week_overview(sessions, tasks, today, days=7)` produces:

| Number | Meaning |
|---|---|
| `minutes` | Total recorded minutes in the window |
| `per_day` | Minutes for each of the last 7 days (oldest first) |
| `sittings` | Number of recorded sessions in the window |
| `average_minutes` | Mean length of a session |
| `planned_minutes` | Sum of estimates of tasks with a deadline inside the window (an honest proxy for intent) |
| `finished_tasks` | Completed tasks in that set |
| `active_days` | Days with at least one session |
| `best_hours` | Top three clock hours by recorded minutes |

`streak()` counts consecutive days with a session, ending today (or yesterday if
today has none yet). Today shows studied minutes, open tasks and the streak.

`pattern_analyzer.analyze_patterns(sessions, min_sessions=4)` may report up to six
observations, each requiring at least **four** matching sessions and quoting its
evidence count:

1. Medium-load tasks often completed at low energy.
2. High-energy sessions often left unfinished (≥ 60 %).
3. Difficult tasks completed more often than easy ones (≥ 20 percentage points).
4. Demanding tasks completed more often in the morning.
5. Actual duration usually far below planned (< 75 %).
6. (Each finding carries `samples` and a `confidence` of low/medium/high by count.)

Today shows the first available observation; the Review page shows the numbers
themselves. These are **evidence counts, not a trained model**.

---

## 14. The assistant

The assistant is a deterministic command interpreter, not a language model.

### Pipeline

```
text (typed or transcribed)
  → Assistant.handle()
      → pending numbered choice? resolve it
      → split_commands(): several commands in one sentence?
      → interpret(): sentence → Command(intent, params)
      → _do_<intent>(): perform it through TaskRepository
  → Reply(message, speech, action, changed, kind, speech_kind)
  → AssistantPage prints it, Shell.speak() may read it, Shell.handle_action() applies it
```

### What it understands

| Intent | Examples |
|---|---|
| `add_task` | "add essay tomorrow for 90 minutes", "remind me to email the tutor at 5pm", "read chapter 4 tomorrow", "add gym every monday" |
| `complete_task` | "finish chemistry lab", "mark essay as done", "essay is finished" |
| `pin_task` / `unpin_task` | "pin essay", "release essay" |
| `start_focus` | "start focus", "start focus on physics" |
| `stop_focus` | "stop", "I'm done", "end session" |
| `query_next` | "what's next", "what should I study" |
| `query_today` | "what's due today", "anything left today" |
| `query_week` | "this week", "next 7 days" |
| `query_overdue` | "what's overdue", "anything late" |
| `query_stats` | "how many tasks", "how am I doing", "streak" |
| `query_review` | "review my week", "how was my week" |
| `set_time` | "I have two hours", "set study time to 90 minutes" |
| `set_energy` | "I'm tired", "I feel great" |
| `navigate` | "open tasks", "go to week" |
| `undo` | "undo", "take that back" |
| `help` | "help", "what can you do" |
| `chat` | greetings, thanks, "who are you", a joke, "I'm stressed" |

### Parsing details

* **Durations:** "90 minutes", "two hours", "an hour and a half" (90),
  "half an hour" (30), "a couple of hours" (120), "a few hours" (180), "45m".
* **Dates:** today, tomorrow, day after tomorrow, next week, "in 3 days",
  weekdays ("friday", "next friday"), "on the 12th", "jan 5" (rolls to next year
  if past), plus "tonight", "noon", "this evening", and clock times
  ("at 9pm", "at 17:30").
* **Defaults when a detail is missing:** deadline = tomorrow 18:00, duration =
  45 minutes, load = classifier result.
* **Repeat words** become `daily`, `weekdays`, `weekly`, `monthly`
  ("every tuesday" keeps the weekday as the deadline).
* **Several commands:** "add essay tomorrow and finish lab" is only split when
  *every* part looks like a command and is understood; otherwise it stays one
  sentence, so "for mom and dad" never becomes two tasks.
* **Title matching:** exact title wins; otherwise a fuzzy ratio (difflib) is
  boosted for containment and shared words; below 0.45 nothing matches. If two
  candidates are within 0.10 of each other the assistant asks
  "Which one — 1) … 2) …" and accepts "1", "the second one", up to four.
* **Unknown input:** it offers the closest example ("did you mean …?") rather
  than guessing an action.

### Effects

`Reply.action` is what changes the rest of the app: `navigate`, `refresh`,
`minutes`, `energy`, `focus` (task id), `focus_next`, `stop_focus`. The page
performs it through `Shell.handle_action`. Assistant changes push undo entries
just like button clicks.

---

## 15. Voice input

* **Requirement:** a Vosk model folder. AuraPlan checks that the folder exists and
  is non-empty and that `am/final.mdl`, `conf/model.conf` and `graph/HCLG.fst`
  exist. If not, the app still runs and voice reports why it is unavailable.
* **Where it looks:** in the portable build, `model\` beside `AuraPlan.exe`
  (falling back to the copy inside the bundle); from source, `./model`.
* **Loading:** Vosk registration and the model load run in a background thread
  after the workspace opens, so startup is not delayed. The microphone turns
  available when it finishes.
* **Capture:** PyAudio at **16 kHz, mono, 16-bit**, 4000-frame chunks; Vosk's
  `KaldiRecognizer` consumes them and emits phrases when it detects silence.
* **End of utterance:** a completed phrase ends the interaction automatically, so
  one sentence is one command without a second click. The Stop button (the same
  orb) ends it early, and the last partial phrase is still included.
* **Result:** the transcript goes straight into the assistant, exactly like typed
  text.
* **Errors** (no model, no PyAudio, microphone busy or permission denied) appear
  in the assistant's status line as a toast and in the log; the rest of the app is
  unaffected.
* **Privacy:** audio never leaves the machine.

`AuraPlan.exe --voice-check` is a self-check for packaged builds: it opens the
first profile, loads the model, builds a recognizer and prints `VOICE CHECK OK`
(exit code 0), logging each step.

---

## 16. Spoken replies

`Speech.Speaker` keeps **one** PowerShell process alive running
`System.Speech.Synthesis.SpeechSynthesizer`, fed with one reply per line over
stdin (UTF-8 forced so curly quotes and ellipses are not garbled). A worker thread
writes to it, so the interface never waits for a sentence to finish. Replies are
capped at 400 characters.

Three modes, stored in `ui.json`:

* **Off** — nothing is spoken; voice input still works.
* **Answers** — only informational replies are read; confirmations of actions
  (task added, session saved) stay silent.
* **Everything** — every reply is spoken.

On non-Windows systems it falls back to `say`/`espeak` when installed. The
microphone-page speaker button mutes/unmutes quickly.

---

## 17. Reminders

The shell polls every 60 seconds (first check 12 s after launch, and only when
reminders are on):

* **Starting now** — a planned block begins within **10 minutes**.
* **Due soon** — a task's deadline is within **60 minutes**.
* **Overdue** — a deadline has passed (included by default).

Each reminder has a stable key (task/block id plus due date or start time) and is
raised **at most once per day**: the engine clears its "seen" set when the date
changes. At most two are shown per poll, as toasts and — if speech is enabled —
read aloud. Reminders are in-app only; the app does not create Windows
notifications.

---

## 18. Repeating tasks

* A task with `repeat_rule` and no `series_id` is a **template**. The template is
  also its own first occurrence.
* `materialize()` runs at startup and after every save: it creates occurrences for
  the next **14 days** (hard cap 60) and skips any `(template id, date)` that
  already exists — including **completed** copies, so finishing today's occurrence
  and restarting never brings it back.
* Rules: `daily`, `weekdays` (skips Saturday/Sunday), `weekly`, `monthly` (clamps
  to the last valid day, e.g. 31 January → 28/29 February).
* Occurrences are ordinary tasks: editing or completing one never changes the
  template.
* `repeat_until` limits the series; a date-only limit includes that whole day.

---

## 19. Undo

`history.UndoStack` keeps the last **40** labelled actions, newest last.
`Ctrl+Z`, the "undo" voice command and any future UI entry call the same
`Shell.undo()`.

It covers creating, editing, completing, reopening, deleting and pinning tasks,
finishing a focus session (restoring status and estimate), and every assistant
action (which pushes its own inverse). Each undo shows a toast ("Undid adding
'essay'") and refreshes the current page.

---

## 20. Profiles, storage and logs

### Where files live

| Mode | Database | Everything else |
|---|---|---|
| Source run | `app/backend/auraplan.sqlite3` | same folder |
| Installed EXE | `%LOCALAPPDATA%\AuraPlan\auraplan.sqlite3` | same folder |
| Portable ZIP | `data\auraplan.sqlite3` beside the EXE (marker: `portable.mode`) | same folder |

Beside the database: `ui.json` (preferences and the resumable focus session),
`profiles.json`, `profiles/<id>/auraplan.sqlite3` for extra profiles,
`backups/auraplan-YYYY-MM-DD.sqlite3`, and `logs/auraplan.log`
(rotating: 1 MB × 3 files).

### Profiles

A profile is a **local namespace**, not an account: a name, an id and its own
database. `profiles.json` is written to a temporary file and atomically replaced.
The built-in **Default** profile points at the original database; new profiles get
`profiles/<uuid>/auraplan.sqlite3`. There is no password and no encryption — this
is data separation, not security.

### First run

A new workspace receives two sample tasks ("Read the AuraPlan guide",
"Plan this week") so the planner has something to show; they can be edited or
deleted like any other task.

---

## 21. Backups, export and import

* **Backups:** taken once per day when a profile opens, using SQLite's backup API
  (safe while the database is in use), written to a temporary name and then
  renamed. The last **7** are kept. "Back up now" in Settings forces today's copy.
* **Export:** JSON (`format: auraplan.tasks`, version 1) with every task field, or
  CSV with the spreadsheet-friendly subset (title, description, deadline, minutes,
  load, status, pinned, repeat).
* **Import:** JSON or CSV. Every row goes through repository validation; rows are
  skipped as duplicates when the same **title + deadline** already exists;
  malformed rows are counted as invalid rather than aborting the import. Settings
  reports created / skipped counts.

---

## 22. Start with Windows

`startup.py` writes `AuraPlan.lnk` into the user's Startup folder
(`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`) through
`WScript.Shell`, pointing at the EXE (or `pythonw.exe main.py` in a source run) and
using the app icon. Disabling deletes the shortcut. On other platforms the toggle
reports that the feature is Windows-only instead of failing.

---

## 23. Settings and appearance

Settings (gear button or `Ctrl+,`) contains:

| Section | Options |
|---|---|
| Appearance | Theme **Dark / Light** (instant), **Reduce motion** on/off, **Interface scale** Auto/100 %/125 %/150 %/200 % |
| Assistant | **Spoken replies** Off / Answers / Everything, **Reminders** on/off |
| Startup | **Start with Windows** on/off |
| Your data | **Back up now**, **Export**, **Import**, plus the live data/backup paths |

Theme and scale are applied by rebuilding the shell, so the open page and the
assistant history survive the switch. Interface scale multiplies the app's own
`px()` helper on top of Qt's HiDPI handling; it does not require a restart because
the window is rebuilt.

---

## 24. Keyboard shortcuts

| Keys | Action |
|---|---|
| `Ctrl+1` … `Ctrl+5` | Today, Week, Tasks, Review, Assistant |
| `Ctrl+N` | New task |
| `Ctrl+K` | Assistant |
| `Ctrl+F` | Tasks |
| `Ctrl+Z` | Undo the last change |
| `Ctrl+,` | Settings |

---

## 25. Icons and the app mark

* **In-app glyphs** are drawn with `QPainter` (`icons.paint`), so they stay crisp
  at any scale and follow the theme colour. When the installed art pack has a
  matching PNG, it is used instead and tinted: `icons.asset_pixmap()` re-colours
  the alpha channel, and `icons.qss_asset()` writes tinted copies to a temporary
  folder because Qt style sheets cannot tint images.
* The pack maps semantic names: `spark` → `ai voice bubble.png`,
  `chevron_left`/`chevron_right` → the supplied arrows, `warning` → `warning.png`,
  `mic` → `voice record.png`, and so on.
* The assistant orb draws that same `ai voice bubble.png` tinted inside its core;
  it no longer paints a microphone glyph. The orb's glow, pulsing ring and the
  thinking arc are still drawn in code because they animate.
* The task sheet's calendar keeps Qt's month grid but owns its header: the two
  arrow buttons use the pack's arrow art (tinted, so they are visible in both
  themes without hovering) and sit next to the month name.
* The six-hour confirmation and the delete confirmation use `ConfirmDialog`, the
  app's own sheet, instead of a native message box.
* **Application icon:** `icons.app_icon()` builds one `QIcon` from
  `main icon.ico` (seven sizes) plus the master PNG, and is set on both the
  `QApplication` and the window; `main.py` also sets the AppUserModelID so Windows
  groups the taskbar button under AuraPlan.
* `make_icon.py` regenerates the `.ico` from `main icon.png`: the artwork is placed
  on a light-green plate (`#A5D6A7`) with dark ink (`#173A1B`), thickened slightly
  at 48 px and below. The plate matters: the original artwork is thin black line
  art on transparency, which is effectively invisible on a dark taskbar.
* `LogoMark` (sidebar and splash) paints the same mark tinted with the theme's text
  colour on an accent-soft plate, so it is visible in both themes.

---

## 26. Testing and verification

* **Unit/UI tests:** `python -m unittest discover -s tests` — 224 tests covering the
  database and migrations, repository validation, classifier, priority maths,
  scheduler, planner, recurrence, assistant parsing and execution, insights,
  backup/transfer, focus state, timer tools, theme/icon assets and shell smoke
  behaviour. Run them with `QT_QPA_PLATFORM=offscreen` on a headless machine.
* **Build check:** `python -m compileall app main.py make_icon.py`.
* **Packaged voice check:** `dist\AuraPlan\AuraPlan.exe --voice-check` (exit 0 plus
  `VOICE CHECK OK` in `data\logs\auraplan.log`).
* **Logs:** every launch records the environment, the model path and any warnings;
  crashes are logged with a traceback before one dialog appears.

---

## 27. Troubleshooting

**"Voice unavailable"**
The model folder or the audio runtime is missing. Check `model\am\final.mdl`,
`model\conf\model.conf`, `model\graph\HCLG.fst`; run `--voice-check`; read
`logs/auraplan.log`. Typing commands still works.

**"Could not open microphone"**
Another application may hold the device, permissions may be denied, or 16 kHz mono
may be unsupported. `voice_input.py` can list input devices (`--list-devices`) when
run with `app/backend` and `app/voices` on `sys.path`.

**The timer paused itself**
No keyboard/mouse input for 4 minutes pauses it; any input resumes an automatic
pause. A manual pause stays paused until you press Resume.

**The assistant picked the wrong task**
It asks "which one?" when two titles are close; answer "1" or "the second one".
Otherwise use words closer to the title, or pin the task.

**"Tab is due" but I have time**
Urgency uses **study-window** hours (08:00–23:00), not clock hours, so overnight
time is not credited.

**My 6-hour plan got a warning**
Budgets above 360 minutes ask for confirmation; declining keeps the previous value.

**Import says some rows were skipped**
They had the same title and deadline as an existing task.

**Where is my data?**
The path is printed in Settings under "Your data"; see
[section 20](#20-profiles-storage-and-logs).

**How do I start over?**
Delete the SQLite file (and `ui.json` if you also want defaults back) while the app
is closed — the schema is recreated on the next launch.

**The EXE icon looks blank or small**
`python make_icon.py` rebuilds the seven-size ICO; the EXE resource is written from
it at build time.

---

## 28. Known limits and design decisions

* **No cloud, accounts or sync.** Everything is local; profile databases are not
  encrypted.
* **No passive tracking.** Time is recorded only from a focus session you start.
* **No trained ML.** The classifier and planner are rules; Vosk is the only
  pretrained model and it only does speech recognition.
* **Study window fixed at 08:00–23:00.** It affects slack and the first block time
  but is not exposed in Settings.
* **`scheduled_date` is unused.** Planner output is a proposal, never saved.
* **`in_progress` is transient** — set when a session starts and cleared when it is
  stopped; only completing a task finishes it.
* **Reminders are in-app toasts**, not operating-system notifications.
* **One focus session at a time.**
* **Onedir packaging** was chosen over one-file because the Vosk model must sit in
  a real folder beside the EXE, and one-file extraction of 2.7 GB per launch would
  be impractical.
* **Deterministic by design:** identical inputs give identical plans, which makes
  the behaviour testable and explainable in a viva.

---

## 29. Likely evaluation questions

**Is this AI?**
The planning is deterministic rules; the only machine-learning component is the
pretrained Vosk speech model, used locally for recognition.

**Why slack instead of deadline?**
A 4-hour task due in 5 hours is far more urgent than a 20-minute task due in 5
hours. Slack (usable time minus work left) captures that; the deadline alone does
not.

**Why count only study hours?**
A deadline at 08:00 tomorrow looks comfortable if you count 20 clock hours, but
almost none of them are usable at night.

**Why does energy adjust rather than override?**
Energy re-orders work of similar urgency; it cannot hide an overdue task.

**Why partial blocks?**
If an urgent task does not fit, showing the 20+ minutes that do fit is more useful
than silently deferring it.

**How is accuracy measured?**
It is not a prediction model, so there is no calibrated accuracy. The app instead
records real sessions and reports evidence counts (planned vs actual, completion
rates), which the review page and pattern analyzer surface.

**Why no database server?**
A student's planner must work offline on one machine; SQLite gives transactions
and indexes with zero setup.

**What happens if the model is missing?**
Everything except microphone input still works; the assistant accepts typed
commands and the status line explains why voice is off.

---

## 30. Glossary

| Term | Meaning |
|---|---|
| **Slack** | Usable study hours until the deadline minus the estimated work |
| **Study window** | The daily hours that count as usable (08:00–23:00) |
| **Load** | Mental demand: high / medium / low |
| **Energy** | The student's chosen level, mapped to 1 / 3 / 5 |
| **Urgent** | Due or overdue within 48 hours (used by the scheduler and planner) |
| **At risk** | Overdue, not enough time left, or slack ≤ 6 hours |
| **Partial block** | A sanctioned shorter sitting for an urgent task that does not fit |
| **Template** | A task carrying a repeat rule, with no `series_id` |
| **Occurrence** | A generated copy of a template with `series_id` set |
| **Focus session** | A timed sitting recorded to `study_sessions` |
| **Toast** | The small in-app notification |
| **Portable mode** | `portable.mode` beside the EXE → data stays in `data\` |
