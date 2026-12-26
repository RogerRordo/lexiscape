"""Offline regression tests for CLI, on-disk data, and review boundaries."""

import hashlib
import io
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from lexiscape.__main__ import dispatch
from lexiscape.audit import Ledger
from lexiscape.catalog import load, validate
from lexiscape.library import POLICY
from lexiscape.review import RESERVE, Completion, prepare

ROW = {"photo_id": "demo", "lemma": "paw", "keyword": "paw", "translation": "n. 爪"}


class ReviewContract(unittest.TestCase):
    def test_request_is_compatible_with_existing_cache(self):
        body, _ = prepare(ROW, b"thumb")
        self.assertEqual(
            hashlib.sha256(body).hexdigest(),
            "bbf68926f1da9ed5b0ec71171c11682e463a94c28f95f2f3083b77ebac97f2a0",
        )
        self.assertEqual(
            POLICY, "7ef77b80c8bfe085bd1e1d32ffbe37197251c93039fee14c43fcce78ef6e40a0"
        )

    def test_malformed_usage_keeps_reservation_and_blocks_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "audit.sqlite", "sample", 2 * RESERVE)
            send = Mock(
                return_value={"usage": {"prompt_tokens": True, "completion_tokens": 1}}
            )
            with closing(ledger.db):
                with self.assertRaisesRegex(ValueError, "token counts"):
                    ledger.check(ROW, b"photo", send, index=True)
                self.assertTrue(ledger.has_pending())
                self.assertEqual(ledger.spent(), RESERVE)
                with self.assertRaisesRegex(RuntimeError, "unresolved"):
                    ledger.check(ROW, b"photo", send, index=True)
                send.assert_called_once()

    def test_incomplete_choices(self):
        for choices in (None, [], [{}], [{"message": {"content": 42}}]):
            with self.subTest(choices=choices), self.assertRaises(ValueError):
                Completion.decode(
                    {
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                        "choices": choices,
                    }
                )

    def test_index_failure_does_not_partially_settle(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "audit.sqlite", "sample", RESERVE)
            send = Mock(
                return_value={
                    "usage": {"prompt_tokens": 2, "completion_tokens": 3},
                    "choices": [{"message": {"content": '{"paw":"爪"}'}}],
                }
            )
            with (
                closing(ledger.db),
                patch("lexiscape.audit.remember", side_effect=RuntimeError("index")),
            ):
                with self.assertRaisesRegex(RuntimeError, "index"):
                    ledger.check(ROW, b"photo", send, index=True)
                self.assertTrue(ledger.has_pending())
                self.assertEqual(ledger.spent(), RESERVE)


class CliContract(unittest.TestCase):
    def test_old_and_new_batch_forms(self):
        with (
            patch("lexiscape.__main__.run", return_value={}) as run,
            redirect_stdout(io.StringIO()),
        ):
            dispatch(["--batch", "test", "--dry-run"])
            dispatch(["batch", "--name", "test", "--dry-run"])
            self.assertEqual(run.call_count, 2)
            self.assertEqual(*run.call_args_list)
            self.assertTrue(run.call_args.kwargs["dry"])
            self.assertIsNone(run.call_args.kwargs["send"])

    def test_live_requires_budget(self):
        with (
            patch("lexiscape.__main__.client") as client,
            redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                dispatch(["--batch", "test", "--live"])
            client.assert_not_called()

    def test_list_uses_public_catalog(self):
        with redirect_stdout(io.StringIO()) as out:
            dispatch(["list"])
        items = load()["items"]
        self.assertEqual(len(out.getvalue().splitlines()), len(items))

    def test_catalog_rejects_invalid_fields(self):
        first = load()["items"][0]
        for item in [
            dict(first, id=True),
            dict(first, gloss=3),
            dict(first, source=None),
            dict(first, extra="private"),
        ]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate({"start": "2026-12-27", "items": [item]})
