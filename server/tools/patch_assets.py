"""Replace files inside an APK, then zipalign and sign it with the local debug key.

    python3 -m tools.patch_assets --apk build/device/installed.apk --out build/sahht-device.apk \\
        assets/iphonehd/anim/ironman.swf.sam=build/ironman_rain2/ironman.swf.sam \\
        assets/iphonehd/anim/ironman.plist=build/ironman_atlas/ironman.plist

`--lua assets/lua/skill_effect/skill_tree.lua=tools/client_lua/skill_effect/skill_tree.lua`
encrypts a Lua source with the client key; it replaces the entry, or adds it when the APK has none.

Every other entry is copied as it is (same bytes, same compression), so the server URL and the Lua
fixes already inside the APK stay. A plain ENTRY=FILE that is not in the APK is refused; only `--lua`
may add entries. Signature files are dropped and `patch_apk.align_and_sign` signs the result; the
debug key is the one the APK on the device was signed with, so `adb install -r` keeps its data.
"""

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict

from tools import patch_apk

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


def parse_replacements(pairs) -> Dict[str, bytes]:
    out = {}
    for pair in pairs:
        entry, sep, path = pair.partition("=")
        if not sep or not entry or not path:
            raise ValueError("expected ENTRY=FILE, got %r" % pair)
        out[entry] = Path(path).read_bytes()
    return out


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


if __name__ == "__main__":
    sys.exit(main())
