"""Draw the status-bar icon set `st_<key>.png` that `tools/status_icons.py` ships.

    python3 -m tools.status_icon_draw [--out DIR] [--sheet PATH] [--buff-sheet PATH]

Every icon follows `docs/status-icon-brief.md`, as a black rounded plate with a glowing
neon frame, like the buff and debuff panel of a modern action RPG: a white-hot glyph body
inside a saturated coloured rim, with a wide bloom in the group colour. The rim colour is
the group (buff green, debuff red, control purple, damage over time orange, protection blue
or gold). The stat glyphs are redrawn from the four reference buff/debuff panels; the
statuses those panels do not show are drawn new in the same style. Everything is drawn at
512 px and downscaled to 128 px, so the PNGs are antialiased; the shapes are plain
geometry, so the set is deterministic and can be regenerated any time.
"""

import argparse
import math
import sys
from collections import namedtuple
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from tools.status_icons import ART_DIR, icon_keys

SIZE = 128
SS = 4                      # supersampling: drawn at 512, saved at 128
W = SIZE * SS
CX = W // 2
U = 164                     # glyph unit: pixels per 1.0 of glyph coordinates
O = 22                      # coloured rim drawn around every shape, px
WHITE = (252, 253, 255, 255)
TILE_MARGIN = 14            # gap between the tile and the canvas edge
TILE_RADIUS = 76
TILE_HI = (34, 41, 60)
TILE_LO = (7, 9, 15)
TILE_BORDER = 20            # coloured frame width, px at 512 (5 px at 128)
RIM_BLUR = 10               # softness of the outer neon glow, px at 512

Palette = namedtuple("Palette", "hi lo glow")
PAL = {
    "green":  Palette((82, 238, 70), (18, 148, 30), (60, 240, 46)),
    "red":    Palette((255, 60, 76), (172, 12, 32), (255, 42, 62)),
    "purple": Palette((186, 126, 255), (100, 30, 190), (164, 86, 255)),
    "orange": Palette((255, 176, 60), (218, 96, 12), (255, 148, 36)),
    "olive":  Palette((200, 226, 70), (106, 136, 18), (180, 210, 46)),
    "blue":   Palette((104, 186, 255), (18, 86, 198), (56, 154, 255)),
    "gold":   Palette((255, 208, 84), (210, 130, 10), (255, 196, 36)),
    "sky":    Palette((158, 218, 255), (48, 122, 190), (120, 204, 255)),
}


def palette_for(key):
    if key.endswith("_up"):
        return PAL["green"]
    if key.endswith("_down"):
        return PAL["red"]
    if key.startswith("ctl_"):
        return PAL["purple"]
    if key == "dot_poison":
        return PAL["olive"]
    if key.startswith("dot_"):
        return PAL["orange"]
    if key == "barrier":
        return PAL["blue"]
    if key == "invincible":
        return PAL["gold"]
    if key == "immune":
        return PAL["sky"]
    raise KeyError(key)


# ---- glyph drawing helpers -----------------------------------------------------------------------

_DIRS = [(dx, dy) for dx in (-O, 0, O) for dy in (-O, 0, O) if dx or dy]


class Pen:
    """Filled vector shapes with a uniform dark outline, in unit coordinates."""

    def __init__(self, layer, dark):
        self.d = ImageDraw.Draw(layer)
        self.dark = dark + (255,)

    def p(self, x, y):
        return (CX + x * U, CX + y * U)

    def poly(self, *shapes, fill=WHITE):
        """Polygons drawn as one union: every dark halo first, then every fill."""
        for pts in shapes:
            pp = [self.p(x, y) for x, y in pts]
            for dx, dy in _DIRS:
                self.d.polygon([(x + dx, y + dy) for x, y in pp], fill=self.dark)
        for pts in shapes:
            self.d.polygon([self.p(x, y) for x, y in pts], fill=fill)

    def line(self, pts, w, fill=WHITE):
        """A stroke with rounded caps, `w` in unit space."""
        px = max(int(w * U), 2)
        pp = [self.p(x, y) for x, y in pts]
        for width, col in ((px + 2 * O, self.dark), (px, fill)):
            self.d.line(pp, fill=col, width=width, joint="curve")
            r = width / 2
            for x, y in (pp[0], pp[-1]):
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=col)

    def dot(self, c, r, fill=WHITE):
        x, y = self.p(*c)
        R = r * U
        self.d.ellipse((x - R - O, y - R - O, x + R + O, y + R + O), fill=self.dark)
        self.d.ellipse((x - R, y - R, x + R, y + R), fill=fill)

    def dark_dot(self, c, r):
        x, y = self.p(*c)
        R = r * U
        self.d.ellipse((x - R, y - R, x + R, y + R), fill=self.dark)

    def dark_line(self, pts, w):
        self.d.line([self.p(x, y) for x, y in pts], fill=self.dark,
                    width=max(int(w * U), 2), joint="curve")

    def roundrect(self, box, r, fill=WHITE):
        x0, y0 = self.p(box[0], box[1])
        x1, y1 = self.p(box[2], box[3])
        R = r * U
        self.d.rounded_rectangle((x0 - O, y0 - O, x1 + O, y1 + O), R + O, fill=self.dark)
        self.d.rounded_rectangle((x0, y0, x1, y1), R, fill=fill)


