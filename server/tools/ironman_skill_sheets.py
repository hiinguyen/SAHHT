"""Cut the sprites of Iron Man's skill set (docs/ironman-skill-prompts.md) out of the sheets an image AI drew.

    python3 -m tools.ironman_skill_sheets build/ironman_skills_kit/generated build/ironman_skills_sprites \\
        --parts build/ironman_new/ironman

The generated folder holds:

    poses_s3_1.png, poses_s3_2.png   8 poses each, 4 columns x 2 rows on flat grey, time order
    poses_s1_1.png, poses_s1_2.png   (skill 3 and skill 1: 16 poses; poses_s2.png: skill 2, 8 poses)
    fx_*.png                         effects on pure black, in the cells of `FX`

Poses are cut out of the grey as blobs, scaled to `POSE_SUPERSAMPLE` times the idle hero's height and
pivoted at the bottom centre. Effect frames keep their cell registration (an explosion stays on its
ground point from frame to frame) and one scale per set. The output is the `sprites.json` that
`tools.ironman_skills` reads, plus one PNG per sprite.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image

from tools import art_kit, skill_sprites
from tools.ironman_skill_kit import (BLACK, GREY, KitError, _cell_union, erase_watermark, key_effect)

POSE_SUPERSAMPLE = 1.5
POSES_PER_SHEET = 8
# pose sheet -> (skill, first pose number)
POSE_SHEETS = {"poses_s3_1": ("s3", 1), "poses_s3_2": ("s3", 9),
               "poses_s1_1": ("s1", 1), "poses_s1_2": ("s1", 9), "poses_s2": ("s2", 1)}

GROUND, CENTER, NOSE, LEFT = "ground", "center", "nose", "left"


class Fx:
    """One effect set on a sheet: names, cell boxes (fractions of the sheet), pivot rule and size.

    `width` is the canvas width of a quarter of the sheet when the set `shared_scale`s (its frames keep
    their relative sizes), else the canvas width of each cut."""

    def __init__(self, names, boxes, width, pivot, shared_scale=True, flip=(), fade_edges=True):
        self.names, self.boxes, self.width, self.pivot, self.shared_scale = names, boxes, width, pivot, shared_scale
        self.flip, self.fade_edges = set(flip), fade_edges


def grid(columns: int, rows: int, top: float = 0.0, bottom: float = 1.0):
    height = (bottom - top) / rows
    return [(c / columns, top + r * height, (c + 1) / columns, top + (r + 1) * height)
            for r in range(rows) for c in range(columns)]


FX: Dict[str, List[Fx]] = {
    "fx_missile": [
        Fx(["msl_a"], [(0.0, 0.10, 0.67, 0.45)], 290, NOSE),
        Fx(["msl_b"], [(0.67, 0.10, 1.0, 0.45)], 190, NOSE),
        Fx(["puff_%d" % n for n in range(1, 5)], grid(4, 1, 0.52, 1.0), 170, CENTER),
    ],
    "fx_explosion": [Fx(["xs_%d" % n for n in range(1, 9)], grid(4, 2), 230, GROUND)],
    "fx_explosion_big": [Fx(["xb_%d" % n for n in range(1, 9)], grid(4, 2), 480, GROUND)],
    "fx_debris": [
        Fx(["chunk_%d" % n for n in range(1, 5)], grid(4, 1, 0.0, 0.5), 50, CENTER, shared_scale=False),
        Fx(["dust_1", "dust_2"], grid(4, 1, 0.5, 1.0)[:2], 120, CENTER, shared_scale=False),
        Fx(["crack_1", "crack_2"], grid(4, 1, 0.5, 1.0)[2:], 150, CENTER, shared_scale=False),
    ],
    # these two sheets are not on a grid: the AI drew long beams across two cells, so the boxes are measured
    "fx_repulsor": [
        Fx(["rep_1", "rep_2", "rep_3", "rep_4"],
           [(0.08, 0.15, 0.17, 0.33), (0.31, 0.13, 0.44, 0.37), (0.52, 0.06, 0.73, 0.43), (0.77, 0.15, 0.96, 0.34)],
           210, CENTER, shared_scale=True),
        Fx(["rep_5"], [(0.01, 0.67, 0.23, 0.82)], 300, LEFT, shared_scale=False, flip=("rep_5",), fade_edges=False),
        Fx(["rep_6", "rep_7", "rep_8"], [(0.25, 0.55, 0.51, 0.94), (0.53, 0.56, 0.75, 0.93), (0.78, 0.54, 0.97, 0.93)],
           210, CENTER, shared_scale=True),
    ],
    "fx_unibeam": [
        Fx(["uni_1", "uni_2", "uni_3", "uni_4"],
           [(0.05, 0.12, 0.20, 0.36), (0.27, 0.08, 0.44, 0.38), (0.50, 0.05, 0.70, 0.40), (0.75, 0.12, 0.97, 0.36)],
           210, CENTER, shared_scale=True),
        Fx(["uni_5"], [(0.02, 0.39, 0.52, 0.62)], 600, LEFT, shared_scale=False, fade_edges=False),
        Fx(["uni_6"], [(0.02, 0.64, 0.49, 0.88)], 600, LEFT, shared_scale=False, fade_edges=False),
        Fx(["uni_7", "uni_8"], [(0.54, 0.57, 0.74, 0.94), (0.77, 0.59, 0.97, 0.93)], 210, CENTER),
    ],
}


def _row_major(found) -> list:
    """The poses of a 4 x 2 grid in reading order: the top four by x, then the bottom four by x."""
    by_y = sorted(found, key=lambda b: (b["box"][1] + b["box"][3]) / 2)
    half = len(by_y) // 2
    return sorted(by_y[:half], key=lambda b: b["box"][0]) + sorted(by_y[half:], key=lambda b: b["box"][0])


def extract_poses(sheet: Image.Image, idle_height: float) -> List[Image.Image]:
    found = sorted(art_kit.blobs(art_kit.foreground(sheet)), key=lambda b: -b["area"])[:POSES_PER_SHEET]
    if len(found) < POSES_PER_SHEET:
        raise KitError("found %d poses, expected %d: ask the AI to keep every pose separate and on the grid"
                       % (len(found), POSES_PER_SHEET))
    crops = [art_kit.crop_blob(sheet, blob) for blob in _row_major(found)]
    body = sorted(crop.height for crop in crops)[len(crops) // 2]
    factor = idle_height * POSE_SUPERSAMPLE / body
    return [skill_sprites._scaled(crop, factor) for crop in crops]


def extract_fx(sheet: Image.Image, spec: Fx) -> List[Tuple[Image.Image, Tuple[float, float]]]:
    """(image, pivot) per cell. Registered sets share one scale so the frames of one effect match."""
    keyed = key_effect(sheet)
    cuts = []
    for name, (left, top, right, bottom) in zip(spec.names, spec.boxes):
        box = (int(left * sheet.width), int(top * sheet.height), int(right * sheet.width), int(bottom * sheet.height))
        cell = keyed.crop(box)
        try:
            cut, where = _cell_union(cell, 0.01 if name.startswith("puff") else 0.04)
        except KitError:
            raise KitError("the %s cell is empty" % name)
        if spec.pivot == GROUND:
            anchor = (cell.width / 2, cell.height - 6)
        elif spec.pivot == LEFT:
            anchor = (where[0], (where[1] + where[3]) / 2)
        elif spec.pivot == NOSE:
            anchor = (where[2], (where[1] + where[3]) / 2)
        else:
            anchor = (cell.width / 2, cell.height / 2)
        if spec.fade_edges:
            cut = skill_sprites._fade_cut_edges(cut, cell.width, where)
        if name in spec.flip:
            cut = cut.transpose(Image.FLIP_LEFT_RIGHT)
            where = (cell.width - where[2], where[1], cell.width - where[0], where[3])
            anchor = (where[0] if spec.pivot == LEFT else cell.width - anchor[0], anchor[1])
        cuts.append((cut, (anchor[0] - where[0], anchor[1] - where[1]), cell.width))
    if spec.shared_scale:
        # one scale for the whole set: `spec.width` is the canvas width of a quarter of the sheet
        factors = [spec.width / (sheet.width / 4)] * len(cuts)
    else:
        factors = [spec.width / cut.width for cut, _, _ in cuts]
    out = []
    for (cut, pivot, _), factor in zip(cuts, factors):
        image = skill_sprites._scaled(cut, factor)
        out.append((image, (pivot[0] * image.width / cut.width, pivot[1] * image.height / cut.height)))
    return out


def extract(out: Path, generated: Path, parts: Path) -> dict:
    idle_height = skill_sprites.idle_height(parts)
    out.mkdir(parents=True, exist_ok=True)
    sprites = {}

    def save(name, image, pivot):
        image.save(out / (name + ".png"))
        sprites[name] = {"file": name + ".png", "width": image.width, "height": image.height,
                         "pivot": [round(pivot[0], 1), round(pivot[1], 1)]}

    for stem, (skill, first) in POSE_SHEETS.items():
        path = generated / (stem + ".png")
        if not path.exists():
            raise KitError("missing %s" % path)
        with Image.open(path) as sheet:
            poses = extract_poses(erase_watermark(sheet, GREY), idle_height)
        for offset, image in enumerate(poses):
            save("%s_%02d" % (skill, first + offset), image, (image.width / 2, image.height))
    for stem, specs in FX.items():
        path = generated / (stem + ".png")
        if not path.exists():
            raise KitError("missing %s" % path)
        with Image.open(path) as sheet:
            clean = erase_watermark(sheet, BLACK)
        for spec in specs:
            for name, (image, pivot) in zip(spec.names, extract_fx(clean, spec)):
                save(name, image, pivot)
    save("dim", Image.new("RGBA", (64, 64), (0, 0, 0, 255)), (32, 32))
    (out / "sprites.json").write_text(json.dumps(
        {"pose_supersample": POSE_SUPERSAMPLE, "sprites": sprites}, indent=1))
    return sprites


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("generated", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--parts", type=Path, default=Path("build/ironman_new/ironman"),
                    help="folder of the hero's part PNGs (to size the poses like his idle pose)")
    args = ap.parse_args(argv)
    for name, info in extract(args.out, args.generated, args.parts).items():
        print("%-10s %4d x %4d  pivot %s" % (name, info["width"], info["height"], info["pivot"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
