# Skill behavior trees in the client

Date: 2026-12-21.
Status: approved direction (approach A), spec awaiting review.

## Goal

A hero skill can be described as a tree of timed nodes (Sequence, Parallel, Wait, Anim, Move, Effect, Particle, Hit, Flash, Shake, Dim, Camera) that the client runs while the battle plays.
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

- `run(skill, bs, scene)` builds the engine, counts the tree's `Hit` nodes, registers the skill's anchor handler on the attacker, starts the root node and arms the safety timer.
  The tree is not validated on the device; `tools/skill_tree.py` does that before packing.
  If this setup throws, the runner logs it, stops the clock and calls `bs:skillOver()` once with `m_anchor_num` 0, so the damage still lands and the battle goes on.
- Nodes are tables `{kind, ...children, key = value}`; each kind has `start(node, ctx, done)` and calls `done()` exactly once.
  `Sequence` starts children one after the other; children that finish at once are started by a loop, not by nested calls, so any number of instant nodes in a row is safe.
  `Parallel` starts all and finishes when the last child finishes; leaves finish after their duration.
- All waiting goes through one frame clock (`skill_tree.newClock`), ticked by one scheduler entry of the engine.
  It follows `zcAnimNode::update` in `libjinqu.so`: each tick adds `dt`, and once the sum reaches the frame time (`anim_durition * action_rythm`, read on every tick) it advances one frame and drops the leftover.
  Tree frames therefore advance exactly like the attacker's section (two ticks per frame at 60 fps and normal speed), and a speed change applies on the next tick.
  Tweens (Move, Dim, Camera, Shake) get their length in seconds from the measured tick length; `performWithDelay` (wall time) is never used for timing, it runs ahead of the art.
- The same scheduler entry polls Skip (`scene.m_clickFlag`) on every tick.
- `ctx` carries `bs`, `scene`, the engine, the hurt values, the hit counter and the list of things to undo.

### Node kinds

This table matches `KINDS` in `server/tools/skill_tree.py`; a parameter marked (required) must be given, every other one has the default shown.
Frames are whole numbers (game frames, 1/24 s at rhythm 1 and normal speed, counted on the frame clock).
Points are `self` (the attacker), `target` (every target, or the attacker when there is none) and `center` (`m_attackCenterPosTable[3]`, else the screen center).
Offsets are `{x, y}` in 960x640 design units; x is multiplied by the attacker's camp.

