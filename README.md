# Theta — features: voice assistant and local extras

Owner of `app/voices` (speech capture, command understanding, speech output)
and of the small insight helpers the assistant answers from.

## This pass — voice stopped being dictation

Before, Vosk produced a transcript and the app pasted it into a text field; the
student still had to open a form, pick a date, set minutes and press save. That
is speech-to-text, not an assistant.

Now the transcript is understood and executed. Everything runs offline in this
process: Vosk for listening, a rule-based parser for meaning,
`System.Speech` for talking back.

### What the assistant can do

| Say | What happens |
| --- | --- |
| "add essay tomorrow for 90 minutes" | Creates the task with tomorrow 18:00, 90 min, and the load level predicted from the title. |
| "remind me to call the dentist tomorrow at 3pm" | Same, with an explicit clock time. |
| "finish chemistry lab" | Finds the closest open task by title and completes it. |
| "pin statistics revision" / "unpin ..." | Moves a task to the top of the plan, or releases it. |
| "start focus on history essay" | Starts the focus timer on that task. |
| "stop" | Ends and saves the running session. |
| "what's next?" / "what should I do now" | Runs the real scheduler and names the first block with its duration and deadline. |
| "what's due today / this week / what's overdue" | Summarises the plan for that window. |
| "i have two hours" | Sets today's study budget and replans. |
| "i'm exhausted" / "i feel great" | Sets energy to Low / High and replans. |
| "open tasks" / "show my week" | Navigates. |
| "help" | Explains what it can do. |

Unrecognised speech is not guessed at: the reply says what it heard and offers
the working examples.

### How it works

- `assistant.py` — `parse_duration` ("90 minutes", "two hours", "an hour and a
  half", "a couple of hours"), `parse_when` (today/tonight/tomorrow/day after
  tomorrow, weekday names with "next", "in N days", "on the 12th", "jan 5",
  clock times with a roll-forward rule), `interpret()` → intent + values, then
  `Assistant.handle()` which performs the action through the repository and
  returns a `Reply` (message, speech, UI action).
- Task matching uses `difflib` plus containment and word overlap, and refuses
  to act when nothing is close enough.
- `speech.py` — one long-lived PowerShell process running a
  `System.Speech.Synthesis.SpeechSynthesizer` loop, fed through stdin from a
  worker thread. No package, no network, no blocking of the event loop. macOS
  and Linux fall back to `say` / `espeak` when present. Replies can be muted
  from the assistant screen, and the choice is remembered.
- `insights.py` (backend) — minutes studied today and the consecutive-day
  streak, used by the Today header and by "how am I doing".

### The screen

A dedicated Assistant page: a mic orb that breathes when idle, pulses with the
live level while listening, spins while thinking and settles while speaking.
The conversation keeps both sides, the status line shows the in-progress
hypothesis while you talk, and the same commands can be typed. Three chips
cover the common questions; the speaker button mutes spoken replies.

### Files

`app/voices/assistant.py`, `app/voices/speech.py`,
`app/backend/insights.py`, plus the existing `voice_input.py` and
`voice_session.py` (unchanged capture path).

### What I checked

- `tests/test_assistant.py` — 27 tests: duration/date parsing, every intent,
  add/complete/pin/next/time actions against a temporary database, honest
  failure when a task is not found, and the insight helpers. All pass.
- Driven through the real UI with the sample database: "what's next?",
  "mark statistics revision done", "add physics lab tomorrow for 50 minutes",
  "i have two hours" each produced the expected reply *and* the expected change
  in the database/settings.
- The full app was started through `main_window` with the real profile: the
  Vosk model loaded, the Assistant page reported voice as ready.

Not checked: spoken audio was not listened to here (the synthesiser process was
not exercised with sound on), and microphone recognition was not re-run in this
pass — the capture path was verified previously (11 partials, committed
transcript).

### Limits

- Commands are English and rule-based; unusual phrasing falls back to "add
  task" only when it contains a date or a duration, otherwise to the help line.
- One utterance is one command. There is no multi-step conversation memory.
- Speech output depends on a Windows voice being installed (all Windows 10/11
  installs have one).

## This pass — the assistant acts, and the app reminds

The command set grew where a spoken sentence used to be ambiguous:

- **Several commands in one sentence** — "add essay tomorrow for 30 minutes and
  add lab friday" runs both. A split is accepted only when every part starts
  like a command, so "add essay for mom and dad tomorrow" stays one task.
- **Disambiguation** — when two tasks are equally close ("finish lab" with a
  lab report and a lab report draft) it asks "Which one — 1) … 2) …" and accepts
  "2", "the second one" or "number 3".
- **Undo by voice** — "undo", "undo that", "take that back".
- **Repeating tasks** — "add lab every tuesday for 2 hours" stores `weekly`
  and says so in the reply.
- **Weekly review** — "how was my week" answers with minutes, sessions and
  finished tasks, then opens the Review screen.
- Speech has three modes now (off, answers only, everything), and mutating
  commands are marked `speech_kind="action"` so "answers only" stays quiet in a
  library.

New modules: `reminders.py`
(a `ReminderEngine` that raises each due/overdue/starting message once per day),
and `insights.week_overview` / `best_hours` / `average_session` behind Review.

Tests: `tests/test_assistant_actions.py` (18 more) cover repeat parsing,
splitting, multi-command handling, disambiguation and the answer, undo of an
add and of a completion, speech-kind marking and both review branches;
`tests/test_review_insights.py` covers the weekly numbers.
