import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import trial
from trial_report import match


class TrialTest(unittest.TestCase):
    def test_closed_lexicon(self):
        r = {"options": {"collar": ["衣领", "颈圈"], "hound": ["猎犬"]}}
        self.assertEqual(trial.decisions(r, '{"choices":[2,0]}'), {"collar": "颈圈"})
        for invalid in (
            "[]",
            '{"choices":[2]}',
            '{"choices":[true,1]}',
            '{"choices":[0,2]}',
            "broken",
        ):
            self.assertIsNone(trial.decisions(r, invalid))

    def test_blind_and_free(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(trial, "D", Path(tmp)):
            (Path(tmp) / "photo.jpg").write_bytes(b"offline")
            r = {
                "pid": "photo",
                "tags": ["secret_tag"],
                "options": {"pet": ["宠物"]},
                "arms": {"B": ["pet"]},
            }
            texts = {
                a: json.loads(trial.request(r, a))["messages"][0]["content"][1]["text"]
                for a in "ABCVW"
            }
            self.assertIn("secret_tag", texts["A"])
            self.assertIn("secret_tag", texts["C"])
            self.assertNotIn("secret_tag", texts["B"])
            self.assertNotIn("secret_tag", texts["V"])
            self.assertNotIn("arms", texts["V"])
            self.assertNotIn("secret_tag", texts["W"])

    def test_exact(self):
        r = {"options": {"collar": ["衣领", "颈圈"], "hound": ["猎犬"]}}
        self.assertEqual(
            trial.exact_choices(r, '{"collar":"颈圈","hound":"衣领","extra":"词"}'),
            {"collar": "颈圈"},
        )
        self.assertIsNone(trial.exact_choices(r, "[]"))

    def test_match(self):
        edges = {(0, "ridge"): 1, (0, "glacier"): 0, (1, "glacier"): 0}
        self.assertEqual(match(edges), {0: "ridge", 1: "glacier"})

    def test_word_limit(self):
        result = {"answer": json.dumps({"words": [["Ice", "冰"]] * 6})}
        self.assertEqual(trial.words(result), ["ice"] * 5)
        self.assertIsNone(trial.words({"answer": "[]"}))
