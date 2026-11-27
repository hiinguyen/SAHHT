"""Status art names the battle scene plays (`skill_effect/buff/<name>.lua`), shared by the
skill engine (`battle.py`) and the leader-skill rules (`leader_battle.py`)."""

CRIT_MULTIPLIER = 1.5

CONTROL_ART = {"stun": "buff_giddy", "freeze": "buff_ice", "petrify": "buff_shihua",
               "sleep": "buff_tired", "paralyze": "buff_mabi", "root": "buff_bingfeng",
               "fear": "buff_senility", "silence": "buff_chenmo", "chaos": "buff_giddy",
               "charm": "buff_giddy"}
DOT_ART = {"burn": "buff_fire", "bleed": "buff_hplow", "poison": "buff_corruption"}
DOT_TICK_ART = {"burn": "buff_fire_skill", "bleed": "buff_hplow_skill", "poison": "buff_hplow_skill"}
STAT_ART = {"patk": ("buff_phsc", "buff_phsclow"), "matk": ("buff_mgc", "buff_mgclow"),
            "def": ("buff_dfs", "buff_dfslow"), "speed": ("buff_speed", "buff_speedlow"),
            "max_hp": ("buff_hp", "buff_hplow"), "all": ("buff_allup", "buff_senility"),
            "dodge": ("buff_miss", "buff_speedlow")}
GENERIC_ART = ("buff_allup", "buff_senility")
MISS_ART, HEAL_ART, SHIELD_ART, INVINCIBLE_ART = "buff_miss", "buff_hp", "buff_shenyu", "buff_undead"


def buff_art(stat: str, value: float) -> str:
    if stat == "dmg_taken":
        return "buff_jianshang" if value < 0 else "buff_zhongshang"
    up, down = STAT_ART.get(stat, GENERIC_ART)
    return up if value >= 0 else down


# ---- status bar: icons above a unit's health bar --------------------------------------------------
# The client (`tools/status_icons.py` draws `st_<key>.png`) shows one icon per key: a stat glyph with
# `_up` (good for its owner) or `_down`, `ctl_<kind>`, `dot_<kind>`, `barrier`, `invincible`, `immune`.

STAT_GLYPH = {"patk": "sword", "matk": "orb", "def": "armor", "speed": "speed", "max_hp": "heart",
              "dodge": "dodge", "dmg_taken": "drop", "hit": "target", "crit": "crit",
              "attr_atk": "elem", "attr_def": "ward", "heal_taken": "plus", "dmg_dealt": "sword"}
DEFAULT_GLYPH = "star"
CONTROL_ORDER = ("stun", "freeze", "petrify", "sleep", "paralyze", "root", "fear", "silence",
                 "chaos", "charm")


def status_icons(unit) -> list:
    """[[key, count], ...] for a living unit: controls, damage over time, debuffs, then buffs."""
    if not unit.alive:
        return []
    controls = [[f"ctl_{kind}", 1] for kind in CONTROL_ORDER if kind in unit.controls]
    dots = {}
    for dot in unit.dots:
        dots[dot.kind] = dots.get(dot.kind, 0) + 1
    stats = {}   # (glyph, good) -> stacks, in first-seen order
    for buff in unit.buffs:
        if buff.total == 0:
            continue
        good = (buff.total < 0) if buff.stat == "dmg_taken" else (buff.total > 0)
        key = (STAT_GLYPH.get(buff.stat, DEFAULT_GLYPH), good)
        stats[key] = stats.get(key, 0) + buff.stacks
    bad = [[f"{glyph}_down", n] for (glyph, good), n in stats.items() if not good]
    good = [[f"{glyph}_up", n] for (glyph, good), n in stats.items() if good]
    own = []
    if unit.shield > 0:
        own.append(["barrier", 1])
    if unit.has("invincible"):
        own.append(["invincible", 1])
    if unit.immune_rounds > 0 or unit.immune_times > 0:
        own.append(["immune", 1])
    return controls + [[f"dot_{kind}", n] for kind, n in dots.items()] + bad + own + good
