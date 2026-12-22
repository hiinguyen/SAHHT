"""tools/skill_tree.py: reading, validating and outlining skill behavior trees."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_a_comment_and_a_string_with_tree_before_the_real_tree_are_skipped(self):
        source = ('-- tree = {1}\n'
                  'local note = "tree = {2}"\n'
                  "local other = 'tree = {3}'\n"
                  'local s = {tree = {"Wait", frames = 1}}\n')
        self.assertEqual(st.extract_tree(source), {1: "Wait", "frames": 1})

    def test_lua_outside_the_tree_is_scanned_not_refused(self):
        source = 'local f = function(a) return a:b(1) end\nlocal skill = {tree = {"Flash"}, call = f}\n'
        self.assertEqual(st.extract_tree(source), {1: "Flash"})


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

    def test_mixed_keys_in_an_offset_are_an_error_not_a_crash(self):
        errors = self.errors('{"Move", to = "target", offset = {1, x = 2}, frames = 4}')
        self.assertIn("tree Move: 'offset' must be {x, y}", errors)

    def test_a_child_that_is_not_a_node_is_an_error_not_a_crash(self):
        errors = self.errors('{"Sequence", "Wait", {"Hit"}}')
        self.assertIn("tree[2]: a node is a table starting with its kind", errors)

    def test_a_non_numeric_frames_or_rhythm_is_an_error_not_a_crash(self):
        errors = self.errors('{"Sequence", {"Wait", frames = "x"}, {"Anim", section = "gongji2", untilEnd = true,'
                             ' rhythm = "x"}}')
        self.assertIn("tree[2] Wait: 'frames' must be a whole number of frames (0 or more)", errors)
        self.assertIn("tree[3] Anim: 'rhythm' must be a number 0 or more", errors)

    def test_frames_must_be_whole_numbers(self):
        errors = self.errors('{"Sequence", {"Wait", frames = 2.5}, {"Hit"}, {"Dim", alpha = 0, frames = 1.0},'
                             ' {"Wait", frames = -1}, {"Wait", frames = 0}}')
        self.assertIn("tree[2] Wait: 'frames' must be a whole number of frames (0 or more)", errors)
        self.assertIn("tree[4] Dim: 'frames' must be a whole number of frames (0 or more)", errors)
        self.assertIn("tree[5] Wait: 'frames' must be a whole number of frames (0 or more)", errors)
        self.assertEqual(len(errors), 3, errors)

    def test_until_end_with_rhythm_zero_never_ends(self):
        self.assertIn("tree Anim: 'rhythm' 0 holds the frame, so 'untilEnd' would never end",
                      self.errors('{"Anim", section = "gongji2", untilEnd = true, rhythm = 0}'))
        self.assertEqual(self.errors('{"Anim", section = "gongji2", untilEnd = true, rhythm = 0.5}'), [])
        self.assertEqual(self.errors('{"Anim", section = "qianjin", frames = 4, rhythm = 0}'), [])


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


class OutlineTests(unittest.TestCase):
    def test_outline_survives_mixed_keys(self):
        tree = tree_of('{"Move", offset = {1, x = 2}, frames = 4}')
        self.assertIn("Move(frames=4, offset={1, 2})", st.outline(tree, SECTIONS))


class CliTests(unittest.TestCase):
    """`check` on a temp client: the animation is patched, the asset files are real."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "decompiled"
        (self.root / "apk/assets/iphonehd/anim").mkdir(parents=True)
        (self.root / "apk/assets/iphonehd/anim/ironman.swf.sam").write_bytes(b"")
        env = mock.patch.dict(os.environ, {"SAHHT_DECOMPILED": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        sections = mock.patch.object(st, "load_sections", return_value=SECTIONS)
        sections.start()
        self.addCleanup(sections.stop)

    def write_skill(self, name, body):
        path = Path(self.tmp.name) / name
        path.write_text("local skill = {\n  tree = %s,\n}\n" % body, encoding="utf-8")
        return path

    def check(self, *paths):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = st.main(["check", *map(str, paths), "--anim", "ironman"])
        return code, out.getvalue()

    def test_a_valid_tree_prints_its_outline_and_returns_zero(self):
        path = self.write_skill("ok.lua", '{"Sequence", {"Wait", frames = 4}, {"Hit", mode = 2}}')
        code, out = self.check(path)
        self.assertEqual(code, 0)
        self.assertIn("(4 frames)", out)
        self.assertIn("     0    Wait(frames=4)", out)
        self.assertNotIn("ERROR", out)

    def test_invalid_trees_print_errors_and_no_outline(self):
        bodies = [
            '{"Sequence", "Wait", {"Hit"}}',
            '{"Wait", frames = "x"}',
            '{"Anim", section = "gongji2", untilEnd = true, rhythm = "x"}',
            '{"Move", to = "target", offset = {1, x = 2}, frames = 4}',
        ]
        for body in bodies:
            with self.subTest(body=body):
                code, out = self.check(self.write_skill("bad.lua", body))
                self.assertEqual(code, 1)
                self.assertIn("ERROR tree", out)
                self.assertNotIn("frames)", out)

    def test_an_unreadable_file_is_reported_and_the_others_are_still_checked(self):
        broken = Path(self.tmp.name) / "broken.lua"
        broken.write_text("local x = 1\n", encoding="utf-8")
        valid = self.write_skill("ok.lua", '{"Wait", frames = 2}')
        code, out = self.check(broken, valid)
        self.assertEqual(code, 1)
        self.assertIn("ERROR %s: no 'tree = {' in the skill file" % broken, out)
        self.assertIn("(2 frames)", out)

    def test_a_missing_animation_is_one_clear_error(self):
        (self.root / "apk/assets/iphonehd/anim/ironman.swf.sam").unlink()
        code, out = self.check(self.write_skill("ok.lua", '{"Wait", frames = 2}'))
        self.assertEqual(code, 1)
        self.assertIn("ERROR no animation file", out)

    def test_an_animation_that_fails_to_load_is_one_clear_error(self):
        with mock.patch.object(st, "load_sections", side_effect=ValueError("bad sam")):
            code, out = self.check(self.write_skill("ok.lua", '{"Wait", frames = 2}'))
        self.assertEqual(code, 1)
        self.assertIn("ERROR cannot read animation", out)
        self.assertIn("bad sam", out)


class FilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.anim_dir = self.root / "apk/assets/iphonehd/anim"
        self.anim_dir.mkdir(parents=True)
        (self.anim_dir / "ironman.swf.sam").write_bytes(b"")

    def test_load_sections_counts_the_frames_of_each_section(self):
        fake = mock.Mock()
        fake.sections.return_value = {"qianjin": [0, 0], "gongji2": [1, 64]}
        with mock.patch.object(st.sam, "load", return_value=fake) as load:
            self.assertEqual(st.load_sections(self.root, "ironman"), {"qianjin": 1, "gongji2": 64})
        self.assertTrue(load.call_args.args[0].endswith("apk/assets/iphonehd/anim/ironman.swf.sam"))

    def test_asset_checker_finds_effect_animations_and_particle_plists(self):
        (self.root / "apk/assets/iphonehd/anim_effects").mkdir()
        (self.root / "apk/assets/iphonehd/anim_effects/shouji_1.swf.sam").write_bytes(b"")
        (self.root / "apk/assets/iphonehd/particle_fly_up.plist").write_bytes(b"")
        exists = st.asset_checker(self.root)
        self.assertTrue(exists("anim", "shouji_1"))
        self.assertTrue(exists("anim", "ironman"))
        self.assertFalse(exists("anim", "missing"))
        self.assertTrue(exists("particle", "particle_fly_up"))
        self.assertFalse(exists("particle", "shouji_1"))


def _default_decompiled(repo=Path(__file__).resolve().parents[2]):
    """`<repo>/decompiled` when it holds the extracted APK, so the plain suite command checks the pilots."""
    root = repo / "decompiled"
    return str(root) if (root / "apk").is_dir() else None


class DefaultDecompiledTests(unittest.TestCase):
    def test_default_is_the_repo_decompiled_folder_only_when_it_has_apk(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.assertIsNone(_default_decompiled(repo))
            (repo / "decompiled").mkdir()
            self.assertIsNone(_default_decompiled(repo))
            (repo / "decompiled/apk").mkdir()
            self.assertEqual(_default_decompiled(repo), str(repo / "decompiled"))


class PilotTests(unittest.TestCase):
    """The pilot skill files validate against the shipped animation, when the client is extracted."""

    def test_ironman_skills(self):
        root = os.environ.get("SAHHT_DECOMPILED") or _default_decompiled()
        if not root:
            self.skipTest("SAHHT_DECOMPILED is not set and <repo>/decompiled has no apk/")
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
