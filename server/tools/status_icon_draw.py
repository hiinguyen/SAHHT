"""Draw the status-bar icon set `st_<key>.png` that `tools/status_icons.py` ships.

    python3 -m tools.status_icon_draw [--out DIR] [--sheet PATH]

Every icon follows `docs/status-icon-brief.md`, as a round coin: a dark navy disc with
a bold coloured rim and a white glyph, plus a small arrow badge in the top right corner.
The rim colour is the group (buff green, debuff red, control purple, damage over time
orange, protection blue or gold) and the badge arrow repeats up or down, so buff and
debuff stay distinguishable even without colour. Everything is drawn at 512 px and
downscaled to 128 px, so the PNGs are antialiased; the shapes are plain geometry, so
the set is deterministic and can be regenerated any time.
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
R_OUT = 230                 # rim outer radius, working resolution
RING = 26                   # rim thickness
U = 190                     # glyph unit: pixels per 1.0 of glyph coordinates
O = 8                       # glyph outline, px
WHITE = (252, 253, 255, 255)
CHIP = (429, 81)            # arrow badge centre
CHIP_R = 56
DISC_HI = (44, 50, 74)
DISC_LO = (22, 26, 42)

Palette = namedtuple("Palette", "hi lo dark glow")
PAL = {
    "green":  Palette((120, 230, 130), (34, 150, 60), (14, 30, 22), (70, 217, 78)),
    "red":    Palette((255, 120, 100), (200, 40, 30), (46, 12, 10), (255, 95, 74)),
    "purple": Palette((185, 140, 255), (110, 40, 190), (28, 12, 48), (168, 107, 255)),
    "orange": Palette((255, 190, 90), (225, 110, 20), (48, 26, 8), (255, 171, 64)),
    "olive":  Palette((205, 225, 90), (115, 140, 25), (32, 38, 12), (183, 209, 62)),
    "blue":   Palette((120, 190, 255), (25, 95, 190), (10, 24, 44), (78, 166, 255)),
    "gold":   Palette((255, 215, 110), (215, 140, 20), (46, 30, 8), (255, 205, 60)),
    "sky":    Palette((170, 220, 255), (60, 130, 190), (12, 28, 44), (140, 214, 255)),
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


# ---- the 13 stat glyphs --------------------------------------------------------------------------

def _sword(pen, pal):
    pen.poly(
        [(0, -0.94), (0.16, -0.52), (0.18, 0.30), (-0.18, 0.30), (-0.16, -0.52)],
        [(-0.48, 0.30), (0.48, 0.30), (0.48, 0.48), (-0.48, 0.48)],
        [(-0.11, 0.48), (0.11, 0.48), (0.11, 0.80), (-0.11, 0.80)],
    )
    pen.dot((0, 0.88), 0.12)
    pen.dark_line([(0, -0.70), (0, 0.20)], 0.04)


def _orb(pen, pal):
    pen.dot((0, 0.02), 0.54)
    pen.dark_line(spiral_pts(0.8, 0.22, 0.30, phase=math.pi), 0.05)
    for sx, sy, s in ((-0.62, -0.58, 0.12), (0.58, -0.42, 0.09), (0.44, 0.60, 0.10)):
        pen.poly(_off(star_pts(4, s, s * 0.42), sx, sy))


def _armor(pen, pal):
    pen.poly([(-0.58, -0.64), (0.58, -0.64), (0.58, -0.02), (0.0, 0.70), (-0.58, -0.02)])
    pen.dark_line([(0, -0.58), (0, 0.54)], 0.05)
    pen.dark_line([(-0.56, -0.30), (0.56, -0.30)], 0.05)


def _speed(pen, pal):
    for x0 in (-0.68, -0.22, 0.24):
        pen.line([(x0, -0.50), (x0 + 0.36, 0.0), (x0, 0.50)], 0.15)


def _heart(pen, pal):
    pen.poly(heart_pts(1.05))


def _star(pen, pal):
    pen.poly(star_pts(5, 0.95, 0.42))


def _dodge(pen, pal):
    pen.line([(-0.76, -0.36), (0.18, -0.36), (0.44, -0.56)], 0.13)
    pen.line([(-0.66, 0.0), (0.42, 0.0), (0.70, -0.22)], 0.14)
    pen.line([(-0.58, 0.36), (0.06, 0.36), (0.28, 0.18)], 0.13)


def _drop(pen, pal):
    pen.poly([(0, -0.92), (0.31, -0.30), (0.46, 0.10), (0.37, 0.44), (0, 0.63),
              (-0.37, 0.44), (-0.46, 0.10), (-0.31, -0.30)])


def _target(pen, pal):
    pen.dot((0, 0), 0.54)
    pen.dark_dot((0, 0), 0.35)
    pen.dot((0, 0), 0.16)
    for a in (0, 90, 180, 270):
        rad = math.radians(a)
        pen.line([(0.56 * math.cos(rad), 0.56 * math.sin(rad)),
                 (0.92 * math.cos(rad), 0.92 * math.sin(rad))], 0.11)


def _crit(pen, pal):
    pen.poly(star_pts(4, 0.88, 0.22))
    for sx, sy, s in ((-0.58, 0.50, 0.11), (0.58, -0.54, 0.14)):
        pen.poly(_off(star_pts(4, s, s * 0.40), sx, sy))


def _elem(pen, pal):
    pen.poly([(0, -0.95), (0.42, -0.32), (0.35, 0.34), (0, 0.64), (-0.35, 0.34), (-0.42, -0.32)])
    pen.poly([(0, -0.05), (0.35, 0.34), (0, 0.64), (-0.35, 0.34)], fill=pal.hi + (255,))
    pen.dark_line([(0, -0.82), (0, 0.52)], 0.045)
    pen.dark_line([(-0.40, -0.28), (0, -0.06)], 0.04)
    pen.dark_line([(0.40, -0.28), (0, -0.06)], 0.04)


def _ward(pen, pal):
    pen.poly([(-0.55, -0.68), (0.55, -0.68), (0.55, 0.02), (0, 0.72), (-0.55, 0.02)])
    pen.poly(_off(star_pts(4, 0.27, 0.085), 0, -0.04), fill=pal.hi + (255,))
    pen.dark_line([(0, -0.44), (0, -0.30)], 0.04)


def _plus(pen, pal):
    pen.line([(-0.58, 0), (0.58, 0)], 0.36)
    pen.line([(0, -0.58), (0, 0.58)], 0.36)


# ---- the 10 control glyphs -----------------------------------------------------------------------

def _ctl_stun(pen, pal):
    pen.line(spiral_pts(2.6, 0.09, 0.14), 0.12)
    for sx, sy, s in ((-0.62, -0.46, 0.12), (0.50, 0.54, 0.14)):
        pen.poly(_off(star_pts(4, s, s * 0.42), sx, sy))


def _ctl_freeze(pen, pal):
    for a in range(0, 360, 60):
        rad = math.radians(a)
        dx, dy = math.cos(rad), math.sin(rad)
        pen.line([(0.05 * dx, 0.05 * dy), (0.90 * dx, 0.90 * dy)], 0.10)
        for side in (1, -1):
            ba = rad + side * math.radians(62)
            bx, by = math.cos(ba), math.sin(ba)
            pen.line([(0.48 * dx, 0.48 * dy), (0.48 * dx + 0.30 * bx, 0.48 * dy + 0.30 * by)], 0.08)
    pen.dot((0, 0), 0.13)


def _ctl_petrify(pen, pal):
    pen.poly([(-0.66, 0.30), (-0.50, -0.30), (-0.10, -0.62), (0.34, -0.55), (0.66, -0.06),
              (0.59, 0.46), (0.15, 0.63), (-0.30, 0.59)])
    pen.dark_line([(-0.32, -0.24), (-0.02, -0.06), (0.09, 0.30)], 0.045)
    pen.dark_line([(0.30, -0.38), (0.09, -0.13)], 0.04)


def _ctl_sleep(pen, pal):
    pen.line([(-0.48, 0.68), (0.16, 0.68), (-0.48, 0.10), (0.16, 0.10)], 0.13)
    pen.line([(0.26, -0.10), (0.62, -0.10), (0.26, -0.44), (0.62, -0.44)], 0.10)


def _ctl_paralyze(pen, pal):
    pen.poly([(0.32, -0.98), (-0.28, 0.02), (-0.02, 0.02), (-0.32, 0.98),
              (0.32, -0.14), (0.05, -0.14)])


def _ctl_root(pen, pal):
    pen.line([(-0.36, 0.10), (-0.36, -0.20), (0.0, -0.50), (0.36, -0.20), (0.36, 0.10)], 0.15)
    pen.roundrect((-0.54, 0.04, 0.54, 0.70), 0.14)
    pen.dark_dot((0, 0.33), 0.12)
    pen.dark_line([(0, 0.39), (0, 0.56)], 0.07)


def _ctl_fear(pen, pal):
    pen.poly([(-0.54, 0.12), (-0.54, -0.34), (-0.25, -0.70), (0.25, -0.70), (0.54, -0.34),
              (0.54, 0.12), (0.38, 0.56), (0.19, 0.32), (0.0, 0.56), (-0.19, 0.32), (-0.38, 0.56)])
    pen.dark_dot((-0.20, -0.30), 0.11)
    pen.dark_dot((0.20, -0.30), 0.11)
    pen.dark_dot((0, 0.02), 0.10)


def _ctl_silence(pen, pal):
    pen.poly(
        [(-0.76, -0.22), (-0.44, -0.22), (-0.44, 0.22), (-0.76, 0.22)],
        [(-0.44, -0.22), (-0.02, -0.62), (-0.02, 0.62), (-0.44, 0.22)],
    )
    for r in (0.32, 0.48):
        pts = [(-0.02 + r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))
               for a in range(-55, 56, 10)]
        pen.line(pts, 0.08)
    pen.line([(-0.82, 0.76), (0.64, -0.58)], 0.11, fill=pal.hi + (255,))


def _ctl_chaos(pen, pal):
    for mirror in (1.0, -1.0):
        pen.line(spiral_pts(1.6, 0.07, 0.15, mirror=mirror, phase=math.pi / 2), 0.10)
    pen.dot((0, 0), 0.11)


def _ctl_charm(pen, pal):
    pen.poly(heart_pts(0.76, off=(0.02, -0.02)))
    pen.line([(-0.84, 0.84), (0.60, -0.44)], 0.06)
    pen.poly([(0.64, -0.54), (0.69, -0.21), (0.38, -0.38)])
    pen.line([(-0.84, 0.84), (-0.64, 0.70)], 0.055)
    pen.line([(-0.84, 0.84), (-0.70, 0.64)], 0.055)
    for sx, sy, s in ((0.52, 0.48, 0.10), (-0.48, -0.52, 0.12)):
        pen.poly(_off(star_pts(4, s, s * 0.42), sx, sy))


# ---- the 3 damage-over-time glyphs ----------------------------------------------------------------

def _dot_burn(pen, pal):
    pen.poly([(0, -0.98), (0.21, -0.52), (0.52, -0.15), (0.48, 0.33), (0.21, 0.60), (0, 0.64),
              (-0.21, 0.60), (-0.48, 0.33), (-0.52, -0.15), (-0.21, -0.52)])
    pen.poly([(0, -0.50), (0.15, -0.15), (0.31, 0.12), (0.27, 0.42), (0, 0.52),
              (-0.27, 0.42), (-0.31, 0.12), (-0.15, -0.15)], fill=pal.hi + (255,))


def _dot_bleed(pen, pal):
    pen.poly([(0, -0.95), (0.29, -0.36), (0.44, 0.05), (0.35, 0.42), (0, 0.58),
              (-0.35, 0.42), (-0.44, 0.05), (-0.29, -0.36)])
    pen.dot((0.54, 0.40), 0.10)
    pen.dot((-0.50, 0.52), 0.08)
    pen.dot((0.42, -0.60), 0.07)


def _dot_poison(pen, pal):
    pen.dot((0, -0.19), 0.52)
    pen.roundrect((-0.31, 0.23, 0.31, 0.61), 0.13)
    pen.dark_dot((-0.21, -0.25), 0.12)
    pen.dark_dot((0.21, -0.25), 0.12)
    pen.poly([(0, 0.0), (0.09, 0.17), (-0.09, 0.17)], fill=pen.dark)
    pen.dark_line([(-0.12, 0.32), (-0.12, 0.53)], 0.04)
    pen.dark_line([(0.12, 0.32), (0.12, 0.53)], 0.04)


# ---- the 3 protection glyphs ----------------------------------------------------------------------

def _barrier(pen, pal):
    pts = [(-0.64, 0.28), (-0.64, -0.04)]
    t = math.pi
    while t >= 0:
        pts.append((0.64 * math.cos(t), -0.04 - 0.62 * math.sin(t)))
        t -= math.pi / 16
    pts += [(0.64, -0.04), (0.64, 0.28)]
    pen.poly(pts)
    pen.roundrect((-0.80, 0.28, 0.80, 0.42), 0.07)
    # an inner rim arc gives the dome a pane of glass
    arc = [(0.44 * math.cos(t), -0.04 - 0.40 * math.sin(t))
           for t in [math.radians(a) for a in range(22, 159, 8)]]
    pen.dark_line(arc, 0.035)
    pen.poly(_off(star_pts(4, 0.11, 0.05), 0.48, -0.46))


def _invincible(pen, pal):
    for i in range(8):
        a = math.radians(45 * i - 90)
        r2 = 0.90 if i % 2 == 0 else 0.62
        pen.line([(0.36 * math.cos(a), 0.36 * math.sin(a)),
                 (r2 * math.cos(a), r2 * math.sin(a))], 0.10)
    pen.dot((0, 0), 0.27)
    pen.dark_dot((0, 0), 0.14)


def _immune(pen, pal):
    pen.poly([(-0.55, -0.62), (0.55, -0.62), (0.55, -0.04), (0, 0.66), (-0.55, -0.04)])
    pen.dark_line([(-0.25, -0.10), (-0.04, 0.15), (0.31, -0.32)], 0.11)


GLYPHS = {
    "sword": _sword, "orb": _orb, "armor": _armor, "speed": _speed, "heart": _heart,
    "star": _star, "dodge": _dodge, "drop": _drop, "target": _target, "crit": _crit,
    "elem": _elem, "ward": _ward, "plus": _plus,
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


# ---- coin, arrow badge, icon ---------------------------------------------------------------------

def _mix(a, b, t):
    """Blend colour `a` toward colour `b` by `t` (0-1)."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vgrad(top, bottom):
    """A full-canvas vertical gradient."""
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for y in range(W):
        t = y / (W - 1)
        d.line([(0, y), (W, y)],
               fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,))
    return im


