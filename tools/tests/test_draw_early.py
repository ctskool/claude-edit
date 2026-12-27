"""Drawing finished chapters early: the word that a chapter is done, and the browsers shared with stills and page checks."""
import datetime
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools"), str(Path(__file__).parent)]
import browser_budget                                           # noqa: E402
import chapter_done                                             # noqa: E402
import layout_shards                                            # noqa: E402
import long_warm                                                # noqa: E402
import preflight                                                # noqa: E402
import render_slices                                            # noqa: E402

HF = ROOT / "node_modules/hyperframes"


# ---------- the word that a chapter is done ----------
@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_EDIT_WARM_DONE", raising=False)
    h = tmp_path / "work/video"
    for name in ("full-A", "full-B"):
        for rel, text in {".writer.json": "{}", "index.html": "<p>", "tools/sections/00-one.mjs": "scene()", "compositions/one.html": "<b>",
                          "assets/stills/one.png": "picture", "assets/media/one.mp4": "film", "assets/clips/cut.mp4": "small copy"}.items():
            path = h / name / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, "utf8")
    return h


def check(home, name, number=1, **more):
    """What preflight.py leaves after looking at the chapter as it is now."""
    project = home / name
    when = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=number)
    report = {"project": str(project), "started_at": when.isoformat(), "scenes": [], "exit": 0, "missing_cues": [], "scene_times": {"fix": [], "look": []},
              "checks": {"layout": {"exit": 0}, "joins": {"exit": 0}}, "inputs": chapter_done.stamp(project, preflight.inputs(home, project))} | more
    path = home / f"checks/preflight-{number}/preflight.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(report), "utf8")


def test_only_a_passed_preflight_on_these_very_files_makes_a_chapter_done(home):
    with pytest.raises(ValueError, match="no preflight"):
        chapter_done.sign(home, "A")
    check(home, "full-A", 1, exit=1, checks={"layout": {"exit": 1}})
    with pytest.raises(ValueError, match="did not pass"):
        chapter_done.sign(home, "A")
    check(home, "full-A", 2, exit=1, scene_times={"fix": ["one: starts too early"]})
    with pytest.raises(ValueError, match="did not pass"):
        chapter_done.sign(home, "A")
    check(home, "full-A", 3, scenes=["one"])                    # a look at one scene is not a check of the chapter
    with pytest.raises(ValueError, match="did not pass"):
        chapter_done.sign(home, "A")
    check(home, "full-A", 4, exit=1, checks={"layout": {"exit": 0}, "joins": {"exit": 1}})      # advice about the cut
    chapter_done.sign(home, "A")
    assert chapter_done.state(home, "full-A")[0]
    (home / "full-A/tools/sections/00-one.mjs").write_text("scene(2)", "utf8")
    with pytest.raises(ValueError, match="changed since its last preflight"):
        chapter_done.sign(home, "A")
    with pytest.raises(ValueError, match="no chapter copy"):
        chapter_done.sign(home, "../video/full-A")


@pytest.mark.parametrize("edit", ["page", "still", "film", "new", "gone"])
def test_any_change_to_a_file_ends_it_by_itself(home, edit):
    check(home, "full-A")
    chapter_done.sign(home, "A")
    f = home / "full-A"
    if edit == "page": (f / "compositions/one.html").write_text("<i>", "utf8")
    if edit == "still": (f / "assets/stills/one.png").write_text("other", "utf8")
    if edit == "film": (f / "assets/media/one.mp4").write_text("flim", "utf8")
    if edit == "new": (f / "tools/sections/01-two.mjs").write_text("", "utf8")
    if edit == "gone": (f / "assets/stills/one.png").unlink()
    assert chapter_done.state(home, "full-A") == (None, "changed since it was said to be done")
    assert long_warm.drawable(home, "full-A")[:2] == (None, None)


def test_a_later_preflight_that_fails_on_the_same_files_holds_it_back(home):
    check(home, "full-A", 1)
    chapter_done.sign(home, "A")
    check(home, "full-A", 2, exit=4, empty_first_frames=["one"])        # his cut changed, the chapter did not
    assert chapter_done.state(home, "full-A") == (None, "its last preflight did not pass")
    check(home, "full-A", 3)
    assert chapter_done.state(home, "full-A")[0]


def test_what_is_not_an_edit_leaves_it_done(home):
    check(home, "full-A")
    chapter_done.sign(home, "A")
    (home / "full-A/assets/clips/cut.mp4").write_text("made again for a check", "utf8")
    page = home / "full-A/compositions/one.html"
    os.utime(page, (time.time() + 9, time.time() + 9))          # built again, same page
    assert chapter_done.state(home, "full-A")[0]
    assert chapter_done.main([str(home), "--undo", "A"]) == 0
    assert chapter_done.state(home, "full-A") == (None, "nobody has said it is done")


def test_collecting_a_chapter_leaves_it_done(home):
    """writers.py --integrate writes down what it took in the chapter's .writer.json."""
    check(home, "full-A")
    chapter_done.sign(home, "A")
    (home / "full-A/.writer.json").write_text('{"lead": {"taken": 1}}', "utf8")
    assert chapter_done.state(home, "full-A")[0]
    os.utime(home / "full-A/index.html", (time.time() + 9, time.time() + 9))        # and when the files are read again
    assert chapter_done.state(home, "full-A")[0]


