"""One click in the player, one answer from Claude [Chase, 2026-11-30]: what each Approve click does, that it is logged for
`clicks.py wait`, and that nothing is asked twice. Small generated videos stand in for renders; the final itself is not run
(autofinal.start is replaced), so nothing here renders."""
import json, shutil, sys, tempfile, threading, time, types, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools" / "beat_review"), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools" / "beat_check"), str(ROOT / "tools")]
import approval
import autofinal
import clicks
import look_player
import review
from test_look_player import video

CUE = "  1.63 es-knock-wood          main   voice  -22.4 dB  (he lands)\n"


class ClickFlow(unittest.TestCase):
    def setUp(self):
        (ROOT / "work").mkdir(exist_ok=True)
        self.home = Path(tempfile.mkdtemp(dir=ROOT / "work", prefix="_test-click-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.project = self.home / "v2" / "sky"
        self.project.mkdir(parents=True)
        (self.project / "index.html").write_text("<html>one</html>", encoding="utf8")
        words = [{"i": 0, "text": "hello", "start": .1, "end": .5}, {"i": 1, "text": "there.", "start": 2.1, "end": 2.5}]
        (self.home / "words.json").write_text(json.dumps(words), encoding="utf8")
        (self.project / "short.py").write_text("# spec", encoding="utf8")
        self.spec = types.SimpleNamespace(OUT=self.project, NAME="t", END=4.0, BEATS=[0, 2.0], WORDS=self.home / "words.json", __file__=str(self.project / "short.py"))
        self.started = []
        self.final = {}

        def fake_start(project, picture_sha=None, spec=None):
            self.started.append(picture_sha)
            s = self.final.get(picture_sha) or {"stage": "waiting", "spec": "1080p30"}
            self.final[picture_sha] = s
            return s
        for name, fn in (("start", fake_start), ("status", lambda project, sha: self.final.get(sha))):
            orig = getattr(autofinal, name)
            setattr(autofinal, name, fn)
            self.addCleanup(setattr, autofinal, name, orig)

    def load(self, name, cues=False):
        (self.project / "sound.txt").write_text(CUE if cues else "", encoding="utf8")
        mp4 = self.home / name
        video(mp4, box_at=1.0 if cues else None)   # a render with its cues is another file
        look_player.load(self.spec, mp4, "sky")
        return review.picture(self.project)["file_sha256"]

    def events(self):
        return [e["event"] for e in clicks.read(review.root_of(self.project))]

    def test_a_silent_look_picture_is_approved_as_picture_and_starts_no_final(self):
        sha = self.load("a.mp4")
        self.assertEqual(approval.status(self.project)["next"], "picture_ok")
        s = review.approve(self.project, sha)
        self.assertEqual((s["state"], s["next"]), ("picture_ok", "no_sound"))
        self.assertEqual(self.started, [])
        self.assertEqual(self.events(), ["picture_ok"])
        # the cues go in and the next picture's click is the final
        (self.project / "index.html").write_text("<html>two</html>", encoding="utf8")
        sha2 = self.load("b.mp4", cues=True)
        self.assertEqual(approval.status(self.project)["next"], "approve")
        s = review.approve(self.project, sha2)
        self.assertEqual(s["state"], "approved")
        self.assertEqual(self.started, [sha2])
        self.assertEqual(self.events(), ["picture_ok", "approved"])

    def test_a_second_click_on_the_silent_picture_is_a_final_without_sound(self):
        sha = self.load("a.mp4")
        review.approve(self.project, sha)
        s = review.approve(self.project, sha)
        self.assertEqual(s["state"], "approved")
        self.assertEqual(self.started, [sha])
        self.assertEqual(self.events(), ["picture_ok", "no_sound"])

    def test_sound_is_good_is_a_click_once_the_sound_is_ready(self):
        sha = self.load("a.mp4", cues=True)
        self.final[sha] = {"stage": "after sound", "why": "no sound.json yet: section 9 first"}
        ready = {"why": "no sound.json yet: section 9 first"}
        orig = autofinal.sound_ready
        autofinal.sound_ready = lambda project: ready["why"]
        self.addCleanup(setattr, autofinal, "sound_ready", orig)
        s = review.approve(self.project, sha)
        self.assertEqual((s["state"], s["next"], s["waits"]), ("approved", None, ready["why"]))
        ready["why"] = None   # the sheet is written and every sound note closed
        self.assertEqual(approval.status(self.project)["next"], "sound_ok")
        self.final[sha] = {"stage": "after sound"}

        def go(project, picture_sha=None, spec=None):
            self.final[picture_sha] = {"stage": "waiting"}
            return self.final[picture_sha]
        autofinal.start = go
        review.approve(self.project, sha)
        self.assertEqual(self.events(), ["approved", "sound_ok"])

    def test_a_long_form_load_is_approved_in_the_player_and_starts_nothing(self):
        sha = self.load("a.mp4", cues=True)
        (self.project / "engine.json").unlink()
        (self.project / review.LONGFORM).write_text("{}", encoding="utf8")
        self.assertEqual(review.kind_of(self.project), "longform")
        self.assertTrue(review.state(self.project)["approvable"])
        s = review.approve(self.project, sha)
        self.assertEqual((s["state"], s["kind"], s["final"]), ("approved", "longform", None))
        self.assertEqual(self.started, [])
        self.assertEqual(self.events(), ["longform_ok"])

    def test_wait_returns_the_next_click_and_final_waits_through_clicks(self):
        root = review.root_of(self.project)
        clicks.log(root, "picture_ok", "a" * 64)   # already there: not the next one
        got = {}
        t = threading.Thread(target=lambda: got.update(row=clicks.wait(root, poll=0.05, timeout=5)))
        t.start(); time.sleep(0.3)
        clicks.log(root, "approved", "b" * 64)
        t.join()
        self.assertEqual(got["row"]["event"], "approved")
        t = threading.Thread(target=lambda: got.update(row=clicks.wait(root, final=True, poll=0.05, timeout=5)))
        t.start(); time.sleep(0.3)
        clicks.log(root, "sound_ok", "b" * 64)
        clicks.log(root, "final_done", "b" * 64, file="out/x.mp4")
        t.join()
        self.assertEqual((got["row"]["event"], got["row"]["file"]), ("final_done", "out/x.mp4"))
        self.assertIn("phone copy", clicks.say(got["row"]))


class LongformFinal(unittest.TestCase):
    def test_autofinal_refuses_a_long_form_project(self):
        home = Path(tempfile.mkdtemp(dir=ROOT / "work", prefix="_test-click-lf-"))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        p = home / "v2" / "editorial"
        p.mkdir(parents=True)
        (p / review.LONGFORM).write_text("{}", encoding="utf8")
        with self.assertRaises(ValueError):
            autofinal.start(p, "c" * 64)


if __name__ == "__main__":
    unittest.main()
