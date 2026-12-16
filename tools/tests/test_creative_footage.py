"""Small generated media only. No model, network, GPU or production project."""

import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np
import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import footage
from creative.cache import batch, fingerprint, identity, product
from creative.clock import Clock, remap
from creative.pictures import features
from creative.search import search
from creative.work import prepare


def fixture():
    return {
        "fps": 10,
        "frames": 100,
        "files": [
            {
                "path": "one",
                "start_frame": 0,
                "frames": 30,
                "first": 40,
                "file_frames": 100,
                "seek_off": 0.02,
                "pic_delay": -0.1,
            },
            {"path": "two", "start_frame": 30, "frames": 70},
        ],
    }


def cut(keeps, rev="verified"):
    return Clock(fixture(), {"fps": 10, "keeps": keeps, "inputs": rev})


def test_reordered_takes_cut_and_delay():
    c = cut([[10, 40], [50, 90]])
    s, x = c.source_at(0)
    assert c.seek(s, x) == {
        "take": 0,
        "path": "one",
        "take_frame": 50,
        "source_frame": 10,
        "cut_frame": 0,
        "video_s": 4.9,
        "seek_s": 4.92,
    }
    assert c.source_at(20)[0].take == 1
    assert c.source_at(30)[1] == 50
    with pytest.raises(ValueError):
        c.source_at(70)
    assert remap(c, cut([[0, 20], [50, 70]]), 30, 40) == [20, 30]


@pytest.mark.parametrize("keeps", [[[0, 12], [11, 20]], [[1, 101]], [[1, 1]], [[2.0, 4]], [[False, 4]], []])
def test_invalid_keeps(keeps):
    with pytest.raises(ValueError):
        cut(keeps)


def test_recut_never_guesses():
    c = cut([[10, 40], [50, 70]])
    for a, b in [(19, 21), (29, 32), (0, 0), (10, 28), (0, 11)]:
        with pytest.raises(ValueError):
            remap(c, cut([[0, 20], [50, 70]]), a, b)
    with pytest.raises(ValueError, match="identity"):
        remap(c, cut([[0, 20]], "something else"), 0, 5)


def test_speech_candidates_respect_cuts_and_disclose_uncertainty():
    c = cut([[10, 20], [50, 70]])
    words = [
        ["red", 0.1, 0.4],
        ["door", 0.4, 0.8],
        ["red", 1.1, 1.4],
        ["door!", 1.5, 1.8],
        ["swing", 1.95, 2.2],
        ["red", 5.2, 5.4],
        ["new", 5.5, 5.7],
        ["door", 5.7, 5.9],
    ]
    r = search(c, {}, words, "RED door")
    assert len(r) == 2 and r[0]["speech"]["exact"] and not r[1]["speech"]["exact"]
    assert r[0]["speech"]["raw_word_range"] == [2, 4]
    assert r[0]["speech"]["surrounding"] == "red door!"
    assert r[0]["screen"] is None and r[0]["context"]["frames"] == 10
    assert r[1]["context"]["take"] == 1
    assert not search(c, {}, words, "swing")
    assert len(search(Clock(fixture()), {}, words, "red door")) == 3


def test_local_color_change_and_reference():
    frames = np.zeros((10, 72, 128, 3), dtype=np.uint8)
    frames[3:, 8:16, 16:24] = 255
    data = features(frames, frames[-1])
    c = Clock({"fps": 10, "frames": 50, "files": [{"path": "x", "frames": 50, "start_frame": 0}]})
    r = search(c, {0: data}, [])
    assert len(r) == 1 and r[0]["screen"]["peak_tile_16x9"] == (2, 1)
    assert r[0]["screen"]["stable_next_second"]
    assert r[0]["action"]["source_frame"] == 15
    assert search(c, {0: data}, [], like=True)[0]["screen"]["similarity"] == 1
    assert not search(c, {0: data}, [], near=4, context=0.2)
    assert not search(c, {0: features(frames[:2])}, [])


