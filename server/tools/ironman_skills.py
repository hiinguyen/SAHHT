"""Iron Man's redesigned skill set, built from the AI sheets of `tools.ironman_skill_sheets`.

    python3 -m tools.ironman_skills build/ironman_skills build/ironman_skills_sprites \\
        --parts build/ironman_new/ironman [--only gongji4]

It replaces three sections of `ironman.swf.sam`, each with many more drawn poses than the old ones
(about 6 per second against 2):

    gongji2  skill 1, Repulsor Xung Kich: dash, charge a palm blast, sustained beam (64 frames)
    gongji3  skill 2, nano armor counter: armor flare, answer with a chest beam (31 frames)
    gongji4  skill 3, ultimate: fly up, call a missile rain from the sky at 45 degrees (65 frames)

Every section keeps its length and its old anchors (sounds, `bao` damage ticks, `beiji`), so the Lua
scripts and the battle engine need no change. The ultimate adds `shock_screen` anchors so the screen
trembles through the rain. Writes `<out>/ironman.swf.sam`, `<out>/parts/`, `<out>/new_frames.json`
and one `preview_<section>.gif` plus `sheet_<section>.png` per section.
"""

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

from PIL import Image

from tools import art_kit, sam, sam_author as au, sam_render, skill_sprites
from tools.ironman_nano_skills import SHADOW_DEPTH, Stage, add_shadow, add_sprites, anchors, ramp

SECTIONS = ("gongji2", "gongji3", "gongji4")
SHOCK = '{"type":"shock_screen"}'
FADE = 2                    # frames a pose takes to appear on top of the previous one
WINDOW = (-360, -520, 1020, 300)

# display list slots (the idle body uses the low ones) and draw order
POSE_BASE = 300
MISSILE_BASE, SMALL_BASE, BIG_BASE = 330, 370, 395
CHUNK_BASE, DUST_BASE, CRACK_BASE, PUFF_BASE = 410, 450, 465, 480
FX_BASE, DIM_DEPTH = 500, 520
Z_DIM, Z_RAIN, Z_HERO, Z_CRACK, Z_MISSILE, Z_EXPLOSION, Z_CHUNK, Z_DUST, Z_BEAM = 1, 60, 100, 110, 200, 300, 320, 340, 210

ENEMY_X = 430               # where the old skills hit: the middle of the enemy line, from the hero


class Pool:
    """Hands out display list slots so that two sprites alive at the same time never share one."""

    def __init__(self, base: int, count: int):
        self.base, self.busy = base, [0] * count

    def take(self, start: int, end: int) -> int:
        for index, until in enumerate(self.busy):
            if until <= start:
                self.busy[index] = end + 1
                return self.base + index
        raise SystemExit("pool at %d is full at frame %d" % (self.base, start))


