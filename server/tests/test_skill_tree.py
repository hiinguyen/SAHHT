"""tools/skill_tree.py: reading, validating and outlining skill behavior trees."""

import os
import unittest
from pathlib import Path

from tools import skill_tree as st

SECTIONS = {"qianjin": 1, "gongji2": 64, "daiji": 29}


def assets(kind, name):
    return (kind, name) in {("anim", "shouji_1"), ("particle", "particle_fly_up")}


def tree_of(text):
    return st.extract_tree("local skill = {\n  tree = %s,\n  skillCallFunc = function() end,\n}\n" % text)


class ReaderTests(unittest.TestCase):
    def test_positional_and_named_fields(self):
        value, end = st.parse_lua_table('{"Anim", section = "gongji2", frames = 4, rhythm = 0.5}')
        self.assertEqual(value, {1: "Anim", "section": "gongji2", "frames": 4, "rhythm": 0.5})

    def test_nested_tables_negative_numbers_booleans_and_comments(self):
        value, _ = st.parse_lua_table('{"Move", -- step in\n offset = {-350, 0}, untilEnd = true}')
        self.assertEqual(value, {1: "Move", "offset": {1: -350, 2: 0}, "untilEnd": True})

    def test_extract_tree_ignores_the_rest_of_the_file(self):
        tree = tree_of('{"Sequence", {"Wait", frames = 2}}')
        self.assertEqual(tree, {1: "Sequence", 2: {1: "Wait", "frames": 2}})

    def test_code_inside_a_tree_is_refused(self):
        with self.assertRaises(ValueError):
            st.parse_lua_table('{"Wait", frames = f()}')

    def test_a_file_without_a_tree_is_refused(self):
        with self.assertRaises(ValueError):
            st.extract_tree("local skill = {}\nreturn skill\n")


class ValidateTests(unittest.TestCase):
    def errors(self, text):
        return st.validate(tree_of(text), SECTIONS, assets)

    def test_a_valid_tree_has_no_errors(self):
        self.assertEqual(self.errors(
            '{"Sequence", {"Anim", section = "qianjin", rhythm = 0, frames = 4},'
            ' {"Move", to = "target", offset = {-350, 0}, frames = 4},'
            ' {"Parallel", {"Anim", section = "gongji2", untilEnd = true},'
            '  {"Sequence", {"Wait", frames = 32}, {"Hit", mode = 2}, {"Shake", strength = 12, frames = 4}}},'
            ' {"Effect", anim = "shouji_1", at = "target", frames = 10},'
            ' {"Particle", file = "particle_fly_up", at = "self", frames = 20},'
            ' {"Dim", alpha = 150, frames = 6}, {"Camera", zoom = 1.15, focus = "self", frames = 6},'
            ' {"Flash"}}'), [])

    def test_unknown_kind_and_parameter(self):
        errors = self.errors('{"Sequence", {"Jump"}, {"Wait", frames = 2, speed = 3}}')
        self.assertIn("tree[2]: unknown node kind 'Jump'", errors)
        self.assertIn("tree[3] Wait: unknown parameter 'speed'", errors)

    def test_missing_required_and_wrong_types(self):
        errors = self.errors('{"Sequence", {"Wait"}, {"Anim", section = 3, frames = 2}, {"Dim", alpha = 300}}')
        self.assertIn("tree[2] Wait: 'frames' is required", errors)
        self.assertIn("tree[3] Anim: 'section' must be a string", errors)
        self.assertIn("tree[4] Dim: 'alpha' must be an integer 0-255", errors)

    def test_anim_needs_exactly_one_of_frames_and_until_end(self):
        self.assertIn("tree Anim: give exactly one of 'frames' and 'untilEnd'",
                      self.errors('{"Anim", section = "gongji2"}'))

    def test_unknown_section_and_assets(self):
        errors = self.errors('{"Sequence", {"Anim", section = "gongji9", frames = 2},'
                             ' {"Effect", anim = "nope", frames = 2}, {"Particle", file = "nope", frames = 2}}')
        self.assertIn("tree[2] Anim: no section 'gongji9' in the animation", errors)
        self.assertIn("tree[3] Effect: no effect animation 'nope'", errors)
        self.assertIn("tree[4] Particle: no particle file 'nope.plist'", errors)

    def test_enum_values(self):
        errors = self.errors('{"Sequence", {"Move", to = "moon", frames = 1}, {"Hit", mode = 7}}')
        self.assertIn("tree[2] Move: 'to' must be one of home, screen, self, target", errors)
        self.assertIn("tree[3] Hit: 'mode' must be one of 0, 1, 2", errors)

    def test_shares_cover_every_hit_or_none(self):
        self.assertIn("tree: give 'share' to every Hit or to none",
                      self.errors('{"Sequence", {"Hit", share = 2}, {"Hit"}}'))

    def test_too_long(self):
        self.assertIn("tree: 440 frames, the limit is 432",
                      self.errors('{"Sequence", {"Wait", frames = 400}, {"Wait", frames = 40}}'))

    def test_children_only_in_sequence_and_parallel(self):
        self.assertIn("tree Wait: only Sequence and Parallel have children",
                      self.errors('{"Wait", frames = 1, {"Hit"}}'))


class LengthTests(unittest.TestCase):
    def test_sequence_adds_parallel_takes_the_longest_and_until_end_uses_the_section(self):
        tree = tree_of('{"Sequence", {"Wait", frames = 4}, {"Parallel",'
                       ' {"Anim", section = "gongji2", untilEnd = true, rhythm = 0.5}, {"Wait", frames = 10}},'
                       ' {"Hit"}}')
        self.assertEqual(st.length(tree, SECTIONS), 4 + 32)

    def test_outline_lists_start_frames(self):
        tree = tree_of('{"Sequence", {"Wait", frames = 4}, {"Hit", mode = 2}}')
        self.assertEqual(st.outline(tree, SECTIONS),
                         "     0  Sequence\n"
                         "     0    Wait(frames=4)\n"
                         "     4    Hit(mode=2)")


class PilotTests(unittest.TestCase):
    """The pilot skill files validate against the shipped animation, when the client is extracted."""

    def test_ironman_skills(self):
        root = os.environ.get("SAHHT_DECOMPILED")
        if not root:
            self.skipTest("SAHHT_DECOMPILED is not set")
        files = sorted(Path(__file__).resolve().parent.parent.glob(
            "tools/client_lua/skill_effect/ironman/ironman_s*.lua"))
        if not files:
            self.skipTest("pilot files not written yet")
        sections = st.load_sections(Path(root).expanduser(), "ironman")
        exists = st.asset_checker(Path(root).expanduser())
        for path in files:
            with self.subTest(path=path.name):
                tree = st.extract_tree(path.read_text(encoding="utf-8"))
                self.assertEqual(st.validate(tree, sections, exists), [])
