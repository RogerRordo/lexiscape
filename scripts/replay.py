"""Compare retry limits offline, using only the original 200-photo trial A decisions."""

import csv
from collections import Counter

from trial import OUT, D, exact_choices, read

from lexiscape.select import history, select


def main():
    panel = read(D / "panel.json")
    votes = {}
    for i, item in enumerate(panel):
        if not item["options"]:
            for word in item["tags"][:20]:
                votes[item["pid"], word] = ""
            continue
        choices = exact_choices(item, read(D / f"W-{i:03}.json")["answer"])
        if choices is None:
            raise ValueError(f"Bad verifier response for {i}")
        for word in item["tags"][:20]:
            votes[item["pid"], word] = (
                choices.get(word, "") if word in item["arms"]["A"] else ""
            )

    def review(row):
        gloss = votes[row["photo_id"], row["lemma"]]
        return ("accept", gloss) if gloss else ("reject", "")

    root = OUT.parents[2]
    words, photos = history(root / "output")
    known = root / "data/known.txt"
    if known.exists():
        words.update(w.strip().lower() for w in known.read_text().splitlines())
    with OUT.with_name("pool.csv").open(encoding="utf8") as f:
        rows = [
            row for row in csv.DictReader(f) if (row["photo_id"], row["lemma"]) in votes
        ]
    buckets = Counter()
    for row in rows:
        score = row["score"]
        tier = (
            "missing"
            if not score
            else "70+"
            if float(score) >= 70
            else "40-70"
            if float(score) >= 40
            else "<40"
        )
        buckets[tier, review(row)[0]] += 1
    print(buckets)
    for attempts in (3, 5, 10):
        chosen, counts = select(
            rows, review, attempts=attempts, used_words=words, used_photos=photos
        )
        print(attempts, "reviewed", sum(counts.values()), "selected", len(chosen))
    path = D / "replay-A.csv"
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "photo_id",
                "lemma",
                "keyword",
                "score",
                "crop",
                "phonetic",
                "gloss",
            ],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(chosen)


if __name__ == "__main__":
    main()