def test_the_shorts_preflight_is_never_taken_for_this_one(home):
    """A render that has drawn has tools/beat_render first on its path, where a second preflight.py is. The watcher died of it."""
    check(home, "full-A")
    chapter_done.sign(home, "A")
    os.utime(home / "full-A/compositions/one.html", (time.time() + 9, time.time() + 9))
    code = ("import sys; from pathlib import Path; sys.path[:0] = [sys.argv[1], sys.argv[1] + '/beat_render']; import preflight, chapter_done; "
            "assert not hasattr(preflight, 'inputs'); print(chapter_done.state(Path(sys.argv[2]), 'full-A')[1])")
    r = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "tools"), str(home)], capture_output=True, text=True)
    assert r.stdout.strip() == "None", r.stderr


def test_the_drawer_takes_only_done_chapters_the_first_done_first(home, monkeypatch):
    for n, name in enumerate(("full-A", "full-B")):
        check(home, name, n + 1)
    drawn = []
    monkeypatch.setattr(long_warm.evidence, "run_dir", lambda run: home)
    monkeypatch.setattr(long_warm, "v3", lambda raw: True)
    monkeypatch.setattr(long_warm, "take", lambda *_: True)
    monkeypatch.setattr(long_warm, "give_back", lambda: None)
    monkeypatch.setattr(long_warm, "draw", lambda home, name, res, a: drawn.append(name) or "done")
    monkeypatch.delenv("CLAUDE_EDIT_WARM_EARLY", raising=False)     # =1 also takes the ones that wait for their review: below
    long_warm.main([str(home)])
    assert drawn == []
    chapter_done.sign(home, "B")
    time.sleep(.02)
    chapter_done.sign(home, "A")
    long_warm.main([str(home)])
    assert drawn == ["full-B", "full-A"]
    monkeypatch.setenv("CLAUDE_EDIT_WARM_DONE", "0")            # as before: whatever passed its preflight
    chapter_done.main([str(home), "--undo", "A", "B"])
    drawn.clear()
    monkeypatch.setattr(long_warm, "checked", lambda home, name: ("x", None) if name == "full-A" else (None, "no"))
    long_warm.main([str(home)])
    assert drawn == ["full-A"]


@pytest.fixture
def watcher(home, monkeypatch):
    """main() without a computer to share. watcher.draw is called for every chapter it takes and says how that ended."""
    w = SimpleNamespace(drawn=[], draw=lambda name, a: "done")
    monkeypatch.setenv("CLAUDE_EDIT_WARM_EARLY", "1")
    monkeypatch.setattr(long_warm.evidence, "run_dir", lambda run: home)
    monkeypatch.setattr(long_warm, "v3", lambda raw: True)
    monkeypatch.setattr(long_warm, "take", lambda *_: True)
    monkeypatch.setattr(long_warm, "give_back", lambda: None)
    monkeypatch.setattr(long_warm, "draw", lambda home, name, res, a: w.drawn.append(name) or w.draw(name, a))
    return w


def test_a_chapter_done_again_after_a_last_repair_keeps_its_place(home, watcher, monkeypatch):
    """In a real edit one chapter was done second and repaired once more: it went to the end of the line and was never drawn."""
    shutil.copytree(home / "full-B", home / "full-C")
    for n, name in enumerate(("full-A", "full-B", "full-C")):
        check(home, name, n + 1)
        chapter_done.sign(home, name[5:])
        time.sleep(.02)

    def draw(name, a):
        if len(watcher.drawn) == 1:                             # while A is drawn, B gets its last repair
            (home / "full-B/compositions/one.html").write_text("<i>", "utf8")
            check(home, "full-B", 4)
            chapter_done.sign(home, "B")
        return "done"

    watcher.draw = draw
    long_warm.main([str(home)])
    assert watcher.drawn == ["full-A", "full-B", "full-C"]


def test_chapters_that_wait_for_their_review_are_drawn_when_nothing_is_done(home, watcher):
    check(home, "full-A", 1)
    long_warm.main([str(home)])
    assert watcher.drawn == ["full-A"]                          # B has not passed a preflight
    check(home, "full-B", 2)
    chapter_done.sign(home, "B")
    watcher.drawn.clear()
    long_warm.main([str(home)])
    assert watcher.drawn == ["full-B", "full-A"]                # a done one always first
    (home / "full-A/compositions/one.html").write_text("<i>", "utf8")
    os.utime(home / "full-A/compositions/one.html", (time.time() + 9, time.time() + 9))
    watcher.drawn.clear()
    long_warm.main([str(home)])
    assert watcher.drawn == ["full-B"]                          # A is being repaired


def test_a_done_chapter_does_not_wait_for_one_that_is_not(home, watcher):
    for n, name in enumerate(("full-A", "full-B")):
        check(home, name, n + 1)
    asked = []

    def draw(name, a):
        if len(watcher.drawn) == 1:
            asked.append(a.better())                            # draw() asks this every few seconds
            chapter_done.sign(home, "B")
            asked.append(a.better())
            return "put aside"
        asked.append(a.better)
        return "done"

    watcher.draw = draw
    long_warm.main([str(home)])
    assert watcher.drawn == ["full-A", "full-B", "full-A"]      # and then the rest of A
    assert asked[:3] == [False, True, None]


