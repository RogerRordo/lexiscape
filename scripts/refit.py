"""Reprint only the four pilot exceptions, without recording duplicate words."""

import csv
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from lexiscape.render import render

# Source rectangles visible in the four screenshots, normalized to the pilot.
VIEWS = {
    "skyscraper": (0.1333, 0.1255, 1.0, 0.9957),
    "dune": (0.0456, 0.4999, 0.5439, 1.0),
    "translucent": (0.2355, 0.3947, 0.8246, 0.9863),
    "spire": (0.0629, 0.1427, 0.8973, 0.9806),
}


def main():
    batch = Path("output/pilot-01")
    out = batch / "iphone16pro"
    out.mkdir(exist_ok=True)
    with (batch / "manifest.csv").open() as f:
        rows = {r["lemma"]: r for r in csv.DictReader(f)}
    board = Image.new("RGB", (4 * 304, 2 * 650), "#eeeae4")
    with ZipFile(out / "Lexiscape-4.zip", "w") as archive:
        for i, (word, rect) in enumerate(VIEWS.items()):
            with Image.open(f"data/cache/hd16/{word}.jpg") as source:
                image, info = render(source, rows[word], viewport=rect)
            print(word, info)
            path = out / rows[word]["filename"]
            image.save(path, quality=94, subsampling=0, optimize=True, exif=b"")
            archive.write(path, path.name)
            box = tuple(round(f * v) for f, v in zip(rect, image.size * 2, strict=True))
            for j, frame in enumerate((image, image.crop(box))):
                board.paste(
                    frame.resize((294, 640), Image.Resampling.LANCZOS),
                    (5 + i * 304, 5 + j * 650),
                )
    board.save(out / "preview.jpg", quality=94)


if __name__ == "__main__":
    main()
