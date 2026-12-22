# Skill Behavior Tree Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A hero skill file can hold a `tree` of timed nodes that the client runs during battle; Iron Man's three active skills are the pilot.

**Architecture:** A pure Lua runner (`skill_tree.lua`) walks the tree and talks to the game only through an engine table; `skill_tree_engine.lua` implements that table with the cocos2d-x calls the battle scene already uses.
A Python validator (`tools/skill_tree.py`) checks trees and prints an outline before packing; `tools/patch_assets.py` gains `--lua` to encrypt and add Lua files to the APK.

**Tech Stack:** Lua 5.1 (client), Python 3 standard library (tools, tests), `lua5.1` on the host for runner tests.

**Spec:** `docs/superpowers/specs/2026-12-21-skill-behavior-tree-design.md` (see "Revisions during planning" there).

## Global Constraints

- Python tools use the standard library only; run the suite with `cd server && python3 -I -m unittest discover -s tests -t .`.
- Client Lua must be Lua 5.1: no `goto`, no `//`, no `table.unpack` (use `unpack`).
- Client Lua sources we write live in `server/tools/client_lua/` (existing convention, `status_bar.lua`); the APK path of `tools/client_lua/skill_effect/x.lua` is `assets/lua/skill_effect/x.lua`.
- `game_battle_skill.lua` and `game_battle_scene.lua` are not modified.
- Time unit in trees is the frame (1/24 s at rhythm 1); every delay goes through `performWithDelay`/`getActionPerformTime` so `public_config.action_rythm` applies.
- Safety limit: the runner force-finishes a skill after 480 frames; the validator rejects trees longer than 432 frames.
- One commit per task, message `<type>: <description>`; never push.
- Markdown prose: one sentence per line; never use the em dash.

## File structure

| File | Responsibility |
|---|---|
| `server/tools/patch_assets.py` (modify) | `--lua ENTRY=FILE`: encrypt and replace or add `assets/lua/*` entries |
| `server/tools/skill_tree.py` (create) | Lua table reader, tree validator, length and outline, CLI `check` |
| `server/tools/client_lua/skill_effect/skill_tree.lua` (create) | runner core: node semantics, hits, finish, cleanup; no engine globals |
| `server/tools/client_lua/skill_effect/skill_tree_engine.lua` (create) | engine table over cocos2d-x and the battle scene |
| `server/tools/client_lua/skill_effect/ironman/ironman_s1.lua`, `ironman_s2.lua`, `ironman_s3.lua` (create) | pilot trees |
| `server/tests/test_patch_assets.py` (modify) | `--lua` tests |
| `server/tests/test_skill_tree.py` (create) | validator tests, pilot files validate |
| `server/tests/lua/test_skill_tree.lua` (create) | runner tests with a fake engine in virtual time |
| `server/tests/test_skill_tree_lua.py` (create) | runs the Lua tests under `lua5.1`, compiles every client Lua file |

## Engine interface (shared by Tasks 3 and 4)

`engine` is a table of functions; the runner calls only these:

| Function | Meaning |
|---|---|
| `delay(frames, cb)` | call `cb` after `frames` game frames |
| `playSection(name, rhythm)` | play a section on the attacker |
| `onSectionEnd(cb)` | call `cb` once when the attacker's current section ends |
| `onAnchor(cb)` | `cb(strValue)` for every `.sam` anchor of the attacker |
| `playAnchor(strValue)` | let the scene handle a non-damage anchor (used for `wav`) |
| `moveTo(to, ox, oy, frames, jump, done)` | move the attacker; `to` in `self`, `home`, `target`, `screen` |
| `hit(amounts, mode, isLast)` | one damage tick: `amounts[k]` for target k; `isLast` carries heals |
| `effect(anim, at, ox, oy, layer, rhythm)` | spawn looping effect nodes; returns a handle |
| `particle(file, at, ox, oy, layer)` | spawn a particle system; returns a handle |
| `remove(handle)` | remove an effect or particle handle; idempotent |
| `shake(strength, frames, times)` / `resetShake()` | screen shake and its undo |
| `flash()` / `resetFlash()` | white flash and its undo |
| `dim(alpha, frames, done)` / `resetDim()` | battlefield dim and its undo |
| `camera(zoom, focus, frames, done)` / `resetCamera()` | zoom on a point and its undo |
| `watchSkip(cb)` / `unwatch()` | call `cb` once if the player presses Skip |
| `skillOver()` | hand control back to the battle (`bs:skillOver()`) |
| `hurtValues()` | the per-target hurt list of this frame |
| `log(msg)` | debug log |

Node timing: `Wait`, `Anim`, `Move`, `Dim`, `Camera` take their frames; `Hit`, `Flash`, `Effect`, `Particle`, `Shake` are instant (their visuals run on, the tree goes on at once).

---

### Task 1: Encrypt and add Lua files with `patch_assets --lua`

**Files:**
- Modify: `server/tools/patch_assets.py`
- Test: `server/tests/test_patch_assets.py`

**Interfaces:**
- Consumes: `patch_apk.encrypt(data, key)`, `patch_apk.decrypt(blob, key)`, `patch_apk.LUA_KEY`, `patch_apk.SIGNATURE`.
- Produces: `replace_entries(src, dst, replacements, additions=None)`; `parse_lua_pairs(pairs) -> Dict[str, bytes]` (encrypted); CLI `--lua ENTRY=FILE` (repeatable), entries must be `assets/lua/*.lua`.

- [ ] **Step 1: Write the failing tests** (append to `server/tests/test_patch_assets.py`)

```python
from tools import patch_apk


class LuaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src, self.dst = self.root / "in.apk", self.root / "out.apk"
        _apk(self.src)
        self.lua = self.root / "x.lua"
        self.lua.write_text("return 1\n", encoding="utf-8")

    def test_lua_pairs_are_encrypted_with_the_client_key(self):
        pairs = patch_assets.parse_lua_pairs(["assets/lua/x.lua=%s" % self.lua])
        blob = pairs["assets/lua/x.lua"]
        self.assertTrue(blob.startswith(patch_apk.SIGNATURE))
        self.assertEqual(patch_apk.decrypt(blob, patch_apk.LUA_KEY), b"return 1\n")

    def test_lua_pairs_must_target_assets_lua(self):
        with self.assertRaises(ValueError):
            patch_assets.parse_lua_pairs(["assets/x.lua=%s" % self.lua])

    def test_additions_are_appended_and_the_rest_is_unchanged(self):
        patch_assets.replace_entries(self.src, self.dst, {}, {"assets/lua/new.lua": b"new"})
        with zipfile.ZipFile(self.src) as old, zipfile.ZipFile(self.dst) as new:
            self.assertEqual(new.read("assets/lua/new.lua"), b"new")
            self.assertEqual(new.read("assets/keep.bin"), old.read("assets/keep.bin"))

    def test_an_addition_that_already_exists_is_refused(self):
        with self.assertRaises(ValueError):
            patch_assets.replace_entries(self.src, self.dst, {}, {"assets/a.sam": b"x"})

    def test_replacements_outside_the_apk_are_still_refused(self):
        with self.assertRaises(ValueError):
            patch_assets.replace_entries(self.src, self.dst, {"assets/missing.sam": b"x"})
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_patch_assets.py"`
Expected: FAIL, `AttributeError: module 'tools.patch_assets' has no attribute 'parse_lua_pairs'` and a `TypeError` for the extra argument.

- [ ] **Step 3: Implement**

In `server/tools/patch_assets.py`, replace `replace_entries`, add `LUA_PREFIX` and `parse_lua_pairs`, and replace `main`:

