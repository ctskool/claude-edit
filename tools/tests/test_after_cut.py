"""after_cut.py: the chain after his Approve. The builder is the kit's own (node); ffmpeg, whisper and browsers are not used."""
import json
from pathlib import Path
import shutil
import sys

import pytest

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / "templates/charcoal/build_kit"
sys.path[:0] = [str(HERE), str(HERE.parent), str(KIT)]
import after_cut as ac
import cut_binding as cb
from cut_review import core
from edit_evidence import read
from edit_files import write_json
import rawcut
from test_cut_v3 import take  # noqa: F401 (a fixture)

SECTION = '''import {{ scene, at, END0 }} from "../kit.mjs";
const b = at("two");
scene("one", 0, b, {{ wrap: "left:0;top:0", css: "", html: "<p>one</p>", tl: () => "", exit: false }});
scene("two", b, END0, {{ wrap: "left:0;top:0", css: "", html: "<p>two</p>", tl: () => "", exit: false }});
'''


def test_footage_and_reasons():
    keeps = [[0, 90], [120, 240]]
    assert ac.footage(keeps, 30, 60, 60) == [[0, 60, 30], [30, 120, 30]]
    assert ac.footage([[0, 90], [90, 240]], 30, 60, 60) == [[0, 60, 60]]          # keeps that touch are one stretch
    assert ac.footage([[0, 180], [240, 480]], 60, 60, 60) == [[0, 120, 60], [60, 240, 60]]    # a 60 fps recording
    words = [["a", 0.1, .3], ["b", 1.0, 1.2], ["c", 2.1, 2.3], ["d", 3.5, 3.6]]
    old = {"keeps": [[0, 60], [60, 150]], "fps": 30, "words": words}
    before = {"scenes": {"x": {"frame0": 0, "frames": 60, "page": "p"}, "y": {"frame0": 60, "frames": 90, "page": "q"}},
              "clips": {"y-v": [2., 5.]}}
    # the first line loses its last ten frames: x is shorter, y only sits earlier
    new = {"keeps": [[0, 50], [60, 150]], "fps": 30, "words": [["a", .1, .3], ["b", 1., 1.2], ["c", 2.1 - 1 / 3, 2.], ["d", 3.5 - 1 / 3, 3.3]]}
    after = {"scenes": {"x": {"frame0": 0, "frames": 50, "page": "p"}, "y": {"frame0": 50, "frames": 90, "page": "q"}},
             "clips": {"y-v": [50 / 30, 140 / 30]}}
    look, same = ac.changed_scenes(before, after, old, new)
    assert look == {"x": ["-10 frames (now 1.7 s)"]} and same == 1
    # a clip that kept its old end leaves the scene without footage
    late = {**after, "clips": {"y-v": [50 / 30, 4.0]}}
    assert "blank footage" in ac.changed_scenes(before, late, old, new)[0]["y"][0]
    # nothing known about the old cut: every scene is named
    assert set(ac.changed_scenes(before, after, None, new)[0]) == {"x", "y"}


def test_verify_lines_at_new_joins():
    old = {"keeps": [[0, 60], [90, 150], [200, 260]], "fps": 30}; new = {"keeps": [[0, 60], [90, 150], [206, 266]], "fps": 30}
    lines = ['PAUSE    at    2.10s  0.7s between "a" and "b"', 'MISSING  at    4.30s  "c"', "head 0.00s before the first word"]
    assert ac.at_new_joins(lines, old, new) == lines[1:]                        # a line without a time is never held back
    assert ac.at_new_joins(lines, None, new) == lines


def test_shift_reads_beats_and_nothing_else():
    assert ac.shift("tl.to(a, 1.500)", "tl.to(a, 1.517)") == pytest.approx(.017)
    assert ac.shift("tl.to(a, 1.5)", "tl.to(b, 1.5)") is None
    assert ac.shift("left:-4px", "left:-4px") == 0