def _disc(size, inner, outer):
    """A radial gradient disc, bright in the middle, as a square image `size` px across."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = size / 2.0
    for r in range(int(c), 0, -1):
        t = r / c
        d.ellipse((c - r, c - r, c + r, c + r),
                  fill=tuple(int(inner[i] + (outer[i] - inner[i]) * t ** 1.35) for i in range(3)) + (255,))
    return layer


def _coin(key):
    """The dark glassy disc with its metallic coloured rim, outer glow and shadow."""
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    pal = palette_for(key)
    box = (CX - R_OUT, CX - R_OUT, CX + R_OUT, CX + R_OUT)
    disc_r = R_OUT - RING
    disc_box = (CX - disc_r, CX - disc_r, CX + disc_r, CX + disc_r)

    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(box, fill=pal.glow + (120,))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(20)))

    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(box, fill=(0, 0, 0, 150))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(11)), (0, 10))

    disc_mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(disc_mask).ellipse(disc_box, fill=255)
    # tint the glass very slightly with the group colour, so the whole icon reads as buff or debuff
    disc = _vgrad(_mix(DISC_HI, pal.lo, 0.16), _mix(DISC_LO, pal.dark, 0.18))

    # light from the upper left: a broad sheen and a hot core
    sheen = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.ellipse((CX - disc_r * 1.05, CX - disc_r * 1.45, CX + disc_r * 0.55, CX + disc_r * 0.25),
               fill=(130, 160, 225, 70))
    disc.alpha_composite(sheen.filter(ImageFilter.GaussianBlur(55)))
    # darken the lower right so the disc reads as a sphere
    vignette = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vignette)
    vd.ellipse((CX - disc_r * 0.30, CX + disc_r * 0.10, CX + disc_r * 1.55, CX + disc_r * 1.65),
               fill=(0, 0, 0, 120))
    disc.alpha_composite(vignette.filter(ImageFilter.GaussianBlur(50)))
    im.paste(disc, (0, 0), disc_mask)

    # rim: metallic vertical gradient, then a specular arc at the upper left
    coin_mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(coin_mask).ellipse(box, fill=255)
    ring = _vgrad(pal.hi, pal.lo)
    ring.putalpha(ImageChops.multiply(ring.getchannel("A"), coin_mask))
    ring.paste((0, 0, 0, 0), (0, 0), disc_mask)
    spec = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(spec).arc((CX - R_OUT + 3, CX - R_OUT + 3, CX + R_OUT - 3, CX + R_OUT - 3),
                            200, 335, fill=(255, 255, 255, 190), width=RING - 8)
    spec.putalpha(ImageChops.multiply(spec.getchannel("A"), coin_mask))
    spec.paste((0, 0, 0, 0), (0, 0), disc_mask)
    ring.alpha_composite(spec.filter(ImageFilter.GaussianBlur(3)))
    dark = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(dark).arc((CX - R_OUT + 3, CX - R_OUT + 3, CX + R_OUT - 3, CX + R_OUT - 3),
                             15, 125, fill=(0, 0, 0, 120), width=RING - 10)
    dark.putalpha(ImageChops.multiply(dark.getchannel("A"), coin_mask))
    dark.paste((0, 0, 0, 0), (0, 0), disc_mask)
    ring.alpha_composite(dark.filter(ImageFilter.GaussianBlur(4)))
    im.alpha_composite(ring)

    d = ImageDraw.Draw(im)
    edge = tuple(int(c * 0.55) for c in pal.lo) + (255,)
    d.ellipse(box, outline=edge, width=6)
    d.ellipse(disc_box, outline=(9, 11, 20, 255), width=5)
    # a thin bright inner lip on the rim catches the light
    lip = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(lip).arc((CX - R_OUT + RING + 2, CX - R_OUT + RING + 2,
                             CX + R_OUT - RING - 2, CX + R_OUT - RING - 2),
                            196, 342, fill=(255, 255, 255, 70), width=3)
    im.alpha_composite(lip.filter(ImageFilter.GaussianBlur(1)))

    return im, pal


def _badge_arrow(im, up):
    """A gem-like green or red badge with a white up or down arrow, at the top right."""
    cx, cy = CHIP[0], CHIP[1]
    box = (cx - CHIP_R, cy - CHIP_R, cx + CHIP_R, cy + CHIP_R)
    fill = (72, 210, 96) if up else (236, 74, 58)

    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(box, fill=(0, 0, 0, 190))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(4)), (0, 4))

    d = ImageDraw.Draw(im)
    d.ellipse((cx - CHIP_R - 7, cy - CHIP_R - 7, cx + CHIP_R + 7, cy + CHIP_R + 7),
              fill=(18, 22, 36, 255))
    gem = _disc(CHIP_R * 2, tuple(min(255, int(c * 1.35)) for c in fill), tuple(int(c * 0.62) for c in fill))
    mask = Image.new("L", gem.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, gem.width - 1, gem.height - 1), fill=255)
    im.paste(gem, (cx - CHIP_R, cy - CHIP_R), mask)
    # glassy highlight and a thin bright rim
    gloss = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse((cx - CHIP_R * 0.80, cy - CHIP_R * 0.92,
                                   cx + CHIP_R * 0.30, cy - CHIP_R * 0.02),
                                  fill=(255, 255, 255, 150))
    gloss_mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(gloss_mask).ellipse(box, fill=255)
    gloss.putalpha(ImageChops.multiply(gloss.getchannel("A"), gloss_mask))
    im.alpha_composite(gloss.filter(ImageFilter.GaussianBlur(5)))
    d.ellipse(box, outline=(255, 255, 255, 120), width=3)

    chevron = [(-17, 11), (0, -11), (17, 11)] if up else [(-17, -11), (0, 11), (17, -11)]
    for grow, col in ((7, (18, 22, 36, 255)), (0, (255, 255, 255, 255))):
        pts = [(cx + x * (1 + grow / 22.0), cy + y * (1 + grow / 22.0)) for x, y in chevron]
        d.polygon(pts, fill=col)


def _shade_glyph(layer, pal):
    """Recolour the white glyph body with a soft top-down gradient and add a coloured glow."""
    r, g, b, a = layer.split()
    bright = ImageChops.multiply(r.point(lambda v: 255 if v > 190 else 0),
                                 g.point(lambda v: 255 if v > 190 else 0))
    bright = ImageChops.multiply(bright, b.point(lambda v: 255 if v > 190 else 0))
    body = ImageChops.multiply(bright, a)

    shaded = layer.copy()
    shaded.paste(_vgrad((255, 255, 255), (224, 232, 246)), (0, 0), body)

    halo = Image.new("RGBA", (W, W), pal.glow + (0,))
    halo.putalpha(ImageChops.multiply(body.filter(ImageFilter.GaussianBlur(10)),
                                      Image.new("L", (W, W), 115)))
    # a soft shadow under the glyph lifts it off the glass
    shadow = Image.new("RGBA", (W, W), (6, 8, 16, 0))
    shadow.putalpha(ImageChops.multiply(body.filter(ImageFilter.GaussianBlur(7)),
                                        Image.new("L", (W, W), 130)))
    return halo, shadow, shaded


def draw_icon(key):
    """The finished 128 px RGBA PNG image for one icon key."""
    im, pal = _coin(key)
    if key.endswith("_up") or key.endswith("_down"):
        _badge_arrow(im, key.endswith("_up"))
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    pen = Pen(layer, pal.dark)
    glyph_for(key)(pen, pal)
    halo, shadow, shaded = _shade_glyph(layer, pal)
    im.alpha_composite(halo)
    im.alpha_composite(shadow, (0, 6))
    im.alpha_composite(shaded)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def sheet(icons, path):
    """A contact sheet of every icon with its key, for eyeballing the whole set."""
    cols, cell = 7, 156
    rows = math.ceil(len(icons) / cols)
    im = Image.new("RGBA", (cols * cell, rows * cell), (34, 38, 52, 255))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.load_default(size=13)
    except TypeError:
        font = ImageFont.load_default()
    for i, key in enumerate(sorted(icons)):
        x, y = (i % cols) * cell, (i // cols) * cell
        im.alpha_composite(icons[key], dest=(x + 14, y + 6))
        d.text((x + 14, y + 136), key, fill=(230, 232, 240, 255), font=font)
    im.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ART_DIR,
                    help="where the st_<key>.png files go (default: %(default)s)")
    ap.add_argument("--sheet", type=Path, default=None,
                    help="also write a contact sheet of the whole set here")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    icons = {}
    for key in icon_keys():
        icons[key] = draw_icon(key)
        icons[key].save(args.out / f"st_{key}.png")
    if args.sheet:
        args.sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet(icons, args.sheet)
    print(f"drew {len(icons)} icons into {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
