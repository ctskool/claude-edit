"""The hand-built looks' promote (LOOK_PROMOTE; on by default on Windows, off elsewhere): the 1080p30 final finished from the kept whole review render instead of a
second HyperFrames render (tools/look_player.py promote, bp.py `promote`, autofinal.py look_promoted).

What is tested: the switch off leaves the player and the final exactly as they were; a whole render with it on writes the binding; a promote
refuses on any change to the approved picture, the kept render, a file the render read, or the tools; autofinal falls back to `final` on any
refusal and never promotes a 4K30 final. Small generated videos stand in for the renders; nothing here runs HyperFrames.

  python -m pytest tools/tests/test_look_promote.py -q
"""
import os, shutil, subprocess, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools" / "beat_review"), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools" / "beat_check"), str(ROOT / "tools")]
import look_player
import autofinal
import store

ON = {look_player.PROMOTE_ENV: "1"}
OFF = {look_player.PROMOTE_ENV: "0"}  # on by default on Windows since 2026-11-29: the old path is asked for by name


def video(path, seconds=2, colour="0x204080"):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={colour}:s=270x480:r=30:d={seconds}", "-f", "lavfi", "-i", f"sine=f=440:d={seconds}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], check=True)


def copy_finish(raw, final):
    shutil.copyfile(raw, final)