@pytest.fixture
def film(take, monkeypatch, tmp_path):
    """A three-word recording with a built charcoal project and one writer copy, approved as cut."""
    k = take; full = k.home / "full"
    write_json(k.home / "run.json", {"editor": {"version": 3, "format": "long"}})
    shutil.copytree(KIT / "tools", full / "tools"); (full / "tools/sections").mkdir(exist_ok=True)
    (full / "assets").mkdir(); (full / "compositions").mkdir()
    for f in (KIT / "project").iterdir():
        shutil.copy2(f, full / f.name)
    edl = read(k.raw / "edl.json")
    (full / "tools/retime.json").write_text("[]")
    write_json(full / "tools/cut0.json", {"keeps": edl["keeps"], "fps": 30, "reviewed": False})
    write_json(full / "tools/video.json", {"id": "study", "end0": edl["dur"], "fps": 30, "media_rev": 0, "series": {"label": "", "count": 0},
                                           "face": {"crop": "8:10:0:0", "radius": 0, "source": "raw/cut.mp4"}})
    shutil.copy2(k.raw / "cut_words.json", full / "assets/words.json")
    for name in ("face.mp4", "voice.m4a"):
        (full / "assets" / name).write_bytes(b"draft " + name.encode())
    (full / "tools/sections/00-all.mjs").write_text(SECTION.format())
    ac.writers.prepare(k.home, ["A=00-all"])
    real = ac.Log.run; k.calls = []; k.checks = {"exit": 0}

    def run(self, name, cmd, cwd=ac.ROOT, ok=(0,)):
        k.calls.append(name)
        if name == "render":
            (k.raw / "cut.mp4").write_bytes(b"the cut")
            e = read(k.raw / "edl.json")
            write_json(k.raw / "rendered.json", {"keeps": e["keeps"], "inputs": e["inputs"], "reviewed": True, "draft": False,
                                                 "outputs": {"cut.mp4": cb.record_output(k.raw / "cut.mp4")}})
            return 0, "pieces: 1 rendered, 2 re-used, 3 s"
        if name == "verify":
            return 0, "0 issue(s)"
        if name == "media":
            for f in ("face.mp4", "voice.m4a"):
                (full / "assets" / f).write_bytes(b"new " + f.encode())
            return 0, "face.mp4 from cut.mp4: 80 frames"
        if name.startswith("preflight"):
            return k.checks["exit"], "report"
        return real(self, name, cmd, cwd, ok)
    monkeypatch.setattr(ac.Log, "run", run)
    k.ahead = []; monkeypatch.setattr(ac, "footage_ahead", k.ahead.append)      # its own tests are in test_footage.py
    log = ac.Log(tmp_path)
    r, out = log.run("build-A", ["node", "tools/build.mjs", "--sections=00"], cwd=k.home / "full-A")
    k.calls.clear()
    return k


def approve(k, change=None):
    st = core.load_state(k.raw)
    if change:
        keeps = [r[:] for r in st["keeps"]]; change(keeps); st["keeps"] = core.norm(keeps, st["S"])
    core.apply(k.raw, st)
    import os
    os.utime(k.raw / "cut_review.json", (1e9, 1e9))                   # his click is long ago: nobody else is rendering


def test_not_approved_does_nothing(film, capsys):
    before = (film.home / "full/assets/words.json").read_bytes()
    assert ac.main([str(film.home)]) == 3 and "not approved" in capsys.readouterr().out
    assert not film.calls and (film.home / "full/assets/words.json").read_bytes() == before


def test_whole_chain_then_nothing_left_to_do(film, capsys):
    k = film
    approve(k, lambda keeps: keeps[-1].__setitem__(1, keeps[-1][1] - 5))
    assert ac.main([str(k.home)]) == 0, capsys.readouterr()
    out = capsys.readouterr().out
    assert {"render", "verify", "media", "preflight-A"} <= set(k.calls)
    look = read(k.home / "after-cut/scenes.json")
    assert list(look["look_at"]) == ["two"] and look["unchanged"] == 1 and "-5 frames" in out
    copy = k.home / "full-A/assets"
    assert (copy / "face.mp4").read_bytes() == b"new face.mp4" and read(copy / "words.json") == read(k.raw / "cut_words.json")
    assert (k.home / "full/assets/face.before-draft.mp4").read_bytes() == b"draft face.mp4"
    k.calls.clear()
    assert ac.main([str(k.home)]) == 0
    assert not {"render", "verify", "media", "preflight-A"} & set(k.calls)       # builds and joins cost seconds and always run
    assert list(read(k.home / "after-cut/scenes.json")["look_at"]) == ["two"]
    (k.home / "full/assets/voice.m4a").unlink()                                  # a missing track is never "already there"
    assert ac.main([str(k.home)]) == 0 and "media" in k.calls and (k.home / "full/assets/voice.m4a").is_file()


