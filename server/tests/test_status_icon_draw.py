"""The procedurally drawn status icons: shape, transparency, rim colours, arrow badge."""

import colorsys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools import status_icon_draw, status_icons


def rim_color(im):
    """Mean RGB of the coloured rim, sampled on its top arc."""
    px = [im.convert("RGBA").getpixel(p) for p in ((64, 9), (64, 10), (64, 11), (63, 10), (65, 10))]
    n = len(px)
    return tuple(sum(p[i] for p in px) // n for i in range(3))


def hue(rgb):
    h, _, _ = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return h


class StatusIconDrawTests(unittest.TestCase):
    def test_every_key_draws_a_square_rgba_icon(self):
        for key in status_icons.icon_keys():
            im = status_icon_draw.draw_icon(key)
            self.assertEqual(im.size, (status_icon_draw.SIZE, status_icon_draw.SIZE), key)
            self.assertEqual(im.mode, "RGBA", key)

    def test_rim_colours_follow_the_groups(self):
        for key in status_icons.icon_keys():
            h = hue(rim_color(status_icon_draw.draw_icon(key)))
            if key.endswith("_up"):
                self.assertGreaterEqual(h, 0.25, f"{key}: {h}")
                self.assertLessEqual(h, 0.45, f"{key}: {h}")
            elif key.endswith("_down"):
                self.assertTrue(h <= 0.08 or h >= 0.92, f"{key}: {h}")
            elif key.startswith("ctl_"):
                self.assertGreaterEqual(h, 0.60, f"{key}: {h}")
                self.assertLessEqual(h, 0.85, f"{key}: {h}")
            elif key in ("dot_burn", "dot_bleed"):
                self.assertGreaterEqual(h, 0.05, f"{key}: {h}")
                self.assertLessEqual(h, 0.13, f"{key}: {h}")
            elif key == "dot_poison":
                self.assertGreaterEqual(h, 0.14, f"{key}: {h}")
                self.assertLessEqual(h, 0.24, f"{key}: {h}")
            else:  # barrier, invincible, immune: blue or gold
                self.assertTrue(0.5 <= h <= 0.66 or 0.08 <= h <= 0.17, f"{key}: {h}")

    def test_background_is_transparent_at_the_corners(self):
        for key in status_icons.icon_keys():
            im = status_icon_draw.draw_icon(key)
            corners = [im.getpixel(p) for p in ((0, 0), (127, 0), (0, 127), (127, 127))]
            for px in corners:
                self.assertLess(px[3], 40, f"{key}: {px}")
            edges = [im.getpixel(p) for p in ((127, 60), (60, 127))]
            for px in edges:  # the soft glow may reach the mid-edge, faintly
                self.assertLess(px[3], 60, f"{key}: {px}")

    def test_coin_fills_the_canvas_but_not_completely(self):
        for key in status_icons.icon_keys():
            im = status_icon_draw.draw_icon(key)
            opaque = sum(1 for p in im.getdata() if p[3] > 200) / (128 * 128)
            self.assertGreaterEqual(opaque, 0.5, key)
            self.assertLessEqual(opaque, 0.8, key)

    def test_stat_icons_carry_the_arrow_badge(self):
        cx, cy = int(status_icon_draw.CHIP[0] / status_icon_draw.SS), int(status_icon_draw.CHIP[1] / status_icon_draw.SS)
        for key in status_icons.icon_keys():
            px = status_icon_draw.draw_icon(key).getpixel((cx, cy))
            if key.endswith("_up") or key.endswith("_down"):
                self.assertGreater(px[3], 200, key)          # the badge is there
                self.assertGreater(min(px[:3]), 235, f"{key}: {px}")  # and its arrow is white
            else:
                self.assertLess(px[3], 120, f"{key}: {px}")  # outside the coin, glow only

    def test_up_and_down_pairs_differ_in_colour(self):
        for name in ("sword", "heart", "star", "drop"):
            up = rim_color(status_icon_draw.draw_icon(f"{name}_up"))
            down = rim_color(status_icon_draw.draw_icon(f"{name}_down"))
            self.assertGreater(abs(hue(up) - hue(down)), 0.3, (name, up, down))

    def test_main_writes_every_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            status_icon_draw.main(["--out", str(out)])
            for key in status_icons.icon_keys():
                path = out / f"st_{key}.png"
                self.assertTrue(path.is_file(), key)
                im = Image.open(path)
                self.assertEqual(im.mode, "RGBA", key)
                self.assertEqual(im.width, im.height, key)


if __name__ == "__main__":
    unittest.main()