```python
LUA_PREFIX = "assets/lua/"


def replace_entries(src: Path, dst: Path, replacements: Dict[str, bytes],
                    additions: Dict[str, bytes] = None) -> None:
    """Copy `src` to `dst` (unsigned) with the named entries replaced and `additions` appended.

    A replacement must name an existing entry; an addition must not.
    """
    additions = additions or {}
    src, dst = Path(src).resolve(), Path(dst).resolve()
    if src == dst:
        raise ValueError("output must differ from the input APK")
    with zipfile.ZipFile(src) as zin:
        names = set(zin.namelist())
        missing = sorted(set(replacements) - names)
        if missing:
            raise ValueError("not in the APK: " + ", ".join(missing))
        present = sorted(set(additions) & names)
        if present:
            raise ValueError("already in the APK, replace it instead: " + ", ".join(present))
        with zipfile.ZipFile(dst, "w") as zout:
            for info in zin.infolist():
                if patch_apk.SIGNATURE_FILE_RE.match(info.filename):
                    continue
                data = replacements.get(info.filename)
                if data is None:
                    data = zin.read(info)
                out = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                out.compress_type = info.compress_type
                out.external_attr = info.external_attr
                zout.writestr(out, data)
            for name in sorted(additions):
                out = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                out.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(out, additions[name])


def parse_lua_pairs(pairs) -> Dict[str, bytes]:
    """ENTRY=FILE pairs of Lua sources, encrypted the way the client loads them."""
    out = {}
    for entry, data in parse_replacements(pairs).items():
        if not entry.startswith(LUA_PREFIX) or not entry.endswith(".lua"):
            raise ValueError("a --lua entry must be %s*.lua, got %r" % (LUA_PREFIX, entry))
        out[entry] = patch_apk.encrypt(data, patch_apk.LUA_KEY)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apk", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--lua", action="append", default=[], metavar="ENTRY=FILE",
                    help="Lua source to encrypt; replaces the entry or adds it when new")
    ap.add_argument("replace", nargs="*", metavar="ENTRY=FILE")
    args = ap.parse_args(argv)
    replacements = parse_replacements(args.replace)
    lua = parse_lua_pairs(args.lua)
    with zipfile.ZipFile(args.apk) as z:
        names = set(z.namelist())
    replacements.update({k: v for k, v in lua.items() if k in names})
    additions = {k: v for k, v in lua.items() if k not in names}
    if not replacements and not additions:
        ap.error("nothing to patch")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        unsigned = Path(tmp) / "unsigned.apk"
        replace_entries(args.apk, unsigned, replacements, additions)
        patch_apk.align_and_sign(unsigned, args.out)
    print("wrote %s (%d replaced, %d added)" % (args.out, len(replacements), len(additions)),
          file=sys.stderr)
    return 0
```

In the module docstring, after the usage block, add:

```
`--lua assets/lua/skill_effect/skill_tree.lua=tools/client_lua/skill_effect/skill_tree.lua`
encrypts a Lua source with the client key; it replaces the entry, or adds it when the APK has none.
```

and change "An entry that is not in the APK is refused: this tool replaces, it does not add." to "A plain ENTRY=FILE that is not in the APK is refused; only `--lua` may add entries."

- [ ] **Step 4: Run the tests**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_patch_assets.py"`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server/tools/patch_assets.py server/tests/test_patch_assets.py
git commit -m "feat: patch_assets encrypts and adds client Lua files with --lua"
```

---

### Task 2: Tree validator and outline (`tools/skill_tree.py`)

**Files:**
- Create: `server/tools/skill_tree.py`
- Test: `server/tests/test_skill_tree.py`

**Interfaces:**
- Consumes: `tools.sam.load(path).sections()` (section name -> `[first, last]`, 0-based inclusive).
- Produces:
  - `parse_lua_table(text: str, start: int = 0) -> (value, end_index)`: reads one Lua table constructor of literals; tables become `dict` with int keys for positional items.
  - `extract_tree(source: str) -> dict`: the table after `tree =` in a skill file.
  - `validate(tree, sections: Dict[str, int], asset_exists: Callable[[str, str], bool]) -> List[str]`: error messages, empty when valid; `sections` maps a section name to its frame count; `asset_exists(kind, name)` with kind `"anim"` or `"particle"`.
  - `length(tree, sections) -> float`: frames of the longest path.
  - `outline(tree, sections) -> str`.
  - `load_sections(decompiled: Path, anim: str) -> Dict[str, int]`, `asset_checker(decompiled: Path)`.
  - CLI: `python3 -m tools.skill_tree check FILE... --anim NAME` (reads `$SAHHT_DECOMPILED/apk/assets/iphonehd/anim/<NAME>.swf.sam`).

- [ ] **Step 1: Write the failing tests** (`server/tests/test_skill_tree.py`)

```python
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
```

- [ ] **Step 2: Run and see them fail**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_skill_tree.py"`
Expected: FAIL with `ImportError: cannot import name 'skill_tree'`.

- [ ] **Step 3: Implement `server/tools/skill_tree.py`**

