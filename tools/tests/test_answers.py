"""Every line of a preflight that may be a fault gets an answer: its name, its answer, and the hand-over that waits for it."""
import datetime
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import answers                                                  # noqa: E402
import chapter_done                                             # noqa: E402
import edge_check                                               # noqa: E402
import preflight                                                # noqa: E402

ROWS = [{"id": "a", "frame0": 0, "frames": 60, "start": 0, "end": 2}, {"id": "b", "frame0": 60, "frames": 60, "start": 2, "end": 4}]


@pytest.fixture
def chapter(tmp_path):
    project = tmp_path / "work/video/full-A"
    for rel, text in {".writer.json": "{}", "index.html": "<p>", "compositions/a.html": "<b>one</b>", "compositions/b.html": "<b>two</b>",
                      "tools/clips.json": "[]", "assets/media/x.mp4": "film"}.items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf8")
    return project


def show(scene, first, a, n, src="assets/media/x.mp4"):
    return {"scene": scene, "src": src, "crop": None, "first": first, "a": a, "n": n, "box": [0, 0, 1920, 1080]}


def cut(*pairs, frame=60):
    return {"rule": "edge", "scene": "a", "t": 2.0, "frame": frame, "text": "a: its last 1 frame", "strays": [["before", 1]], "pairs": [list(p) for p in pairs]}


def edge(project, *pairs, rows=ROWS, **more):
    return answers.edge_items(project, [cut(*pairs, **more)], rows, answers.pages(project, rows))[0]["id"]


def test_a_cut_keeps_its_name_until_the_picture_there_changes(chapter):
    before, after = show("a", 10, 0, 60), show("b", 200, 60, 60)
    name = edge(chapter, (before, after))
    later = [dict(before, a=30), dict(after, a=90)]
    moved = [dict(r, frame0=r["frame0"] + 30) for r in ROWS]
    assert edge(chapter, later, frame=90, rows=moved) == name                                  # the running second alone changes nothing
    (chapter / "compositions/a.html").write_text("<b>another word</b>")
    assert edge(chapter, (before, after)) == name                                              # nor a word elsewhere in a scene that shows the clip
    assert edge(chapter, (dict(before, n=59), after)) != name                                  # ends one frame earlier
    assert edge(chapter, (before, dict(after, first=201))) != name
    assert edge(chapter, (dict(before, crop=[0, 0, 10, 10]), after)) != name
    (chapter / "assets/media/x.mp4").write_text("cut again")
    assert edge(chapter, (before, after)) != name


def test_beside_a_designed_page_the_page_counts_too(chapter):
    name = edge(chapter, (show("a", 10, 0, 60), None))
    (chapter / "compositions/b.html").write_text("<b>other picture</b>")
    assert edge(chapter, (show("a", 10, 0, 60), None)) != name


def test_a_name_is_the_same_in_the_joined_video(chapter):
    joined = chapter.parent / "full"
    for project, folder in ((chapter, "writer-clips/"), (joined, "assets/clips/")):
        (project / "compositions").mkdir(parents=True, exist_ok=True)
        (project / "compositions/a.html").write_text(f'<video id="a-v" src="{folder}a-v.mp4">')
        (project / "compositions/b.html").write_text("<b>")
    assert answers.pages(chapter, ROWS) == answers.pages(joined, ROWS)


def test_only_an_answer_that_says_what_was_seen_counts(chapter):
    items = [{"id": i} for i in ("aaaaa1", "aaaaa2", "aaaaa3", "aaaaa4")]
    (chapter / answers.FILE).write_text("aaaaa1 fine: the same page scrolls on after the cut\n- `aaaaa2`: fine: ok\naaaaa3 will look later at this\n"
                                        "aaaaa4 fine: <what you saw on the frames>\n", "utf-8-sig")     # PowerShell puts a mark before the first line
    assert [i["id"] for i in answers.still_open(chapter, items)] == ["aaaaa2", "aaaaa3", "aaaaa4"]
    joined = chapter.parent / "full"
    joined.mkdir()
    assert len(answers.still_open(joined, items)) == 3                                         # the joined video takes the chapters' answers


