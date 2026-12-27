"""tools/final_set.py: what the two strict checkers get, taken out of the finished film."""
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "templates/charcoal/build_kit")]
import final_set as fs

N, FPS = 420, 30


def code(f):
    """A picture that carries its own number: nine bars, black or white."""
    im = np.zeros((90, 160, 3), np.uint8)
    for k in range(9):
        im[:, 4 + k * 17:18 + k * 17] = 235 if f >> k & 1 else 20
    return im


def number(path):
    a = np.asarray(Image.open(path).convert("L"), float)
    w = a.shape[1] / 160
    return sum(int(a[:, int((7 + k * 17) * w):int((15 + k * 17) * w)].mean() > 128) << k for k in range(9))


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    home = tmp_path_factory.mktemp("work") / "film-x"
    for d in ("full/tools", "full/assets", "raw", "review", "checks/preflight-aa", "out"):
        (home / d).mkdir(parents=True)
    rows = [{"id": f"s-{k}", "start": k * 2, "end": k * 2 + 2, "frame0": k * 60, "frames": 60} for k in range(7)]
    put = lambda name, data: (home / name).write_text(json.dumps(data), encoding="utf8")
    put("full/tools/slices.json", rows)
    put("full/tools/video.json", {"id": "film-x"})
    put("full/tools/sections.json", {"sections": [{"start": 0, "title": "One"}, {"start": 6, "title": "Two"}]})
    put("full/assets/words.json", [["The", 1, 1.2], ["winner", 1.2, 1.5], ["is", 1.5, 1.6], ["Vega.", 9, 9.4], ["The", 10, 10.1], ["winner", 10.1, 10.4]])
    put("facts.json", {"reveals": [{"at": "is vega", "what": "the name"}, {"at": "the winner", "what": "twice"}]})
    put("checks/preflight-aa/preflight.json", {"project": str(home / "full"), "scenes": [], "partial": False, "edges": ["look s-3: its last frame"], "scene_times": {"fix": [], "look": []}})
    mp4 = home / "out/film-x-v1.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "160x90", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-g", "50",
                    "-bf", "2", "-pix_fmt", "yuv420p", str(mp4)], input=b"".join(code(f).tobytes() for f in range(N)), check=True)
    put("out/film-x-v1-render.json", {"scope": "full"})
    return home, mp4


def run(home, *more):
    return fs.main([str(home), "v1", "--cpu", *more])


def test_every_picture_is_the_frame_its_label_says(film, capsys):
    home, _ = film
    (home / "review/for-checkers.md").write_text("REFUSED | s-1 | 0:03 | nine is not in facts | on his page\nLOOK | s-4 | 0:09 | cut again\nmy own note\n", encoding="utf8")
    assert run(home) == 0
    out = home / "review/final-v1"
    frames = sorted((out / "frames").iterdir())
    assert {0, 59, 60, 419, 15, 36, 57} <= {int(p.stem) for p in frames}
    assert all(number(p) == int(p.stem) for p in frames)
    names = {p.name for p in out.iterdir()}
    assert {"sheet-01.jpg", "ends-01.jpg", "opening-01.jpg", "join-01.jpg", "reveal-01.jpg", "places-1-01.jpg", "places-2-01.jpg", "machine.txt"} <= names
    assert "join-02.jpg" not in names                      # the start of the film is no join
    one, two = ((out / f"checker-{k}.txt").read_text("utf8") for k in (1, 2))
    for text in (one, two):
        assert "REFUSED | s-1" in text and "LOOK | s-4" in text and "my own note" not in text
        assert "The seven rows" in text and "7 scenes" in text and "the name" in text and "{" not in text
    assert "places-1-" in one and "places-2-" not in one and "places-2-" in two and one != two
    assert "fits 2 places" in capsys.readouterr().out       # a phrase he says twice names no moment


def test_the_machines_list_may_come_later_and_belongs_to_this_film(film, capsys):
    home, mp4 = film
    file = home / "review/picture-film-x-v1.json"
    found = {"frames": N, "looked_at": N, "findings": [{"rule": "black", "scene": "s-2", "time": "0:05.00", "note": "2 frames"}], "sheets": []}
    file.write_text(json.dumps(found), encoding="utf8")
    os.utime(file, (1, 1))                                  # written before this film: about another one
    assert run(home, "--machine") == 0
    said = capsys.readouterr().out
    assert said.startswith("NOT YET") and "s-2" not in said and "--machine" in said and "s-3: its last frame" in said
    os.utime(file)
    run(home, "--machine")
    said = capsys.readouterr().out
    assert "NOT YET" not in said and "0:05.00 | s-2 | SUDDEN BLACK" in said
    assert (home / "review/final-v1/machine.txt").read_text("utf8") == said


def test_a_check_of_a_part_or_one_that_stopped_is_not_called_whole_or_running(film, capsys):
    home, mp4 = film
    file = home / "review/picture-film-x-v1.json"
    kept = file.read_bytes() if file.is_file() else None
    row = {"rule": "black", "scene": "s-0", "time": "0:01.00", "note": "2 frames"}
    again = f'picture_check.py" "{mp4.as_posix()}" --project "{home.as_posix()}"'

    def said(report):
        file.write_text(report if isinstance(report, str) else json.dumps(report), encoding="utf8")
        run(home, "--machine")
        return capsys.readouterr().out.splitlines()
    try:
        for seen in ({"looked_at": 90}, {}):                    # a report that does not say how much it looked at is not called whole either
            head, first, *rest = said({"frames": N, "findings": [row], "sheets": []} | seen)
            assert "every frame of the film." not in head.split("did not look at")[0] and "NOT YET" not in head and "still" not in head and again in head
            assert first.startswith("film | only") and f"of {N} frames" in first and any("SUDDEN BLACK" in x for x in rest)
        assert said({"frames": N, "looked_at": N, "findings": [], "sheets": []})[0] == "The machine has looked at every frame of the film."
        head, *rest = said('{"frames": 4')                      # being written right now
        assert head.startswith("NOT YET") and not any(x.startswith("film |") for x in rest)
        file.unlink()
        run(home, "--machine")
        head = capsys.readouterr().out.splitlines()[0]
        assert head.startswith("NOT YET") and "still running or it stopped" in head and "--machine" in head and again in head
    finally:
        file.write_bytes(kept) if kept else file.unlink(missing_ok=True)