```python
"""Skill behavior trees: read the `tree` of a client skill file, validate it, print an outline.

    SAHHT_DECOMPILED=~/Documents/SAHHT/decompiled \\
        python3 -m tools.skill_tree check tools/client_lua/skill_effect/ironman/ironman_s*.lua --anim ironman

A tree is a Lua table `{kind, child..., key = value}`; the runner is
`tools/client_lua/skill_effect/skill_tree.lua` and the design is
`docs/superpowers/specs/2026-12-21-skill-behavior-tree-design.md`.
Times are game frames (1/24 s at rhythm 1).
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Callable, Dict, List

from tools import sam

MAX_FRAMES = 432
POINTS = ("self", "target", "center")
LAYERS = ("up", "battle", "down")

# kind -> {param: spec}; spec is a type name or a tuple of allowed values; a trailing "!" marks required.
KINDS = {
    "Sequence": {},
    "Parallel": {},
    "Wait": {"frames": "frames!"},
    "Anim": {"section": "str!", "frames": "frames", "untilEnd": "bool", "rhythm": "rate"},
    "Move": {"to": ("home", "screen", "self", "target"), "offset": "xy", "frames": "frames", "jump": "num"},
    "Effect": {"anim": "str!", "at": POINTS, "offset": "xy", "layer": LAYERS, "rhythm": "pos",
               "frames": "frames!"},
    "Particle": {"file": "str!", "at": POINTS, "offset": "xy", "layer": LAYERS, "frames": "frames!"},
    "Hit": {"mode": (0, 1, 2), "share": "pos"},
    "Flash": {},
    "Shake": {"strength": "pos", "frames": "frames", "times": "count"},
    "Dim": {"alpha": "alpha!", "frames": "frames"},
    "Camera": {"zoom": "pos!", "focus": POINTS, "frames": "frames"},
}
PARENTS = ("Sequence", "Parallel")
DURATION_KINDS = ("Wait", "Move", "Dim", "Camera")

# ---- reading ---------------------------------------------------------------

_TOKEN = re.compile(r"""
    (?P<space>\s+|--\[\[.*?\]\](?:--)?|--[^\n]*)
  | (?P<string>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
  | (?P<number>-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<punct>[{}=,;])
""", re.VERBOSE | re.DOTALL)


def _tokens(text, start):
    pos = start
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise ValueError("unexpected %r at offset %d" % (text[pos:pos + 10], pos))
        pos = m.end()
        if m.lastgroup != "space":
            yield m.lastgroup, m.group(), pos
    raise ValueError("unexpected end of text")


def _string_value(raw):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), raw[1:-1])


def parse_lua_table(text: str, start: int = 0):
    """Read the table constructor starting at `text[start]` (after spaces). Literals only."""
    tokens = _tokens(text, start)

    def value(tok):
        kind, raw, end = tok
        if kind == "punct" and raw == "{":
            return table()
        if kind == "string":
            return _string_value(raw), end
        if kind == "number":
            number = float(raw)
            plain = "." not in raw and "e" not in raw.lower()
            return (int(number) if plain else number), end
        if kind == "name" and raw in ("true", "false"):
            return raw == "true", end
        raise ValueError("only literals and tables are allowed, got %r" % raw)

    def table():
        out, index = {}, 1
        while True:
            tok = next(tokens)
            if tok[0] == "punct" and tok[1] == "}":
                return out, tok[2]
            if tok[0] == "name" and tok[1] not in ("true", "false"):
                eq = next(tokens)
                if eq[1] != "=":
                    raise ValueError("expected '=' after %r" % tok[1])
                out[tok[1]], _ = value(next(tokens))
            else:
                out[index], _ = value(tok)
                index += 1
            sep = next(tokens)
            if sep[0] == "punct" and sep[1] == "}":
                return out, sep[2]
            if sep[1] not in (",", ";"):
                raise ValueError("expected ',' or '}', got %r" % sep[1])

    first = next(tokens)
    if first[1] != "{":
        raise ValueError("expected '{'")
    return table()


def extract_tree(source: str) -> dict:
    m = re.search(r"\btree\s*=\s*\{", source)
    if not m:
        raise ValueError("no 'tree = {' in the skill file")
    tree, _ = parse_lua_table(source, m.end() - 1)
    return tree


# ---- checking --------------------------------------------------------------

def _children(node):
    count = sum(1 for k in node if isinstance(k, int))
    return [node[i] for i in range(2, count + 1)]


def _params(node):
    return {k: v for k, v in node.items() if not isinstance(k, int)}


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check_value(spec, value):
    """None when `value` fits `spec`, else the message tail."""
    if isinstance(spec, tuple):
        if value in spec and not isinstance(value, bool):
            return None
        return "must be one of " + ", ".join(str(v) for v in spec)
    checks = {
        "str": (isinstance(value, str), "must be a string"),
        "bool": (isinstance(value, bool), "must be true or false"),
        "num": (_is_num(value), "must be a number"),
        "pos": (_is_num(value) and value > 0, "must be a positive number"),
        "rate": (_is_num(value) and value >= 0, "must be a number 0 or more"),
        "frames": (_is_num(value) and value >= 0, "must be a number of frames (0 or more)"),
        "count": (_is_int(value) and value >= 1, "must be a whole number 1 or more"),
        "alpha": (_is_int(value) and 0 <= value <= 255, "must be an integer 0-255"),
        "xy": (isinstance(value, dict) and sorted(value) == [1, 2] and all(_is_num(v) for v in value.values()),
               "must be {x, y}"),
    }
    ok, message = checks[spec]
    return None if ok else message


def _walk(node, path, sections, asset_exists, errors, hits):
    if not isinstance(node, dict) or not isinstance(node.get(1), str):
        errors.append("%s: a node is a table starting with its kind" % path)
        return
    kind = node[1]
    if kind not in KINDS:
        errors.append("%s: unknown node kind %r" % (path, kind))
        return
    where = "%s %s" % (path, kind)
    params, children = _params(node), _children(node)
    if children and kind not in PARENTS:
        errors.append("%s: only Sequence and Parallel have children" % where)
    for name, value in params.items():
        spec = KINDS[kind].get(name)
        if spec is None:
            errors.append("%s: unknown parameter %r" % (where, name))
            continue
        message = _check_value(spec.rstrip("!") if isinstance(spec, str) else spec, value)
        if message:
            errors.append("%s: %r %s" % (where, name, message))
    for name, spec in KINDS[kind].items():
        if isinstance(spec, str) and spec.endswith("!") and name not in params:
            errors.append("%s: %r is required" % (where, name))
    if kind == "Anim":
        if ("frames" in params) == bool(params.get("untilEnd")):
            errors.append("%s: give exactly one of 'frames' and 'untilEnd'" % where)
        if isinstance(params.get("section"), str) and params["section"] not in sections:
            errors.append("%s: no section %r in the animation" % (where, params["section"]))
    if kind == "Effect" and isinstance(params.get("anim"), str) and not asset_exists("anim", params["anim"]):
        errors.append("%s: no effect animation %r" % (where, params["anim"]))
    if kind == "Particle" and isinstance(params.get("file"), str) and not asset_exists("particle", params["file"]):
        errors.append("%s: no particle file %r" % (where, params["file"] + ".plist"))
    if kind == "Hit":
        hits.append("share" in params)
    for i, child in enumerate(children, start=2):
        _walk(child, "%s[%d]" % (path, i), sections, asset_exists, errors, hits)


def validate(tree, sections: Dict[str, int], asset_exists: Callable[[str, str], bool]) -> List[str]:
    errors, hits = [], []
    _walk(tree, "tree", sections, asset_exists, errors, hits)
    if any(hits) and not all(hits):
        errors.append("tree: give 'share' to every Hit or to none")
    if not errors:
        frames = length(tree, sections)
        if frames > MAX_FRAMES:
            errors.append("tree: %g frames, the limit is %d" % (frames, MAX_FRAMES))
    return errors


def _duration(node, sections):
    kind, params = node[1], _params(node)
    if kind == "Sequence":
        return sum(_duration(c, sections) for c in _children(node))
    if kind == "Parallel":
        return max([_duration(c, sections) for c in _children(node)] or [0])
    if kind == "Anim":
        if params.get("untilEnd"):
            return sections.get(params["section"], 0) * params.get("rhythm", 1)
        return params.get("frames", 0)
    if kind in DURATION_KINDS:
        return params.get("frames", 0)
    return 0


def length(tree, sections: Dict[str, int]) -> float:
    return _duration(tree, sections)


def _show(value):
    if isinstance(value, dict):
        return "{%s}" % ", ".join(_show(value[k]) for k in sorted(value))
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def outline(tree, sections: Dict[str, int]) -> str:
    lines = []

    def label(node):
        params = _params(node)
        if not params:
            return node[1]
        return "%s(%s)" % (node[1], ", ".join("%s=%s" % (k, _show(v)) for k, v in sorted(params.items())))

    def visit(node, start, depth):
        lines.append("%6g  %s%s" % (start, "  " * depth, label(node)))
        t = start
        for child in _children(node):
            visit(child, t, depth + 1)
            if node[1] == "Sequence":
                t += _duration(child, sections)

    visit(tree, 0, 0)
    return "\n".join(lines)


# ---- the extracted client --------------------------------------------------

def load_sections(decompiled: Path, anim: str) -> Dict[str, int]:
    path = decompiled / "apk/assets/iphonehd/anim" / (anim + ".swf.sam")
    return {name: last - first + 1 for name, (first, last) in sam.load(str(path)).sections().items()}


def asset_checker(decompiled: Path) -> Callable[[str, str], bool]:
    root = decompiled / "apk/assets/iphonehd"

    def exists(kind, name):
        if kind == "anim":
            return any((root / d / (name + ".swf.sam")).is_file() for d in ("anim_effects", "anim"))
        return (root / (name + ".plist")).is_file()

    return exists


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check", help="validate skill files and print their outline")
    check.add_argument("files", nargs="+", type=Path)
    check.add_argument("--anim", required=True, help="hero animation, e.g. ironman")
    args = ap.parse_args(argv)
    root = os.environ.get("SAHHT_DECOMPILED")
    if not root:
        ap.error("set SAHHT_DECOMPILED to the extracted client")
    root = Path(root).expanduser()
    sections, exists = load_sections(root, args.anim), asset_checker(root)
    failed = False
    for path in args.files:
        tree = extract_tree(path.read_text(encoding="utf-8"))
        errors = validate(tree, sections, exists)
        print("# %s  (%g frames)" % (path, length(tree, sections)))
        print(outline(tree, sections))
        for error in errors:
            print("ERROR " + error)
        failed = failed or bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_skill_tree.py"`
Expected: all pass; `PilotTests` is skipped ("pilot files not written yet" or "SAHHT_DECOMPILED is not set").
If an expected message differs from the code, fix the code to produce the message in the test.

- [ ] **Step 5: Commit**

```bash
git add server/tools/skill_tree.py server/tests/test_skill_tree.py
git commit -m "feat: validate and outline skill behavior trees"
```

---

### Task 3: Runner core (`skill_tree.lua`) with Lua tests

**Files:**
- Create: `server/tools/client_lua/skill_effect/skill_tree.lua`
- Create: `server/tests/lua/test_skill_tree.lua`
- Create: `server/tests/test_skill_tree_lua.py`

**Interfaces:**
- Consumes: the engine interface table above (injected).
- Produces (Lua module `skill_effect.skill_tree`):
  - `M.run(skill, bs, scene, engine)` -> `ctx`; when `engine` is nil it uses `require("skill_effect.skill_tree_engine").new(scene, bs)`.
  - `M.MAX_FRAMES = 480`, `M.DEFAULT_HIT_MODE = 2`.
  - Sets `bs.m_anchor_num` (hit count) and `bs.m_anchor_index` (hits fired).

