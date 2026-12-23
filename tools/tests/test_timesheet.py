import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import timesheet  # noqa: E402


class Times(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "work/v1"
        (self.home / "full-A").mkdir(parents=True)
        (self.home / "run.json").write_text("{}", encoding="utf8")
        patch = mock.patch.object(timesheet, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def test_it_finds_the_video_a_command_is_about(self):
        for words in (["work/v1"], ["work/v1/full-A", "--changed"], [str(self.home / "full-A")], ["status", "v1", "--json"]):
            self.assertEqual(timesheet.home_of(words), self.home, words)
        for words in ([], ["--json"], ["status", "other"], ["work/other"], ["work"], [str(self.root)]):
            self.assertIsNone(timesheet.home_of(words), words)

    def test_a_run_leaves_its_begin_and_its_end(self):
        with mock.patch.object(timesheet.atexit, "register") as register:
            end = timesheet.start(["tools/stills.py", "work/v1/full-A", "--changed"])
        register.assert_called_once_with(end)
        self.assertEqual(timesheet.summary(timesheet.read(self.home)), None)
        end()
        run, = timesheet.read(self.home)
        self.assertEqual(run["cmd"], "stills")
        self.assertGreaterEqual(run["end"], run["begin"])

    def test_trouble_never_reaches_the_command(self):
        with mock.patch.object(timesheet, "append", side_effect=OSError("disk full")):
            self.assertIsNone(timesheet.start(["stills.py", "work/v1"]))
        with mock.patch.dict("os.environ", CLAUDE_EDIT_TIMES="0"):
            self.assertIsNone(timesheet.start(["stills.py", "work/v1"]))
        self.assertFalse((self.home / timesheet.NAME).exists())

    def test_many_at_once_lose_no_line(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import timesheet\n"
                "for i in range(50): timesheet.append(sys.argv[2], {'id': f'{sys.argv[3]}-{i}', 'begin': i})")
        path = self.home / timesheet.NAME
        jobs = [subprocess.Popen([sys.executable, "-c", code, str(ROOT / "tools"), str(path), str(n)]) for n in range(8)]
        self.assertEqual([j.wait() for j in jobs], [0] * 8)
        self.assertEqual(len(timesheet.read(self.home)), 400)

    def test_the_sum(self):
        rows = [("a", "stills", "x", 0, 10), ("b", "stills", "x", 5, 20), ("c", "render_slices", "v1 --rev v1", 30, 90),
                ("d", "render_slices", "v1 --warm A", 30, 40), ("e", "stills", "x", 90 + 3600, 90 + 3610), ("f", "stills", "x", 3700, None)]
        with open(self.home / timesheet.NAME, "w", encoding="utf8") as file:
            for key, cmd, args, begin, end in rows:
                file.write(json.dumps({"id": key, "cmd": cmd, "args": args, "begin": begin}) + "\n")
                if end is not None:
                    file.write(json.dumps({"id": key, "end": end}) + "\n")
            file.write("{half a li\n")
        got = timesheet.summary(timesheet.read(self.home))
        by = {r["what"]: r for r in got["rows"]}
        self.assertEqual((by["stills"]["clock"], by["stills"]["sum"], by["stills"]["runs"]), (30, 35, 3))
        self.assertEqual((by["render"]["clock"], by["render ahead"]["clock"], got["open"]), (60, 10, 1))
        self.assertEqual((got["work"], len(got["pauses"])), (100, 1))


if __name__ == "__main__":
    unittest.main()