# ---------- the browsers ----------
class Status(http.server.BaseHTTPRequestHandler):
    now = {"busy": 0, "waiting": 0}

    def do_GET(self):
        body = json.dumps(self.now if self.headers["x-stills"] == "t" else {}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(browser_budget.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(browser_budget.os, "cpu_count", lambda: 28)
    for name in ("CLAUDE_EDIT_BROWSERS", "CLAUDE_EDIT_BROWSER_BUDGET", "CLAUDE_EDIT_WARM_SHARE"):
        monkeypatch.delenv(name, raising=False)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Status)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    (tmp_path / "claude-edit-stills").mkdir()
    (tmp_path / "claude-edit-stills/x.json").write_text(json.dumps({"port": s.server_port, "token": "t", "pid": os.getpid()}))
    Status.now = {"busy": 0, "waiting": 0}
    yield s
    s.shutdown()


def test_stills_come_first_then_checks_then_drawing(server, tmp_path, monkeypatch):
    assert browser_budget.total() == 14 and browser_budget.for_checks() == 14 and browser_budget.room(6) is None
    Status.now = {"busy": 1, "waiting": 0}                      # a single page is enough for drawing to wait
    assert browser_budget.for_checks() == 13 and browser_budget.room(6) == "stills"
    Status.now = {"busy": 7, "waiting": 5}
    assert browser_budget.for_checks() == 7 and browser_budget.room(6) == "stills"
    monkeypatch.setenv("CLAUDE_EDIT_BROWSERS", "8")
    assert browser_budget.for_checks() == browser_budget.CHECKS_LEAST
    monkeypatch.setenv("CLAUDE_EDIT_BROWSER_BUDGET", "0")
    assert browser_budget.for_checks() == 99 and browser_budget.room(6) is None


def test_a_page_check_counts_while_it_runs_and_drawing_waits_for_it(server, tmp_path, monkeypatch):
    monkeypatch.setattr(layout_shards.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(layout_shards, "free_memory", lambda: 64e9)
    monkeypatch.delenv("CLAUDE_EDIT_LAYOUT_LANES", raising=False)
    code = ("import sys,time; sys.path[:0]=sys.argv[2:]; import layout_shards as s; s.tempfile.gettempdir=lambda: sys.argv[1]\n"
            "s.free_memory=lambda: 64e9\nwith s.lanes_for(64) as n: print(n,flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-B", "-c", code, str(tmp_path), str(KIT), str(ROOT / "tools")], stdout=subprocess.PIPE, text=True)
    try:
        lanes = int(p.stdout.readline())
        assert browser_budget.checks() == lanes > 1
        monkeypatch.setenv("CLAUDE_EDIT_BROWSERS", str(lanes + 5))
        assert browser_budget.room(6) == "page checks" and browser_budget.room(5) is None
        for _ in range(3):                                      # looking takes nobody's place
            assert browser_budget.checks() == lanes
    finally:
        p.kill()
        p.wait()
    assert browser_budget.checks() == 0                         # a check that was killed holds nothing
    Status.now = {"busy": 7, "waiting": 9}
    monkeypatch.setenv("CLAUDE_EDIT_BROWSERS", "10")
    with layout_shards.lanes_for(64) as n:
        assert n == 3


def test_a_dead_or_strange_still_server_is_nobody_waiting(server, tmp_path):
    Status.now = {"busy": 7, "waiting": 9}
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    state = tmp_path / "claude-edit-stills/x.json"
    row = json.loads(state.read_text())
    state.write_text(json.dumps(row | {"pid": gone.pid}))
    t = time.monotonic()
    assert browser_budget.stills() == (0, 0) and time.monotonic() - t < 1
    for text in ("{", "[]", json.dumps(row | {"token": "other"})):
        state.write_text(text)
        assert browser_budget.stills() == (0, 0)


def test_with_no_share_the_gate_is_there_only_while_there_is_no_room(server, tmp_path, monkeypatch):
    monkeypatch.setattr(browser_budget, "LOOK", .02)
    monkeypatch.setenv("CLAUDE_EDIT_WARM_SHARE", "0")
    gate = tmp_path / "pause"
    gate.touch()                                                # left by a process that had this number before
    turn = browser_budget.Turn(gate, 6)
    try:
        assert not gate.exists()
        Status.now = {"busy": 7, "waiting": 9}
        until(gate.exists)
        waiter = threading.Thread(target=turn.wait)
        waiter.start()
        time.sleep(.15)
        assert waiter.is_alive() and turn.given() > 0
        Status.now = {"busy": 0, "waiting": 0}
        until(lambda: not gate.exists())
        waiter.join(2)
        assert not waiter.is_alive()
        monkeypatch.setattr(browser_budget, "room", lambda n: 1 / 0)     # on any doubt it draws
        turn.close()
        turn.why = "stills"
        until(lambda: not gate.exists())
    finally:
        turn.stop()
    assert not gate.exists()


def test_the_share_is_two_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("CLAUDE_EDIT_WARM_SHARE", raising=False)
    assert browser_budget.share() == 2
    for text, n in (("0", 0), ("3", 3), ("many", 2)):
        monkeypatch.setenv("CLAUDE_EDIT_WARM_SHARE", text)
        assert browser_budget.share() == n


@pytest.mark.parametrize("share", [1, 2, 3, 9])
def test_while_others_work_drawing_keeps_its_share(tmp_path, monkeypatch, share):
    """In a real edit stills were asked for without a pause for 26 minutes: the drawing stood still for all of it."""
    monkeypatch.setenv("CLAUDE_EDIT_WARM_SHARE", str(share))
    monkeypatch.setattr(browser_budget, "LOOK", 1e6)            # the looks are counted here
    why = ["stills"]
    monkeypatch.setattr(browser_budget, "room", lambda n: why[0])
    turn = browser_budget.Turn(tmp_path / "pause-1", 6)
    try:
        drawing = [not turn.gate.exists()]
        for _ in range(59):
            turn.look()
            drawing.append(not turn.gate.exists())
        assert sum(drawing) == 10 * min(share, 6)
        assert all(any(drawing[i:i + 6]) for i in range(54))    # never still for a whole round: no frame is held for long
        why[0], calm = None, 0
        for _ in range(browser_budget.CALM):                    # they are done: full speed
            calm = turn.look(calm)
        assert turn.why is None and not turn.gate.exists()
        turn.look()
        assert not turn.gate.exists()
    finally:
        turn.stop()


@pytest.mark.parametrize("asked", range(1, 9))
@pytest.mark.parametrize("quiet", [1, 2, 3, 4])
def test_stills_that_come_in_bursts_leave_the_share_too(tmp_path, monkeypatch, asked, quiet):
    """Each burst once began with the turns that stand still, and a short pause did not count: 14% was left instead of a third."""
    monkeypatch.delenv("CLAUDE_EDIT_WARM_SHARE", raising=False)
    monkeypatch.setattr(browser_budget, "LOOK", 1e6)
    why = [None]
    monkeypatch.setattr(browser_budget, "room", lambda n: why[0])
    turn, calm, drawing = browser_budget.Turn(tmp_path / "pause-1", 6), 0, []
    try:
        for i in range(12 * (asked + quiet)):
            why[0] = "stills" if i % (asked + quiet) < asked else None
            calm = turn.look(calm)
            drawing.append(not turn.gate.exists())
        assert sum(drawing) >= len(drawing) / 3
        assert all(any(drawing[i:i + 5]) for i in range(len(drawing) - 5))
    finally:
        turn.stop()


@pytest.mark.parametrize("busy, waiting, open_looks", [(1, 0, 40), (2, 0, 30), (1, 1, 30), (3, 0, 20), (6, 5, 20)])
def test_beside_a_few_stills_drawing_goes_on_faster(server, tmp_path, monkeypatch, busy, waiting, open_looks):
    monkeypatch.setattr(browser_budget, "LOOK", 1e6)
    Status.now = {"busy": busy, "waiting": waiting}
    said = []
    turn = long_warm.Pace(tmp_path / "pause-1", 6, said.append)
    try:
        drawing = [not turn.gate.exists()]
        for _ in range(59):
            turn.look()
            drawing.append(not turn.gate.exists())
        assert sum(drawing) == open_looks
        monkeypatch.setattr(browser_budget, "TELL", 0.)
        turn.look()
        assert said[-1].endswith(f"draws at {open_looks // 10}/6 speed")
        monkeypatch.setenv("CLAUDE_EDIT_WARM_SHARE", "0")       # told how much: that and no more
        for _ in range(6):
            turn.look()
            assert turn.gate.exists()
    finally:
        turn.stop()


def test_the_log_says_what_it_gives_way_to_and_not_too_often(server, tmp_path, monkeypatch):
    clock = [1000.]
    monkeypatch.setattr(browser_budget, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=time.sleep))
    monkeypatch.setattr(browser_budget, "LOOK", 1e6)
    monkeypatch.setenv("CLAUDE_EDIT_WARM_SHARE", "2")
    Status.now = {"busy": 7, "waiting": 5}
    said = []
    turn = browser_budget.Turn(tmp_path / "pause-1", 6, said.append)
    try:
        for _ in range(150):                                    # two and a half minutes
            clock[0] += 1
            turn.look()
        assert len(said) == 3
        assert said[0] == "gives way to stills for 10 s now (7 browsers taking stills, 5 pages waiting), draws at 2/6 speed"
        monkeypatch.setattr(browser_budget, "room", lambda n: "page checks")
        for _ in range(60):
            clock[0] += 1
            turn.look()
        assert "page checks" in said[-1]
        assert turn.summary().startswith("140 s of it giving way: 101 s for stills, 39 s for page checks"), turn.summary()
    finally:
        turn.stop()
    assert browser_budget.Turn(tmp_path / "pause-2", 6).summary() == ""