class Scene:
    """What every skill builder shares: the timeline, the stage and the idle body's frames."""

    def __init__(self, timeline, stage, idle_frames, flame_depths, old_anchors):
        self.timeline, self.stage, self.idle_frames = timeline, stage, idle_frames
        self.flame_depths, self.old_anchors = flame_depths, old_anchors
        self.length = len(timeline)

    @property
    def x(self):
        return self.stage.x

    @property
    def ground(self):
        return self.stage.ground

    def draw(self, frame, depth, z, name, x, y, scale=1.0, rot=0.0, value=256, sy=None):
        self.stage.draw(self.timeline, frame, depth, z, name, x, y, scale, rot, int(round(value)), sy)

    def draw_pose(self, frame, depth, z, name, x, y, value=256):
        self.stage.draw(self.timeline, frame, depth, z, name, x, y, self.stage.scale, 0.0, int(round(value)),
                        self.stage.scale)

    def idle(self, fade_in=3, fade_out=4):
        """The normal stance fades out into the first pose and back in from the last one."""
        for frame in range(self.length):
            if frame < fade_in:
                value = 256 * (1 - frame / fade_in)
            elif frame >= self.length - fade_out:
                value = 256 * (frame - (self.length - fade_out) + 1) / fade_out
            else:
                continue
            if value <= 2:
                continue
            for depth, (char_id, z, matrix, color) in self.idle_frames[frame % len(self.idle_frames)].items():
                if depth != SHADOW_DEPTH:
                    self.timeline.set_item(frame, depth, au.Item(char_id, z, au.from_tag(matrix), round(value), color))

    def flame(self, lift: Callable[[int], float]):
        """The jet flame of the idle body, kept under the feet while the hero is in the air."""
        for frame in range(self.length):
            rise = lift(frame)
            if rise > -4:
                continue
            for depth in self.flame_depths:
                item = self.idle_frames[frame % len(self.idle_frames)].get(depth)
                if item is None:
                    continue
                char_id, z, matrix, color = item
                moved = au.compose(au.make(0, rise), au.from_tag(matrix))
                self.timeline.set_item(frame, depth, au.Item(char_id, z, moved, au.OPAQUE, color))

    def shadow(self, lift):
        add_shadow(self.timeline, dict(self.idle_frames[0]), self.stage, lift)

    def poses(self, skill: str, schedule: Sequence[Tuple[int, int]], position: Callable[[int], Tuple[float, float]]):
        """Each pose fades in over the previous one and stays opaque until the next one is solid, so
        the body is never see-through. `position(frame)` is the feet's offset from the idle spot."""
        for index, (number, start) in enumerate(schedule):
            end = schedule[index + 1][1] + FADE if index + 1 < len(schedule) else self.length
            for frame in range(start, min(end, self.length)):
                value = min(256, 256 * (frame - start + 1) / FADE) if index else 256
                dx, dy = position(frame)
                self.draw_pose(frame, POSE_BASE + index, Z_HERO + index, "%s_%02d" % (skill, number),
                               self.x + dx, self.ground + dy, value)

    def sequence(self, depth, z, names, start, x, y, scale, durations, rot=0.0, value=256, until=None):
        """Sprites played one after another, `durations` frames each, cut at the end of the section."""
        until = self.length if until is None else until
        frame = start
        for name, duration in zip(names, durations):
            for _ in range(duration):
                if frame < until:
                    self.draw(frame, depth, z, name, x, y, scale, rot, value)
                frame += 1

    def finish(self, frames: int = 3):
        """Fade everything that is not the idle body over the last frames and clear it from the last one,
        so no pose or effect stays in the display list after the section ends."""
        keep = set(self.idle_frames[0]) | {SHADOW_DEPTH}
        for back in range(frames):
            frame = self.length - 1 - back
            share = back / frames
            for depth in [d for d in self.timeline.frames[frame] if d not in keep]:
                item = self.timeline.frames[frame][depth]
                if share <= 0:
                    del self.timeline.frames[frame][depth]
                else:
                    self.timeline.frames[frame][depth] = au.Item(item.char_id, item.z, item.matrix,
                                                                 int(item.alpha * share), item.color)

    def keep_anchors(self, extra_shock: Sequence[int] = ()):
        shocked = {frame for frame, text in self.old_anchors if "shock_screen" in text}
        for frame, text in self.old_anchors:
            self.timeline.anchor(frame, text)
        for frame in extra_shock:
            if frame not in shocked and frame < self.length:
                self.timeline.anchor(frame, SHOCK)


def fit(durations: Sequence[int], available: int) -> List[int]:
    """The durations, squeezed to one frame each when they would run past the section."""
    return list(durations) if sum(durations) <= available else [1] * len(durations)


# --------------------------------------------------------------------------------------------------
# skill 3: the missile rain (gongji4, 65 frames; damage ticks on 50, 53, 56)