def test_reference_warns_beyond_limit_and_quotes_only_kept_context(tmp_path):
    from creative.sheet import sheet

    c = cut([[30, 45], [50, 90]])
    words = [
        ["<inside>", 3.0, 3.4],
        ["clipped", 4.4, 4.6],
        ["discarded", 4.6, 4.9],
        ["different", 5.1, 5.7],
    ]
    frames = np.zeros((14, 72, 128, 3), dtype=np.uint8)
    image = {1: features(frames, frames[0])}
    (hit,) = search(c, image, words, like=True, limit=1)
    assert hit["screen"]["near_tie"]["source_frame"] == 50
    assert "alike" in hit["caution"] and hit["context"]["words"] == "<inside>"
    assert hit["speech"] is None
    (narrow,) = search(c, image, words, like=True, limit=1, near=0, context=1)
    assert narrow["screen"]["near_tie"] is None
    report = {
        "results": [hit],
        "unmatched": [],
        "clock": "cut",
        "fps": c.fps,
        "jobs": {"1-" + k: {"error": "omitted"} for k in ["before", "at", "after"]},
    }
    page = Path(sheet(tmp_path, report)).read_text("utf8")
    assert "00:01.500" in page and "another close match" in page.lower()
    assert "&lt;inside&gt;" in page and "<inside>" not in page and "discarded" not in page


def test_different_takes_and_visual_context_length():
    c = cut([[25, 40]])
    frames = np.zeros((20, 72, 128, 3), dtype=np.uint8)
    info = features(frames, frames[0])
    a, b = search(c, {0: info, 1: info}, [], like=True)
    assert a["action"]["take"] == 0 and a["screen"]["near_tie"] == b["action"]
    assert b["action"]["take"] == 1 and "words" not in b["context"]
    words = [[str(i), 3 + i / 100, 3 + (i + 1) / 100] for i in range(40)]
    (row,) = search(c, {1: info}, words, like=True)
    assert len(row["context"]["words"].split()) == 20


def test_atomic_parallel_reuse_and_damage(tmp_path):
    source = tmp_path / "input"
    source.write_bytes(b"take")
    digest, state = identity(source)
    recipe = {"source": digest, "kind": "test"}
    calls = []

    def worker(stage):
        calls.append(1)
        stage.write_bytes(b"complete")

    def job():
        return product(tmp_path / "cache", recipe, ".test", worker, source, state)

    report = batch({"first": job, "second": job}, 2)
    assert len(calls) == 1 and sum(j["reused"] for j in report["jobs"].values()) == 1
    f = Path(job()["file"])
    f.write_bytes(b"tampered")
    assert not job()["reused"] and f.read_bytes() == b"complete"
    f.with_suffix(".json").write_bytes(b"null")
    assert not job()["reused"]
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="input changed"):
        job()


def test_jobs_really_overlap_and_keep_failures():
    gate = threading.Barrier(2, timeout=5)

    def success():
        gate.wait()
        return {"done": True}

    def fail():
        gate.wait()
        raise ValueError("no source")

    r = batch({"a": success, "b": fail}, 2)
    assert r["jobs"] == {"a": {"done": True}, "b": {"error": "no source"}}
    with pytest.raises(ValueError):
        batch({}, 5)


def test_failed_or_changed_production_never_publishes(tmp_path):
    f = tmp_path / "take"
    f.write_bytes(b"a")
    digest, state = identity(f)

    def bad(dst):
        dst.write_bytes(b"partial")
        f.write_bytes(b"other")

    with pytest.raises(ValueError):
        product(tmp_path / "cache", {"source": digest}, ".rgb", bad, f, state)
    assert not list((tmp_path / "cache").rglob("*.rgb"))


def test_missing_take_and_duplicate_job():
    c = Clock(fixture())
    r = prepare(c, Path("unused"), [], workers=1)
    assert all("error" in j for j in r["jobs"].values())
    with pytest.raises(ValueError, match="unique"):
        prepare(c, Path("unused"), [{"name": "same"}] * 2, workers=1, scan=False)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")
