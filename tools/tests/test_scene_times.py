import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import scene_times  # noqa: E402

PAGE = '''<video id="v" src="assets/media/a.mp4" data-start="0" data-duration="%s" data-media-start="%s"></video>
<script>
  const tl = gsap.timeline({ paused: true });
  tl.fromTo("#a", { opacity: 0 }, { opacity: 1, duration: 0.3 }, %s);
  tl.set("#b", { y: -12 }, 1.5);
</script>'''


class SceneTimes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.tmp.name)
        (cls.home / "assets/media").mkdir(parents=True)
        (cls.home / "compositions").mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64:r=30:d=2", str(cls.home / "assets/media/a.mp4")], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, at="0.4", asked="2", begin="0", frames=90, scenes=()):
        (self.home / "compositions/one.html").write_text(PAGE % (asked, begin, at), "utf8")
        return scene_times.check(self.home, [{"id": "one", "frames": frames}], scenes)

    def test_a_good_scene_says_nothing(self):
        self.assertEqual(self.check(), ([], []))

    def test_a_move_before_the_scene_is_a_fault(self):
        faults, _ = self.check(at="-27.3")
        self.assertEqual(len(faults), 1)
        self.assertIn("#a moves at -27.3 s", faults[0])

    def test_rounding_just_under_zero_is_no_fault(self):
        self.assertEqual(self.check(at="-0.0004"), ([], []))

    def test_a_move_after_the_end_is_a_note(self):
        faults, notes = self.check(at="4.7")
        self.assertEqual((faults, len(notes)), ([], 1))
        self.assertIn("never seen", notes[0])

    def test_a_clip_that_runs_out_is_a_note(self):
        faults, notes = self.check(asked="3", begin="0.5")
        self.assertEqual((faults, len(notes)), ([], 1))
        self.assertIn("a.mp4 runs out 1.5 s before its end", notes[0])

    def test_a_frame_too_few_is_not_worth_a_line(self):
        self.assertEqual(self.check(asked="2.05"), ([], []))

    def test_other_scenes_are_left_alone(self):
        self.assertEqual(self.check(at="-3", scenes={"two"}), ([], []))


class SameNameOtherFile(unittest.TestCase):
    def test_a_clip_cut_again_needs_a_new_name(self):
        import preflight
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for name in ("full", "full-A"):
                (home / name / "assets/media").mkdir(parents=True)
                (home / name / "compositions").mkdir()
                for clip in ("same", "again", "unused"):
                    (home / name / "assets/media" / f"{clip}.mp4").write_bytes(b"one" if clip == "same" else name.encode())
            page = '<video src="assets/media/%s.mp4"></video>'
            (home / "full-A/compositions/a.html").write_text(page % "same" + page % "again" + page % "only-here", encoding="utf8")
            self.assertEqual(preflight.renamed(home, home / "full-A"), ["assets/media/again.mp4"])


if __name__ == "__main__":
    unittest.main()


def test_his_face_may_not_be_on_screen_while_the_camera_froze(tmp_path):
    """The freeze is in the recording, so a second edit of the take shows it again."""
    win = {"x": 1512, "y": 582, "scale": .75}
    rows = [{"id": "chart", "start": 0, "end": 10, "pg": {"place": "pip", "win": win, "moves": False}},
            {"id": "machine", "start": 10, "end": 20, "pg": {"place": "off", "win": None, "moves": False}},
            {"id": "talk", "start": 20, "end": 30, "ff": {"src": "cam", "win": None}},
            {"id": "screen", "start": 30, "end": 40, "ff": {"src": "screen", "win": None}}]
    assert "not scanned" in scene_times.frozen_face(tmp_path, rows)[1][0]
    (tmp_path / "raw").mkdir()

    def look(*spans, scenes=()):
        (tmp_path / "raw/camera-drops.json").write_text(json.dumps({"frozen": [{"start": a, "end": b, "words": "there's"} for a, b in spans]}))
        return scene_times.frozen_face(tmp_path, rows, scenes)
    assert look() == ([], []) and look((12, 14), (33, 36)) == ([], [])      # nothing froze, or his face is not in the picture
    faults, notes = look((3, 4.6), (22, 23), (7, 7.15))
    assert len(faults) == 2 and "chart" in faults[0] and "talk" in faults[1] and len(notes) == 1
    assert look((9, 11))[0][0].startswith("chart:") and look((3, 4), scenes={"machine"}) == ([], [])


def test_a_moving_clip_padded_with_its_last_frame_is_a_note(tmp_path):
    """A film stops dead at the end of its scene. The file is long enough, so nothing else says so."""
    (tmp_path / "assets/media").mkdir(parents=True)
    (tmp_path / "compositions").mkdir()

    def clip(name, chain, seconds=4):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=320x180:r=30:d={seconds}", "-vf", chain, str(tmp_path / "assets/media" / name)], check=True)

    def look(name, asked=4, begin=0):
        (tmp_path / "compositions/one.html").write_text(PAGE.replace("a.mp4", name) % (asked, begin, "0.4"), "utf8")
        return scene_times.check(tmp_path, [{"id": "one", "frames": asked * 30}])
    clip("a.mp4", "null")
    clip("pad.mp4", "trim=0:3,tpad=stop_mode=clone:stop_duration=1")
    assert look("a.mp4") == ([], [])
    faults, notes = look("pad.mp4")
    assert not faults and len(notes) == 1 and "pad.mp4 moves, then stands still for the last 1.0 s" in notes[0]
    assert look("pad.mp4", asked=2) == ([], [])                                   # the still part is never on screen
    clip("pad.mp4", "trim=0:0.2,tpad=stop_mode=clone:stop_duration=3.8")          # the same name, a new file: a still picture from the start
    assert look("pad.mp4") == ([], [])