RAIN_DIRECTION = 45.0       # degrees below the horizon, falling toward the enemy line
FLIGHT = 8                  # frames a missile is on screen
SPEED = 64.0                # pixels per frame on each axis
# (landing frame, x from the hero, y from the ground line, heavy). The heavy ones land two frames
# before the damage ticks so each burst peaks on its tick.
RAIN = [(42, 500, 20, 0), (43, 380, -30, 0), (44, 760, 10, 0), (45, 560, -40, 0), (46, 840, 30, 0),
        (47, 420, 10, 0), (48, 340, 0, 1), (49, 720, -30, 0), (50, 360, 30, 0), (51, 640, 25, 1),
        (52, 830, 0, 0), (53, 300, -40, 0), (54, 480, -15, 1), (55, 590, 40, 0), (56, 740, -20, 0),
        (57, 400, 20, 0), (58, 800, 30, 0), (59, 520, -30, 0), (60, 660, 10, 0), (61, 340, 0, 0)]
SMALL_BOOM = (1, 1, 1, 1, 2, 2, 2, 2)
BIG_BOOM = (1, 1, 1, 2, 2, 2, 2, 2)
CHUNKS = ((-9, 30), (4, 38), (12, 26))            # (sideways speed, upward speed) of the debris

POSES_S3 = [(1, 0), (2, 4), (3, 8), (4, 11), (5, 15), (6, 19), (7, 23), (8, 27), (9, 33), (10, 36), (11, 39),
            (12, 43), (13, 50), (14, 55), (15, 58), (16, 61)]
LIFT_S3 = ramp([(0, 0), (8, 0), (11, -60), (15, -170), (20, -190), (52, -190), (64, 0)])
DIM_S3 = ramp([(0, 0), (22, 0), (40, 120), (58, 120), (64, 0)])
SHAKE_S3 = (44, 47, 50, 53, 56, 59, 62)


def _missile_pools():
    return {"missile": Pool(MISSILE_BASE, 24), "small": Pool(SMALL_BASE, 12), "big": Pool(BIG_BASE, 4),
            "chunk": Pool(CHUNK_BASE, 40), "dust": Pool(DUST_BASE, 12), "crack": Pool(CRACK_BASE, 8)}


def _fall(scene, pools, land, x, y, heavy):
    """One missile diving at 45 degrees onto (x, y), then its burst, debris, dust and crack."""
    ix, iy = scene.x + x, scene.ground + y
    name, size = ("msl_a", 0.7) if heavy or land % 2 else ("msl_b", 0.85)
    first = land - FLIGHT
    depth = pools["missile"].take(first, land)
    slope = math.tan(math.radians(RAIN_DIRECTION))
    for frame in range(max(first, 0), land + 1):
        back = (land - frame) * SPEED
        scene.draw(frame, depth, Z_RAIN, name, ix - back, iy - back * slope, size, RAIN_DIRECTION)
    boom, scale = (BIG_BOOM, 0.8) if heavy else (SMALL_BOOM, 0.7)
    durations = fit(boom, scene.length - land)
    names = ["%s_%d" % ("xb" if heavy else "xs", n) for n in range(1, 9)]
    pool = pools["big" if heavy else "small"]
    scene.sequence(pool.take(land, land + sum(durations)), Z_EXPLOSION, names, land, ix, iy + 6, scale, durations)
    for index, (side, rise) in enumerate(CHUNKS[:3 if heavy else 2]):
        _chunk(scene, pools["chunk"], land, ix, iy, side * (1 if x > 500 else -1) * (1 + 0.2 * index), rise, index)
    if heavy:
        _dust_and_crack(scene, pools, land, ix, iy)


def _chunk(scene, pool, land, ix, iy, side, rise, index):
    life = 11
    depth = pool.take(land, land + life)
    name = "chunk_%d" % (1 + (land + index) % 4)
    for step in range(life):
        frame = land + step
        if frame >= scene.length:
            break
        fade = 256 if step < life - 3 else 256 * (life - step) / 3
        scene.draw(frame, depth, Z_CHUNK, name, ix + side * step, iy - 20 - rise * step * 0.55 + 2.6 * step * step,
                   0.9, 40 * step * (1 if side > 0 else -1), fade)


