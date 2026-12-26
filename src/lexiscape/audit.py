"""SQLite ledger with durable reservations and transactional decision indexing."""

import hashlib
import sqlite3
import time
from pathlib import Path

from .library import remember, setup
from .models import ReviewInput, Transport, Verdict
from .review import RESERVE, Completion, parse, prepare
from .review import UNIT as UNIT
from .review import client as client
from .review import senses as senses


class Ledger:
    def __init__(self, path: Path, batch: str, budget: int = 0) -> None:
        self.db = sqlite3.connect(path)
        self.batch = batch
        self.budget = budget
        self.db.execute("""CREATE TABLE IF NOT EXISTS audits(
        digest TEXT PRIMARY KEY, batch TEXT, status TEXT, gloss TEXT, cost INTEGER,
        inputs INTEGER, outputs INTEGER, seconds REAL, model TEXT)""")

    def has_pending(self) -> bool:
        return (
            self.db.execute(
                "SELECT 1 FROM audits WHERE batch=? AND status='pending'", (self.batch,)
            ).fetchone()
            is not None
        )

    def spent(self) -> int:
        return int(
            self.db.execute(
                "SELECT COALESCE(SUM(cost),0) FROM audits WHERE batch=?", (self.batch,)
            ).fetchone()[0]
        )

    def check(
        self,
        row: ReviewInput,
        image: bytes,
        send: Transport | None = None,
        *,
        index: bool = False,
    ) -> Verdict:
        if index:
            setup(self.db)
        body, options = prepare(row, image)
        digest = hashlib.sha256(body).hexdigest()
        cached = self.db.execute(
            "SELECT status,gloss FROM audits WHERE digest=?", (digest,)
        ).fetchone()
        if cached:
            if cached[0] == "pending" and send:
                raise RuntimeError(
                    "Previous request unresolved. Check billing before resuming."
                )
            if index and cached[0] != "pending":
                remember(
                    self.db, row, "native", digest, cached[0], cached[1], self.batch
                )
                self.db.commit()
            return cached[0], cached[1]
        if send is None:
            return "unseen", ""
        if self.spent() + RESERVE > self.budget:
            raise RuntimeError("Batch budget insufficient for another request")
        self.db.execute(
            "INSERT INTO audits(digest,batch,status,cost) VALUES(?,?,'pending',?)",
            (digest, self.batch, RESERVE),
        )
        self.db.commit()
        start = time.monotonic()
        completion = Completion.decode(send(body))
        elapsed = time.monotonic() - start
        status, gloss = parse(completion.answer, row["lemma"], options)
        with self.db:
            self._settle(digest, completion, elapsed, (status, gloss))
            if index:
                remember(self.db, row, "native", digest, status, gloss, self.batch)
        return status, gloss

    def _settle(
        self, digest: str, result: Completion, seconds: float, verdict: Verdict
    ) -> None:
        status, gloss = verdict
        self.db.execute(
            "UPDATE audits SET status=?,gloss=?,cost=?,inputs=?,outputs=?,seconds=?,model=? WHERE digest=?",
            (
                status,
                gloss,
                result.cost,
                result.inputs,
                result.outputs,
                seconds,
                result.model,
                digest,
            ),
        )
        if status == "invalid":
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS malformed (digest TEXT PRIMARY KEY,answer TEXT)"
            )
            self.db.execute(
                "INSERT INTO malformed VALUES(?,?)", (digest, result.answer)
            )
