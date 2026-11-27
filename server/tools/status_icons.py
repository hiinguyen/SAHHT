"""The status-bar icons the battle scene shows above a unit's health bar.

The art is drawn outside the repo (`docs/status-icon-brief.md` is the prompt) and dropped into
`tools/status_icon_art/` as `st_<key>.png`, one square RGBA PNG per key of `icon_keys()`.
`tools/patch_apk.py` adds them to the APK as `assets/iphonehd/st_<key>.png`; the client draws a
key with no file as nothing, so a partial set is fine.

    python3 -m tools.status_icons          # which keys have art, which are missing
"""

import io
from pathlib import Path

from PIL import Image

from sahht_server.battle_art import DEFAULT_GLYPH, STAT_GLYPH

ART_DIR = Path(__file__).parent / "status_icon_art"
CONTROLS = ("stun", "freeze", "petrify", "sleep", "paralyze", "root", "fear", "silence", "chaos", "charm")
DOTS = ("burn", "bleed", "poison")
PROTECTIONS = ("barrier", "invincible", "immune")


def icon_keys():
    """Every key `battle_art.status_icons` can send."""
    glyphs = dict.fromkeys(list(STAT_GLYPH.values()) + [DEFAULT_GLYPH])
    return ([f"{g}_{d}" for g in glyphs for d in ("up", "down")]
            + [f"ctl_{k}" for k in CONTROLS] + [f"dot_{k}" for k in DOTS] + list(PROTECTIONS))


def load_art(art_dir=None):
    """{key: PNG bytes} of the icons present in `art_dir`; a file that is not a square RGBA PNG is refused."""
    art, art_dir = {}, Path(art_dir or ART_DIR)
    for key in icon_keys():
        path = art_dir / f"st_{key}.png"
        if not path.is_file():
            continue
        data = path.read_bytes()
        image = Image.open(io.BytesIO(data))
        if image.format != "PNG" or image.mode != "RGBA" or image.width != image.height:
            raise ValueError(f"{path.name}: expected a square RGBA PNG, got {image.format} {image.mode} {image.size}")
        art[key] = data
    return art


def main():
    art = load_art()
    missing = [k for k in icon_keys() if k not in art]
    print(f"{len(art)} of {len(icon_keys())} icons in {ART_DIR}")
    if missing:
        print("missing: " + ", ".join(missing))


if __name__ == "__main__":
    main()
