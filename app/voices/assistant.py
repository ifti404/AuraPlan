"""Offline natural-language commands for AuraPlan's voice assistant.

The assistant is deliberately local and deterministic: speech is transcribed by
Vosk, then :func:`interpret` turns a sentence into an intent plus values, and
:class:`Assistant` performs the action through the task repository. No network,
no model download, and every answer can be traced back to a rule.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher

from insights import minutes_today, streak, week_overview
from planner import plan_week
from priority_engine import DEFAULT_STUDY_END, DEFAULT_STUDY_START
from scheduler import generate_schedule
from task_classifier import classify_task_detail

WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6}
_MONTHS = {name.casefold(): index for index, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August",
     "September", "October", "November", "December"], start=1)}
_MONTHS.update({name[:3]: index for name, index in list(_MONTHS.items())})

_NUMBERS = {
    "zero": 0, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "couple": 2, "few": 3,
}
_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9}

HELP = ("I can add and finish tasks, start a focus session, tell you what's next "
        "or what's due, and change your study time. Try “add essay tomorrow for "
        "90 minutes”, “what's next”, or “I have two hours”.")


@dataclass
class Command:
    intent: str
    params: dict = field(default_factory=dict)
    raw: str = ""


@dataclass
class Reply:
    message: str
    speech: str = ""
    action: dict | None = None
    changed: bool = False
    kind: str = "info"
    # "answer" for questions, "action" for commands that changed something;
    # the shell's "answers only" speech mode reads this.
    speech_kind: str = "answer"

    def __post_init__(self):
        if not self.speech:
            self.speech = self.message


# --------------------------------------------------------------------------
# text helpers
# --------------------------------------------------------------------------

def _take(pattern, text, flags=re.IGNORECASE):
    """Remove the first match of ``pattern`` and return (match, text)."""
    match = re.search(pattern, text, flags)
    if not match:
        return None, text
    return match, (text[:match.start()] + " " + text[match.end():])


def _number(token: str) -> float | None:
    token = token.strip().casefold()
    if token in _NUMBERS:
        return float(_NUMBERS[token])
    try:
        return float(token)
    except ValueError:
        return None


def _word_number(pattern_word: str) -> float | None:
    parts = re.split(r"[\s-]+", pattern_word.strip().casefold())
    if len(parts) == 2 and parts[0] in _NUMBERS and parts[1] in _UNITS:
        return _NUMBERS[parts[0]] + _UNITS[parts[1]]
    if len(parts) == 1:
        return _number(parts[0])
    return None


_NUMBER_WORD = (r"(?:\d+(?:\.\d+)?|an?|one|two|three|four|five|six|seven|eight|"
                r"nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
                r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|"
                r"seventy|eighty|ninety|couple|few)(?:[\s-](?:one|two|three|four|"
                r"five|six|seven|eight|nine))?")


def parse_duration(text: str) -> tuple[int | None, str]:
    """Return ``(minutes, text without the duration)``.

    Understands “90 minutes”, “two hours”, “an hour and a half”, “half an hour”
    and “a couple of hours”.
    """
    if not text:
        return None, text
    match, rest = _take(r"\b(?:for\s+)?half\s+an?\s+hour\b", text)
    if match:
        return 30, rest
    match, rest = _take(r"\b(?:for\s+)?an?\s+hour\s+and\s+a\s+half\b", text)
    if match:
        return 90, rest
    match, rest = _take(r"\b(?:a\s+)?couple\s+of\s+hours\b", text)
    if match:
        return 120, rest
    match, rest = _take(r"\b(?:a\s+)?couple\s+of\s+(?:minutes?|mins?)\b", text)
    if match:
        return 20, rest
    match, rest = _take(r"\ba\s+few\s+hours\b", text)
    if match:
        return 180, rest
    match, rest = _take(rf"\b(?:for\s+)?({_NUMBER_WORD})\s*(?:hours?|hrs?|h)\b(?!\w)", text)
    if match:
        value = _word_number(match.group(1))
        if value is not None:
            return int(round(value * 60)), rest
    match, rest = _take(rf"\b(?:for\s+)?({_NUMBER_WORD})\s*(?:minutes?|mins?|m)\b", text)
    if match:
        value = _word_number(match.group(1))
        if value is not None:
            return int(round(value)), rest
    match, rest = _take(r"\b(\d{1,3})\s*m\b", text)      # "45m"
    if match:
        return int(match.group(1)), rest
    return None, text


def _apply_time(base: date, hour: int, minute: int, now: datetime) -> datetime:
    zone = now.tzinfo
    return datetime.combine(base, time(hour, minute), tzinfo=zone)


def parse_when(text: str, now: datetime | None = None) -> tuple[datetime | None, str]:
    """Extract a deadline from a sentence and return it with the text cleaned.

    Days and times are separate: “tomorrow” means tomorrow 18:00 unless a time
    follows, “at 9pm” alone means the next 9pm. Absolute dates (“on the 12th”,
    “jan 5”) roll into next year when they have already passed.
    """
    now = now or datetime.now().astimezone()
    if not text:
        return None, text
    zone = now.tzinfo
    day: date | None = None
    hour: int | None = None
    minute = 0
    working = text

    # explicit clock times first, so "tomorrow at 9pm" keeps both parts
    match, working = _take(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", working)
    if match:
        hour = int(match.group(1)) % 12
        minute = int(match.group(2) or 0)
        if match.group(3).casefold() == "pm":
            hour += 12
    else:
        match, working = _take(r"\b(?:at\s+)?(\d{1,2}):(\d{2})\b", working)
        if match:
            hour, minute = int(match.group(1)), int(match.group(2))
        else:
            for word, value in (("noon", 12), ("midnight", 0), ("tonight", 21),
                                ("this evening", 19), ("this morning", 9),
                                ("this afternoon", 14), ("in the morning", 9),
                                ("in the evening", 19)):
                match, working = _take(rf"\b{re.escape(word)}\b", working)
                if match:
                    hour = value
                    if word == "tonight":
                        day = now.date()
                    break

    match, working = _take(r"\bday\s+after\s+tomorrow\b", working)
    if match:
        day = now.date() + timedelta(days=2)
    if day is None:
        match, working = _take(r"\btomorrow\b", working)
        if match:
            day = now.date() + timedelta(days=1)
    if day is None:
        match, working = _take(r"\btoday\b", working)
        if match:
            day = now.date()
    if day is None:
        match, working = _take(r"\bnext\s+week\b", working)
        if match:
            day = now.date() + timedelta(days=7)
    if day is None:
        match, working = _take(r"\bin\s+(\d{1,2})\s+(days?|weeks?)\b", working)
        if match:
            count = int(match.group(1))
            day = now.date() + timedelta(days=count * (7 if match.group(2).casefold().startswith("week") else 1))
    if day is None:
        match, working = _take(r"\b(next|this|on)?\s*(monday|tuesday|wednesday|thursday|"
                               r"friday|saturday|sunday)\b", working)
        if match:
            target = WEEKDAYS[match.group(2).casefold()]
            ahead = (target - now.weekday()) % 7
            if ahead == 0 or (match.group(1) or "").casefold() == "next":
                ahead = ahead or 7
            day = now.date() + timedelta(days=ahead)
    if day is None:
        match, working = _take(r"\b(?:on\s+)?(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b", working)
        if match:
            requested = int(match.group(1))
            if 1 <= requested <= 31:
                candidate = now.date().replace(day=1)
                if requested < now.day:
                    candidate = (candidate + timedelta(days=32)).replace(day=1)
                if requested <= _days_in_month(candidate.year, candidate.month):
                    day = candidate.replace(day=requested)
    if day is None:
        match, working = _take(r"\b(?:on\s+)?(" + "|".join(_MONTHS) + r")\s+(\d{1,2})\b", working)
        if match:
            month = _MONTHS[match.group(1).casefold()[:3]] if len(match.group(1)) == 3 \
                else _MONTHS[match.group(1).casefold()]
            requested = int(match.group(2))
            year = now.year if (month, requested) >= (now.month, now.day) else now.year + 1
            if requested <= _days_in_month(year, month):
                day = date(year, month, requested)

    working = re.sub(r"\s{2,}", " ", working).strip(" ,.;:-")

    if day is None and hour is None:
        return None, text
    if day is None:
        candidate = _apply_time(now.date(), hour, minute, now)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate, working
    if hour is None:
        hour = 18
    return _apply_time(day, hour, minute, now), working


def _days_in_month(year: int, month: int) -> int:
    import calendar
    return calendar.monthrange(year, month)[1]


_REPEAT_GENERIC = re.compile(
    r"\bevery\s+(?:single\s+)?(day|weekday|week|month)\b", re.I)
_REPEAT_WEEKDAY = re.compile(
    r"\bevery\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
_REPEAT_RULES = {"day": "daily", "weekday": "weekdays", "week": "weekly",
                 "month": "monthly"}


def extract_repeat(text: str) -> tuple[str | None, str]:
    """Pull a repeat rule out of a sentence, keeping the weekday for the date."""
    match = _REPEAT_GENERIC.search(text or "")
    if match:
        rule = _REPEAT_RULES[match.group(1).casefold()]
        return rule, (text[:match.start()] + " " + text[match.end():]).strip()
    match = _REPEAT_WEEKDAY.search(text or "")
    if match:
        # "every tuesday": the weekday still anchors the deadline, so only the
        # word "every" is removed.
        return "weekly", (text[:match.start()] + match.group(1) + text[match.end():]).strip()
    return None, text


_SPLIT = re.compile(r"\s*(?:;\s*|,\s*then\s+|\s+and\s+then\s+|\s+then\s+|\s+and\s+)\s*",
                    re.I)

# A split part must *look* like a command. Without this, "add essay for mom and
# dad tomorrow" would become two tasks.
_COMMAND_HEADS = re.compile(
    r"^(?:please\s+)?(?:add|create|schedule|new|remind|remember|i\s+need\s+to|"
    r"i\s+have\s+to|i\s+should|i\s+must|note\s+to\s+self|todo|to\s+do|mark|set|"
    r"finish|finished|complete|completed|did|done\s+with|tick\s+off|pin|unpin|"
    r"release|start|begin|let'?s|stop|cancel|pause|end|open|show|go\s+to|"
    r"switch\s+to|undo|help|what|which|how|anything|this\s+week|weekly|review)\b",
    re.I)

# An answer to "which one?": "1", "the second one", "number 3".
_CHOICE = re.compile(r"^(?:the\s+)?(?:number\s+)?(first|1|second|2|third|3|fourth|4)"
                     r"(?:\s+one)?$", re.I)
_ORDINALS = {"first": 0, "1": 0, "second": 1, "2": 1, "third": 2, "3": 2,
             "fourth": 3, "4": 3}


def split_commands(text: str, *, now: datetime | None = None) -> list[str]:
    """Split a sentence holding several commands into independent sentences.

    Only a split where every part is understood is accepted, so "mom and dad"
    in a title never becomes two commands.
    """
    text = " ".join(str(text or "").split())
    if not text:
        return [text]
    parts = [part.strip(" ,.;") for part in _SPLIT.split(text) if part.strip(" ,.;")]
    if len(parts) < 2:
        return [text]
    if all(_COMMAND_HEADS.match(part) and interpret(part, now=now).intent != "unknown"
           for part in parts):
        return parts
    return [text]


def clean_title(text: str) -> str:
    """Drop filler and command words, keeping the user's own capitalisation."""
    title = text.strip(" ,.;:!?-\t")
    title = re.sub(r"^(?:please|hey|ok|okay)\s+", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+(?:please|thanks|thank you)$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\b(?:for|by|before|due|on|at|in)$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s{2,}", " ", title).strip(" ,.;:!?-")
    return title[:120]


# --------------------------------------------------------------------------
# interpretation
# --------------------------------------------------------------------------

_QUERY_NEXT = re.compile(
    r"\b(?:what|which)\s+(?:should|do|can)\s+i\s+(?:do|study|work on|start)\b"
    r"|\bwhat'?s\s+next\b|\bnext\s+task\b|\bwhat\s+now\b|\bwhere\s+(?:do|should)\s+i\s+start", re.I)
_QUERY_TODAY = re.compile(r"\b(?:what'?s|what\s+is|anything)\b.*\b(?:due|today|left)\b"
                          r"|\btoday'?s\s+(?:plan|tasks?|schedule)\b", re.I)
_QUERY_WEEK = re.compile(r"\b(?:this|the)\s+week\b|\bweek\s+plan\b|\bnext\s+7\s+days\b", re.I)
_QUERY_OVERDUE = re.compile(r"\boverdue\b|\blate\b|\bmissed\b", re.I)
_QUERY_STATS = re.compile(r"\bhow\s+(?:many|much)\b|\bprogress\b|\bstreak\b"
                          r"|\bhow\s+am\s+i\s+doing\b", re.I)
_HELP = re.compile(r"^(?:help|what can you do|what do you do|commands|how do i use you)\b", re.I)
_UNDO = re.compile(r"^(?:undo|undo that|undo the last|take that back|revert|go back)\b", re.I)
_REVIEW = re.compile(r"\b(?:weekly\s+review|review\s+my\s+week|how\s+was\s+my\s+week|"
                     r"this\s+week'?s\s+review|summarize\s+(?:my\s+)?week)\b", re.I)
_STOP = re.compile(r"^(?:stop|cancel|pause|end(?:\s+session)?|i'?m\s+done|im\s+done|"
                   r"stop\s+(?:focusing|the\s+session|studying))\b", re.I)
_NAVIGATE = re.compile(r"^(?:open|show|go\s+to|switch\s+to)\s+(?:my\s+|the\s+)?"
                       r"(today|tasks?|week|plan|assistant|home)\b", re.I)
_ENERGY = re.compile(r"\b(?:i'?m|i\s+am|i\s+feel)\s+(?:really\s+|very\s+|kind\s+of\s+)?"
                     r"(tired|exhausted|drained|sleepy|low|okay|fine|good|great|"
                     r"energized|energetic|sharp|focused|high)\b", re.I)
_SET_TIME = re.compile(r"\b(?:i\s+have|i\s+can\s+study\s+for|i\s+can\s+work\s+for|"
                       r"set\s+(?:my\s+)?(?:study\s+)?time(?:\s+to)?|only\s+have)\b", re.I)

_ADD_PREFIXES = [
    re.compile(r"^(?:please\s+)?(?:can|could|would)\s+you\s+(?:add|create|schedule)\b", re.I),
    re.compile(r"^(?:add|create|schedule|new)\s+(?:a\s+|an\s+|the\s+)?(?:new\s+)?"
               r"(?:task|todo|to-do|reminder)?\s*(?:to|for|called|named|that\s+says)?[: ]*", re.I),
    re.compile(r"^(?:remind\s+me\s+to|remember\s+to|i\s+need\s+to|i\s+have\s+to|"
               r"i\s+should|i\s+must|note\s+to\s+self)\s+", re.I),
    re.compile(r"^(?:todo|to\s+do)\s*[:\-]?\s*", re.I),
]
_COMPLETE_PATTERNS = [
    re.compile(r"^(?:mark|set)\s+(.+?)\s+(?:as\s+)?(?:done|complete|completed|finished)$", re.I),
    re.compile(r"^(?:i\s+)?(?:finish|finished|complete|completed|did|done\s+with|"
               r"tick\s+off)\s+(.+)$", re.I),
    re.compile(r"^(.+?)\s+is\s+(?:done|finished|complete)$", re.I),
]
_PIN = re.compile(r"^(pin|keep|focus\s+on)\s+(.+)$", re.I)
_UNPIN = re.compile(r"^(unpin|release)\s+(.+)$", re.I)
_START_FOCUS = re.compile(r"^(?:start|begin|let'?s)\s+(?:a\s+)?(?:focus(?:\s+session)?|"
                          r"studying|working|study|session)?\s*(?:on|with)?\s*(.*)$", re.I)


def interpret(text: str, *, now: datetime | None = None) -> Command:
    """Turn one sentence into a :class:`Command`."""
    raw = " ".join(str(text or "").split())
    if not raw:
        return Command("unknown", {"reason": "empty"}, raw)
    now = now or datetime.now().astimezone()
    lowered = raw.casefold()

    if _HELP.search(raw):
        return Command("help", {}, raw)
    if re.fullmatch(r"(?:hi|hello|hey|hiya|good\s+(?:morning|afternoon|evening)|how are you(?: doing)?)[!?. ]*", lowered):
        return Command("chat", {"topic": "greeting"}, raw)
    if re.fullmatch(r"(?:thanks|thank you|thx|appreciate it)[!?. ]*", lowered):
        return Command("chat", {"topic": "thanks"}, raw)
    if re.fullmatch(r"(?:who are you|what is your name|what's your name|your name)[?!. ]*", lowered):
        return Command("chat", {"topic": "identity"}, raw)
    if re.fullmatch(r"(?:tell me a joke|make me laugh|say something funny)[?!. ]*", lowered):
        return Command("chat", {"topic": "joke"}, raw)
    if re.fullmatch(r"(?:i feel|i'm|i am)\s+(?:stressed|overwhelmed|sad|anxious|bored)[!. ]*", lowered):
        return Command("chat", {"topic": "support", "text": lowered}, raw)
    if _UNDO.match(raw):
        return Command("undo", {}, raw)
    if _REVIEW.search(raw):
        return Command("query_review", {}, raw)
    if _STOP.match(raw):
        return Command("stop_focus", {}, raw)
    if _NAVIGATE.match(raw):
        target = _NAVIGATE.match(raw).group(1).casefold()
        view = {"home": "today", "plan": "week", "week": "week",
                "tasks": "tasks", "task": "tasks", "assistant": "assistant",
                "today": "today"}.get(target, "today")
        return Command("navigate", {"view": view}, raw)

    for pattern in _COMPLETE_PATTERNS:
        match = pattern.match(raw)
        if match:
            title = clean_title(match.group(1))
            if title:
                return Command("complete_task", {"title": title}, raw)

    if _UNPIN.match(raw):
        return Command("unpin_task", {"title": clean_title(_UNPIN.match(raw).group(2))}, raw)
    match = _PIN.match(raw)
    if match:
        return Command("pin_task", {"title": clean_title(match.group(2))}, raw)

    if _START_FOCUS.match(raw) and re.match(r"^(?:start|begin|let'?s)\b", raw, re.I):
        title = clean_title(_START_FOCUS.match(raw).group(1))
        return Command("start_focus", {"title": title}, raw)

    if _QUERY_NEXT.search(lowered):
        return Command("query_next", {}, raw)
    if _QUERY_OVERDUE.search(lowered):
        return Command("query_overdue", {}, raw)
    if _QUERY_WEEK.search(lowered):
        return Command("query_week", {}, raw)
    if _QUERY_TODAY.search(lowered):
        return Command("query_today", {}, raw)
    if _QUERY_STATS.search(lowered):
        return Command("query_stats", {}, raw)

    match = _SET_TIME.search(raw)
    if match:
        minutes, _rest = parse_duration(raw[match.end():])
        if minutes is None:
            minutes, _rest = parse_duration(raw)
        if minutes:
            return Command("set_time", {"minutes": minutes}, raw)

    if _ENERGY.search(raw):
        word = _ENERGY.search(raw).group(1).casefold()
        low = {"tired", "exhausted", "drained", "sleepy", "low"}
        high = {"great", "energized", "energetic", "sharp", "focused", "high"}
        level = "Low" if word in low else "High" if word in high else "Medium"
        return Command("set_energy", {"level": level}, raw)

    for prefix in _ADD_PREFIXES:
        match = prefix.match(raw)
        if match:
            body = raw[match.end():]
            rule, body = extract_repeat(body)
            when, body = parse_when(body, now)
            minutes, body = parse_duration(body)
            title = clean_title(body)
            if title:
                return Command("add_task", {"title": title, "when": when,
                                            "minutes": minutes,
                                            "repeat_rule": rule}, raw)

    # A bare phrase is treated as a new task, which is what a quick capture
    # sentence usually is ("read chapter 4 tomorrow").
    rule, bare = extract_repeat(raw)
    when, body = parse_when(bare, now)
    minutes, body = parse_duration(body)
    title = clean_title(body)
    if title and (when is not None or minutes is not None):
        return Command("add_task", {"title": title, "when": when, "minutes": minutes,
                                    "repeat_rule": rule}, raw)
    return Command("unknown", {"text": title or raw}, raw)


# --------------------------------------------------------------------------
# execution
# --------------------------------------------------------------------------

@dataclass
class Settings:
    minutes: int = 180
    energy: int = 3
    study_start: int = DEFAULT_STUDY_START
    study_end: int = DEFAULT_STUDY_END


def _fmt_minutes(minutes: int) -> str:
    minutes = max(0, int(minutes))
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours}h {rest:02d}m" if rest else f"{hours}h"


