"""Build a small, reviewed public catalog without rendering any wallpaper."""

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from .library import active, approved
from .matching import match
from .models import Approved, Catalog, Item
from .render import IPHONE_16_PRO
from .sources import candidate_pool

PATH = Path("catalog.json")
START = "2026-12-27"
FIELDS = {
    "id",
    "photo_id",
    "lemma",
    "phonetic",
    "gloss",
    "author",
    "source",
    "photo_url",
}


def validate(obj: object) -> Catalog:
    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("start"), str)
        or not isinstance(obj.get("items"), list)
    ):
        raise ValueError("Expected catalog with start date and list of items")
    if set(obj) != {"start", "items"} or not obj["items"]:
        raise ValueError("Missing or unexpected catalog fields")
    date.fromisoformat(obj["start"])
    words: set[str] = set()
    photos: set[str] = set()
    for i, row in enumerate(obj["items"], 1):
        if (
            not isinstance(row, dict)
            or set(row) != FIELDS
            or type(row["id"]) is not int
            or row["id"] != i
            or not all(isinstance(row[key], str) for key in FIELDS - {"id"})
        ):
            raise ValueError(f"Invalid fields or ID in item {i}")
        pid = row["photo_id"]
        w = row["lemma"]
        if (
            pid in photos
            or w in words
            or not re.fullmatch("[a-z]+", w)
            or not re.fullmatch("[A-Za-z0-9_-]+", pid)
            or not re.fullmatch("[A-Za-z0-9_.-]+", row["author"])
            or row["photo_url"] != "https://unsplash.com/photos/" + pid
            or not re.fullmatch(
                # Older Unsplash photos use nested paths and JPEG extensions.
                r"https://images\.unsplash\.com/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+(?:\.(?i:jpe?g))?",
                row["source"],
            )
            or not row["phonetic"].strip()
            or not row["gloss"].strip()
        ):
            raise ValueError(f"Invalid or duplicate catalog item {i}")
        photos.add(pid)
        words.add(w)
    return cast(Catalog, obj)


def load(path: Path = PATH) -> Catalog:
    return validate(json.loads(path.read_text(encoding="utf8")))


def build(rows: Iterable[Approved | Item], previous: Catalog | None = None) -> Catalog:
    rows = list(rows)
    by_word = {r["lemma"]: r for r in rows}
    if len(by_word) != len(rows):
        raise ValueError("Duplicate lemma")
    previous = previous or {"start": START, "items": []}
    order: list[Approved | Item | None] = [None] * len(rows)
    for i, old in enumerate(previous["items"][: len(rows)]):
        order[i] = by_word.pop(old["lemma"], None)
    fresh = iter(
        sorted(
            by_word.values(), key=lambda r: hashlib.sha256(r["lemma"].encode()).digest()
        )
    )
    items: list[Item] = []
    for i, existing in enumerate(order, 1):
        r = existing or next(fresh)
        source = urlsplit(r["source"])._replace(query="", fragment="").geturl()
        items.append(
            {
                "id": i,
                "lemma": r["lemma"],
                "phonetic": r["phonetic"],
                "gloss": r["gloss"],
                "photo_id": r["photo_id"],
                "source": source,
                "photo_url": "https://unsplash.com/photos/" + r["photo_id"],
                "author": r["author"],
            }
        )
    return validate({"start": previous["start"], "items": items})


def export(count: int) -> int:
    data = Path("data")
    pool = candidate_pool(data, IPHONE_16_PRO)
    uri = (data / "cache/audit.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        edges = approved(pool, active(db, pool))
    obj = build(
        (edges[k] for k in match(edges, count)), load() if PATH.exists() else None
    )
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    tmp.replace(PATH)
    return len(obj["items"])
