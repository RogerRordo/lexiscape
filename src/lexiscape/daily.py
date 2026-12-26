"""Standalone catalog renderer. Never contacts the review service."""

import io
import re
import tempfile
import time
from datetime import date, datetime, timedelta
from html import escape
from http.client import HTTPException
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from .models import Catalog, Item
from .photos import photo
from .render import render

Plan = list[tuple[str, Item]]
ZONE = ZoneInfo("Asia/Hong_Kong")
HOURS = (4, 16)


def current(now: datetime) -> tuple[date, int]:
    local = now.astimezone(ZONE)
    if local.hour < 4:
        return local.date() - timedelta(days=1), 16
    return local.date(), 4 if local.hour < 16 else 16


def slot(catalog: Catalog, day: date, hour: int) -> tuple[str, Item]:
    items = catalog["items"]
    index = (day - date.fromisoformat(catalog["start"])).days * 2 + HOURS.index(hour)
    return f"{day}-{hour:02}.jpg", items[index % len(items)]


def window(catalog: Catalog, day: date) -> Plan:
    return [
        slot(catalog, day + timedelta(days=i), h) for i in range(-1, 7) for h in HOURS
    ]


def selected(items: list[Item], ids: str | None, words: str | None) -> list[Item]:
    if ids is None and words is None:
        return items
    if ids == "" or words == "":
        raise ValueError("Empty selection")
    lookup = {str(r["id"]) if ids else r["lemma"]: r for r in items}
    keys = list(
        dict.fromkeys(k.strip().lower() for k in (ids or words or "").split(","))
    )
    if set(keys) - lookup.keys():
        raise ValueError("Unknown catalog selection")
    return [lookup[k] for k in keys]


def draw(row: Item, path: Path, offline: bool) -> None:
    for attempt in range(3):
        try:
            data = photo(Path("data/cache/photos"), row, False, not offline)
            break
        except (OSError, HTTPException):
            if attempt == 2 or offline:
                raise
            time.sleep(2**attempt)
    if not data:
        raise ValueError(f"Missing cached photo for {row['lemma']}")
    with Image.open(io.BytesIO(data)) as im:
        image, _ = render(im, row)
    tmp = path.with_suffix(".part")
    image.save(tmp, "JPEG", quality=94, subsampling=0, optimize=True, exif=b"")
    tmp.replace(path)


def site(catalog: Catalog, day: date, offline: bool) -> None:
    folder = Path("output/pages")
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink() or any(
        f.is_symlink()
        or not f.is_file()
        or not re.fullmatch(r"(index\.html|\d{4}-\d{2}-\d{2}-(04|16)\.jpg)", f.name)
        for f in folder.iterdir()
    ):
        raise ValueError("Unexpected content in Pages directory")
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp)
        build_site(catalog, day, offline, stage)
        old = set(folder.glob("????-??-??-??.jpg"))
        for path in stage.iterdir():
            dest = folder / path.name
            old.discard(dest)
            path.replace(dest)
        for stale in old:
            stale.unlink()


def build_site(catalog: Catalog, day: date, offline: bool, folder: Path) -> None:
    page = [
        '<!doctype html><html lang="zh-Hans"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>Lexiscape</title><style>body{max-width:45rem;margin:4vh auto;padding:1em;background:#f7f6f1;color:#282820}a{color:inherit}section{display:grid;grid-template-columns:1fr 1fr;gap:1rem}img{width:100%}p{line-height:1.6}</style>",
        "<h1>Lexiscape</h1><p>香港时间 · 每天 04:00 和 16:00 更新锁屏</p>",
    ]
    for name, row in window(catalog, day):
        draw(row, folder / name, offline)
        if name.endswith("-04.jpg"):
            page.append(f"<h2>{name[:10]}</h2><section>")
        page.append(
            f'<div><a href="{name}"><img loading="lazy" src="{name}" alt="{row["lemma"]}"></a>'
            f"<p>{name[11:13]}:00 · {row['lemma']} · {escape(row['gloss'])}<br>"
            f'<a href="{row["photo_url"]}">{escape(row["author"])} / Unsplash</a></p></div>'
        )
        if name.endswith("-16.jpg"):
            page.append("</section>")
    (folder / "index.html").write_text("\n".join(page) + "</html>", encoding="utf8")
