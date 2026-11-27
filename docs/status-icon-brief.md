# Status icon brief

Prompt and spec for the AI that draws the buff and debuff icons shown above a hero's health bar in battle.

## What to draw

42 small game icons, one PNG each, all in one consistent style.
The game is a mobile anime-style hero collector, and the reference look is a buff list panel in a modern
action RPG: a dark rounded-square tile with a glowing neon line-glyph inside, the glow in the group colour.
The icons are shown at 18 px on screen, so each one must read at a glance: one bold central symbol, thick
neon stroke, a dark body with only a hint of tint, no fine detail, no text.

## Format

- Square PNG with a transparent background, RGBA, 128 x 128 px.
- The tile is a dark navy rounded square covering about 94 percent of the canvas, with a thin lighter inner rim,
  a soft top sheen and a dark shadow.
- The glyph is centred, fills about 80 percent of the tile, and is drawn as a neon line in the group colour:
  a bright edge that fades toward the colour, a slight white-hot core, and a soft outer glow.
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

## Where the files go

Put the PNGs in `server/tools/status_icon_art/`.
`python3 -m tools.status_icons` lists which keys are present and which are missing.
A missing key shows nothing in battle, so a partial set is fine.
`python3 -m tools.status_icon_draw` regenerates the whole set procedurally into that
folder (plus `--sheet PATH` for a contact sheet to eyeball); files with the same names
still override it, so hand or AI drawn art can replace any icon one by one.
Rebuild the APK with `tools.patch_apk` to include them, or replace the entries of an
already built APK in place with `tools.patch_assets` (it refuses entries that are not
already inside).
