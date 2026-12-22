# Skill behavior trees in the client

Date: 2026-12-21.
Status: approved direction (approach A), spec awaiting review.

## Goal

A hero skill can be described as a tree of timed nodes (Sequence, Parallel, Wait, Anim, Move, Effect, Hit, Shake, Dim, Particle, Camera) that the client runs while the battle plays.
The idea comes from "Ta Làm Tông Sư Trong Tiên Môn" (`research/tongsu/NOTES.md`), where every skill is a `fightbehaviorconfig` tree and `SkillSubAction` marks the hits.
The pilot converts Iron Man's three active skills; every other skill keeps running through the old path, unchanged.

## Non-goals

- No change to the server or to the battle frames it sends.
- No conversion of other heroes and no automatic converter from the old track format.
- No new `.sam` art; the pilot uses the sections shipped in the APK (`gongji2`, `gongji3`, `gongji4`, `qianjin`, `daiji`).
- No editor UI; trees are written by hand as Lua tables.

## How a skill plays today (facts the design relies on)

Line numbers refer to `decompiled/lua`; GBS is `skill_effect/game_battle_skill.lua`, SCN is `game_ui/game_battle_scene.lua`.

- `skillFunc` (SCN 3509) builds `game_battle_skill:new():create{...}`; `create` (GBS 1912) resolves attacker, targets (`des`), `m_hurtValueTable` from `hurt`, then after the skill name tip calls `skills_table:skillCallFunc(bs, scene, frame)` with the module `skill_effect.<animFile>.<name>` (GBS 2194).
- Damage only lands while a skill anchor handler is registered: `scene:anchorAllCall(json, enemies, hurts, attack_effect, num, index, adds, addValues, false, frame)` (SCN 1928) deals `floor(hp/num)` per call, the remainder on the last, plays death when `index >= num` and HP is gone, and returns the new index.
- `bs:skillOver()` (GBS 85) applies all damage at once when `m_anchor_num` is nil or 0, walks the attacker home, plays `daiji`, calls `setCanGo(true)` and `destroy()`.
  Never calling it stalls the battle; calling it twice inside the 0.2 s before `destroy()` applies damage twice.
- Time: `getActionPerformTime(frames) = frames / 24`, and every `performWith*` helper multiplies by `public_config.action_rythm` (0.5 normal, 0.1 fast).
  The rhythm is read when an action is created.
- Skip runs `m_battle_layer:stopAllActions()` and unschedules the tick, silently dropping callbacks scheduled on that layer.
- `shock_screen` shakes the scene by four 0.02 s moves of 20 px; `m_colorLayer` (SCN 1232) is a white full-screen layer at z 1000; `game_util:createParticleSystemQuad{fileName, pos}` (GU 7897) does not remove itself.
- Attacker: `bs.m_attack_object` (`animNode`, `camp` +1 left / -1 right, `aniState`), home `bs.m_realPos`, targets `bs.m_enemy_object_table`, target slots `bs.m_attackPosTable`, centers `bs.m_attackCenterPosTable[1..5]`.

## Design

### Opting in

A skill data file adds a `tree` field and a one-line `skillCallFunc`:

```lua
local skill = {
  tree = {"Sequence",
    {"Anim", section = "qianjin", frames = 4},
    {"Move", to = "target", offset = {-350, 0}, frames = 4},
    {"Parallel",
      {"Anim", section = "gongji2", untilEnd = true},
      {"Sequence", {"Wait", frames = 12}, {"Hit"}, {"Wait", frames = 6}, {"Hit"}},
    },
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
```

The old fields (`anim_sequence`, `pos_sequence`, ...) are absent from tree skills; `game_battle_skill.lua` is not modified.

### Runner (`skill_effect/skill_tree.lua`)

One module, written for Lua 5.1 as the client runs it.