- [ ] **Step 1: Write the Python wrapper test** (`server/tests/test_skill_tree_lua.py`)

```python
"""Runs the Lua tests of the skill tree runner under lua5.1 (the client's Lua version)."""

import os
import shutil
import subprocess
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
LUA = shutil.which("lua5.1")


def _lua_string(text):
    return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')


@unittest.skipIf(LUA is None, "lua5.1 is not installed")
class LuaRunnerTests(unittest.TestCase):
    def test_runner(self):
        env = dict(os.environ, LUA_PATH="%s/tools/client_lua/?.lua;%s/tests/lua/?.lua;;" % (SERVER, SERVER))
        result = subprocess.run([LUA, str(SERVER / "tests/lua/test_skill_tree.lua")], cwd=SERVER, env=env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok", result.stdout)

    def test_every_client_lua_file_compiles(self):
        for path in sorted((SERVER / "tools/client_lua").rglob("*.lua")):
            with self.subTest(path=path.name):
                code = "assert(loadfile(%s))" % _lua_string(str(path))
                result = subprocess.run([LUA, "-e", code], capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
```

- [ ] **Step 2: Write the Lua tests** (`server/tests/lua/test_skill_tree.lua`)

```lua
-- Tests of skill_effect.skill_tree with a fake engine running in virtual frames.
local tree_runner = require("skill_effect.skill_tree")

local failures = 0
local function check(cond, message)
  if not cond then
    failures = failures + 1
    print("FAIL " .. message)
  end
end

local function fakeEngine(opts)
  opts = opts or {}
  local e = {now = 0, queue = {}, seq = 0, calls = {}, hits = {}, over = 0, removed = {}, undone = {}}
  local sections = opts.sections or {gongji2 = 64, qianjin = 1}
  local function record(...) e.calls[#e.calls + 1] = table.concat({...}, " ") end
  function e.delay(frames, cb)
    e.seq = e.seq + 1
    e.queue[#e.queue + 1] = {t = e.now + frames, seq = e.seq, cb = cb}
  end
  function e.runAll(limit)
    limit = limit or 100000
    while #e.queue > 0 do
      table.sort(e.queue, function(a, b) if a.t == b.t then return a.seq < b.seq end return a.t < b.t end)
      local item = e.queue[1]
      if item.t > limit then return end
      table.remove(e.queue, 1)
      e.now = item.t
      item.cb()
    end
  end
  local endCb
  function e.playSection(name, rhythm)
    record("anim", name, e.now)
    local token = {}
    e.sectionToken = token
    e.delay((sections[name] or 1) * (rhythm or 1), function()
      if e.sectionToken == token and endCb then local f = endCb; endCb = nil; f() end
    end)
  end
  function e.onSectionEnd(cb) endCb = cb end
  function e.onAnchor(cb) e.anchorCb = cb end
  function e.playAnchor(s) record("anchor", s) end
  function e.moveTo(to, ox, oy, frames, jump, done) record("move", to, ox, oy, e.now); e.delay(frames, done) end
  function e.hit(amounts, mode, isLast)
    e.hits[#e.hits + 1] = {amounts = amounts, mode = mode, last = isLast, t = e.now}
  end
  local handles = 0
  function e.effect(anim, at) handles = handles + 1; record("effect", anim, at, e.now); return "fx" .. handles end
  function e.particle(file, at) handles = handles + 1; record("particle", file, e.now); return "p" .. handles end
  function e.remove(h) e.removed[h] = (e.removed[h] or 0) + 1 end
  function e.shake(s) record("shake", s, e.now) end
  function e.resetShake() e.undone.shake = (e.undone.shake or 0) + 1 end
  function e.flash() record("flash", e.now) end
  function e.resetFlash() e.undone.flash = (e.undone.flash or 0) + 1 end
  function e.dim(alpha, frames, done) record("dim", alpha, e.now); e.delay(frames, done) end
  function e.resetDim() e.undone.dim = (e.undone.dim or 0) + 1 end
  function e.camera(zoom, focus, frames, done) record("camera", zoom, focus, e.now); e.delay(frames, done) end
  function e.resetCamera() e.undone.camera = (e.undone.camera or 0) + 1 end
  function e.watchSkip(cb) e.skipCb = cb end
  function e.unwatch() e.unwatched = (e.unwatched or 0) + 1 end
  function e.skillOver() e.over = e.over + 1; record("over", e.now) end
  function e.hurtValues() return opts.hurt or {100, 50} end
  function e.log(m) record("log", m) end
  return e
end

local function run(tree, opts)
  local e = fakeEngine(opts)
  local bs = {}
  local ctx = tree_runner.run({tree = tree}, bs, {}, e)
  return e, ctx, bs
end

-- Sequence order and timing
do
  local e = run({"Sequence", {"Anim", section = "qianjin", frames = 4},
    {"Move", to = "target", offset = {-350, 0}, frames = 4},
    {"Anim", section = "gongji2", untilEnd = true}})
  e.runAll()
  check(e.calls[1] == "anim qianjin 0", "first anim at 0: " .. tostring(e.calls[1]))
  check(e.calls[2] == "move target -350 0 4", "move at 4: " .. tostring(e.calls[2]))
  check(e.calls[3] == "anim gongji2 8", "gongji2 at 8: " .. tostring(e.calls[3]))
  check(e.over == 1, "skillOver once after the sequence")
  check(e.calls[#e.calls] == "over 72", "over after gongji2 ends: " .. tostring(e.calls[#e.calls]))
end

-- Parallel waits for the longest child
do
  local e = run({"Parallel", {"Wait", frames = 10}, {"Wait", frames = 3}})
  e.runAll()
  check(e.calls[#e.calls] == "over 10", "parallel ends with its longest child")
end

-- Hits split damage evenly, the last one carries the remainder and heals
do
  local e, ctx, bs = run({"Sequence", {"Hit", mode = 1}, {"Wait", frames = 2}, {"Hit"}, {"Hit"}},
    {hurt = {100, 50}})
  check(bs.m_anchor_num == 3, "anchor num is the hit count")
  e.runAll()
  check(#e.hits == 3, "three hits")
  check(e.hits[1].amounts[1] == 33 and e.hits[2].amounts[1] == 33 and e.hits[3].amounts[1] == 34, "split of 100")
  check(e.hits[1].amounts[2] == 16 and e.hits[3].amounts[2] == 18, "split of 50")
  check(e.hits[1].mode == 1 and e.hits[2].mode == 2, "mode given, default 2")
  check(not e.hits[1].last and e.hits[3].last, "only the last hit is last")
  check(bs.m_anchor_index == 3, "anchor index counts fired hits")
end

-- Shares weight the split
do
  local e = run({"Sequence", {"Hit", share = 1}, {"Hit", share = 3}}, {hurt = {100}})
  e.runAll()
  check(e.hits[1].amounts[1] == 25 and e.hits[2].amounts[1] == 75, "shares 1:3")
end

-- No hit: m_anchor_num stays 0 so skillOver applies the damage
do
  local e, ctx, bs = run({"Wait", frames = 2})
  e.runAll()
  check(bs.m_anchor_num == 0 and #e.hits == 0 and e.over == 1, "no hits, one skillOver")
end

-- Instant nodes do not wait; effects and particles are removed after their frames and at finish
do
  local e = run({"Sequence", {"Effect", anim = "shouji_1", at = "target", frames = 30},
    {"Particle", file = "particle_fly_up", frames = 5}, {"Shake", strength = 10, frames = 4},
    {"Flash"}, {"Wait", frames = 10}})
  e.runAll()
  check(e.calls[1] == "effect shouji_1 target 0" and e.calls[2] == "particle particle_fly_up 0",
    "effect and particle start at 0")
  check(e.calls[#e.calls] == "over 10", "instant nodes take no time")
  check(e.removed.fx1 ~= nil and e.removed.p2 ~= nil, "handles removed")
  check(e.undone.shake == 1 and e.undone.flash == 1, "shake and flash undone once")
end

-- Dim and camera take their frames and are undone at the end
do
  local e = run({"Sequence", {"Dim", alpha = 150, frames = 6}, {"Camera", zoom = 1.2, focus = "self", frames = 6}})
  e.runAll()
  check(e.calls[#e.calls] == "over 12", "dim and camera take their frames")
  check(e.undone.dim == 1 and e.undone.camera == 1, "dim and camera undone once")
  check(e.unwatched == 1, "skip watcher removed")
end

-- Safety timer finishes a stuck tree once, firing the missing hits
do
  local e = run({"Sequence", {"Hit"}, {"Anim", section = "never", untilEnd = true}, {"Hit"}},
    {sections = {never = 100000}, hurt = {10}})
  e.runAll(tree_runner.MAX_FRAMES)
  check(e.over == 1, "safety timer calls skillOver once")
  check(#e.hits == 2 and e.hits[2].last, "missing hit fired at finish")
  e.runAll()
  check(e.over == 1, "late callbacks do nothing after finish")
  check(#e.hits == 2, "no extra hit after finish")
end

-- Skip undoes the screen state and never calls skillOver
do
  local e = run({"Sequence", {"Dim", alpha = 100, frames = 4}, {"Wait", frames = 50}, {"Hit"}})
  e.runAll(10)
  e.skipCb()
  e.runAll()
  check(e.over == 0, "no skillOver after skip")
  check(e.undone.dim == 1, "dim undone at skip")
  check(#e.hits == 0, "no hit after skip")
end

-- Anchors: wav goes to the scene, bao and shock_screen are ignored
do
  local e = run({"Wait", frames = 1})
  e.anchorCb('{"type":"wav","res":"bao"}')
  e.anchorCb('{"type":"bao","mode":2,"number":7}')
  e.anchorCb('{"type":"shock_screen"}')
  local anchors = 0
  for _, c in ipairs(e.calls) do if c:find("^anchor ") then anchors = anchors + 1 end end
  check(anchors == 1, "only wav anchors reach the scene")
end

-- An unknown kind is skipped, it does not stall the skill
do
  local e = run({"Sequence", {"Jump"}, {"Wait", frames = 1}})
  e.runAll()
  check(e.over == 1, "unknown kind skipped")
end

if failures > 0 then
  print(failures .. " failure(s)")
  os.exit(1)
end
print("ok")
```