def test_waiting_for_other_work_is_in_the_log_with_its_reason(home, monkeypatch, capsys):
    for n, name in enumerate(("full-A", "full-B")):
        check(home, name, n + 1)
        chapter_done.sign(home, name[5:])
    looks = iter([False, False, True, True])
    monkeypatch.setattr(long_warm.evidence, "run_dir", lambda run: home)
    monkeypatch.setattr(long_warm, "v3", lambda raw: True)
    monkeypatch.setattr(long_warm, "take", lambda *_: next(looks))
    monkeypatch.setattr(long_warm, "in_the_way", lambda *_: "render of another video")
    monkeypatch.setattr(long_warm, "give_back", lambda: None)
    monkeypatch.setattr(long_warm, "draw", lambda *_: "done")
    monkeypatch.setattr(long_warm.time, "sleep", lambda s: None)
    long_warm.main([str(home), "--watch", "--idle", ".005"])
    out = capsys.readouterr().out
    assert out.count("full-A waits for render of another video, 0 s so far, 1 more behind it") == 1
    assert out.count("nothing left to draw now. 2 chapters drawn") == 1
    assert "nothing to do, leaving. 2 chapters drawn" in out


def test_two_jobs_that_take_turns_do_not_fill_the_log(home, monkeypatch, capsys):
    check(home, "full-A", 1)
    chapter_done.sign(home, "A")
    clock, looks = [1000.], []
    monkeypatch.setattr(long_warm.evidence, "run_dir", lambda run: home)
    monkeypatch.setattr(long_warm, "v3", lambda raw: True)
    monkeypatch.setattr(long_warm, "take", lambda *_: clock[0] > 1600)
    monkeypatch.setattr(long_warm, "in_the_way", lambda *_: looks.append(1) or ("transcribe.py", "a cut render")[len(looks) % 2])
    monkeypatch.setattr(long_warm, "give_back", lambda: None)
    monkeypatch.setattr(long_warm, "draw", lambda *_: "done")
    monkeypatch.setattr(long_warm, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)))
    long_warm.main([str(home)])
    out = capsys.readouterr().out
    assert 2 <= out.count("full-A waits for") <= 11             # ten minutes, 300 looks
    assert "1 chapters drawn in 0 min, 10 min of waiting" in out


