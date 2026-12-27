"""The set a reviewer reads: complete, frozen, and honest about what it shows."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import zlib
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "templates/charcoal/build_kit"), str(ROOT / "tools"), str(ROOT / "tools/tests")]
import job  # noqa: E402
import review_set  # noqa: E402
import stills  # noqa: E402
from test_stills import color, needs_browser, project as project, warm as warm  # noqa: E402, F401

Image = pytest.importorskip("PIL.Image")


@pytest.fixture
def lab(project, monkeypatch):  # noqa: F811
    """work/<id>/full-A with three scenes, and a still taker that notes what it was asked for."""
    home = project.parent / "my-video"
    home.mkdir()
    project.rename(home / "full-A")
    box = SimpleNamespace(home=home, copy=home / "full-A", asked=[], broken=set(), warnings=[], after=lambda: None)

    def take(where, shots, out, on=None, **_):
        for s in shots:
            at = s["scene"], round(s["time"] * 30)
            box.asked.append(at)
            if at not in box.broken:
                page = re.sub(rb"/\*.*?\*/", b"", (where / "compositions" / f"{at[0]}.html").read_bytes()).rstrip()      # a remark is not seen
                Image.new("RGB", (192, 108), (at[1], 40, 2 * (zlib.crc32(page) % 100))).save(out / s["name"])
                if on:
                    on(s, out / s["name"])
        box.after()
        return {"route": "fast", "warnings": box.warnings, "failed": [], "code": 0, "why": ""}
    monkeypatch.setattr(stills, "take", take)
    monkeypatch.setattr(review_set.Drawing, "others_wait", lambda self: False)
    monkeypatch.setattr(review_set, "REBUILD", 1)
    box.draw = lambda *args: review_set.main([str(home), "A", "--here", *args])
    box.set = lambda n: home / f"review/A/set-{n:02d}"
    box.data = lambda n: json.loads((box.set(n) / "manifest.json").read_bytes())
    return box


def check(lab, capsys):
    capsys.readouterr()
    code = review_set.main([str(lab.home), "A", "--check"])
    return code, capsys.readouterr().out


def edit(lab, name="one", old="First", new="Fir5t"):
    page = lab.copy / f"compositions/{name}.html"
    page.write_text(page.read_text(encoding="utf8").replace(old, new), encoding="utf8")


def tree(folder):
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in folder.iterdir()}


def test_one_command_makes_everything_a_reviewer_asks_for(lab, capsys):
    assert lab.draw() == 0
    out, data = lab.set(1), lab.data(1)
    names = {p.name for p in out.iterdir()}
    for s, frames in (("one", 12), ("two", 6), ("three", 6)):                   # only "one" animates something
        assert {f"{s}_second.jpg", f"{s}_last-but-one.jpg"} <= names
        assert {f"{s}_{n}.png" for n in (25, 60, 95)} | {f"{s}_strip-{n:02d}.jpg" for n in range(1, frames + 1)} | {f"strip-{s}.jpg"} <= names
        assert f"{s}_strip-{frames + 1:02d}.jpg" not in names
    assert {"sheet-01.jpg", "sheet-02.jpg", "sheet-03.jpg", "joins-01.jpg", "manifest.json"} <= names and "changed-01.jpg" not in names
    assert not [n for n in names if n.startswith(".")]                          # nothing half made is left
    assert data["state"] == "ready" and data["missing"] == {} and set(data["scenes"]) == {"one", "two", "three"}
    assert "assets/stills/pic.png" in data["media"]
    assert len(lab.asked) == len(set(lab.asked))                                # no moment is drawn twice
    assert Image.open(out / "one_strip-12.jpg").getpixel((5, 5))[0] in range(57, 62)       # the last frame of the scene: 59
    assert Image.open(out / "two_strip-01.jpg").getpixel((5, 5))[0] in range(58, 63)       # the first of the next: 60
    code, said = check(lab, capsys)
    assert code == 0 and "CURRENT: set-01" in said and str(out) in said


def test_a_second_set_draws_only_what_changed_and_the_first_stays(lab, capsys):
    lab.draw()
    first = tree(lab.set(1))
    edit(lab)
    code, said = check(lab, capsys)
    assert code == 3 and "MOVED ON: since set-01 the writer changed one." in said
    lab.asked.clear()
    assert lab.draw() == 0
    assert {s for s, _ in lab.asked} == {"one"} and tree(lab.set(1)) == first
    data = lab.data(2)
    assert data["changed"] == ["one"] and data["previous"] == "set-01" and data["scenes"]["two"]["from"] == "set-01"
    assert data["why"] == {"one": ["page"]} and data["neighbours"] == ["two"] and data["sheets"]["cuts"] == ["cuts-01.jpg"]
    assert (lab.set(2) / "changed-01.jpg").is_file() and (lab.set(2) / "strip-two.jpg").is_file()
    code, said = check(lab, capsys)
    assert code == 0 and "changed since set-01: one" in said


def test_after_a_part_the_whole_chapter_names_what_nobody_has_seen(lab, capsys):
    assert lab.draw("--scenes", "one") == 0
    assert lab.draw() == 0
    data = lab.data(2)
    assert data["changed"] == [] and data["unseen"] == ["two", "three"]
    assert "Not in it, so read these whole: two, three" in check(lab, capsys)[1]
    edit(lab)
    assert lab.draw() == 0 and lab.data(3)["changed"] == ["one"] and lab.data(3)["unseen"] == []


def test_the_writers_own_pictures_are_not_drawn_again(lab):
    assert stills.main([str(lab.copy), "--strip", "one"]) == 0 and stills.main([str(lab.copy), "--scenes", "one,two"]) == 0
    lab.asked.clear()
    edit(lab, "two", "position:absolute", "position:fixed")                       # drawn before this change: not to be used
    assert lab.draw() == 0
    assert {s for s, _ in lab.asked} == {"one", "two", "three"} and [at for s, at in lab.asked if s == "one"] == [1, 58]    # beside its cuts
    assert lab.data(1)["pictures_from_the_writer"] == 15
    assert Image.open(lab.set(1) / "one_strip-12.jpg").getpixel((5, 5))[0] in range(57, 62)


def test_pictures_with_a_warning_are_not_taken_over(lab):
    lab.warnings = ["did not load: assets/stills/gone.png"]
    stills.main([str(lab.copy), "--strip", "one"])
    lab.warnings = []
    lab.asked.clear()
    assert lab.draw() == 0 and lab.data(1)["pictures_from_the_writer"] == 0


def test_a_scene_that_changes_while_it_is_drawn_is_drawn_again(lab, capsys):
    calls = []

    def after():
        calls.append(1)
        if len(calls) == 2:
            edit(lab, "three", "Third", "3rd")
    lab.after = after
    assert lab.draw() == 0
    page, hosts = stills.clocks(lab.copy)
    assert lab.data(1)["scenes"]["three"]["shows"][0] == stills.fingerprints(lab.copy, page, hosts)["three"]
    assert check(lab, capsys)[0] == 0
    assert sum(s == "three" for s, _ in lab.asked) > sum(s == "two" for s, _ in lab.asked)


def test_a_scene_that_never_rests_makes_no_ready_set(lab, capsys):
    n = []

    def after():
        n.append(1)
        page = lab.copy / "compositions/one.html"
        page.write_text(page.read_text(encoding="utf8") + f"<!-- {len(n)} -->", encoding="utf8")
    lab.after = after
    assert lab.draw() == 1
    assert lab.data(1)["state"] == "unfinished" and "one" in lab.data(1)["missing"]
    code, said = check(lab, capsys)
    assert code == 3 and "NOT COMPLETE" in said


def test_a_picture_that_cannot_be_made_is_named(lab, capsys):
    lab.broken, lab.warnings = {("two", 60)}, ["did not load: assets/stills/gone.png"]
    assert lab.draw() == 1
    code, said = check(lab, capsys)
    assert code == 3 and "NOT COMPLETE: two" in said and "warning  did not load: assets/stills/gone.png" in said


def test_his_plain_shots_get_their_cuts_but_no_strip(lab, monkeypatch, capsys):
    rows = stills.current_slices(lab.copy)
    rows[1]["ff"] = {"file": "x"}
    monkeypatch.setattr(stills, "current_slices", lambda p: rows)
    assert lab.draw() == 0
    names = {p.name for p in lab.set(1).iterdir()}
    assert {"two_first.jpg", "two_last.jpg", "two_60.png"} <= names and "strip-two.jpg" not in names
    assert "None for his plain camera or screen: two" in check(lab, capsys)[1]


def test_a_finished_part_of_a_chapter(lab, capsys):
    assert lab.draw("--scenes", "one,two") == 0
    assert set(lab.data(1)["scenes"]) == {"one", "two"} and {s for s, _ in lab.asked} == {"one", "two"}
    code, said = check(lab, capsys)
    assert code == 0 and "only a part of the chapter: one, two" in said and "shows only a part of full-A" in said.splitlines()[-1]
    lab.asked.clear()
    assert lab.draw() == 0 and {s for s, _ in lab.asked} == {"three"}


def test_a_set_whose_drawing_was_killed_is_no_set_and_is_taken_further(lab, capsys):
    class Killed(BaseException):
        pass
    calls = []

    def after():
        calls.append(1)
        if len(calls) == 2:
            raise Killed
    lab.after = after
    with pytest.raises(Killed):
        lab.draw()
    data = lab.data(1)
    if data["state"] != "drawing":                                              # a real kill leaves no time to write this
        data["state"] = "drawing"
        (lab.set(1) / "manifest.json").write_text(json.dumps(data))
    code, said = check(lab, capsys)
    assert code == 3 and "NOT COMPLETE" in said and "CURRENT" not in said
    before, lab.after = set(lab.asked), lambda: None
    lab.asked.clear()
    assert lab.draw() == 0 and check(lab, capsys)[0] == 0
    assert len(lab.asked) < 33      # the finished stills came along, the strips were drawn


def test_what_counts_as_motion():
    page = "<script>const tl = gsap.timeline({ paused: true }); %s</script>"
    assert not review_set.animates(page % 'window.__timelines["a"] = tl;')
    assert review_set.animates(page % 'tl.fromTo("#a", { x: 0 }, { x: 1 }, 0);')
    assert review_set.animates(page % 'gsap.to("#a", { x: 1 });') and review_set.animates("<canvas></canvas>" + page % "")


def test_no_set_and_a_set_on_its_way(lab, capsys):
    assert check(lab, capsys)[0] == 1
    lock = job.Held(lab.home / "review/A/drawing")
    lock.path.parent.mkdir(parents=True)
    assert lock.take()
    try:
        code, said = check(lab, capsys)
        assert code == 4 and "job.py wait my-video-A-set" in said
        with pytest.raises(SystemExit):
            lab.draw()
    finally:
        lock.drop()


def test_an_unbuilt_change_is_told(lab, capsys, monkeypatch):
    lab.draw()
    f = lab.set(1) / "manifest.json"
    data = json.loads(f.read_bytes())
    data["files"] = {"tools/slices.json": "0" * 64}
    f.write_text(json.dumps(data))
    code, said = check(lab, capsys)
    assert code == 3 and "tools/slices.json (not built yet)" in said
    built = hashlib.sha256((lab.copy / "tools/slices.json").read_bytes()).hexdigest()
    (lab.copy / "tools/selection.json").write_text(json.dumps({"hashes": {"tools/slices.json": built}}))
    assert "not built yet" not in check(lab, capsys)[1]                         # built since: its scenes tell what changed


def test_the_background_job_and_the_switch(lab, monkeypatch):
    started, old = [], []
    monkeypatch.setattr(job, "start", lambda name, command: started.append((name, command)) or 0)
    assert review_set.main([str(lab.home), "A"]) == 0
    assert started[0][0] == "my-video-A-set" and started[0][1][-1] == "--here"
    monkeypatch.setenv("CLAUDE_EDIT_REVIEW_SET", "0")
    monkeypatch.setattr(stills, "main", lambda args: old.append(args) or 0)
    assert review_set.main([str(lab.home), "A"]) == 0
    assert old == [[str(lab.copy), "--all", "--out", str(lab.home / "review/A")]] and len(started) == 1


def test_a_picture_with_a_warning_is_drawn_again_in_the_next_set(lab, capsys):
    lab.warnings = ["did not load: assets/stills/pic.png"]
    lab.draw()
    assert "warning  did not load" in check(lab, capsys)[1]
    lab.warnings = []
    lab.asked.clear()
    assert lab.draw() == 0 and {s for s, _ in lab.asked} == {"one", "two", "three"}


def test_a_stopped_set_does_not_hide_what_changed(lab, capsys):
    lab.draw()
    edit(lab)
    lab.draw()
    data = lab.data(2)                                                          # as a kill during the second set leaves it
    data["state"] = "drawing"
    (lab.set(2) / "manifest.json").write_text(json.dumps(data))
    lab.asked.clear()
    assert lab.draw() == 0 and lab.asked == []                                  # its finished pictures still come along
    assert lab.data(3)["previous"] == "set-01" and lab.data(3)["changed"] == ["one"]


def test_a_part_in_between_does_not_hide_what_changed(lab):
    lab.draw()
    edit(lab)
    lab.draw("--scenes", "one")
    lab.asked.clear()
    assert lab.draw() == 0 and lab.asked == [] and lab.data(3)["changed"] == ["one"]


def test_a_chapter_left_between_two_builds_makes_no_ready_set(lab, capsys, monkeypatch):
    real, looks = review_set.settled, []

    def settled(project, longest=1):
        looks.append(1)
        if len(looks) >= 4:                                                     # everything is drawn, then a source changes
            raise review_set.Moving("stale chapter build")
        return real(project, longest)
    monkeypatch.setattr(review_set, "settled", settled)
    assert lab.draw() == 1 and lab.data(1)["missing"] == {}
    code, said = check(lab, capsys)
    assert code == 3 and "NOT COMPLETE: its drawing was stopped or the chapter was between two builds" in said


def test_a_whole_build_older_than_its_sources_is_not_current(lab, capsys):
    lab.draw()
    source = lab.copy / "tools/sections/01-a.mjs"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("x")
    os.utime(source, (time.time() + 60, time.time() + 60))
    code, said = check(lab, capsys)
    assert code == 3 and "tools/sections/01-a.mjs (not built yet)" in said


def test_a_look_at_the_same_moment_does_not_stop_a_set(lab):
    lock = job.Held(lab.home / "review/A/drawing")
    lock.path.parent.mkdir(parents=True)
    assert lock.take()
    threading.Timer(.2, lock.drop).start()
    assert lab.draw() == 0


def test_a_window_line_for_one_scene_draws_only_that_scene(lab):
    lab.draw()
    page = lab.copy / "index.html"
    page.write_text(page.read_text(encoding="utf8").replace('      tl.set("#win", { x: 900 }, 2);\n',
                    '      tl.set("#win", { x: 900 }, 2);\n      tl.set("#win", { x: 500 }, 4);\n'), encoding="utf8")
    lab.asked.clear()
    assert lab.draw() == 0 and {s for s, _ in lab.asked} == {"three"}
    assert [lab.data(2)["scenes"][i]["from"] for i in ("one", "two")] == ["set-01", "set-01"]


def test_files_written_again_draw_nothing(lab):
    lab.draw()
    pic = lab.copy / "assets/stills/pic.png"
    raw = pic.read_bytes()
    pic.unlink()
    pic.write_bytes(raw)
    os.utime(pic, (1, 1))
    lab.asked.clear()
    assert lab.draw() == 0 and lab.asked == [] and lab.data(2)["changed"] == []


def test_a_writers_still_of_a_scene_that_starts_inside_a_frame_is_taken_over(lab):
    page = lab.copy / "index.html"
    page.write_text(page.read_text(encoding="utf8").replace('data-start="2" data-duration="2"', 'data-start="1.985" data-duration="2.014"'), encoding="utf8")
    assert stills.main([str(lab.copy), "--strip", "two"]) == 0 and stills.main([str(lab.copy), "--scenes", "two"]) == 0
    lab.asked.clear()
    assert lab.draw() == 0 and lab.data(1)["pictures_from_the_writer"] > 3
    assert not {f for s, f in lab.asked if s == "two"} & {75, 96, 117}


def test_a_new_crop_is_cut_before_anything_is_drawn(lab, monkeypatch):
    clip, cuts = lab.copy / "assets/clips/two.mp4", []
    clip.parent.mkdir()
    clip.write_bytes(b"old")
    edit(lab, "two", "<img", '<video src="assets/clips/two.mp4"></video><img')
    lab.draw()

    def cut(project, scenes):
        cuts.append(sorted(scenes))
        clip.write_bytes(b"new")
    monkeypatch.setattr(stills, "missing_clips", lambda project, scenes: [] if clip.read_bytes() == b"new" else ["assets/clips/two.mp4"])
    monkeypatch.setattr(stills, "cut_clips", cut)
    lab.asked.clear()
    assert lab.draw() == 0 and cuts == [["one", "three", "two"]]
    assert {s for s, _ in lab.asked} == {"two"} and len(lab.asked) == len(set(lab.asked)) and lab.data(2)["changed"] == ["two"]


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_clip_moved_by_one_frame_is_cut_and_drawn_again(lab, capsys):
    clip = {"id": "two", "file": "assets/clips/two.mp4", "src": "screen", "crop": [0, 0, 64, 64], "w": 64, "h": 64}
    ask = lambda start: (lab.copy / "tools/clips.json").write_text(json.dumps([{**clip, "start": start, "end": round(start + .5, 3)}]))
    (lab.home / "raw").mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=4", "-c:v", "libx264", str(lab.home / "raw/cut.mp4")], check=True)
    (lab.home / "raw/edl.json").write_text('{"fps": 30.0}')
    shutil.copy(review_set.st.KIT / "tools/make_clips.py", lab.copy / "tools")
    edit(lab, "two", "<img", '<video src="assets/clips/two.mp4"></video><img')
    ask(1.0)
    assert lab.draw() == 0
    ask(1.033)
    assert check(lab, capsys)[0] == 3                                              # the clip is not cut yet, and the set is old already
    was = (lab.copy / "assets/clips/two.mp4").read_bytes()
    lab.asked.clear()
    assert lab.draw() == 0 and (lab.copy / "assets/clips/two.mp4").read_bytes() != was
    assert {s for s, _ in lab.asked} == {"two"} and check(lab, capsys)[0] == 0
    stamp = (lab.copy / "assets/clips/two.mp4").stat().st_mtime_ns
    lab.asked.clear()
    assert lab.draw() == 0 and lab.asked == [] and (lab.copy / "assets/clips/two.mp4").stat().st_mtime_ns == stamp


@needs_browser
def test_the_set_holds_the_pictures_of_the_still_taker(project, tmp_path, warm):  # noqa: F811
    home = tmp_path / "my-real-video"
    home.mkdir()
    project.rename(home / "full-A")
    assert review_set.main([str(home), "A", "--here"]) == 0
    out = home / "review/A/set-01"
    assert stills.main([str(home / "full-A"), "--strip", "one", "--out", str(tmp_path / "own")]) == 0
    assert stills.main([str(home / "full-A"), "--scenes", "one,two", "--out", str(tmp_path / "own")]) == 0
    for name in ("one_25.png", "two_95.png"):
        assert (out / name).read_bytes() == (tmp_path / "own" / name).read_bytes()
    from PIL import ImageChops
    a, b = (Image.open(p).convert("RGB") for p in (out / "one_strip-06.jpg", tmp_path / "own/one_strip-06.png"))
    assert max(hi for _, hi in ImageChops.difference(a, b).getextrema()) < 40 and a.size == (1920, 1080)
    assert color(out / "two_60.png", 700, 700) == color(tmp_path / "own/two_60.png", 700, 700)


def test_a_shared_change_lists_only_the_scenes_that_look_different(lab, capsys):
    lab.draw()
    for name in ("one", "two", "three"):
        page = lab.copy / f"compositions/{name}.html"
        page.write_text(page.read_text(encoding="utf8") + "\n/* new kit */", encoding="utf8")
    edit(lab)
    assert lab.draw() == 0
    data = lab.data(2)
    assert data["why"] == {"one": ["page"]} and sorted(data["same_look"]) == ["three", "two"]
    said = check(lab, capsys)[1]
    assert "changed since set-01: one (page)" in said and "2 scenes look exactly as before" in said


def test_a_set_from_before_this_rule_is_compared_by_its_pictures(lab):
    lab.draw()
    data = lab.data(1)
    del data["inputs"]
    (lab.set(1) / "manifest.json").write_text(json.dumps(data))
    edit(lab)
    assert lab.draw() == 0 and lab.data(2)["changed"] == ["one"]


def test_compared_with_the_set_the_reviewer_read(lab):
    lab.draw()
    edit(lab)
    lab.draw()
    edit(lab, "three", "Third", "3rd")
    assert lab.draw("--since", "1") == 0
    data = lab.data(3)
    assert data["changed"] == ["one", "three"] and data["previous"] == "set-01" and data["neighbours"] == ["two"]
    with pytest.raises(SystemExit):
        lab.draw("--since", "9")


def test_a_change_that_no_picture_shows_is_told(lab, capsys):
    lab.draw()
    page = lab.copy / "compositions/one.html"
    page.write_text(page.read_text(encoding="utf8") + "\n/* moves for two frames */", encoding="utf8")
    lab.draw()
    assert lab.data(2)["no_difference_seen"] == ["one"] and "no picture here shows it" in check(lab, capsys)[1]