- [ ] **Step 3: Run and see them fail**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_skill_tree_lua.py"`
Expected: FAIL, `module 'skill_effect.skill_tree' not found`.

- [ ] **Step 4: Implement `server/tools/client_lua/skill_effect/skill_tree.lua`**

```lua
-- Skill behavior trees (SAHHT). A skill file with a `tree` field runs it through here:
--   skillCallFunc = function(self, battleSkill, battleTable)
--     require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
--   end
-- A node is {kind, child..., key = value}; times are game frames (1/24 s at rhythm 1).
-- The runner talks to the game only through `engine` (skill_tree_engine.lua), so it runs
-- under plain Lua 5.1 in tests. Design: docs/superpowers/specs/2026-12-21-skill-behavior-tree-design.md
local M = {}

M.MAX_FRAMES = 480
M.DEFAULT_HIT_MODE = 2

local START = {}

local function guard(ctx, f)
  return function(...)
    if not ctx.finished then return f(...) end
  end
end

local function addUndo(ctx, key, f)
  if ctx.undo[key] == nil then
    ctx.undoOrder[#ctx.undoOrder + 1] = key
    ctx.undo[key] = f
  end
end

local function hitWeights(node, acc)
  acc = acc or {count = 0, sumW = 0}
  if type(node) ~= "table" then return acc end
  if node[1] == "Hit" then
    acc.count = acc.count + 1
    acc.sumW = acc.sumW + (node.share or 1)
  end
  for i = 2, #node do hitWeights(node[i], acc) end
  return acc
end

function M.start(node, ctx, done)
  if ctx.finished then return end
  local f = START[node[1]]
  if f == nil then
    ctx.engine.log("skill_tree: unknown node kind " .. tostring(node[1]))
    return done()
  end
  f(node, ctx, guard(ctx, done))
end

START.Sequence = function(node, ctx, done)
  local i = 1
  local function step()
    i = i + 1
    local child = node[i]
    if child == nil then return done() end
    M.start(child, ctx, guard(ctx, step))
  end
  step()
end

START.Parallel = function(node, ctx, done)
  local pending = #node - 1
  if pending <= 0 then return done() end
  local function one()
    pending = pending - 1
    if pending == 0 then done() end
  end
  for i = 2, #node do M.start(node[i], ctx, one) end
end

START.Wait = function(node, ctx, done)
  ctx.engine.delay(node.frames or 0, done)
end

START.Anim = function(node, ctx, done)
  ctx.engine.playSection(node.section, node.rhythm or 1)
  if node.untilEnd then
    ctx.engine.onSectionEnd(done)
  else
    ctx.engine.delay(node.frames or 0, done)
  end
end

START.Move = function(node, ctx, done)
  local off = node.offset or {0, 0}
  ctx.engine.moveTo(node.to or "self", off[1], off[2], node.frames or 0, node.jump or 0, done)
end

function M.fireHit(ctx, weight, mode)
  local h = ctx.hits
  if h.fired >= h.count then return end
  h.fired = h.fired + 1
  local last = h.fired == h.count
  local amounts = {}
  for k, total in ipairs(ctx.hurt) do
    local given = h.delivered[k] or 0
    local amount
    if last then
      amount = total - given
    else
      amount = math.floor(total * weight / h.sumW)
    end
    h.delivered[k] = given + amount
    amounts[k] = amount
  end
  ctx.bs.m_anchor_index = h.fired
  ctx.engine.hit(amounts, mode or M.DEFAULT_HIT_MODE, last)
end

START.Hit = function(node, ctx, done)
  M.fireHit(ctx, node.share or 1, node.mode)
  done()
end

local function spawn(ctx, handle, frames)
  if handle == nil then return end
  local engine = ctx.engine
  addUndo(ctx, handle, function() engine.remove(handle) end)
  engine.delay(frames or 0, function() engine.remove(handle) end)
end

START.Effect = function(node, ctx, done)
  local off = node.offset or {0, 0}
  spawn(ctx, ctx.engine.effect(node.anim, node.at or "target", off[1], off[2], node.layer or "up",
    node.rhythm or 1), node.frames)
  done()
end

START.Particle = function(node, ctx, done)
  local off = node.offset or {0, 0}
  spawn(ctx, ctx.engine.particle(node.file, node.at or "self", off[1], off[2], node.layer or "up"),
    node.frames)
  done()
end

START.Shake = function(node, ctx, done)
  addUndo(ctx, "shake", ctx.engine.resetShake)
  ctx.engine.shake(node.strength or 10, node.frames or 4, node.times or 2)
  done()
end

START.Flash = function(node, ctx, done)
  addUndo(ctx, "flash", ctx.engine.resetFlash)
  ctx.engine.flash()
  done()
end

START.Dim = function(node, ctx, done)
  addUndo(ctx, "dim", ctx.engine.resetDim)
  ctx.engine.dim(node.alpha, node.frames or 0, done)
end

START.Camera = function(node, ctx, done)
  addUndo(ctx, "camera", ctx.engine.resetCamera)
  ctx.engine.camera(node.zoom, node.focus or "self", node.frames or 0, done)
end

local function cleanup(ctx)
  for _, key in ipairs(ctx.undoOrder) do
    local ok, err = pcall(ctx.undo[key])
    if not ok then ctx.engine.log("skill_tree: undo failed: " .. tostring(err)) end
  end
  ctx.undo, ctx.undoOrder = {}, {}
  ctx.engine.unwatch()
end

function M.finish(ctx)
  if ctx.finished then return end
  ctx.finished = true
  while ctx.hits.fired < ctx.hits.count do M.fireHit(ctx, 1, nil) end
  cleanup(ctx)
  ctx.engine.skillOver()
end

function M.abort(ctx)
  if ctx.finished then return end
  ctx.finished = true
  cleanup(ctx)
end

function M.run(skill, bs, scene, engine)
  engine = engine or require("skill_effect.skill_tree_engine").new(scene, bs)
  local weights = hitWeights(skill.tree)
  local ctx = {
    engine = engine, bs = bs, scene = scene, finished = false,
    undo = {}, undoOrder = {},
    hurt = engine.hurtValues() or {},
    hits = {count = weights.count, fired = 0, sumW = weights.sumW, delivered = {}},
  }
  bs.m_anchor_index = 0
  bs.m_anchor_num = weights.count
  engine.onAnchor(function(strValue)
    if not ctx.finished and type(strValue) == "string" and string.find(strValue, '"wav"', 1, true) then
      engine.playAnchor(strValue)
    end
  end)
  engine.watchSkip(function() M.abort(ctx) end)
  engine.delay(M.MAX_FRAMES, function() M.finish(ctx) end)
  M.start(skill.tree, ctx, function() M.finish(ctx) end)
  return ctx
end

return M
```