- `run(skill, bs, scene)` validates the tree, counts its `Hit` nodes, registers the skill's anchor handler on the attacker, starts the root node and arms the safety timer.
- Nodes are tables `{kind, ...children, key = value}`; each kind has `start(node, ctx, done)` and calls `done()` exactly once.
  `Sequence` starts children one after the other; `Parallel` starts all and finishes when the last child finishes; leaves finish after their duration.
- All waiting goes through one scheduler helper that uses `performWithDelay` on the attacker's anim node with `frames / 24` seconds, so the battle speed setting applies the same way as for old skills.
- `ctx` carries `bs`, `scene`, the attacker, its camp, the targets, the hit counter and the list of things to undo.

### Node kinds

| Kind | Parameters | Effect |
|---|---|---|
| `Sequence`, `Parallel` | children | control flow |
| `Wait` | `frames` | delay |
| `Anim` | `section`, `frames` or `untilEnd`, `rhythm` (default 1), `target` (`self` or `targets`) | `game_util:playSection` with `setRhythm(rhythm * action_rythm)`; `untilEnd` finishes when the section ends |
| `Move` | `to` (`self`, `home`, `target`, `screen`), `offset` {x, y} in 960x640 design units, `frames`, `jump` height | `performWithMove` / `performWithJump`; x offsets are multiplied by camp |
| `Effect` | `anim`, `at` (`self`, `target`, `center`), `offset`, `layer` (`front`, `back`, `up`, `down`), `rhythm` | `game_util:createEffectAnim`, one per target for `at = "target"`, removed when its section ends |
| `Hit` | `mode` (1 beiji, 2 shuaidao, 3 beiji2), `share` (optional weight) | one `anchorAllCall` with the skill's hit count; plays the hit reaction and damage numbers |
| `Shake` | `strength` px, `frames`, `times` | scene shake like `shock_screen`, sized by the node |
| `Dim` | `alpha` 0-255, `frames` fade, `hold` (bool) | black full-screen layer under the units and over the background; faded back at the end of the skill unless a later `Dim` with `alpha = 0` does it first |
| `Particle` | `file` (`.plist`), `at`, `offset`, `frames` | `createParticleSystemQuad`, removed after `frames` |
| `Camera` | `zoom`, `focus` (`self`, `target`, `center`), `frames` | scales and moves `m_battle_layer`, `m_battle_up_layer` and `m_battle_down_layer` together around the focus point |

### Damage

- The number of `Hit` nodes in the tree becomes `bs.m_anchor_num`; each `Hit` calls `anchorAllCall` with the next index.
  Hits therefore split damage exactly like `bao` anchors, the last one carries the remainder and plays death.
