"""Build a local 24-photo test album from existing arm A decisions."""

import csv
import json
from html import escape
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from explore import ZIP, rows
from PIL import Image, ImageDraw, ImageFont

from lexiscape.render import render
from lexiscape.select import history

CACHE = Path("data/cache")
OUT = Path("output/pilot-01")
PLAN = [
    "aurora",
    "staircase",
    "droplet",
    "dune",
    "bouquet",
    "skyscraper",
    "feather",
    "translucent",
    "bamboo",
    "silhouette",
    "waterfall",
    "fern",
    "horizon",
    "conifer",
    "fog",
    "nebula",
    "blossom",
    "egret",
    "bonfire",
    "tropical",
    "woodland",
    "wilderness",
    "spire",
    "fluffy",
]


def main():
    target = OUT / "images"
    target.mkdir(parents=True, exist_ok=True)
    with (CACHE / "trial/replay-A.csv").open() as f:
        pool = {r["lemma"]: r for r in csv.DictReader(f)}
    manifest = OUT / "manifest.csv"
    words, ids = history(OUT.parent)
    existing = []
    if manifest.exists():
        with manifest.open() as f:
            existing = list(csv.DictReader(f))
    if [r["lemma"] for r in existing] != PLAN[: len(existing)]:
        raise ValueError("Plan changed")
    if len(existing) < len(PLAN):
        with ZipFile(ZIP) as z:
            photos = {r["photo_id"]: r for r in rows(z, "photos")}
    board = Image.new("RGB", (1320, 4 * 512 + 18), "#f4f1ea")
    draw = ImageDraw.Draw(board)
    f = ImageFont.truetype("DejaVuSans.ttf", 18)
    cards = []
    for i, w in enumerate(PLAN):
        path = target / f"{i + 1:02}-{w}.jpg"
        if i >= len(existing):
            r = pool[w]
            pid = r["photo_id"]
            if w in words or pid in ids:
                raise ValueError("Duplicate " + w)
            with Image.open(CACHE / "hd" / f"{w}.jpg") as source:
                image, info = render(source, r, size=(1179, 2556))
            tmp = path.with_suffix(".part")
            image.save(tmp, "JPEG", quality=94, subsampling=0, optimize=True, exif=b"")
            tmp.replace(path)
            photo = photos[pid]
            existing.append(
                {
                    **r,
                    **info,
                    "filename": path.name,
                    "photo_url": photo["photo_url"],
                    "author": photo["photographer_username"],
                }
            )
            pending = manifest.with_suffix(".tmp")
            with pending.open("w", newline="", encoding="utf8") as out:
                writer = csv.DictWriter(out, fieldnames=existing[0].keys())
                writer.writeheader()
                writer.writerows(existing)
            pending.replace(manifest)
            words.add(w)
            ids.add(pid)
        x = 12 + (i % 6) * 218
        y = 18 + i // 6 * 512
        with Image.open(path) as im:
            if im.size != (1179, 2556):
                raise ValueError(path)
            board.paste(im.resize((205, 445), Image.Resampling.LANCZOS), (x, y))
        dark = (
            "dark"
            if w
            in (
                "staircase",
                "waterfall",
                "skyscraper",
                "conifer",
                "fog",
                "tropical",
                "wilderness",
            )
            else ""
        )
        cards.append(
            f'<figure><section><a href="images/{path.name}"><img loading="lazy" src="images/{path.name}" alt="{w}"></a><time class="{dark}"><span>9月12日 星期四</span>9:41</time></section><figcaption>{i + 1:02} · {w}　{escape(existing[i]["gloss"])} <a href="images/{path.name}" download>保存</a></figcaption></figure>'
        )
        draw.text((x + 5, y + 459), f"{i + 1:02}   {w}", fill="#282721", font=f)
    template = Path(__file__).with_suffix(".html").read_text()
    (OUT / "index.html").write_text(template.replace("FIGURES", "".join(cards)))
    board.save(OUT / "preview.jpg", quality=93, subsampling=0)
    with ZipFile(OUT / "Lexiscape-24.zip", "w", compression=ZIP_STORED) as z:
        for r in existing:
            z.write(target / r["filename"], r["filename"])
    (OUT / "run.json").write_text(
        json.dumps(
            {
                "size": [1179, 2556],
                "typeface": "Cormorant Garamond Italic",
                "weight": 335,
                "source": "trial A replay",
                "count": len(existing),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