def _dust_and_crack(scene, pools, land, ix, iy):
    life = min(12, scene.length - land - 1)
    depth = pools["dust"].take(land + 1, land + life)
    for step in range(life):
        scene.draw(land + 1 + step, depth, Z_DUST, "dust_%d" % (1 + land % 2), ix + 4 * step, iy - 30 - 2 * step,
                   0.7 + 0.07 * step, 0.0, 200 * (1 - step / life))
    depth = pools["crack"].take(land + 1, land + life)
    for step in range(life):
        scene.draw(land + 1 + step, depth, Z_CRACK, "crack_%d" % (1 + land % 2), ix, iy + 4,
                   0.9, 0.0, 256 * (1 - step / life))


def _launch(scene, pools):
    """Frames 34-42: both shoulder pods flash and six missiles streak up out of the screen."""
    for pod, side in enumerate((-46, 40)):
        px, py = scene.x + side, scene.ground + LIFT_S3(35) - 130
        scene.sequence(PUFF_BASE + pod, Z_MISSILE + 5, ["puff_%d" % n for n in range(1, 5)], 34 + pod, px, py,
                       0.85, (1, 1, 2, 2))
    for index in range(6):
        start = 35 + index
        depth = pools["missile"].take(start, start + 6)
        pod = (-46, 40)[index % 2]
        for step in range(7):
            frame = start + step
            scene.draw(frame, depth, Z_MISSILE, "msl_b", scene.x + pod + 14 * step * (1 if pod > 0 else -0.4),
                       scene.ground + LIFT_S3(frame) - 130 - 80 * step, 0.8, -75 if pod > 0 else -100,
                       256 if step < 5 else 128)


def _charge_glow(scene):
    for frame in range(22, 35):
        pulse = 0.55 + 0.35 * (frame - 22) / 12 + 0.08 * math.sin(frame * 1.6)
        scene.draw(frame, FX_BASE, Z_MISSILE + 8, "uni_3", scene.x + 8, scene.ground + LIFT_S3(frame) - 98,
                   0.4 * pulse, 0.0, 150 if frame < 33 else 70)


def _sky_dim(scene):
    for frame in range(scene.length):
        value = DIM_S3(frame)
        if value > 2:
            scene.draw(frame, DIM_DEPTH, Z_DIM, "dim", scene.x + 300, scene.ground - 220, 34.0, 0.0, value, sy=22.0)


def _gongji4(scene):
    lift = LIFT_S3
    scene.idle()
    scene.shadow(lift)
    scene.flame(lift)
    scene.poses("s3", POSES_S3, lambda frame: (0.0, lift(frame)))
    _sky_dim(scene)
    _charge_glow(scene)
    pools = _missile_pools()
    _launch(scene, pools)
    for land, x, y, heavy in RAIN:
        _fall(scene, pools, land, x, y, heavy)
    scene.keep_anchors(SHAKE_S3)
    scene.finish()


# --------------------------------------------------------------------------------------------------
# skill 1: dash, charge and a sustained repulsor beam (gongji2, 64 frames; damage ticks 32 to 55)

POSES_S1 = [(1, 0), (2, 3), (3, 6), (4, 9), (5, 12), (6, 16), (7, 20), (8, 24), (9, 28), (10, 33), (11, 38),
            (12, 43), (13, 48), (14, 56), (15, 59), (16, 62)]
SLIDE_S1 = ramp([(0, 0), (3, 25), (6, 60), (10, 80), (55, 80), (63, 0)])
TICKS_S1 = tuple(range(32, 56, 4)) + (55,)
BEAM_FIRST, BEAM_LAST = 28, 56


def _palm(scene, frame):
    return scene.x + SLIDE_S1(frame) + 78, scene.ground - 108


def _charge_s1(scene):
    for start, stop, name, size in ((12, 17, "rep_1", 1.0), (17, 22, "rep_2", 1.0), (22, BEAM_FIRST, "rep_3", 0.8)):
        for frame in range(start, stop):
            x, y = _palm(scene, frame)
            grow = 0.7 + 0.3 * (frame - start) / (stop - start)
            scene.draw(frame, FX_BASE, Z_BEAM + 5, name, x + 12, y + 8, 0.6 * size * grow, 12 * frame, 230)


