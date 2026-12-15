"""First-picture checks on isolated files. These tests require no camera, GPU or browser."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace as NS

import numpy as np
import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "beat_render")]
import capture_checks as early
import face_retime as face
from common import expected_cuts


CROP = [320, 260, 40, 12]
JOB = (CROP, face.parse_scale("1280x-2", *CROP[:2]), "unused")


@pytest.mark.parametrize("reason", ["fps", "source", "count", "reuse", "crop", "scale", "multiple", "off"])
def test_single_pass_selection_is_narrow(monkeypatch, reason):
    monkeypatch.delenv("CLAUDE_EDIT_FACE_SINGLE_PASS", raising=False)
    info = {"fps": 30, "identity_source": True, "frames": "60"}
    assert face.identity_job(info, 60, CROP, [JOB], False)
    jobs = [JOB]
    if reason == "fps":
        info["fps"] = 60
    if reason == "source":
        info["identity_source"] = False
    if reason == "count":
        info["frames"] = "61"
    if reason == "crop":
        jobs = [([320, 260, 0, 0], JOB[1], "test")]
    if reason == "scale":
        jobs = [(CROP, (1920, 1080), "test")]
    if reason == "multiple":
        jobs *= 2
    if reason == "off":
        monkeypatch.setenv("CLAUDE_EDIT_FACE_SINGLE_PASS", "0")
    assert not face.identity_job(info, 60, CROP, jobs, reason == "reuse")


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="requires FFmpeg")
def test_single_pass_has_identical_frames_clock_color_and_map(tmp_path, monkeypatch, capsys):
    src = tmp_path / "source.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=480x320:rate=30:duration=1",
                    "-vf", "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                    "-metadata", "title=source only", "-metadata:s:v:0", "language=spa",
                    "-metadata:s:v:0", "handler_name=original camera",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
    crop = ":".join(map(str, CROP))

    def run(tag, setting):
        path = tmp_path / (tag + ".mp4")
        mp = tmp_path / (tag + ".json")
        monkeypatch.setenv("CLAUDE_EDIT_FACE_SINGLE_PASS", setting)
        face.main([str(src), "--map", str(mp), "--proxy-crop", crop, "--crop", crop,
                   "--scale", "1280x-2", "--out", str(path)])
        return path.read_bytes(), json.loads(mp.read_bytes())

    control = run("control", "0")
    assert run("combined", "1") == control
    assert "verified single-pass" in capsys.readouterr().err
    # A truncated proxy is never installed. The regular pipeline can still succeed.
    original = face.read_proxy
    monkeypatch.setattr(face, "read_proxy", lambda cmd, w, h: original(cmd, w, h)[:-1] if "-map" in cmd
                        else original(cmd, w, h))
    assert run("fallback", "1") == control
    assert "Using separate map" in capsys.readouterr().err
    assert not list(tmp_path.glob(".face-*"))


@pytest.mark.parametrize("failed", ["missing", "partial", "always"])
def test_geometry_cannot_publish_partial_frames(tmp_path, monkeypatch, failed):
    from beat_check import geometry
    monkeypatch.delenv("CLAUDE_EDIT_BATCH_MEASURE", raising=False)
    attempts = []
    jobs = [{"frame": f, "geometry": {}, "text_containers": {}} for f in (3, 12)]
    complete = {"frames": {"3": {}, "12": {}}}

    def measure(command, env, **kw):
        attempts.append(env.get("CLAUDE_EDIT_BATCH_MEASURE"))
        job = json.loads(Path(command[-1]).read_bytes())
        assert set(job["frames"]) == {"3", "12"}
        path = Path(job["out"])
        assert not path.exists()
        if attempts[-1] == "0" and failed != "always":
            path.write_text(json.dumps(complete))
        elif failed != "missing":
            path.write_text(json.dumps({"frames": {"3": {}}}))

    monkeypatch.setattr(geometry.subprocess, "run", measure)
    if failed == "always":
        with pytest.raises(ValueError, match="incomplete geometry"):
            geometry.run_measure(tmp_path, 30, jobs, {"total_frames": 20})
    else:
        assert geometry.run_measure(tmp_path, 30, jobs, {"total_frames": 20}) == complete
    assert attempts == [None, "0"]


def make_watcher(tmp, monkeypatch):
    events = []
    beats = [{"beat_id": str(i), "layout": "split" if i == 0 else "other",
              "start_frame": i * 30, "end_frame": i * 30 + 30} for i in range(3)]
    paths = {beat["beat_id"]: tmp / beat["beat_id"] for beat in beats}
    for folder in paths.values():
        folder.mkdir()
        (folder / "segment.mp4").write_bytes(b"first")
    monkeypatch.setattr(early, "edges", lambda *a: ([1], [2]))
    monkeypatch.setattr(early, "warnings", lambda left, right, at, cuts: [{"frames": [at], "type": "doubles"}])

    def inspect(beat, folder):
        events.append(beat["beat_id"])
        return dict(problem=None, data=(folder / "segment.mp4").read_bytes())

    run = NS(beats={b["beat_id"]: b for b in beats}, frame_size=(540, 960), inspect=inspect,
             lock={"beats": beats, "fps": 30}, map={"shared": {"timing": {"windows": [["w", 0, 2]]}}})
    return early.CaptureChecks(run, paths), paths, events


def test_only_complete_adjacent_segments_are_checked(tmp_path, monkeypatch):
    watcher, paths, calls = make_watcher(tmp_path, monkeypatch)
    assert expected_cuts(watcher.run.lock, watcher.run.map) == [0, 30, 60]
    for i in ("0", "2"):
        (paths[i] / "segment.mp4.json").write_bytes(b"{}")
    with watcher.during(True):
        until = time.monotonic() + 4
        while len(calls) < 2 and time.monotonic() < until:
            time.sleep(.02)
        assert calls == ["0", "2"] and not watcher.alerts
        (paths["1"] / "segment.mp4.json").write_bytes(b"{}")
        while len(watcher.alerts) < 2 and time.monotonic() < until:
            time.sleep(.02)
    assert [h["frames"] for h in watcher.alerts] == [[30], [60]]
    assert watcher.inspect("0")["data"] == b"first"
    # An edit with the same size and timestamps must still force a new inspection.
    file = paths["1"] / "segment.mp4"
    before = file.stat()
    file.write_bytes(b"other")
    os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert watcher.inspect("1")["data"] == b"other"
    (paths["2"] / "segment.mp4.json").write_bytes(b'{"new":true}')
    assert watcher.inspect("2")["data"] == b"first"
    assert calls == ["0", "2", "1", "1", "2"]


def test_watcher_error_leaves_regular_inspection_in_charge(tmp_path, monkeypatch):
    watcher, paths, calls = make_watcher(tmp_path, monkeypatch)
    monkeypatch.setattr(watcher, "watch", lambda: (_ for _ in ()).throw(ValueError("bad advisory")))
    with watcher.during(True):
        pass
    assert watcher.inspect("0")["data"] == b"first" and calls == ["0"]


def test_flash_detector_uses_full_frame_numbers_and_same_thresholds():
    black = np.zeros((90, 160), np.uint8)
    white = np.full_like(black, 255)
    assert not list(early.warnings([black] * 24, [black] * 24, 230, [230]))
    alarms = list(early.warnings([black] * 24, [white] + [black] * 23, 230, [230]))
    assert any(230 in row["frames"] for row in alarms)
