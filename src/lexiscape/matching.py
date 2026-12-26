"""Weighted bipartite matching on reviewed photo/lemma edges. No I/O."""

from collections import defaultdict, deque
from collections.abc import Mapping

from .models import Pair, Ranking

Options = dict[str, list[str]]
Weights = dict[Pair, int]


def quality(row: Ranking) -> int:
    """Order by confidence, then retained area. Missing scores sit at the tier boundary."""
    value = 70 if row["score"] == "" else row["score"]
    return round(value * 100) * 1001 + round(row["crop"] * 1000)


def _augment(options: Options, weights: Weights, chosen: dict[str, str]) -> bool:
    """Add one pair via the cheapest alternating path, reassigning occupied photos."""
    distance = dict.fromkeys(sorted(options.keys() - set(chosen.values())), 0)
    queue = deque(distance)
    queued = set(queue)
    previous: dict[str, Pair] = {}
    end: Pair | None = None
    best_cost = float("inf")
    while queue:
        word = queue.popleft()
        queued.remove(word)
        for photo in options[word]:
            current = chosen.get(photo)
            if current == word:
                continue
            cost = distance[word] - weights[photo, word]
            if current is None:
                if cost < best_cost:
                    best_cost, end = cost, (photo, word)
                continue
            # Displacing a word forfeits the quality of its current association.
            cost += weights[photo, current]
            if cost >= distance.get(current, float("inf")):
                continue
            distance[current] = cost
            previous[current] = photo, word
            if current not in queued:
                queue.append(current)
                queued.add(current)
    if end is None:
        return False
    while end is not None:
        photo, word = end
        chosen[photo] = word
        end = previous.get(word)
    return True


def match(edges: Mapping[Pair, Ranking], limit: int) -> list[Pair]:
    """Maximize cardinality up to limit, then total quality, with deterministic ties."""
    options: Options = defaultdict(list)
    weights: Weights = {}
    for photo, word in sorted(edges):
        options[word].append(photo)
        weights[photo, word] = quality(edges[photo, word])
    chosen: dict[str, str] = {}
    for _ in range(limit):
        if not _augment(options, weights, chosen):
            break
    return sorted(chosen.items(), key=lambda pair: pair[1])