@pytest.mark.skipif(os.name != "nt", reason="Windows only: an open file cannot be deleted")
def test_a_gate_another_program_has_open_never_holds_the_drawing_for_good(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_EDIT_WARM_SHARE", "0")
    monkeypatch.setattr(browser_budget, "LOOK", .02)
    why = ["stills"]
    monkeypatch.setattr(browser_budget, "room", lambda n: why[0])
    turn = browser_budget.Turn(tmp_path / "pause-1", 6)
    try:
        with turn.gate.open("rb"):                              # as a virus scanner may
            why[0] = None
            time.sleep(.3)
            assert turn.gate.exists() and turn.thread.is_alive()
            turn.stop()                                         # leaving does not fail on it either
        turn = browser_budget.Turn(turn.gate, 6)
        assert not turn.gate.exists() and turn.why is None
        why[0] = "stills"
        until(turn.gate.exists)
        with turn.gate.open("rb"):
            why[0] = None
            time.sleep(.3)
        until(lambda: not turn.gate.exists() and turn.why is None)
        turn.wait()
    finally:
        turn.stop()


@pytest.mark.skipif(os.name != "nt", reason="Windows only: an open file cannot be deleted")
def test_what_a_stopped_drawing_left_open_does_not_stop_the_drawer(tmp_path):
    gate = tmp_path / "slices/_warm/pause-1"
    gate.parent.mkdir(parents=True)
    with gate.open("wb"):
        long_warm.sweep(tmp_path)
    long_warm.sweep(tmp_path)
    assert not gate.exists()


def until(what, seconds=5):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end
        time.sleep(.01)


# ---------- giving way inside a drawing ----------
@pytest.mark.skipif(not (HF / "dist").is_dir() or not shutil.which("node"), reason="needs the pinned HyperFrames")
def test_only_drawing_ahead_gets_the_pause_and_it_never_holds_a_frame_for_long(tmp_path):
    fast = (KIT / "render_fast.mjs").as_uri()
    code = f"""import {{qualified}} from {json.dumps(fast)};
      const text = [...qualified({json.dumps(str(HF))})].find(([u]) => u.includes('AB6DKVKC'))[1];
      const at = text.indexOf('async function editPause()');
      if (at < 0) {{ console.log('none ' + text.includes('editPause')); process.exit(); }}
      const head = text.indexOf('async function prepareFrameForCapture(');
      console.log(text.slice(head).split('\\n')[1].trim());
      console.log(text.slice(at, text.indexOf('\\n}}', at) + 2));"""
    run = lambda **env: subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, encoding="utf8", cwd=ROOT,
                                       env={k: v for k, v in {**os.environ, "CLAUDE_EDIT_RENDER_PAUSE": None, **env}.items() if v is not None})
    assert run().stdout.strip() == "none false"
    out = run(CLAUDE_EDIT_RENDER_PAUSE="x").stdout
    first, body = out.split("\n", 1)
    assert first == "await editPause();"
    gate = tmp_path / f"pause-{os.getpid()}"
    script = tmp_path / "t.mjs"
    script.write_text("import * as editPauseFs from 'node:fs';\n" + body.replace("4e4", "700") + """
      const time = async () => { const t = Date.now(); await editPause(); return Date.now() - t; };
      const a = await time(); editPauseFs.writeFileSync(process.env.CLAUDE_EDIT_RENDER_PAUSE, '');
      const b = await time(); setTimeout(() => editPauseFs.rmSync(process.env.CLAUDE_EDIT_RENDER_PAUSE), 200);
      const c = await time(); console.log(JSON.stringify([a, b, c]));""", "utf8")
    a, b, c = json.loads(subprocess.run(["node", str(script)], capture_output=True, text=True, env={**os.environ, "CLAUDE_EDIT_RENDER_PAUSE": str(gate)}).stdout)
    assert a < 60 <= 180 <= c < 650 <= b
    dead = subprocess.Popen([sys.executable, "-c", ""])
    dead.wait()
    b = json.loads(subprocess.run(["node", str(script)], capture_output=True, text=True, env={**os.environ, "CLAUDE_EDIT_RENDER_PAUSE": str(tmp_path / f"pause-{dead.pid}")}).stdout)[1]
    assert b < 180                                              # its drawer is gone: nobody would take the file away


