"""Orchestrate discovery and local publication, keeping review state durable."""

import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from .album import publish
from .audit import UNIT, Ledger
from .library import active, approved, setup
from .matching import match
from .models import Candidate, Decision, Decisions, Pool, Report, Transport, Verdict
from .photos import PhotoStore
from .render import IPHONE_16_PRO
from .select import select
from .sources import candidate_pool


def discover(
    pool: Pool,
    decisions: Decisions,
    count: int,
    ledger: Ledger,
    send: Transport,
    photos: PhotoStore,
) -> Counter[str]:
    """Only discovery has a request limit. Previously reviewed pairs stay eligible."""
    counts: Counter[str] = Counter()
    attempts = Counter(
        word
        for (pid, word), (_, _, origin, _) in decisions.items()
        if origin == "native"
    )
    while True:
        chosen = match(approved(pool, decisions), count)
        if len(chosen) >= count:
            break
        remaining = [
            r for k, r in pool.items() if k not in decisions and attempts[k[1]] < 10
        ]
        if not remaining:
            break

        def review(row: Candidate) -> Verdict:
            key = row["photo_id"], row["lemma"]
            if attempts[key[1]] >= 10:
                return "unseen", ""
            preview = photos.get(row, True)
            if preview is None:
                return "unseen", ""
            status, gloss = ledger.check(row, preview, send, index=True)
            if status not in ("unseen", "pending"):
                attempts[key[1]] += 1
                decisions[key] = Decision(status, gloss, "native", "")
            return status, gloss

        # Prefer new words and free photos, then look for alternative edges.
        for blocked in (dict(chosen), {}):
            found, stats = select(
                remaining,
                review,
                limit=count - len(chosen),
                used_words=blocked.values(),
                used_photos=blocked,
            )
            counts.update(stats)
            if found or not blocked:
                break
            remaining = [
                r for r in remaining if (r["photo_id"], r["lemma"]) not in decisions
            ]
        if not found:
            break
    return counts


def run(
    root: Path,
    batch: str,
    count: int,
    *,
    dry: bool = False,
    send: Transport | None = None,
    budget: int = 0,
    download: bool = False,
    review_only: bool = False,
) -> Report:
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]*", batch) or count < 1:
        raise ValueError("Invalid batch name or count")
    data = root / "data"
    cache = data / "cache"
    db = cache / "audit.sqlite"
    parent = root / "output/library"
    pool = candidate_pool(data, IPHONE_16_PRO)
    report: Report = {
        "batch": batch,
        "pairs": len(pool),
        "words": len({w for _, w in pool}),
        "approved": 0,
    }
    if dry:
        decisions: Decisions = {}
        if db.exists():
            with closing(
                sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
            ) as conn:
                decisions = active(conn, pool)
        edges = approved(pool, decisions)
        plan = match(edges, count)
        report["approved"] = len(edges)
        report["matched"] = len(plan)
        report["sample"] = [word for _, word in plan[:10]]
        return report
    if parent.exists() and not db.exists():
        raise ValueError("Restore audit.sqlite before rebuilding")
    cache.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(db, "batch-" + batch, budget)
    photos = PhotoStore(cache / "photos", live=send is not None, download=download)
    with closing(ledger.db):
        setup(ledger.db)
        if send is not None and ledger.has_pending():
            raise RuntimeError("Unresolved billing for this batch")
        decisions = active(ledger.db, pool)
        stats = (
            discover(pool, decisions, count, ledger, send, photos)
            if send
            else Counter()
        )
        edges = approved(pool, active(ledger.db, pool))
        report["approved"] = len(edges)
        report["reviews"] = stats
        report["batch_cny"] = ledger.spent() / UNIT
    if review_only:
        report["matched"] = len(match(edges, count))
    else:
        total = publish(parent, batch, edges, count, photos) if edges else 0
        report["total"] = total
        report["reason"] = (
            "complete" if total == count else "partial" if total else "no_export"
        )
    report["failures"] = photos.failures
    return report
