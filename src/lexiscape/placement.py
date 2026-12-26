"""Find space for a caption on the lock screen."""

import colorsys
import math
from collections.abc import Sequence
from typing import Literal, NamedTuple

from PIL import Image, ImageFilter, ImageStat

from .models import Size, Viewport

RGB = tuple[int, int, int]


class Placement(NamedTuple):
    x: int
    y: int
    ink: RGB
    accent: RGB
    dark: bool
    ratio: float
    tone: RGB


def safe_box(size: Size, viewport: Viewport | None = None) -> tuple[int, int, int, int]:
    """Keep the entire caption safe in both full and observed lock-screen views."""
    width, height = size
    left, top, right, bottom = 0.17, 0.35, 0.83, 0.77
    if viewport is not None:
        x, y, r, b = viewport
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
            raise ValueError("Invalid normalized viewport")
        left = max(left, x + (r - x) * 0.12)
        right = min(right, r - (r - x) * 0.12)
        top = max(top, y + (b - y) * 0.31)
        bottom = min(bottom, y + (b - y) * 0.80)
    return (
        math.ceil(width * left),
        math.ceil(height * top),
        math.floor(width * right),
        math.floor(height * bottom),
    )


def lum(color: Sequence[float]) -> float:
    return sum(
        k * (c / 3294.6 if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4)
        for k, c in zip((0.2126, 0.7152, 0.0722), color, strict=True)
    )


def contrast(a: float, b: float) -> float:
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def pigment(small: Image.Image) -> RGB:
    palette = small.quantize(12, method=Image.Quantize.MEDIANCUT).convert("RGB")

    def weight(pair: tuple[int, RGB]) -> float:
        n, c = pair
        _, s, v = colorsys.rgb_to_hsv(*c)
        return math.pow(n, 0.38) * s * math.pow(v, 0.78)

    colors = palette.getcolors()
    if not colors:
        raise ValueError("Empty palette")
    return max(((n, rgb(c)) for n, c in colors), key=weight)[1]


def rgb(pixel: object) -> RGB:
    if not isinstance(pixel, tuple) or len(pixel) != 3:
        raise ValueError("Expected an RGB pixel")
    return pixel[0], pixel[1], pixel[2]


def paint(h: float, lightness: float, s: float) -> RGB:
    r, g, b = colorsys.hls_to_rgb(h, lightness, s)
    return round(r * 255), round(g * 255), round(b * 255)


class RegionScore(NamedTuple):
    cost: float
    dark_ink: bool
    background: float


def evaluate(
    region: Image.Image,
    gray: Image.Image,
    edges: Image.Image,
    u: float,
    v: float,
    style: Literal["A", "B", "C"],
) -> RegionScore:
    """Use trimmed luminance tails so isolated pixels do not determine text color."""
    deviation = ImageStat.Stat(gray).stddev[0]
    detail = ImageStat.Stat(edges).mean[0]
    sample = region.resize((16, 8))
    weights = sorted(
        lum(rgb(sample.getpixel((i, j)))) for i in range(16) for j in range(8)
    )
    dark = contrast(0, weights[10]) > contrast(1, weights[-11])
    worst = weights[10] if dark else weights[-11]
    ratio = contrast(0 if dark else 1, worst)
    anchor = min(abs(v - 0.35), abs(v - 0.58), abs(v - 0.75))
    center = math.exp(-(((u - 0.50) / 0.21) ** 2 + ((v - 0.52) / 0.18) ** 2))
    align = (
        abs(u - 0.5) * 18 if style == "C" else min(abs(u - 0.33), abs(u - 0.67)) * 22
    )
    cost = (
        0.74 * deviation
        + 0.5 * detail
        + max(0, 5.5 - ratio) * 7
        + center * 10
        + anchor * 56
        + align
        + abs(v - {"A": 0.59, "B": 0.70, "C": 0.36}[style]) * 7
    )
    return RegionScore(cost, dark, worst)


def choose(
    bg: Image.Image,
    size: Size,
    style: Literal["A", "B", "C"],
    *,
    viewport: Viewport | None = None,
) -> Placement:
    W, H = bg.size
    left, top, right, bottom = safe_box(bg.size, viewport)
    w, h = size
    if w > right - left or h > bottom - top:
        raise ValueError("Caption too large")
    small = bg.resize((W // 6, H // 6), Image.Resampling.LANCZOS)
    gray = small.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    tone = pigment(small)
    hue, sat, _ = colorsys.rgb_to_hsv(*tone)
    best = None
    for x in sorted({left + round((right - left - w) * i / 6) for i in range(7)}):
        for y in range(top, bottom - h + 1, 25):
            rect = ((x - 28) // 6, (y - 42) // 6, (x + w + 28) // 6, (y + h + 42) // 6)
            result = evaluate(
                small.crop(rect),
                gray.crop(rect),
                edges.crop(rect),
                (x + w / 2) / W,
                (y + h / 2) / H,
                style,
            )
            if best is None or result.cost < best[0].cost:
                best = result, x, y
    if best is None:
        raise ValueError("No valid position")
    result, x, y = best
    dark, worst = result.dark_ink, result.background
    ink = paint(hue, 0.17 if dark else 0.85, min(0.61, max(0.33, sat * 0.7)))
    for i in range(1, 11):
        if contrast(lum(ink), worst) >= 5.5:
            break
        ink = paint(hue, 0.17 - i * 0.016 if dark else 0.85 + i * 0.014, sat * 0.59)
    accent = paint(hue, 0.29 if dark else 0.72, 0.67)
    if style == "B":
        accent = paint(hue, 0.27 if dark else 0.77, 0.65)
    return Placement(x, y, ink, accent, dark, contrast(lum(ink), worst), tone)