@pytest.fixture
def scenes(home, tmp_path, monkeypatch):
    """_draw() of chapter A with three scenes of 1,500 frames and nothing that opens a browser."""
    monkeypatch.setenv("CLAUDE_EDIT_WARM_EARLY", "1")
    check(home, "full-A")
    k = SimpleNamespace(drawn=[], cut=[], saved={}, clips=[], kept=set(), after=lambda: None)
    rows = [{"id": f"s{i}", "frames": 1500, "pg": {"pkey": f"{i:016x}", "win": None, "place": None}, "key": f"k{i}"} for i in range(3)]
    monkeypatch.setattr(long_warm, "plan", lambda *_: (rows, {}, {}))
    monkeypatch.setattr(long_warm, "still", lambda *_: True)
    monkeypatch.setattr(long_warm, "page_of", lambda folder, scene: scene)      # nothing is built here: both builds gave this page
    monkeypatch.setattr(long_warm, "encoder", lambda path: "h264_nvenc")
    monkeypatch.setattr(long_warm, "films", lambda w: {f"s{i}": [f"writer-clips/{i}.mp4"] for i in range(3)}, raising=False)
    monkeypatch.setattr(long_warm, "make_clips", lambda project, w, files, raw, revisions, K: k.clips.append(files), raising=False)

    class Cache:
        def __init__(self, store, *_):
            self.store, self.reels = store, store / "reels"
        page_index = lambda self: k.saved
        cached_page = lambda self, pkey, n: ("reel", 0) if pkey in k.kept else None
        hit = lambda self, *_: False
        save_index = lambda self: None
        publish = lambda self, tmp, path, got, pages=None: k.saved.update(pages or {})

    def cut(home, project, s, *_):
        k.cut.append((s["id"], list(k.drawn)))
        return True, 1500, "gpu", 0

    def reel(w, ids, out, res, log):
        k.drawn.append(ids)
        k.after()
        return 0

    k.r = SimpleNamespace(DRAW_4K=False, frames=lambda *_: 1500, draw_reel=reel, make_slice=cut,
                          page_base=lambda *_: None, footage_base=None)
    store = home / "slices/nv-1080"
    store.mkdir(parents=True)
    w = tmp_path / "copy"
    w.mkdir()
    long_warm.workspace(home / "full-A", w)
    turn = SimpleNamespace(wait=lambda: None, given=lambda: 0, summary=lambda: "")
    k.draw = lambda cut_ok=False: long_warm._draw(k.r, Cache, home, home / "full-A", w, store, 1, "", cut_ok, {}, {}, {}, 0, turn)
    yield k
    long_warm.long_build.unlink(w / "assets")


def test_a_chapter_that_changes_while_it_is_drawn_keeps_only_what_was_drawn(home, scenes):
    """The reel under way is finished work of the old page, under the old page's key. No further reel is begun."""
    chapter_done.sign(home, "A")
    scenes.after = lambda: (home / "full-A/compositions/one.html").write_text("<i>", "utf8")
    assert scenes.draw() == 0
    assert scenes.drawn == [["s0"]] and set(scenes.saved) == {f"{0:016x}"}


def test_a_chapter_that_is_not_done_makes_room_after_the_reel_it_is_at(home, scenes):
    def after():
        long_warm.enough(home, os.getpid()).parent.mkdir(parents=True, exist_ok=True)
        long_warm.enough(home, os.getpid()).touch()

    scenes.after = after
    assert scenes.draw() == long_warm.PUT_ASIDE
    assert scenes.drawn == [["s0"]] and set(scenes.saved) == {f"{0:016x}"}
    long_warm.sweep(home)
    assert not long_warm.enough(home, os.getpid()).exists()
    scenes.after, scenes.kept = lambda: None, {f"{0:016x}"}     # later: only what is left
    assert scenes.draw() == 0 and scenes.drawn == [["s0"], ["s1"], ["s2"]]


def test_clips_are_made_for_the_scenes_that_have_to_be_drawn_and_no_others(home, scenes):
    """A chapter with nothing left to draw took 50 s in a real edit: the clips of all its scenes were cut first."""
    chapter_done.sign(home, "A")
    scenes.kept = {f"{i:016x}" for i in range(3)}
    assert scenes.draw(True) == 0 and scenes.drawn == scenes.clips == []
    scenes.kept = {f"{0:016x}", f"{2:016x}"}
    assert scenes.draw(True) == 0
    assert scenes.drawn == [["s1"]] and scenes.clips == [["writer-clips/1.mp4"]]


def test_a_done_chapter_gets_its_slices_and_one_that_may_still_change_only_its_drawing(home, scenes):
    assert scenes.draw(True) == 0
    assert scenes.drawn == [["s0"], ["s1"], ["s2"]] and scenes.cut == []
    chapter_done.sign(home, "A")
    scenes.kept = {f"{i:016x}" for i in range(3)}               # drawn before: now the face window, without a browser
    assert scenes.draw(True) == 0
    assert len(scenes.drawn) == 3 and sorted(i for i, _ in scenes.cut) == ["s0", "s1", "s2"]
    scenes.cut.clear(), scenes.drawn.clear()
    scenes.kept = set()
    assert scenes.draw(True) == 0
    assert all([i] in drawn for i, drawn in scenes.cut) and len(scenes.cut) == 3      # each after its own reel
    scenes.r.make_slice = lambda *_: 1 / 0
    with pytest.raises(ZeroDivisionError):                      # a slice that fails is not lost in the background
        scenes.draw(True)