- [ ] **Step 5: Run the tests**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_skill_tree_lua.py"`
Expected: PASS (`test_every_client_lua_file_compiles` also covers `status_bar.lua`).

Notes for fixing failures:
- The remainder test expects 100 split as 33, 33, 34 and 50 as 16, 16, 18, from `floor(total / 3)` for the first two hits.
- The "late callbacks" test relies on `guard`: callbacks queued before `finish` run but do nothing.
- The safety-timer test runs the queue only up to `MAX_FRAMES`, so the 480-frame timer ends the tree first.

- [ ] **Step 6: Commit**

```bash
git add server/tools/client_lua/skill_effect/skill_tree.lua server/tests/lua/test_skill_tree.lua server/tests/test_skill_tree_lua.py
git commit -m "feat: skill behavior tree runner for the client, tested under lua5.1"
```

---

### Task 4: Engine over the battle scene (`skill_tree_engine.lua`)

**Files:**
- Create: `server/tools/client_lua/skill_effect/skill_tree_engine.lua`
- Test: compiled by `test_every_client_lua_file_compiles` (Task 3); behaviour is checked on the emulator in Task 6.

**Interfaces:**
- Consumes (client globals, see `decompiled/lua`): `performWithDelay`, `performWithMove`, `performWithJump`, `getActionPerformTime` (`shared/extern.lua`), `public_config.action_rythm`, `public_config.anim_scale`, `game_util:playSection`, `game_util:createEffectAnim`, `game_util:createParticleSystemQuad`, `game_scene:getGameScene()`, `CCDirector`, `CCLayerColor`, `CCArray`, `CCSequence`, `CCSpawn`, `CCMoveTo`, `CCScaleTo`, `CCFadeTo`, `CCFadeOut`, `CCCallFunc`, `ccp`, `ccc4`, `cclog`.
  Battle skill `bs`: `m_attack_object` (`animNode`, `camp`, `aniState`), `m_realPos`, `m_attackPosTable`, `m_enemy_object_table` (each has `animNode`), `m_attackCenterPosTable`, `m_hurtValueTable`, `m_attack_effect`, `m_add_object_table`, `m_addValueTable`, `params.currentFrameData`, `skillOver()`.
  Scene: `m_battle_layer`, `m_battle_up_layer`, `m_battle_down_layer`, `m_colorLayer`, `m_clickFlag`, `anchorAllCall(strValue, enemies, hurts, effect, num, index, adds, addValues, isHeroSkill, frame)`.
- Produces: `require("skill_effect.skill_tree_engine").new(scene, bs) -> engine` implementing every function of the engine interface.

- [ ] **Step 1: Write the module**

