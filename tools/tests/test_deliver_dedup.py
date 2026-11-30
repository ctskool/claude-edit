"""CLAUDE_EDIT_DELIVER_DEDUP: delivery without the repeated decodes. Off is the old path, launch for launch; on must reach the same
reports and the same delivered bytes. Real ffmpeg, gates.py, finish.py and deliver.py, on test_beat_final's small project.

  python -m pytest tools/tests/test_deliver_dedup.py -q
"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS / "tests"), str(TOOLS), str(TOOLS / "beat_review"), str(TOOLS / "beat_render"), str(TOOLS / "beat_check")]
import deliver
import final
import finish
import gates
import output as checks
import sound_mix as sound
from test_beat_final import Base, ff

SWITCH = "CLAUDE_EDIT_DELIVER_DEDUP"
REAL_RUN = subprocess.run


def env(on):
    e = {k: v for k, v in os.environ.items() if k != SWITCH}
    return {**e, SWITCH: "1" if on else "0"}  # on by default since 2026-11-29, so the old path is asked for by name


def ffmpeg_launches(rows):
    return [r for r in rows if Path(str(r[0])).stem.lower() == "ffmpeg"]


class Recorder:
    """subprocess.run, recording each command line (gates.py imports subprocess, so its calls land here too)."""

    def __init__(self):
        self.rows = []

    def __call__(self, args, *a, **k):
        self.rows.append([str(x) for x in args] if isinstance(args, (list, tuple)) else [str(args)])
        return REAL_RUN(args, *a, **k)


class Gates(unittest.TestCase):
    """gates.py: one decode for the four video detectors, the same report byte for byte."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.video = Path(cls.tmp.name) / "g.mp4"
        # motion, a black stretch (1.0-1.5 s), then the last frame held 1.5 s (a freeze and a static band), with stereo sound
        ff("-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=3", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4.5",
           "-vf", "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,1,1.5)',tpad=stop=45:stop_mode=clone", "-ac", "2",
           "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", cls.video)
        cls.silent = Path(cls.tmp.name) / "silent.mp4"
        ff("-i", cls.video, "-an", "-c:v", "copy", cls.silent)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_gates(self, video, on, *extra):
        out = Path(self.tmp.name) / f"{video.stem}-{int(on)}-{len(extra)}.json"
        r = REAL_RUN([sys.executable, str(TOOLS / "gates.py"), str(video), "--json", str(out), *extra], capture_output=True, text=True, env=env(on))
        self.assertIn(r.returncode, (0, 1, 2), r.stderr)
        return out.read_bytes()

    def test_the_same_report_byte_for_byte(self):
        for video in (self.video, self.silent):
            for extra in ((), ("--band", "0,0,1080,900", "--pack", "editorial")):
                with self.subTest(video=video.name, extra=extra):
                    off, on = self.run_gates(video, False, *extra), self.run_gates(video, True, *extra)
                    self.assertEqual(off, on)
        report = json.loads(self.run_gates(self.video, True, "--band", "0,0,1080,900", "--pack", "editorial"))
        self.assertTrue(report["black"], "the planted black stretch is found")
        self.assertTrue(report["freezes"], "the held frame is found")
        self.assertGreater(report["band"]["samples"], 0)
        self.assertIsNotNone(report["loudness"]["lufs"])

    def launches(self, on):
        rec = Recorder()
        argv = ["gates.py", str(self.video), "--band", "0,0,1080,900", "--pack", "editorial"]
        with patch.object(gates, "ONE_DECODE", on), patch.object(gates.subprocess, "run", rec), patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            gates.main()
        return ffmpeg_launches(rec.rows)

    def test_off_is_the_old_seven_launches(self):
        rows = self.launches(False)
        self.assertEqual(len(rows), 7)  # band and face motion twice each (this ffmpeg prints file=- to stdout), freeze, black, loudness
        self.assertEqual(sum("ebur128=peak=true" in r for r in rows), 1)

    def test_on_decodes_the_picture_once(self):
        rows = self.launches(True)
        video = [r for r in rows if "-vn" not in r]
        self.assertEqual(len(video), 1)
        self.assertEqual(video[0].count("-vf"), 4)
        self.assertEqual(len(rows) - len(video), 1)  # ebur128 on the sound alone, as before


class Finish(unittest.TestCase):
    """finish.py: the measuring pass reads only the sound; the mastered file is the same bytes."""

    def test_same_bytes_and_the_measurement_skips_the_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ff("-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=2", "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=2",
               "-ac", "2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s24le", tmp / "mux.mov")
            digests = []
            for on in (False, True):
                out = tmp / f"o{int(on)}.mp4"
                REAL_RUN([sys.executable, str(TOOLS / "finish.py"), str(tmp / "mux.mov"), str(out), "--sheet", str(tmp / f"s{int(on)}.jpg")], check=True, capture_output=True, env=env(on))
                digests.append((sound.file_hash(out), sound.file_hash(tmp / f"s{int(on)}.jpg")))
            self.assertEqual(digests[0], digests[1])
            for on in (False, True):
                rec = Recorder()
                with patch.object(finish, "AUDIO_ONLY_MEASURE", on), patch.object(finish.subprocess, "run", rec):
                    finish.loudnorm(str(tmp / "mux.mov"), str(tmp / f"again{int(on)}.mp4"))
                self.assertEqual("-vn" in rec.rows[0], on)
                self.assertNotIn("-vn", rec.rows[1])


