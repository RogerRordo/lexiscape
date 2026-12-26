"""Read local Unsplash Lite and ECDICT snapshots."""

import csv
import re
from collections import defaultdict
from collections.abc import Iterator
from io import TextIOWrapper
from pathlib import Path
from typing import TypedDict
from zipfile import ZipFile

from .models import Candidate, Pair, Pool, Size
from .review import senses

STOP = {
    "photography",
    "photographer",
    "outdoor",
    "indoors",
    "outdoors",
    "portrait",
    "wallpaper",
    "background",
    "texture",
    "illustration",
    "landscape",
    "scenery",
    "monochrome",
    "blurry",
    "aerial",
    "architecture",
}


Row = dict[str, str]


class PhotoMetadata(TypedDict):
    crop: float
    source: str
    author: str
    photo_url: str


def lexicon(words: set[str], path: Path) -> tuple[dict[str, str], dict[str, Row]]:
    entries: dict[str, Row] = {}
    parents: dict[str, set[str]] = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["word"]
            if not re.fullmatch("[a-z]+", key):
                continue
            keep = key in words
            for part in row["exchange"].split("/"):
                kind, _, form = part.partition(":")
                if kind in {"s", "p", "d", "i", "3"} and form in words and form != key:
                    parents[form].add(key)
                    keep = True
                if kind == "0" and key in words and form != key:
                    parents[key].add(form)
            if keep:
                entries[key] = row
    # An explicit base may lack a reciprocal exchange field.
    missing = {word for group in parents.values() for word in group} - entries.keys()
    if missing:
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row["word"] in missing:
                    entries[row["word"]] = row
    mapping = {}
    for word in words:
        bases = parents.get(word, {word})
        if len(bases) == 1:
            base = next(iter(bases))
            if base in entries:
                mapping[word] = base
    return mapping, entries


def rank(entry: Row) -> int:
    for field in ("frq", "bnc"):
        value = int(entry[field] or 0)
        if value > 0:
            return value
    return 0


def usable(word: str, entry: Row) -> bool:
    return (
        word not in STOP
        and 3000 < rank(entry) <= 20000
        and bool(entry["phonetic"].strip())
        and re.search("[一-鿿]", entry["translation"]) is not None
    )


def rows(z: ZipFile, table: str) -> Iterator[Row]:
    for name in sorted(n for n in z.namelist() if n.startswith(table + ".tsv")):
        with TextIOWrapper(z.open(name), encoding="utf-8-sig", newline="") as stream:
            yield from csv.DictReader(stream, delimiter="\t")


def candidates(raw: Path, size: Size) -> Iterator[Candidate]:
    width, height = size
    photos: dict[str, PhotoMetadata] = {}
    tags: dict[Pair, float] = {}
    with ZipFile(raw / "unsplash/lite.zip") as z:
        for row in rows(z, "photos"):
            photo_width, photo_height = (
                int(row["photo_width"]),
                int(row["photo_height"]),
            )
            if photo_width < width or photo_height < height:
                continue
            scale = max(width / photo_width, height / photo_height)
            crop = width * height / (photo_width * photo_height * scale**2)
            pid = row["photo_id"]
            if crop >= 0.45 and re.fullmatch(r"[\w-]+", pid):
                photos[pid] = {
                    "crop": crop,
                    "source": row["photo_image_url"],
                    "photo_url": row["photo_url"],
                    "author": row["photographer_username"],
                }
        for row in rows(z, "keywords"):
            pid = row["photo_id"]
            k = row["keyword"].strip().lower()
            if pid not in photos or not re.fullmatch("[a-z]+", k):
                continue
            a, b = [float(row[f"ai_service_{i}_confidence"] or -1) for i in (1, 2)]
            score = max(
                (v for v in (a, b * 100 if 0 <= b <= 1 else b) if 0 <= v <= 100),
                default=-1,
            )
            tags[pid, k] = max(score, tags.get((pid, k), -1))
    if not tags:
        raise ValueError("No matching photos and keywords")
    mapping, entries = lexicon({k for _, k in tags}, raw / "ecdict/ecdict.csv")
    valid = {k: w for k, w in mapping.items() if usable(w, entries[w])}
    pairs: dict[Pair, tuple[float, str]] = {}
    for (pid, k), score in tags.items():
        lemma = valid.get(k)
        if lemma and ((pid, lemma) not in pairs or score > pairs[pid, lemma][0]):
            pairs[pid, lemma] = (score, k)
    for (pid, w), (score, k) in pairs.items():
        if 0 <= score < 40:
            continue
        entry = entries[w]
        yield Candidate(
            photo_id=pid,
            lemma=w,
            keyword=k,
            score=score if score >= 0 else "",
            phonetic=entry["phonetic"],
            translation=entry["translation"],
            **photos[pid],
        )


def candidate_pool(data: Path, size: Size) -> Pool:
    """Use the same exclusions for preview, review, and catalog export."""
    known = data / "known.txt"
    skip = (
        set(known.read_text(encoding="utf8").lower().split())
        if known.exists()
        else set()
    )
    return {
        (r["photo_id"], r["lemma"]): r
        for r in candidates(data / "raw", size)
        if r["lemma"] not in skip and senses(r["translation"])
    }