def _beam_s1(scene):
    for frame in range(BEAM_FIRST, BEAM_LAST + 1):
        x, y = _palm(scene, frame)
        grow = min(1.0, (frame - BEAM_FIRST + 1) / 3)
        fade = 256 if frame < BEAM_LAST - 1 else 256 * (BEAM_LAST + 1 - frame) / 2
        length = (scene.x + 1250 - x) * grow
        pulse = 1.0 + 0.10 * math.sin(frame * 1.7) + 0.06 * math.sin(frame * 4.1)
        beam = scene.stage.sprite("rep_5")
        scene.draw(frame, FX_BASE + 1, Z_BEAM, "rep_5", x, y, length / beam[1], 0.0, fade,
                   sy=64 * pulse / beam[2])
        scene.draw(frame, FX_BASE + 2, Z_BEAM + 6, "rep_3", x + 8, y, 0.42 + 0.06 * math.sin(frame * 2.1), 0.0, fade)
    for index, start in enumerate(range(BEAM_FIRST + 2, BEAM_LAST - 4, 3)):
        depth = FX_BASE + 3 + index % 2
        for step in range(6):
            x, y = _palm(scene, start)
            scene.draw(start + step, depth, Z_BEAM + 2, "rep_4", x + 40 + 150 * step, y, 0.9, 0.0, 230)


def _impacts_s1(scene):
    y = scene.ground - 112
    for frame in range(31, BEAM_LAST):
        scene.draw(frame, FX_BASE + 6, Z_EXPLOSION, "rep_6", scene.x + ENEMY_X, y, 0.55 + 0.08 * math.sin(frame * 2.3),
                   0.0, 150)
    for tick in TICKS_S1:
        scene.sequence(FX_BASE + 7, Z_EXPLOSION + 1, ("rep_6", "rep_7", "rep_8"), tick - 1, scene.x + ENEMY_X + 20, y,
                       0.9, (1, 1, 2), until=BEAM_LAST + 1)


def _gongji2(scene):
    scene.idle(fade_in=3, fade_out=3)
    scene.shadow(lambda frame: 0)
    scene.poses("s1", POSES_S1, lambda frame: (SLIDE_S1(frame), 0.0))
    _charge_s1(scene)
    _beam_s1(scene)
    _impacts_s1(scene)
    scene.keep_anchors()
    scene.finish()


# --------------------------------------------------------------------------------------------------
# skill 2: armor reaction, then a chest beam at the attacker (gongji3, 31 frames)

POSES_S2 = [(1, 0), (2, 3), (3, 7), (4, 10), (5, 14), (6, 18), (7, 22), (8, 26)]


def _gongji3(scene):
    scene.idle(fade_in=2, fade_out=3)
    scene.shadow(lambda frame: 0)
    scene.poses("s2", POSES_S2, lambda frame: (0.0, 0.0))
    chest = (scene.x + 10, scene.ground - 104)
    flare = ramp([(1, 0), (3, 110), (7, 90), (10, 0)])
    for frame in range(1, 10):
        scene.draw(frame, FX_BASE, Z_MISSILE + 8, "uni_8", scene.x, scene.ground - 96, 1.05 + 0.03 * frame, 0.0,
                   flare(frame))
    for start, stop, name in ((8, 11, "uni_1"), (11, 14, "uni_2"), (14, 16, "uni_3")):
        for frame in range(start, stop):
            scene.draw(frame, FX_BASE + 1, Z_BEAM + 5, name, chest[0], chest[1], 0.45 + 0.05 * (frame - start), 0.0, 220)
    last = 25
    for frame in range(14, last + 1):
        grow = min(1.0, (frame - 13) / 2)
        fade = 256 if frame < last - 1 else 256 * (last + 1 - frame) / 2
        length = (scene.x + 480 - chest[0]) * grow
        name = "uni_5" if frame < 19 else "uni_6"
        beam = scene.stage.sprite(name)
        pulse = 1.0 + 0.1 * math.sin(frame * 2.0)
        scene.draw(frame, FX_BASE + 2, Z_BEAM, name, chest[0], chest[1], length / beam[1], 0.0, fade,
                   sy=95 * pulse / beam[2])
    for frame in range(16, last + 1):
        scene.draw(frame, FX_BASE + 3, Z_EXPLOSION, "uni_7", scene.x + ENEMY_X, chest[1] - 8,
                   0.7 + 0.08 * math.sin(frame * 2.2), 0.0, 230 if frame < last - 1 else 120)
    scene.keep_anchors()
    scene.finish()


