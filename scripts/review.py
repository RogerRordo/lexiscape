"""Select reproducible review samples from the baseline EDA export."""

import argparse
import csv
import random
from collections import defaultdict
from html import escape
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

from explore import BASELINE, OUT, ZIP, rows

DIR = OUT.parent / "review"


def sample():
    with BASELINE.open(encoding="utf8") as file:
        pool = {r["photo_id"]: r for r in csv.DictReader(file)}
    with OUT.open(encoding="utf8") as file:
        fresh = list(csv.DictReader(file))
    lookup = defaultdict(list)
    for item in [*pool.values(), *fresh]:
        lookup[item["photo_id"]].append(item)
    with ZipFile(ZIP) as z:
        for row in rows(z, "photos"):
            for item in lookup.get(row["photo_id"], ()):
                item["url"] = row["photo_image_url"]
        for row in rows(z, "keywords"):
            for item in lookup.get(row["photo_id"], ()):
                a, b = [float(row[f"ai_service_{i}_confidence"] or -1) for i in (1, 2)]
                if max(a, b * 100 if b <= 1 else b) == float(item["score"]) and (
                    "keyword" not in item or row["keyword"] == item["lemma"]
                ):
                    item.update(keyword=row["keyword"], a=a, b=b, scaled=max(a, b) < 85)
    rng = random.Random(42)
    selected = []
    for low in (85, 90, 95):
        groups = defaultdict(list)
        for r in pool.values():
            if low <= float(r["score"]) < (low + 5 if low < 95 else 101):
                groups[r["scaled"], float(r["crop"]) < 0.60].append(r)
        print(low, {k: len(v) for k, v in groups.items()})
        for group in groups.values():
            rng.shuffle(group)
        for _ in range(2):
            for key in sorted(groups):
                selected.append(groups[key].pop())
    seen = {r["photo_id"] for r in selected}
    words = {r["lemma"] for r in selected}
    remaining = [
        r for r in fresh if r["photo_id"] not in seen and r["lemma"] not in words
    ]
    selected.extend(random.Random(2026).sample(remaining, 16))
    with (DIR / "sample.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=selected[0].keys())
        writer.writeheader()
        writer.writerows(selected)


def preview(download):
    from PIL import Image, ImageOps

    with (DIR / "sample.csv").open(encoding="utf8") as file:
        records = list(csv.DictReader(file))
    page = [
        """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Lexiscape 图词复核</title><style>
body{background:#161818;color:#eee;font:16px/1.5 sans-serif;margin:3%}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr));gap:24px}
article{background:#242929;padding:14px;border-radius:12px}
section{display:flex;align-items:center;gap:4%}img{width:100%;display:block}
section>img{width:56%;max-height:350px;object-fit:contain}
aside{position:relative;width:40%}span{position:absolute;top:48%;height:22%;width:100%;background:#fcc63b42;outline:1px dashed #ffdc75}
body:has(input:not(:checked)) span{display:none}p{color:#c6cdcc;font-size:14px}
</style><h1>Lexiscape 图词复核</h1><label><input type="checkbox" checked>标记预设文字区（48%–70%）</label><p>左侧为完整构图，右侧为竖屏居中裁切。前 24 张为分层抽样，其余为独立复核。下方保留词典原文。</p><main>"""
    ]
    for i, r in enumerate(records, 1):
        pid = r["photo_id"]
        if not pid.replace("_", "").replace("-", "").isalnum():
            raise ValueError(pid)
        path = DIR / (pid + ".jpg")
        if not path.exists() and download:
            url = r["url"]
            if urlsplit(url).netloc != "images.unsplash.com" or not url.startswith(
                "https://"
            ):
                raise ValueError(url)
            with urlopen(
                url + ("&" if "?" in url else "?") + "w=720&q=85&fm=jpg", timeout=30
            ) as resp:
                data = resp.read()
            from io import BytesIO

            with Image.open(BytesIO(data)) as im:
                im.verify()
            path.write_bytes(data)
        with Image.open(path) as im:
            photo = ImageOps.exif_transpose(im).convert("RGB")
            ImageOps.fit(photo, (393, 852)).save(DIR / f"crop-{i}.jpg", quality=92)
        title = escape(f"{i:02} · {r['keyword']} → {r['lemma']}  /{r['phonetic']}/")
        page.append(f"""<article><h3>{title}</h3><section><img src="{path.name}"><aside><img src="crop-{i}.jpg"><span></span></aside></section>
        <p>关联 {float(r["score"]):.2f}　保留 {float(r["crop"]):.0%}</p>{escape(r["translation"]).replace(chr(92) + "n", "<br>")}</article>""")
    (DIR / "index.html").write_text("".join(page) + "</main>", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--download", action="store_true", help="Fetch missing 720px previews"
    )
    args = parser.parse_args()
    DIR.mkdir(parents=True, exist_ok=True)
    sample()
    preview(args.download)
