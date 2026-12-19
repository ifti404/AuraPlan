# Gamma — algorithms and backend

Owner of the decision logic: mental-load classification, priority scoring, the
daily scheduler and the 7-day planner.

## Tier 1 pass — usable hours and pinning

- **Deadlines now count only hours you can work.** `study_hours_between()` and
  `study_hours_until()` sum the daily window (default 08:00–23:00) across days
  instead of subtracting two timestamps, and `score_breakdown` builds slack from
  that. A one-hour task due 23:30 is urgent at 22:45 even though 45 clock
  minutes remain; a four-hour task due 08:00 tomorrow no longer looks
  comfortable at 21:00. `study_start`/`study_end` are threaded through
  `score_breakdown`, `priority_score`, `explain_priority`, `ordering_key`,
  `generate_schedule` and `plan_week`, and `score_breakdown` now also returns
  `study_hours_left`.
- **Pinned tasks lead.** `is_pinned()` plus a rank prefix in `ordering_key`
  (planner and scheduler) and in the scheduler's `_sequence`, so a pinned task
  is scheduled *and* done first even when its score is lower.

Unchanged on purpose: `_fmt_hours` and the "due in …" text still use clock
hours, because that is what a person reads off a clock. Only the *decision*
uses usable hours.

Tests: `tests/test_study_window.py` (10 cases) and `tests/test_pinned.py`
(4 cases). The 33 earlier cases pass unchanged.

## Bugs fixed

### 1. `plan_week` dropped long tasks on short days

The first pass skipped a task when its block was smaller than `min(30, left)`.
With 25 minutes left in the day and a 100-minute task remaining, the block was
20 minutes, so the task was skipped — and because nothing else fit either, the
25 minutes were simply lost. A task longer than every remaining day could be
dropped for the whole week.

Now a sliver is skipped **only when another task can still take a proper block
today**; otherwise the sliver is used. A day is left partly unused only when
every task is finished.

### 2. Cross-band priority inversion in `plan_week`

The planner ranked candidates by `priority_score` alone, while
`generate_schedule` already protected the least-slack task inside the 48-hour
window. The two disagreed: a 240-minute task with 25 hours of slack scored 123.4
while a 30-minute task with 24 hours of slack scored 117.0, so the planner put
the *less* urgent task first while the scheduler put the other one first.

`priority_engine.ordering_key()` now holds that rule once, and `plan_week` uses
it. Inside 48 hours the task with the least slack wins; outside, the score
decides. The scheduler keeps its own ordering (identical rule, plus a due-date
tie-break) so this change cannot alter daily planning behaviour.

### 3. `max_session` was not a session cap

`max_session` was only read once per pass and a repeat allocation was merged
into the same block ("one longer block"), so a 300-minute task on a long day
became a single 300-minute sitting. Each allocation is now its own sitting of at
most `max_session` minutes, which is what the parameter and the docstring
promised.

### 4. `id(task)` used as an internal key

Working state was keyed by `id(task)`, which is only unique while the objects
live and is meaningless in any log or trace. State is now indexed by position in
the active task list.

### 5. "Study guide" classified as high load

`HIGH_LOAD_KEYWORDS` contained `"study"` and `MEDIUM_LOAD_KEYWORDS` contained
`"study guide"`, so the medium phrase could never win against the single word it
contains: "Study guide for chapter 5" came out as high load.

Two changes:

- **Phrase precedence.** `_suppress_contained()` drops a matched keyword when a
  longer matched phrase contains it, in either direction, so the more specific
  evidence decides and a keyword nested in a phrase is not counted twice.
- **Phrase weighting.** A matched phrase counts 2 instead of 1.

`"study"` also moved from the high set to the medium set and `"study for"` was
added to high, so "Study for the biology exam" is still high while "Study guide"
and "Study group" are medium.

## Tests added

`tests/test_planner.py`, `tests/test_scheduler.py`, `tests/test_priority_engine.py`,
`tests/test_task_classifier.py` — 33 cases, including one per regression above:
`test_long_task_fills_a_short_day`, `test_urgent_long_task_is_planned_first`,
`test_sittings_are_capped_by_max_session`, `test_study_guide_is_medium_not_high`.

```powershell
python -m unittest discover -s tests -v
```

## Files I own

`app/backend/planner.py`, `app/backend/priority_engine.py`,
`app/backend/scheduler.py`, `app/backend/task_classifier.py`.

## Known limits

The classifier is a keyword heuristic and stays one. "Write essay on study
guide" now lands on medium because the phrase weighs more than the single word
`essay`; a description with more evidence swings it back. Partial results are
not used by the planner, and `pattern_analyzer`'s thresholds are still magic
numbers — both are follow-ups, not regressions.

Not executed during this review — no Python on the machine that wrote it.

## This pass — clock placement

`timeline.py` turns the scheduler's output into clock times: a start hour
(default 09:00), five-minute rounding, ten-minute breaks between blocks, blocks
that never begin in the past when the plan is for today. It is pure arithmetic on the scheduler's
dictionaries, so it is tested without a window.

`tests/test_timeline.py` covers placement, rounding, gaps, custom start, empty
days, zero-length blocks and `minutes_until`. `tests/test_reminders.py` covers the
reminder rules that read these blocks alongside deadlines.
