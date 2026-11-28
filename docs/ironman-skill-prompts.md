# Art brief: Iron Man's new skill set (nano armor look)

The look is the white and blue chibi armor of `docs/art-brief.md`.
This brief is the text to give an image AI for the three skills.
Every prompt is under 2000 characters, the limit of the local flow-image-api wrapper.

## The three skills

| Slot | Skill | Client section | Length | Hit anchors | Look |
|---|---|---|---|---|---|
| 1 | Repulsor Xung Kich | `gongji2` | 64 frames | damage ticks about every 4 frames from frame 32 to 55 | dash, charge a palm blast, sustained repulsor beam |
| 2 | Giap Nano Phan Ung (counter) | `gongji3` | 31 frames | hit sounds at 18-24 | armor flare, answer with a chest beam |
| 3 | Mua Ten Lua Tam Nhiet (ultimate) | `gongji4` | 65 frames | `bao` at 50, 53, 56 and `shock_screen` at 50, 53 | fly up, spread the arms and hold, missiles fall from the sky at 45 degrees |

Every section keeps its old length and anchors, so the Lua scripts and the battle engine need no change.
The game plays at 24 frames per second.

## Smoother motion

The section length is fixed by the Lua script, so the motion gets denser inside it.
The first plan drew 6 key poses per skill, about 2.2 poses per second on the ultimate.
This plan draws 16 poses for skill 1 and skill 3 and 8 for skill 2, about 6 drawn poses per second.
The build script moves between neighbours with squash, stretch and a short crossfade, one step per frame.
Every effect is a strip of 8 frames, not one still.

## Skill 3 timeline (frames of `gongji4`, 24 fps)

| Frames | Hero poses | Effects |
|---|---|---|
| 0-9 | 1-2 crouch, coil | thrust glow under the boots |
| 9-20 | 3-5 launch, rise, slow | thrust flame, ground dust |
| 20-52 | 6-8 open, spread, charge, then 7 and 8 take turns while the hero floats | the sky dims to about 45% black, a glow on the chest while he charges |
| 42-62 | 13-16 settle, close, descend, land | the rain: missiles enter from the upper left and dive to the lower right at 45 degrees, three waves, heavy impacts on frames 50, 53, 56, debris, dust, glowing ground cracks |
| 58-64 | 15-16 descend, land | the sky brightens again, last embers |

The hero does not point at the sky and no missile leaves his body: poses 9 to 12 of the second skill 3 sheet and the launch puffs are not used.

- The missile sprite is drawn horizontal, pointing right, with its trail to the left. The build script rotates it 45 degrees clockwise, so it falls from the upper left to the lower right onto the enemy line.
- Screen shake is the client's `shock_screen` anchor. The old section has it twice; the build script adds one every third frame from 44 to 62 so the screen trembles through the whole rain and kicks on the three heavy hits. How the client reacts to back to back anchors is not yet seen in the game.
- Every enemy is stunned for 1 round by this skill (server spec, no chance roll).

## Files to attach

- `design_ref.png`: the approved design (from the user).
- `pose_idle.png`: the new armor assembled in game proportions, from `tools.sam_render ironman daiji ... --parts build/ironman_new/ironman`.
- Second pose sheet of a skill: also attach the first sheet of that skill, so the character stays the same.

## Hero pose prompts

Size `1792x1024` (the wrapper returns 1376 x 768). Cells come out 344 x 384, tall enough for a standing chibi.
Skill 3 part 1:

```
CHARACTER: the chibi armored hero of the attached images, exactly his design: pearl-white and silver plates, royal blue panels, thick dark navy outline, glowing cyan visor, cyan triangular chest gem, two thin antennas on the helmet, dark grey gloves, big shoulder pods each with three orange-red missile tips. Chibi proportions (big head, small body). Same colors, outline weight and shading in every pose.

SKILL 3, part 1 of 2, the ultimate: he flies up and opens his shoulder pods to call a missile rain.

FORMAT: one image, a grid of 4 columns by 2 rows, exactly 8 poses, in time order row by row, left to right. Every pose is full body, faces right, same three-quarter view from slightly above, same scale, fully inside its own cell, never touching the cell edges or its neighbors. Consecutive poses are small steps of ONE continuous motion (body, head and arms change a little each step, never a jump), so they can be played as in-betweens. Flat light grey #C8C8C8 background only. Draw ONLY the armored body, no effects at all: no flames, beams, shields, sparks, glow outside the armor, motion lines. No ground, no shadow, no text, no frame lines, no watermark, keep the bottom right corner empty. Clean 2D game illustration, cel shading, strong highlights.

1. CROUCH: deep crouch, fists at his sides, knees bent.
2. COIL: lowest squash, head low, shoulders hunched, ready to spring.
3. LAUNCH: leaving the ground, knees still slightly bent, arms trailing down.
4. RISE: stretched long and vertical, legs together, arms along the body, head up.
5. SLOW: near the top, still vertical, arms starting to lift.
6. OPEN: floating, arms opening to the sides, shoulder pods unlatching.
7. SPREAD: arms wide, palms out, chest gem glowing bright, both shoulder pods fully open showing the missiles.
8. CHARGE: same, head tilted back to look at the sky, armor lights at their brightest.
```