BUILDERS = {"gongji2": _gongji2, "gongji3": _gongji3, "gongji4": _gongji4}


def build(animation: sam.Sam, sprites: Dict[str, tuple], parts_dir: Path, supersample: float,
          only: str = None) -> sam.Sam:
    """The animation with the requested sections replaced."""
    box = tuple(value - sam_render.PAD for value in skill_sprites.idle_box(parts_dir))
    stage = Stage(box, sprites, supersample, animation.images())
    displays = list(sam_render.frame_states(animation))
    first_idle, last_idle = animation.sections()["daiji"]
    idle_frames = displays[first_idle:last_idle + 1]
    body = art_kit.body_parts("ironman", parts_dir)
    names = animation.images()
    flame_depths = [depth for depth, item in idle_frames[0].items()
                    if depth != SHADOW_DEPTH and names[item[0]] not in body]
    for label in SECTIONS:
        if only and label != only:
            continue
        first, last = animation.sections()[label]
        length = last - first + 1
        timeline = au.Timeline(length)
        scene = Scene(timeline, stage, idle_frames, flame_depths, anchors(animation, label))
        BUILDERS[label](scene)
        tags = au.compile_section(label, timeline, initial_depths=displays[first - 1])
        if au.frame_count(tags) != length:
            raise SystemExit("%s length changed: %d != %d" % (label, au.frame_count(tags), length))
        animation = au.replace_section(animation, label, tags)
        displays = list(sam_render.frame_states(animation))     # the next section follows this new one
    return animation


def previews(animation: sam.Sam, out: Path, parts: Path, scale: float, only: str = None):
    for label in SECTIONS:
        if only and label != only:
            continue
        frames = sam_render.render_frames(animation, label, parts, scale, window=WINDOW)
        sam_render.save_gif(frames, animation.tags[0].fps, out / ("preview_%s.gif" % label))
        sampled = [frames[round(i * (len(frames) - 1) / 5)] for i in range(6)]
        width, height = sampled[0].size
        sheet = Image.new("RGB", (width * 3, height * 2), "black")
        for index, frame in enumerate(sampled):
            sheet.paste(frame, ((index % 3) * width, (index // 3) * height))
        sheet.save(out / ("sheet_%s.png" % label))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--sprites", type=Path, default=Path("build/ironman_skills_sprites"))
    ap.add_argument("--parts", type=Path, default=Path("build/ironman_new/ironman"),
                    help="folder of the hero's part PNGs")
    ap.add_argument("--only", choices=SECTIONS)
    ap.add_argument("--scale", type=float, default=0.5)
    args = ap.parse_args(argv)
    shipped = sam.load(str(sam_render.ANIM_DIR / "ironman.swf.sam"))
    out_parts = args.out / "parts"
    prepared, sprites = add_sprites(shipped, args.sprites, args.parts, out_parts)
    supersample = json.loads((args.sprites / "sprites.json").read_text()).get("pose_supersample", 1.5)
    animation = build(prepared, sprites, args.parts, supersample, args.only)
    args.out.mkdir(parents=True, exist_ok=True)
    sam.save(animation, str(args.out / "ironman.swf.sam"))
    (args.out / "new_frames.json").write_text(json.dumps({name: sprite[4] for name, sprite in sprites.items()}, indent=1))
    previews(animation, args.out, out_parts, args.scale, args.only)
    print(json.dumps({"out": str(args.out), "frames": animation.frame_count()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
