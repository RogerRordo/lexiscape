"""Shared domain records. Typed dictionaries retain JSON/CSV field names."""

from collections.abc import Callable
from typing import Literal, NamedTuple, NotRequired, TypeAlias, TypedDict

Size: TypeAlias = tuple[int, int]
Viewport: TypeAlias = tuple[float, float, float, float]
Pair: TypeAlias = tuple[str, str]  # photo ID, lemma
Status: TypeAlias = Literal["accept", "reject", "invalid", "pending", "unseen"]
Origin: TypeAlias = Literal["native", "reference", "trial-A"]
Verdict: TypeAlias = tuple[Status, str]
Transport: TypeAlias = Callable[[bytes], object]


class Photo(TypedDict):
    source: str
    photo_id: str


class Caption(TypedDict):
    lemma: str
    phonetic: str
    gloss: str


class ReviewInput(TypedDict):
    photo_id: str
    lemma: str
    keyword: str
    translation: str


class Ranking(TypedDict):
    crop: float
    score: float | Literal[""]


class Candidate(ReviewInput, Ranking):
    source: str
    phonetic: str
    author: str
    photo_url: str


class Approved(Candidate):
    gloss: str
    audit: Origin
    digest: str


class Item(Photo, Caption):
    id: int
    author: str
    photo_url: str


class Catalog(TypedDict):
    start: str
    items: list[Item]


class Decision(NamedTuple):
    status: Status
    gloss: str
    origin: Origin
    digest: str


class Layout(TypedDict):
    x: int
    y: int
    width: int
    height: int
    contrast: float


class ManifestEntry(Approved, Layout):
    filename: str


class Report(TypedDict):
    batch: str
    pairs: int
    words: int
    approved: int
    matched: NotRequired[int]
    sample: NotRequired[list[str]]
    total: NotRequired[int]
    reviews: NotRequired[dict[str, int]]
    failures: NotRequired[dict[str, int]]
    batch_cny: NotRequired[float]
    reason: NotRequired[Literal["complete", "partial", "no_export"]]


Pool: TypeAlias = dict[Pair, Candidate]
Decisions: TypeAlias = dict[Pair, Decision]
Edges: TypeAlias = dict[Pair, Approved]
