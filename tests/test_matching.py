import sys
import unittest
from itertools import combinations, product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from matching import maximum


class MatchingTest(unittest.TestCase):
    def test_exhaustive_small_graphs(self):
        # Compare both objectives against every possible valid assignment.
        universe = list(product("abc", "xy"))
        for mask in range(1 << len(universe)):
            edges = {
                (p, w): {"photo_id": p, "lemma": w, "score": "80", "crop": ".6"}
                for i, (p, w) in enumerate(universe)
                if mask & (1 << i)
            }
            possible = [
                set(pairs)
                for n in range(3)
                for pairs in combinations(edges, n)
                if len(dict(pairs)) == len(set(dict(pairs).values())) == n
            ]
            for old in possible:
                result = maximum(edges, old)
                self.assertIn(result, possible)
                self.assertEqual(
                    (len(result), len(result & old)),
                    max((len(m), len(m & old)) for m in possible),
                )

    def test_chain(self):
        keys = [("a", "y"), ("a", "x"), ("b", "y"), ("b", "z"), ("c", "z")]
        edges = {
            (p, w): {"photo_id": p, "lemma": w, "score": "", "crop": ".5"}
            for p, w in keys
        }
        self.assertEqual(
            maximum(edges, {("a", "y"), ("b", "z")}),
            {("a", "x"), ("b", "y"), ("c", "z")},
        )


class GlobalMatchingTest(unittest.TestCase):
    def test_optimal_without_history(self):
        from lexiscape.library import match, quality

        universe = list(product("abc", "xyz"))
        for mask in range(1 << len(universe)):
            edges = {
                k: {"score": 40 + (i * 23) % 60, "crop": 0.5 + i / 100}
                for i, k in enumerate(universe)
                if mask & (1 << i)
            }

            def objective(pairs, edges=edges):
                return len(pairs), sum(quality(edges[k]) for k in pairs)

            for limit in (2, 3):
                result = match(edges, limit)
                possible = [
                    pairs
                    for n in range(limit + 1)
                    for pairs in combinations(edges, n)
                    if len(dict(pairs)) == len(set(dict(pairs).values())) == n
                ]
                self.assertIn(tuple(sorted(result)), possible)
                self.assertEqual(objective(result), max(map(objective, possible)))
                self.assertEqual(
                    result, match(dict(reversed(list(edges.items()))), limit)
                )
