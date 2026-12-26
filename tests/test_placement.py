import unittest

from PIL import Image

from lexiscape.placement import choose, safe_box
from lexiscape.render import IPHONE_16_PRO


class PlacementTest(unittest.TestCase):
    def test_default_survives_15_percent_zoom_at_either_edge(self):
        w, h = IPHONE_16_PRO
        left, top, right, bottom = safe_box((w, h))
        for offset in (0, 0.15):
            self.assertGreater(1.15 * left / w - offset, 0.04)
            self.assertLess(1.15 * right / w - offset, 0.96)
            self.assertGreater(1.15 * top / h - offset, 0.25)
            self.assertLess(1.15 * bottom / h - offset, 0.89)

    def test_offset_crop(self):
        bg = Image.new("RGB", IPHONE_16_PRO, "navy")
        view = (0.0456, 0.4999, 0.5439, 1.0)
        x, y, *_ = choose(bg, (185, 109), "A", viewport=view)
        left, top, right, bottom = safe_box(bg.size)
        self.assertTrue(left <= x <= right - 185)
        self.assertTrue(top <= y <= bottom - 109)
        self.assertGreaterEqual((x / bg.width - view[0]) / (view[2] - view[0]), 0.12)
        self.assertLessEqual(
            ((x + 185) / bg.width - view[0]) / (view[2] - view[0]), 0.88
        )
        self.assertGreaterEqual((y / bg.height - view[1]) / (1 - view[1]), 0.31)
        self.assertLessEqual(((y + 109) / bg.height - view[1]) / (1 - view[1]), 0.80)

    def test_no_space(self):
        with self.assertRaises(ValueError):
            choose(Image.new("RGB", IPHONE_16_PRO), (800, 110), "A")
        with self.assertRaises(ValueError):
            safe_box(IPHONE_16_PRO, (0, 0, 1.2, 1))
