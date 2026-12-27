"""picture_check.py and camera_check.py: every fault put in by hand is found, fair pictures stay quiet, and nothing is off by a frame."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit"))
import camera_check as cam
import picture_check as pc

N = 600
WIN = {"place": "pip", "win": {"x": 1512, "y": 582, "scale": .75}, "moves": False}
SCENES = [dict(id="title", frame0=0, frames=100, start=0, end=100 / 30, pg=WIN), dict(id="pan", frame0=100, frames=100, start=100 / 30, end=200 / 30, pg=WIN),
          dict(id="card", frame0=200, frames=300, start=200 / 30, end=500 / 30, pg=WIN), dict(id="end", frame0=500, frames=100, start=500 / 30, end=20, pg=WIN)]
SEAMS = [s["frame0"] for s in SCENES]


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf8")


def film():
    """Small pictures of a fair film: a still title for 3.3 s, a pan, a card with a slow count, a title. His face always moves."""
    wide = np.kron(np.random.default_rng(1).integers(20, 230, (15, 80)), np.ones((6, 6), int)).astype(np.uint8)
    f = np.full((N, pc.H, pc.W), 24, np.uint8)
    f[:100, 10:40, 10:90] = 200
    for k in range(100):
        f[100 + k] = wide[:, k:k + pc.W]
    f[200:500, 20:60, 20:60] = 140
    for k in range(300):
        f[200 + k, 65:70, 10:10 + k // 4] = 220
    f[500:, 30:50, 30:120] = 180
    for i in range(N):
        f[i, 55 + i % 9:70 + i % 9, 130:150] = 190
    return f


def rules(f, scenes=SCENES, seams=SEAMS, clips=()):
    sig = pc.Signals(len(f), 30.)
    pc.take(sig, f.astype(np.int16), 0, 0, pc.scene_map(len(f), scenes), pc.hold_masks(None, scenes))
    return pc.merge(pc.stray(sig, seams) + pc.black(sig) + pc.edges(sig, scenes) + pc.steps(sig) + pc.holds(sig, scenes) + pc.clips(sig, clips))


def names(found):
    return [(f["rule"], f["first"], f["last"]) for f in found]


def test_a_fair_film_is_quiet():
    assert rules(film()) == []


@pytest.mark.parametrize("at", [50, 100, 330, 499])
def test_one_wrong_frame(at):
    f = film()
    f[at] = 255 - f[at]
    assert names(rules(f)) == [("stray", at, at)]


def test_empty_first_frame_and_two_black_frames():
    f = film()
    f[500] = 24
    f[340:342] = 0
    assert names(rules(f)) == [("stray", 340, 341), ("stray", 500, 500)]
    assert "sudden black" in rules(f)[0]["note"]
    f = film()
    f[100] = 24                                  # the scene pans at once: too little calm for the first rule, listed as an edge
    assert names(rules(f)) == [("edge", 100, 100)]


def test_a_film_that_fades_in_from_black_is_only_mentioned():
    f = film()
    for a in (100, 330):
        f[a:a + 5] = 0
    assert names(rules(f)) == [("dip", 100, 104), ("dip", 330, 334)]
    assert "dip" in pc.LATER and "black" not in pc.LATER


def test_two_jumps_that_lead_somewhere_new_are_not_a_wrong_picture():
    f = film()
    f[330:] = np.maximum(f[330:], 90)
    f[332:] = np.maximum(f[332:], 170)
    assert [x[0] for x in names(rules(f)) if x[0] in ("stray", "double")] == ["double"]


@pytest.mark.parametrize("every", [2, 3])
def test_doubled_frames_in_a_pan(every):
    f = film()
    for k in range(120, 180):
        if k % every == every - 1:
            f[k] = f[k - 1]
    found = rules(f)
    assert [x["rule"] for x in found] == ["steps"] and 118 <= found[0]["first"] <= 124 and 175 <= found[0]["last"] <= 181


def test_dead_scene_ignores_his_face_and_the_moving_ground():
    f = film()
    f[215:425, 65:70, :120] = f[215, 65:70, :120]
    for i in range(N):
        f[i, 80:, ::4] = i % 200
    found = [x for x in rules(f) if x["rule"] == "hold"]
    assert [x["scene"] for x in found] == ["card"] and "7." in found[0]["note"]
    moving = [dict(s, pg={"place": "pip", "win": None, "moves": False}) for s in SCENES]      # the window is not masked: his face counts as motion
    assert not [x for x in rules(f, moving) if x["rule"] == "hold"]


def test_clip_that_stops_early(tmp_path, monkeypatch):
    f = film()
    f[197:200] = 24
    s, file = SCENES[1], tmp_path / "a.mp4"
    monkeypatch.setattr(pc, "seconds", lambda p: 10.)
    row = (s, file, 0., 97 / 30, 0.)
    found = rules(f, clips=[row])
    assert names(found) == [("clip", 197, 199)] and "0.10 s before its scene ends" in found[0]["note"]
    # the next clip takes over there, or the picture does not change: nothing to say
    sig = pc.Signals(N, 30.)
    pc.take(sig, f.astype(np.int16), 0, 0, pc.scene_map(N, SCENES), {})
    assert pc.clips(sig, [row, (s, file, 97 / 30, 3 / 30, 0.)]) == []
    pc.take(sig, film().astype(np.int16), 0, 0, pc.scene_map(N, SCENES), {})
    assert pc.clips(sig, [row]) == []


def encode(path, f, size=(320, 180)):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{pc.W}x{pc.H}", "-r", "30", "-i", "-", "-vf",
                    f"scale={size[0]}:{size[1]}:flags=neighbor", "-c:v", "libx264", "-threads", "2", "-crf", "12", "-pix_fmt", "yuv420p", str(path)], input=f.tobytes(), check=True)


@pytest.fixture
def project(tmp_path):
    f = film()
    f[330] = 250
    f[500] = 24
    encode(tmp_path / "out/x-v1.mp4", f)
    save(tmp_path / "full/tools/slices.json", SCENES)
    save(tmp_path / "raw/cut_words.json", [["hello", 10.9, 11.1, 0], ["there", 19., 19.2, 1]])
    return tmp_path


def test_a_real_file_in_parts_and_by_scene(project):
    mp4 = project / "out/x-v1.mp4"
    whole = pc.check(mp4, project, gpu=False, parts=1)
    parts = pc.check(mp4, project, gpu=False, parts=4)
    assert names(whole["findings"]) == names(parts["findings"]) == [("stray", 330, 330), ("stray", 500, 500)]
    assert whole["findings"][0]["words"] == "hello" and whole["findings"][0]["scene"] == "card"
    assert whole["looked_at"] == N and Path(whole["sheets"][0]).stat().st_size > 5000
    one = pc.check(mp4, project, only=["card"], gpu=False)
    assert names(one["findings"]) == [("stray", 330, 330), ("stray", 500, 500)] and one["looked_at"] < 400     # the cut after it belongs to it
    one = pc.check(mp4, project, only=["title"], gpu=False)
    assert one["findings"] == [] and one["looked_at"] <= 116
    with pytest.raises(SystemExit):
        pc.check(mp4, project, only=["nope"], gpu=False)


def test_a_look_at_a_few_scenes_leaves_the_report_of_the_whole_film_alone(project, monkeypatch, capsys):
    mp4 = project / "out/x-v1.mp4"
    whole = pc.check(mp4, project, gpu=False)
    kept = {p: p.read_bytes() for p in (project / "review").iterdir()}
    monkeypatch.setattr(sys, "argv", ["picture_check.py", str(mp4), "--project", str(project), "--scenes", "title", "--cpu"])
    pc.main()
    said = capsys.readouterr().out
    assert {p: p.read_bytes() for p in kept} == kept and json.loads((project / "review/picture-x-v1.json").read_text())["looked_at"] == N
    part = project / "review/picture-x-v1-scenes.json"
    assert str(part) in said and str(part.with_suffix(".jpg")) in said and json.loads(part.read_text())["looked_at"] < N
    assert whole["sheets"] == [str(project / "review/picture-x-v1.jpg")]
    pc.check(mp4, project, only=["title"], gpu=False, out=project / "mine.jpg")          # a name that is asked for is used
    assert (project / "mine.json").is_file()


def test_findings_and_odd_letters_in_his_words_are_no_failed_check(project):
    """render_slices.py takes any exit code but 0 for a check that stopped."""
    save(project / "raw/cut_words.json", [["\u2192", 10.9, 11.1, 0]])
    r = subprocess.run([sys.executable, "-B", pc.__file__, str(project / "out/x-v1.mp4"), "--project", str(project), "--cpu"], capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert r.returncode == 0 and b"WRONG PICTURE" in r.stdout, r.stderr
    (project / "out/x-v1.mp4").write_bytes(b"half a film")
    r = subprocess.run([sys.executable, "-B", pc.__file__, str(project / "out/x-v1.mp4"), "--project", str(project), "--cpu"], capture_output=True)
    assert r.returncode == 1


def test_a_gpu_decode_that_fails_falls_back_and_says_so(project, monkeypatch):
    monkeypatch.setattr(pc, "GPU", ["-hwaccel", "nothing_like_this"])
    r = pc.check(project / "out/x-v1.mp4", project)
    assert len(r["findings"]) == 2 and "without the GPU" in r["decode"]


def test_a_cut_off_file_is_an_error_not_a_clean_result(project, monkeypatch):
    monkeypatch.setattr(pc, "probe", lambda p: (N + 50, 30.))
    with pytest.raises(ValueError):
        pc.check(project / "out/x-v1.mp4", project, gpu=False)


def test_header_length_matches_ffprobe(project):
    mp4 = project / "out/x-v1.mp4"
    assert pc.picture_seconds(mp4) == pytest.approx(N / 30, abs=.01)
    (project / "no.mp4").write_bytes(b"not a film")
    assert pc.seconds(project / "no.mp4") is None


def still_film(tmp_path, seconds_each):
    """A film of cards on which nothing moves, each as many seconds long as asked for, and its project."""
    parts, scenes, at = [], [], 0
    for k, sec in enumerate(seconds_each):
        n = round(sec * 30)
        card = np.full((n, pc.H, pc.W), 24, np.uint8)
        card[:, 10 + 3 * k:20 + 3 * k, 10:120] = 200
        parts.append(card)
        scenes.append(dict(id=f"card-{k}", frame0=at, frames=n, start=at / 30, end=(at + n) / 30, pg={"place": "off", "win": None, "moves": False}))
        at += n
    encode(tmp_path / "out/still-v1.mp4", np.concatenate(parts))
    save(tmp_path / "full/tools/slices.json", scenes)
    save(tmp_path / "raw/cut_words.json", [["talking", i, i + .5, i] for i in range(at // 30)])
    return tmp_path / "out/still-v1.mp4"


def test_many_still_cards_do_not_flood_the_sheet(tmp_path, monkeypatch, capsys):
    from PIL import Image
    mp4, asked, real = still_film(tmp_path, [6, 8, 6.5, 9, 6, 7, 6, 6.2, 6, 6, 6, 6, 6, 4]), [], pc.grab
    monkeypatch.setattr(pc, "grab", lambda mp4, frames, *a: asked.append(frames) or real(mp4, frames, *a))
    r = pc.check(mp4, tmp_path, gpu=False)
    shown, text = [f for f in r["findings"] if f["pictured"]], [f for f in r["findings"] if not f["pictured"]]
    assert [f["scene"] for f in shown] == ["card-3", "card-1", "card-5"] and len(asked) == pc.HOLD_ROWS == 3      # the longest, and no others are fetched
    assert [f["scene"] for f in text] == ["card-0", "card-2", "card-4"] + [f"card-{k}" for k in range(6, 13)] and r["count"]["hold"] == 13
    assert all("talking" in f["words"] for f in text)
    assert len(r["sheets"]) == 1
    with_text = Image.open(r["sheets"][0]).height
    monkeypatch.setattr(pc, "check", lambda *a: r)
    monkeypatch.setattr(sys, "argv", ["picture_check.py", str(mp4)])
    pc.main()
    said = capsys.readouterr().out
    assert len(said.splitlines()) == 6 and all(f["scene"] in said for f in r["findings"])
    monkeypatch.setattr(pc, "share", lambda found: (found, []))
    pc.sheet(mp4, pc.Signals(r["frames"], 30.), shown, tmp_path / "bare.jpg", "x", False)
    assert with_text == Image.open(tmp_path / "bare.jpg").height + 34 + 22 * len(text)


def test_still_scenes_never_push_a_real_fault_off_its_row():
    fault = dict(rule="stray", first=900, last=900, scene="a", note="")
    holds = [dict(rule="hold", first=1000 * k, last=1000 * k + 200 + k, scene=str(k), note="") for k in range(1, 9)]
    rows, text = pc.share([fault] + holds)
    assert rows == [fault] + holds[:-4:-1] and text == holds[:-3]
    assert pc.share([fault] + holds[:2]) == ([fault, holds[1], holds[0]], [])


def test_a_shorter_sheet_takes_the_old_pages_away_and_nothing_else(project):
    mp4 = project / "out/x-v1.mp4"
    first = pc.check(mp4, project, gpu=False)
    page, other = project / "review/picture-x-v1-2.jpg", project / "review/picture-x-v1-3.jpg"
    page.write_bytes(b"old page")
    other.write_bytes(b"not of this sheet")
    save(project / "review/picture-x-v1.json", dict(first, sheets=first["sheets"] + [str(page)]))
    pc.check(mp4, project, gpu=False)
    assert not page.exists() and other.exists()


def test_a_rule_is_not_mentioned_beside_itself():
    edge = lambda k, note: dict(rule="edge", first=k, last=k, note=note)
    assert [f["note"] for f in pc.merge([edge(99, "a"), edge(100, "b")])] == ["a"]
    assert [f["note"] for f in pc.merge([edge(99, "a"), dict(rule="black", first=100, last=101, note="c")])] == ["c; also scene edge"]


def test_a_file_without_a_picture_or_a_length_is_one_plain_line(project):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", str(project / "sound.m4a")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(project / "out/x-v1.mp4"), "-c", "copy", str(project / "x.mkv")], check=True)
    for name, says in (("sound.m4a", "no picture"), ("x.mkv", "how many frames")):
        with pytest.raises(SystemExit) as e:
            pc.check(project / name, gpu=False)
        assert says in str(e.value)


# ---- his camera ----
def test_freezes_need_a_sure_run_and_take_their_neighbours():
    d = np.full(60, 1.)
    d[10:13] = .1
    assert cam.freezes(d) == []
    d[10:16] = .1
    d[18:24] = .35
    d[50:56] = .35
    assert cam.freezes(d, 100) == [(110, 124)]


def test_stutter_is_found_and_plain_motion_is_not():
    d = np.random.default_rng(2).uniform(.8, 1.2, 300)
    assert cam.doubled(d) == []
    d[100:160:3] = .03
    (a, b), = cam.doubled(d)
    assert a == 100 and b == 158


@pytest.fixture
def camera(tmp_path):
    rng = np.random.default_rng(5)
    f = np.repeat(np.repeat(rng.integers(40, 200, (900, pc.H // 6, pc.W // 8)), 6, 1), 8, 2).astype(np.uint8)
    base = f[0].astype(int)
    f = np.clip(base + (f.astype(int) - 120) // 16, 0, 255).astype(np.uint8)       # small motion everywhere
    f[400:412] = f[400]
    encode(tmp_path / "keep/cam.mp4", f)
    encode(tmp_path / "raw/review_cam_0.mp4", f)
    save(tmp_path / "raw/session.json", {"fps": 30.0, "files": [{"path": "x", "frames": 900, "start_frame": 0, "seek_off": 0,
         "camera": {"path": str(tmp_path / "keep/cam.mp4"), "lag": 3, "frames": 900, "seek_off": 0}, "pic_delay": 0}]})
    save(tmp_path / "raw/edl.auto.json", {"keeps": [[0, 900]]})
    return tmp_path


def test_a_frozen_camera_before_and_after_his_cut(camera, monkeypatch):
    r = cam.check(camera, gpu=False)
    # camera frames 401 to 411 are the same as 400; the take runs 3 frames ahead of the camera file
    assert r["cut"] == "edl.auto.json" and [(x["start"], x["end"]) for x in r["frozen"]] == [(round(404 / 30, 2), round(415 / 30, 2))]
    assert (camera / "raw/camera-drops.jpg").exists()
    save(camera / "raw/edl.json", {"keeps": [[100, 200], [380, 500]]})
    monkeypatch.setattr(pc, "scan", lambda *a, **k: pytest.fail("the scan must be reused"))
    r = cam.check(camera, gpu=False)
    assert r["cut"] == "edl.json" and [x["start"] for x in r["frozen"]] == [round((100 + 24) / 30, 2)]
    save(camera / "raw/edl.json", {"keeps": [[100, 200], [500, 700]]})
    assert cam.check(camera, gpu=False)["frozen"] == [] and not (camera / "raw/camera-drops.jpg").exists()


def test_a_new_light_copy_is_read_again(camera):
    cam.check(camera, gpu=False)
    light = camera / "raw/review_cam_0.mp4"
    encode(light, np.random.default_rng(6).integers(0, 255, (900, pc.H, pc.W)).astype(np.uint8))
    r = cam.check(camera, gpu=False)
    assert r["seconds"]["scan"] > 0 and r["frozen"] == []


def test_the_raw_folder_is_refused_and_nothing_is_left_behind(camera):
    with pytest.raises(SystemExit) as e:
        cam.check(camera / "raw", gpu=False)
    assert "not its raw folder" in str(e.value) and not (camera / "raw/raw").exists()
    with pytest.raises(SystemExit) as e:
        cam.check(camera / "nothing", gpu=False)
    assert "run the prep first" in str(e.value) and not (camera / "nothing").exists()


def cut_page(raw, monkeypatch):
    """The cut page's own Review on this raw folder, as `server.py work/<id>/raw` makes it. Only the sound and the copies are left out."""
    from tools.cut_review import server
    if "camera_check.py" not in Path(server.__file__).read_text(encoding="utf8"):
        pytest.skip("the hook in tools/cut_review/server.py is not in yet")
    state = {"S": json.loads((raw / "session.json").read_text()), "keeps": [], "fps": 30.0}
    for name, make in dict(load_state=lambda d: state, open_audio=lambda d: None, peaks=lambda a: b"",
                           videos=lambda d, S, done=None: None).items():
        monkeypatch.setattr(server.core, name, make)
    return server.Review(str(raw), render=False)


