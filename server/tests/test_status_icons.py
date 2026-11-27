"""Status-bar icon art: keys match what the server sends, files are validated, the client Lua parses."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from sahht_server import battle_art
from sahht_server.battle_unit import Buff, Dot, Unit
from tools import status_icons

LUA = Path(__file__).resolve().parents[1] / "tools" / "client_lua" / "status_bar.lua"


class StatusIconTests(unittest.TestCase):
    def test_every_key_the_server_can_send_has_a_slot_in_the_art_set(self):
        keys = set(status_icons.icon_keys())
        sent = {f"{g}_{d}" for g in list(battle_art.STAT_GLYPH.values()) + [battle_art.DEFAULT_GLYPH]
                for d in ("up", "down")}
        sent |= {f"ctl_{k}" for k in battle_art.CONTROL_ORDER} | {"dot_burn", "dot_bleed", "dot_poison"}
        sent |= {"barrier", "invincible", "immune"}
        self.assertEqual(sent, keys)

    def test_unit_keys_resolve_to_art_slots(self):
        unit = Unit(pos=0, base={"hp": 100}, hp=100)
        unit.controls = {"stun": 1}
        unit.dots = [Dot(key=1, kind="poison", amount=1, rounds=2)]
        unit.buffs = [Buff(key=1, stat="matk", value=-10, rounds=2), Buff(key=2, stat="luck", value=5, rounds=2)]
        keys = [key for key, _ in battle_art.status_icons(unit)]
        self.assertEqual(keys, ["ctl_stun", "dot_poison", "orb_down", "star_up"])
        self.assertTrue(set(keys) <= set(status_icons.icon_keys()))

    def test_load_art_returns_present_files_and_refuses_bad_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            art = Path(tmp)
            Image.new("RGBA", (72, 72)).save(art / "st_sword_up.png")
            self.assertEqual(set(status_icons.load_art(art)), {"sword_up"})
            Image.new("RGBA", (72, 40)).save(art / "st_sword_down.png")
            with self.assertRaises(ValueError):
                status_icons.load_art(art)
            Image.new("RGB", (72, 72)).save(art / "st_sword_down.png")
            with self.assertRaises(ValueError):
                status_icons.load_art(art)

    @unittest.skipUnless(subprocess.run(["which", "luac"], capture_output=True).returncode == 0, "luac missing")
    def test_client_lua_compiles(self):
        result = subprocess.run(["luac", "-p", str(LUA)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
