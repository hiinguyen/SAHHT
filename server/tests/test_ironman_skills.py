"""The redesigned Iron Man skills keep every section's length and old anchor, add the ultimate's screen
shake, and leave nothing of themselves in the display list (needs the shipped APK files)."""

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from tools import ironman_skill_sheets as sheets, ironman_skills as skills, sam, sam_render

SHIPPED = sam_render.ANIM_DIR / "ironman.swf.sam"
PARTS = sam_render.PARTS_DIR / "ironman"
SECTION_LENGTH = {"gongji2": 64, "gongji3": 31, "gongji4": 65}


def _sprite_names():
    names = ["%s_%02d" % (skill, n) for skill, count in (("s1", 16), ("s2", 8), ("s3", 16)) for n in range(1, count + 1)]
    for specs in sheets.FX.values():
        for spec in specs:
            names.extend(spec.names)
    return names + ["dim"]


def _fake_sprites(folder: Path):
    info = {}
    for index, name in enumerate(_sprite_names()):
        pose = name[:2] in ("s1", "s2", "s3")
        size = (60, 80) if pose else (40, 40)
        Image.new("RGBA", size, (10 * index % 255, 120, 200, 255)).save(folder / (name + ".png"))
        info[name] = {"file": name + ".png", "width": size[0], "height": size[1],
                      "pivot": [size[0] / 2, size[1] if pose else size[1] / 2]}
    (folder / "sprites.json").write_text(json.dumps({"pose_supersample": 1.5, "sprites": info}))


def _anchors(animation, label):
    out, frame, inside = [], 0, False
    for tag in animation.tags:
        if isinstance(tag, sam.Label):
            inside, frame = tag.name == label, 0
        elif inside and isinstance(tag, sam.Show):
            frame += 1
        elif inside and isinstance(tag, sam.Anchor):
            out.append((frame, tag.name))
    return out


@unittest.skipUnless(SHIPPED.exists() and PARTS.exists(), "decompiled APK not available (set SAHHT_DECOMPILED)")
class IronManSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        (root / "sprites").mkdir()
        _fake_sprites(root / "sprites")
        cls.old = sam.load(str(SHIPPED))
        prepared, sprites = skills.add_sprites(cls.old, root / "sprites", PARTS, root / "parts")
        cls.new = skills.build(prepared, sprites, PARTS, 1.5)
        cls.displays = list(sam_render.frame_states(cls.new))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_section_keeps_its_length(self):
        for label, length in SECTION_LENGTH.items():
            first, last = self.new.sections()[label]
            self.assertEqual(last - first + 1, length, label)
            self.assertEqual(list(self.old.sections()[label]), [first, last], label)

    def test_every_old_anchor_stays(self):
        for label in SECTION_LENGTH:
            kept = set(_anchors(self.new, label))
            for anchor in _anchors(self.old, label):
                self.assertIn(anchor, kept, label)

    def test_the_ultimate_shakes_the_screen_through_the_rain(self):
        shocks = sorted({frame for frame, text in _anchors(self.new, "gongji4") if "shock_screen" in text})
        self.assertTrue(set(skills.SHAKE_S3) <= set(shocks))
        self.assertTrue(all(b - a <= 3 for a, b in zip(shocks, shocks[1:])))

    def test_the_damage_ticks_are_where_the_battle_expects_them(self):
        ticks = [frame for frame, text in _anchors(self.new, "gongji4") if '"bao"' in text]
        self.assertEqual(ticks, [frame for frame, text in _anchors(self.old, "gongji4") if '"bao"' in text])

    def test_no_pose_or_effect_outlives_its_section(self):
        for label in SECTION_LENGTH:
            first, last = self.new.sections()[label]
            leftover = [depth for depth in self.displays[last] if depth >= skills.POSE_BASE]
            self.assertEqual(leftover, [], label)

    def test_the_rain_falls_at_45_degrees_and_peaks_on_the_ticks(self):
        self.assertEqual(skills.RAIN_DIRECTION, 45.0)
        heavy = [land for land, _x, _y, big in skills.RAIN if big]
        self.assertEqual([land + 2 for land in heavy], [50, 53, 56])

    def test_the_ultimate_only_flies_up_spreads_the_arms_and_lets_missiles_fall(self):
        used = {number for number, _start in skills.POSES_S3}
        self.assertFalse(used & {9, 10, 11, 12}, "no pointing at the sky, no firing pose")
        self.assertFalse(hasattr(skills, "_launch"), "no missile leaves the hero's body")

    def test_no_pose_comes_back_while_the_hero_hovers(self):
        numbers = [number for number, _start in skills.POSES_S3]
        self.assertEqual(len(numbers), len(set(numbers)), "a repeated pose reads as nodding")

    def test_every_missile_lands_inside_the_section(self):
        self.assertTrue(all(land < SECTION_LENGTH["gongji4"] for land, *_ in skills.RAIN))


class SheetCutTests(unittest.TestCase):
    def test_eight_poses_come_out_in_reading_order(self):
        sheet = Image.new("RGB", (1376, 768), sheets.GREY)
        draw = ImageDraw.Draw(sheet)
        for index in range(8):
            left, top = (index % 4) * 344 + 90, (index // 4) * 384 + 60
            draw.rectangle([left, top, left + 120 + 10 * index, top + 250], fill=(20, 60, 160 + index * 5))
        found = sheets.extract_poses(sheet, 100)
        self.assertEqual(len(found), 8)
        self.assertEqual([image.width for image in found], sorted(image.width for image in found))

    def test_a_sheet_with_fewer_poses_is_refused(self):
        sheet = Image.new("RGB", (1376, 768), sheets.GREY)
        ImageDraw.Draw(sheet).rectangle([100, 100, 200, 300], fill=(20, 60, 160))
        with self.assertRaises(SystemExit):
            sheets.extract_poses(sheet, 100)


if __name__ == "__main__":
    unittest.main()
