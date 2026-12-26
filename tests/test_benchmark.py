import sqlite3
import unittest
from unittest.mock import patch

from scripts import benchmark as b


class BenchmarkTest(unittest.TestCase):
    @unittest.skipUnless(
        (b.REVIEW / "sample.csv").exists(), "Local review sample missing"
    )
    @patch.dict("os.environ", {"DASHSCOPE_API_KEY": "offline-test"})
    @patch.object(b, "urlopen", side_effect=AssertionError("Network call"))
    def test_offline(self, network):
        b.run()
        network.assert_not_called()

    def test_closed_choices(self):
        self.assertEqual(b.verdict('{"choice":2}', ["衣领", "颈圈"]), "颈圈")
        self.assertEqual(b.verdict('{"choice":0}', ["衣领"]), "")
        for reply in ("no", '{"choice":true}', '{"choice":-1}', '{"choice":3}', "{}"):
            self.assertIsNone(b.verdict(reply, ["衣领"]))

    def test_metrics(self):
        cases = [
            ("snake", "蛇"),
            ("collar", "衣领"),
            ("pillar", "柱子"),
            ("pub", "酒馆"),
            ("bow", None),
        ]
        result = b.evaluate([{"lemma": w, "gloss": g, "cost": 0} for w, g in cases])
        self.assertEqual(
            [
                result[k]
                for k in (
                    "false_accept",
                    "uncertain_accept",
                    "accepted_positive",
                    "exact_gloss",
                    "invalid",
                )
            ],
            [1, 1, 2, 1, 1],
        )

    @patch.object(b, "invoke")
    def test_budget_and_cache(self, mock):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE calls(id TEXT PRIMARY KEY, result TEXT)")
        mock.return_value = {
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
            "choices": [{"message": {"content": '{"choice":1}'}}],
        }
        args = db, "qwen3.5-flash", b"payload", ["柱子"]
        with self.assertRaises(RuntimeError):
            b.audit(*args, 0)
        mock.assert_not_called()
        self.assertEqual(b.audit(*args, 1)[0]["gloss"], "柱子")
        self.assertEqual(b.audit(*args, 0)[1], 0)
        mock.assert_called_once()
        mock.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            b.audit(db, args[1], b"other", args[3], 1)
        with self.assertRaises(RuntimeError):
            b.audit(db, args[1], b"other", args[3], 1)
        self.assertEqual(mock.call_count, 2)
        db.close()