Skill 3 part 2:

```
CHARACTER: the chibi armored hero of the attached images, exactly his design: pearl-white and silver plates, royal blue panels, thick dark navy outline, glowing cyan visor, cyan triangular chest gem, two thin antennas on the helmet, dark grey gloves, big shoulder pods each with three orange-red missile tips. Chibi proportions (big head, small body). Same colors, outline weight and shading in every pose.

SKILL 3, part 2 of 2: he commands the missile rain, then settles. Continue the motion of the first sheet (attached).

FORMAT: one image, a grid of 4 columns by 2 rows, exactly 8 poses, in time order row by row, left to right. Every pose is full body, faces right, same three-quarter view from slightly above, same scale, fully inside its own cell, never touching the cell edges or its neighbors. Consecutive poses are small steps of ONE continuous motion (body, head and arms change a little each step, never a jump), so they can be played as in-betweens. Flat light grey #C8C8C8 background only. Draw ONLY the armored body, no effects at all: no flames, beams, shields, sparks, glow outside the armor, motion lines. No ground, no shadow, no text, no frame lines, no watermark, keep the bottom right corner empty. Clean 2D game illustration, cel shading, strong highlights.

1. AIM: right arm rising to point at the upper left sky, left arm forward, pods open, leaning slightly back.
2. FIRE: both arms thrown up and back, torso arching in recoil, pods wide open.
3. RECOIL: arched back, head up, arms high, pods open.
4. COMMAND: right arm raised high pointing at the sky, left fist at his hip, chest gem pulsing.
5. HOLD: floating calm and confident, arms slightly out, pods still open.
6. CLOSE: arms coming down, pods closing, head level.
7. DESCEND: drifting down, pods closed, arms relaxed and slightly out.
8. LAND: nearly his neutral stance, one leg a little forward, relaxed.
```

Skill 1 part 1:

```
CHARACTER: the chibi armored hero of the attached images, exactly his design: pearl-white and silver plates, royal blue panels, thick dark navy outline, glowing cyan visor, cyan triangular chest gem, two thin antennas on the helmet, dark grey gloves, big shoulder pods each with three orange-red missile tips. Chibi proportions (big head, small body). Same colors, outline weight and shading in every pose.

SKILL 1, part 1 of 2: he dashes and charges a repulsor blast in his palm.

FORMAT: one image, a grid of 4 columns by 2 rows, exactly 8 poses, in time order row by row, left to right. Every pose is full body, faces right, same three-quarter view from slightly above, same scale, fully inside its own cell, never touching the cell edges or its neighbors. Consecutive poses are small steps of ONE continuous motion (body, head and arms change a little each step, never a jump), so they can be played as in-betweens. Flat light grey #C8C8C8 background only. Draw ONLY the armored body, no effects at all: no flames, beams, shields, sparks, glow outside the armor, motion lines. No ground, no shadow, no text, no frame lines, no watermark, keep the bottom right corner empty. Clean 2D game illustration, cel shading, strong highlights.

1. READY: light combat stance, knees bent, right palm opening forward.
2. DASH_A: leaning far forward in a fast dash, legs trailing.
3. DASH_B: dash at full stretch, body almost horizontal, arms back.
4. BRAKE: slowing, torso straightening, right arm drawing back.
5. CHARGE_A: planted, right palm raised in front of him, left arm balancing.
6. CHARGE_B: torso twisting back, palm still raised.
7. CHARGE_C: left hand bracing the right wrist.
8. AIM: both arms straight forward, palm toward the target, eyes locked.
```

Skill 1 part 2:

```
CHARACTER: the chibi armored hero of the attached images, exactly his design: pearl-white and silver plates, royal blue panels, thick dark navy outline, glowing cyan visor, cyan triangular chest gem, two thin antennas on the helmet, dark grey gloves, big shoulder pods each with three orange-red missile tips. Chibi proportions (big head, small body). Same colors, outline weight and shading in every pose.

SKILL 1, part 2 of 2: he fires a sustained repulsor beam and recovers. Continue the motion of the first sheet (attached).

FORMAT: one image, a grid of 4 columns by 2 rows, exactly 8 poses, in time order row by row, left to right. Every pose is full body, faces right, same three-quarter view from slightly above, same scale, fully inside its own cell, never touching the cell edges or its neighbors. Consecutive poses are small steps of ONE continuous motion (body, head and arms change a little each step, never a jump), so they can be played as in-betweens. Flat light grey #C8C8C8 background only. Draw ONLY the armored body, no effects at all: no flames, beams, shields, sparks, glow outside the armor, motion lines. No ground, no shadow, no text, no frame lines, no watermark, keep the bottom right corner empty. Clean 2D game illustration, cel shading, strong highlights.

1. FIRE_A: both arms straight forward, body pushed back by recoil, feet sliding.
2. FIRE_B: same, torso leaning back, strong recoil.
3. FIRE_C: same, braced low, arms straight.
4. FIRE_D: same, small shake, head down in effort.
5. FIRE_E: the last pulse, arms thrown forward, body stretched.
6. RECOVER_A: arms dropping, torso straightening.
7. RECOVER_B: shaking out one hand, standing up.
8. RETURN: back to a neutral stance.
```

Skill 2:

```
CHARACTER: the chibi armored hero of the attached images, exactly his design: pearl-white and silver plates, royal blue panels, thick dark navy outline, glowing cyan visor, cyan triangular chest gem, two thin antennas on the helmet, dark grey gloves, big shoulder pods each with three orange-red missile tips. Chibi proportions (big head, small body). Same colors, outline weight and shading in every pose.

SKILL 2, armor reaction, a counter: the armor flashes when hit and he answers with a chest beam.

FORMAT: one image, a grid of 4 columns by 2 rows, exactly 8 poses, in time order row by row, left to right. Every pose is full body, faces right, same three-quarter view from slightly above, same scale, fully inside its own cell, never touching the cell edges or its neighbors. Consecutive poses are small steps of ONE continuous motion (body, head and arms change a little each step, never a jump), so they can be played as in-betweens. Flat light grey #C8C8C8 background only. Draw ONLY the armored body, no effects at all: no flames, beams, shields, sparks, glow outside the armor, motion lines. No ground, no shadow, no text, no frame lines, no watermark, keep the bottom right corner empty. Clean 2D game illustration, cel shading, strong highlights.

1. BRACE: arms crossed in front of the face, knees bent.
2. FLARE: arms flung out wide, armor plates flaring open, head up.
3. TURN: bracing, torso turning toward the attacker, chest gem starting to glow.
4. CHARGE: standing tall, arms down and back, chest gem glowing very bright.
5. FIRE_A: chest thrust forward, head back, arms spread wide, chest gem bright.
6. FIRE_B: same, leaning back in recoil, feet apart.
7. EASE: gem dimming, arms coming forward, torso settling.
8. RETURN: back to a neutral stance.
```

## Effect prompts

Same size. The effects are keyed from the black, so no background removal is needed.

Missiles and launch puffs (skill 3):

```
Sheet for a missile rain. TOP ROW, two images side by side: a slim cruise missile seen from the side pointing to the RIGHT, white body with a royal blue band and small dark fins, an orange-red nose cone, a long bright orange-white exhaust flame and grey smoke trail streaming to the LEFT behind it. Straight horizontal. The second one is smaller and has a shorter trail. BOTTOM ROW, four images in time order: a launch puff (ONLY the effect, NO weapon, NO launcher, NO tube, nothing mechanical): (1) a bright white-orange muzzle flash, (2) the flash fading with a puff of grey smoke, (3) a billowing grey smoke cloud, (4) a thin drifting smoke wisp.

Pure black #000000 background (the effect is keyed from the black), nothing else, no text, no grid lines, no frame lines, no watermark. Painterly 2D game effects with bright hot cores, readable at small size on a phone. Every cell fully inside its area, not touching the edges.
```

Small explosion (skill 3, the light impacts between the heavy ones):

