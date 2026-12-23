"""bp.run's `player` (blueprint and sky) under CLAUDE_EDIT_LOCK_TAIL: the lock is held while HyperFrames runs and at no other time.
Off, it is held from before the picture to after it, as before. Stand-ins for HyperFrames and for look_player.picture's CPU work; the lock is a folder of the test's own.

  python -m pytest tools/tests/test_look_lock_tail.py -q
"""
import os, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
REPO = TOOLS.parent
sys.path[:0] = [str(TOOLS), str(REPO / "templates" / "ivory" / "build_kit" / "looks" / "blueprint")]
import gpu_lock
import look_player
import bp


class Player(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (patch.object(gpu_lock, "LOCK", Path(tmp.name) / ".gpu-lock"), patch.object(gpu_lock, "WAITERS", Path(tmp.name) / ".gpu-lock-waiters"), patch.dict(os.environ, {}, clear=False)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop(gpu_lock.ENV, None)
        os.environ.pop("CLAUDE_EDIT_LOCK_TAIL", None)
        self.log = []

    def held(self):
        o = gpu_lock.owner()
        return bool(o and o.get("pid") == os.getpid())

    def player(self, *argv):
        def fake_hf(cmd, cwd):
            self.log.append((cmd.split()[0], self.held()))
            return 0

        def fake_picture(spec, out, hf, finish, names, turn):
            with turn():   # a draw of only what changed (look_partial.py) is a browser at work too
                self.log.append(("partial draw", self.held()))
            hf("snapshot --at 1", out)
            self.log.append(("cut", self.held()))
            hf("render -o x", out)
            self.log.append(("join and finish", self.held()))
            return Path(out) / "x.mp4"

        spec = types.SimpleNamespace(NAME="sky-test")
        with patch.object(bp, "hf", fake_hf), patch.object(look_player, "picture", fake_picture), patch.object(look_player, "load", lambda *a: self.log.append(("load", self.held()))):
            bp.run(spec, ["player", *argv], lambda s: Path(tempfile.gettempdir()), "sky")
        self.assertFalse(gpu_lock.LOCK.exists())
        return dict(self.log)

    def test_off_holds_it_through_the_whole_picture(self):
        seen = self.player()
        self.assertEqual(seen, {"partial draw": True, "snapshot": True, "cut": True, "render": True, "join and finish": True, "load": False})

    def test_on_holds_it_only_while_hyperframes_runs(self):
        os.environ["CLAUDE_EDIT_LOCK_TAIL"] = "1"
        seen = self.player("--partial", "b02")
        self.assertEqual(seen, {"partial draw": True, "snapshot": True, "cut": False, "render": True, "join and finish": False, "load": False})

    def test_on_still_refuses_beats_without_partial(self):
        os.environ["CLAUDE_EDIT_LOCK_TAIL"] = "1"
        with self.assertRaises(SystemExit):
            self.player("b02")


if __name__ == "__main__":
    unittest.main()
