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
  | (?P<other>.)
""", re.VERBOSE | re.DOTALL)


def _scan(text, start=0):
    """Yield (kind, raw, start, end) for every token after `start`; comments and spaces are skipped.

    Any character that is not a token of the table syntax comes out as kind "other", so arbitrary Lua
    around the table can be scanned; the parser refuses it inside a table.
    """
    pos = start
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m.lastgroup != "space":
            yield m.lastgroup, m.group(), pos, m.end()
        pos = m.end()


def _tokens(text, start):
    for kind, raw, _, end in _scan(text, start):
        yield kind, raw, end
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
    """The table after the first `tree = {` key; comments and strings never match."""
    tokens = list(_scan(source))
    for i in range(len(tokens) - 2):
        (kind, raw, _, _), (_, eq, _, _), (_, brace, brace_start, _) = tokens[i], tokens[i + 1], tokens[i + 2]
        if kind == "name" and raw == "tree" and eq == "=" and brace == "{":
            tree, _ = parse_lua_table(source, brace_start)
            return tree
    raise ValueError("no 'tree = {' in the skill file")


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
        "frames": (_is_int(value) and value >= 0, "must be a whole number of frames (0 or more)"),
        "count": (_is_int(value) and value >= 1, "must be a whole number 1 or more"),
        "alpha": (_is_int(value) and 0 <= value <= 255, "must be an integer 0-255"),
        "xy": (isinstance(value, dict) and set(value) == {1, 2} and all(_is_num(v) for v in value.values()),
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
        if params.get("untilEnd") is True and params.get("rhythm") == 0:
            errors.append("%s: 'rhythm' 0 holds the frame, so 'untilEnd' would never end" % where)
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
        return "{%s}" % ", ".join(_show(value[k]) for k in sorted(value, key=str))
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
    anim_path = root / "apk/assets/iphonehd/anim" / (args.anim + ".swf.sam")
    if not anim_path.is_file():
        print("ERROR no animation file %s" % anim_path)
        return 1
    try:
        sections = load_sections(root, args.anim)
    except (OSError, ValueError) as e:
        print("ERROR cannot read animation %s: %s" % (anim_path, e))
        return 1
    exists = asset_checker(root)
    failed = False
    for path in args.files:
        try:
            tree = extract_tree(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print("ERROR %s: %s" % (path, e))
            failed = True
            continue
        errors = validate(tree, sections, exists)
        if errors:
            print("# %s" % path)
            for error in errors:
                print("ERROR " + error)
            failed = True
            continue
        print("# %s  (%g frames)" % (path, length(tree, sections)))
        print(outline(tree, sections))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