def test_the_next_reel_is_made_ready_while_one_is_drawn_from_what_was_planned(home, scenes, tmp_path):
    """Its page is built later than the plan. An edit saved in between must not be drawn under the key of the page before it."""
    chapter_done.sign(home, "A")
    page = home / "full-A/tools/sections/00-one.mjs"
    seen, ready, stopped = {}, threading.Event(), []

    class Waiting:
        def __init__(self, folder, ids, K, out, log):
            self.folder, self.ids, self.out, self.log = folder, ids, out, log
            seen[ids[0]] = (folder / "tools/sections/00-one.mjs").read_text("utf8"), (folder / "assets/stills/one.png").read_text("utf8")
            if ids == ["s1"]:
                ready.set()

        def draw(self):
            if self.ids == ["s0"]:
                assert ready.wait(10)                           # the second waits before the first has ended
                page.write_text("scene(2)", "utf8")
            scenes.drawn.append(self.ids)
            return 0

        def stop(self):
            stopped.append(self.ids)

    scenes.r.FAST, scenes.r.HF_BIN, scenes.r.Waiting = True, Path(__file__), Waiting
    assert scenes.draw() == 0
    assert scenes.drawn == [["s0"]] and stopped == [["s1"]]     # it changed: the one that waits is ended, not drawn
    assert seen == {"s0": ("scene()", "picture"), "s1": ("scene()", "picture")}
    assert not list(home.glob(".worker-warm-*")) and (home / "full-A/assets/stills/one.png").read_text("utf8") == "picture"


def test_a_program_that_ends_late_leaves_no_working_copy_behind(home, scenes):
    """Windows keeps a folder while a program still stands in it: twelve empty ones stayed in one project."""
    chapter_done.sign(home, "A")
    held = []

    def reel(w, *rest):
        held.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"], cwd=w))
        return 0

    scenes.r.draw_reel = reel
    try:
        assert scenes.draw() == 0 and len(held) == 3
        assert not list(home.glob(".worker-warm-*"))
    finally:
        for p in held:
            p.wait()


def test_a_reel_made_ready_from_a_changed_chapter_shows_the_planned_page(home, tmp_path):
    w, folder = tmp_path / "w", tmp_path / "twin"
    w.mkdir(), folder.mkdir()
    long_warm.workspace(home / "full-A", w)
    (home / "full-A/tools/sections/00-one.mjs").write_text("scene(2)", "utf8")
    (home / "full-A/index.html").write_text("<q>", "utf8")
    long_warm.twin(w, folder)
    assert (folder / "tools/sections/00-one.mjs").read_text("utf8") == "scene()" and (folder / "index.html").read_text("utf8") == "<p>"
    for f in (w, folder):
        long_warm.long_build.unlink(f / "assets"), long_warm.long_build.unlink(f)
    assert (home / "full-A/assets/media/one.mp4").read_text("utf8") == "film"


def test_the_drawer_tells_the_renderer_where_its_gate_is(monkeypatch):
    source = (ROOT / "tools/long_warm.py").read_text("utf8")
    assert source.index('os.environ["CLAUDE_EDIT_RENDER_PAUSE"]') < source.index("import render_slices as r")
    assert "CLAUDE_EDIT_RENDER_PAUSE" not in (KIT / "render_slices.py").read_text("utf8")


def test_a_lock_nobody_signed_does_not_hold_the_drawer_for_good(tmp_path, monkeypatch):
    """A program that is killed between taking the lock and signing it leaves an empty folder."""
    monkeypatch.setattr(long_warm.gpu_lock, "LOCK", tmp_path / "lock")
    monkeypatch.setattr(long_warm.gpu_lock, "WAITERS", tmp_path / "waiters")
    monkeypatch.setattr(long_warm, "waiters", lambda: [])
    monkeypatch.setattr(long_warm, "busy", lambda allow: None)
    (tmp_path / "lock").mkdir()
    assert long_warm.in_the_way(False) == "the GPU lock" and long_warm.in_the_way(False)       # somebody may be signing it
    os.utime(tmp_path / "lock", (1, 1))
    long_warm.in_the_way(False)
    assert long_warm.in_the_way(False) is None


# ---------- a chapter whose tools read more than its own four folders ----------
from test_chapter_check import reads_beside  # noqa: E402,F401  (a small project that really builds)
from test_long_keys import v3, video  # noqa: E402,F401


@pytest.fixture
def real(reads_beside, v3, monkeypatch):  # noqa: F811
    """The real drawing process of chapter A up to the browser: a program that waits for its sign stands in for HyperFrames."""
    k = SimpleNamespace(home=reads_beside, pages={}, before=lambda: None)
    waits = ("import os,sys,time\nwhile not os.path.exists(os.environ['CLAUDE_EDIT_RENDER_GATE']): time.sleep(.01)\n"
             "open(sys.argv[1], 'wb').write(b'film')")
    monkeypatch.setattr(render_slices, "fast_cmd", lambda K, out: [sys.executable, "-c", waits, str(out)])
    monkeypatch.setattr(render_slices, "frames", lambda path, *_: {b"film": 90}.get(path.read_bytes() if path.is_file() else b"", -1))
    monkeypatch.setattr(render_slices, "FAST", True)
    monkeypatch.setattr(long_warm, "REEL_FRAMES", 90)           # each scene is a reel
    monkeypatch.setattr(long_warm, "drawable", lambda home, name: (1, "stamp", None))
    monkeypatch.setattr(long_warm, "encoder", lambda path: "h264_nvenc")
    monkeypatch.setattr(long_warm.qos_watch, "start", lambda: lambda: None)
    monkeypatch.setenv("CLAUDE_EDIT_BROWSER_BUDGET", "0")
    draw = render_slices.Waiting.draw

    def drawn(reel):
        for page in (reel.folder / "compositions").glob("*.html"):
            k.pages[page.stem] = page.read_text("utf8")
        k.before()
        return draw(reel)

    monkeypatch.setattr(render_slices.Waiting, "draw", drawn)
    k.index = lambda: json.loads((k.home / "slices/nv-1080/pages.json").read_text("utf8")) if (k.home / "slices/nv-1080/pages.json").is_file() else {}
    return k