def test_cue_on_words_he_cut_stops_and_continues_after_the_fix(film, capsys):
    k = film
    approve(k, lambda keeps: keeps.__setitem__(slice(None), [[keeps[0][0], 28], [62, keeps[-1][1]]]))     # "two" is gone
    assert ac.main([str(k.home)]) == 3
    out = capsys.readouterr().out
    assert '00-all.mjs:2: the cue "two" is on words he cut' in out
    assert "media" in k.calls and "preflight-A" not in k.calls                  # the slow half still ran
    k.calls.clear()
    section = k.home / "full-A/tools/sections/00-all.mjs"
    section.write_text(section.read_text().replace('at("two")', 'at("three")'))
    assert ac.main([str(k.home)]) == 0
    assert "render" not in k.calls and "media" not in k.calls and "preflight-A" in k.calls


def test_a_build_that_fails_says_why(film, capsys):
    k = film; approve(k)
    section = k.home / "full-A/tools/sections/00-all.mjs"
    section.write_text(section.read_text().replace('at("two")', "0"))
    assert ac.main([str(k.home)]) == 3
    assert "scene outside the timeline or too short: one" in capsys.readouterr().out


def test_new_approval_replaces_the_tracks_and_compares_with_the_last_one(film, capsys):
    k = film
    approve(k); assert ac.main([str(k.home)]) == 0
    assert not read(k.home / "after-cut/scenes.json")["look_at"]
    edl = read(k.raw / "edl.json")
    st = core.load_state(k.raw); st["approved"] = None; keeps = [r[:] for r in edl["keeps"]]; keeps[-1][1] -= 6
    st["keeps"] = core.norm(keeps, st["S"]); core.apply(k.raw, st)
    import os; os.utime(k.raw / "cut_review.json", (1e9, 1e9))
    k.calls.clear(); assert ac.main([str(k.home)]) == 0, capsys.readouterr()
    assert {"render", "verify", "media"} <= set(k.calls)
    assert list(read(k.home / "after-cut/scenes.json")["look_at"]) == ["two"]
    assert (k.home / "full/assets/face.before-cut2.mp4").read_bytes() == b"new face.mp4"


def test_a_section_edit_reruns_the_check_and_a_finding_is_exit_3(film, capsys):
    k = film; approve(k); k.checks["exit"] = 1
    assert ac.main([str(k.home)]) == 3 and "preflight has findings" in capsys.readouterr().out
    k.calls.clear(); assert ac.main([str(k.home)]) == 3 and "preflight-A" not in k.calls
    section = k.home / "full-A/tools/sections/00-all.mjs"
    section.write_text(section.read_text().replace("<p>two</p>", "<p>2</p>")); k.checks["exit"] = 0
    assert ac.main([str(k.home)]) == 0 and "preflight-A" in k.calls


def test_failed_render_is_exit_1_and_changes_can_go_on(film, monkeypatch, capsys):
    k = film; approve(k); real = ac.Log.run

    def run(self, name, *a, **b):
        if name == "render":
            raise RuntimeError("render failed (exit 1). disk full")
        return real(self, name, *a, **b)
    monkeypatch.setattr(ac.Log, "run", run)
    assert ac.main([str(k.home)]) == 1 and "disk full" in capsys.readouterr().err
    assert not (k.home / "full/assets/face.mp4").exists()                       # nothing can be rendered with the old face
    monkeypatch.setattr(ac.Log, "run", real)
    assert ac.main([str(k.home)]) == 0


def test_rows_keep_a_scene_on_its_join():
    rows = ac.new_project.retime_rows
    old = [[0, 60], [90, 150]]                                                  # one join, two seconds in
    assert rows(old, [[0, 66], [90, 150]], 30) == [[1.9833, .2]]                # six frames back at the end of the first line
    assert rows(old, [[0, 60], [84, 150]], 30) == [[2.0083, .2]]                # before the second: the join stays, the words move
    assert rows(old, [[0, 66], [81, 150]], 30) == [[1.9833, .2], [2.0083, .3]]
    assert rows(old, [[0, 150]], 30) == [[1.9833, 1.]]                          # all of it back: no join left
    assert rows(old, [[0, 60], [90, 140]], 30) == [[3.9833, -.333333]]          # the tail: the end of the video moves
    assert rows(old, [[0, 50], [95, 150]], 30) == [[1.9833 + 5 / 30, -.5]] or rows(old, [[0, 50], [95, 150]], 30) == [[2.15, -.5]]
    assert rows(old, old, 30) == []


def test_a_draft_for_a_note_on_the_old_version_is_left_alone(film, capsys):
    shutil.copytree(film.home / "full-A", film.home / "full-note00-abcdef")     # tools/note_drafts.py makes these
    approve(film)
    assert ac.main([str(film.home)]) == 0, capsys.readouterr()
    assert "preflight-A" in film.calls and not any("note00" in name for name in film.calls)