def test_a_side_held_for_a_moment_is_repaired_not_explained(chapter, capsys):
    home, hold = chapter.parent, {"id": "aaaaa1", "rule": "HOLD", "t": 2.0, "scene": "a", "text": "HOLD his window"}
    (chapter / answers.FILE).write_text("aaaaa1 fine: it looks good to me there")
    passed(home, chapter, 1, [hold])
    with pytest.raises(ValueError, match="aaaaa1"):
        chapter_done.sign(home, "A")
    assert answers.main([str(home), "--writer", "A"]) == 1
    out = capsys.readouterr().out
    assert "an answer does not count" in out and " fine: " not in out
    assert "aaaaa1" not in "\n".join(answers.review(chapter, [hold]))


def test_a_jump_inside_a_sentence_holds_the_chapter(chapter):
    passed(chapter.parent, chapter, 1, [], exit=1, checks={"layout": {"exit": 0}, "list": {"exit": 1}})
    with pytest.raises(ValueError, match="did not pass"):
        chapter_done.sign(chapter.parent, "A")


def test_an_answer_is_no_change_to_the_chapter(chapter):
    before = chapter_done.stamp(chapter, preflight.inputs(chapter.parent, chapter))
    (chapter / answers.FILE).write_text("aaaaa1 fine: the same page scrolls on")
    assert chapter_done.stamp(chapter, preflight.inputs(chapter.parent, chapter)) == before


def passed(home, project, number, items, **more):
    when = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=number)
    path = home / f"checks/preflight-{number}/preflight.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"project": str(project), "started_at": when.isoformat(), "scenes": [], "exit": 0, "checks": {"layout": {"exit": 0}},
                                "answer": items, "inputs": chapter_done.stamp(project, preflight.inputs(home, project)), **more}), "utf8")


def test_a_chapter_with_an_open_line_is_not_done(chapter, capsys):
    home, item = chapter.parent, {"id": "aaaaa1", "t": 2.0, "scene": "a", "text": "a: its last 1 frame"}
    passed(home, chapter, 1, [item])
    with pytest.raises(ValueError, match="1 line of its last preflight may be a fault and has no answer: aaaaa1"):
        chapter_done.sign(home, "A")
    assert answers.main([str(home), "--writer", "A"]) == 1 and "checks/look/aaaaa1.jpg" in capsys.readouterr().out
    (chapter / answers.FILE).write_text("aaaaa1 fine: the page scrolls on over the cut")
    chapter_done.sign(home, "A")
    assert answers.main([str(home), "--writer", "A"]) == 0 and chapter_done.state(home, "full-A")[0]
    passed(home, chapter, 2, [dict(item, id="bbbbb2")])                                        # a later look found something new
    assert chapter_done.state(home, "full-A") == (None, "its last preflight has a line without an answer")


def test_notes_and_window_lines_have_a_place_and_frames(chapter):
    notes = ["a: x.mp4 moves, then stands still for the last 1.0 s of the scene: use real frames to its end, or say it is meant",
             "b: #word moves at 3 s, after the scene's end at 2.00 s: never seen", "the camera was not scanned for dropped frames"]
    ask = {"rule": "HOLD", "t": 2.0, "text": "his window", "scenes": ["a", "b"], "frames": [57, 63], "key": ["right", "left", "right", 1.7]}
    (chapter.parent / "report").mkdir()
    (chapter.parent / "report/list.json").write_text(json.dumps({"ask": [ask]}))
    items = answers.collect(chapter, ROWS, chapter.parent / "report", notes)
    assert [i["rule"] for i in items] == ["clip", "HOLD", "note"]
    assert items[0]["frames"] == [23, 26, 29, 44, 59] and items[2]["frames"] == [117, 118, 119]
    (chapter / "compositions/b.html").write_text("<b>other picture</b>")
    again = answers.collect(chapter, ROWS, chapter.parent / "report", notes)
    assert again[0]["id"] == items[0]["id"] and again[1]["id"] != items[1]["id"]