def test_a_chapter_with_folders_of_its_own_is_drawn_ahead(real):
    files = {p: p.read_bytes() for p in real.home.rglob("*") if p.is_file()}
    assert long_warm.one(real.home, "full-A", "") == 0
    assert set(real.pages) == {"one", "two"} and "<b>Four models M1 2 2 3 1</b>" in real.pages["one"] and len(real.index()) == 2
    assert {p: p.read_bytes() for p in files if p.is_file()} == files and not list(real.home.glob(".worker-warm-*"))
    left = real.home / ".worker-warm-left"                      # and of a drawing that was ended hard, the next one takes only the links
    left.mkdir()
    long_warm.workspace(real.home / "full-A", left)
    assert (left / "own/list.json").is_file()
    long_warm.sweep(real.home)
    assert not left.exists() and {p: p.read_bytes() for p in files if p.is_file()} == files


@pytest.mark.parametrize("what", ["facts.json", "full-A/own/list.json"])
def test_a_file_the_tools_read_that_changes_while_a_chapter_is_drawn_never_gives_a_picture_an_old_name(real, what, capsys):
    """The plan names scene one by the page of before. Its reel is built a moment later, from the new file."""
    plan = long_warm.plan

    def planned(*args):
        rows = plan(*args)
        (real.home / what).write_text('{"name": "Five models"}' if what == "facts.json" else "[1, 2, 3]", "utf8")
        return rows

    long_warm.plan = planned
    try:
        assert long_warm.one(real.home, "full-A", "") == 1
    finally:
        long_warm.plan = plan
    assert len(real.index()) == 1 and "scene one" in capsys.readouterr().out       # two is as planned, one is not kept
    assert long_warm.one(real.home, "full-A", "") == 0 and len(real.index()) == 2   # planned again from the files of now


@pytest.fixture
def footage(real, monkeypatch):
    """His cut is approved and is a real film. Scene two shows a clip of it in a card, scene three is the cut itself."""
    monkeypatch.setattr(long_warm, "approved", lambda home: True)
    cut, section = real.home / "raw/cut.mp4", real.home / "full-A/tools/sections/01-two.mjs"
    real.film = lambda colour: subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={colour}:s=128x72:r=30:d=12", "-c:v", "libx264",
                                               "-pix_fmt", "yuv420p", str(cut)], check=True)
    real.film("red")
    section.write_text(section.read_text("utf8").replace('<img src="assets/stills/two.png">', '<div>${clipTag("his", {crop: [0, 0, 128, 72], w: 128, h: 72, start: 3, end: 6})}</div>'), "utf8")
    real.cuts = []

    def cut_slice(home, project, s, base, win, place, K, cfg, tmp, log):
        real.cuts.append(s["id"])
        real.before_slice()
        tmp.write_bytes(b"film")
        return True, 90, "gpu", 0

    real.before_slice = lambda: None
    monkeypatch.setattr(render_slices, "make_slice", cut_slice)
    real.kept = lambda: len([p for p in (real.home / "slices/nv-1080").glob("*.mp4") if not p.name.startswith("_")])
    return real


def test_a_cut_that_changes_after_it_was_read_gives_no_clip_under_the_old_name(footage, monkeypatch):
    plan, clips = long_warm.plan, []
    make = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda cmd, *a, **k: (clips.append(cmd) if "--preview-files" in cmd else None, make(cmd, *a, **k))[1])
    monkeypatch.setattr(long_warm, "plan", lambda *args: (plan(*args), footage.film("blue"))[0])
    with pytest.raises(ValueError, match="cut changed before preparing clips"):
        long_warm.one(footage.home, "full-A", "")
    assert clips and len(footage.index()) < 2
    monkeypatch.setattr(long_warm, "plan", plan)                # the next time everything is read again
    assert long_warm.one(footage.home, "full-A", "") == 0 and len(footage.index()) == 2 and footage.kept() == 2


def test_a_cut_that_changes_while_it_is_read_stops_the_chapter(footage, monkeypatch):
    real_sha, reads = long_warm.sha, []

    def slow(path):
        value = real_sha(path)
        if Path(path).name == "cut.mp4":
            reads.append(path)
            if len(reads) == 1:
                footage.film("blue")
        return value
    monkeypatch.setattr(long_warm, "sha", slow)
    with pytest.raises(ValueError, match="changed while it was read"):
        long_warm.one(footage.home, "full-A", "")
    assert not footage.index() and not footage.cuts
    assert long_warm.one(footage.home, "full-A", "") == 0 and len(reads) == 2       # whole, once in each run


def test_a_slice_of_his_footage_is_not_kept_when_the_cut_was_replaced_meanwhile(footage):
    section = footage.home / "full-A/tools/sections/01-two.mjs"
    section.write_text('import { face, screenFull } from "../kit.mjs";\nface(3, "right", 0);\nscreenFull("two", 3, 6, {crop: [0, 0, 128, 72]});\n', "utf8")
    footage.before_slice = lambda: footage.film("blue") if footage.cuts[-1] == "two" else None
    assert long_warm.one(footage.home, "full-A", "") == 1 and "two" in footage.cuts and footage.kept() <= 1
    footage.before_slice = lambda: None
    assert long_warm.one(footage.home, "full-A", "") == 0 and footage.kept() >= 2
