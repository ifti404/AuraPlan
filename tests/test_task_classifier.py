"""Mental-load classifier tests (Gamma)."""
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from task_classifier import classify_task, classify_task_detail  # noqa: E402


class ClassifierTests(unittest.TestCase):
    def test_study_guide_is_medium_not_high(self):
        # Regression: "study" (high) used to beat the longer "study guide"
        # (medium) match, so making a study guide looked like exam prep.
        self.assertEqual(classify_task("Study guide for chapter 5"), "medium")

    def test_exam_preparation_is_high(self):
        self.assertEqual(classify_task("Study for the biology exam"), "high")

    def test_writing_an_essay_is_high(self):
        self.assertEqual(classify_task("Write history essay"), "high")

    def test_phrase_match_beats_service_word(self):
        self.assertEqual(classify_task("Review notes"), "low")

    def test_problem_set_is_high(self):
        self.assertEqual(classify_task("Problem set 4"), "high")

    def test_matching_is_whole_word(self):
        # "examined" must not match "exam".
        self.assertEqual(classify_task("Examined the survey results"), "low")

    def test_long_block_without_keywords_is_high(self):
        self.assertEqual(classify_task("Meet with advisor", estimated_minutes=120), "high")

    def test_moderate_block_without_keywords_is_medium(self):
        self.assertEqual(classify_task("Meet with advisor", estimated_minutes=60), "medium")

    def test_default_level_is_used_when_nothing_matches(self):
        self.assertEqual(classify_task("Meet with advisor", default="medium"), "medium")

    def test_detail_reports_a_reason(self):
        detail = classify_task_detail("Write history essay")
        self.assertEqual(detail["level"], "high")
        self.assertTrue(detail["reason"])

    def test_invalid_default_is_rejected(self):
        with self.assertRaises(ValueError):
            classify_task_detail("Anything", default="urgent")


if __name__ == "__main__":
    unittest.main()
