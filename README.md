# Beta — interface

## Frontend polish — requested palette and typography

Applied a consistent soft-green and forest-green design across the Qt interface.
The light theme now uses the requested `#E8F5E9`, `#A5D6A7`, `#66BB6A`, and
`#1B5E20` colors and is the first-run default. The dark theme uses the same
green identity with dark surfaces. Cards, task rows, navigation,
buttons, selection states, charts, focus indicators, and form controls all read
from the shared theme tokens, so the change reaches every screen together.

The global typeface now prefers DM Sans, then Geist Sans, with Segoe UI and the
system sans-serif as fallbacks. This keeps the interface readable on Windows
installations without either display font.

### Files included for merge

`files/theme.py` contains the color tokens, font selection, and shared styles.
`files/main_window.py` selects the warm light theme for a fresh profile. The
rest of `files/` is the current `app/ui` source snapshot and can be copied into
the corresponding `app/ui` paths when integrating this frontend work.

### Change report

- Replaced blue light and dark accents with the requested green-and-cream system.
- Changed the fresh-install appearance from dark to the requested light palette.
- Standardized font selection with DM Sans and Geist Sans fallbacks.
- Kept theme-driven component styling so buttons, boxes, fields, charts, and
  navigation stay aligned when switching themes.

## Frontend bug and glitch fixes

- Routed microphone worker updates through Qt signals so listening state,
  partial transcripts, and final results update widgets on the GUI thread.
- Removed the assistant welcome card after the first command and retained the
  chat history when the theme or interface scale rebuilds the shell.
- Converted stored timezone-aware deadlines to local time for editing and
  deadline labels, preventing edits from silently shifting a task's due time.
- Updated the task editor's deadline caption immediately when the calendar
  selection changes.
- Made Reduce motion stop the assistant orb loop and toast fades, including an
  animation that is already running when the setting changes.
- Added keyboard tab focus, visible focus styling, accessible names, and
  Enter/Space activation for task rows and task completion controls.
- Made the main window, profile picker, task editor, and settings sheet respect
  available screen geometry at large interface scales.
- Reflowed Today and task editor controls on narrower screens, and elided task
  titles to the row's actual available width.
- Kept toast messages inside narrow windows and resized their height after
  wrapping to avoid clipped text.
- Matched Today clock slots to planned tasks by task ID, and attached the
  initial page body to its scroll area to avoid an orphaned widget.

### Files changed for this pass

`main_window.py`, `page_assistant.py`, `page_base.py`, `page_today.py`,
`settings_sheet.py`, `shell.py`, `task_form.py`, `theme.py`, and `widgets.py`.
The `files/` directory is refreshed from the current `app/ui` source.

Owner of `app/ui`: the window shell, the four screens, the task sheet, and the
design/animation system behind them.

## This pass — the interface was rebuilt from scratch

The old UI was a stack of CustomTkinter panels: stat tiles, an "PLAN SETTINGS"
box with six controls, dense uppercase headings and one-line task cards packed
with numbers. It also felt static, because nothing moved unless a widget was
clicked.

**The tech stack did not change** (Python + Tk, still one `python main.py`, still
offline), but the UI layer was replaced: every surface is now drawn on a Tk
`Canvas` at 60 fps by a small tween engine. CustomTkinter is no longer imported
anywhere, so it was removed from `requirements.txt`.

### What is on screen now

| Screen | What it shows |
| --- | --- |
| **Today** | Greeting + one number line (open, minutes studied, streak). One hero card: progress ring, the next block, *Start focus* / *Done*, and the only two settings (study time, energy) as small inline controls. One short line if work will not fit, with a single **+30 min** action. The day's plan as quiet rows. |
| **Week** | A seven-day strip with animated bars, then one card per day with only the work on it. |
| **Tasks** | Search and All/Open/Done filter at the top, then plain rows. Completion is a circle on the left; everything else lives in the task sheet. |
| **Assistant** | A breathing mic orb, the conversation, three suggestion chips, and one input row. |

Removed: stat tiles, the deadline banner list, "QUICK CAPTURE", "PLAN SETTINGS",
"YOUR PATTERNS" banner, per-row button clusters, the theme image icon, and the
dashboard's 800-line view renderer.

### Motion

`motion.py` is one animator per window with a single 16 ms loop; widgets register
tweens and are silently dropped when destroyed. It drives:

- a 900 ms ring sweep and count on open, bars that grow from the baseline;
- hover fade and 1 px press feedback on every button, hover lift on cards;
- a rail selection that slides, pages that slide in from 22 px;
- rows that rise into place with a small stagger, toasts that slide up;
- the focus dot pulsing, the assistant orb breathing/pulsing with the mic level.

### Design system

