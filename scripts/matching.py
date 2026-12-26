"""Read-only comparison on trial arm A. No API, rendering, or history writes."""

import csv
import random
from collections import defaultdict, deque
from statistics import mean

from trial import SEED, D, exact_choices, read

from lexiscape.select import select


def load():
    panel = read(D / "panel.json")
    votes = {}
    for i, item in enumerate(panel):
        approved = (
            exact_choices(item, read(D / f"W-{i:03}.json")["answer"])
            if item["options"]
            else {}
        )
        if approved is None:
            raise ValueError(f"Invalid verification {i}")
        for w in item["tags"][:20]:
            votes[item["pid"], w] = (
                approved.get(w, "") if w in item["arms"]["A"] else ""
            )
    with (D.parent / "pool.csv").open() as f:
        rows = {
            (r["photo_id"], r["lemma"]): r
            for r in csv.DictReader(f)
            if (r["photo_id"], r["lemma"]) in votes
        }
    edges = {
        k: r
        for k, r in rows.items()
        if votes[k] and (not r["score"] or float(r["score"]) >= 40)
    }
    assert (
        len(panel) == 200
        and len(rows) == len(votes)
        and sum(map(bool, votes.values())) == 289
    )
    return [i["pid"] for i in panel], rows, votes, edges


def greedy(edges, locked=frozenset()):
    extra, _ = select(
        edges.values(),
        lambda _: ("accept", "ok"),
        used_photos={p for p, w in locked},
        used_words={w for p, w in locked},
    )
    return locked | {(r["photo_id"], r["lemma"]) for r in extra}


def maximum(edges, prior=frozenset(), trace=None):
    """Max cardinality, then retain as many prior pairs as possible.

    Start at a greedy extension containing all prior pairs. Its cost is
    minimal for its size. Augment by shortest residual paths, with cost
    -1 for a prior edge, 0 otherwise, and reversed cost on matched edges.
    """
    options = defaultdict(list)
    for p, w in sorted(edges):
        options[w].append(p)
    match = dict(greedy(edges, prior))
    while True:
        if trace is not None:
            trace.append((len(match), len(prior - set(match.items()))))
        free = sorted(options.keys() - set(match.values()))
        q = deque(free)
        dist = dict.fromkeys(free, 0)
        prev = {}
        end = None
        best = float("inf")
        while q:
            w = q.popleft()
            for p in options[w]:
                old = match.get(p)
                if old == w:
                    continue
                cost = dist[w] - int((p, w) in prior)
                if old is None:
                    if cost < best:
                        best, end = cost, (p, w)
                else:
                    cost += int((p, old) in prior)
                    if cost < dist.get(old, float("inf")):
                        prev[old] = (p, w)
                        dist[old] = cost
                        q.append(old)
        if end is None:
            assert len(match) == len(set(match.values()))
            return set(match.items())
        while end:
            p, w = end
            match[p] = w
            end = prev.get(w)


def metrics(pairs, edges, old):
    scores = [float(edges[k]["score"]) for k in pairs if edges[k]["score"]]
    return {
        "total": len(pairs),
        "removed": len(old - pairs),
        "new": len(pairs - old),
        "missing": len(pairs) - len(scores),
        "low": sum(x < 70 for x in scores),
        "score": round(mean(scores), 2),
        "crop": round(mean(float(edges[k]["crop"]) for k in pairs) * 100, 2),
    }


def simulate(ids, edges, n=100):
    rng = random.Random(SEED)
    results = defaultdict(list)
    for _ in range(n):
        order = rng.sample(ids, len(ids))
        current = {name: set() for name in "ABC"}
        for i in range(50, len(ids) + 1, 50):
            seen = set(order[:i])
            graph = {k: v for k, v in edges.items() if k[0] in seen}
            update = {
                "A": greedy(graph, current["A"]),
                "B": greedy(graph),
                "C": maximum(graph, current["C"]),
            }
            for name, new in update.items():
                old = current[name]
                results[name, i].append((len(new), len(old - new), len(old)))
            current = update
    for name in "ABC":
        last, _, _ = zip(*results[name, 200], strict=True)
        changes = [r for i in (100, 150, 200) for r in results[name, i]]
        print(
            name,
            "final mean/min/max",
            mean(last),
            min(last),
            max(last),
            "removed/run",
            sum(r[1] for r in changes) / n,
            "turnover %",
            round(100 * sum(r[1] for r in changes) / sum(r[2] for r in changes), 2),
        )


def main():
    ids, rows, votes, edges = load()
    print(
        "eligible", len(edges), len({p for p, w in edges}), len({w for p, w in edges})
    )
    old = set()
    for name in ("pilot-01", "pilot-02"):
        with (D.parents[2] / "output" / name / "manifest.csv").open() as f:
            for r in csv.DictReader(f):
                key = r["photo_id"], r["lemma"]
                assert votes[key] == r["gloss"]
                old.add(key)
    assert len(old) == 49 and old <= edges.keys()
    locked = greedy(edges, old)
    used = dict(old)
    used_words = set(used.values())
    rest = {
        k: v for k, v in edges.items() if k[0] not in used and k[1] not in used_words
    }
    trace = []
    optimal = maximum(edges, old, trace)
    print("total vs minimum replacements", trace)
    for name, pairs in (
        ("A", locked),
        ("B", greedy(edges)),
        ("C", optimal),
        ("locked max", old | maximum(rest)),
    ):
        print(name, metrics(pairs, edges, old))
    for p, w in sorted(old - optimal):
        print("C swap", p, w, "->", dict(optimal).get(p))

    def review(row):
        gloss = votes[row["photo_id"], row["lemma"]]
        return ("accept", gloss) if gloss else ("reject", "")

    for prior in (set(), old):
        selected, counts = select(
            rows.values(),
            review,
            used_photos=dict(prior),
            used_words=dict(prior).values(),
        )
        observed = prior | {(r["photo_id"], r["lemma"]) for r in selected}
        print("first success", len(prior), counts, metrics(observed, edges, prior))
        assert maximum({k: edges[k] for k in observed}) == observed
    simulate(ids, edges)


if __name__ == "__main__":
    main()