def test_the_picture_shows_both_sides_and_marks_the_strange_frames(chapter):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=9", "-pix_fmt", "yuv420p", str(chapter / "assets/media/x.mp4")], check=True)
    found = cut((show("a", 10, 0, 60), show("b", 200, 60, 60)))
    rows = answers.cells(found)
    assert [[f for f, _, _ in row] for row in rows] == [[57, 58, 59], [60, 61, 62]] and [s for *_, s in rows[0]] == [False, False, True]
    found["strays"] = [["before", 5]]
    assert len(answers.cells(found)[0]) == 6                                                   # always one frame from before the change
    item = dict(found, id="aaaaa1")
    answers.draw(chapter, [item])
    assert answers.picture(chapter.parent, item).stat().st_size > 20000
    (chapter / answers.FILE).write_text("aaaaa1 fine: the test card counts on without a jump")
    out = "\n".join(answers.review(chapter, [item]))
    assert "the test card counts on" in out and (chapter.parent / "checks/look/full-A-fine-1.jpg").is_file()


def test_a_picture_with_a_frame_that_was_not_drawn_is_tried_again(chapter, monkeypatch, capsys):
    from PIL import Image
    item, asked = {"id": "aaaaa1", "t": 2.0, "scene": "a", "text": "a: #word moves", "frames": [57, 58, 59]}, []

    def stills(command, timeout, **more):
        asked.append(timeout)
        if len(asked) == 1:
            raise subprocess.TimeoutExpired(command, timeout)
        for second in command[command.index("--at") + 1].split(","):
            Image.new("RGB", (64, 36), "red").save(Path(command[-1]) / f"a_at-{f'{float(second):.3f}'.rstrip('0').rstrip('.')}s.png")
    monkeypatch.setattr(answers.subprocess, "run", stills)
    answers.draw(chapter, [item])
    first = answers.picture(chapter.parent, item).read_bytes()
    assert "tried again next time: aaaaa1" in capsys.readouterr().out
    answers.draw(chapter, [item])
    assert answers.picture(chapter.parent, item).read_bytes() != first and capsys.readouterr().out == ""
    answers.draw(chapter, [item])
    assert len(asked) == 2 and not answers.unfinished(chapter.parent, item).exists()


def test_a_held_picture_over_a_clip_is_a_cut_too():
    html = ('<style>#s-wrap .v{position:absolute;left:0;top:0}</style><div id="root"><div class="v">'
            '<video id="v1" src="assets/media/x.mp4" data-start="0" data-duration="2" data-media-start="1" style="left:0;top:0;width:960px;height:540px"></video>'
            '<video id="v2" src="assets/media/x.mp4" data-start="2" data-duration="2" style="left:0;top:0;width:960px;height:540px"></video>'
            '<div id="held" style="left:0;top:0;width:960px;height:540px"><img src="p.png" style="top:90px;width:960px;height:300px"></div></div></div>'
            '<script>tl.fromTo("#held", { opacity: 0 }, { opacity: 1, duration: 0.01, ease: "none" }, 1.5);%s</script>')
    row = {"id": "s", "frame0": 100, "frames": 120}
    assert [(s.first, s.a, s.n) for s in edge_check.on_page(row, html % "", {})] == [(30, 100, 46)]          # on its first moment the fade still shows the clip; the second is never seen
    out = edge_check.on_page(row, html % 'tl.set("#held", { opacity: 0 }, 3);', {})
    assert [(s.first, s.a, s.n) for s in out] == [(30, 100, 46), (30, 190, 30)] and out[0].box == (0, 0, 960, 540)
    faded = edge_check.on_page(row, html.replace("0.01", "0.4") % "", {})
    assert [(s.a, s.n) for s in faded] == [(100, 60), (160, 60)]                                             # a real fade is no cut


def test_many_moves_nobody_sees_are_one_line_a_scene(tmp_path):
    rows = [{"id": "a", "frame0": 0, "frames": 60}, {"id": "b", "frame0": 60, "frames": 60}]
    notes = [f"a: #x{i} moves at {3 + i} s, after the scene's end at 2.00 s: never seen" for i in range(300)]
    notes += ["b: #y moves at 3 s, after the scene's end at 2.00 s: never seen", "b: clip.mp4 runs out 0.5 s before its end: its last frame stands still"]
    items = answers.note_items(tmp_path, notes, rows)
    assert [i["scene"] for i in items] == ["b", "a", "b"]
    assert "and 299 more" in items[1]["text"] and items[1]["text"].endswith("never seen")
