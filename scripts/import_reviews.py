"""Explicit one-time reuse of the two reviewed legacy snapshots. Offline only."""

import csv
import hashlib
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from matching import load

from lexiscape.audit import prepare, senses
from lexiscape.library import remember, setup


def main():
    cache = Path("data/cache")
    _, rows, votes, _ = load()
    counts = Counter()
    with closing(
        sqlite3.connect(
            (cache / "audit.sqlite").resolve().as_uri() + "?mode=rw", uri=True
        )
    ) as db:
        setup(db)
        with db:
            for k, g in votes.items():
                # Absence from the top five isn't an explicit rejection.
                if not g or g not in senses(rows[k]["translation"]):
                    continue
                digest = hashlib.sha256(
                    (cache / "trial" / (k[0] + ".jpg")).read_bytes()
                ).hexdigest()
                remember(db, rows[k], "trial-A", digest, "accept", g, "trial-A+W")
                counts["trial"] += 1
            with (cache / "review/sample.csv").open() as f:
                rows = list(csv.DictReader(f))[:40]
            for i, r in enumerate(rows, 1):
                body, _ = prepare(r, (cache / f"review/crop-{i}.jpg").read_bytes())
                digest = hashlib.sha256(body).hexdigest()
                status, gloss = db.execute(
                    "SELECT status,gloss FROM audits WHERE digest=?", (digest,)
                ).fetchone()
                remember(db, r, "reference", digest, status, gloss, "reference-40")
                counts[status] += 1
        print(counts)


if __name__ == "__main__":
    main()
