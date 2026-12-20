"""Deterministic keyword-based classification of academic task mental load."""
from __future__ import annotations

import re
from typing import Iterable

HIGH_LOAD_KEYWORDS = frozenset({
    "essay", "research", "analysis", "analyze", "proof", "derivation", "exam",
    "study for", "programming", "coding", "design", "presentation", "project",
    "thesis", "report", "problem set", "calculus", "reading comprehension",
    "assignment", "homework", "lab", "algorithm", "debug", "solve", "write",
    "draft", "outline", "revise", "memorize", "chapter", "practice problems",
    "case study", "midterm", "final", "quiz prep",
})
LOW_LOAD_KEYWORDS = frozenset({
    "review notes", "flashcards", "整理", "organize notes", "organize", "format",
    "submit", "upload", "email", "print", "citation", "bibliography",
    "proofread", "copy", "schedule", "administrative", "quizlet", "tidy",
    "download", "register", "book", "reply",
})
MEDIUM_LOAD_KEYWORDS = frozenset({
    "read", "study", "summarize", "summary", "practice", "prepare", "worksheet",
    "take notes", "study guide", "discussion", "language exercise",
})
# Long blocks of work with no keyword evidence are probably demanding.
LONG_TASK_MINUTES = 90

_WORD = re.compile(r"[\w]+(?:['’-][\w]+)*", re.UNICODE)


def _normalized(text: str) -> str:
    return " ".join(_WORD.findall(str(text).casefold()))


def _matches(text: str, keywords: Iterable[str]) -> set[str]:
    """Whole-word/phrase matches; a plural ``s`` is tolerated (essay/essays)."""
    normalized = _normalized(text)
    found = set()
    for keyword in keywords:
        phrase = _normalized(keyword)
        if phrase and re.search(rf"(?<!\w){re.escape(phrase)}(?:e?s)?(?!\w)", normalized):
            found.add(keyword)
    return found


def _suppress_contained(matches: dict[str, set[str]]) -> dict[str, set[str]]:
    """Drop a matched keyword when a longer matched phrase already contains it.

    Without this, "study" (high) and "study guide" (medium) can both match a
    title, and the shorter, more generic keyword would decide the result. The
    longer phrase is the more specific evidence, so it wins; a keyword that is
    only contained in a phrase of the *same* level is dropped too, so it is not
    counted twice.
    """
    phrases = {name: {keyword: _normalized(keyword) for keyword in keywords}
               for name, keywords in matches.items()}
    every_phrase = [phrase for group in phrases.values() for phrase in group.values()]
    kept: dict[str, set[str]] = {name: set() for name in matches}
    for name, group in phrases.items():
        for keyword, phrase in group.items():
            contained = any(
                other != phrase and f" {phrase} " in f" {other} "
                for other in every_phrase
            )
            if not contained:
                kept[name].add(keyword)
    return kept


def _weight(matches: set[str]) -> int:
    """Single words weigh 1; matched phrases weigh 2 because they are specific."""
    return sum(2 if " " in keyword else 1 for keyword in matches)


def _evidence(text: str, high_set, low_set, medium_set) -> dict[str, set[str]]:
    return _suppress_contained({
        "high": _matches(text, high_set),
        "low": _matches(text, low_set),
        "medium": _matches(text, medium_set),
    })


def classify_task_detail(title: str, description: str = "", *, estimated_minutes=None,
                         high_keywords=None, low_keywords=None, default: str = "low") -> dict:
    """Return ``{"level", "confidence", "reason"}`` for a task.

    Title evidence counts double description evidence. Clear high/medium/low matches
    win; mixed or moderate matches are classified as medium load.
    """
    if default not in {"high", "medium", "low"}:
        raise ValueError("default must be 'high', 'medium', or 'low'")
    high_set = HIGH_LOAD_KEYWORDS | frozenset(high_keywords or ())
    low_set = LOW_LOAD_KEYWORDS | frozenset(low_keywords or ())
    t = _evidence(title or "", high_set, low_set, MEDIUM_LOAD_KEYWORDS)
    d = _evidence(description or "", high_set, low_set, MEDIUM_LOAD_KEYWORDS)
    t_high, t_low, t_medium = t["high"], t["low"], t["medium"]
    d_high, d_low, d_medium = d["high"], d["low"], d["medium"]
    high_w = 2 * _weight(t_high) + _weight(d_high - t_high)
    low_w = 2 * _weight(t_low) + _weight(d_low - t_low)
    medium_w = 2 * _weight(t_medium) + _weight(d_medium - t_medium)

    if high_w and high_w >= medium_w and high_w >= low_w - 1:
        found = sorted(t_high | d_high)
        conf = "high" if high_w >= 2 * max(low_w, medium_w, 1) else "medium"
        return {"level": "high", "confidence": conf, "reason": f"matches: {', '.join(found)}"}
    if low_w and low_w > high_w + 1 and low_w >= medium_w:
        return {"level": "low", "confidence": "high" if not high_w else "medium",
                "reason": f"matches: {', '.join(sorted(t_low | d_low))}"}
    if medium_w or (high_w and low_w):
        found = sorted(t_medium | d_medium | t_high | d_high | t_low | d_low)
        return {"level": "medium", "confidence": "medium" if found else "low",
                "reason": f"moderate or mixed workload: {', '.join(found)}"}
    if high_w:
        return {"level": "high", "confidence": "high",
                "reason": f"matches: {', '.join(sorted(t_high | d_high))}"}
    if low_w:
        return {"level": "low", "confidence": "high",
                "reason": f"matches: {', '.join(sorted(t_low | d_low))}"}
    try:
        minutes = int(estimated_minutes) if estimated_minutes is not None else None
    except (TypeError, ValueError):
        minutes = None
    if minutes is not None and minutes >= LONG_TASK_MINUTES:
        return {"level": "high", "confidence": "low",
                "reason": f"no keywords, but {minutes} min is a long block"}
    if minutes is not None and minutes >= 45:
        return {"level": "medium", "confidence": "low",
                "reason": f"no keywords, but {minutes} min is a moderate block"}
    return {"level": default, "confidence": "low", "reason": "no keywords matched"}


def classify_task(title: str, description: str = "", *, high_keywords=None,
                  low_keywords=None, default: str = "low", estimated_minutes=None) -> str:
    """Return ``high``, ``medium`` or ``low``.

    Matching uses whole words/phrases, so e.g. ``examined`` does not match
    ``exam``. When a longer phrase matched, the shorter keywords it contains are
    ignored, so a "study guide" is medium work rather than a high-load "study".
    Callers can provide additional keyword collections.
    """
    return classify_task_detail(title, description, estimated_minutes=estimated_minutes,
                                high_keywords=high_keywords, low_keywords=low_keywords,
                                default=default)["level"]
