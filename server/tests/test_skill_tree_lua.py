"""Runs the Lua tests of the skill tree runner under lua5.1 (the client's Lua version)."""

import os
import shutil
import subprocess
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
LUA = shutil.which("lua5.1")


def _lua_string(text):
    return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')


@unittest.skipIf(LUA is None, "lua5.1 is not installed")
class LuaRunnerTests(unittest.TestCase):
    def test_runner(self):
        env = dict(os.environ, LUA_PATH="%s/tools/client_lua/?.lua;%s/tests/lua/?.lua;;" % (SERVER, SERVER))
        result = subprocess.run([LUA, str(SERVER / "tests/lua/test_skill_tree.lua")], cwd=SERVER, env=env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok", result.stdout)

    def test_every_client_lua_file_compiles(self):
        for path in sorted((SERVER / "tools/client_lua").rglob("*.lua")):
            with self.subTest(path=path.name):
                code = "assert(loadfile(%s))" % _lua_string(str(path))
                result = subprocess.run([LUA, "-e", code], capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
