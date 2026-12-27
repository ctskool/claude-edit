"""Stills, a preflight and a render may want the same clip at the same moment: it is made once, everybody gets the whole file, nobody fails."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
from edit_evidence import sha  # noqa: E402
from long_clips import into_place  # noqa: E402

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
TOOL = KIT / "tools/make_clips.py"


@pytest.fixture
def full(tmp_path):
    full = tmp_path / "full"
    (full / "tools").mkdir(parents=True)
    (full / "assets/clips").mkdir(parents=True)
    (tmp_path / "raw").mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=30:duration=3", "-c:v", "libx264",
                    str(tmp_path / "raw/cut.mp4")], check=True)
    return full


def ask(full, crop, clips=3):
    """The scenes want this crop now."""
    rows = [{"id": f"s{i}", "src": "screen", "crop": [crop, 2 * i, 400, 300], "start": .1 * i, "end": .1 * i + 1.5, "w": 400, "h": 300,
             "file": f"assets/clips/s{i}.mp4"} for i in range(clips)]
    (full / "tools/clips.json").write_text(json.dumps(rows))
    return rows


def start(full):
    return subprocess.Popen([sys.executable, "-B", str(TOOL), "--all"], cwd=full, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def right(full, row):
    file = full / row["file"]
    receipt = json.loads(file.with_suffix(".json").read_text("utf8"))
    return receipt["clip_sha256"] == sha(file) and receipt["crop"] == row["crop"]


def test_many_at_once_make_each_clip_once(full):
    for turn in range(6):
        rows = ask(full, 2 * turn)
        said = [(p.communicate(timeout=120)[0], p.returncode) for p in [start(full) for _ in range(4)]]
        assert [code for _, code in said] == [0] * 4, said
        words = [line.split()[0] for text, _ in said for line in text.splitlines()[:3]]
        assert words.count("made") == 3 and words.count("ok") == 9, said          # one made it, the others took it
        assert all(right(full, row) for row in rows)
        assert sorted({p.suffix for p in (full / "assets/clips").iterdir()}) == [".json", ".mp4"]


def test_somebody_reading_the_old_clip_only_delays_the_new_one(full):
    ask(full, 0, 1)
    assert start(full).communicate(timeout=60)[0].startswith("made")
    row, old = ask(full, 20, 1)[0], (full / "assets/clips/s0.mp4").read_bytes()
    with (full / row["file"]).open("rb") as reader:
        p = start(full)
        time.sleep(2.5)
        if os.name == "nt":                                                       # elsewhere an open file can be replaced
            assert p.poll() is None
        assert reader.read() == old                                               # whoever reads has the whole old one
    text = p.communicate(timeout=60)[0]
    assert p.returncode == 0 and text.startswith("made") and right(full, row)


def test_a_maker_that_was_killed_holds_nobody_up(full):
    row = ask(full, 0, 1)[0]
    lock = full / ".hyperframes/clip-locks/clips-s0.lock"
    code = f"import sys,time; sys.path.insert(0,{str(ROOT / 'tools')!r}); from edit_files import exclusive\nwith exclusive({str(lock)!r}): print('held', flush=True); time.sleep(60)"
    holder = subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "held"
    p = start(full)
    time.sleep(1.5)
    assert p.poll() is None and not (full / row["file"]).exists()                 # it waits for the one that has the turn
    holder.kill()
    holder.wait()
    assert p.communicate(timeout=60)[0].startswith("made") and p.returncode == 0 and right(full, row)


def test_a_file_that_stays_in_use_is_said_and_nothing_is_lost(tmp_path):
    new, old = tmp_path / "new", tmp_path / "old"
    new.write_bytes(b"new")
    old.write_bytes(b"old")
    if os.name == "nt":
        with old.open("rb"):
            began = time.monotonic()
            with pytest.raises(PermissionError):
                into_place(new, old, wait=.3)
            assert .3 <= time.monotonic() - began < 3 and old.read_bytes() == b"old" and new.exists()
    into_place(new, old)
    assert old.read_bytes() == b"new" and not new.exists()


def test_two_builds_of_one_face_track_do_not_meet(tmp_path):
    cam = tmp_path / "cam.mp4"
    made = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=8", "-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", str(cam)], capture_output=True)
    if made.returncode:
        pytest.skip("no NVENC here")
    run = [sys.executable, "-B", str(KIT / "face_track.py"), "base", str(cam), "576:720:300:0", str(tmp_path / "face.mp4")]
    for _ in range(4):
        both = [subprocess.Popen(run, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(2)]
        said = [(p.communicate(timeout=120)[0], p.returncode) for p in both]
        assert [code for _, code in said] == [0, 0] and all("240 frames" in text for text, _ in said), said
    assert sorted(p.name for p in tmp_path.iterdir()) == ["cam.mp4", "face.mp4"]


def test_a_second_check_of_a_chapter_waits_for_the_first(tmp_path):
    import chapter_check
    home, order = tmp_path / "video", []
    (home / "full-B").mkdir(parents=True)

    def find(where, name, folder):
        order.append("in")
        time.sleep(.4)
        order.append("out")
        return [({"id": "one"}, None)]
    both = [threading.Thread(target=chapter_check.look, args=(home, "full-B", home / "review/B/picture-B.mp4", False, find)) for _ in range(2)]
    [t.start() for t in both]
    [t.join() for t in both]
    assert order == ["in", "out", "in", "out"] and not list(home.glob(".worker-look-*"))
