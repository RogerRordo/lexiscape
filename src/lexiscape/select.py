"""Select at most one photo per lemma. Consumers decide when a pair is committed."""

import csv
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path

from .models import Candidate, Verdict


def history(output: Path) -> tuple[set[str], set[str]]:
    words: set[str] = set()
    photos: set[str] = set()
    for path in sorted(output.glob("*/manifest.csv")):
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            if not {"photo_id", "lemma"} <= set(reader.fieldnames or []):
                raise ValueError(f"Invalid manifest: {path}")
            for row in reader:
                w = (row["lemma"] or "").strip().lower()
                p = (row["photo_id"] or "").strip()
                if not w or not p or w in words or p in photos:
                    raise ValueError(f"Invalid or duplicate entry in {path}")
                words.add(w)
                photos.add(p)
    return words, photos


class Selection(Candidate):
    gloss: str


Rank = tuple[float, float, str]
Group = dict[str, dict[str, tuple[Rank, Candidate]]]


def select(
    rows: Iterable[Candidate],
    review: Callable[[Candidate], Verdict],
    *,
    limit: int = 1000,
    attempts: int = 10,
    used_words: Iterable[str] = (),
    used_photos: Iterable[str] = (),
    commit: Callable[[Selection], bool] | None = None,
) -> tuple[list[Selection], Counter[str]]:
    if limit < 1 or attempts < 1:
        raise ValueError("Positive limits required")
    words, photos = set(used_words), set(used_photos)
    groups: list[Group] = [defaultdict(dict), defaultdict(dict)]
    for row in rows:
        w, p = row["lemma"], row["photo_id"]
        if w in words or p in photos:
            continue
        score = float(row["score"]) if row["score"] != "" else -1
        if score != -1 and not 40 <= score <= 100:
            continue
        tier = int(40 <= score < 70)
        key = (-score, -float(row["crop"]), p)
        if p not in groups[tier][w] or key < groups[tier][w][p][0]:
            groups[tier][w][p] = (key, row)
    chosen: list[Selection] = []
    tried: dict[str, set[str]] = defaultdict(set)
    counts: Counter[str] = Counter()
    for group in groups:

        def priority(w: str, group: Group = group) -> tuple[int, float, str]:
            options = group[w].values()
            return len(options), min(k[0] for k, _ in options), w

        for w in sorted(group, key=priority):
            if w in words:
                continue
            for key, row in sorted(group[w].values()):
                p = key[-1]
                if p in photos or p in tried[w]:
                    continue
                if len(tried[w]) >= attempts:
                    break
                status, gloss = review(row)
                counts[status] += 1
                if status == "unseen":
                    continue
                if status == "pending":
                    raise RuntimeError("Unresolved request")
                tried[w].add(p)
                if status != "accept" or not gloss:
                    continue
                pair: Selection = {**row, "gloss": gloss}
                if commit is not None and not commit(pair):
                    counts["failed_commit"] += 1
                    continue
                chosen.append(pair)
                words.add(w)
                photos.add(p)
                if len(chosen) == limit:
                    return chosen, counts
                break
    return chosen, counts
