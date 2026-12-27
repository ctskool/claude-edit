import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import edge_check  # noqa: E402


def row(name, first, frames, crop=None):
    return {"id": name, "start": first / 30, "end": (first + frames) / 30, "frame0": first, "frames": frames,
            "ff": {"src": "screen", "crop": crop or [0, 0, 320, 180], "t0": first / 30}}


class Edges(unittest.TestCase):
    """The recording is one picture for 60 frames, then another one: the change is on frame 60."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.tmp.name)
        (cls.home / "raw").mkdir()
        (cls.home / "full/tools").mkdir(parents=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=2", "-f", "lavfi", "-i",
                        "color=c=white:s=320x180:r=30:d=2", "-filter_complex", "[0][1]concat=n=2:v=1", "-c:v", "libx264", "-g", "30",
                        "-pix_fmt", "yuv420p", str(cls.home / "raw/cut.mp4")], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        for old in (self.home / "checks").glob(".edges-*"):
            old.unlink()

    def run_on(self, rows, clips=(), want=()):
        (self.home / "full/tools/slices.json").write_text(json.dumps(rows), "utf8")
        (self.home / "full/tools/clips.json").write_text(json.dumps(list(clips)), "utf8")
        return edge_check.check(self.home / "full", set(want))

    def test_a_scene_that_ends_on_the_change_is_clean(self):
        self.assertEqual(self.run_on([row("a", 20, 40), row("b", 60, 40, [0, 0, 160, 90])])[0], [])

    def test_stray_frames_at_the_end_and_at_the_start_are_counted(self):
        lines = self.run_on([row("late", 20, 42)])[0]
        self.assertEqual(len(lines), 1)
        self.assertIn("late: its last 2 frames", lines[0]["text"])
        self.assertIn("recording 2.000 s", lines[0]["text"])
        lines = self.run_on([row("early", 57, 40)])[0]
        self.assertIn("early: its first 3 frames", lines[0]["text"])

    def test_a_neighbour_that_carries_the_recording_on_is_no_cut(self):
        self.assertEqual(self.run_on([row("a", 20, 42), row("b", 62, 40)])[0], [])

    def test_stray_frames_that_look_like_the_other_side_are_no_flash(self):
        after = dict(row("b", 62, 40, [0, 0, 160, 90]))
        self.assertEqual(self.run_on([row("a", 20, 42), after])[0], [])                 # white already, and white goes on
        after["ff"] = dict(after["ff"], t0=0)
        self.assertEqual(len(self.run_on([row("a", 20, 42), after])[0]), 1)             # back to black: two white frames flash

    def test_both_sides_of_one_cut_are_one_line(self):
        after = dict(row("b", 62, 40), ff={"src": "screen", "crop": [0, 0, 160, 90], "t0": 58 / 30})
        found = self.run_on([row("a", 20, 42), after])[0]
        self.assertEqual((len(found), found[0]["strays"], len(found[0]["pairs"])), (1, [["before", 2], ["after", 2]], 1))

    def test_one_clip_that_ends_the_same_way_in_two_scenes_is_one_line(self):
        again = dict(row("again", 200, 42), ff={"src": "screen", "crop": [0, 0, 320, 180], "t0": 20 / 30})
        found = self.run_on([row("late", 20, 42), again])[0]
        self.assertEqual((len(found), len(found[0]["also"])), (1, 1))
        self.assertIn("also stand at a cut of again", found[0]["text"])

    def test_a_clip_on_a_designed_page_belongs_to_its_scene(self):
        page = {"id": "wall", "start": 0, "end": 2, "frame0": 0, "frames": 60, "pg": {}}
        clip = {"id": "wall-a-v", "src": "screen", "crop": [0, 0, 320, 180], "start": 20 / 30, "end": 61 / 30}
        self.assertIn("wall: its last 1 frame ", self.run_on([page], [clip])[0][0]["text"])
        self.assertEqual(self.run_on([page], [clip], ["other"]), ([], 0, 0))

    def test_a_chapter_copy_is_read_from_its_own_map(self):
        copy = self.home / "full-A"
        (copy / "tools").mkdir(parents=True, exist_ok=True)
        (copy / ".writer.json").write_text("{}", "utf8")
        data = {"slices": [row("late", 20, 42)], "clips": []}
        with mock.patch.object(edge_check, "selection", return_value=data) as asked:
            self.assertIn("late: its last 2 frames", edge_check.check(copy)[0][0]["text"])
        asked.assert_called_once_with(copy)

    def test_what_was_seen_is_remembered_until_the_recording_changes(self):
        rows = [row("late", 20, 42)]
        first, again = self.run_on(rows), self.run_on(rows)
        self.assertEqual((first[2], again[2], first[0]), (2, 0, again[0]))
        os.utime(self.home / "raw/cut.mp4", ns=(1, 1))
        self.assertEqual(self.run_on(rows)[2], 2)

    def test_a_recording_that_cannot_be_read_is_no_clean_answer(self):
        (self.home / "raw/cut.mp4").rename(self.home / "raw/away.mp4")
        try:
            (self.home / "raw/cut.mp4").write_bytes(b"no video")
            with self.assertRaises(Exception):
                self.run_on([row("late", 20, 42)])
        finally:
            (self.home / "raw/cut.mp4").unlink()
            (self.home / "raw/away.mp4").rename(self.home / "raw/cut.mp4")


if __name__ == "__main__":
    unittest.main()