def test_the_checkers_get_what_was_changed_and_never_why_it_is_fine(tmp_path):
    (tmp_path / "review").mkdir()
    (tmp_path / "review/for-checkers.md").write_text(
        "LOOK | s-2 | 0:05 | 0.4 s of near-black while he scrolls | his recording | it is covered\nLOOK | s-3 | 0:07\nLOOK the opening again\n"
        "REFUSED | s-1 | 0:03 | nine is not in facts | it stands on his page | recording 2:30\n", encoding="utf8")
    lines = fs.lead_notes(tmp_path).splitlines()
    assert [x for x in lines if x.startswith("LOOK")] == ["LOOK | s-2 | 0:05 | 0.4 s of near-black while he scrolls", "LOOK | s-3 | 0:07", "LOOK the opening again"]
    assert "REFUSED | s-1 | 0:03 | nine is not in facts | it stands on his page | recording 2:30" in lines


def test_an_empty_window_is_excused_in_chapter_stills_only():
    line, = (x for x in (fs.KIT / "REVIEW-BRIEF.md").read_text("utf8").splitlines() if "empty dark rounded box" in x)
    assert "in chapter stills only, never in the finished film, an empty dark rounded box" in line


def test_it_refuses_another_build_and_a_folder_that_is_not_its_own(film, tmp_path):
    home, _ = film
    (tmp_path / "mine.txt").write_text("keep")
    with pytest.raises(SystemExit):
        run(home, "--out", str(tmp_path))
    assert (tmp_path / "mine.txt").read_text() == "keep"
    slices = home / "full/tools/slices.json"
    old = slices.read_text()
    slices.write_text(json.dumps(json.loads(old)[:-1]))
    try:
        with pytest.raises(SystemExit, match="another build"):
            run(home, "--out", str(tmp_path / "new"))
    finally:
        slices.write_text(old)


def test_the_wait_is_longer_without_a_card_and_can_be_set(film, monkeypatch):
    home, _ = film
    for more, card, minutes in (([], "x", 60), ([], None, 360), (["600"], "x", 600)):
        monkeypatch.setattr(fs.shutil, "which", lambda name, card=card: card)
        got = []
        monkeypatch.setattr(fs, "wait_for", lambda mp4, m: got.append(m))
        run(home, "--machine", "--wait", *more)
        assert got == [minutes]


def test_no_place_outside_a_short_film():
    pages = fs.plan([{"id": "a", "frame0": 0, "frames": 40}], [], [(1.0, "x")], 40, 30, "s")
    assert all(0 <= f < 40 for *_, items in pages for f, _ in items)


def test_a_long_scene_has_a_picture_every_four_seconds():
    long = {"id": "a", "frame0": 100, "frames": 1200}
    shown = sorted([100, 1299, *fs.between(long, 30), *(100 + 12 * p for p in fs.PLACES)])
    assert max(b - a for a, b in zip(shown, shown[1:])) <= fs.GAP * 30 and len(set(shown)) == len(shown)
    assert fs.between({"id": "b", "frame0": 0, "frames": 240}, 30) == []


def test_a_chart_with_a_hundred_unseen_moves_is_one_line_and_the_edges_all_stay(tmp_path):
    moves = [f"b-chart: #s{k} moves at 7.5 s, after the scene's end at 6.77 s: never seen" for k in range(100)]
    folder = tmp_path / "checks/preflight-a"
    folder.mkdir(parents=True)
    (tmp_path / "review").mkdir()
    (tmp_path / "full").mkdir()
    (tmp_path / "full/answers.txt").write_text("0123ab fine: the page scrolls there already\n")
    asked = [{"id": f"{k:06x}", "t": 1.0, "text": m} for k, m in enumerate(moves)] + [{"id": "0123ab", "t": 65.5, "text": "k-hero: its last 1 frame"}, {"id": "0123ac", "t": 70, "text": "k-hero: its last 2 frames"}]
    row = {"project": str(tmp_path / "full"), "scenes": [], "partial": False, "edges": ["look k-hero: its last 1 frame"], "scene_times": {"fix": [], "look": moves}}
    for more in ({}, {"answer": asked}):
        (folder / "preflight.json").write_text(json.dumps(row | more), encoding="utf8")
        lines = fs.machine(tmp_path, tmp_path / "out/x-v1.mp4")[1]
        assert len([x for x in lines if "b-chart" in x]) == 1 and "99 more" in lines[0]
        assert len([x for x in lines if "k-hero" in x]) == (2 if more else 1)
    assert "its writer: the page scrolls there already" in lines[1] and "no answer" in lines[2]


def test_a_reveal_may_be_a_clock_time(tmp_path):
    (tmp_path / "facts.json").write_text(json.dumps({"reveals": [{"at": "1:05.5", "what": "x"}, {"at": 12, "what": "y"}, {"at": "9:00", "what": "late"}]}))
    found, lost = fs.reveals_of(tmp_path, [], 100)
    assert found == [(65.5, "x"), (12.0, "y")] and len(lost) == 1
