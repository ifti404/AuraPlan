# AuraPlan project guide

AuraPlan is an offline desktop study planner built with Python, PyQt6 and SQLite.
The planner uses deterministic rules for task ranking and scheduling. Vosk provides
optional local speech recognition.

## Source layout

| Location | Responsibility |
| --- | --- |
| `main.py` | Starts the application, configures logging and exposes the voice check. |
| `app/ui/main_window.py` | Startup, profile selection and background voice loading. |
| `app/ui/shell.py` | Navigation, focus sessions, reminders and shared actions. |
| `app/ui/page_*.py` | Today, Week, Tasks, Review and Assistant screens. |
| `app/ui/theme.py`, `icons.py`, `widgets.py` | Shared appearance and controls. |
| `app/backend/` | Task storage, migrations, scheduling, recurrence, history and insights. |
| `app/voices/` | Typed commands, speech recognition and spoken replies. |
| `tests/` | Unit tests and headless interface tests. |

## Data flow

The interface uses the task repository to read and write the active profile's
SQLite database. Scheduling and planning functions use task data and the
student's available time and energy to produce a plan. Focus sessions feed
the Review screen. Assistant commands use the same repository and undo history
as the interface.

Profiles and preferences are stored locally. Source runs keep the default
database beside the backend. Portable builds use the `data` folder beside
the executable. Other packaged runs use the user's Local AppData folder.

## Development

Install the dependencies from `requirements.txt`, then run `python main.py`.
Run tests with `python -m unittest discover -s tests`. See
[BUILDING.md](BUILDING.md) for Windows packaging and [FAQ.md](FAQ.md) for
behavior and planning details.