```
One small-to-medium ground explosion as 8 animation frames in a grid of 4 columns by 2 rows, in time order row by row. Side view, the ground at the bottom of each cell and the explosion sits on it. 1 small white-yellow flash. 2 fireball starting. 3 fireball expanding, orange and yellow. 4 the peak: a big orange fireball with a flat shock ring on the ground. 5 the fireball breaking up, dark smoke starting. 6 rising smoke with glowing embers. 7 thinning smoke. 8 a few last embers. Same scale and style in every frame.

Pure black #000000 background (the effect is keyed from the black), nothing else, no text, no grid lines, no frame lines, no watermark. Painterly 2D game effects with bright hot cores, readable at small size on a phone. Every cell fully inside its area, not touching the edges.
```

Heavy explosion (skill 3, the three screen-shaking hits):

```
One HEAVY ground explosion for a screen-shaking hit, as 8 animation frames in a grid of 4 columns by 2 rows, in time order row by row. Side view, the ground at the bottom of each cell, the explosion twice as tall and wide as a normal one. 1 blinding white flash with a thin shock ring. 2 a huge fireball bursting, flying rock chunks. 3 the peak: a giant orange-white fireball, a wide flat shock dome on the ground, debris flying. 4 the dome expanding, fireball turning red. 5 a dark mushroom of smoke rising, burning debris falling. 6 smoke and dust cloud spreading. 7 thinning dust, falling rubble. 8 a few last embers and dust. Same scale and style in every frame.

Pure black #000000 background (the effect is keyed from the black), nothing else, no text, no grid lines, no frame lines, no watermark. Painterly 2D game effects with bright hot cores, readable at small size on a phone. Every cell fully inside its area, not touching the edges.
```

Debris, dust and ground cracks (skill 3):

```
Sheet of falling-sky debris for a collapsing-sky effect, 4 columns by 2 rows. Top row: four different chunks of broken rock and burning rubble, each tumbling, lit orange on one side. Bottom row: two thick brown-grey dust clouds (billowing, soft), then two glowing orange cracks in the ground seen from the side, jagged, bright core, thin.

Pure black #000000 background (the effect is keyed from the black), nothing else, no text, no grid lines, no frame lines, no watermark. Painterly 2D game effects with bright hot cores, readable at small size on a phone. Every cell fully inside its area, not touching the edges.
```

Repulsor (skill 1):

```
Repulsor effect sheet, 4 columns by 2 rows, in time order row by row, for a palm-blast: 1 a tiny cyan-white glow ball. 2 the ball larger with small crackling arcs. 3 a large bright cyan-white energy ball with a white core and crackling blue lightning, with a ring around it. 4 a short thick energy pulse flying to the RIGHT, white core, cyan glow, horizontal. 5 a long horizontal cyan-white beam, bright core, soft glow, tapered ends, pointing right. 6 the beam hitting a target: a cyan-white impact flash with sparks. 7 the impact flash expanding into a ring with sparks. 8 fading sparks and thin smoke.

Pure black #000000 background (the effect is keyed from the black), nothing else, no text, no grid lines, no frame lines, no watermark. Painterly 2D game effects with bright hot cores, readable at small size on a phone. Every cell fully inside its area, not touching the edges.
```

Chest beam and nano shield (skill 2):

```
Chest beam effect sheet, 4 columns by 2 rows, in time order row by row: 1 a small bright cyan glow on a triangle (chest gem), 2 the glow larger with a ring, 3 a bright triangular lens flare with a cyan-white core, 4 the start of a wide horizontal cyan-white beam pointing RIGHT, fat at the left end, 5 the full horizontal beam, white core, cyan glow, long, 6 the beam thicker with crackling edges, 7 an impact burst of cyan-white light with sparks, 8 a hexagon-pattern cyan nano shield flash, round, fading at the edges.

Pure black #000000 background (the effect is keyed from the black), nothing else, no text, no grid lines, no frame lines, no watermark. Painterly 2D game effects with bright hot cores, readable at small size on a phone. Every cell fully inside its area, not touching the edges.
```

## Tips

- Generate each sheet 2 to 3 times and keep the best. Poses must look like the same character as `design_ref.png`.
- If the AI draws 6 or 9 poses, ask again: "exactly 8 poses, 4 columns by 2 rows".
- If a pose sheet shows beams, shields, sparks or flames, ask again: "draw only the armored body, no effects at all". Effects are separate sheets.
- If the AI draws the black background grey, ask again for pure black `#000000`.
- Poses are cut out of the grey and effects keyed from the black, like `tools/ironman_skill_kit.py` does; it must be extended from 6 poses on a 3 x 2 grid to 8 on a 4 x 2 grid and to two sheets per skill.
