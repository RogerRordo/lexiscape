import csv
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from lexiscape.audit import RESERVE
from lexiscape.batch import run
from lexiscape.select import history


def reply(word, gloss):
    return {
        "usage": {"prompt_tokens": 100, "completion_tokens": 10},
        "choices": [{"message": {"content": '{"' + word + '":"' + gloss + '"}'}}],
    }


class BatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        pool = [
            {
                "lemma": w,
                "keyword": w,
                "photo_id": p,
                "translation": g,
                "score": 99,
                "crop": 0.57,
                "source": "https://images.unsplash.com/" + p,
            }
            for w, p, g in [("dune", "a", "沙丘"), ("spire", "b", "尖塔")]
        ]
        self.pool = pool
        self.enterContext(patch("lexiscape.sources.candidates", return_value=pool))
        self.enterContext(
            patch("lexiscape.album.render", side_effect=lambda im, row: (im.copy(), {}))
        )
        buf = io.BytesIO()
        Image.new("RGB", (1206, 2622)).save(buf, "JPEG")
        self.net = self.enterContext(
            patch(
                "lexiscape.photos.urlopen",
                side_effect=lambda *a, **k: io.BytesIO(buf.getvalue()),
            )
        )
        self.send = Mock(side_effect=[reply("dune", "沙丘"), reply("spire", "尖塔")])

    def test_dry_and_offline(self):
        self.assertEqual(run(self.root, "a", 3, dry=True)["matched"], 0)
        self.assertFalse(list(self.root.iterdir()))
        self.assertEqual(run(self.root, "a", 2)["total"], 0)
        self.net.assert_not_called()

    def album(self, name):
        return self.root / "output/library" / name

    def pairs(self, name):
        with (self.album(name) / "manifest.csv").open() as f:
            return {(r["photo_id"], r["lemma"]) for r in csv.DictReader(f)}

    def test_merge_across_runs(self):
        run(self.root, "one", 1, send=self.send, budget=RESERVE)
        run(self.root, "two", 2, send=self.send, budget=RESERVE)
        self.assertEqual(self.pairs("two"), {("a", "dune"), ("b", "spire")})
        self.assertEqual(run(self.root, "one", 2, dry=True)["matched"], 2)
        self.assertEqual(run(self.root, "one", 2)["total"], 2)
        self.assertEqual(self.pairs("one"), self.pairs("two"))
        self.assertEqual(self.send.call_count, 2)
        (self.root / "data/known.txt").write_text("Dune")
        run(self.root, "one", 2)
        self.assertEqual(self.pairs("one"), {("b", "spire")})
        self.assertEqual(len(list((self.album("one") / "images").glob("*.jpg"))), 1)

    def test_reassign_old_word_and_photo(self):
        run(self.root, "one", 1, send=self.send, budget=RESERVE)
        self.assertEqual(self.pairs("one"), {("a", "dune")})
        other = io.BytesIO()
        Image.new("RGB", (1206, 2622), "navy").save(other, "JPEG")
        self.net.side_effect = lambda *a, **k: io.BytesIO(other.getvalue())
        a, b = self.pool
        self.pool[:] = [
            a,
            dict(b, photo_id="a", source=a["source"]),
            dict(a, photo_id="b", source=b["source"]),
        ]
        self.send.side_effect = [reply("dune", "沙丘"), reply("spire", "尖塔")]
        run(self.root, "one", 2, send=self.send, budget=3 * RESERVE)
        self.assertEqual(self.pairs("one"), {("b", "dune"), ("a", "spire")})
        self.assertEqual(self.send.call_count, 3)
        with sqlite3.connect(self.root / "data/cache/audit.sqlite") as db:
            self.assertEqual(
                db.execute(
                    "select count(*) from decisions where status='accept'"
                ).fetchone()[0],
                3,
            )

    def test_interrupted_manifest(self):
        with (
            patch("lexiscape.album.save_manifest", side_effect=OSError("interrupted")),
            self.assertRaises(OSError),
        ):
            run(self.root, "one", 1, send=self.send, budget=RESERVE)
        self.assertEqual(run(self.root, "one", 1)["total"], 1)
        self.assertEqual(self.net.call_count, 2)
        self.send.assert_called_once()
        self.assertEqual(self.pairs("one"), {("a", "dune")})

    def test_budget_resume(self):
        with self.assertRaisesRegex(RuntimeError, "budget"):
            run(self.root, "one", 2, send=self.send, budget=RESERVE)
        result = run(self.root, "one", 2, send=self.send, budget=2 * RESERVE)
        self.assertEqual(result["total"], 2)
        self.assertEqual(self.send.call_count, 2)

    def test_download_failure(self):
        self.net.side_effect = TimeoutError()
        result = run(self.root, "one", 1, send=self.send, budget=RESERVE)
        self.assertEqual(result["failures"]["preview_error"], 2)
        self.send.assert_not_called()
        self.assertEqual(history(self.root / "output"), (set(), set()))

    def test_broken_history(self):
        folder = self.root / "output/other"
        folder.mkdir(parents=True)
        (folder / "manifest.csv").write_text("wrong,columns\n")
        self.assertEqual(run(self.root, "one", 1, dry=True)["matched"], 0)
        self.net.assert_not_called()

    def test_stop_after_three_errors(self):
        self.net.side_effect = TimeoutError()
        rows = [
            {
                "lemma": w,
                "keyword": w,
                "photo_id": w,
                "score": 99,
                "crop": 0.57,
                "translation": "沙丘",
                "source": "https://images.unsplash.com/test",
            }
            for w in ("dune", "spire", "fog", "shore")
        ]
        with (
            patch("lexiscape.sources.candidates", return_value=rows),
            self.assertRaisesRegex(RuntimeError, "consecutive"),
        ):
            run(self.root, "one", 1, send=self.send, budget=RESERVE)
        self.assertEqual(self.net.call_count, 3)
        self.send.assert_not_called()

    def test_previous_album_survives_failed_render(self):
        run(self.root, "one", 1, send=self.send, budget=RESERVE)
        with (
            patch("lexiscape.album.save_manifest", side_effect=OSError()),
            self.assertRaises(OSError),
        ):
            run(self.root, "one", 2, send=self.send, budget=2 * RESERVE)
        self.assertEqual(self.pairs("one"), {("a", "dune")})
        self.assertEqual(run(self.root, "one", 2)["total"], 2)
        self.assertEqual(self.send.call_count, 2)

    def test_reject_and_dictionary_change(self):
        self.send.side_effect = [
            reply("dune", "沙丘"),
            {
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                "choices": [{"message": {"content": "{}"}}],
            },
        ]
        run(self.root, "one", 2, send=self.send, budget=2 * RESERVE)
        run(self.root, "two", 2, send=self.send, budget=2 * RESERVE)
        self.assertEqual(self.send.call_count, 2)
        self.pool[0]["translation"] = "沙山"
        self.assertEqual(run(self.root, "one", 2, dry=True)["matched"], 0)

    def test_missing_image_rematches(self):
        run(self.root, "one", 2, send=self.send, budget=2 * RESERVE)
        (self.root / "data/cache/photos/2622/a.jpg").rename(self.root / "unavailable")
        with self.assertRaisesRegex(RuntimeError, "Incomplete rebuild"):
            run(self.root, "one", 2)
        self.assertEqual(len(self.pairs("one")), 2)
        result = run(self.root, "other", 2)
        self.assertEqual(result["total"], 1)
        self.assertEqual(self.pairs("other"), {("b", "spire")})
        self.assertEqual(self.send.call_count, 2)

    def test_review_without_hd_or_render(self):
        with patch("lexiscape.album.render") as render:
            result = run(
                self.root,
                "prepare",
                2,
                send=self.send,
                budget=2 * RESERVE,
                review_only=True,
            )
            self.assertEqual(result["matched"], 2)
            self.assertEqual(self.net.call_count, 2)
            render.assert_not_called()
            self.assertFalse((self.root / "output").exists())