def wait(check, seconds=180):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(.2)
    return False


def test_the_cut_page_runs_the_camera_check(camera, monkeypatch):
    raw = camera / "raw"
    log = raw / "camera_check.log"
    cut_page(raw, monkeypatch)
    assert wait(lambda: log.exists() and "camera check on" in log.read_text(encoding="utf8")), log.exists() and log.read_text(encoding="utf8")
    found = json.loads((raw / "camera-drops.json").read_text(encoding="utf8"))
    assert [x["start"] for x in found["frozen"]] == [round(404 / 30, 2)] and not (raw / "raw").exists()


def test_a_take_without_its_own_camera_starts_no_check(camera, monkeypatch):
    raw = camera / "raw"                         # the page shows the screen recording then, and a still screen is not a frozen camera
    session = json.loads((raw / "session.json").read_text())
    del session["files"][0]["camera"]
    save(raw / "session.json", session)
    page = cut_page(raw, monkeypatch)
    assert len(page.video) == 1
    time.sleep(2)
    assert not (raw / "camera_check.log").exists()


def test_a_camera_check_that_fails_under_the_cut_page_says_why(camera, monkeypatch):
    raw = camera / "raw"
    (raw / "review_cam_0.mp4").unlink()
    cut_page(raw, monkeypatch)
    assert wait(lambda: "light camera copy is not there yet" in ((raw / "camera_check.log").read_text(encoding="utf8") if (raw / "camera_check.log").exists() else ""))


