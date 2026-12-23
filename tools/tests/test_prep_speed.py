"""Prep speed-ups behind switches (2026-11-29; the shared decode joined them on 2026-12-23): on by default on Windows only; on, each must write the same files.

FACE_RETIME_SHARED_DECODE   tools/face_retime.py: every --out group from one decode, encoders at once.
RAWCUT_FAST_SESSION=1        tools/rawcut.py session: one ffprobe per file, probes and audio pulled at the same time.
RAWCUT_OVERLAP_RENDER=1      tools/rawcut.py render: cam_cut pieces queued behind cut.mp4's in the same pool.
ASR_LIGHT_PROBE=1            tools/asr.py: the throwaway GPU probe loads a small cached model instead of large-v3.

Small synthetic clips (ffmpeg lavfi), a few seconds each; no GPU needed."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
SWITCHES = ("FACE_RETIME_SHARED_DECODE", "RAWCUT_FAST_SESSION", "RAWCUT_OVERLAP_RENDER", "ASR_LIGHT_PROBE")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def env(**on):
    e = {k: v for k, v in os.environ.items() if k not in SWITCHES}
    e.update({k: "0" for k in SWITCHES})  # the two rawcut switches are on by default on Windows since 2026-11-29: the old path is asked for by name
    e.update(on)
    return e


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, stdin=subprocess.DEVNULL)


class SwitchDefaults(unittest.TestCase):
    def test_defaults_without_any_variable(self):
        """The two rawcut switches and the shared decode are on by default on Windows (off elsewhere unless set to 1); the light probe stays off."""
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import face_retime, rawcut, asr; "
                "print(face_retime.SHARED_DECODE, rawcut.FAST_SESSION, rawcut.OVERLAP_RENDER, asr.LIGHT_PROBE)")
        bare = {k: v for k, v in os.environ.items() if k not in SWITCHES}
        out = subprocess.run([sys.executable, "-c", code, str(TOOLS)], env=bare, capture_output=True, text=True, check=True).stdout
        on = str(sys.platform == "win32")
        self.assertEqual(out.split(), [on, on, on, "False"])

    def test_every_switch_reads_off_when_set_to_0(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import face_retime, rawcut, asr; "
                "print(face_retime.SHARED_DECODE, rawcut.FAST_SESSION, rawcut.OVERLAP_RENDER, asr.LIGHT_PROBE)")
        out = subprocess.run([sys.executable, "-c", code, str(TOOLS)], env=env(), capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.split(), ["False"] * 4)
        out = subprocess.run([sys.executable, "-c", code, str(TOOLS)], capture_output=True, text=True, check=True,
                             env=env(**{k: "1" for k in SWITCHES})).stdout
        self.assertEqual(out.split(), ["True"] * 4)


class FaceRetimeSharedDecode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="prep-speed-fr-"))
        cls.src = cls.tmp / "src.mp4"            # 60 fps: the DP map path, holds and drops included
        ff("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=60:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-color_range", "tv", "-colorspace", "bt709", str(cls.src))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_tool(self, name, **on):
        out = self.tmp / name
        out.mkdir(exist_ok=True)
        args = [sys.executable, str(TOOLS / "face_retime.py"), str(self.src), "--map", str(out / "map.json"),
                "--proxy-crop", "320:300:100:30",
                "--crop", "320:300:100:30", "--scale", "160x-2", "--out", str(out / "half.mp4"),
                "--crop", "320:300:100:30", "--out", str(out / "half_4k.mp4"),
                "--crop", "168:300:180:30", "--scale", "108x192", "--out", str(out / "full.mp4"),
                "--crop", "640:360:0:0", "--scale", "320x180", "--out", str(out / "wide.mp4")]
        r = subprocess.run(args, env=env(**on), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return out, r.stderr

    def test_shared_decode_writes_the_same_files(self):
        off, log_off = self.run_tool("off")
        on, log_on = self.run_tool("on", FACE_RETIME_SHARED_DECODE="1")
        names = ["map.json", "half.mp4", "half_4k.mp4", "full.mp4", "wide.mp4"]
        self.assertEqual([sha(off / n) for n in names], [sha(on / n) for n in names])
        wrote = lambda log: [l.split(" wrote ")[1].split(os.sep)[-1] for l in log.splitlines() if " wrote " in l]
        self.assertEqual(wrote(log_off), wrote(log_on))
        self.assertFalse(list(on.glob("*.part")))

    def test_off_never_takes_the_shared_path(self):
        import face_retime
        with mock.patch.object(face_retime, "SHARED_DECODE", False), \
                mock.patch.object(face_retime, "encode_shared", side_effect=AssertionError("shared path")), \
                mock.patch.object(face_retime, "encode") as enc, mock.patch("sys.stderr"):
            face_retime.main([str(self.src), "--map", str(self.tmp / "m.json"), "--crop", "320:300:100:30", "--out",
                              str(self.tmp / "a.mp4"), "--crop", "640:360:0:0", "--out", str(self.tmp / "b.mp4")])
        self.assertEqual(enc.call_count, 2)

    def test_a_decoder_that_dies_fails_fast_and_leaves_nothing(self):
        import face_retime
        out = self.tmp / "dies"
        out.mkdir(exist_ok=True)
        jobs = [(None, (64, 36), str(out / "a.mp4")), (None, (32, 18), str(out / "b.mp4"))]
        info = face_retime.probe(str(self.src))
        result = {}

        def go():
            try:
                with mock.patch.object(face_retime, "shared_decoder_cmd", lambda *a: ["ffmpeg", "-v", "quiet", "-i", "no-such-file.mp4"]):
                    face_retime.encode_shared(str(self.src), info, list(range(10)), jobs)
            except SystemExit as e:
                result["exit"] = str(e)
        t = threading.Thread(target=go, daemon=True)
        t.start()
        t.join(60)
        self.assertFalse(t.is_alive(), "encode_shared hung on a dead decoder")
        self.assertIn("exit", result)
        self.assertEqual(list(out.iterdir()), [])

    def test_a_shared_decode_that_cannot_run_falls_back_to_one_at_a_time(self):
        import face_retime
        out = self.tmp / "falls"
        out.mkdir(exist_ok=True)
        jobs = ["--crop", "320:300:100:30", "--scale", "160x-2", "--out", str(out / "a.mp4"), "--crop", "640:360:0:0", "--out", str(out / "b.mp4")]
        good = self.tmp / "good"
        good.mkdir(exist_ok=True)
        with mock.patch.object(face_retime, "SHARED_DECODE", False), mock.patch("sys.stderr"):
            face_retime.main([str(self.src), "--map", str(good / "m.json"), *[a.replace(str(out), str(good)) for a in jobs]])
        with mock.patch.object(face_retime, "SHARED_DECODE", True), mock.patch("sys.stderr") as said, \
                mock.patch.object(face_retime, "shared_decoder_cmd", lambda *a: ["ffmpeg", "-v", "quiet", "-i", "no-such-file.mp4"]):
            face_retime.main([str(self.src), "--map", str(out / "m.json"), *jobs])
        self.assertIn("one at a time", "".join(str(c) for c in said.mock_calls))
        self.assertEqual([sha(out / n) for n in ("a.mp4", "b.mp4")], [sha(good / n) for n in ("a.mp4", "b.mp4")])
        self.assertEqual(list(out.glob("*.part")), [])

    def test_one_decode_and_encode_filters_per_job(self):
        import face_retime
        cmd = face_retime.shared_decoder_cmd("src.mp4", [([4, 4, 0, 0], (2, 2), "a"), (None, (6, 4), "b")], ["p0", "p1"])
        self.assertEqual(cmd.count("-i"), 1)
        graphs = [cmd[i + 1] for i, c in enumerate(cmd) if c == "-filter_complex"]
        self.assertEqual(graphs, ["[0:v]crop=4:4:0:0,scale=2:2[o0]", "[0:v]scale=6:4[o1]"])   # encode()'s -vf, per job
        self.assertEqual(cmd[-1], "p1")
        self.assertEqual(cmd.count("passthrough"), 2)


class RawcutFastSession(unittest.TestCase):
    """A take + its CAMERA file (with the mic audio, 5 frames late): session.json and both wavs must match."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="prep-speed-rc-"))
        src = cls.tmp / "videos"
        src.mkdir()
        cls.take = src / "2026-01-02 10-00-00.mkv"
        speech = "aevalsrc='0.4*sin(2*PI*(220+80*sin(2*PI*1.3*t))*t)*gt(sin(2*PI*0.7*t),0)':s=48000:d=6"
        ff("-f", "lavfi", "-i", "testsrc2=size=320x568:rate=30:duration=6", "-f", "lavfi", "-i", speech,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", str(cls.take))
        ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=6", "-f", "lavfi", "-i", speech,
           "-af", "adelay=166|166", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",
           str(src / "CAMERA-2026-01-02 10-00-01.mkv"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def session(self, name, **on):
        d = self.tmp / name
        r = subprocess.run([sys.executable, str(TOOLS / "rawcut.py"), "session", str(d), str(self.take)], env=env(**on),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return d, r.stdout

    def test_fast_session_writes_the_same_files(self):
        off, out_off = self.session("off")
        on, out_on = self.session("on", RAWCUT_FAST_SESSION="1")
        self.assertIn("camera", json.loads((off / "session.json").read_text())["files"][0])
        for n in ("session.json", "a48.wav", "a16.wav"):
            self.assertEqual(sha(off / n), sha(on / n), n)
        self.assertEqual(out_off, out_on)

    def test_fast_session_probes_each_file_once(self):
        import rawcut
        calls = []
        real = rawcut.ffprobe

        def counted(path, *args):
            calls.append(os.path.basename(path))
            return real(path, *args)
        d = self.tmp / "count"
        with mock.patch.object(rawcut, "FAST_SESSION", True), mock.patch.object(rawcut, "_PROBED", {}), \
                mock.patch.object(rawcut, "ffprobe", counted), mock.patch("builtins.print"):
            rawcut.session(types.SimpleNamespace(dir=str(d), files=[str(self.take)], no_camera=False, pic_delay=0.0))
        self.assertEqual(sorted(calls), sorted([self.take.name, "CAMERA-2026-01-02 10-00-01.mkv"]))


class RawcutOverlapRender(unittest.TestCase):
    """render with the encoders faked: the same piece commands and joins, in the same order of output, never more than
    the pool's encodes at once, and the camera pieces may start before cut.mp4 is joined."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="prep-speed-rr-"))
        for n in ("take.mkv", "cam.mkv"):
            (self.tmp / n).write_bytes(b"x")
        import rawcut
        self.rawcut = rawcut
        fps = 30
        S = {"fps": fps, "frames": 3000, "files": [{"path": str(self.tmp / "take.mkv"), "frames": 3000, "start_frame": 0,
                                                    "start": 0, "dur": 100, "seek_off": 0.021,
                                                    "camera": {"path": str(self.tmp / "cam.mkv"), "lag": 5, "frames": 2990,
                                                               "seek_off": 0.021}}]}
        (self.tmp / "session.json").write_text(json.dumps(S))
        (self.tmp / "edl.json").write_text(json.dumps({"keeps": [[0, 700], [900, 2100], [2200, 2950]], "fps": fps, "dur": 90,
                                                       "reviewed": True}))
        rawcut.write_wav(str(self.tmp / "a48.wav"), __import__("numpy").zeros((48000 * 100, 2), "float32"), 48000)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_render(self, overlap):
        rc, log, live, peak, lock = self.rawcut, [], [0], [0], threading.Lock()

        def run(cmd, **kw):
            if "-f" in cmd and "concat" in cmd:
                Path(cmd[-1]).write_bytes(b"joined")
                with lock:
                    log.append(("join", os.path.basename(cmd[-1])))
            else:
                with lock:
                    live[0] += 1; peak[0] = max(peak[0], live[0]); log.append(("piece", tuple(cmd)))
                threading.Event().wait(0.02)
                Path(cmd[-1]).write_bytes(b"piece")
                with lock:
                    live[0] -= 1
            return subprocess.CompletedProcess(cmd, 0, "", "")

        def probe(path, *args):
            want = sum(e - s for s, e in json.loads((self.tmp / "edl.json").read_text())["keeps"])
            return {"streams": [{"nb_read_packets": str(want)}]}
        printed = []
        with mock.patch.object(rc, "OVERLAP_RENDER", overlap), mock.patch.object(rc.subprocess, "run", run), \
                mock.patch.object(rc, "ffprobe", probe), mock.patch("builtins.print", lambda *a, **k: printed.append(" ".join(map(str, a)))):
            rc.render(types.SimpleNamespace(dir=str(self.tmp), ignore_review=False, draft=False, low=False))
        pieces = sorted(c for k, c in log if k == "piece")
        joins = [c for k, c in log if k == "join"]
        first_cam = next(i for i, (k, c) in enumerate(log) if k == "piece" and os.path.basename(c[-1]).startswith("c-"))
        cut_join = log.index(("join", "cut.new.mp4"))
        wrote = [os.path.basename(p[6:].split(": ")[0]) for p in printed if p.startswith("wrote ")]
        shutil.rmtree(self.tmp / "_pieces")
        return pieces, joins, peak[0], first_cam < cut_join, wrote

    def test_overlap_runs_the_same_work(self):
        off = self.fake_render(False)
        on = self.fake_render(True)
        self.assertEqual(off[0], on[0])                       # the same piece commands
        self.assertEqual(off[1], on[1])                       # cut.mp4 joined first, then cam_cut.mp4
        self.assertEqual(off[4], on[4])                       # the same "wrote" lines, in order
        self.assertEqual(on[4], ["cut.mp4", "cam_cut.mp4"])
        self.assertEqual(len(on[0]), 14)                      # 7 pieces each
        self.assertLessEqual(on[2], 4)
        self.assertFalse(off[3])                              # before: the camera waited for cut.mp4's join
        self.assertTrue(on[3])


class AsrLightProbe(unittest.TestCase):
    def probe_model(self, light, cached=True):
        import asr
        seen = {}

        def run(cmd, **kw):
            seen["model"] = cmd[-1]
            return subprocess.CompletedProcess(cmd, 0, "", "")
        with mock.patch.object(asr, "LIGHT_PROBE", light), mock.patch.object(asr, "cached_model", return_value=cached), \
                mock.patch.dict(sys.modules, {"ctranslate2": types.SimpleNamespace(get_cuda_device_count=lambda: 1)}), \
                mock.patch.object(subprocess, "run", run):
            ok, _ = asr.gpu_ok("large-v3")
        return ok, seen["model"]

    def test_off_probes_the_real_model(self):
        self.assertEqual(self.probe_model(False), (True, "large-v3"))

    def test_on_probes_the_small_model_only_when_it_is_on_disk(self):
        import asr
        self.assertEqual(self.probe_model(True), (True, asr.PROBE_MODEL))
        self.assertEqual(self.probe_model(True, cached=False), (True, "large-v3"))   # never a download: the old probe


if __name__ == "__main__":
    unittest.main()
