<div align="center">

<img src="app/assets/icons/main%20icon.png" width="88" alt="AuraPlan icon">

# AuraPlan

**An offline study planner that helps you decide what to work on next — and tracks your focus.**

Plan around deadlines, effort and energy. Focus with a timer that detects when you
step away. Review how your week actually went, not just how you planned it.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/Interface-PyQt6-41CD52?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
[![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)](https://sqlite.org/)
[![Offline](https://img.shields.io/badge/Network-none%20required-2E7D32)](#privacy)
[![Tests](https://img.shields.io/badge/tests-unittest-2E7D32)](#tests)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](#quick-start)

[Quick start](#quick-start) · [Screens](#screens) · [Features](#what-it-does) · [Demo data](#demo-database) · [Docs](#documentation)

</div>

---

## Screens

<table>
<tr>
<td width="50%"><img src="docs/screenshots/today.png" alt="Today: one block at a time, study budget and energy"><br><sub><b>Today</b> — the next block, the time it takes, and one button to start.</sub></td>
<td width="50%"><img src="docs/screenshots/week.png" alt="Week: seven days with study meters and per-day blocks"><br><sub><b>Week</b> — what fits each day, and what cannot fit before its deadline.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/tasks.png" alt="Tasks: every task with load, estimate and deadline"><br><sub><b>Tasks</b> — every task, searchable, with load, estimate and due date.</sub></td>
<td width="50%"><img src="docs/screenshots/review.png" alt="Review: minutes per day, best hours and finished work"><br><sub><b>Review</b> — minutes per day, your best hours, and planned versus finished.</sub></td>
</tr>
</table>

<div align="center">
<img src="docs/screenshots/assistant.png" width="760" alt="Assistant: offline voice and typed commands"><br>
<sub><b>Assistant</b> — add, finish, pin and find tasks by voice or typing, fully offline.</sub>
</div>

## What it does

### Plan the work
- **Deadline-aware scheduling** — tasks are ranked by urgency, effort and your current
  energy, then placed into real clock times (`14:05–14:50`, not “45 minutes”).
- **A realistic weekly plan** — the next seven days are planned together, and work
  that cannot fit before its deadline is flagged instead of silently dropped.
- **Repeating tasks** — daily, weekdays, weekly or monthly; the next two weeks create
  themselves when the app opens.
- **Pinning and splitting** — keep an important task at the front, and let long work
  continue across days.

### Focus on one thing
- **A real focus timer** — pause, resume, and automatic pause after four idle minutes.
- **Accurate session records** — a sitting shorter than a minute is not counted, and minutes are
  floored, never rounded up, keeping your records accurate.
- **Session history** — every sitting stores length, energy, load and whether it finished.

### Learn from the week
- **Review screen** — minutes per day, sessions, average sitting, best hours and how much
  of the plan became finished work.
- **Local patterns** — once a few sessions exist, AuraPlan points out what you actually
  finish when energy is low.

### Stay in flow
- **Undo anything** — including a change the assistant made with your voice.
- **Profiles** — separate local workspaces on one computer, with a profile picker.
- **Reminders** — due dates and the next block, while the app is open.
- **Light and dark themes**, reduced motion, and an interface scale from Auto to 200%.
- **Your own icon pack** — supported PNGs in `app/assets/icons` can be replaced
  to customize the interface.

## Quick start

AuraPlan is a local desktop app for **Windows** (Python 3.12, 64-bit, recommended).
For the source ZIP, extract it and open PowerShell in the extracted `AuraPlan`
folder. Then run the commands below starting with `python -m venv .venv`.

```powershell
git clone https://github.com/ifti404/AuraPlan.git
cd AuraPlan

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

python main.py
```

Data is created on first run at `app/backend/auraplan.sqlite3`.

> **No voice model?** AuraPlan still starts. The assistant keeps working by typing, and
> the only missing piece is the microphone. See [Voice](#voice-optional).

## Login and profiles

AuraPlan uses local profiles and requires no username or password. On startup,
select **Default** in the profile picker or create a profile with your name.
Each profile has its own local workspace. No account or internet connection is
required to open it.

## Voice (optional)

Recognition is offline through [Vosk](https://alphacephei.com/vosk/) and needs a model
that is too large for the repository.

1. Download an English model from [alphacephei.com/vosk/models](https://alphacephei.com/vosk/models)
   (`vosk-model-small-en-us` is enough).
2. Extract it and rename the folder to `model`, so these exist in the project root:
   `model/am/final.mdl`, `model/conf/model.conf`, and either
   `model/graph/HCLG.fst` or both `model/graph/HCLr.fst` and
   `model/graph/Gr.fst`.
3. Restart AuraPlan. The model loads in the background; the orb becomes active when ready.

If the supplied full model fails to load on Windows, try a copy without its
optional `rnnlm` directory. The portable build omits this directory from the
source model because it failed to load with the Windows Vosk runtime in testing.

Try saying — or typing — any of these:

```text
add essay tomorrow for 90 minutes
finish chemistry lab
what's next?
i have two hours
```

Replies are spoken through the voice already installed on Windows. Settings controls
whether AuraPlan is silent, answers only, or speaks everything.

## Demo database

Want to explore a populated plan instead of starting with an empty database? A sample database is included in
[`demo/AuraPlan-demo.sqlite3`](demo/AuraPlan-demo.sqlite3):

- 108 tasks across pending, in-progress, completed and cancelled, with notes and pins
- six repeating series (daily, weekdays, weekly) and a cancelled-task sample
- 145 focus sessions over ten weeks, a 15-day current streak and 113 hours studied

The dates are anchored to the day the database was built, so the plan, the streak
and the review charts look current when you open them.

To use it, close AuraPlan and copy it over the source-run database (back yours up first):

```powershell
copy demo\AuraPlan-demo.sqlite3 app\backend\auraplan.sqlite3
```

For the portable build, copy it to `data\auraplan.sqlite3` beside `AuraPlan.exe`.
The demo is a normal AuraPlan database: nothing is special-cased.

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| `Ctrl+1` … `Ctrl+5` | Today · Week · Tasks · Review · Assistant |
| `Ctrl+N` | New task |
| `Ctrl+K` | Assistant |
| `Ctrl+F` | Tasks |
| `Ctrl+Z` | Undo the last change |
| `Ctrl+,` | Settings |

## Your data

Everything stays local. No account, cloud AI or network connection is required.

| Run | Database |
| --- | --- |
| From source | `app/backend/auraplan.sqlite3` |
| Installed build | `%LOCALAPPDATA%\AuraPlan\auraplan.sqlite3` |
| Portable build | `data\auraplan.sqlite3` beside `AuraPlan.exe` |

A daily backup is written to `backups/` beside the database and the last seven are kept.
Settings can also export JSON (every field) or CSV, import it back, and start AuraPlan
with Windows.

## Technology

| Layer | Choice |
| --- | --- |
| Language | Python 3.12 |
| Interface | PyQt6 widgets, QSS theming, automatic HiDPI plus an extra interface scale |
| Storage | SQLite (`tasks`, `study_sessions`; schema version 3 with migrations) |
| Scheduling | Deterministic local rules — no model, no service |
| Voice | Vosk for recognition, Windows `System.Speech` for spoken replies |

## Project structure

```text
AuraPlan/
├─ main.py                  entry point, logging and crash hooks
├─ app/
│  ├─ backend/              tasks, scheduler, planner, insights, storage, backup
│  ├─ ui/                   shell, five screens, widgets, theme, icons, task form
│  ├─ voices/               assistant, speech output, microphone input
│  └─ assets/icons/         replaceable icon pack and app icon
├─ demo/                    filled demo database
├─ docs/screenshots/        the images in this README
├─ tests/                   unit and headless-UI tests
├─ FAQ.md                   every behaviour explained in depth
└─ PROJECT_GUIDE.md         architecture, decisions and editor notes
```

## Tests

```powershell
python -m unittest discover -s tests
```

Tests cover storage and migrations, classification, priority, scheduling, the week
planner, recurrence, reminders, focus state, history/undo, backups and transfer, the
assistant commands, insights, and every screen and sheet built headlessly.

## Build a portable app

```powershell
python -m pip install -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

`dist\AuraPlan\AuraPlan.exe` runs without Python installed. `make_portable_zip.py` packs
the folder for a USB stick; the portable build stores its data in `data\` beside the exe.
See [BUILDING.md](BUILDING.md) for the full checklist, including the voice model.

## Documentation

- **[FAQ.md](FAQ.md)** — planning maths, focus rules, voice commands, storage, packaging.
- **[PROJECT_GUIDE.md](PROJECT_GUIDE.md)** — architecture and design decisions.
- **[app/assets/icons/README.md](app/assets/icons/README.md)** — how the icon pack works.

## Privacy

AuraPlan never sends task data anywhere. Speech recognition and speech output run on the
device; the only optional download is the Vosk model you install yourself.

## Contributing

Bug reports and suggestions are welcome. Please open an issue before making substantial
changes, keep the test suite passing, and test the app on Windows.

## License

No license has been selected yet. Until one is added, all rights are reserved by the
project authors.

<div align="center"><sub>Built with Python, PyQt6 and SQLite. Your plan stays on your computer.</sub></div>
