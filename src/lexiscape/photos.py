"""Unsplash image cache and per-run failure policy."""

import io
from collections import Counter
from dataclasses import dataclass, field
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from PIL import Image, ImageOps

from .models import Photo
from .render import IPHONE_16_PRO

PREVIEW = (IPHONE_16_PRO[0] // 3, IPHONE_16_PRO[1] // 3)


def atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def photo(cache: Path, row: Photo, preview: bool, online: bool) -> bytes | None:
    size = PREVIEW if preview else IPHONE_16_PRO
    path = cache / str(size[1]) / (row["photo_id"] + ".jpg")
    if path.exists():
        return path.read_bytes()
    if not online:
        return None
    url = row["source"]
    if urlsplit(url).hostname != "images.unsplash.com" or not url.startswith(
        "https://"
    ):
        raise ValueError("Unknown photo source")
    url += ("&" if "?" in url else "?") + f"h={size[1]}&q=93&fm=jpg"
    with urlopen(url, timeout=30) as response:
        data: bytes = response.read()
    with Image.open(io.BytesIO(data)) as im:
        src = ImageOps.exif_transpose(im).convert("RGB")
        if src.width < size[0] or src.height < size[1]:
            raise ValueError("Undersized download")
        if preview:
            buf = io.BytesIO()
            ImageOps.fit(src, size, method=Image.Resampling.LANCZOS).save(
                buf, "JPEG", quality=91
            )
            data = buf.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic(path, data)
    return data


@dataclass(slots=True)
class PhotoStore:
    cache: Path
    live: bool = False
    download: bool = False
    failures: Counter[str] = field(default_factory=Counter, init=False)
    unavailable: set[tuple[str, bool]] = field(default_factory=set, init=False)
    consecutive: Counter[bool] = field(default_factory=Counter, init=False)

    def get(self, row: Photo, preview: bool) -> bytes | None:
        key = (row["photo_id"], preview)
        if key in self.unavailable:
            return None
        try:
            result = photo(
                self.cache,
                row,
                preview,
                self.live or (self.download and not preview),
            )
            self.consecutive[preview] = 0
        except (OSError, ValueError, HTTPException) as exc:
            self.failures["preview_error" if preview else "hd_error"] += 1
            self.consecutive[preview] += 1
            if self.consecutive[preview] >= 3:
                raise RuntimeError(
                    "Three consecutive photo errors. Check the source and resume."
                ) from exc
            result = None
        if result is None:
            self.unavailable.add(key)
        return result