```lua
-- Engine of skill_tree.lua: the cocos2d-x and battle-scene calls a tree node needs.
-- Every delay goes through performWithDelay on the battle layer, so the battle speed applies
-- and Skip (which stops that layer's actions) cancels pending callbacks.
local E = {}

local CAMERA_LAYERS = {"m_battle_down_layer", "m_battle_layer", "m_battle_up_layer"}
local TOP_Z = 100000
local DIM_Z = -100000

function E.new(scene, bs)
  local e = {}
  local attacker = bs.m_attack_object
  local node = attacker.animNode
  local camp = attacker.camp or 1
  local layer = scene.m_battle_layer
  local win = CCDirector:sharedDirector():getWinSize()
  local scheduler = CCDirector:sharedDirector():getScheduler()

  local function seconds(frames) return getActionPerformTime(frames) end
  local function design(x, y)
    return x / 960 * win.width * public_config.anim_scale, y / 640 * win.height * public_config.anim_scale
  end

  function e.log(msg) cclog(msg) end

  function e.delay(frames, cb)
    if frames <= 0 then return cb() end
    performWithDelay(layer, cb, seconds(frames))
  end

  function e.hurtValues() return bs.m_hurtValueTable or {} end

  -- sections ---------------------------------------------------------------
  local pendingEnd
  node:registerScriptTapHandler(function(animNode, theId, label)
    if pendingEnd then
      local f = pendingEnd
      pendingEnd = nil
      f()
    else
      animNode:playSection(label)
    end
  end)

  function e.playSection(name, rhythm)
    pendingEnd = nil
    game_util:playSection(node, name, attacker.aniState)
    node:setRhythm(rhythm * public_config.action_rythm)
  end

  function e.onSectionEnd(cb) pendingEnd = cb end

  -- anchors and hits ---------------------------------------------------------
  local function anchorAll(strValue, hurts, num, index, adds, addValues)
    return scene:anchorAllCall(strValue, bs.m_enemy_object_table, hurts, bs.m_attack_effect, num, index,
      adds, addValues, false, bs.params.currentFrameData)
  end

  function e.onAnchor(cb)
    node:registerScriptAnchor(function(animNode, theId, strValue) cb(strValue) end)
  end

  function e.playAnchor(strValue)
    anchorAll(strValue, bs.m_hurtValueTable, bs.m_anchor_num, bs.m_anchor_index, {}, {})
  end

  function e.hit(amounts, mode, isLast)
    local adds = isLast and (bs.m_add_object_table or {}) or {}
    local addValues = isLast and (bs.m_addValueTable or {}) or {}
    anchorAll('{"type":"bao","mode":' .. tostring(mode) .. '}', amounts, 1, 0, adds, addValues)
  end

  function e.skillOver() bs:skillOver() end

  -- positions ----------------------------------------------------------------
  local function points(at)
    local out = {}
    if at == "target" then
      for _, enemy in ipairs(bs.m_enemy_object_table or {}) do
        if enemy.animNode then
          local x, y = enemy.animNode:getPosition()
          out[#out + 1] = {x = x, y = y}
        end
      end
    elseif at == "center" then
      local c = (bs.m_attackCenterPosTable or {})[3]
      out[1] = c and {x = c.x, y = c.y} or {x = win.width / 2, y = win.height / 2}
    end
    if #out == 0 then
      local x, y = node:getPosition()
      out[1] = {x = x, y = y}
    end
    return out
  end

  function e.moveTo(to, ox, oy, frames, jump, done)
    local x, y
    if to == "screen" then
      x, y = ox / 960 * win.width, oy / 640 * win.height
      if camp == -1 then x = win.width - x end
    else
      local base
      if to == "home" then
        base = bs.m_realPos
      elseif to == "target" then
        base = (bs.m_attackPosTable or {})[1] or bs.m_realPos
      end
      local bx, by
      if base then bx, by = base.x, base.y else bx, by = node:getPosition() end
      local dx, dy = design(ox, oy)
      x, y = bx + dx * camp, by + dy
    end
    if frames <= 0 then
      node:setPosition(ccp(x, y))
      return done()
    end
    if jump and jump > 0 then
      performWithJump(node, done, seconds(frames), ccp(x, y), jump)
    else
      performWithMove(node, done, seconds(frames), ccp(x, y))
    end
  end

  -- effects and particles -------------------------------------------------------
  local function parentOf(name)
    if name == "battle" then return layer end
    if name == "down" then return scene.m_battle_down_layer end
    return scene.m_battle_up_layer
  end

  local function place(n, p, ox, oy, parentName)
    local dx, dy = design(ox, oy)
    n:setPosition(ccp(p.x + dx * camp, p.y + dy))
    parentOf(parentName):addChild(n, TOP_Z)
  end

  function e.effect(anim, at, ox, oy, parentName, rhythm)
    local handle = {nodes = {}, alive = true}
    for _, p in ipairs(points(at)) do
      local n = game_util:createEffectAnim(anim, rhythm, true)
      if n then
        n:setAnchorPoint(ccp(0.5, 0))
        if camp == -1 then n:setFlipX(true) end
        place(n, p, ox, oy, parentName)
        handle.nodes[#handle.nodes + 1] = n
      end
    end
    return handle
  end

  function e.particle(file, at, ox, oy, parentName)
    local handle = {nodes = {}, alive = true}
    local n = game_util:createParticleSystemQuad({fileName = file})
    if n then
      place(n, points(at)[1], ox, oy, parentName)
      handle.nodes[1] = n
    end
    return handle
  end

  function e.remove(handle)
    if not handle.alive then return end
    handle.alive = false
    for _, n in ipairs(handle.nodes) do n:removeFromParentAndCleanup(true) end
  end

  -- screen ----------------------------------------------------------------------
  function e.shake(strength, frames, times)
    local s = game_scene:getGameScene()
    if not s then return end
    s:stopAllActions()
    local step = seconds(frames) * public_config.action_rythm / (times * 2)
    local arr = CCArray:create()
    for i = 1, times do
      arr:addObject(CCMoveTo:create(step, ccp(0, -strength)))
      arr:addObject(CCMoveTo:create(step, ccp(0, 0)))
    end
    s:runAction(CCSequence:create(arr))
  end

  function e.resetShake()
    local s = game_scene:getGameScene()
    if s then
      s:stopAllActions()
      s:setPosition(ccp(0, 0))
    end
  end

  function e.flash()
    scene.m_colorLayer:setOpacity(255)
    scene.m_colorLayer:runAction(CCFadeOut:create(0.1))
  end

  function e.resetFlash()
    scene.m_colorLayer:stopAllActions()
    scene.m_colorLayer:setOpacity(0)
  end

  local dimLayer
  function e.dim(alpha, frames, done)
    if not dimLayer then
      dimLayer = CCLayerColor:create(ccc4(0, 0, 0, 0), win.width * 3, win.height * 3)
      dimLayer:setPosition(ccp(-win.width, -win.height))
      layer:addChild(dimLayer, DIM_Z)
    end
    dimLayer:stopAllActions()
    local t = seconds(frames) * public_config.action_rythm
    if t <= 0 then
      dimLayer:setOpacity(alpha)
      return done()
    end
    dimLayer:runAction(CCSequence:createWithTwoActions(CCFadeTo:create(t, alpha), CCCallFunc:create(done)))
  end

  function e.resetDim()
    if dimLayer then
      dimLayer:removeFromParentAndCleanup(true)
      dimLayer = nil
    end
  end

  -- camera ------------------------------------------------------------------------
  local saved, cameraActions = nil, {}
  function e.camera(zoom, focus, frames, done)
    local f = points(focus)[1]
    local world = layer:convertToWorldSpace(ccp(f.x, f.y))
    if not saved then
      saved = {}
      for _, name in ipairs(CAMERA_LAYERS) do
        local l = scene[name]
        local x, y = l:getPosition()
        saved[name] = {scale = l:getScale(), x = x, y = y}
      end
    end
    local t = seconds(frames) * public_config.action_rythm
    for i, name in ipairs(CAMERA_LAYERS) do
      local l, s = scene[name], saved[name]
      local fp = l:getParent():convertToNodeSpace(world)
      local ap = l:getAnchorPointInPoints()
      local ax, ay = s.x + ap.x, s.y + ap.y
      local tx, ty = s.x + (fp.x - ax) * (1 - zoom), s.y + (fp.y - ay) * (1 - zoom)
      if cameraActions[name] then
        l:stopAction(cameraActions[name])
        cameraActions[name] = nil
      end
      if t <= 0 then
        l:setScale(s.scale * zoom)
        l:setPosition(ccp(tx, ty))
      else
        local move = CCSpawn:createWithTwoActions(CCScaleTo:create(t, s.scale * zoom), CCMoveTo:create(t, ccp(tx, ty)))
        local action = move
        if i == #CAMERA_LAYERS then
          action = CCSequence:createWithTwoActions(move, CCCallFunc:create(done))
        end
        cameraActions[name] = action
        l:runAction(action)
      end
    end
    if t <= 0 then done() end
  end

  function e.resetCamera()
    if not saved then return end
    for _, name in ipairs(CAMERA_LAYERS) do
      local l, s = scene[name], saved[name]
      if cameraActions[name] then l:stopAction(cameraActions[name]) end
      l:setScale(s.scale)
      l:setPosition(ccp(s.x, s.y))
    end
    saved, cameraActions = nil, {}
  end

  -- skip ---------------------------------------------------------------------------
  local watchId
  function e.watchSkip(cb)
    watchId = scheduler:scheduleScriptFunc(function()
      if scene.m_clickFlag then
        e.unwatch()
        cb()
      end
    end, 0.1, false)
  end

  function e.unwatch()
    if watchId then
      scheduler:unscheduleScriptEntry(watchId)
      watchId = nil
    end
  end

  return e
end

return E
```

Points to respect (from the client code):
- `game_util:createEffectAnim(anim, rhythm, false)` removes its **parent** when the section ends; with a battle layer as parent that would delete the layer, so the engine always passes `true` (loop) and removes the node itself.
- `createParticleSystemQuad` sets `AutoRemoveOnFinish(false)`; `e.remove` is the only removal.
- `e.camera` computes from `saved` (the first state), never from the current state; `zoom = 1` returns to the saved state.
- The camera uses `stopAction(handle)`, never `stopAllActions`, because the battle layer also runs the scene's own delays.
- If logcat reports a nil `getAnchorPointInPoints`, use `ccp(l:getContentSize().width * l:getAnchorPoint().x, l:getContentSize().height * l:getAnchorPoint().y)`.

- [ ] **Step 2: Run the compile test**

Run: `cd server && python3 -I -m unittest discover -s tests -t . -p "test_skill_tree_lua.py"`
Expected: PASS, including `skill_tree_engine.lua`.

- [ ] **Step 3: Commit**

```bash
git add server/tools/client_lua/skill_effect/skill_tree_engine.lua
git commit -m "feat: skill tree engine over the battle scene (moves, hits, effects, shake, dim, camera)"
```

---

### Task 5: Iron Man pilot trees

**Files:**
- Create: `server/tools/client_lua/skill_effect/ironman/ironman_s1.lua`, `ironman_s2.lua`, `ironman_s3.lua`
- Test: `server/tests/test_skill_tree.py` (`PilotTests`, already written)

**Interfaces:**
- Consumes: `skill_effect.skill_tree.run`; Iron Man sections (frames): `qianjin` 1, `gongji2` 64, `gongji3` 31, `gongji4` 65, `daiji` 29.
  Old anchors: `gongji2` `bao` (mode 2) at frames 32, 36, 40, 44, 48, 52, 55, `shock_screen` at 26, 29, 32; `gongji4` `bao` (mode 2) at 50, 53, 56, `shock_screen` at 50, 53.
- Produces: three skill modules loaded by the client as `skill_effect.ironman.ironman_s1` etc.

- [ ] **Step 1: Write `ironman_s1.lua`** (3810 Súng máy càn quét)

```lua
-- Iron Man 3810 "Súng máy càn quét": step in, machine-gun burst of 7 hits (behavior tree).
local skill = {
  tree = {"Sequence",
    {"Anim", section = "qianjin", rhythm = 0, frames = 4},
    {"Move", to = "target", offset = {-350, 0}, frames = 4},
    {"Parallel",
      {"Anim", section = "gongji2", untilEnd = true},
      {"Sequence",
        {"Wait", frames = 26}, {"Shake", strength = 6, frames = 2, times = 1},
        {"Wait", frames = 6}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 3}, {"Hit"}, {"Shake", strength = 12, frames = 4, times = 2},
      },
    },
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
```

- [ ] **Step 2: Write `ironman_s2.lua`** (3820 Giáp sắt, defensive, no damage tick)