`theme.py` holds two palettes (dark default, warm paper light), one type scale
and spacing/radius tokens. `widgets.py` is the kit: rounded card, pill button,
icon (drawn from lines, no image assets), ring, bar, segmented control, stepper,
text field, checkbox, mini calendar, toast and a scroll area with a slim
indicator. All state (theme, minutes, energy, speech) is remembered in
`ui.json` through `preferences.py`.

### Files

`app/ui/main_window.py`, `shell.py`, `page_base.py`, `page_today.py`,
`page_tasks.py`, `page_week.py`, `page_assistant.py`, `task_form.py`,
`theme.py`, `motion.py`, `widgets.py`.

`app/ui/dashboard.py` and `app/ui/ui_compat.py` were deleted.

### Keyboard

`Ctrl+1..4` switches screens, `Ctrl+N` opens the task sheet, `Ctrl+K` jumps to
the assistant, `Ctrl+F` to tasks, `Esc` closes the sheet.

### What I checked

Each screen was rendered at 1240×820 in dark and light mode and captured; the
focus bar, the task sheet, the assistant conversation and the theme switch were
driven through the real widgets. Not checked: window sizes below the 960×620
minimum, and the packaged `.exe`.

### Known gaps

- The interface now scales itself (see "Interface scale" below), but a 4K
  monitor at 200% is only checked by override, not on real hardware.
- The task sheet is a native `Toplevel`, so it has an OS title bar rather than
  the app's own chrome.

## This pass — the interface grew up around the plan

The four screens stayed, and the work went into the places where the interface
had been thin:

- **A fifth screen, Review**, fed by the session history: minutes per day as a
  seven-bar chart, four headline numbers, the hours you actually work, and
  planned-versus-finished. It has a real empty state instead of a blank page.
- **Clock times everywhere.** Today used to say "2 blocks · 1h 30m". Each row
  now carries its slot (`14:15–15:00`) and the section header the day's span;
  the hero adds the slot of the next block and "starts in N min" when it is
  close.
- **Pause and resume** in the focus card, with a `PAUSED` marker, and the timer
  pauses itself after four minutes without keyboard or mouse input.
- **Settings sheet** (`…` in the rail, or `Ctrl+,`): theme, reduced motion,
  spoken replies (off / answers / everything), reminders, the Windows autostart
  toggle, "Back up now", and JSON/CSV export and import.
- **Undo**: `Ctrl+Z` reverses the last create, edit, complete, delete, pin or
  focus-start, whichever surface made it, and says what it undid in a toast.
- **Repeat** row in the task sheet, and repeating tasks are labelled in the
  plan with their date.
- **Motion control**: `motion.set_active` stops the frame loop while the window
  is in the background, and `set_reduced` makes every tween land on its final
  frame so the "reduce motion" setting has no movement at all.
- The status cards in Review needed a width, so `Card` now accepts one; the
  "planned versus finished" note was overflowing its card and is sized properly.

### Files added or changed

`page_review.py` and `settings_sheet.py` are new; `shell.py`, `page_today.py`,
`page_base.py`, `task_form.py`, `widgets.py`, `motion.py` and `main_window.py`
changed.

### What I checked

`tests/test_ui_smoke.py` builds the real shell in a withdrawn window: every one
of the five pages, the settings sheet, the task sheet (including the repeat
row), start/pause/resume/finish on a focus session, undo of a completion and of
a delete, reminder polling, reduced motion, and the speech-mode preference.
Every screen was also captured in dark and light at 1240×820 and read over,
which caught the clipped Review cards and the overflowing summary line.

### Interface scale, done

`app/ui/dpi.py` calls `SetProcessDpiAwareness(2)` before Tk starts, so Windows
stops resampling the window: glyphs are drawn at the real resolution instead of
being stretched. Layout stays written at 100% and every pixel constant goes
through `dpi.px()`, while fonts stay in points so Tk's own scaling keeps them in
step. The widgets take their size in design pixels and scale themselves (the
canvas base class does width/height, `Card` adds the radius, `Pill` measures its
natural width back into design space), so pages needed only their absolute
`place`/canvas coordinates wrapped.

Settings gained an **Interface scale** row — Auto (follows Windows), 100, 125,
150, 200 — which re-measures, rebuilds the shell and sizes the window again
without losing the open page. Verified by overriding the scale at 100, 125 and
150 in both themes across all five pages, the settings sheet and the task sheet.

Two rendering bugs surfaced while checking and are fixed: `rrect` was a smoothed
polygon whose edges bowed inward (visible as notches once the scale made them a
few pixels), so it now traces real quarter arcs; and widgets painted the page
colour behind their rounded corners, so backgrounds are inherited from the
parent surface.
