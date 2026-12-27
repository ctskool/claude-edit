"""The picture check of one drawn chapter: the faults of its scenes, at the times of the whole video, and nothing shown or changed."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "templates/charcoal/build_kit"), str(ROOT / "tools")]
import chapter_check  # noqa: E402
import picture_check  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
WIN = {"place": "pip", "win": {"x": 1512, "y": 582, "scale": .75}, "moves": False}


def slice_of(path, frames, seed, black=None):
    """A calm moving picture, like a finished slice; `black`: one frame that is wrong."""
    wide = np.kron(np.random.default_rng(seed).integers(30, 220, (18, 60)), np.ones((10, 10), int)).astype(np.uint8)
    film = np.stack([wide[:, k:k + 320] for k in range(frames)])
    if black is not None:
        film[black] = 0
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "320x180", "-r", "30", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-bf", "0", str(path)], input=film.tobytes(), check=True)
    return path


@pytest.fixture
def chapter(tmp_path):
    home = tmp_path / "my-video"
    (home / "full-B/assets/clips").mkdir(parents=True)
    (home / "full-B/assets/clips/keep.mp4").write_bytes(b"his clip")
    (home / "raw").mkdir()
    (home / "raw/cut_words.json").write_text(json.dumps([["early", 1.0, 1.4], ["there", 41.4, 42.0]]))
    rows = [({"id": i, "frame0": 1200 + 60 * k, "frames": 60, "start": 40 + 2 * k, "end": 42 + 2 * k, "pg": WIN},
             slice_of(tmp_path / f"{i}.mp4", 60, k, 45 if i == "one" else None)) for k, i in enumerate(("one", "two", "three", "four"))]

    def find(where, name, folder):
        (folder / "assets/clips").mkdir(parents=True)
        (folder / "compositions").mkdir()
        return rows
    return home, rows, find


def test_a_fault_is_found_at_its_time_in_the_video(chapter):
    home, rows, find = chapter
    out = home / "review/B/picture-B.mp4"
    record, _, waits = chapter_check.look(home, "full-B", out, gpu=False, find=find)
    assert waits == [] and record["frames"] == 240 and record["looked_at"] == 240 and record["false_cuts"] == []
    hit = [f for f in record["findings"] if f["rule"] in ("stray", "black")]
    assert len(hit) == 1 and hit[0]["scene"] == "one" and hit[0]["time"] == "0:41.50" and hit[0]["words"] == "there"
    assert out.with_suffix(".jpg").is_file()
    assert [p.name for p in (home / "full-B/assets/clips").iterdir()] == ["keep.mp4"]       # the chapter is not touched
    assert not list(home.glob(".worker-look-*"))


def test_scenes_that_are_not_drawn_are_named(chapter):
    home, rows, find = chapter
    rows[1] = (rows[1][0], None)
    record, _, waits = chapter_check.look(home, "full-B", home / "review/B/picture-B.mp4", gpu=False, find=find)
    assert waits == ["two"] and record["frames"] == 180 and record["false_cuts"] == [60]
    view = picture_check.in_video([{"frame0": 60, "frames": 60, "at": 1320}])
    assert (view(59), view(60), view(119), view(120)) == (59, 1320, 1379, 120)
    rows[:] = [(s, None) for s, _ in rows]
    record, _, waits = chapter_check.look(home, "full-B", home / "review/B/picture-B.mp4", gpu=False, find=find)
    assert record is None and waits == ["one", "two", "three", "four"]


def test_what_a_killed_check_left_goes_without_touching_the_chapter(chapter):
    import long_build
    home, rows, find = chapter
    old, new = home / ".worker-look-old", home / ".worker-look-new"
    for left in (old, new):
        (left / "full/assets").mkdir(parents=True)
        long_build.link(home / "full-B/assets/clips", left / "full/assets/clips")
    os.utime(old, (1, 1))
    chapter_check.look(home, "full-B", home / "review/B/picture-B.mp4", gpu=False, find=find)
    assert not old.exists() and new.exists()                                    # a young one may be another chapter's check
    assert [p.name for p in (home / "full-B/assets/clips").iterdir()] == ["keep.mp4"]
    long_build.unlink(new / "full/assets")


def test_before_his_approval_there_is_nothing_to_look_at(tmp_path, capsys):
    home = tmp_path / "my-video"
    (home / "full/tools").mkdir(parents=True)
    (home / "full/tools/video.json").write_text("{}")
    (home / "full-B").mkdir()
    (home / "full-B/.writer.json").write_text("{}")
    assert chapter_check.main([str(home), "B"]) == 75 and "NOT YET" in capsys.readouterr().out
    assert chapter_check.main([str(home), "Z"]) == 1


@pytest.mark.parametrize("card", [True, False])
def test_without_a_card_nobody_is_told_to_ask_again(tmp_path, monkeypatch, capsys, card):
    import long_evidence
    import long_warm
    import render_slices
    monkeypatch.setattr(long_evidence, "run_dir", lambda path: path)
    monkeypatch.setattr(long_warm, "targets", lambda home, letters: ["full-B"])
    monkeypatch.setattr(long_warm, "approved", lambda home: True)
    monkeypatch.setattr(chapter_check, "look", lambda *a: (None, [{"id": "one"}], ["one"]))
    monkeypatch.setattr(render_slices, "nvidia", lambda: card)
    assert chapter_check.main([str(tmp_path), "B"]) == 75
    said = capsys.readouterr().out
    assert "NOT YET" in said and ("Ask again when it is" in said) == card and ("Do not ask again" in said) != card


# ---------- the private copy a chapter is built in ----------
from test_long_keys import chapter as writer_copy, video  # noqa: E402,F401  (a small project that really builds)


@pytest.fixture
def reads_beside(video):  # noqa: F811
    """A project whose own tools read what stands beside full/, in folders of the project, and (from the tool's own place) far above it."""
    (video / "facts.json").write_text('{"name": "Four models"}', "utf8")
    (video / "evidence").mkdir()
    (video / "evidence/x.svg").write_text('<path d="M1 2"/>', "utf8")
    (video.parent.parent / "house.json").write_text('{"house": 1}', "utf8")
    full = video / "full"
    (full / "own").mkdir()
    (full / "own/list.json").write_text("[1, 2]", "utf8")
    (full / "tools/local.mjs").write_text('''import fs from "node:fs";
export const FACTS = JSON.parse(fs.readFileSync("../facts.json", "utf8"));
export const MARK = fs.readFileSync("../evidence/x.svg", "utf8").match(/ d="([^"]+)/)[1];
export const OWN = JSON.parse(fs.readFileSync("own/list.json", "utf8")).length;
export const CUT = fs.statSync("../raw/cut.mp4").size;
export const HOUSE = JSON.parse(fs.readFileSync(new URL("../../../../house.json", import.meta.url), "utf8")).house;
''', "utf8")
    one = full / "tools/sections/00-one.mjs"
    one.write_text('import { FACTS, MARK, OWN, CUT, HOUSE } from "../local.mjs";\n'
                   + one.read_text("utf8").replace("<img", "<b>${FACTS.name} ${MARK} ${OWN} ${CUT} ${HOUSE}</b><img"), "utf8")
    writer_copy(video)
    return video


def test_a_chapter_whose_tools_read_files_beside_full_is_checked(reads_beside, tmp_path):
    home, seen = reads_beside, {}
    stamps = {p: p.stat().st_mtime_ns for p in home.rglob("*") if p.is_file()}

    def find(where, name, folder):
        rows = chapter_check.drawn(where, name, folder)                       # the real one: it builds the chapter in the copy
        seen["page"] = (folder / "compositions/one.html").read_text("utf8")
        seen["ids"] = [s["id"] for s, _ in rows]
        return [(s, slice_of(tmp_path / f"{s['id']}.mp4", s["frames"], k, 45 if s["id"] == "two" else None)) for k, (s, _) in enumerate(rows)]

    record, _, waits = chapter_check.look(home, "full-A", home / "review/A/picture-A.mp4", gpu=False, find=find)
    assert seen["ids"] == ["one", "two"] and waits == [] and "<b>Four models M1 2 2 3 1</b>" in seen["page"]
    hit = [f for f in record["findings"] if f["rule"] in ("stray", "black")]
    assert len(hit) == 1 and hit[0]["scene"] == "two"
    # Nothing of the project is copied away, changed or left behind, and what the copy linked to is all there.
    assert {p: p.stat().st_mtime_ns for p in stamps if p.is_file()} == stamps
    assert not list(home.glob(".worker-look-*"))
