"""The faster cut: pieces made while he listens, the sound encoded once, one-pass joins, claps, parallel copies."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace as NS

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import clap_sync
import cut_binding as cb
from cut_review import core, server
from edit_evidence import read
import rawcut
from test_clap_sync import put, silence, word
from test_cut_v3 import accept_fixture, take  # noqa: F401 (a fixture)

KIT = HERE.parents[1] / "templates/charcoal/build_kit"
sys.path.insert(0, str(KIT))
import face_track
sys.modules.pop("new_project", None)          # both kits have one, and another test file may have loaded the other
import new_project


class Tools:
    """A stand-in for ffmpeg and ffprobe: every file says how many frames it holds."""
    def __init__(self, monkeypatch, one_pass=True):
        self.made, self.sound, self.joins, self.one_pass = [], 0, [], one_pass
        monkeypatch.setattr(rawcut, "FAST_JOIN", True)
        monkeypatch.setattr(rawcut, "ffmpeg_version", lambda: "ffmpeg version test")
        monkeypatch.setattr(rawcut.subprocess, "run", self.run)
        monkeypatch.setattr(rawcut, "ffprobe", lambda path, *a: {"streams": [{"nb_read_packets": Path(path).read_text().split()[-1]}]})

    def run(self, cmd, **kwargs):
        out = Path(cmd[-1])
        if "concat" in cmd:
            self.joins.append("one pass" if "-moov_size" in cmd else "two passes")
            if "-moov_size" in cmd and not self.one_pass:
                out.write_text("half a file 1")
                return NS(returncode=1, stderr="reserved_moov_size is too small")
            listed = Path(cmd[cmd.index("-i") + 1])
            files = [listed.parent / x[6:-1] for x in listed.read_text().splitlines() if x.startswith("file ")]
            out.write_text(f"joined {sum(int(Path(f).read_text().split()[-1]) for f in files)}")
        elif "0:a" in cmd:
            self.sound += 1; out.write_text("sound 0")
        else:
            n = int(cmd[cmd.index("-frames:v") + 1])
            self.made.append(n); out.write_text(f"{cmd[cmd.index('-ss') + 1]} frames {n}")
        return NS(returncode=0, stderr="")


def moved(k, delta=-4):
    """He moves the end of the last line in the page; the page saves it and nothing else."""
    st = core.load_state(k.raw); keeps = [r[:] for r in st["auto"]]; keeps[-1][1] += delta
    st["keeps"] = core.norm(keeps, st["S"]); core.save_draft(k.raw, st)
    return st


def test_pieces_ahead_leave_the_cut_alone_and_his_approve_only_joins(take, monkeypatch):
    k = take; tools = Tools(monkeypatch); k.args.draft = k.args.low = True
    rawcut.render(k.args)
    state = moved(k)
    watched = [f for f in k.raw.iterdir() if f.is_file() and f.suffix != ".lock"]
    before = {f.name: f.read_bytes() for f in watched}; tools.made.clear(); tools.joins.clear(); tools.sound = 0
    rawcut.pieces(NS(dir=str(k.raw), ignore_review=False))
    assert {f.name: f.read_bytes() for f in watched} == before
    assert len(tools.made) == 1 and tools.sound == 1 and not tools.joins
    st = core.load_state(k.raw); assert st["keeps"] == state["keeps"]
    accept_fixture(k); tools.made.clear()
    k.args.draft = k.args.low = False
    rawcut.render(k.args)
    assert not tools.made and tools.sound == 1 and tools.joins == ["one pass"]
    done = read(k.raw / "rendered.json")
    assert done["reviewed"] and done["keeps"] == state["keeps"] and cb.current_render(k.raw, read(k.raw / "edl.json"), done, verify=True)
    # the record make_clips.py reads: the bytes of the cut, and which piece holds which frames
    frames = read(k.raw / "cut_frames.json")["cut.mp4"]
    assert frames["sha256"] == cb.sha(k.raw / "cut.mp4") and sum(n for _, n in frames["pieces"]) == sum(b - a for a, b in state["keeps"])
    # what the draft needed and this cut does not is gone, the sound included
    assert len(list((k.raw / "_pieces").glob("a-*.m4a"))) == 1


def test_changed_piece_or_sound_is_never_reused(take, monkeypatch):
    k = take; tools = Tools(monkeypatch); k.args.draft = True
    rawcut.render(k.args)
    for pattern, again in (("a-*.m4a", "sound"), ("s-*.mp4", "piece")):
        file = next((k.raw / "_pieces").glob(pattern)); text = file.read_text()
        file.write_text(text.replace(text[0], "#", 1)); (k.raw / "rendered.json").unlink()
        tools.made.clear(); tools.sound = 0
        rawcut.render(k.args)
        assert (tools.sound, len(tools.made)) == ((1, 0) if again == "sound" else (0, 1))


def test_new_samples_get_a_new_sound(take, monkeypatch):
    k = take; tools = Tools(monkeypatch); k.args.draft = True
    rawcut.render(k.args); first = {f.name for f in (k.raw / "_pieces").glob("a-*")}
    monkeypatch.setattr(rawcut, "ffmpeg_version", lambda: "ffmpeg version next"); (k.raw / "rendered.json").unlink()
    rawcut.render(k.args)
    assert tools.sound == 2 and {f.name for f in (k.raw / "_pieces").glob("a-*")} != first


def test_join_falls_back_to_two_passes_and_says_so(take, monkeypatch, capsys):
    k = take; tools = Tools(monkeypatch, one_pass=False); k.args.draft = True
    rawcut.render(k.args)
    assert tools.joins == ["one pass", "two passes"] and "old way" in capsys.readouterr().out
    assert (k.raw / "cut.mp4").read_text().startswith("joined")


def test_nothing_ahead_without_saved_joins(take, monkeypatch, capsys):
    tools = Tools(monkeypatch)
    rawcut.pieces(NS(dir=str(take.raw), ignore_review=False))
    assert "nothing to make ahead" in capsys.readouterr().out and not tools.made


def test_page_makes_moved_joins_ahead_once_he_pauses(take, monkeypatch):
    k = take; started = []

    class Child:
        def __init__(self, cmd, **kwargs):
            started.append(cmd[2]); self.pid = 0

        def poll(self):
            return 0

    monkeypatch.setattr(server.core, "videos", lambda *a, **b: None)
    monkeypatch.setattr(server.subprocess, "Popen", Child)
    monkeypatch.setattr(server, "AHEAD_QUIET", .3)
    monkeypatch.setattr(server.Review.keep_ahead, "__defaults__", (.3, .02))
    review = server.Review(str(k.raw))
    try:
        time.sleep(.6); assert started == ["render"]                  # the draft, and no pieces: he moved nothing
        keeps = [r[:] for r in review.st["keeps"]]; keeps[-1][1] -= 3
        review.put({"v": review.v, "keeps": keeps}); time.sleep(.1); assert started == ["render"]
        time.sleep(.6); assert started == ["render", "pieces"]        # once, after he left them alone
        monkeypatch.setenv("RAWCUT_AHEAD", "0"); keeps[-1][1] -= 3
        review.put({"v": review.v, "keeps": keeps}); time.sleep(.6); assert started == ["render", "pieces"]
    finally:
        review.close()


# ---------- claps ----------

def gated(peak_db, ms=6):
    n = clap_sync.SR * ms // 1000
    return (10 ** (peak_db / 20) * np.sin(2 * np.pi * 900 * np.arange(n) / clap_sync.SR) * np.hanning(n)).astype(np.float32)


def test_soft_claps_out_of_a_closed_gate_are_found_in_rhythm():
    x = np.zeros_like(silence(8))
    for t, db in ((2.0, -11.2), (2.45, -9.0), (2.94, -10.5)):
        put(x, t, gated(db))
    assert [round(t, 2) for t, _ in clap_sync.find_claps(x)] == [2.0, 2.45, 2.94]
    alone = np.zeros_like(x); put(alone, 2.0, gated(-11.2)); put(alone, 5.0, gated(-11.2))
    assert clap_sync.find_claps(alone) == []


def test_soft_knocks_over_room_noise_or_speech_are_not_claps():
    rng = np.random.default_rng(3)
    x = rng.normal(0, 2e-3, 8 * clap_sync.SR).astype(np.float32)      # an open microphone: under 60 dB of rise
    for t in (2.0, 2.5, 3.0):
        put(x, t, gated(-11.0))
    for t in (4.0, 4.5, 5.0):
        put(x, t, word(-10.0))
    assert clap_sync.find_claps(x) == []


@pytest.mark.parametrize("late", [-0.19, 0.08])
def test_one_offset_fits_all_claps(monkeypatch, late):
    """Hands closing fast and stopping dead, then a slower swing back that also ends: the second must not win."""
    fps, claps = 30., [(2.0, -9.), (2.47, -9.), (2.98, -9.)]
    n = int(6 * fps); grid = np.zeros((n, 180, 320), np.float32)
    level = np.zeros(n)
    for t, _ in claps:
        hit = t + late
        for f in range(n):
            at = f / fps - hit
            if -.17 < at < 0: level[f] = 60
            if .12 < at < .22: level[f] = 14
    rng = np.random.default_rng(1); noise = rng.random((80, 80))
    for f in range(n):
        grid[f, 60:140, 200:280] = level[f] * (noise if f % 2 else 1 - noise)
    monkeypatch.setattr(clap_sync, "gray", lambda path, t0, secs: grid[round(t0 * fps):round((t0 + secs) * fps)])
    found, note = clap_sync.stops("x", claps, fps)
    assert all(t is not None and abs(t - c - late) < .05 for t, (c, _) in zip(found, claps)), (found, note)


# ---------- clips that survive a new cut ----------

def clip_tool(tmp_path, monkeypatch, pieces, digest="a" * 64):
    import runpy
    project = tmp_path / "work/x/full"; (project / "tools").mkdir(parents=True); (tmp_path / "work/x/raw").mkdir()
    (project / "tools/clips.json").write_text("[]")
    (tmp_path / "work/x/raw/cut_frames.json").write_text(json.dumps({"cam_cut.mp4": {"sha256": digest, "fps": 30, "pieces": pieces}}))
    monkeypatch.chdir(project)
    return runpy.run_path(str(KIT / "tools/make_clips.py"), run_name="clips")["shown"]


def test_clip_identity_is_its_frames_not_its_place(tmp_path, monkeypatch):
    shown = clip_tool(tmp_path, monkeypatch, [["p1", 100], ["p2", 50], ["p3", 200]])
    base = {"src": "cam", "raw_sha256": "a" * 64, "frames": 60, "start": 3.0}       # frames 90-149: ten of p1, fifty of p2
    a = shown(base); assert a
    (tmp_path / "work/x/raw/cut_frames.json").write_text("{}")
    later = clip_tool(tmp_path / "b", monkeypatch, [["new", 30], ["p1", 100], ["p2", 50]])
    assert later(dict(base, start=4.0)) == a                          # one second later in the new cut
    assert later(dict(base, start=4.0 + 1 / 30)) != a                 # one frame off
    assert later(dict(base, start=3.99)) == a                         # the same first frame, a third of a frame away
    assert later(dict(base, start=3.98)) != a                         # more than half a frame: the file's clock differs
    assert later(dict(base, start=4.0, frames=59)) != a
    assert later(dict(base, start=4.0, raw_sha256="b" * 64)) is None  # another file than the record describes
    assert later(dict(base, start=5.5)) is None                       # runs past the end


# ---------- face track and camera copy ----------

def test_track_stretches_fall_back_to_one_go(tmp_path, monkeypatch):
    sys.path.insert(0, str(KIT)); import face_track
    said = []
    monkeypatch.setattr(face_track, "watched", lambda cmd: (1, "no decoder"))
    monkeypatch.setattr(face_track.subprocess, "run", lambda *a, **b: NS(returncode=0, stdout='{"streams":[{"duration":"300.0"}]}'))
    assert face_track.build_parts("cam.mp4", "8:10:0:0", tmp_path / "face.mp4", 4, said.append) is None
    assert "in one go" in said[0] and not list(tmp_path.iterdir())


def test_camera_copy_only_splits_what_is_proven(monkeypatch):
    def probe(rate, start, secs):
        data = {"streams": [{"r_frame_rate": rate}], "format": {"duration": str(secs), "start_time": str(start)}}
        monkeypatch.setattr(core.subprocess, "run", lambda *a, **b: NS(returncode=0, stdout=json.dumps(data)))
        return core.video_parts("in.mkv", "out", 3, ["-r", "30", "x"])
    assert probe("60/1", 0, 900) is False and probe("30/1", .021, 900) is False and probe("30/1", 0, 70) is False


# ---------- times inside a stretch he cut ----------

def test_a_time_in_removed_footage_lands_on_the_cut(tmp_path):
    line = next(x for x in (KIT / "tools/kit.mjs").read_text("utf8").splitlines() if x.startswith("export const mapT"))
    code = "const RETIME=[[10,1],[100,-5],[200,-2]];" + line.replace("export ", "") + "console.log(JSON.stringify([5,10,10.5,94,97,99.999,100.5,199,201].map(mapT)))"
    got = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert np.allclose(got, [5, 10, 11.5, 95, 96, 96, 96.5, 194, 195], atol=.0021)
    assert (np.diff(got) > -.0021).all()                             # in order, but for the rounding of a join


# ---------- the face track of a new cut, from the one before it ----------

def md5s(file):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(file), "-map", "0:v", "-f", "framemd5", "-"], capture_output=True, text=True, check=True).stdout
    return [line.split(",")[-1].strip() for line in out.splitlines() if not line.startswith("#")]


@pytest.fixture(scope="module")
def faces(tmp_path_factory):
    """Two cuts of one recording (1280x720), the first with its face track. Every frame of testsrc2 is different."""
    d = tmp_path_factory.mktemp("faces")
    ff = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True, capture_output=True)

    def piece(name, first, n):
        ff("-f", "lavfi", "-i", f"testsrc2=s=1280x720:r=30,trim=start_frame={first}:end_frame={first + n},setpts=PTS-STARTPTS",
           "-c:v", "h264_nvenc", "-cq", "17", "-pix_fmt", "yuv420p", d / f"{name}.mp4")
        return [name, n]

    def cut(pieces, name):
        (d / "list.txt").write_text("".join(f"file '{(d / (k + '.mp4')).as_posix()}'\nduration {n / 30:.6f}\n" for k, n in pieces))
        ff("-f", "concat", "-safe", "0", "-i", d / "list.txt", "-c", "copy", d / name)
    try:
        a, b, c, b2, x = piece("a", 0, 100), piece("b", 300, 77), piece("c", 600, 201), piece("b2", 304, 73), piece("x", 2000, 41)
    except subprocess.CalledProcessError:
        pytest.skip("no NVENC here")
    old, new = [a, b, c], [a, b2, c, x]
    cut(old, "cam1.mp4"); cut(new, "cam2.mp4")
    face_track.build_base(d / "cam1.mp4", "576:720:300:0", d / "face.mp4", log=lambda *a: None)
    return NS(d=d, old=old, new=new, crop="576:720:300:0")


def test_unchanged_footage_is_copied_and_the_rest_shows_the_right_frame(faces, tmp_path):
    k = faces; quiet = lambda *a: None
    n = face_track.build_again(k.d / "face.mp4", k.old, k.d / "cam2.mp4", k.new, k.crop, tmp_path / "new.mp4", quiet)
    assert n == 415
    was, now = md5s(k.d / "face.mp4"), md5s(tmp_path / "new.mp4")
    assert len(now) == 415 and now[:90] == was[:90] and now[210:360] == was[214:364]        # whole groups, bit for bit
    face_track.build_base(k.d / "cam2.mp4", k.crop, tmp_path / "whole.mp4", log=quiet)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "whole.mp4"), "-i", str(tmp_path / "new.mp4"), "-lavfi", "psnr=stats_file=-",
                        "-f", "null", "-"], capture_output=True, text=True)
    low = [float(x.split("psnr_y:")[1].split()[0]) for x in r.stdout.splitlines() if "psnr_y:" in x]
    assert len(low) == 415 and min(low) > 40                                  # a frame out of place gives about 20
    # a repair can still be spliced into it: four track frames off the end of the first line
    assert face_track.splice(tmp_path / "new.mp4", k.d / "cam2.mp4", k.crop, [{"at": 200, "n": -8}], tmp_path / "cut.mp4", quiet) == 411
    assert md5s(tmp_path / "cut.mp4")[-150:-60] == now[-150:-60]


def test_a_track_that_does_not_fit_is_never_used(faces, tmp_path):
    k = faces; out = tmp_path / "new.mp4"; quiet = lambda *a: None
    again = lambda old, new: face_track.build_again(k.d / "face.mp4", old, k.d / "cam2.mp4", new, k.crop, out, quiet)
    assert again([k.old[0], ["b", 78], k.old[2]], k.new) is None              # not the frames this track has
    assert again(k.old, [["z", 200], ["y", 215]]) is None                     # nothing in common: build it whole
    assert again(k.old, [*k.new, ["more", 500]]) is None and not out.exists()  # the camera cut ends before its list does


def test_receipt_must_match_crop_file_and_cut(faces, tmp_path, monkeypatch):
    k = faces; raw, assets = tmp_path / "raw", tmp_path / "assets"; raw.mkdir(); assets.mkdir()
    shutil.copy2(k.d / "cam2.mp4", raw / "cam_cut.mp4"); shutil.copy2(k.d / "face.mp4", assets / "face.before-draft.mp4")
    st = (raw / "cam_cut.mp4").stat(); used = []
    monkeypatch.setattr(face_track, "build_again", lambda old, *a, **b: used.append(old.name) or 415)

    def put(crop=k.crop, sha=None, fps=30, stamp=(st.st_size, st.st_mtime_ns)):
        (raw / "cut_frames.json").write_text(json.dumps({"cam_cut.mp4": {"sha256": "s", "fps": fps, "pieces": k.new}}))
        (raw / "rendered.json").write_text(json.dumps({"outputs": {"cam_cut.mp4": {"sha256": "s", "stamp": list(stamp)}}}))
        old = assets / "face.before-draft.mp4"
        (assets / "face.before-draft.json").write_text(json.dumps({"key": new_project.face_key(crop), "pieces": k.old, "size": old.stat().st_size,
                                                                   "sha256": sha or new_project.sha(old)}))
        return new_project.face_again(raw, assets, k.crop)
    assert put() == 415 and used == ["face.before-draft.mp4"]
    assert put(crop="576:720:301:0") is None and put(sha="0" * 64) is None and put(fps=60) is None and put(stamp=(1, 2)) is None
    monkeypatch.setenv("FACE_REUSE", "0"); assert put() is None and len(used) == 1
