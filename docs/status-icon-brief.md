# Status icon brief

Prompt and spec for the AI that draws the buff and debuff icons shown above a hero's health bar in battle.

## What to draw

42 small game icons, one PNG each, all in one consistent style.
The game is a mobile anime-style hero collector, and the reference look is the Buff/Debuff panel of a modern
action RPG: a near-black rounded plate inside a glowing coloured frame, with a white-hot filled glyph and a
saturated rim in the group colour. The icons are shown at 18 px on screen, so each one must read at a glance:
one bold central symbol, thick rim, no fine detail, no text. The glyph designs come from the four reference
buff/debuff panels; the statuses those panels do not show are drawn new in the same style.

## Format

- Square PNG with a transparent background, RGBA, 128 x 128 px.
- The plate is a near-black rounded square covering about 94 percent of the canvas, inside a saturated frame
  about 5 percent of the plate wide, with a glassy top sheen, a dark hairline and a soft outer glow.
- The glyph is centred, fills about 82 percent of the plate, and is drawn as one solid white-hot body with a
  saturated rim about 8 percent of its width, a slight tint toward the bottom, and a wide outer bloom in the
  group colour. The rim reaches the plate, with no dark outline between them.
- Name each file `st_<key>.png`, for example `st_sword_up.png`.

## Colour code

Players read the colour before the shape, so keep it consistent.

| Group | Neon colour |
|---|---|
| Buff (`_up`) | green |
| Debuff (`_down`) | red |
| Control (`ctl_`) | purple |
| Damage over time (`dot_`) | orange (poison: olive green) |
| Protection (`barrier`, `invincible`, `immune`) | blue or gold |

Colour carries the sign: `_up` uses the green palette and `_down` the same glyph in red, as in the reference panel,
so no arrow badge is needed.
Draw the `_down` icon as the `_up` icon with the red palette.

## The 42 icons

Stat icons, each as `<name>_up` and `<name>_down`:

| Name | Meaning |
|---|---|
| `sword` | physical attack |
| `orb` | magic attack |
| `armor` | defence |
| `speed` | speed |
| `heart` | max health |
| `star` | all stats (also the fallback for any other stat) |
| `dodge` | dodge |
| `drop` | damage taken (`drop_up` means less damage taken, so it is a buff) |
| `target` | hit chance |
| `crit` | critical hit |
| `elem` | elemental attack |
| `ward` | elemental defence |
| `plus` | healing received |

Controls (purple): `ctl_stun` (dizzy), `ctl_freeze` (ice), `ctl_petrify` (stone), `ctl_sleep`, `ctl_paralyze` (lightning), `ctl_root` (chains or lock), `ctl_fear`, `ctl_silence` (muted mouth), `ctl_chaos` (confused swirl), `ctl_charm` (heart).

Damage over time (orange): `dot_burn` (flame), `dot_bleed` (blood drop), `dot_poison` (poison bubbles or skull).

Protection: `barrier` (absorb shield or dome), `invincible` (golden aura), `immune` (control immunity, check mark on a shield).

## Design sources

The stat glyphs are redrawn from the four reference panels (the 2018 buff/debuff list): the HP heart inside a
ring, the ATK cleaver, the DEF shield, the SPD boot, the Hit reticle, the Dodge runner and the Crit burst for
`heart`, `sword`, `armor_up`, `speed`, `target`, `dodge` and `crit`; the Armor Break cracked shield for
`armor_down`; the DMG Reduc./DMG Suffered bar and plus shields for `drop_up`/`drop_down`; the Ctrl Immunity
winged figure for `immune`; the Shield figure for `barrier`; the Recover HP leaf for `plus_up`; the Total
Healing skull for `plus_down`; the Bleed drops for `dot_bleed`; and the 技 character for `orb` (magic attack).

The reference lists effects this game does not have - Block, Block Effect, Crit Res, Crit DMG, DMG Dealt,
Energy Received, Focus Fire and Lethal - so they are not part of the 42-key set. The controls, burn, poison,
invincible, and the stat glyphs the panels do not show (`star`, `elem`, `ward`) are drawn new in the same
white-core/neon-rim style.

## Where the files go

Put the PNGs in `server/tools/status_icon_art/`.
`python3 -m tools.status_icons` lists which keys are present and which are missing.
A missing key shows nothing in battle, so a partial set is fine.
`python3 -m tools.status_icon_draw` regenerates the whole set procedurally into that
folder (`--sheet PATH` for a contact sheet, `--buff-sheet PATH` for the Buff/Debuff panel);
files with the same names still override it, so hand or AI drawn art can replace any icon
one by one. The 7-pair panel is the style reference (`server/build/status-icons-buffdebuff.png`).
Rebuild the APK with `tools.patch_apk` to include them, or replace the entries of an
already built APK in place with `tools.patch_assets` (it refuses entries that are not
already inside).
