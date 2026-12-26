import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from lexiscape.audit import RESERVE, Ledger, parse
from lexiscape.select import history, select


def row(photo="a", score="95", word="collar"):
    return {
        "photo_id": photo,
        "score": score,
        "crop": ".6",
        "keyword": word,
        "lemma": word,
        "translation": "n. 衣领, 颈圈",
    }


def response(text):
    return {
        "usage": {"prompt_tokens": 100, "completion_tokens": 10},
        "choices": [{"message": {"content": text}}],
    }


class AuditTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db"

    def ledger(self):
        ledger = Ledger(self.path, "pilot", RESERVE)
        self.addCleanup(ledger.db.close)
        return ledger

    def test_exact(self):
        for value in [
            '{"领子":"颈圈"}',
            '{"collar":"衣服"}',
            '{"collar":"颈圈","collar":"衣领"}',
            "[]",
            "bad",
        ]:
            self.assertEqual(parse(value, "collar", ["衣领", "颈圈"]), ("invalid", ""))

    def test_resumed_budget_and_cache(self):
        send = Mock(return_value=response('{"collar":"颈圈"}'))
        ledger = self.ledger()
        self.assertEqual(ledger.check(row(), b"photo"), ("unseen", ""))
        self.assertEqual(ledger.check(row(), b"photo", send), ("accept", "颈圈"))
        resumed = self.ledger()
        self.assertEqual(resumed.check(row(), b"photo", send), ("accept", "颈圈"))
        self.assertEqual(resumed.spent(), 280)
        with self.assertRaises(RuntimeError):
            resumed.check(row(), b"new crop", send)
        send.assert_called_once()

    def test_uncertain_charge(self):
        send = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            self.ledger().check(row(), b"x", send)
        with self.assertRaises(RuntimeError):
            self.ledger().check(row(), b"x", send)
        self.assertEqual(self.ledger().spent(), RESERVE)
        send.assert_called_once()

    def test_reject_cached(self):
        send = Mock(return_value=response("{}"))
        for _ in range(2):
            self.assertEqual(self.ledger().check(row(), b"x", send), ("reject", ""))
        send.assert_called_once()

    def test_budget_across_tiers(self):
        rows = [row(str(i), str(93 - i * 5)) for i in range(11)]
        review = Mock(return_value=("reject", ""))
        self.assertFalse(select(rows, review)[0])
        self.assertEqual(review.call_count, 10)

    def test_commit_and_history(self):
        commit = Mock(side_effect=[False, True])
        result, _ = select(
            [row(), row("b", ""), row("c", "40")],
            lambda r: ("accept", "颈圈"),
            commit=commit,
        )
        self.assertEqual([r["photo_id"] for r in result], ["b"])
        folder = self.path.parent / "batch"
        folder.mkdir()
        manifest = folder / "manifest.csv"
        manifest.write_text("photo_id,lemma\nb,collar\n")
        words, photos = history(folder.parent)
        review = Mock()
        select(
            [row(), row("b", word="fern")], review, used_words=words, used_photos=photos
        )
        review.assert_not_called()
        manifest.write_text("photo_id,missing\n")
        with self.assertRaises(ValueError):
            history(folder.parent)
