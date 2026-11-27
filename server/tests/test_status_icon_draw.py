"""The procedurally drawn status icons: shape, transparency, rim colours, arrow badge."""

import colorsys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools import status_icon_draw, status_icons


def stroke_color(im):
    """Mean RGB of the brightest saturated pixels: the neon edge of the glyph."""
    px = [p for p in im.convert("RGBA").getdata()
          if p[3] > 200 and max(p[:3]) > 140 and max(p[:3]) - min(p[:3]) > 60]
    px.sort(key=lambda p: max(p[:3]), reverse=True)
    take = px[:max(1, len(px) // 10)]
    n = len(take)
    return tuple(sum(p[i] for p in take) // n for i in range(3))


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
            h = hue(stroke_color(status_icon_draw.draw_icon(key)))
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
                self.assertLess(px[3], 100, f"{key}: {px}")

    def test_tile_fills_the_canvas_but_not_completely(self):
        for key in status_icons.icon_keys():
            im = status_icon_draw.draw_icon(key)
            opaque = sum(1 for p in im.getdata() if p[3] > 200) / (128 * 128)
            self.assertGreaterEqual(opaque, 0.6, key)
            self.assertLessEqual(opaque, 0.92, key)

    def test_tiles_share_one_neutral_frame(self):
        for key in status_icons.icon_keys():
            im = status_icon_draw.draw_icon(key)
            for p in ((16, 16), (111, 16), (16, 111), (111, 111)):
                px = im.getpixel(p)
                self.assertGreater(px[3], 200, f"{key} {p}: {px}")   # inside the tile
                self.assertLess(max(px[:3]), 110, f"{key} {p}: {px}")  # dark, not group coloured

    def test_glyph_edge_is_bright_and_saturated(self):
        for key in status_icons.icon_keys():
            r, g, b = stroke_color(status_icon_draw.draw_icon(key))
            self.assertGreater(max(r, g, b), 150, key)
            self.assertGreater(max(r, g, b) - min(r, g, b), 45, key)

    def test_up_and_down_pairs_differ_in_colour(self):
        for name in ("sword", "heart", "star", "drop"):
            up = stroke_color(status_icon_draw.draw_icon(f"{name}_up"))
            down = stroke_color(status_icon_draw.draw_icon(f"{name}_down"))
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