# ---- computers other than the one it was written on ----
def test_from_bytes_names_its_byte_order():
    """The default byte order only exists since Python 3.11; this repo promises 3.10."""
    import re
    root = Path(__file__).resolve().parents[2]
    files = [*root.glob("tools/*.py"), *root.glob("templates/charcoal/build_kit/*.py")]
    bare = [f"{f.name}: {line.strip()}" for f in files for line in f.read_text(encoding="utf8").splitlines()
            if len(re.findall(r"from_bytes\(", line)) > len(re.findall(r'"(?:big|little)"', line))]
    assert files and not bare


def test_both_renderers_make_the_sheet_and_only_an_nvidia_card_counts(monkeypatch):
    from types import SimpleNamespace as NS
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit"))
    import render_slices, render_slices_x264
    ran = []
    monkeypatch.setattr(render_slices.subprocess, "run", lambda cmd, **k: ran.append(cmd) or NS(stdout=" V....D h264_nvenc ", returncode=0))
    job = NS(out="v1.mp4", home="work/film")
    render_slices.picture_sheet(NS(rev="v1", res=""), job)
    assert len(ran) == 1 and "picture_check.py" in ran[0][2]
    render_slices.picture_sheet(NS(rev="v1", res="4k"), job); render_slices.picture_sheet(NS(rev="final", res=""), job)
    assert len(ran) == 1
    assert "render_slices.picture_sheet(a, job)" in Path(render_slices_x264.__file__).read_text(encoding="utf8")
    monkeypatch.setattr(render_slices.shutil, "which", lambda name: None)
    assert not render_slices.nvidia()                       # ffmpeg lists the encoder, but there is no NVIDIA driver
    monkeypatch.setattr(render_slices.shutil, "which", lambda name: name)
    assert render_slices.nvidia()
