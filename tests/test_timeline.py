"""Clock-time planning tests (Beta/Theta shared backend)."""
import sys
import unittest
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = str(ROOT / "app" / "backend")
if path not in sys.path:
    sys.path.insert(0, path)

from timeline import build_day, minutes_until  # noqa: E402

NOW = datetime(2026, 3, 4, 9, 7, 30, tzinfo=timezone.utc)


def blocks(*minutes):
    return [{"id": index + 1, "title": f"Task {index + 1}",
             "scheduled_minutes": value, "load_level": "medium"}
            for index, value in enumerate(minutes)]


class BuildDayTests(unittest.TestCase):
    def test_blocks_are_placed_with_breaks(self):
        day = build_day(blocks(45, 30), now=NOW)
        self.assertEqual([block["start"] for block in day["blocks"]], ["09:10", "10:05"])
        self.assertEqual([block["end"] for block in day["blocks"]], ["09:55", "10:35"])

    def test_start_time_is_not_in_the_past(self):
        early = datetime(2026, 3, 4, 6, 0, tzinfo=timezone.utc)
        day = build_day(blocks(30), now=early, start="09:00")
        self.assertEqual(day["blocks"][0]["start"], "09:00")

    def test_start_is_rounded_to_five_minutes(self):
        day = build_day(blocks(30), now=NOW)
        self.assertEqual(day["blocks"][0]["starts_at"].minute % 5, 0)

    def test_custom_start_and_break(self):
        day = build_day(blocks(20, 20), now=NOW, start="13:15", break_minutes=0)
        self.assertEqual([block["start"] for block in day["blocks"]], ["13:15", "13:35"])

    def test_zero_minute_blocks_are_skipped(self):
        day = build_day(blocks(0, 25), now=NOW)
        self.assertEqual(len(day["blocks"]), 1)
        self.assertEqual(day["blocks"][0]["minutes"], 25)

    def test_empty_day(self):
        self.assertEqual(build_day([], now=NOW), {"blocks": []})

    def test_original_keys_are_kept(self):
        day = build_day(blocks(30), now=NOW)
        block = day["blocks"][0]
        self.assertEqual(block["title"], "Task 1")
        self.assertEqual(block["id"], 1)
        self.assertIn("start_iso", block)
        self.assertIn("ends_at", block)

    def test_negative_break_is_rejected(self):
        with self.assertRaises(ValueError):
            build_day(blocks(30), now=NOW, break_minutes=-5)

    def test_minutes_until(self):
        target = NOW + timedelta(minutes=25)
        self.assertEqual(minutes_until(target, now=NOW), 25)
        self.assertEqual(minutes_until(target.isoformat(), now=NOW), 25)
        self.assertEqual(minutes_until(NOW - timedelta(minutes=10), now=NOW), -10)
        self.assertIsNone(minutes_until(None, now=NOW))


if __name__ == "__main__":
    unittest.main()