- `share` weights, when given, change the split: the runner passes a per-hit hurt table instead of letting `anchorAllCall` divide evenly; the shares of one tree must cover every hit or none.
- `.sam` anchors still fire while a tree runs; the runner's handler plays `wav` and ignores `bao`, `beiji` and `shock_screen`, so damage and shakes come only from the tree.
- A tree with no `Hit` (Iron Man's 3820, a defensive skill) leaves `m_anchor_num` at 0, so `skillOver` applies the frame's values at the end, as the old path does.

### Finishing and cleanup

- The root's `done` calls `finish()`; the safety timer calls `finish()` too.
  `finish()` runs once (guard flag): it fires the remaining hits if any were skipped (so damage is never lost), undoes everything in the undo list (camera scale and position, dim layer, particles, effect nodes), then calls `bs:skillOver()`.
- The safety timer is the tree's declared length plus 48 frames, capped at 480 frames; the validator rejects trees longer than 432 frames.
- Undo entries use direct property resets, not tweens, so they also work after Skip has stopped every action.
- Every node callback checks the guard flag first, so a late timer after `finish()` does nothing.

### Validator (`server/tools/skill_tree.py`)

Python, standard library, run before packing:

- Parses the `tree` table out of a skill file with a small Lua-table reader (no Lua execution).
- Checks kinds and parameter names and types, `share` completeness, `section` names against the animation's `.sam` labels, `anim` and `file` against the APK's assets, and the 432-frame limit (longest path through Sequence/Parallel).
- Prints the tree as an outline with start frames per node, like `research/tongsu/scripts/bt_print.py`.

### Files

| Path | What |
|---|---|
| `server/client_lua/skill_effect/skill_tree.lua` | the runner (new, our code, tracked) |
| `server/client_lua/skill_effect/ironman/ironman_s1.lua`, `_s2.lua`, `_s3.lua` | Iron Man's three skills as trees |
| `server/tools/skill_tree.py` | validator and outline printer |
| `server/tools/patch_assets.py` | gains `--lua` pairs: encrypts a Lua source with the client key before replacing `assets/lua/<path>` |
| `server/tests/test_skill_tree.py` | validator tests |
| `server/tests/lua/test_skill_tree.lua` + `tests/test_skill_tree_lua.py` | runner tests under `lua5.1` with a fake battle skill and scene; skipped with a message when `lua5.1` is missing |

### Iron Man pilot trees

- 3810 Súng máy càn quét (`ironman_s1`): step in, `gongji2` with 7 hits spread over the burst, a light `Shake` on the last hit.
- 3820 Giáp sắt (`ironman_s2`): `gongji3` in place, `Particle` sparks on the hero, no `Hit`.
- 3830 Oanh tạc bom hạt nhân (`ironman_s3`): `Dim` to 150, `Camera` zoom 1.15 on the hero during the wind-up, step in, `gongji4` with 3 hits, a strong `Shake` and a white `Effect` flash on the last hit, camera and dim back.

## Testing

- Validator: unit tests for each rule and the outline (`tests/test_skill_tree.py`).
- Runner under `lua5.1` with fakes that record calls and run delays in virtual time: node order, Parallel completion, hit count and indices, `share` split, exactly one `skillOver`, cleanup after a normal end, after the safety timer and after a simulated Skip, no work after `finish()`.
- Emulator: patch the installed APK with the runner and the three skills, fight with card 3800 at normal and fast speed, press Skip during the ultimate, and check damage numbers, death, the battle continuing, and the screen returning to normal (camera, dim).
  Logcat must show no `LUA ERROR`.

## Revisions during planning

These changes were made while writing `docs/superpowers/plans/2026-12-21-skill-behavior-tree.md`, after reading the client code in more detail.

- Client Lua lives in `server/tools/client_lua/` (next to `status_bar.lua`), not `server/client_lua/`.
- The runner is split in two: `skill_tree.lua` (pure, tested under `lua5.1` with a fake engine) and `skill_tree_engine.lua` (the cocos2d-x calls).
- The safety timer is a fixed 480 frames: the client cannot read a section's length at runtime.
- Every `Hit` calls `anchorAllCall` with `num = 1` and amounts the runner computes (even split, or by `share`; the last hit carries the remainder and the heals), so even and weighted splits share one path.
- `Hit.mode` is the `bao` mode (0, 1 or 2; default 2 as in Iron Man's anchors).
- `Effect` and `Particle` require `frames` and take `layer` `up` (default), `battle` or `down`; effects are created looping and removed by the runner, because `createEffectAnim` without looping removes its parent.
- A `Flash` node (white flash through `m_colorLayer`, the `baiping` anchor's effect) replaces the white `Effect` of 3830.
- `Wait`, `Anim`, `Move`, `Dim` and `Camera` take time; `Hit`, `Flash`, `Effect`, `Particle` and `Shake` are instant.
- `Anim.rhythm` may be 0 to hold a frame, as the old skills do with `qianjin`.
- Skip is detected by polling `scene.m_clickFlag` every 0.1 s; it undoes the screen state without calling `skillOver`.

## Risks

- `Camera` moves the battle layers that also hold damage labels and other units; scaling around a point must be undone exactly, so the undo stores and restores the original scale and position.
- Particle `.plist` files the APK ships are few; the pilot uses ones already present (`particle_fly_up.plist`) or ships one with the patch.
- Lua 5.1 on the device is the engine's; the runner avoids `goto`, integer division and other post-5.1 syntax.
