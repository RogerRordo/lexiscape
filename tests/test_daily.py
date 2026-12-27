import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lexiscape.catalog import build, load, validate
from lexiscape.daily import build_site, current, selected, slot, window


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = load()
        self.items = self.catalog["items"]

    def test_reexport_is_stable_and_small(self):
        updated = build(reversed(self.items), self.catalog)
        self.assertEqual(updated, self.catalog)
        changed = dict(
            self.items[0], source=self.items[0]["source"] + "?private=1", score=91
        )
        self.assertEqual(build([changed])["items"][0], self.items[0])

    def test_duplicate_or_unexpected_source(self):
        for row in [
            dict(self.items[0], id=2),
            dict(self.items[1], source="https://example.org/test"),
        ]:
            with self.assertRaises(ValueError):
                validate(dict(self.catalog, items=[self.items[0], row]))

    def test_legacy_unsplash_paths(self):
        for path in (
            "8/nepal.jpg",
            "7/hills.JPG",
            "uploads/14119134053843bc6fcfc/06b79f51",
        ):
            row = dict(self.items[0], source="https://images.unsplash.com/" + path)
            self.assertEqual(build([row])["items"][0], row)
        for path in ("../photo", "7//hills.jpg", "8/a.jpg?x=1", "7/%2e%2e/x", "a.html"):
            row = dict(self.items[0], source="https://images.unsplash.com/" + path)
            with self.assertRaises(ValueError):
                validate(dict(self.catalog, items=[row]))

    def test_hong_kong_boundaries(self):
        for value, day, hour in [
            ("2026-12-31T19:59", "2026-12-31", 16),
            ("2026-12-31T20:00", "2027-01-01", 4),
            ("2027-01-01T07:59", "2027-01-01", 4),
            ("2027-01-01T08:00", "2027-01-01", 16),
        ]:
            self.assertEqual(
                current(datetime.fromisoformat(value).replace(tzinfo=UTC)),
                (date.fromisoformat(day), hour),
            )

    def test_rotation_and_year(self):
        d = date(2026, 12, 27)
        c = {"start": str(d), "items": self.items[:3]}
        plan = window(c, d)
        self.assertEqual([row["id"] for name, row in plan[:6]], [2, 3, 1, 2, 3, 1])
        self.assertEqual(len(dict(plan)), 16)
        self.assertEqual(plan[-1][0], "2027-01-02-16.jpg")
        self.assertEqual(slot(c, d, 4)[1], self.items[0])

    def test_selection(self):
        self.assertEqual(selected(self.items, "2,1,2", None), self.items[1::-1])
        self.assertEqual(
            selected(self.items, None, self.items[0]["lemma"].upper()), self.items[:1]
        )
        for ids in ("0", "", "100000"):
            with self.assertRaises(ValueError):
                selected(self.items, ids, None)

    def test_pages_scope(self):
        with (
            TemporaryDirectory() as d,
            patch(
                "lexiscape.daily.draw", side_effect=lambda row, p, offline: p.touch()
            ),
        ):
            folder = Path(d)
            build_site(self.catalog, date(2026, 12, 27), True, folder)
            self.assertEqual(len(list(folder.glob("*.jpg"))), 16)
            self.assertTrue((folder / "index.html").is_file())
            self.assertEqual(len(list(folder.iterdir())), 17)
