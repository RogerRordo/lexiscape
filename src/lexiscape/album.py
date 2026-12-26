"""Stage a complete local album before replacing a previous export."""

import csv
import io
import json
import shutil
import tempfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .matching import match
from .models import Approved, Edges, Layout, ManifestEntry, Pair
from .photos import PhotoStore, atomic
from .render import IPHONE_16_PRO, render


def save_manifest(path: Path, records: list[ManifestEntry]) -> None:
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)
    atomic(path, buf.getvalue().encode())


def export(stage: Path, edges: Edges, count: int, photos: PhotoStore) -> int:
    """Rematch around missing assets or unusable captions before publishing."""
    images = stage / "images"
    images.mkdir()
    built: dict[Pair, tuple[Path, Approved, Layout]] = {}
    while True:
        plan = match(edges, count)
        failed = set()
        for key in plan:
            if key in built:
                continue
            pair = edges[key]
            data = photos.get(pair, False)
            if data is None:
                photos.failures["no_hd"] += 1
                failed.add(key)
                continue
            try:
                with Image.open(io.BytesIO(data)) as src:
                    image, info = render(src, pair)
            except (ValueError, UnidentifiedImageError):
                photos.failures["render_error"] += 1
                failed.add(key)
                continue
            tmp = stage.parent / (pair["photo_id"] + "-" + pair["lemma"] + ".jpg")
            image.save(tmp, "JPEG", quality=94, optimize=True, subsampling=0, exif=b"")
            built[key] = tmp, pair, info
        if not failed:
            break
        for key in failed:
            del edges[key]
    records: list[ManifestEntry] = []
    for i, key in enumerate(plan, 1):
        tmp, row, layout = built[key]
        name = f"{i:04}-{row['lemma']}.jpg"
        tmp.replace(images / name)
        records.append({**row, **layout, "filename": name})
    if records:
        save_manifest(stage / "manifest.csv", records)
    return len(records)


def publish(
    parent: Path, batch: str, edges: Edges, count: int, photos: PhotoStore
) -> int:
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / batch
    backup = parent / ("." + batch + ".previous")
    if backup.exists() and not target.exists():
        backup.replace(target)
    for album in (backup, target):
        if not album.exists():
            continue
        info = album / "run.json"
        if not info.is_file() or json.loads(info.read_text()).get("version") != 2:
            raise ValueError("Unknown album directory")
        if {p.name for p in album.iterdir()} - {"images", "manifest.csv", "run.json"}:
            raise ValueError(f"Move extra files out of {album} before replacement")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / "album"
        stage.mkdir()
        n = export(stage, edges.copy(), count, photos)
        if not n:
            return 0
        if target.exists() and photos.failures:
            raise RuntimeError(
                "Incomplete rebuild due to image errors. Previous album retained."
            )
        settings = {"version": 2, "size": IPHONE_16_PRO, "target": count, "total": n}
        atomic(stage / "run.json", json.dumps(settings).encode())
        if backup.exists():
            shutil.rmtree(backup)
        if target.exists():
            target.replace(backup)
        try:
            stage.replace(target)
        except OSError:
            if backup.exists():
                backup.replace(target)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        return n
