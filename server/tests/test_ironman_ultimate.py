"""Iron Man's ultimate (skill 3830) stuns every enemy it hits, with no chance roll."""

import random
import unittest
from pathlib import Path

from sahht_server.battle import simulate
from sahht_server.handlers import ConfigCache
from sahht_server.skills import SkillBook

CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "decompiled" / "apk" / "assets" / "config"
ULTIMATE = 3830
ENEMIES = 5


@unittest.skipUnless((CONFIG_DIR / "skill_detail.config").is_file(), "needs the extracted APK configs")
class IronManUltimateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        configs = ConfigCache(CONFIG_DIR)
        book = SkillBook.load(configs)
        hero = configs.get("character_detail")["3800"]
        cls.skills = [(slot, book.skill(base)) for slot, base in book.hero_skills(hero)]

    def _unit(self, pos, hp, speed, skills):
        return {"pos": pos, "hp": hp, "patk": 300, "matk": 300, "def": 50, "speed": speed,
                "crit": 0, "hit": 100, "animation": "ironman", "race": 4, "skills": skills}

    def _frames_after_ultimate(self, seed):
        attacker = self._unit(0, 50000, 100, self.skills)
        defenders = [self._unit(100 + i, 99999, 10, []) for i in range(ENEMIES)]
        _, frames = simulate([attacker], defenders, rng=random.Random(seed),
                             script=lambda unit, skill, slot: "skill1")
        for index, frame in enumerate(frames):
            if frame["flag"] == "skill" and frame["param"].get("skillid") == ULTIMATE:
                return frame, frames[index + 1:]
        return None, []

    def test_every_enemy_is_stunned_whatever_the_dice_say(self):
        cast = 0
        for seed in range(12):
            with self.subTest(seed=seed):
                frame, after = self._frames_after_ultimate(seed)
                if frame is None:
                    continue
                cast += 1
                hit = set(frame["param"]["des"])
                self.assertEqual(len(hit), ENEMIES)
                stunned = {f["param"]["src"] for f in after
                           if f["flag"] == "status" and ["ctl_stun", 1] in f["param"]["icons"]}
                self.assertEqual(stunned, hit)
        self.assertGreater(cast, 0, "the ultimate never fired in 12 battles")


if __name__ == "__main__":
    unittest.main()