class Project(unittest.TestCase):
    def setUp(self):
        (ROOT / "work").mkdir(exist_ok=True)
        self.home = Path(tempfile.mkdtemp(dir=ROOT / "work", prefix="_test-promote-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.out = self.home / "v2" / "sky"
        a = self.out / "assets"
        for d in ("img", "fonts", "vendor"):
            (a / d).mkdir(parents=True)
        (self.out / "index.html").write_text("<html>approved</html>", encoding="utf8")
        (self.out / "hyperframes.json").write_text("{}", encoding="utf8")
        (self.out / "package.json").write_text("{}", encoding="utf8")
        for rel, body in {"cues.wav": b"cues", "voice.m4a": b"voice", "img/a.png": b"img", "fonts/f.woff2": b"font", "vendor/gsap.min.js": b"gsap"}.items():
            (a / rel).write_bytes(body)
        video(a / "face.mp4", colour="0x808080")
        self.spec = types.SimpleNamespace(OUT=self.out, NAME="t", END=2.0)
        self.rev = look_player.file_hash(self.out / "index.html")

    def bound(self):
        """A whole render and the picture cut from it, as picture() leaves them with the switch on."""
        whole = self.out / "renders" / "t_whole.mp4"
        video(whole)
        picture = self.out / "renders" / "t.mp4"
        video(picture, colour="0x204081")
        before = look_player.render_inputs(self.out)
        rec = look_player.write_bind(self.out, whole, picture, 60, before)
        return rec, look_player.file_hash(picture)

    def promote(self, picture_sha):
        with patch.dict(os.environ, ON):
            return look_player.promote(self.spec, self.out, copy_finish, self.rev, picture_sha)


class Promote(Project):
    def test_on_by_default_on_windows_and_0_turns_it_off(self):
        """On by default on Windows since 2026-11-29 [Chase: "Yes, turn both on"]; elsewhere off unless LOOK_PROMOTE=1."""
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(look_player.PROMOTE_ENV, None)
            self.assertEqual(look_player.promote_enabled(), sys.platform == "win32")
        with patch.dict(os.environ, ON):
            self.assertTrue(look_player.promote_enabled())
        with patch.dict(os.environ, {look_player.PROMOTE_ENV: "0"}):
            self.assertFalse(look_player.promote_enabled())

    def test_unchanged_inputs_finish_the_kept_render(self):
        rec, sha = self.bound()
        final = self.promote(sha)
        self.assertEqual(final, self.out / "renders" / "t_final1080.mp4")
        self.assertEqual(look_player.file_hash(final), rec["whole_sha256"])    # copy_finish: the final is made from the whole render, not the picture

    def test_every_input_the_render_read_is_bound(self):
        rec, _ = self.bound()
        self.assertEqual(set(rec["inputs"]), {"index.html", "hyperframes.json", "package.json", "assets/cues.wav", "assets/voice.m4a", "assets/face.mp4",
                                              "assets/img/a.png", "assets/fonts/f.woff2", "assets/vendor/gsap.min.js"})
        self.assertTrue({"bp.py", "finish.py", "ffmpeg", "node", "chrome", "env"} <= set(rec["tools"]))

    def test_a_changed_input_refuses(self):
        for rel in ("assets/cues.wav", "assets/voice.m4a", "assets/face.mp4", "assets/img/a.png", "assets/fonts/f.woff2", "hyperframes.json", "package.json"):
            with self.subTest(rel=rel):
                _, sha = self.bound()
                p = self.out / rel
                old = p.read_bytes()
                p.write_bytes(old + b"x")
                with self.assertRaisesRegex(look_player.Refused, "changed since the render"):
                    self.promote(sha)
                p.write_bytes(old)
                self.assertTrue(self.promote(sha).is_file())   # and back as it was, it promotes again

    def test_an_added_or_removed_asset_refuses(self):
        _, sha = self.bound()
        (self.out / "assets" / "img" / "new.png").write_bytes(b"new")
        with self.assertRaisesRegex(look_player.Refused, "new.png"):
            self.promote(sha)
        (self.out / "assets" / "img" / "new.png").unlink()
        (self.out / "assets" / "img" / "a.png").unlink()
        with self.assertRaisesRegex(look_player.Refused, "a.png"):
            self.promote(sha)

    def test_a_changed_page_refuses(self):
        _, sha = self.bound()
        (self.out / "index.html").write_text("<html>moved on</html>", encoding="utf8")
        with self.assertRaisesRegex(look_player.Refused, "index.html"):
            self.promote(sha)

    def test_another_picture_refuses(self):
        self.bound()
        with self.assertRaisesRegex(look_player.Refused, "not the approved picture"):
            self.promote("0" * 64)

    def test_a_written_over_render_refuses(self):
        _, sha = self.bound()
        video(self.out / "renders" / "t_whole.mp4", colour="0x000000")
        with self.assertRaisesRegex(look_player.Refused, "written over"):
            self.promote(sha)

    def test_a_render_of_the_wrong_length_refuses(self):
        _, sha = self.bound()
        self.spec.END = 3.0
        with self.assertRaisesRegex(look_player.Refused, "frames"):
            self.promote(sha)

    def test_changed_tools_refuse(self):
        rec, sha = self.bound()
        with patch.object(look_player, "render_tools", return_value={**rec["tools"], "ffmpeg": "ffmpeg version 9"}):
            with self.assertRaisesRegex(look_player.Refused, "tools changed"):
                self.promote(sha)

    def test_no_binding_refuses(self):
        with self.assertRaisesRegex(look_player.Refused, "promote.json"):
            self.promote("0" * 64)

    def test_an_input_changed_during_the_render_writes_no_binding(self):
        whole = self.out / "renders" / "t_whole.mp4"
        video(whole)
        before = look_player.render_inputs(self.out)
        (self.out / "assets" / "cues.wav").write_bytes(b"other cues")
        self.assertIsNone(look_player.write_bind(self.out, whole, whole, 60, before))
        self.assertFalse((self.out / "renders" / look_player.BIND).exists())


class Picture(Project):
    """picture()'s whole render, with a stand-in for HyperFrames."""

    def setUp(self):
        super().setUp()
        self.spec.BEATS = [0, 1.0]
        words = self.home / "words.json"
        words.write_text("[]", encoding="utf8")
        self.spec.WORDS = words

    def hf(self, cmd, cwd):
        out = Path(cwd) / "renders" / cmd.split('"')[1].split("/")[-1]
        video(out)
        return 0

    def test_switch_off_writes_no_binding(self):
        with patch.dict(os.environ, {**OFF, look_player.DIRECT_ENV: "0"}):
            look_player.picture(self.spec, self.out, self.hf, copy_finish)
        self.assertFalse((self.out / "renders" / look_player.BIND).exists())
        self.assertTrue((self.out / "renders" / "parts" / "parts.json").is_file())   # the review picture is made as before

    def test_switch_on_binds_the_whole_render_and_the_picture(self):
        with patch.dict(os.environ, {**ON, look_player.DIRECT_ENV: "0"}):   # the review picture cut per beat, as before 2026-12-23
            pic = look_player.picture(self.spec, self.out, self.hf, copy_finish)
        rec = store.read_json(self.out / "renders" / look_player.BIND)
        self.assertEqual(rec["picture_sha256"], look_player.file_hash(pic))
        self.assertEqual(rec["whole_sha256"], look_player.file_hash(self.out / "renders" / "t_whole.mp4"))
        self.assertNotEqual(rec["whole_sha256"], rec["picture_sha256"])   # the review picture is encoded again; the final is not
        self.assertTrue(self.promote(rec["picture_sha256"]).is_file())


class DirectPicture(Picture):
    """The review picture finished straight from the whole render, no per-beat segments: on by default on Windows since 2026-12-23, LOOK_DIRECT_PICTURE=0 cuts them."""

    def test_on_by_default_on_windows_and_0_turns_it_off(self):
        with patch.dict(os.environ):
            os.environ.pop(look_player.DIRECT_ENV, None)
            self.assertEqual(look_player.direct_enabled(), sys.platform == "win32")
            os.environ[look_player.DIRECT_ENV] = "1"
            self.assertTrue(look_player.direct_enabled())
            os.environ[look_player.DIRECT_ENV] = "0"
            self.assertFalse(look_player.direct_enabled())

    def test_switch_off_cuts_segments_as_before(self):
        with patch.dict(os.environ, {look_player.DIRECT_ENV: "0"}):
            pic = look_player.picture(self.spec, self.out, self.hf, copy_finish)
        self.assertTrue((self.out / "renders" / "parts" / "b01.mp4").is_file())
        self.assertNotEqual(look_player.file_hash(pic), look_player.file_hash(self.out / "renders" / "t_whole.mp4"))

    def test_switch_on_finishes_the_whole_render(self):
        with patch.dict(os.environ, {look_player.DIRECT_ENV: "1", **ON}):
            pic = look_player.picture(self.spec, self.out, self.hf, copy_finish)
            self.assertEqual(look_player.file_hash(pic), look_player.file_hash(self.out / "renders" / "t_whole.mp4"))
            self.assertFalse((self.out / "renders" / "parts" / "parts.json").exists())
            rec = store.read_json(self.out / "renders" / look_player.BIND)
            self.assertEqual(rec["picture_sha256"], look_player.file_hash(pic))
            self.assertEqual(look_player.file_hash(self.promote(rec["picture_sha256"])), rec["picture_sha256"])  # the final is the reviewed file

    def test_a_partial_round_after_a_direct_picture_renders_whole(self):
        with patch.dict(os.environ, {look_player.DIRECT_ENV: "1"}):
            look_player.picture(self.spec, self.out, self.hf, copy_finish)
        seen = []
        def hf(cmd, cwd):
            seen.append(cmd)
            return self.hf(cmd, cwd)
        look_player.picture(self.spec, self.out, hf, copy_finish, ["b02"])
        self.assertEqual(seen, ['render -o "renders/t_whole.mp4"'])


class AutofinalLook(unittest.TestCase):
    """run_look's choice between `promote` and `final`; the commands are recorded, not run."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="_test-promote-af-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.tmp / "work" / "zz-id"
        self.project = self.home / "v2" / "sky"
        self.project.mkdir(parents=True)
        spec = self.project / "short.py"
        spec.write_text("# spec", encoding="utf8")
        self.look = {"engine": "sky", "spec": str(spec)}
        self.built = self.project / "renders" / "built.mp4"
        self.built.parent.mkdir()
        self.built.write_bytes(b"final")
        self.calls, self.stages = [], []
        patch.object(autofinal, "ROOT", self.tmp).start()
        patch.object(autofinal.review, "picture", return_value={"file_sha256": "a" * 64, "composition_rev": "r" * 64}).start()
        self.addCleanup(patch.stopall)

    def step(self, promote_ok):
        def fake(cmd, what):
            cmd = [str(c) for c in cmd]
            self.calls.append(cmd[cmd.index(self.look["spec"]) + 1])
            if cmd[cmd.index(self.look["spec"]) + 1] == "promote" and not promote_ok:
                raise RuntimeError("promote exited 1: promote refused: changed since the render: assets/cues.wav")
            return f"built {'4k30' if '4k' in cmd else '1080p30'}: {self.built}\n"
        return fake

    def run_look(self, env, promote_ok=True, spec="1080p30"):
        with patch.dict(os.environ, env), patch.object(autofinal, "step", self.step(promote_ok)), \
                patch.object(autofinal, "validate_look_media") as media:
            if not env:
                os.environ.pop(look_player.PROMOTE_ENV, None)
            autofinal.run_look(self.project, "a" * 64, self.look, self.home, lambda name, **f: self.stages.append((name, f)), spec)
            media.assert_called_once()

    def test_switch_off_runs_final_as_before(self):
        self.run_look(OFF)
        self.assertEqual(self.calls, ["final"])
        self.assertEqual([s for s, _ in self.stages], ["building", "delivering", "done"])
        self.assertFalse(any("promote" in f for _, f in self.stages))

    def test_switch_on_promotes_with_no_render(self):
        self.run_look(ON)
        self.assertEqual(self.calls, ["promote"])
        self.assertEqual(self.stages[-1][0], "done")
        self.assertTrue((self.tmp / "out" / "zz-id_sky_final.mp4").is_file())

    def test_a_refused_promote_falls_back_to_final(self):
        self.run_look(ON, promote_ok=False)
        self.assertEqual(self.calls, ["promote", "final"])
        self.assertEqual(self.stages[-1][0], "done")
        self.assertTrue(any(str(f.get("promote", "")).startswith("refused") for _, f in self.stages))

    def test_4k30_never_promotes(self):
        self.run_look(ON, spec="4k30")
        self.assertEqual(self.calls, ["final"])


if __name__ == "__main__":
    unittest.main()