def _fmt_when(value, now: datetime) -> str:
    if value is None:
        return "no deadline"
    try:
        moment = value if isinstance(value, datetime) else datetime.fromisoformat(
            str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(value)
    if moment.tzinfo is None and now.tzinfo is not None:
        moment = moment.replace(tzinfo=now.tzinfo)
    days = (moment.date() - now.date()).days
    stamp = moment.strftime("%I:%M %p").lstrip("0")
    if days == 0:
        return f"today at {stamp}"
    if days == 1:
        return f"tomorrow at {stamp}"
    if days == -1:
        return f"yesterday at {stamp}"
    if 1 < days < 7:
        return f"{moment.strftime('%A')} at {stamp}"
    return f"{moment.strftime('%b')} {moment.day} at {stamp}"


def _active(task) -> bool:
    return str(getattr(task, "status", "pending")).casefold() not in {"completed", "cancelled"}


def rank_matches(tasks, phrase: str) -> list[tuple[float, object]]:
    """Every plausible task for a spoken title, best first.

    An exact title wins outright; otherwise a fuzzy ratio is boosted by
    containment and shared words. Tasks under 0.45 are not candidates.
    """
    phrase = " ".join(str(phrase or "").casefold().split())
    if not phrase:
        return []
    scored = []
    for task in tasks:
        title = " ".join(str(task.title).casefold().split())
        if title == phrase:
            return [(1.0, task)]
        score = SequenceMatcher(None, phrase, title).ratio()
        if phrase in title:
            score = max(score, 0.82)
        elif title in phrase:
            score = max(score, 0.74)
        overlap = len(set(phrase.split()) & set(title.split()))
        score += 0.05 * overlap
        if score >= 0.45:
            scored.append((round(score, 4), task))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored


class Assistant:
    """Executes commands against the local task database."""

    def __init__(self, repository, settings=None, now=None, history=None):
        self.repo = repository
        self._settings = settings or (lambda: Settings())
        self._now = now
        self.history = history
        # Set when a title matched several tasks; the next sentence may answer
        # with "1", "the second one", and so on.
        self._pending = None

    # -- helpers -------------------------------------------------------
    def now(self):
        return self._now or datetime.now().astimezone()

    def settings(self) -> Settings:
        value = self._settings()
        return value if isinstance(value, Settings) else Settings(**value)

    def tasks(self):
        return self.repo.list_tasks()

    def pending(self):
        return [task for task in self.tasks() if _active(task)]

    def handle(self, text: str, *, in_focus: bool = False) -> Reply:
        raw = " ".join(str(text or "").split())
        if self._pending is not None:
            resolved = self._resolve_choice(raw, in_focus=in_focus)
            if resolved is not None:
                return resolved
            self._pending = None
        parts = split_commands(raw, now=self.now())
        if len(parts) > 1:
            return self._combine([self._run(part, in_focus=in_focus) for part in parts])
        return self._run(raw, in_focus=in_focus)

    def _run(self, text: str, *, in_focus: bool = False) -> Reply:
        return self._run_command(interpret(text, now=self.now()), in_focus=in_focus)

    def _run_command(self, command, *, in_focus: bool = False) -> Reply:
        handler = getattr(self, f"_do_{command.intent}", None)
        if handler is None:
            return self._unknown(command)
        try:
            return handler(command, in_focus=in_focus)
        except Exception as exc:          # a command must never break the app
            from diagnostics import get_logger
            get_logger("assistant").exception("command %s failed", command.intent)
            return Reply(f"I couldn't do that: {exc}", kind="error")

    @staticmethod
    def _combine(replies) -> Reply:
        replies = [reply for reply in replies if reply is not None]
        if not replies:
            return Reply("I didn't catch that.")
        if len(replies) == 1:
            return replies[0]
        action = {}
        for reply in replies:
            if reply.action:
                action.update(reply.action)
        return Reply(
            message="\n".join(reply.message for reply in replies),
            speech=" ".join(reply.speech for reply in replies),
            action=action or None,
            changed=any(reply.changed for reply in replies),
            kind="success" if any(reply.kind == "success" for reply in replies) else "info",
            speech_kind="action" if any(reply.changed for reply in replies) else "answer",
        )

    def _resolve_choice(self, text: str, *, in_focus: bool = False) -> Reply | None:
        match = _CHOICE.match(text.strip(" .!"))
        if not match:
            return None
        pending = self._pending or {}
        choices = pending.get("tasks") or []
        index = _ORDINALS.get(match.group(1).casefold())
        if index is None or index >= len(choices):
            return None
        task = choices[index]
        intent = pending.get("intent", "complete_task")
        self._pending = None
        return self._run_command(Command(intent, {"title": task.title, "chosen": task},
                                        task.title), in_focus=in_focus)

    def _match(self, phrase, *, intent: str, tasks=None):
        """Find one task, or ask which one when several are equally close."""
        candidates = self.pending() if tasks is None else tasks
        ranked = rank_matches(candidates, phrase)
        if not ranked:
            nearest = sorted(
                ((SequenceMatcher(None, " ".join(str(task.title).casefold().split()),
                                  " ".join(str(phrase or "").casefold().split())).ratio(), task)
                 for task in candidates), key=lambda pair: pair[0], reverse=True)
            if nearest and nearest[0][0] >= 0.22:
                return None, Reply(f"Sorry, I didn't understand that. Did you mean "
                                   f"“{nearest[0][1].title}”?", kind="info")
            return None, Reply("Sorry, I didn't understand that task name.", kind="info")
        best_score, best = ranked[0]
        close = [task for score, task in ranked[1:4] if best_score - score < 0.10]
        if close:
            choices = [best] + close
            self._pending = {"intent": intent, "tasks": choices}
            listed = "   ".join(f"{index + 1}) {task.title}"
                               for index, task in enumerate(choices))
            return None, Reply(f"Which one — {listed}", kind="info")
        return best, None

    def _remember(self, label: str, undo) -> None:
        if self.history is None:
            return
        try:
            self.history.push(label, undo)
        except (TypeError, ValueError):
            pass

    def _unknown(self, command):
        text = " ".join(str(command.params.get("text", "")).casefold().split())
        examples = ("what's next", "what's due today", "review my week",
                    "start focus", "add a task", "finish a task")
        nearest = max(examples, key=lambda item: SequenceMatcher(None, text, item).ratio(),
                      default="")
        score = SequenceMatcher(None, text, nearest).ratio() if nearest else 0
        if text and score >= 0.30:
            return Reply(f"Sorry, I didn't understand that. Did you mean “{nearest}”?",
                         kind="info")
        return Reply("Sorry, I didn't understand that. You can ask “what's next?”, "
                     "“what's due today?”, “review my week”, or “add a task”.",
                     kind="info")

    # -- intents -------------------------------------------------------
    def _do_help(self, _command, **_kwargs):
        return Reply(HELP)

    def _do_chat(self, command, **_kwargs):
        topic = command.params.get("topic")
        if topic == "greeting":
            return Reply("Hi! I’m here and ready to help. Want to chat, plan your day, or add a task?")
        if topic == "thanks":
            return Reply("You’re welcome! What would you like to work on next?")
        if topic == "identity":
            return Reply("I’m Aura, your local study assistant. I can chat and help organize tasks and focus sessions.")
        if topic == "joke":
            return Reply("Why did the student eat their homework? The teacher said it was a piece of cake.")
        text = command.params.get("text", "")
        feeling = next((word for word in ("stressed", "overwhelmed", "sad", "anxious", "bored")
                        if word in text), "")
        messages = {
            "stressed": "That sounds like a lot. We can make it smaller: pick one task and focus for five minutes.",
            "overwhelmed": "Let's simplify. Tell me the most urgent thing, and we can break it into a first step.",
            "sad": "I’m sorry you’re having a rough moment. We can take things slowly, or you can tell me what’s on your mind.",
            "anxious": "That sounds uncomfortable. We can slow down and turn the next task into one manageable step.",
            "bored": "Want to switch things up? I can suggest what’s next or help you pick a quick task.",
        }
        return Reply(messages.get(feeling, "I’m listening. Tell me a little more, or ask me to help with a task."))

    def _do_add_task(self, command, **_kwargs):
        now = self.now()
        title = command.params.get("title") or ""
        if not title:
            return Reply("What should I add? Say the task and a deadline.")
        when = command.params.get("when") or (now + timedelta(days=1)).replace(
            hour=18, minute=0, second=0, microsecond=0)
        minutes = command.params.get("minutes") or 45
        rule = command.params.get("repeat_rule")
        detail = classify_task_detail(title, estimated_minutes=minutes)
        task = self.repo.create_task(
            title=title, deadline=when.isoformat(), estimated_minutes=int(minutes),
            load_level=detail["level"], status="pending", repeat_rule=rule,
        )
        self._remember(f"adding “{task.title}”",
                       lambda task_id=task.id: self.repo.delete_task(task_id))
        repeat = f" Repeats {rule}." if rule else ""
        return Reply(
            f"Added “{task.title}” — {_fmt_when(when, now)}, about {_fmt_minutes(minutes)}."
            + repeat,
            action={"navigate": "today", "refresh": True},
            changed=True, kind="success", speech_kind="action",
        )

    def _do_complete_task(self, command, **_kwargs):
        chosen = command.params.get("chosen")
        task = chosen if chosen is not None else None
        if task is None:
            task, ask = self._match(command.params.get("title"), intent="complete_task")
            if ask is not None:
                return ask
        self.repo.update_task(task.id, status="completed")
        self._remember(f"completing “{task.title}”",
                       lambda task_id=task.id: self.repo.update_task(task_id,
                                                                     status="pending"))
        return Reply(f"Marked “{task.title}” as done.", action={"refresh": True},
                     changed=True, kind="success", speech_kind="action")

    def _do_pin_task(self, command, **_kwargs):
        task, ask = self._match(command.params.get("title"), intent="pin_task",
                               tasks=self.tasks())
        if ask is not None:
            return ask
        self.repo.update_task(task.id, pinned=1)
        self._remember(f"pinning “{task.title}”",
                       lambda task_id=task.id: self.repo.update_task(task_id, pinned=0))
        return Reply(f"Pinned “{task.title}” to the top of the plan.",
                     action={"refresh": True}, changed=True, kind="success",
                     speech_kind="action")

    def _do_unpin_task(self, command, **_kwargs):
        task, ask = self._match(command.params.get("title"), intent="unpin_task",
                                tasks=self.tasks())
        if ask is not None:
            return ask
        self.repo.update_task(task.id, pinned=0)
        self._remember(f"unpinning “{task.title}”",
                       lambda task_id=task.id: self.repo.update_task(task_id, pinned=1))
        return Reply(f"Unpinned “{task.title}”.", action={"refresh": True},
                     changed=True, kind="success", speech_kind="action")

    def _do_start_focus(self, command, **_kwargs):
        title = command.params.get("title")
        if title:
            task, ask = self._match(title, intent="start_focus")
            if ask is not None:
                return ask
            return Reply(f"Focusing on “{task.title}” for {_fmt_minutes(task.estimated_minutes)}.",
                         action={"focus": task.id}, speech_kind="action")
        return Reply("Sure — here's what to start with.", action={"focus_next": True},
                     speech_kind="action")

    def _do_undo(self, _command, **_kwargs):
        if self.history is None:
            return Reply("There's nothing I can undo yet.")
        try:
            label = self.history.undo()
        except Exception as exc:
            return Reply(f"I couldn't undo that: {exc}", kind="error")
        if label is None:
            return Reply("Nothing to undo — the last change is already gone.")
        return Reply(f"Undid {label}.", action={"refresh": True}, changed=True,
                     kind="success", speech_kind="action")

    def _do_query_review(self, _command, **_kwargs):
        overview = week_overview(self.repo.list_study_sessions(), self.tasks(),
                                 today=self.now())
        if not overview["minutes"] and not overview["sittings"]:
            return Reply("No sessions recorded this week yet. Start a focus session "
                         "and I'll keep count.", action={"navigate": "review"})
        message = (f"This week: {_fmt_minutes(overview['minutes'])} in "
                   f"{overview['sittings']} session"
                   f"{'s' if overview['sittings'] != 1 else ''}, "
                   f"{overview['finished_tasks']} task"
                   f"{'s' if overview['finished_tasks'] != 1 else ''} finished.")
        best = (overview.get("best_hours") or [None])[0]
        if best:
            message += f" Your strongest hour is {best['hour']:02d}:00."
        return Reply(message, action={"navigate": "review"})

    def _do_stop_focus(self, _command, *, in_focus=False, **_kwargs):
        if not in_focus:
            return Reply("There's no focus session running right now.")
        return Reply("Session stopped. Nice work — I saved what you did.",
                     action={"stop_focus": True}, changed=True)

    def _do_query_next(self, _command, **_kwargs):
        settings = self.settings()
        plan = generate_schedule(self.pending(), available_minutes=settings.minutes,
                                 energy=settings.energy, study_start=settings.study_start,
                                 study_end=settings.study_end)
        if not plan["scheduled"]:
            if not self.pending():
                return Reply("Nothing is waiting — add a task when you're ready.")
            return Reply("Nothing fits in the time you have. Give me more minutes "
                         "or clear a little space.")
        item = plan["scheduled"][0]
        minutes = item.get("scheduled_minutes") or item.get("estimated_minutes") or 30
        return Reply(f"Start with “{item['title']}” — {_fmt_minutes(minutes)}, "
                     f"{_fmt_when(item.get('deadline'), self.now())}.",
                     action={"focus": item.get("id")})

    def _do_query_today(self, _command, **_kwargs):
        now = self.now()
        due = []
        for task in self.pending():
            try:
                moment = datetime.fromisoformat(str(task.deadline).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=now.tzinfo)
            if moment.date() <= now.date():
                due.append(task)
        if not due:
            return Reply("Nothing is due today. Your plan is clear.")
        names = ", ".join(f"“{task.title}”" for task in due[:3])
        extra = f" and {len(due) - 3} more" if len(due) > 3 else ""
        return Reply(f"Due today: {names}{extra}.", action={"navigate": "today"})

    def _do_query_week(self, _command, **_kwargs):
        settings = self.settings()
        plan = plan_week(self.pending(), daily_minutes=settings.minutes,
                         energy=settings.energy, study_start=settings.study_start,
                         study_end=settings.study_end)
        planned = sum(day["used_minutes"] for day in plan["days"])
        count = sum(len(day["blocks"]) for day in plan["days"])
        risks = len(plan["at_risk"]) + len(plan["late"])
        message = f"{count} study blocks over {_fmt_minutes(planned)} in the next 7 days."
        if risks:
            message += f" {risks} task{'s' if risks != 1 else ''} may not fit before the deadline."
        return Reply(message, action={"navigate": "week"})

    def _do_query_overdue(self, _command, **_kwargs):
        now = self.now()
        overdue = []
        for task in self.pending():
            try:
                moment = datetime.fromisoformat(str(task.deadline).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=now.tzinfo)
            if moment < now:
                overdue.append(task)
        if not overdue:
            return Reply("Nothing is overdue. You're on top of it.")
        names = ", ".join(f"“{task.title}”" for task in overdue[:3])
        extra = f" and {len(overdue) - 3} more" if len(overdue) > 3 else ""
        return Reply(f"Overdue: {names}{extra}. Want me to pin one so it comes first?")

    def _do_query_stats(self, _command, **_kwargs):
        sessions = self.repo.list_study_sessions()
        minutes = minutes_today(sessions, today=self.now())
        days = streak(sessions, today=self.now())
        pending = len(self.pending())
        parts = [f"{pending} open task{'s' if pending != 1 else ''}"]
        if minutes:
            parts.append(f"{_fmt_minutes(minutes)} studied today")
        if days:
            parts.append(f"{days}-day streak")
        return Reply(", ".join(parts) + ".", action={"navigate": "today"})

    def _do_set_time(self, command, **_kwargs):
        minutes = int(command.params.get("minutes") or 0)
        if not 15 <= minutes <= 720:
            return Reply("I can plan between 15 minutes and 12 hours a day.")
        return Reply(f"Planning {_fmt_minutes(minutes)} today.", action={"minutes": minutes},
                     changed=True)

    def _do_set_energy(self, command, **_kwargs):
        level = command.params.get("level", "Medium")
        return Reply({"Low": "Low energy it is — lighter tasks first.",
                      "High": "High energy — I'll put the demanding work first."}.get(
                          level, "Balanced plan it is."),
                     action={"energy": level}, changed=True)

    def _do_navigate(self, command, **_kwargs):
        view = command.params.get("view", "today")
        return Reply(f"Opening {view}.", action={"navigate": view})
