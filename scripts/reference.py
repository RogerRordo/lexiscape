"""Validate production audit against the frozen reference sample only."""

import argparse
import csv
import hashlib
import os
from collections import Counter
from contextlib import closing
from getpass import getpass
from pathlib import Path

from benchmark import ACCEPT, REJECT

from lexiscape.audit import UNIT, Ledger, client

CACHE = Path(__file__).resolve().parents[1] / "data/cache"
REVIEW = CACHE / "review"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    path = REVIEW / "sample.csv"
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "f26bda808e09a40834bc13ab606324943d44d9879f7f748d163a09fa4bae91da"
    ):
        raise ValueError("Unknown reference snapshot")
    with path.open() as f:
        rows = list(csv.DictReader(f))[:40]
    send = None
    if args.live:
        send = client(
            os.environ["DASHSCOPE_WORKSPACE_ID"],
            os.getenv("DASHSCOPE_API_KEY") or getpass("API key: "),
        )
    log = Ledger(CACHE / "audit.sqlite", "reference-40", UNIT // 10)
    counts = Counter()
    with closing(log.db), (CACHE / "reference-results.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["n", "lemma", "reference", "status", "gloss"])
        for i, row in enumerate(rows, 1):
            image = (REVIEW / f"crop-{i}.jpg").read_bytes()
            status, gloss = log.check(row, image, send)
            w = row["lemma"]
            group = (
                "positive"
                if w in ACCEPT
                else "negative"
                if w in REJECT
                else "uncertain"
            )
            writer.writerow([i, w, group, status, gloss])
            f.flush()
            counts[group, status] += 1
            if w in ACCEPT and ACCEPT[w] == gloss:
                counts["positive", "exact"] += 1
            if i % 10 == 0:
                print(
                    i,
                    "budget used incl. reserves (CNY)",
                    log.spent() / UNIT,
                    flush=True,
                )
        print(counts)
        print("Batch including earlier prompts")
        for status, n, cost, seconds in log.db.execute(
            "SELECT status,COUNT(*),SUM(cost),SUM(seconds) FROM audits WHERE batch=? GROUP BY status",
            (log.batch,),
        ):
            print(status, n, cost / UNIT, seconds)


if __name__ == "__main__":
    main()
