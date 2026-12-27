"""note_drafts.py: corrections prepared while he watches. Real builder (node), real player notes, a tiny real review film. No browser, no AI, no GPU."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(HERE), str(ROOT / "tools"), str(ROOT / "tools/beat_review"), str(KIT)]
import edit_evidence as evidence
from edit_files import write_json
import long_warm
import note_drafts as nd
import review
import stills
import store
import writers

SECTION = '''import {{ scene }} from "../kit.mjs";
const pad = "{pad}";
const a = "<p>{name} one</p>";
//
//
//
const b = "<p>{name} two</p>";
scene("{name}-1", {t0}, {t1}, {{ html: a, tl: () => "", exit: false }});
scene("{name}-2", {t1}, {t2}, {{ html: b, tl: () => "", exit: false }});
'''


def film(home, rev, color):
    """The review as the player holds it: a real 12 s film, its record, its frame map."""
    part = home / f"{rev}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=30:d=12", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", str(part)], check=True)
    digest = hashlib.sha256(part.read_bytes()).hexdigest()
    folder = home / "beat/stitched" / f"review-{digest[:16]}"
    folder.mkdir(parents=True, exist_ok=True)
    os.replace(part, folder / "review.mp4")
    lock = "a" * 64
    write_json(folder / "beats.lock.json", {"fps": 30, "total_frames": 360, "beats": [{"beat_id": "all", "start_frame": 0, "end_frame": 360}]})
    write_json(folder / "stitch.json", {"file_sha256": digest, "composition_rev": rev, "lock_revision": lock, "file": str(folder / "review.mp4")})
    write_json(home / "beat/current.json", {"review": {"file_sha256": digest, "composition_rev": rev, "lock_revision": lock, "stitched": folder.name, "status": "UNVERIFIED"}})
    write_json(home / nd.MARKER, {"composition_rev": rev, "sources": evidence.long_sources(home)})


@pytest.fixture
def home(tmp_path, monkeypatch):
    if not all(shutil.which(x) for x in ("ffmpeg", "node", "git")):
        pytest.skip("requires local ffmpeg, node and git")
    monkeypatch.delenv(nd.SWITCH, raising=False)
    h = tmp_path / "work/film"; f = h / "full"
    shutil.copytree(KIT / "tools", f / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (f / "tools/sections").mkdir(exist_ok=True); (f / "compositions").mkdir()
    write_json(f / "tools/video.json", {"id": "film", "fps": 30, "end0": 12, "face": {"radius": 113}, "series": {"label": "part", "count": 2}})
    write_json(f / "tools/retime.json", [])
    words = [["Begin", 0.0, .3, 0], ["Second", 3.1, 3.4, 1], ["Third", 6.1, 6.4, 2], ["End", 11.0, 11.3, 3]]
    for path in (f / "assets/words.json", h / "raw/cut_words.json"):
        write_json(path, words)
    write_json(h / "raw/edl.json", {"fps": 30, "keeps": [[0, 360]]})
    write_json(h / "raw/cuts.json", [])
    for name in nd.TRACKS:
        (f / "assets" / name).write_bytes(b"his " + name.encode())
    for kind in ("media", "stills", "clips"):
        (f / "assets" / kind).mkdir()
    (f / "assets/media/unused.mp4").write_bytes(b"large and not shown here")
    for i, name in enumerate(("start", "finish")):
        t = i * 6
        (f / f"tools/sections/{i:02}-{name}.mjs").write_text(SECTION.format(name=name, t0=t, t1=t + 3, t2=t + 6, pad="x"), encoding="utf8")
    subprocess.run(["node", "tools/build.mjs"], cwd=f, check=True, capture_output=True)
    (h / "BUILD-BRIEF.md").write_text("brief")
    (h / "v2/editorial").mkdir(parents=True)
    film(h, "v1", "navy")
    monkeypatch.setattr(review, "words_of", lambda project: [("Begin", 0.0, .3, "w0")])
    monkeypatch.setattr(review, "start_still", lambda *a: None)
    monkeypatch.setattr(nd, "step_aside", lambda: None)              # the test program itself keeps its priority
    monkeypatch.setattr(nd, "RATE", 10 ** 12)
    return h


def say(home, text, second=1.0, **more):
    pic = evidence.latest(home)
    row = {"text": text, "scope": "frame", "frame": round(second * 30), "picture_sha": pic["file_sha256"], "request_id": uuid.uuid4().hex, **more}
    return review.add_note(home / "v2/editorial", row)["id"]


def take_back(home, note_id):
    review.drop_note(home / "v2/editorial", note_id)


def data(home):
    return evidence.object_at(home / "note-drafts/state.json")


def copy_of(home, section):
    return home / f"full-{data(home)['copies'][section]['name']}"


def seen_and_checked(slot, scenes=None):
    """Stand in for the browser: a preflight that passed and stills that were looked at."""
    page, _ = stills.clocks(slot)
    from chapter_scope import current_slices
    prints = stills.fingerprints(slot, page, current_slices(slot))
    stills.remember(slot, prints, list(scenes if scenes is not None else prints))
    time.sleep(.02)
    write_json(slot.parent / f"checks/preflight-{uuid.uuid4().hex[:6]}/preflight.json",
               {"project": str(slot), "scenes": [], "started_at": datetime.now(timezone.utc).isoformat(), "exit": 0, "checks": {"layout": {"exit": 0}}, "scene_times": {"fix": [], "look": []}})


def fix(home, note_id, old, new, section="00-start", hand_in=True):
    slot = copy_of(home, section)
    path = slot / "tools/sections" / f"{section}.mjs"
    text = path.read_text(encoding="utf8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf8", newline="\n")
    assert nd.build(slot, section).returncode == 0
    if hand_in:
        seen_and_checked(slot)
        nd.finish(home, note_id, "changed it")
    return slot


def proof(home):
    """Everything he could be watching or have decided: bytes, saved time and number of names of every file."""
    out = {}
    for top in ("full", "v2", "beat", "raw", "notes.jsonl", "dropped_notes.json"):
        for path in [home / top] if (home / top).is_file() else (home / top).rglob("*"):
            if path.is_file():
                s = path.stat()
                out[path.relative_to(home).as_posix()] = (hashlib.sha256(path.read_bytes()).hexdigest(), s.st_mtime_ns, s.st_nlink)
    return out


def recheck_passes(monkeypatch):
    real = nd.command
    calls = []

    def command(args, cwd, env=None, log=None):
        if any(str(a).endswith("preflight.py") for a in args):
            calls.append([str(a) for a in args])
            return subprocess.CompletedProcess(args, 0, "", "")
        return real(args, cwd, env, log)
    monkeypatch.setattr(nd, "command", command)
    return calls


# ---- a job ----
def test_a_note_becomes_a_complete_job_and_nothing_of_his_moves(home):
    note = say(home, "make the first line bigger & bolder", 1.0)
    before = proof(home)
    told = nd.poll(home)
    assert [t[:2] for t in told] == [("draft", note)]
    text = Path(told[0][2]).read_text(encoding="utf8")
    slot = copy_of(home, "00-start")
    assert "> make the first line bigger & bolder" in text and "`start-1`" in text and "start-2" not in text.split("## Do")[0]
    assert "He says: \"Begin\"" in text and "00-start.mjs" in text and "--sections=00" in text and f"--writer {slot.name[5:]}" in text
    assert "The note can be read two ways" in text and "render" in text
    pictures = sorted(p.name for p in (home / "note-drafts" / data(home)["notes"][note]["job"] / "before").iterdir())
    assert pictures == ["his-pause.jpg", "start-1-25.jpg", "start-1-60.jpg", "start-1-95.jpg"]
    # only what the section shows, and never a second name for a file of his
    assert not (slot / "assets/media/unused.mp4").exists()
    for track in nd.TRACKS:
        assert (slot / "assets" / track).read_bytes() == (home / "full/assets" / track).read_bytes()
        assert not (slot / "assets" / track).samefile(home / "full/assets" / track)
    fix(home, note, "start one", "start ONE")
    assert data(home)["notes"][note]["state"] == "drafted" and data(home)["notes"][note]["changed"] == ["start-1"]
    assert nd.poll(home) == []
    assert proof(home) == before


def test_a_note_just_after_a_cut_names_the_scene_before(home):
    note = say(home, "this chart goes too fast", 3.5)
    text = Path(nd.poll(home)[0][2]).read_text(encoding="utf8")
    assert "`start-2` (on screen when he paused)" in text and "`start-1` (ended just before he paused" in text
    assert data(home)["notes"][note]["scenes"] == ["start-2", "start-1"]


def test_off_switch_and_a_project_without_a_review(home, monkeypatch, capsys):
    say(home, "make it bigger please now")
    monkeypatch.setenv(nd.SWITCH, "0")
    assert nd.main(["wait", str(home), "--timeout", "0"]) == 3 and "off" in capsys.readouterr().out
    assert not (home / "note-drafts").exists()
    monkeypatch.delenv(nd.SWITCH)
    (home / nd.MARKER).unlink()
    assert nd.main(["wait", str(home), "--timeout", "0"]) == 3
    assert not (home / "note-drafts").exists()


def test_unclear_whole_video_and_changed_sources_get_no_draft(home):
    vague, whole = say(home, "fix this"), say(home, "the whole thing feels slow", scope="video", frame=None)
    told = nd.poll(home)
    rows = data(home)["notes"]
    assert [t[:2] for t in told] == [("question", vague)] and rows[vague]["question"].endswith("?") and rows[whole]["state"] == "left"
    path = home / "full/tools/sections/01-finish.mjs"
    path.write_text(path.read_text(encoding="utf8").replace('pad = "x"', 'pad = "y"'), encoding="utf8")
    late = say(home, "make the title bigger", 7)
    assert nd.poll(home)[0][0] == "left" and "no longer the ones" in data(home)["notes"][late]["why"]
    assert not list(home.glob("full-note*"))


def test_the_agent_asks_or_leaves(home, capsys):
    a, b = say(home, "make the circle match the other one"), say(home, "cut this sentence out", 7)
    nd.poll(home)
    assert nd.main(["question", str(home), a, "which circle"]) == 3
    assert nd.main(["question", str(home), a, "Which circle: the left or the right one?"]) == 0
    assert nd.main(["leave", str(home), b, "it changes the cut"]) == 0
    capsys.readouterr()
    report = nd.collect(home, "go, I left some notes")
    assert report["ask_him"][0]["question"].startswith("Which circle") and report["do_now"][0]["why"] == "it changes the cut" and not report["used"]


# ---- he changes his mind ----
def test_deleted_while_drafting_and_after(home):
    a, b = say(home, "make the first line bigger"), say(home, "make the ending line bigger", 7)
    nd.poll(home)
    fix(home, b, "finish one", "finish ONE", "01-finish")
    take_back(home, a); take_back(home, b)
    with pytest.raises(nd.Stop, match="took the note back"):
        nd.finish(home, a, "x")
    with pytest.raises(nd.Stop, match="took the note back"):
        nd.run(home, a, ["node", "tools/build.mjs"])
    assert nd.poll(home) == [("stop", a, "He took the note back.")]
    before = evidence.long_sources(home)
    report = nd.collect(home, "ok go")
    assert not report["used"] and {t["note"] for t in report["thrown_away"]} == {a, b} and evidence.long_sources(home) == before


def test_changed_words_mean_a_new_job(home):
    note = say(home, "make the first line bigger")
    nd.poll(home)
    fix(home, note, "start one", "start ONE")
    rows = [json.loads(x) for x in (home / "notes.jsonl").read_text(encoding="utf8").splitlines()]
    rows[0]["text"] = "make the first line smaller"
    (home / "notes.jsonl").write_text(json.dumps(rows[0]) + "\n", encoding="utf8")
    told = nd.poll(home)
    row = data(home)["notes"][note]
    assert told[0][:2] == ("draft", note) and row["state"] == "drafting" and row["job"].endswith("-2")
    assert "> make the first line smaller" in Path(told[0][2]).read_text(encoding="utf8")
    assert "start one" in (copy_of(home, "00-start") / "tools/sections/00-start.mjs").read_text(encoding="utf8")     # the old draft is out of the copy
    assert data(home)["thrown"][0]["why"] == "he changed the note"


def test_his_way_of_changing_a_note_is_drop_and_write_again(home, monkeypatch):
    calls = recheck_passes(monkeypatch)
    a = say(home, "make the first line bigger"); nd.poll(home); fix(home, a, "start one", "start ONE")
    take_back(home, a); b = say(home, "make the second line bigger", 4)
    assert nd.poll(home)[0][:2] == ("draft", b)
    fix(home, b, "start two", "start TWO")
    report = nd.collect(home, "go")
    text = (home / "full/tools/sections/00-start.mjs").read_text(encoding="utf8")
    assert [r["note"] for r in report["used"]] == [b] and "start TWO" in text and "start one" in text and not calls


def test_a_new_picture_throws_every_draft_away(home):
    a = say(home, "make the first line bigger"); nd.poll(home); fix(home, a, "start one", "start ONE")
    film(home, "v2", "maroon")
    assert nd.poll(home) == []
    now = data(home)
    assert now["round"] == 2 and not now["notes"] and evidence.object_at(home / "note-drafts/round-1.json")["thrown"][0]["note"] == a
    nd.clean(home)
    assert not list(home.glob("full-note*"))


# ---- two notes in one section ----
def test_two_notes_in_one_section_one_after_the_other_and_one_taken_back(home, monkeypatch):
    a, b = say(home, "make the first line bigger"), say(home, "make the second line bigger", 4.9)
    told = nd.poll(home)
    assert [t[1] for t in told] == [a] and data(home)["notes"][b]["state"] == "waiting"
    fix(home, a, "start one", "start ONE")
    told = nd.poll(home)
    assert [t[1] for t in told] == [b] and "already holds the finished drafts for 1 other" in Path(told[0][2]).read_text(encoding="utf8")
    fix(home, b, "start two", "start TWO")
    take_back(home, a)
    calls = recheck_passes(monkeypatch)
    report = nd.collect(home, "go")
    text = (home / "full/tools/sections/00-start.mjs").read_text(encoding="utf8")
    assert [r["note"] for r in report["used"]] == [b] and "start TWO" in text and "start one" in text and len(calls) == 1      # what is left is checked again


def test_a_draft_on_top_of_a_note_that_is_gone_is_not_guessed(home, monkeypatch):
    a, b = say(home, "make the first line bigger"), say(home, "now make it a question", 1.4)
    nd.poll(home); fix(home, a, "start one", "start ONE")
    nd.poll(home); fix(home, b, "start ONE", "start ONE?")
    take_back(home, a)
    recheck_passes(monkeypatch)
    before = evidence.long_sources(home)
    report = nd.collect(home, "go")
    assert not report["used"] and "built on a draft" in [t for t in report["thrown_away"] if t["note"] == b][0]["why"]
    assert [r["note"] for r in report["do_now"]] == [b] and evidence.long_sources(home) == before


# ---- handing in ----
def test_done_needs_a_build_a_check_and_a_look(home):
    note = say(home, "make the first line bigger")
    nd.poll(home)
    slot = copy_of(home, "00-start")
    with pytest.raises(nd.Stop, match="no scene is different"):
        nd.finish(home, note, "x")
    fix(home, note, "start one", "start ONE", hand_in=False)
    with pytest.raises(nd.Stop, match="check of the whole section is missing"):
        nd.finish(home, note, "x")
    seen_and_checked(slot, ["start-2"])
    with pytest.raises(nd.Stop, match="nobody has looked at start-1"):
        nd.finish(home, note, "x")
    seen_and_checked(slot)
    report = max((slot.parent / "checks").glob("*/preflight.json"), key=os.path.getmtime)
    bad = evidence.object_at(report); bad["scene_times"]["fix"] = ["start-1: his face covers the line"]
    write_json(report, bad)
    with pytest.raises(nd.Stop, match="his face covers"):
        nd.finish(home, note, "x")
    bad["scene_times"]["fix"] = []; write_json(report, bad)
    path = slot / "tools/sections/00-start.mjs"
    path.write_text(path.read_text(encoding="utf8") + "\n", encoding="utf8")             # one more edit after the build
    with pytest.raises(ValueError):
        nd.finish(home, note, "x")
    assert data(home)["notes"][note]["state"] == "drafting"


def test_a_change_only_in_footage_or_in_the_camera_window_still_counts(home):
    """A note about how the footage is cropped: the page stays the same, only the crop changes."""
    slice_ = {"id": "x", "start": 0, "end": 2, "key": "k1", "pg": {"place": "off", "pkey": "p1"}, "ff": {"src": "screen", "crop": [0, 0, 3840, 2160]}}
    clip = {"id": "x-v", "file": "assets/clips/x-v.mp4", "crop": [0, 0, 3840, 2160], "footage": "x"}
    project = home / "facts"; (project / "compositions").mkdir(parents=True)
    (project / "compositions/x.html").write_text('<video src="assets/clips/x-v.mp4">'); (project / "index.html").write_text('  tl.set("#facewin", {x: 1}, 1.0);\n')
    facts = lambda row=slice_, clip=clip, **k: nd.scene_facts(project, [row], [clip], **k)["x"]
    assert facts() == facts({**slice_, "key": "k2", "pg": {"place": "off", "pkey": "p2"}}, {**clip, "file": "writer-clips/x-v.mp4"})
    assert facts() != facts({**slice_, "ff": {"src": "screen", "crop": [9, 9, 100, 100]}}) and facts() != facts(clip={**clip, "crop": [9, 9, 100, 100]})
    assert facts() != facts({**slice_, "pg": {"place": "corner", "pkey": "p1"}})
    before = facts(moves=True); (project / "index.html").write_text('  tl.set("#facewin", {x: 2}, 1.0);\n')
    assert facts(moves=True) != before


def test_only_the_section_may_change_and_a_later_shared_change_is_checked_again(home, monkeypatch):
    for project in (home / "full",):
        (project / "tools/local.mjs").write_text("export const X = 1;\n", encoding="utf8", newline="\n")
        assert subprocess.run(["node", "tools/build.mjs"], cwd=project, capture_output=True).returncode == 0
    write_json(home / nd.MARKER, {"composition_rev": "v1", "sources": evidence.long_sources(home)})
    note = say(home, "make the first line bigger"); nd.poll(home)
    local = copy_of(home, "00-start") / "tools/local.mjs"
    local.write_text("export const X = 2;\n", encoding="utf8", newline="\n")
    fix(home, note, "start one", "start ONE", hand_in=False); seen_and_checked(local.parents[1])
    with pytest.raises(nd.Stop, match="belongs to the whole video"):
        nd.finish(home, note, "x")
    local.write_text("export const X = 1;\n", encoding="utf8", newline="\n")
    assert nd.build(local.parents[1], "00-start").returncode == 0
    seen_and_checked(local.parents[1]); nd.finish(home, note, "x")
    (home / "full/tools/local.mjs").write_text("export const X = 3;\n", encoding="utf8", newline="\n")           # the lead's own work after his go-ahead
    calls = recheck_passes(monkeypatch)
    assert [r["note"] for r in nd.collect(home, "go")["used"]] == [note] and len(calls) == 1 and "X = 3" in local.read_text(encoding="utf8")


def test_a_draft_cannot_render_load_or_touch_the_real_project(home):
    note = say(home, "make the first line bigger"); nd.poll(home)
    for tool in ("render_slices.py", "to_player.py", "writers.py", "after_cut.py", "storyboard.py", "long_warm.py", "server.py"):
        with pytest.raises(nd.Stop, match="not for a draft"):
            nd.run(home, note, ["python", "-B", f"templates/charcoal/build_kit/{tool}", str(home)])
    with pytest.raises(nd.Stop, match="name a file"):
        nd.bring_asset(home, note, "../../raw/cut.mp4")
    assert nd.bring_asset(home, note, "media/unused.mp4").read_bytes() == b"large and not shown here"


def test_programs_run_quietly_until_he_has_finished(home, monkeypatch):
    note = say(home, "make the first line bigger"); nd.poll(home)
    seen, quiet = [], []
    monkeypatch.setattr(nd.subprocess, "run", lambda args, cwd=None, env=None, **k: seen.append(env) or subprocess.CompletedProcess(args, 0, b"", b""))
    monkeypatch.setattr(nd, "step_aside", lambda: quiet.append(1))
    nd.run(home, note, ["node", "tools/build.mjs"])
    assert quiet == [1] and seen[-1]["CLAUDE_EDIT_STILLS_GPU"] == "software" and seen[-1]["PRODUCER_BROWSER_GPU_MODE"] == "software"
    with nd.state(home) as d:
        d["submitted"] = {"at": "now", "words": "go", "notes": {}}
    nd.run(home, note, ["node", "tools/build.mjs"])
    assert quiet == [1] and seen[-1] is None


# ---- collect ----
def test_collect_needs_his_words_and_writes_no_approval(home, capsys):
    note = say(home, "make the first line bigger"); nd.poll(home); fix(home, note, "start one", "start ONE")
    assert nd.main(["collect", str(home)]) == 3 and "go-ahead" in capsys.readouterr().out
    beat = {k: v for k, v in proof(home).items() if not k.startswith("full/")}
    assert nd.main(["collect", str(home), "--go", "ok go, I left some notes"]) == 0
    out = capsys.readouterr().out
    assert "Brought in:" in out and "Nothing was rendered, shown or approved" in out and "--scenes start-1" in out
    assert "start ONE" in (home / "full/tools/sections/00-start.mjs").read_text(encoding="utf8")
    assert {k: v for k, v in proof(home).items() if not k.startswith("full/")} == beat
    assert data(home)["submitted"]["words"] == "ok go, I left some notes"
    again = nd.collect(home, "go")
    assert [r["note"] for r in again["used"]] == [note]                                     # a second call changes nothing


def test_a_note_after_his_go_ahead_waits_and_a_late_drop_still_counts(home):
    a, b = say(home, "make the first line bigger"), say(home, "make the ending line bigger", 7)
    nd.poll(home); fix(home, a, "start one", "start ONE")                                   # b's agent is still at work
    first = nd.collect(home, "go")
    assert [r["note"] for r in first["used"]] == [a] and [r["note"] for r in first["still_working"]] == [b]
    late = say(home, "one more thing about the ending", 10)
    assert nd.poll(home) == []
    fix(home, b, "finish one", "finish ONE", "01-finish")
    take_back(home, b)
    second = nd.collect(home, "go")
    assert [r["note"] for r in second["used"]] == [a] and second["next_round"] == [late]
    assert "finish one" in (home / "full/tools/sections/01-finish.mjs").read_text(encoding="utf8")


def test_nothing_goes_into_an_approved_picture_or_over_a_newer_section(home):
    note = say(home, "make the first line bigger"); nd.poll(home); fix(home, note, "start one", "start ONE")
    path = home / "full/tools/sections/00-start.mjs"
    own = path.read_text(encoding="utf8").replace('pad = "x"', 'pad = "by hand"')
    path.write_text(own, encoding="utf8")
    report = nd.collect(home, "go")
    assert not report["used"] and "changed in full/" in report["do_now"][0]["why"] and path.read_text(encoding="utf8") == own
    write_json(home / "beat/approvals/active.json", {"file_sha256": evidence.latest(home)["file_sha256"]})
    with pytest.raises(nd.Stop, match="approved this version"):
        nd.collect(home, "go")


# ---- the player and the other tools ----
def test_watching_never_costs_him_a_saved_note(home):
    """The player replaces notes.jsonl. An open file would block that, so the watcher reads only after a change that has settled."""
    failed, stop = [], threading.Event()

    def watch():
        while not stop.is_set():
            try:
                nd.wait(home, .2, every=.01, settle=.05)
            except nd.Stop:
                pass
            except Exception as error:
                failed.append(error)
    watcher = threading.Thread(target=watch); watcher.start()
    try:
        ids = [say(home, "the whole thing feels slow", scope="video", frame=None) for _ in range(40)]
    finally:
        stop.set(); watcher.join()
    nd.poll(home)
    assert not failed and [json.loads(x)["id"] for x in (home / "notes.jsonl").read_text(encoding="utf8").splitlines()] == ids == list(data(home)["notes"])


def test_a_finished_draft_wakes_the_watcher_for_the_next_note_of_its_section(home):
    a, b = say(home, "make the first line bigger"), say(home, "make the second line bigger", 4.9)
    assert [t[1] for t in nd.wait(home, 5)] == [a]
    threading.Timer(.6, lambda: fix(home, a, "start one", "start ONE")).start()
    assert [t[1] for t in nd.wait(home, 20, every=.05, settle=.05)] == [b]


def test_a_half_written_notes_file_changes_nothing(home):
    note = say(home, "make the first line bigger"); nd.poll(home)
    before = data(home)
    (home / "notes.jsonl").write_text('{"id": "x", "te', encoding="utf8")
    with pytest.raises(json.JSONDecodeError):
        nd.poll(home)
    assert data(home) == before and note in before["notes"]


def test_background_drawing_leaves_note_copies_alone(home):
    say(home, "make the first line bigger"); nd.poll(home)
    writers.prepare(home, ["A=01-finish"])
    assert len(list(home.glob("full-note*"))) == 1
    assert long_warm.targets(home, []) == ["full-A"]


# ---- found by the second reader ----
def test_a_note_saved_just_before_his_go_ahead_does_not_hold_back_a_finished_one(home):
    """Same section, not seen by `wait` yet. Collect must not begin a job for it: no agent would hear of it, and the section would wait for ever."""
    a = say(home, "make the first line bigger"); nd.poll(home); fix(home, a, "start one", "start ONE")
    b, c = say(home, "make the second line bigger", 4.9), say(home, "make the ending line bigger", 7)
    report = nd.collect(home, "go")
    assert [r["note"] for r in report["used"]] == [a] and [r["note"] for r in report["do_now"]] == [b, c] and not report["still_working"]
    assert len(list(home.glob("full-note*"))) == 1


def test_his_go_ahead_stays_fixed_when_a_render_is_in_the_way(home, monkeypatch):
    import gpu_lock
    a = say(home, "make the first line bigger"); nd.poll(home); fix(home, a, "start one", "start ONE")
    monkeypatch.setattr(gpu_lock, "owner", lambda: {"who": f"render {home.name}"})
    with pytest.raises(nd.Stop, match="render of this video"):
        nd.collect(home, "go")
    late = say(home, "one more thing about the ending", 10)
    monkeypatch.setattr(gpu_lock, "owner", lambda: None)
    report = nd.collect(home, "go")
    assert [r["note"] for r in report["used"]] == [a] and report["next_round"] == [late]


def test_a_collect_that_breaks_says_so_and_can_go_on(home, monkeypatch, capsys):
    a, b = say(home, "make the first line bigger"), say(home, "make the ending line bigger", 7)
    nd.poll(home); fix(home, a, "start one", "start ONE"); fix(home, b, "finish one", "finish ONE", "01-finish")
    real, count = nd.write_json, []

    def busy(path, data):
        if Path(path).name == "state.json" and (count.append(1) or len(count) > 1):           # his go-ahead is saved, the end is not
            raise PermissionError("busy")
        real(path, data)
    monkeypatch.setattr(nd, "write_json", busy)
    assert nd.main(["collect", str(home), "--go", "go"]) == 2
    said = capsys.readouterr().err
    assert "start ONE" in (home / "full/tools/sections/00-start.mjs").read_text(encoding="utf8")
    assert "may already be in full/" in said and "Nothing of his was changed" not in said
    monkeypatch.setattr(nd, "write_json", real)
    assert {r["note"] for r in nd.collect(home, "go")["used"]} == {a, b}


def test_a_note_without_a_scene_cannot_go_back_in_line(home, capsys):
    vague, note = say(home, "hmm weird"), say(home, "make the ending line bigger", 7)
    nd.poll(home)
    assert nd.main(["release", str(home), vague]) == 3 and "no scene" in capsys.readouterr().out
    assert nd.poll(home) == [] and data(home)["notes"][note]["state"] == "drafting"           # the watcher lives on


def test_a_note_carried_from_an_earlier_version_is_not_placed_by_guess(home, monkeypatch):
    note = say(home, "make the first line bigger")
    film(home, "v2", "maroon")
    real = nd.note_ledger
    monkeypatch.setattr(nd, "note_ledger", lambda *a: {**real(*a), "held": {note: "later"}})
    assert nd.poll(home) == [] and "earlier version" in data(home)["notes"][note]["why"] and not list(home.glob("full-note*"))


def test_the_guard_reads_the_whole_command(home):
    note = say(home, "make the first line bigger"); nd.poll(home)
    for args in (["python", "-B", "-X", "utf8", "-u", "templates/charcoal/build_kit/to_player.py", "x"], ["bash", "-c", "python -B tools/render_slices.py x"]):
        with pytest.raises(nd.Stop, match="not for a draft"):
            nd.run(home, note, args)


def test_a_full_disk_means_no_copy_and_a_failed_one_is_removed(home, monkeypatch):
    note = say(home, "make the first line bigger")
    monkeypatch.setattr(nd, "KEEP_FREE", 10 ** 18)
    assert nd.poll(home)[0][:2] == ("left", note) and "disk space" in data(home)["notes"][note]["why"] and not list(home.glob("full-note*"))
    monkeypatch.setattr(nd, "KEEP_FREE", 0)
    monkeypatch.setattr(nd, "build", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "no room"))
    late = say(home, "make the ending line bigger", 7)
    assert nd.poll(home)[0][:2] == ("left", late) and not list(home.glob("full-note*"))


def test_any_sign_in_his_words_can_be_printed(home):
    """A plain Windows pipe is not UTF-8. The job was already recorded as handed out when printing it failed."""
    vague, note = say(home, "hmm \U0001f642"), say(home, "make the arrow \u2192 bigger \U0001f642", 7)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    tool = lambda *args: subprocess.run([sys.executable, "-B", str(ROOT / "tools/note_drafts.py"), *args], capture_output=True, env=env)
    run = tool("wait", str(home), "--timeout", "5")
    out = run.stdout.decode("utf8")
    assert run.returncode == 0 and f"DRAFT {note}" in out and f"LATER {vague}" in out and "\U0001f642" in out
    assert "\u2192" in tool("jobs", str(home)).stdout.decode("utf8")


# ---- an agent that was told to stop may save once more ----
def section_text(project, section="00-start"):
    return (project / "tools/sections" / f"{section}.mjs").read_text(encoding="utf8")


def test_a_note_taken_back_holds_its_section_until_its_agent_has_ended(home, monkeypatch, capsys):
    calls = recheck_passes(monkeypatch)
    a = say(home, "make the first line bigger"); nd.poll(home)
    fix(home, a, "start one", "start WITHDRAWN", hand_in=False)
    take_back(home, a); b, c = say(home, "make the second line bigger", 4.9), say(home, "make the ending line bigger", 7)
    assert nd.main(["wait", str(home), "--timeout", "5"]) == 0
    out = capsys.readouterr().out
    word = f"python -B tools/note_drafts.py stopped {home.as_posix()} {a}"
    assert f"STOP {a}: He took the note back. Tell its agent to stop. When it has ended: {word}" in out
    assert f"DRAFT {c}" in out and f"DRAFT {b}" not in out and data(home)["notes"][b]["state"] == "waiting"      # another section goes on
    assert nd.poll(home) == [] and list(data(home)["held"]) == [a]
    assert nd.main(["jobs", str(home)]) == 0 and word in capsys.readouterr().out
    assert nd.main(["wait", str(home), "--timeout", "0"]) == 1 and "STILL HELD 00-start" in capsys.readouterr().out
    # the late save, the whole old file with its edit, built too
    fix(home, "", "start WITHDRAWN", "start WITHDRAWN TWICE", hand_in=False)
    threading.Timer(.6, lambda: nd.stopped(home, a)).start()
    assert [t[:2] for t in nd.wait(home, 20, every=.05, settle=.05)] == [("draft", b)]                          # the confirmation wakes `wait`
    assert "start one" in section_text(copy_of(home, "00-start")) and data(home)["thrown"][0]["ended"]
    fix(home, b, "start two", "start TWO")
    nd.set_aside(home, c, "left", why="later")
    report = nd.collect(home, "go")
    text = section_text(home / "full")
    assert [r["note"] for r in report["used"]] == [b] and "WITHDRAWN" not in text and "start one" in text and "start TWO" in text
    assert not report["held"] and not calls
    with pytest.raises(nd.Stop, match="nothing waits"):
        nd.stopped(home, a)


def test_changed_words_hold_the_section_too_and_the_old_agent_gets_nowhere(home):
    note = say(home, "make the first line bigger"); nd.poll(home)
    row = json.loads((home / "notes.jsonl").read_text(encoding="utf8"))
    (home / "notes.jsonl").write_text(json.dumps({**row, "text": "make the first line smaller"}) + "\n", encoding="utf8")
    assert nd.poll(home) == [("stop", note, "He changed the note.")] and data(home)["notes"][note]["state"] == "waiting"
    for act in (lambda: nd.run(home, note, ["node", "tools/build.mjs"]), lambda: nd.finish(home, note, "x"), lambda: nd.set_aside(home, note, "left", why="x")):
        with pytest.raises(nd.Stop, match="he changed the note"):       # the same id now stands for another job
            act()
    nd.stopped(home, note)
    told = nd.poll(home)
    assert told[0][:2] == ("draft", note) and "> make the first line smaller" in Path(told[0][2]).read_text(encoding="utf8")


def test_every_held_note_of_a_section_is_confirmed_by_itself(home, capsys):
    a = say(home, "make the first line bigger"); nd.poll(home)
    take_back(home, a); b = say(home, "make the second line bigger", 4.9); nd.poll(home)
    with nd.state(home) as d:                                           # two agents in one section, as a state of the earlier version can hold them
        d["notes"][b].update(state="drafting", started=nd.now())
    take_back(home, b); c = say(home, "make it blue instead", 4.9)
    assert nd.poll(home) == [("stop", b, "He took the note back.")] and set(data(home)["held"]) == {a, b}
    assert nd.main(["stopped", str(home), a]) == 0
    out = capsys.readouterr().out
    assert "still held" in out and out.strip().endswith(b) and nd.poll(home) == []
    assert nd.main(["stopped", str(home), b]) == 0 and "free again" in capsys.readouterr().out
    assert [t[:2] for t in nd.poll(home)] == [("draft", c)]


def test_a_job_put_back_waits_for_its_old_agent(home, capsys):
    note = say(home, "make the first line bigger"); nd.poll(home)
    fix(home, note, "start one", "start OLD", hand_in=False)
    assert nd.main(["release", str(home), note]) == 0
    assert f"stopped {home.as_posix()} {note}" in capsys.readouterr().out
    assert nd.poll(home) == []
    with pytest.raises(nd.Stop, match="put back"):
        nd.finish(home, note, "x")
    nd.stopped(home, note)
    assert [t[:2] for t in nd.poll(home)] == [("draft", note)] and "start one" in section_text(copy_of(home, "00-start"))
    # one that nobody is working on is simply back in line
    nd.set_aside(home, note, "left", why="x"); nd.set_aside(home, note, "waiting", started=None)
    assert not data(home)["held"] and [t[:2] for t in nd.poll(home)] == [("draft", note)]


def test_collect_leaves_a_held_section_alone_and_says_what_to_do(home, monkeypatch, capsys):
    calls = recheck_passes(monkeypatch)
    a = say(home, "make the first line bigger"); nd.poll(home); fix(home, a, "start one", "start ONE")
    b, c = say(home, "make the second line bigger", 4.9), say(home, "make the ending line bigger", 7)
    nd.poll(home); fix(home, c, "finish one", "finish ONE", "01-finish")
    fix(home, "", "start two", "start WITHDRAWN", hand_in=False)
    take_back(home, b)
    for _ in range(2):                                                  # the same answer every time
        assert nd.main(["collect", str(home), "--go", "go"]) == 0
        out = capsys.readouterr().out
        report = evidence.object_at(home / "note-drafts/report.json")
        assert [r["note"] for r in report["used"]] == [c] and [r["note"] for r in report["waits_for_it"]] == [a] and report["held"][0]["drafts"] == [a]
        assert f"stopped {home.as_posix()} {b}" in out and f"run collect again for {a}" in out and "by hand" in out
        assert "start one" in section_text(home / "full")
    assert nd.clean(home) == [] and copy_of(home, "00-start").is_dir()  # its agent may still write there
    assert nd.main(["stopped", str(home), b]) == 0 and "Run collect again" in capsys.readouterr().out
    report = nd.collect(home, "go")
    text = section_text(home / "full")
    assert {r["note"] for r in report["used"]} == {a, c} and "start ONE" in text and "WITHDRAWN" not in text and len(calls) == 1
    assert "Tell its agent to stop" not in (nd.tell(home, report) or capsys.readouterr().out)
    assert nd.clean(home) and not list(home.glob("full-note*"))


def test_nothing_the_stopped_agent_wrote_stays_in_the_copy(home, monkeypatch):
    """Not only the section: a picture of the video, a picture of a finished draft, a shared tool."""
    recheck_passes(monkeypatch)
    f = home / "full"
    (f / "assets/stills/his.webp").write_bytes(b"of the video"); (f / "tools/local.mjs").write_text("export const X = 1;\n", encoding="utf8")
    path = f / "tools/sections/00-start.mjs"
    path.write_text(path.read_text(encoding="utf8").replace("<p>start two</p>", "<img src='assets/stills/his.webp'><p>start two</p>"), encoding="utf8", newline="\n")
    assert subprocess.run(["node", "tools/build.mjs"], cwd=f, capture_output=True).returncode == 0
    write_json(home / nd.MARKER, {"composition_rev": "v1", "sources": evidence.long_sources(home)})
    a, b = say(home, "show the first line as a picture"), say(home, "make the second line bigger", 4.9)
    nd.poll(home); slot = copy_of(home, "00-start")
    (slot / "assets/stills/new.webp").write_bytes(b"of draft a")
    fix(home, a, "<p>start one</p>", "<img src='assets/stills/new.webp'>")
    assert [t[1] for t in nd.poll(home)] == [b]
    spoil = lambda: [(slot / rel).write_bytes(b"export const X = 'withdrawn';") for rel in ("assets/stills/new.webp", "assets/stills/his.webp", "tools/local.mjs", "tools/cuecheck.mjs")]
    clean = lambda: ((slot / "assets/stills/new.webp").read_bytes() == b"of draft a" and (slot / "assets/stills/his.webp").read_bytes() == b"of the video"
                     and all((slot / "tools" / n).read_bytes() == (f / "tools" / n).read_bytes() for n in ("local.mjs", "cuecheck.mjs")))
    spoil(); take_back(home, b); c = say(home, "make the second line blue", 4.9)
    nd.poll(home); spoil(); nd.stopped(home, b)
    assert [t[1] for t in nd.poll(home)] == [c] and clean()             # the next job starts clean
    spoil(); take_back(home, c); nd.poll(home); nd.stopped(home, c)
    report = nd.collect(home, "go")                                     # and so does collect, without another job
    assert [r["note"] for r in report["used"]] == [a] and clean() and (f / "assets/stills/new.webp").read_bytes() == b"of draft a"


def test_a_file_changed_in_full_is_not_taken_for_the_agents_work(home):
    say(home, "make the first line bigger"); nd.poll(home); slot = copy_of(home, "00-start")
    before = (slot / "tools/kit.mjs").read_bytes()
    kit = home / "full/tools/kit.mjs"; kit.write_bytes(kit.read_bytes() + b"// the lead\n")
    nd.put_back(home, data(home), "00-start", [])
    assert (slot / "tools/kit.mjs").read_bytes() == before and "tools/kit.mjs" in nd.shared_changes(home, slot)


def test_a_new_version_needs_no_hold(home):
    a = say(home, "make the first line bigger"); nd.poll(home); old = copy_of(home, "00-start")
    film(home, "v2", "maroon")
    b = say(home, "make the first line smaller")
    assert [t[:2] for t in nd.poll(home)] == [("stop", a), ("draft", b)] and not data(home)["held"] and copy_of(home, "00-start") != old
    path = old / "tools/sections/00-start.mjs"; path.write_text(path.read_text(encoding="utf8").replace("start one", "start LATE"), encoding="utf8")
    assert "start one" in section_text(copy_of(home, "00-start"))


def test_a_state_of_the_earlier_version_still_works(home, monkeypatch):
    calls = recheck_passes(monkeypatch)
    a, b = say(home, "show the first line as a picture"), say(home, "make the second line bigger", 4.9); nd.poll(home); slot = copy_of(home, "00-start")
    (slot / "assets/stills/new.webp").write_bytes(b"of draft a")
    fix(home, a, "<p>start one</p>", "<img src='assets/stills/new.webp'>"); nd.poll(home)
    with nd.state(home) as d:
        del d["held"], d["copies"]["00-start"]["files"], d["notes"][a]["assets"]
    take_back(home, b)
    assert nd.poll(home) == [("stop", b, "He took the note back.")]
    nd.stopped(home, b)
    assert [r["note"] for r in nd.collect(home, "go")["used"]] == [a] and (home / "full/assets/stills/new.webp").read_bytes() == b"of draft a"


# ---- he acts while collect is at work ----
def during_the_check(monkeypatch, act, code=0):
    real = nd.command

    def command(args, cwd, env=None, log=None):
        if any(str(a).endswith("preflight.py") for a in args):
            act()
            return subprocess.CompletedProcess(args, code, "", "")
        return real(args, cwd, env, log)
    monkeypatch.setattr(nd, "command", command)


def three_drafts(home):
    """a and b in one section, c in the other. a is taken back after all are finished, so b needs a check of its own."""
    a, b, c = say(home, "make the first line bigger"), say(home, "make the second line bigger", 4.9), say(home, "make the ending line bigger", 7)
    nd.poll(home); fix(home, a, "start one", "start ONE"); fix(home, c, "finish one", "finish ONE", "01-finish")
    nd.poll(home); fix(home, b, "start two", "start TWO")
    take_back(home, a)
    return b, c


def test_a_note_taken_back_while_collect_checks_does_not_go_in(home, monkeypatch):
    b, c = three_drafts(home)
    during_the_check(monkeypatch, lambda: take_back(home, b))
    report = nd.collect(home, "go")
    assert [r["note"] for r in report["used"]] == [c] and b in [t["note"] for t in report["thrown_away"]]
    assert "start two" in section_text(home / "full") and "finish ONE" in section_text(home / "full", "01-finish")


def test_a_note_taken_back_between_the_two_reads_does_not_go_in(home, monkeypatch):
    a = say(home, "make the first line bigger"); nd.poll(home); fix(home, a, "start one", "start ONE")
    real, went = nd.state, []

    def state(home_, pic=None):
        went.append(1)
        if len(went) == 3:                                              # poll, the frozen list, then the block that brings in
            take_back(home, a)
        return real(home_, pic)
    monkeypatch.setattr(nd, "state", state)
    report = nd.collect(home, "go")
    assert not report["used"] and report["thrown_away"][0]["note"] == a and "start one" in section_text(home / "full")


def test_the_other_draft_of_the_section_waits_for_the_next_collect(home, monkeypatch):
    a, b = say(home, "make the first line bigger"), say(home, "make the second line bigger", 4.9)
    nd.poll(home); fix(home, a, "start one", "start ONE"); nd.poll(home); fix(home, b, "start two", "start TWO")
    slot = copy_of(home, "00-start"); (slot / "tools/sections/00-start.mjs").write_text("// spoiled", encoding="utf8")      # so that it is checked
    during_the_check(monkeypatch, lambda: take_back(home, a) if a not in store_dropped(home) else None)
    report = nd.collect(home, "go")
    assert not report["used"] and [r["note"] for r in report["waits_for_it"]] == [b] and "run collect again" in report["waits_for_it"][0]["why"]
    assert "start two" in section_text(home / "full")
    assert [r["note"] for r in nd.collect(home, "go")["used"]] == [b]
    text = section_text(home / "full")
    assert "start TWO" in text and "start one" in text


def store_dropped(home):
    return [r["id"] for r in evidence.read(home / "dropped_notes.json", [])]


def approve(home):
    write_json(home / "beat/approvals/active.json", {"file_sha256": evidence.latest(home)["file_sha256"]})


def test_his_approval_while_collect_checks_stops_it(home, monkeypatch):
    three_drafts(home)
    during_the_check(monkeypatch, lambda: approve(home))
    before = evidence.long_sources(home)
    with pytest.raises(nd.Stop, match="approved this version"):
        nd.collect(home, "go")
    assert evidence.long_sources(home) == before


def test_what_went_in_before_his_approval_is_named(home, monkeypatch):
    import assemble_chapters
    a, b = say(home, "make the first line bigger"), say(home, "make the ending line bigger", 7)
    nd.poll(home); fix(home, a, "start one", "start ONE"); fix(home, b, "finish one", "finish ONE", "01-finish")
    real = assemble_chapters.integrate
    monkeypatch.setattr(assemble_chapters, "integrate", lambda *x: (real(*x), approve(home))[0])
    for _ in range(2):
        with pytest.raises(nd.Stop, match=rf"{a} \(00-start, as it was: before-chapters-\w+/\)\. Take them out"):
            nd.collect(home, "go")
    assert "finish one" in section_text(home / "full", "01-finish") and data(home)["notes"][a]["state"] == "used" and data(home)["notes"][b]["state"] == "drafted"


def test_a_note_taken_back_after_it_went_in_is_named_for_undoing(home, capsys):
    a, b = say(home, "make the first line bigger"), say(home, "make the ending line bigger", 7)
    nd.poll(home); fix(home, a, "start one", "start ONE"); fix(home, b, "finish one", "finish ONE", "01-finish")
    nd.collect(home, "go")
    take_back(home, a); capsys.readouterr()
    assert nd.main(["collect", str(home), "--go", "go"]) == 0
    out, report = capsys.readouterr().out, evidence.object_at(home / "note-drafts/report.json")
    assert [r["note"] for r in report["used"]] == [b] and [r["note"] for r in report["undo"]] == [a]
    assert "Undo it in full/" in out and "start-1" in out and "as it was before all drafts: before-chapters-" in out


def test_new_words_for_a_note_that_went_in_are_work_to_do(home):
    a = say(home, "make the first line bigger")
    nd.poll(home); fix(home, a, "start one", "start ONE")
    nd.collect(home, "go")
    notes = home / "notes.jsonl"
    notes.write_text(notes.read_text(encoding="utf8").replace("first line bigger", "first line blue"), encoding="utf8")
    report = nd.collect(home, "go")
    assert not report["used"] and [r["note"] for r in report["undo"]] == [a]
    assert [(r["note"], r["text"]) for r in report["do_now"]] == [(a, "make the first line blue")]


def test_a_check_that_failed_is_made_again_by_the_next_collect(home, monkeypatch):
    b, c = three_drafts(home)
    during_the_check(monkeypatch, lambda: None, code=1)
    for _ in range(2):
        report = nd.collect(home, "go")
        assert [r["note"] for r in report["used"]] == [c] and [r["note"] for r in report["do_now"]] == [b] and "start two" in section_text(home / "full")


def test_a_save_of_his_at_that_moment_only_puts_it_off(home, monkeypatch):
    b, c = three_drafts(home)
    whole = (home / "notes.jsonl").read_text(encoding="utf8")
    during_the_check(monkeypatch, lambda: (home / "notes.jsonl").write_text(whole + '{"id": "x", "te', encoding="utf8"))
    report = nd.collect(home, "go")
    assert not report["used"] and {r["note"] for r in report["waits_for_it"]} == {b, c} and not report["do_now"] and "start two" in section_text(home / "full")
    (home / "notes.jsonl").write_text(whole, encoding="utf8")
    during_the_check(monkeypatch, lambda: None)
    assert {r["note"] for r in nd.collect(home, "go")["used"]} == {b, c}
