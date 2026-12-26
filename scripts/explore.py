"""Explore local Unsplash Lite and ECDICT snapshots, without fetching photos."""

import csv
import hashlib
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from lexiscape.sources import lexicon as read_lexicon
from lexiscape.sources import rank, rows, usable

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "data/raw/unsplash/lite.zip"
DICT = ROOT / "data/raw/ecdict/ecdict.csv"
OUT = ROOT / "data/cache/candidates.csv"
BASELINE = OUT.with_name("baseline85.csv")
DEFAULT_SCORE = 95
EXAMS = {"cet6", "ielts", "toefl", "gre"}


def lexicon(words):
    return read_lexicon(words, DICT)


def read_data(include_unscored=False):
    photos, tags, pairs = {}, set(), {}
    counts = Counter()
    with ZipFile(ZIP) as z:
        for row in rows(z, "photos"):
            w, h = int(row["photo_width"]), int(row["photo_height"])
            scale = max(1179 / w, 2556 / h)
            photos[row["photo_id"]] = (
                1179 * 2556 / (w * h * scale**2) if scale <= 1 else 0
            )
        for r in rows(z, "keywords"):
            counts["rows"] += 1
            p, k = r["photo_id"], r["keyword"].strip().lower()
            tags.add(k)
            a, b = [float(r[f"ai_service_{i}_confidence"] or -1) for i in (1, 2)]
            if 0 <= a <= 100:
                counts["first"] += 1
            if 0 <= b <= 1:
                counts["second_unit"] += 1
            elif 1 < b <= 100:
                counts["second_pct"] += 1
                counts["second_gap"] += b < 50
            if p not in photos:
                counts["orphan"] += 1
                continue
            if max(a, b) < 0:
                counts["no_score"] += 1
                if not include_unscored:
                    continue
            assert max(a, b) <= 100
            if re.fullmatch("[a-z]+", k):
                pairs[p, k] = (max(a, b), max(a, b * 100 if b <= 1 else b))
    print(
        counts,
        "photos",
        len(photos),
        "resolution",
        sum(x > 0 for x in photos.values()),
        "crop",
        sum(x >= 0.45 for x in photos.values()),
        "tags",
        len(tags),
        "single",
        sum(bool(re.fullmatch("[a-z]+", k)) for k in tags),
    )
    return photos, pairs


def allocate(edges, entries, photos, save=None):
    by_word, top = defaultdict(list), {}
    for (p, w), score in edges.items():
        by_word[w].append((-score, -photos[p], p))
        top[p] = min(top.get(p, (float("inf"), "")), (-score, w))

    def priority(w):
        return (
            min(by_word[w])[0],
            not EXAMS.intersection(entries[w]["tag"].split()),
            len(by_word[w]),
            w,
        )

    def select(order):
        used, selected = set(), []
        for w in sorted(by_word, key=order):
            for neg, crop, p in sorted(by_word[w]):
                if p not in used:
                    used.add(p)
                    e = entries[w]
                    selected.append(
                        (p, w, -neg, -crop, rank(e), e["phonetic"], e["translation"])
                    )
                    break
        return selected

    score_first = select(priority)
    selected = select(lambda w: (len(by_word[w]), priority(w)))
    if not by_word:
        print("0 0 0 0 0 0 - - 0")
        return
    sizes = list(map(len, by_word.values()))
    print(
        len(top),
        len(edges),
        len(by_word),
        len({w for _, w in top.values()}),
        len(score_first),
        len(selected),
        round(statistics.mean(sizes), 2),
        statistics.median(sizes),
        sizes.count(1),
    )
    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        with save.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "photo_id",
                    "lemma",
                    "score",
                    "crop",
                    "rank",
                    "phonetic",
                    "translation",
                ]
            )
            writer.writerows(selected)
        for strategy, sample in [("score", score_first), ("scarcity", selected)]:
            scores = [item[2] for item in sample]
            print(
                strategy,
                "first24",
                statistics.mean(scores[:24]),
                "all",
                statistics.mean(scores),
            )


def main():
    for path in (ZIP, DICT):
        with path.open("rb") as f:
            print(path.name, hashlib.file_digest(f, "sha256").hexdigest())
    photos, pairs = read_data(include_unscored=True)
    words = {k for p, k in pairs}
    mapping, entries = lexicon(words)
    valid = {k: w for k, w in mapping.items() if usable(w, entries[w])}
    print(
        "all singles",
        len(words),
        "mapped",
        len(mapping),
        "lemmas",
        len(set(mapping.values())),
        "eligible",
        len(set(valid.values())),
    )
    print(
        "mode crop threshold photos pairs words image-first score-first scarcity-first mean median singleton"
    )
    for mode, crop in [(0, 0.45), (1, 0.45), (1, 0.30), (1, 0.60)]:
        edges = {}
        labels = {}
        for (p, k), scores in pairs.items():
            if photos[p] >= crop and k in valid:
                key = p, valid[k]
                if key not in edges or scores[mode] > edges[key]:
                    edges[key] = scores[mode]
                    labels[key] = k
        if mode and crop == 0.45:
            for floor in (70, 40):
                print(mode, crop, f"{floor}+missing", end=" ")
                allocate(
                    {k: v for k, v in edges.items() if v >= floor or v < 0},
                    entries,
                    photos,
                )
            OUT.parent.mkdir(parents=True, exist_ok=True)
            with OUT.with_name("pool.csv").open("w", encoding="utf8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [
                        "photo_id",
                        "lemma",
                        "keyword",
                        "score",
                        "crop",
                        "phonetic",
                        "translation",
                    ]
                )
                for (p, w), v in sorted(edges.items()):
                    writer.writerow(
                        [
                            p,
                            w,
                            labels[p, w],
                            v if v >= 0 else "",
                            photos[p],
                            entries[w]["phonetic"],
                            entries[w]["translation"],
                        ]
                    )
        for threshold in (
            [95, 90, 85, 80, 70, 60, 50, 40, 30, 0, -1]
            if crop == 0.45 and mode
            else [85]
        ):
            print(mode, crop, threshold, end=" ")
            allocate(
                {k: v for k, v in edges.items() if v >= threshold},
                entries,
                photos,
                save={85: BASELINE, DEFAULT_SCORE: OUT}.get(threshold)
                if mode and crop == 0.45
                else None,
            )


if __name__ == "__main__":
    main()