| Kind | Parameters | Effect |
|---|---|---|
| `Sequence`, `Parallel` | children only | control flow; only these two kinds have children |
| `Wait` | `frames` (required) | delay |
| `Anim` | `section` (required), exactly one of `frames` and `untilEnd = true`, `rhythm` (0 or more, default 1) | `game_util:playSection` on the attacker with `setRhythm(rhythm * action_rythm)`; finishes after `frames` or when the section ends. `rhythm = 0` holds a frame and is refused with `untilEnd`. A rhythm below 1 does not run the art faster than one frame per render tick. |
| `Move` | `to` (`self` default, `home`, `target`, `screen`), `offset`, `frames` (default 0), `jump` (height, default 0) | `CCMoveTo` or `CCJumpTo` of the attacker; `home` is `m_realPos`, `target` the first attack slot, `screen` an absolute design point (x mirrored for camp -1); 0 frames jumps at once |
| `Effect` | `anim` (required), `at` (default `target`), `offset`, `layer` (`up` default, `battle`, `down`), `rhythm` (above 0, default 1), `frames` (required) | `game_util:createEffectAnim` looping, one per point, flipped for camp -1, added to `m_battle_up_layer`, `m_battle_layer` or `m_battle_down_layer`; removed after `frames` or at finish or Skip; instant |
| `Particle` | `file` (required, `.plist` name without extension), `at` (default `self`), `offset`, `layer`, `frames` (required) | `createParticleSystemQuad` at the first point; removed after `frames` or at finish or Skip; instant |
| `Hit` | `mode` (0, 1 or 2, default 2), `share` (above 0, given to every Hit or to none) | one `anchorAllCall` with a `bao` anchor of that mode (1 plays `shouji_1` on the target, 0 and 2 `shouji_2`, unless the skill has an attack effect, `bs.m_attack_effect`); instant |
| `Flash` | none | white flash through `m_colorLayer` (the `baiping` anchor's effect); instant |
| `Shake` | `strength` (px, above 0, default 10), `frames` (default 4), `times` (whole, 1 or more, default 2) | shakes the game scene like `shock_screen`; instant (the shake runs on while the tree goes on) |
| `Dim` | `alpha` (required, 0-255), `frames` (default 0) | fades a black layer under the units (`m_battle_layer`, z -100000) to `alpha`; removed at finish or Skip |
| `Camera` | `zoom` (required, above 0), `focus` (default `self`), `frames` (default 0) | scales and moves `m_battle_down_layer`, `m_battle_layer` and `m_battle_up_layer` together, keeping the focus point fixed on screen; restored at finish or Skip |

`Wait`, `Anim`, `Move`, `Dim` and `Camera` take time; `Hit`, `Flash`, `Effect`, `Particle` and `Shake` finish at once.

### Damage

- The number of `Hit` nodes in the tree becomes `bs.m_anchor_num`.
- The runner computes each hit's amount: `floor(total * share / sum of shares)` (share 1 when none is given), and the last hit fired carries the remainder, so the total is exact.
- Each `Hit` calls `anchorAllCall` with `num` = the hit count and `index` = the hits fired before it, so the client keeps one running-total label up to the last hit, checks death only on the last hit, and splits the frame's `attr_hurt` over the hits.
  `anchorAllCall` adds 1 to the index, then deals `floor(v / num)` before the last hit and `v - (num - 1) * floor(v / num)` on the last.
  The engine therefore passes `v = amount * num` before the last hit (the amounts there are whole) and `v = amount + (num - 1) * floor(amount)` on the last (`skill_tree.anchorAmounts`), and the client deals exactly the runner's amount on every hit.
  Heals (`m_add_object_table`, `m_addValueTable`) go with the last hit only, scaled the same way.
- The shares of one tree must cover every hit or none.
- `.sam` anchors still fire while a tree runs; the runner's handler passes only anchors whose `type` is `wav` and ignores `bao`, `beiji`, `shock_screen` and `baiping`, so damage, shakes and flashes come only from the tree.
- A tree with no `Hit` (Iron Man's 3820, a defensive skill) leaves `m_anchor_num` at 0, so `skillOver` applies the frame's values at the end, as the old path does.

### Finishing and cleanup

- The root's `done` calls `finish()`; the safety timer calls `finish()` too.
  `finish()` runs once (guard flag): it fires the remaining hits if any were skipped (so damage is never lost), undoes everything in the undo list (camera scale and position, dim layer, particles, effect nodes), then calls `bs:skillOver()`.
- The safety timer is a fixed 480 frames on the frame clock; the validator rejects trees longer than 432 frames.
- Skip (`m_clickFlag`) undoes the screen state, deals no damage and does not call `skillOver`, like the stock Skip.
- Undo entries use direct property resets, not tweens, so they also work after Skip has stopped every action.
- Every node callback checks the guard flag first, so a late timer after `finish()` does nothing.

### Validator (`server/tools/skill_tree.py`)

Python, standard library, run before packing:

- Parses the `tree` table out of a skill file with a small Lua-table reader (no Lua execution).
- Checks kinds and parameter names and types (`KINDS`), whole frames, exactly one of `frames` and `untilEnd` on `Anim` and no `untilEnd` with `rhythm = 0`, `share` completeness, `section` names against the animation's `.sam` labels, `anim` and `file` against the APK's assets, and the 432-frame limit (longest path through Sequence/Parallel).
- Prints the tree as an outline with start frames per node, like `research/tongsu/scripts/bt_print.py`.

### Files

| Path | What |
|---|---|
| `server/tools/client_lua/skill_effect/skill_tree.lua` | the runner (pure Lua, tested under `lua5.1`) |
| `server/tools/client_lua/skill_effect/skill_tree_engine.lua` | the engine: the cocos2d-x and battle-scene calls |
| `server/tools/client_lua/skill_effect/ironman/ironman_s1.lua`, `_s2.lua`, `_s3.lua` | Iron Man's three skills as trees |
| `server/tools/skill_tree.py` | validator and outline printer |
| `server/tools/patch_assets.py` | gains `--lua` pairs: encrypts a Lua source with the client key before replacing `assets/lua/<path>` |
| `server/tests/test_skill_tree.py` | validator tests |
| `server/tests/lua/test_skill_tree.lua` + `tests/test_skill_tree_lua.py` | runner tests under `lua5.1` with a fake battle skill and scene; skipped with a message when `lua5.1` is missing |

### Iron Man pilot trees

- 3810 Súng máy càn quét (`ironman_s1`): step in, `gongji2` with 7 hits spread over the burst, a light `Shake` on the last hit.
- 3820 Giáp sắt (`ironman_s2`): `gongji3` in place, `Particle` sparks on the hero, no `Hit`.
- 3830 Oanh tạc bom hạt nhân (`ironman_s3`): `Dim` to 150, `Camera` zoom 1.15 on the hero during the wind-up, step in, `gongji4` with 3 hits, a strong `Shake` and a `Flash` on the last hit, camera and dim back.
- No pilot uses `Effect`, so its looping creation, removal and camp -1 flip are not yet verified on a device.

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
  Superseded in the final review, see below.
- `Hit.mode` is the `bao` mode (0, 1 or 2; default 2 as in Iron Man's anchors).
- `Effect` and `Particle` require `frames` and take `layer` `up` (default), `battle` or `down`; effects are created looping and removed by the runner, because `createEffectAnim` without looping removes its parent.
- A `Flash` node (white flash through `m_colorLayer`, the `baiping` anchor's effect) replaces the white `Effect` of 3830.
- `Wait`, `Anim`, `Move`, `Dim` and `Camera` take time; `Hit`, `Flash`, `Effect`, `Particle` and `Shake` are instant.
- `Anim.rhythm` may be 0 to hold a frame, as the old skills do with `qianjin`.
- Skip is detected by polling `scene.m_clickFlag`; it undoes the screen state without calling `skillOver`.
  Planned every 0.1 s; changed during the emulator check, see below.

## Revisions after the emulator check and the final review

- Frame clock: tree time is counted in frames of a clock that follows `zcAnimNode::update` (one frame per render tick at most, leftover dropped), ticked by one scheduler entry; `performWithDelay` is no longer used for timing.
  On the emulator, wall-time waits made 3830's hits land before its missiles.
- Skip is polled on every tick of that same scheduler entry, not every 0.1 s.
- Hits pass the real hit count and index to `anchorAllCall`, with the amounts scaled so it deals exactly the runner's amounts (see Damage).
  With `num = 1`, the emulator showed the running-total label restart on every hit (-53, -106, -159, -212, then -53, -106, -160 on 3810), the death check ran on every hit and the frame's `attr_hurt` was dealt in full on every hit.
  The runner calls `engine.hit(amounts, mode, isLast, index, count)`.
- `Sequence` starts instant children in a loop: about 195 instant nodes in a row overflowed the C stack through nested `pcall`.
- The runner's setup is protected; a throw there ends the skill with one `skillOver`.
- The anchor handler passes only anchors whose `type` is `wav`.
- The validator wants whole frames and refuses `untilEnd` with `rhythm = 0`.

## Risks

- `Camera` moves the battle layers that also hold damage labels and other units; scaling around a point must be undone exactly, so the undo stores and restores the original scale and position.
- Particle `.plist` files the APK ships are few; the pilot uses ones already present (`particle_fly_up.plist`) or ships one with the patch.
- Lua 5.1 on the device is the engine's; the runner avoids `goto`, integer division and other post-5.1 syntax.