def test_real_cache_and_cli(tmp_path):
    home = tmp_path / "home"
    raw = home / "raw"
    raw.mkdir(parents=True)
    src = tmp_path / "recording.mkv"

    def create(color):
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=black:s=160x90:r=30:d=1",
                "-f",
                "lavfi",
                "-i",
                f"color={color}:s=160x90:r=30:d=1",
                "-filter_complex",
                "[0:v][1:v]concat=n=2:v=1:a=0",
                "-c:v",
                "ffv1",
                str(src),
            ],
            check=True,
        )

    create("white")
    session = {"fps": 30, "frames": 60, "files": [{"path": str(src), "start_frame": 0, "frames": 60}]}
    (raw / "session.json").write_text(json.dumps(session))
    (raw / "words.json").write_text(json.dumps([["Unfold", 0.9, 1.2]]))
    (raw / "edl.json").write_text(json.dumps({"fps": 30, "keeps": [[0, 60]]}))

    def cli(*args):
        return footage.run(footage.parser().parse_args([args[0], str(home), *args[1:]]), tmp_path / "cache")

    assert cli("find", "unfold", "--also", "absent", "--speech-only")["unmatched"] == ["absent"]
    quick = cli("find", "unfold", "--quick", "--sheet")
    assert quick["scan"] == "passages" and all("error" not in j for j in quick["jobs"].values())
    assert Path(quick["sheet"]).read_text("utf8").count("<img ") == 3
    assert not (home / "sheets").exists()
    assert "take:0" not in quick["jobs"]
    a = cli("find", "unfold", "--frames")
    assert a["results"] == quick["results"]
    assert not a["jobs"]["take:0"]["reused"]
    assert a["results"][0]["screen"]["at"]["cut_frame"] == 30
    assert all("error" not in j for j in a["jobs"].values())
    warm = cli("find", "unfold", "--frames")
    assert all(j["reused"] for j in warm["jobs"].values())
    index = warm["jobs"]["take:0"]["changes"]
    assert index["reused"]
    Path(index["file"]).write_bytes(b"partial")
    repaired = cli("find", "unfold")
    assert repaired["jobs"]["take:0"]["reused"] and not repaired["jobs"]["take:0"]["changes"]["reused"]
    assert repaired["results"] == warm["results"] and fingerprint(Path(index["file"])) == index["sha256"]
    b = cli("find", "--video", str(src), "--like", a["jobs"]["1-at"]["file"], "--frames")
    assert b["results"][0]["screen"]["similarity"] > 0.99 and not any(
        "error" in j for j in b["jobs"].values()
    )
    assert "words" not in b["results"][0]["context"]
    assert cli("find")["results"][0]["context"]["words"] == "Unfold"
    image = a["jobs"]["1-at"]["file"]
    assert (
        cli("find", "unfold", "--like", image)["results"]
        == cli("find", "unfold", "--like", image, "--quick")["results"]
    )
    path = tmp_path / "jobs.json"
    path.write_text(
        json.dumps(
            [
                {"name": "crop", "frame": 15, "crop": [1, 1, 80, 50]},
                {"name": "outside", "frame": 5, "crop": [90, 1, 80, 50]},
            ]
        )
    )
    r = cli("prepare", "--only-jobs", "--jobs", str(path))["jobs"]
    assert "error" in r["outside"] and Path(r["crop"]["file"]).is_file()
    assert fingerprint(src) == a["sources"][str(src)]
    create("red")
    c = cli("prepare")
    assert not c["jobs"]["take:0"]["reused"] and c["sources"] != a["sources"]
    session["media_stamps"] = {str(src): [0, 0]}
    (raw / "session.json").write_text(json.dumps(session))
    assert "error" in cli("prepare")["jobs"]["take:0"]
    src.unlink()
    assert cli("find", "unfold", "--speech-only")["results"][0]["screen"] is None
    assert not list(home.rglob("*.lock"))


def test_stale_cut_and_private_sheet(tmp_path):
    import cut_binding
    from creative.clock import load

    raw = tmp_path / "raw"
    raw.mkdir()
    src = tmp_path / "source"
    src.write_bytes(b"x")
    session = {"fps": 30, "frames": 60, "files": [{"path": str(src), "frames": 60, "start_frame": 0}]}
    (raw / "session.json").write_text(json.dumps(session))
    (raw / "words.json").write_text(json.dumps([["word", 0.2, 0.6]]))
    (raw / "a48.wav").write_bytes(b"audio")
    edl = {"fps": 30, "keeps": [[0, 60]], "inputs": cut_binding.inputs(raw)}
    (raw / "edl.json").write_text(json.dumps(edl))
    assert load(tmp_path).duration == 60
    (raw / "words.json").write_text(json.dumps([["changed", 0.2, 0.6]]))
    with pytest.raises(ValueError, match="cut inputs changed"):
        load(tmp_path)
    assert not load(tmp_path, uncut=True).has_cut
    args = footage.parser().parse_args(
        ["find", str(tmp_path), "<img onerror=alert(0)>", "--uncut", "--quick", "--sheet"]
    )
    r = footage.run(args, tmp_path / "cache")
    doc = Path(r["sheet"]).read_text("utf8")
    assert "&lt;img" in doc and "<img " not in doc and not r["jobs"]