def normal(value, names):
    """A report with its run-specific parts taken out: timings, and the base and folder names that differ between the two deliveries."""
    text = json.dumps(value, sort_keys=True)
    for a, b in names:
        text = text.replace(a, b)
    data = json.loads(text)

    def strip(v):
        if isinstance(v, dict):
            return {k: strip(x) for k, x in v.items()}
        if isinstance(v, list):
            return [strip(x) for x in v]
        return v
    return strip(data)


class Delivery(Base):
    """deliver.py end to end, off then on, on the same stitched picture: same delivered bytes, same reports, gates.py run once."""

    def setUp(self):
        super().setUp()
        self.addCleanup(patch.stopall)
        patch.object(deliver, "ROOT", self.work).start()
        self.bundle = final.freeze(self.project)

    def deliver(self, base, on, picture, swaps=()):
        import argparse
        a = argparse.Namespace(project=str(self.project), base=base, mode="final", picture=None, adopt_picture=False, stitched=str(picture), fps=None, resolution=None,
                               source_swap=[list(swaps)] if swaps else [])
        rec = Recorder()
        with patch.object(deliver, "DEDUP", on), patch.dict(os.environ, env(on), clear=True), patch.object(subprocess, "run", rec), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = deliver.deliver(a)
        self.assertEqual(code, 0, out.getvalue())
        report = json.loads((self.work / "out" / f"{base}-delivery.json").read_text(encoding="utf8"))
        checked = json.loads(Path(report["checks"]["output"]["report"]).read_text(encoding="utf8"))  # read now: the second delivery writes the same path
        runs = sum(any(Path(x).name == "gates.py" for x in r) for r in rec.rows)
        return report, checked, runs

    def same(self, off, on, gates_off, gates_on, swaps=()):
        (r0, c0, n0), (r1, c1, n1) = off, on
        self.assertEqual(r0["output_sha256"], r1["output_sha256"])
        self.assertEqual(sound.file_hash(self.work / "out" / "zzoff.mp4"), sound.file_hash(self.work / "out" / "zzon.mp4"))
        self.assertEqual(sound.file_hash(self.work / "out" / "zzoff-sheet.jpg"), sound.file_hash(self.work / "out" / "zzon-sheet.jpg"))
        self.assertEqual(sound.file_hash(self.work / "out" / "preview" / "zzoff_preview.mp4"), sound.file_hash(self.work / "out" / "preview" / "zzon_preview.mp4"))
        names = [("zzoff", "BASE"), ("zzon", "BASE")]
        self.assertEqual(normal(r0, names), normal(r1, names))
        self.assertEqual(normal(c0, names), normal(c1, names))
        for name in ("zzoff", "zzon"):
            self.assertEqual(json.loads((self.work / "out" / f"{name}-gates.json").read_text())["findings"], r0["checks"]["gates"]["findings"])
        self.assertEqual((n0, n1), (gates_off, gates_on))
        self.assertIn(r1["status"], ("PASS", "UNVERIFIED"))

    def test_1080_same_file_same_reports_one_gates_run(self):
        picture = self.stitched(self.bundle)
        off = self.deliver("zzoff", False, picture)
        on = self.deliver("zzon", True, picture)
        self.same(off, on, 2, 1)
        self.assertEqual(on[1]["checks"]["O6"], off[1]["checks"]["O6"])

    def test_above_1080_the_copy_is_gated_once(self):
        home = final.derive(self.bundle, "4k30", {"swaps": [{"path": "assets/face.mp4", "file": str(self.media / "face_4k.mp4"), "source": "test camera", "why": "sharper", "authorized_by": "chase"}]})
        picture = self.stitched(home, final.complete_profile("final-4k30"))
        off = self.deliver("zzoff", False, picture, ["assets/face.mp4"])
        on = self.deliver("zzon", True, picture, ["assets/face.mp4"])
        self.same(off, on, 3, 1)  # off: deliver's on the copy, the output check's on the 2160 file (then replaced), and on the copy again
        self.assertEqual(on[1]["checks"]["O6"]["band"], "0,0,1080,900")


class Reuse(unittest.TestCase):
    """output.o6_gates takes deliver.py's report only for the same bytes and arguments."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.video = Path(self.tmp.name) / "v.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=1", "-f", "lavfi", "-i", "sine=duration=1", "-ac", "2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", self.video)
        self.fresh = checks.o6_gates(self.video, 1080, True)
        out = Path(self.tmp.name) / "g.json"
        REAL_RUN([sys.executable, str(TOOLS / "gates.py"), str(self.video), "--band", "0,0,1080,900", "--pack", "editorial", "--json", str(out)], capture_output=True)
        self.done = {"sha256": sound.file_hash(self.video), "args": {"band": "0,0,1080,900", "pack": "editorial"}, "report": json.loads(out.read_text())}

    def o6(self, done, is_final=True):
        rec = Recorder()
        with patch.object(checks.subprocess, "run", rec):
            got = checks.o6_gates(self.video, 1080, is_final, done=done)
        return got, len(rec.rows)

    def test_the_same_bytes_and_arguments_are_reused(self):
        got, runs = self.o6(self.done)
        self.assertEqual((got, runs), (self.fresh, 0))

    def test_other_bytes_run_gates_again(self):
        got, runs = self.o6({**self.done, "sha256": "0" * 64})
        self.assertEqual((got, runs), (self.fresh, 1))

    def test_other_arguments_run_gates_again(self):
        got, runs = self.o6({**self.done, "args": {"band": "0,0,1080,930", "pack": "editorial"}})
        self.assertEqual((got, runs), (self.fresh, 1))
        got, runs = self.o6(self.done, is_final=False)  # review: another band and no pack
        self.assertEqual(runs, 1)
        self.assertEqual(got["band"], "0,0,540,450")


if __name__ == "__main__":
    unittest.main()
