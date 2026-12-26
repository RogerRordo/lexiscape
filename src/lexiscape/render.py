"""Layout 04 for the iPhone 16 Pro."""

from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .models import Caption, Layout, Size, Viewport
from .placement import Placement, choose, contrast, lum, safe_box

IPHONE_16_PRO = (1206, 2622)


@cache
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for base in (Path("fonts"), Path("/usr/share/fonts")):
        path = next(base.rglob(name), None)
        if path:
            f = ImageFont.truetype(
                str(path), size * 3, index=2 if name.endswith(".ttc") else 0
            )
            if name == "cormorantgaramond.ttf":
                f.set_variation_by_axes([335])
            return f
    raise FileNotFoundError(name)


def _text(text: str, name: str, size: int, spacing: int = 0) -> Image.Image:
    if not text.strip():
        raise ValueError("Empty caption")
    face = _font(name, size)
    pad = size * 3
    mask = Image.new(
        "L", (int(face.getlength(text)) + pad * 2 + 3 * spacing * len(text), pad * 3)
    )
    draw = ImageDraw.Draw(mask)
    if spacing:
        x = float(pad)
        for c in text:
            draw.text((x, pad // 2), c, font=face, fill=255)
            x += face.getlength(c) + 3 * spacing
    else:
        draw.text((pad, pad // 2), text, font=face, fill=255)
    mask = mask.crop(mask.getbbox())
    return mask.resize(
        (round(mask.width / 3), round(mask.height / 3)), Image.Resampling.LANCZOS
    )


def caption(row: Caption) -> tuple[Image.Image, Image.Image]:
    title = _text(row["lemma"], "cormorantgaramond.ttf", 101)
    ipa = (
        row["phonetic"]
        .strip("/")
        .replace("ɒ:", "ɔ:")
        .replace("^", "ɡ")
        .replace("ә:", "ɜ:")
        .translate(str.maketrans({"'": "ˈ", ".": "ˌ", "ә": "ə", "є": "ɛ", ":": "ː"}))
    )
    pron = _text("/" + ipa + "/", "GentiumPlus-Regular.ttf", 46)
    gloss = _text(row["gloss"], "NotoSerifCJK-Medium.ttc", 40, 5)
    bottom = pron.width + 62 + gloss.width
    width = max(title.width, bottom, 190)
    height = title.height + 68 + (max(gloss.height, pron.height) + 1) // 2
    layer = Image.new("L", (width, height))
    detail = Image.new("L", layer.size)
    layer.paste(title, ((width - title.width) // 2, 0))
    x = (width - bottom) // 2
    y = title.height + 68
    layer.paste(pron, (x, y - pron.height // 2))
    layer.paste(gloss, (x + pron.width + 62, y - gloss.height // 2))
    d = ImageDraw.Draw(detail)
    mid = x + pron.width + 31
    d.ellipse((mid - 4, y - 4, mid + 4, y + 4), fill=245)
    d.polygon(
        [
            (width // 2 - 95, y - 49),
            (width // 2, y - 55),
            (width // 2 + 94, y - 55),
            (width // 2, y - 52),
        ],
        fill=226,
    )
    return layer, detail


def render(
    image: Image.Image,
    row: Caption,
    *,
    size: Size = IPHONE_16_PRO,
    viewport: Viewport | None = None,
) -> tuple[Image.Image, Layout]:
    W, H = size
    src = ImageOps.exif_transpose(image).convert("RGB")
    if src.width < W or src.height < H:
        raise ValueError("Original too small")
    bg = ImageOps.fit(src, (W, H), method=Image.Resampling.LANCZOS)
    text, decor = caption(row)
    left, top, right, bottom = safe_box(size, viewport)
    # Compensate for measured zoom, keeping small print legible at full frame.
    scale = max(0.65, viewport[3] - viewport[1]) if viewport else 1.0
    fit = min((right - left) / text.width, (bottom - top) / text.height)
    if fit < 0.8 * scale:
        raise ValueError("Caption exceeds safe area")
    scale = min(scale, fit)
    if scale < 1:
        dimensions = round(text.width * scale), round(text.height * scale)
        text = text.resize(dimensions, Image.Resampling.LANCZOS)
        decor = decor.resize(dimensions, Image.Resampling.LANCZOS)
    position = choose(bg, text.size, "A", viewport=viewport)
    _composite(bg, text, decor, position)
    return bg, {
        "x": position.x,
        "y": position.y,
        "width": text.width,
        "height": text.height,
        "contrast": round(position.ratio, 2),
    }


def _composite(
    bg: Image.Image, text: Image.Image, decor: Image.Image, position: Placement
) -> None:
    """Draw the caption with a soft local backdrop for low-contrast strokes."""
    x, y, ink, accent, dark, ratio, _ = position
    # Test the pixels beneath the letters too. Averaging the area hides fine branches.
    patch = bg.crop((x, y, x + text.width, y + text.height)).convert("L")
    histogram = patch.histogram(mask=text.point(lambda a: 255 if a > 110 else 0))
    ink_lum = lum(ink)
    weak = sum(
        count
        for value, count in enumerate(histogram)
        if contrast(ink_lum, lum((value, value, value))) < 4.5
    ) / max(1, sum(histogram))
    if ratio < 5.5 or weak > 0.04:
        # Soften only the area under the glyphs, preserving the photo elsewhere.
        pad = 35
        mask = (
            ImageOps.expand(text, pad)
            .filter(ImageFilter.MaxFilter(13))
            .filter(ImageFilter.GaussianBlur(6))
        )
        strength = min(0.8, 0.28 + weak * 1.65 + max(0, 5.5 - ratio) * 0.16)
        bg.paste(
            (255, 249, 242) if dark else (8, 10, 14),
            (x - pad, y - pad),
            mask.point(lambda a: round(a * strength)),
        )
    bg.paste(ink, (x, y), text)
    bg.paste(accent, (x, y), decor)