def _off(pts, dx, dy):
    return [(x + dx, y + dy) for x, y in pts]


def star_pts(n, r_out, r_in, rot=-90):
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + 180.0 * i / n)
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def heart_pts(scale=1.0, off=(0, 0), samples=48):
    pts = []
    for i in range(samples):
        t = 2 * math.pi * i / samples
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((off[0] + x * scale / 17.0, off[1] - y * scale / 17.0))
    return pts


def spiral_pts(turns, r0, grow, mirror=1.0, phase=0.0, step=0.12):
    pts, t = [], 0.0
    while t < turns * math.pi:
        r = r0 + grow * t / math.pi
        pts.append((mirror * r * math.cos(t + phase), -r * math.sin(t + phase)))
        t += step
    return pts


# ---- the glyph set: the reference icons, plus new ones for the missing statuses ------------------

CJK_FONT = "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc"


def _circle(r, n=64, cx=0.0, cy=0.0, start=0.0, end=360.0):
    pts = []
    for i in range(n + 1):
        a = math.radians(start + (end - start) * i / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _closed(pts):
    return list(pts) + [pts[0]]


def _tapered(pen, a, b, wa, wb, fill=WHITE):
    """A polygon from `a` to `b`, half as wide as `wa`/`wb` at its ends."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    nx, ny = -dy / length, dx / length
    pen.poly([(a[0] + nx * wa, a[1] + ny * wa), (b[0] + nx * wb, b[1] + ny * wb),
              (b[0] - nx * wb, b[1] - ny * wb), (a[0] - nx * wa, a[1] - ny * wa)], fill=fill)


def _sparkle(pen, x, y, r):
    pen.poly(_off(star_pts(4, r, r * 0.34), x, y))


# ---- stat glyphs: the reference designs ---------------------------------------------------------

def _heart(pen, pal):
    """The HP badge: a heart inside a glowing ring, as in the reference."""
    pen.dark_line(_closed(_circle(0.88, 72)), 0.12)
    pen.poly(_off(heart_pts(0.62), 0, 0.07))


def _sword(pen, pal):
    """The ATK cleaver, at the reference angle: a solid blade with a white cutting edge."""
    _tapered(pen, (-0.34, 0.30), (0.78, -0.74), 0.135, 0.05, fill=pen.dark)
    pen.line([(-0.26, 0.38), (0.80, -0.70)], 0.035)
    pen.dark_line([(-0.46, 0.17), (-0.22, 0.42)], 0.10)
    pen.dark_line([(-0.34, 0.30), (-0.58, 0.53)], 0.12)
    pen.dot((-0.63, 0.58), 0.07)
    for y in (-0.12, -0.38):
        pen.line([(-0.64, y), (-0.44, y)], 0.06)


def _skill(pen, pal):
    """Magic attack: the 技 character of the reference Skill DMG icon."""
    font = ImageFont.truetype(CJK_FONT, 320, index=0)
    pen.d.text((CX, CX), "技", font=font, anchor="mm", fill=WHITE,
               stroke_width=O, stroke_fill=(0, 0, 0, 255))


def _armor(pen, pal):
    pen.poly([(-0.60, -0.68), (0.60, -0.68), (0.60, -0.02), (0.0, 0.76), (-0.60, -0.02)])
    pen.dark_line(_closed([(-0.44, -0.52), (0.44, -0.52), (0.44, -0.04), (0.0, 0.54),
                           (-0.44, -0.04)]), 0.05)


def _armor_down(pen, pal):
    """The cracked shield of the reference Armor Break icon."""
    pen.poly([(-0.60, -0.68), (0.12, -0.68), (0.34, -0.50), (0.18, -0.36), (0.50, -0.24),
              (0.60, -0.02), (0.0, 0.76), (-0.60, -0.02)])
    pen.dark_line([(-0.08, -0.60), (0.08, -0.22), (-0.06, 0.12), (0.08, 0.42)], 0.06)
    pen.dark_line([(0.08, -0.22), (0.32, -0.10)], 0.05)


def _speed(pen, pal):
    """The SPD boot with three speed lines."""
    pen.poly([(-0.30, -0.70), (0.12, -0.70), (0.06, -0.20), (0.26, -0.02), (0.64, 0.08),
              (0.82, 0.28), (0.78, 0.46), (0.56, 0.54), (-0.02, 0.54), (-0.30, 0.34)])
    pen.dark_line([(-0.24, -0.58), (0.08, -0.58)], 0.06)
    pen.dark_line([(-0.02, 0.42), (0.66, 0.42)], 0.05)
    for y in (-0.44, 0.0, 0.44):
        pen.line([(-1.0, y), (-0.78, y)], 0.09)


def _target(pen, pal):
    pen.line(_closed(_circle(0.88, 72)), 0.05)
    pen.line(_closed(_circle(0.62, 64)), 0.10)
    pen.dot((0, 0), 0.13)
    for a in (45, 135, 225, 315):
        rad = math.radians(a)
        pen.line([(0.30 * math.cos(rad), 0.30 * math.sin(rad)),
                  (0.50 * math.cos(rad), 0.50 * math.sin(rad))], 0.08)


def _dodge(pen, pal):
    """The dodge runner of the reference, filled instead of outlined."""
    pen.poly([(-0.06, -0.38), (0.22, -0.36), (0.18, 0.02), (-0.04, 0.08)])
    pen.dot((0.30, -0.50), 0.16)
    pen.line([(0.16, -0.24), (0.50, -0.10)], 0.17)
    pen.line([(0.50, -0.10), (0.58, -0.34)], 0.15)
    pen.line([(0.12, -0.18), (-0.26, -0.30)], 0.17)
    pen.line([(0.02, 0.06), (0.34, 0.28)], 0.19)
    pen.line([(0.34, 0.28), (0.42, 0.62)], 0.17)
    pen.line([(0.02, 0.06), (-0.26, 0.28)], 0.19)
    pen.line([(-0.26, 0.28), (-0.48, 0.44)], 0.15)
    for y in (-0.40, 0.10):
        pen.line([(-1.04, y), (-0.86, y)], 0.09)


def _star(pen, pal):
    pen.poly(star_pts(5, 0.88, 0.36))
    pen.dark_line(_closed(star_pts(5, 0.48, 0.20)), 0.045)
    _sparkle(pen, 0.64, -0.62, 0.16)


def _drop_up(pen, pal):
    """Damage taken reduced: the bar shield of the reference DMG Reduc. icon."""
    pen.poly([(-0.58, -0.64), (0.58, -0.64), (0.58, 0.0), (0.0, 0.68), (-0.58, 0.0)])
    pen.dark_line([(-0.26, 0.0), (0.26, 0.0)], 0.11)


def _drop_down(pen, pal):
    """Damage taken increased: the plus shield of the reference DMG Suffered icon."""
    pen.poly([(-0.58, -0.64), (0.58, -0.64), (0.58, 0.0), (0.0, 0.68), (-0.58, 0.0)])
    pen.dark_line([(-0.26, 0.0), (0.26, 0.0)], 0.11)
    pen.dark_line([(0.0, -0.26), (0.0, 0.26)], 0.11)


def _crit(pen, pal):
    pen.poly(star_pts(12, 0.90, 0.36, rot=-90))
    pen.dot((0, 0), 0.09)


def _elem(pen, pal):
    pen.poly([(0, -0.92), (0.30, -0.28), (0.22, 0.44), (0, 0.78), (-0.22, 0.44), (-0.30, -0.28)])
    pen.poly([(-0.46, -0.08), (-0.24, 0.16), (-0.34, 0.54), (-0.58, 0.34), (-0.62, 0.06)])
    pen.poly([(0.44, -0.18), (0.64, 0.06), (0.56, 0.44), (0.36, 0.20), (0.34, -0.02)])
    pen.dark_line([(-0.06, -0.46), (0.10, -0.10), (-0.04, 0.16), (0.10, 0.44)], 0.05)


def _ward(pen, pal):
    pen.poly([(-0.58, -0.62), (0.58, -0.62), (0.50, 0.14), (0.0, 0.74), (-0.50, 0.14)])
    pen.dark_line(_closed([(0, -0.44), (0.28, 0.0), (0, 0.44), (-0.28, 0.0)]), 0.05)
    pen.dark_dot((0, 0), 0.09)


def _leaf(pen, pal):
    """Healing received increased: the leaf of the reference Recover HP icon."""
    a, b = (-0.56, 0.56), (0.56, -0.56)
    spine, pts = [], []
    for i in range(21):
        t = i / 20
        bow = 0.18 * math.sin(math.pi * t) * 0.7071
        spine.append((a[0] + (b[0] - a[0]) * t + bow, a[1] + (b[1] - a[1]) * t + bow))
    for side in (1, -1):
        rng = range(21) if side == 1 else range(20, -1, -1)
        for i in rng:
            t = i / 20
            cx, cy = spine[i]
            w = 0.34 * math.sin(math.pi * t) * side
            pts.append((cx - w * 0.7071, cy + w * 0.7071))
    pen.poly(pts)
    pen.dark_line(spine, 0.03)
    for x, y in ((-0.64, -0.34), (0.50, 0.34), (0.68, -0.03)):
        pen.dot((x, y), 0.055)


def _skull(pen, pal):
    """Healing reduced: the reference Total Healing skull."""
    cranium = [(0.50 * math.cos(math.radians(a)), -0.18 - 0.52 * math.sin(math.radians(a)))
               for a in range(0, 181, 10)]
    jaw = [(-0.30, 0.40), (-0.18, 0.50), (0, 0.54), (0.18, 0.50), (0.30, 0.40), (0.50, -0.18)]
    pen.poly(cranium + jaw)
    pen.dark_dot((-0.20, -0.16), 0.14)
    pen.dark_dot((0.20, -0.16), 0.14)
    pen.poly([(-0.07, 0.06), (0.07, 0.06), (0, 0.22)], fill=pen.dark)
    pen.dark_line([(-0.28, 0.28), (0.28, 0.28)], 0.03)
    for x in (-0.15, -0.05, 0.05, 0.15):
        pen.dark_line([(x, 0.30), (x, 0.46)], 0.025)


# ---- controls: new icons for the statuses the reference does not cover ---------------------------

def _ctl_stun(pen, pal):
    pen.line(_closed(_circle(0.30, 40)), 0.08)
    for x, y, r in ((-0.62, -0.42, 0.17), (0.56, -0.34, 0.14), (0.08, 0.62, 0.15)):
        pen.poly(_off(star_pts(4, r, r * 0.38), x, y))


def _ctl_freeze(pen, pal):
    pen.poly([(0, -0.92), (0.22, -0.30), (0.16, 0.38), (0, 0.66), (-0.16, 0.38), (-0.22, -0.30)])
    pen.poly([(-0.48, -0.10), (-0.26, 0.10), (-0.34, 0.52), (-0.56, 0.32), (-0.60, 0.04)])
    pen.poly([(0.46, -0.22), (0.66, 0.0), (0.58, 0.42), (0.38, 0.18), (0.34, -0.04)])
    pen.dark_line([(-0.34, -0.40), (0.0, -0.14), (0.34, -0.40)], 0.04)


def _ctl_petrify(pen, pal):
    pen.poly([(-0.58, -0.54), (-0.20, -0.78), (0.34, -0.70), (0.62, -0.26), (0.56, 0.34),
              (0.18, 0.68), (-0.34, 0.60), (-0.64, 0.18)])
    pen.dark_dot((-0.20, -0.22), 0.12)
    pen.dark_dot((0.22, -0.22), 0.12)
    pen.dark_line([(0, 0.02), (0, 0.26)], 0.05)
    pen.dark_line([(-0.32, 0.34), (-0.10, 0.16), (0.12, 0.32)], 0.04)


def _ctl_sleep(pen, pal):
    # crescent moon
    outer = [(0.62 * math.cos(math.radians(a)), 0.10 - 0.62 * math.sin(math.radians(a)))
             for a in range(90, 271, 10)]
    inner = [(0.10 + 0.46 * math.cos(math.radians(a)), 0.10 - 0.46 * math.sin(math.radians(a)))
             for a in range(270, 89, -10)]
    pen.poly(outer + inner)
    pen.line([(0.04, -0.66), (0.42, -0.66), (0.04, -0.30), (0.42, -0.30)], 0.08)


def _ctl_paralyze(pen, pal):
    pen.poly([(0.28, -0.94), (-0.24, 0.0), (0.0, 0.0), (-0.28, 0.94), (0.28, -0.14),
              (0.04, -0.14)])
    for start, end in ((-160, -30), (20, 150)):
        pen.line(_circle(0.82, 24, start=start, end=end), 0.05)


def _ctl_root(pen, pal):
    pen.line(_closed(_circle(0.40, 48, cx=-0.20, cy=-0.10)), 0.10)
    pen.line(_closed(_circle(0.40, 48, cx=0.20, cy=0.10)), 0.10)


def _ctl_fear(pen, pal):
    pen.poly([(-0.70, 0.0), (-0.44, -0.44), (0.0, -0.56), (0.44, -0.44), (0.70, 0.0),
              (0.44, 0.44), (0.0, 0.56), (-0.44, 0.44)])
    pen.dark_dot((0, 0), 0.18)
    for x in (-0.34, 0, 0.34):
        pen.dark_line([(x, -0.62), (x, -0.84)], 0.05)


def _ctl_silence(pen, pal):
    pen.roundrect((-0.64, -0.44, 0.56, 0.34), 0.14)
    pen.poly([(-0.30, 0.34), (-0.08, 0.34), (-0.30, 0.62), (-0.52, 0.62)])
    pen.dark_line([(-0.44, 0.54), (0.44, -0.46)], 0.10)


def _ctl_chaos(pen, pal):
    for start, end, tip in ((15, 155, 155), (195, 335, 335)):
        arc = _circle(0.62, 24, start=start, end=end)
        pen.line(arc, 0.10)
        ex, ey = arc[-1]
        # an arrowhead pointing along the tangent
        ang = math.radians(tip)
        dx, dy = -math.sin(ang), math.cos(ang)
        px, py = -dy, dx
        pen.poly([(ex + dx * 0.20, ey + dy * 0.20),
                  (ex - dx * 0.02 + px * 0.12, ey - dy * 0.02 + py * 0.12),
                  (ex - dx * 0.02 - px * 0.12, ey - dy * 0.02 - py * 0.12)])


def _ctl_charm(pen, pal):
    pen.poly(_off(heart_pts(0.50), 0, 0.04))
    pen.dark_line(spiral_pts(1.7, 0.05, 0.075, phase=0.0), 0.035)
    _sparkle(pen, 0.62, -0.52, 0.12)
    _sparkle(pen, -0.58, -0.44, 0.09)


# ---- damage over time: new icons ----------------------------------------------------------------

def _dot_burn(pen, pal):
    pen.poly([(0, -0.94), (0.28, -0.50), (0.48, -0.08), (0.44, 0.36), (0.16, 0.60),
              (0, 0.64), (-0.16, 0.60), (-0.44, 0.36), (-0.48, -0.08), (-0.28, -0.50)])
    pen.line([(0, 0.46), (-0.18, 0.20), (-0.04, -0.02), (0.16, -0.20)], 0.06)
    pen.dot((0.38, -0.52), 0.07)
    pen.dot((-0.34, -0.60), 0.05)


def _dot_bleed(pen, pal):
    pen.poly([(0, -0.88), (0.30, -0.28), (0.44, 0.10), (0.36, 0.44), (0, 0.62),
              (-0.36, 0.44), (-0.44, 0.10), (-0.30, -0.28)])
    pen.poly([(0.54, 0.16), (0.66, 0.36), (0.62, 0.54), (0.48, 0.50), (0.44, 0.34)])
    pen.poly([(-0.50, 0.34), (-0.60, 0.48), (-0.56, 0.60), (-0.44, 0.56), (-0.40, 0.44)])


def _dot_poison(pen, pal):
    pen.dot((0, 0.06), 0.48)
    pen.roundrect((-0.20, -0.70, 0.20, -0.26), 0.06)
    pen.dark_line([(-0.34, 0.10), (0.34, 0.10)], 0.035)
    pen.dark_dot((-0.18, 0.28), 0.08)
    pen.dark_dot((0.14, 0.34), 0.06)
    pen.dark_dot((0.02, 0.50), 0.05)
    pen.dark_dot((0, -0.44), 0.05)


# ---- protection: the reference Shield and Ctrl Immunity icons, plus a new aura -------------------

def _barrier(pen, pal):
    pen.line(_closed(_circle(0.84, 64)), 0.07)
    pen.dot((0, -0.36), 0.14)
    pen.line([(0, -0.10), (-0.30, 0.04)], 0.11)
    pen.line([(0, -0.10), (0.30, 0.04)], 0.11)
    pen.line([(0, 0.22), (-0.20, 0.50)], 0.11)
    pen.line([(0, 0.22), (0.20, 0.50)], 0.11)
    pen.line([(0, -0.22), (0, 0.22)], 0.16)


def _invincible(pen, pal):
    pen.poly(star_pts(5, 0.52, 0.22))
    pen.line(_closed(_circle(0.72, 48)), 0.05)
    for a in range(0, 360, 45):
        rad = math.radians(a)
        pen.line([(0.78 * math.cos(rad), 0.78 * math.sin(rad)),
                  (0.96 * math.cos(rad), 0.96 * math.sin(rad))], 0.06)


def _immune(pen, pal):
    pen.dot((0, -0.30), 0.12)
    pen.line([(0, -0.16), (0, 0.28)], 0.15)
    pen.poly([(-0.10, -0.26), (-0.54, -0.06), (-0.70, 0.26), (-0.42, 0.30), (-0.34, 0.10),
              (-0.10, 0.10)])
    pen.poly([(0.10, -0.26), (0.54, -0.06), (0.70, 0.26), (0.42, 0.30), (0.34, 0.10),
              (0.10, 0.10)])
    pen.line([(-0.14, 0.28), (-0.10, 0.56)], 0.08)
    pen.line([(0.14, 0.28), (0.10, 0.56)], 0.08)
    pen.line(_closed(_circle(0.20, 32, cy=-0.62)), 0.05)


GLYPHS = {
    "heart": _heart, "sword": _sword, "orb": _skill, "armor": _armor,
    "armor_up": _armor, "armor_down": _armor_down,
    "speed": _speed, "star": _star, "dodge": _dodge,
    "drop": _drop_up, "drop_up": _drop_up, "drop_down": _drop_down,
    "target": _target, "crit": _crit, "elem": _elem, "ward": _ward,
    "plus": _leaf, "plus_up": _leaf, "plus_down": _skull,
    "ctl_stun": _ctl_stun, "ctl_freeze": _ctl_freeze, "ctl_petrify": _ctl_petrify,
    "ctl_sleep": _ctl_sleep, "ctl_paralyze": _ctl_paralyze, "ctl_root": _ctl_root,
    "ctl_fear": _ctl_fear, "ctl_silence": _ctl_silence, "ctl_chaos": _ctl_chaos,
    "ctl_charm": _ctl_charm,
    "dot_burn": _dot_burn, "dot_bleed": _dot_bleed, "dot_poison": _dot_poison,
    "barrier": _barrier, "invincible": _invincible, "immune": _immune,
}


def glyph_for(key):
    if key in GLYPHS:
        return GLYPHS[key]
    name, _, direction = key.rpartition("_")
    if direction in ("up", "down") and name in GLYPHS:
        return GLYPHS[name]
    raise KeyError(key)

# ---- tile, neon glyph, icon ----------------------------------------------------------------------

def _mix(a, b, t):
    """Blend colour `a` toward colour `b` by `t` (0-1)."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vgrad(top, bottom, w=W, h=W):
    """A vertical gradient of the given size."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(h - 1, 1)
        d.line([(0, y), (w, y)],
               fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,))
    return im


def _tile(key):
    """The rounded plate the glyph sits on: a near-black body inside a glowing coloured frame."""
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    pal = palette_for(key)
    m = TILE_MARGIN
    box = (m, m, W - m, W - m)

    # the frame glows onto the battle background, like the plate rim in the reference
    bloom = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(bloom).rounded_rectangle(box, TILE_RADIUS, outline=pal.glow + (130,),
                                            width=TILE_BORDER)
    im.alpha_composite(bloom.filter(ImageFilter.GaussianBlur(24)))

    body = _vgrad(TILE_HI, TILE_LO)
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, TILE_RADIUS, fill=255)
    im.paste(body, (0, 0), mask)

    # the frame is a vertical gradient: a lit top edge, a saturated middle, a dark base
    frame = _vgrad(_mix(pal.hi, (255, 255, 255), 0.10), _mix(pal.lo, (0, 0, 0), 0.10))
    band = Image.new("L", (W, W), 0)
    ImageDraw.Draw(band).rounded_rectangle(box, TILE_RADIUS, outline=255, width=TILE_BORDER)
    im.paste(frame, (0, 0), band)

    # dark hairlines give the frame an outer edge and an inner seam
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, TILE_RADIUS, outline=(0, 0, 0, 160), width=3)
    d.rounded_rectangle((m + TILE_BORDER, m + TILE_BORDER, W - m - TILE_BORDER, W - m - TILE_BORDER),
                        TILE_RADIUS - TILE_BORDER, outline=(0, 0, 0, 150), width=2)

    # a glassy sheen over the top half, brightest at the top-left corner
    sheen = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.rounded_rectangle((m + TILE_BORDER, m + TILE_BORDER, W - m - TILE_BORDER, W // 2),
                         TILE_RADIUS - TILE_BORDER, fill=(255, 255, 255, 20))
    sd.ellipse((m + 22, m + 18, m + 210, m + 130), fill=(255, 255, 255, 22))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"),
                                       mask.point(lambda v: 255 if v else 0)))
    im.alpha_composite(sheen.filter(ImageFilter.GaussianBlur(22)))
    return im, pal


def _neon_glyph(layer, pal):
    """Split the glyph into a white-hot body, a saturated rim and a wide bloom."""
    fill = layer.convert("L").point(lambda v: 255 if v > 190 else 0)   # the white fill only
    silhouette = layer.getchannel("A")                                 # fill plus its rim
    rim = ImageChops.subtract(silhouette, fill)

    wide = silhouette.filter(ImageFilter.GaussianBlur(30)).point(lambda v: int(v * 0.45))
    tight = silhouette.filter(ImageFilter.GaussianBlur(RIM_BLUR)).point(lambda v: int(v * 0.90))
    glow = Image.new("RGBA", (W, W), pal.glow + (0,))
    glow.putalpha(wide)
    hot = Image.new("RGBA", (W, W), pal.glow + (0,))
    hot.putalpha(tight)

    core = _vgrad(_mix((255, 255, 255), pal.hi, 0.02), _mix((255, 255, 255), pal.hi, 0.14))
    core.putalpha(fill)

    edge = _vgrad(_mix(pal.hi, (255, 255, 255), 0.10), _mix(pal.lo, (0, 0, 0), 0.05))
    edge.putalpha(rim)
    return glow, hot, core, edge


def draw_icon(key):
    """The finished 128 px RGBA PNG image for one icon key."""
    im, pal = _tile(key)
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    pen = Pen(layer, (0, 0, 0))   # silhouette: white shapes, black outline and details
    glyph_for(key)(pen, pal)
    for part in _neon_glyph(layer, pal):
        im.alpha_composite(part)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()


def _text(d, xy, text, font, fill=(238, 242, 252, 255), shadow=(0, 0, 0, 190)):
    """Text with the hard drop shadow the reference panel uses."""
    d.text((xy[0] + 2, xy[1] + 2), text, font=font, fill=shadow)
    d.text(xy, text, font=font, fill=fill)


def sheet(icons, path):
    """A contact sheet of every icon with its key, for eyeballing the whole set."""
    cols, cell = 7, 156
    rows = math.ceil(len(icons) / cols)
    im = Image.new("RGBA", (cols * cell, rows * cell), (30, 36, 50, 255))
    d = ImageDraw.Draw(im)
    font = _font("/usr/share/fonts/droid/DroidSans.ttf", 13)
    for i, key in enumerate(sorted(icons)):
        x, y = (i % cols) * cell, (i // cols) * cell
        im.alpha_composite(icons[key], dest=(x + 14, y + 6))
        d.text((x + 14, y + 136), key, fill=(230, 232, 240, 255), font=font)
    im.save(path)


BUFF_PAIRS = (("heart", "HP Cap"), ("sword", "ATK"), ("armor", "DEF"), ("speed", "SPD"),
              ("target", "Hit"), ("dodge", "Dodge"), ("crit", "Crit"))


def buff_sheet(icons, path):
    """The reference panel: a Buff/Debuff table of green increases and red reductions."""
    tile_w, tile_h, gap, margin, header = 540, 150, 16, 24, 104
    width = 2 * tile_w + gap + 2 * margin
    height = header + len(BUFF_PAIRS) * (tile_h + gap) + margin
    im = Image.new("RGBA", (width, height), (27, 34, 50, 255))

    # a quiet vertical shade and a faint blue tech texture in the top-right, like the reference
    im.paste(_vgrad((36, 44, 64), (20, 26, 40), width, height), (0, 0))
    pattern = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pattern)
    for i in range(-height, width, 46):
        pd.line([(i, 0), (i + height, height)], fill=(78, 110, 176, 18), width=2)
    im.alpha_composite(pattern)

    # the title sits in its own dark plaque, like the header of the reference panel
    band_h = header - 18
    band = _vgrad((45, 55, 80), (30, 38, 55), width - 2 * margin, band_h)
    band_mask = Image.new("L", (width - 2 * margin, band_h), 0)
    ImageDraw.Draw(band_mask).rounded_rectangle((0, 0, width - 2 * margin - 1, band_h - 1), 14,
                                                fill=255)
    im.paste(band, (margin, 10), band_mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((margin, 10, width - margin, 10 + band_h), 14, outline=(62, 76, 106, 255),
                        width=2)

    title = _font("/usr/share/fonts/droid/DroidSerif-BoldItalic.ttf", 46)
    _text(d, (margin + 24, 26), "Buff/Debuff", title, (226, 233, 248, 255))

    label = _font("/usr/share/fonts/droid/DroidSans-Bold.ttf", 30)
    for row, (glyph, name) in enumerate(BUFF_PAIRS):
        for col, (direction, verb) in enumerate((("up", "Increases"), ("down", "Reduces"))):
            x = margin + col * (tile_w + gap)
            y = header + row * (tile_h + gap)
            box = (x, y, x + tile_w, y + tile_h)

            tile = _vgrad((46, 56, 82), (35, 43, 62), tile_w, tile_h)
            mask = Image.new("L", (tile_w, tile_h), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, tile_w - 1, tile_h - 1), 18, fill=255)
            im.paste(tile, (x, y), mask)
            d.rounded_rectangle(box, 18, outline=(64, 78, 108, 255), width=2)

            icon = icons[f"{glyph}_{direction}"].resize((112, 112), Image.LANCZOS)
            im.alpha_composite(icon, dest=(x + 18, y + (tile_h - 112) // 2))
            _text(d, (x + 152, y + 50), f"{name} {verb}", label)
    im.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ART_DIR,
                    help="where the st_<key>.png files go (default: %(default)s)")
    ap.add_argument("--sheet", type=Path, default=None,
                    help="also write a contact sheet of the whole set here")
    ap.add_argument("--buff-sheet", type=Path, default=None,
                    help="also write the buff/debuff panel, in the style of the reference sheet")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    icons = {}
    for key in icon_keys():
        icons[key] = draw_icon(key)
        icons[key].save(args.out / f"st_{key}.png")
    if args.sheet:
        args.sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet(icons, args.sheet)
    if args.buff_sheet:
        args.buff_sheet.parent.mkdir(parents=True, exist_ok=True)
        buff_sheet(icons, args.buff_sheet)
    print(f"drew {len(icons)} icons into {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