```lua
-- Iron Man 3820 "Giáp sắt": armor up in place with sparks (behavior tree, no hit).
local skill = {
  tree = {"Parallel",
    {"Anim", section = "gongji3", untilEnd = true},
    {"Sequence",
      {"Wait", frames = 16},
      {"Particle", file = "particle_fly_up", at = "self", offset = {0, 40}, frames = 15},
    },
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
```

- [ ] **Step 3: Write `ironman_s3.lua`** (3830 Oanh tạc bom hạt nhân)

```lua
-- Iron Man 3830 "Oanh tạc bom hạt nhân": dim, zoom on the hero, dive, 3 hits, big shake (behavior tree).
local skill = {
  tree = {"Sequence",
    {"Parallel",
      {"Dim", alpha = 150, frames = 6},
      {"Camera", zoom = 1.15, focus = "self", frames = 6},
    },
    {"Anim", section = "qianjin", rhythm = 0, frames = 4},
    {"Move", to = "target", offset = {-301, 0}, frames = 4},
    {"Parallel",
      {"Anim", section = "gongji4", untilEnd = true},
      {"Sequence",
        {"Wait", frames = 30}, {"Camera", zoom = 1, focus = "self", frames = 8},
        {"Wait", frames = 12}, {"Hit"}, {"Shake", strength = 14, frames = 3, times = 2},
        {"Wait", frames = 3}, {"Hit"}, {"Shake", strength = 18, frames = 3, times = 2},
        {"Wait", frames = 3}, {"Hit"}, {"Flash"}, {"Shake", strength = 24, frames = 6, times = 3},
      },
    },
    {"Dim", alpha = 0, frames = 6},
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
```

Timing check: inside the `gongji4` Parallel the hits land at 30 + 8 + 12 = 50, then 53 and 56, the old `bao` frames.

- [ ] **Step 4: Validate**

Run: `cd server && SAHHT_DECOMPILED=~/Documents/SAHHT/decompiled python3 -m tools.skill_tree check tools/client_lua/skill_effect/ironman/ironman_s*.lua --anim ironman`
Expected: three outlines, no `ERROR` line, exit 0.
Then: `cd server && SAHHT_DECOMPILED=~/Documents/SAHHT/decompiled python3 -I -m unittest discover -s tests -t . -p "test_skill_tree*.py"`
Expected: all pass, `PilotTests` runs (not skipped).

- [ ] **Step 5: Commit**

```bash
git add server/tools/client_lua/skill_effect/ironman
git commit -m "feat: Iron Man's three skills as behavior trees (pilot)"
```

---

### Task 6: Patch the device APK, verify on the emulator, document

**Files:**
- Modify: `.claude/skills/updating-hero-animation/reference.md`
- Modify: `CLAUDE.md`

**Interfaces:**
- Consumes: `tools.patch_assets --lua`, `tools.skill_tree check`, the emulator workflow in `CLAUDE.md`.

- [ ] **Step 1: Pull the installed APK and check the URL** (as in `reference.md`, "Putting it on a device")

```bash
cd server && mkdir -p build/device build/tmp
adb devices -l
adb -s emulator-5554 shell pm path vn.sahht.sl
adb -s emulator-5554 pull "<path printed above, without package:>" "$PWD/build/device/installed.apk"
python3 -I -c "import zipfile,sys; sys.path.insert(0,'.'); from tools import patch_apk as p; z=zipfile.ZipFile(sys.argv[1]); print([l for l in p.decrypt(z.read(p.CONFIG_ENTRY),p.LUA_KEY).decode().splitlines() if l.startswith('SERVER_LIST_URL')])" build/device/installed.apk
```

Expected: the URL is `http://10.0.2.2:8080/pub_abroad_vr`; if it is the third-party server named in `CLAUDE.md`, stop and ask the user.

- [ ] **Step 2: Build the patched APK**

```bash
cd server && TMPDIR=$PWD/build/tmp python3 -m tools.patch_assets --apk build/device/installed.apk --out build/sahht-tree.apk \
  --lua assets/lua/skill_effect/skill_tree.lua=tools/client_lua/skill_effect/skill_tree.lua \
  --lua assets/lua/skill_effect/skill_tree_engine.lua=tools/client_lua/skill_effect/skill_tree_engine.lua \
  --lua assets/lua/skill_effect/ironman/ironman_s1.lua=tools/client_lua/skill_effect/ironman/ironman_s1.lua \
  --lua assets/lua/skill_effect/ironman/ironman_s2.lua=tools/client_lua/skill_effect/ironman/ironman_s2.lua \
  --lua assets/lua/skill_effect/ironman/ironman_s3.lua=tools/client_lua/skill_effect/ironman/ironman_s3.lua
```

Expected: `wrote build/sahht-tree.apk (3 replaced, 2 added)`.

- [ ] **Step 3: Install and compare checksums**

```bash
adb -s emulator-5554 install -r build/sahht-tree.apk
adb -s emulator-5554 shell pm path vn.sahht.sl
adb -s emulator-5554 shell sha256sum "<new path>"; sha256sum build/sahht-tree.apk
```

Expected: the two SHA-256 values match.

- [ ] **Step 4: Give the test account Iron Man and fight**

Check `python3 -m tools.admin --help` for the exact `give` syntax, then give `testplayer1` card 3800 and put it in the attack formation in the game's formation screen.
Restart the server, open the game, enter a campaign battle with several rounds, and wait for skills 3810, 3820 and 3830 (3830 has `rate` 50; retry battles as needed).
For each skill take screenshots during and after it (`adb exec-out screencap -p > build/tree_<n>.png`) and read them.

- [ ] **Step 5: Check the behaviour**

- Damage numbers appear 7 times for 3810 and 3 times for 3830, enemies die when their HP runs out, and the battle continues to the next action.
- 3830 dims the field and zooms in, then returns to the normal view; the HUD is not left scaled or dark.
- Repeat at fast speed and press Skip during 3830: the result popup shows over a normal (not dimmed, not zoomed) battlefield.
- `adb logcat -d | grep -E "LUA ERROR|failed:|attempt to|skill_tree"` shows no errors.
- Any failure: fix in `tools/client_lua/skill_effect/`, rerun Task 3's tests, rebuild from Step 2, commit each fix separately (`fix: ...`).

- [ ] **Step 6: Document**

In `.claude/skills/updating-hero-animation/reference.md`, add after "Writing a new skill animation":

```markdown
## Writing a skill as a behavior tree

- A skill file with a `tree` field runs through `skill_effect/skill_tree.lua` instead of the old track fields; the format and node list are in `docs/superpowers/specs/2026-12-21-skill-behavior-tree-design.md`, examples in `server/tools/client_lua/skill_effect/ironman/`.
- Hits come from `Hit` nodes only; the `.sam` file's `bao` and `shock_screen` anchors are ignored for tree skills, its `wav` anchors still play.
- Check a tree: `SAHHT_DECOMPILED=... python3 -m tools.skill_tree check <file> --anim <anim>`.
- Pack with `tools.patch_assets --lua assets/lua/skill_effect/<path>=tools/client_lua/skill_effect/<path>`; the runner and its engine must be in the APK once.
```

In `CLAUDE.md`, add to "Server architecture":

```markdown
- `tools/client_lua/skill_effect/skill_tree.lua` + `skill_tree_engine.lua`: client-side behavior-tree runner for hero skills (a skill file with `tree` opts in); `tools/skill_tree.py` validates and outlines trees; `tools/patch_assets.py --lua` encrypts and adds client Lua. Pilot: Iron Man's three skills. Spec: `docs/superpowers/specs/2026-12-21-skill-behavior-tree-design.md`.
```

and update the test count in the "Commands" block with the number the full suite prints.

- [ ] **Step 7: Run the whole suite and commit**

Run: `cd server && python3 -I -m unittest discover -s tests -t .`
Expected: OK (skips only for missing `lua5.1` or `SAHHT_DECOMPILED`).

```bash
git add CLAUDE.md .claude/skills/updating-hero-animation/reference.md
git commit -m "docs: skill behavior trees in the hero animation workflow"
```
