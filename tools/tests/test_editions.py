"""tools/editions.py: what it refuses, what it catches in a version, and what it keeps. HyperFrames itself is replaced by small ffmpeg clips;
the page checks, the sound join, the flash scan, the body comparison and the files are the real ones."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import editions as ed

CLOCK = '{"end": 3, "words": ["one", "two"]}'
PAGE = f"""<html><head><style>{" ".join(ed.skies().DAY.values())}</style></head><body>
<video id="face" src="assets/face.mp4" muted></video>
<audio id="voice" src="assets/voice.m4a"></audio><audio id="cues" src="assets/cues.m4a"></audio>
<div class="a">SCENE</div><script>
const D = {CLOCK};
</script></body></html>
"""
FRAMES = 90


def clip(dst, *, frames=FRAMES, flash=None, color="0x3060a0", after=None, sound=False, size="1080x1920", rate=30):
    vf = "null"
    if flash is not None:
        vf = f"drawbox=c=white:t=fill:enable='eq(n,{flash})'"
    if after:
        vf = f"drawbox=c={after[1]}:t=fill:enable='gte(n,{after[0]})'"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={size}:r={rate}"]
    if sound:
        cmd += ["-f", "lavfi", "-i", "sine=f=300:r=48000", "-c:a", "aac", "-t", f"{frames / 30}"]
    cmd += ["-vf", vf + ",format=yuv420p", "-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast", "-qp", "10", str(dst)]
    subprocess.run(cmd, check=True)


@pytest.fixture(scope="module")
def master():
    with tempfile.TemporaryDirectory(prefix="editions-master-") as d:
        clip(Path(d) / "review.mp4", sound=True)
        yield Path(d) / "review.mp4"


@pytest.fixture
def tmp_path():
    with tempfile.TemporaryDirectory(prefix="editions-", ignore_cleanup_errors=True) as d:
        yield Path(d).resolve()


@pytest.fixture
def lab(tmp_path, monkeypatch, master):
    """A project with an approved picture, as source_of would describe it, and HyperFrames replaced."""
    home = tmp_path / "work/one"
    project = home / "v2/sky"
    (project / "assets").mkdir(parents=True)
    (tmp_path / "tools").mkdir()
    for name in ("flash_scan.py", "motionlint.py", "ffmpeg_compat.py"):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    (project / "index.html").write_bytes(ed.as_written(PAGE))
    (project / "package.json").write_text("{}")
    (project / "hyperframes.json").write_text("{}")
    for name in ("face.mp4", "voice.m4a", "cues.m4a"):
        (project / "assets" / name).write_bytes(name.encode() * 10)
    (project / "short.py").write_text("")
    kept = tmp_path / "review.mp4"
    shutil.copyfile(master, kept)

    class Lab:
        root, renders, errors, movie, stalls, off, faint = tmp_path, [], {}, {}, {}, set(), {}
        src = dict(home=home, project=project, page=ed.sha(project / "index.html"), picture=ed.sha(kept), master=kept, frames=FRAMES,
                   spec=project / "short.py", sound=ed.packets(kept, "a"), clock=ed.sound_clock(kept, FRAMES), ordinary=True)

        def list(self, *versions, **more):
            p = tmp_path / "list.json"
            p.write_text(json.dumps({"source": "one", "title": "One", "versions": list(versions), **more}))
            return p

        def edit(self, code, name="edit.py"):
            (tmp_path / name).write_text(code)
            return name

        def run(self, path, *more):
            return ed.main([more[0] if more and more[0] in ("check", "player") else "make", str(path), *[m for m in more if m not in ("check", "player")]])

    lab = Lab()

    def fake_page(spec, version=None, **_):
        if not version:
            return {"html": PAGE}
        edit = ed.load_edit(version["edit_path"])
        text, done = PAGE, False
        for key in ("opening", "full", "sky"):
            if key in version["functions"]:
                text, done = getattr(edit, key)(text, version), done or key == "sky"
        return {"html": ed.finish_page(text, version, edit, done)}

    def fake_hf(args, cwd, log):
        name = Path(cwd).name
        if args[0] == "check":
            rows = lab.errors.get(name, [])
            pale = [dict(severity="warning", code="contrast_aa_failure", selector=s, text=x, ratio=r, requiredRatio=3, times=[at], message="low") for s, x, r, at in lab.faint.get(name, [])]
            Path(log).write_text("noise\n" + json.dumps({"ok": not rows, "layout": {"findings": [dict(severity="error", code=c, selector="#x", message="m") for c in rows]}, "contrast": {"findings": pale}}))
        if args[0] == "render":
            lab.renders.append(name)
            clip(Path(cwd) / "renders/raw.mp4", **lab.movie.get(name, {}))
            slow = lab.renders.count(name) <= lab.stalls.get(name, 0)
            if name in lab.off:
                slow = False
            Path(log).write_text("  Parallel drawElement capture is off for this install after two failed frame checks; it returns" if name in lab.off else "[WARN] [Render] capture failed; re-rendering via a fresh screenshot session {}" if slow else "Render complete")
        return 0

    from contextlib import nullcontext
    import gpu_lock, look_player, qos_watch
    monkeypatch.setattr(ed, "ROOT", tmp_path)
    monkeypatch.setattr(ed, "source_of", lambda data: lab.src)
    monkeypatch.setattr(ed, "page", fake_page)
    monkeypatch.setattr(ed, "hyperframes", fake_hf)
    monkeypatch.setattr(ed, "lint", lambda folder: ([], []))
    monkeypatch.setattr(ed, "slow_machine", lambda: None)
    monkeypatch.setattr(gpu_lock, "held", lambda *_a, **_k: nullcontext())
    monkeypatch.setattr(qos_watch, "start", lambda *_a, **_k: (lambda: None))
    monkeypatch.setattr(look_player, "render_tools", lambda *_a: {"hf": "x"})
    return lab


# ---------------------------------------------------------------- a wrong list

@pytest.mark.parametrize("text,says", [
    ("{", "not valid JSON"),
    ("[]", "one JSON object"),
    ('{"versions": [{"name": "A"}]}', "names no source"),
    ('{"source": "../x", "versions": [{"name": "A"}]}', "one folder in work"),
    ('{"source": "one"}', "has no versions"),
    ('{"source": "one", "skies": []}', "does not know: skies"),
    ('{"source": "one", "versions": [{"sky": "noir"}]}', "Version 1 has no name"),
    ('{"source": "one", "versions": [{"name": "A", "sky": "plaid"}]}', "a sky called plaid, which does not exist"),
    ('{"source": "one", "versions": [{"name": "A", "screen": "wide"}]}', "split or full"),
    ('{"source": "one", "versions": [{"name": "A", "sky": "noir"}, {"name": "a", "sky": "snow"}]}', "share one folder"),
    ('{"source": "one", "versions": [{"name": "A/B"}]}', "cannot be a file name"),
    ('{"source": "one", "versions": [{"name": "A", "opening": "b"}]}', "go together"),
    ('{"source": "one", "versions": [{"name": "A", "opening": "b", "until": "3 s"}]}', "frame number"),
    ('{"source": "one", "versions": [{"name": "A", "voice": "new.m4a"}]}', "its own project"),
])
def test_a_wrong_list_stops_with_one_sentence(tmp_path, capsys, text, says):
    p = tmp_path / "list.json"
    p.write_text(text)
    assert ed.main(["make", str(p)]) == 2
    err = capsys.readouterr().err.strip()
    assert err.startswith("Cannot do this list.") and says in err and "Traceback" not in err and len(err.splitlines()) == 1


def test_a_missing_list_and_a_missing_project_say_so(tmp_path, capsys):
    assert ed.main(["make", str(tmp_path / "no.json")]) == 2
    p = tmp_path / "list.json"
    p.write_text('{"source": "no-such-short-here", "versions": [{"name": "A", "sky": "noir"}]}')
    assert ed.main(["make", str(p)]) == 2
    err = capsys.readouterr().err
    assert "There is no list" in err and "There is no project work/no-such-short-here" in err


def test_only_an_approved_unchanged_picture_is_a_source(tmp_path, monkeypatch):
    import edit_evidence, look_player
    project = tmp_path / "work/one/v2/sky"
    project.mkdir(parents=True)
    for name in ("engine.json", "index.html"):
        (project / name).write_text("{}")
    monkeypatch.setattr(ed, "ROOT", tmp_path)
    state = dict(marker={"engine": "blueprint"}, pic=None, word=None, same=None)
    monkeypatch.setattr(look_player, "marker", lambda p: state["marker"])
    monkeypatch.setattr(look_player, "composition", lambda p: state["same"])
    monkeypatch.setattr(edit_evidence, "latest", lambda h: state["pic"])
    monkeypatch.setattr(edit_evidence, "approval_of", lambda h, p: state["word"])

    def says(**more):
        with pytest.raises(ed.Refused) as e:
            ed.source_of({"source": "one", **more})
        return str(e.value)
    assert "not a Sky short" in says()
    state["marker"] = {"engine": "sky", "html_sha256": "x"}
    assert "no picture in the player" in says()
    state["pic"] = {"file_sha256": "ab" * 32, "stitched": "review-1"}
    assert "is not approved" in says()
    assert "The list says he approved" in says(approved="cd" * 8) and "The list says he approved" in says(approved="abab")
    state["word"] = "approved"
    assert "has changed since the picture he approved" in says()
    state["same"] = {"rev": 1}
    assert "missing or changed" in says()


# ---------------------------------------------------------------- a version it cannot make

@pytest.mark.parametrize("version,code,says", [
    ({"name": "A", "screen": "full"}, None, "write full(spec, v)"),
    ({"name": "A", "opening": "b", "until": 9}, None, "write opening(spec, v)"),
    ({"name": "A"}, None, "exactly like the approved short"),
    ({"name": "A", "opening": "b", "until": 90}, "def opening(s, v): return s", "only 90 frames"),
    ({"name": "A", "sky": "noir"}, "def sky(s, v): return s.replace('one', 'uno')", "changes the captions or the length"),
    ({"name": "A", "sky": "noir"}, "def sky(s, v): return s.replace('src=\"assets/voice', 'data-volume=\"0\" src=\"assets/voice')", "changes the page's sound"),
    ({"name": "A", "sky": "noir"}, "def sky(s, v): return s.replace('muted></video>', 'class=\"small\" muted></video>')", "his camera"),
    ({"name": "A", "screen": "full"}, "def full(s, v): return s + '<img src=\"assets/face.mp4\">'", "still uses his camera"),
    ({"name": "A", "sky": "noir"}, "def sky(s, v): return", None),
    ({"name": "A", "sky": "noir"}, "def sky(s v): pass", "does not run: SyntaxError"),
    ({"name": "A", "sky": "noir", "images": "nowhere"}, None, "no such file"),
])
def test_a_version_it_cannot_make_stops_the_list_before_any_render(lab, capsys, version, code, says):
    if code:
        version = {**version, "edit": lab.edit(code)}
    if says is None:
        with pytest.raises(Exception):
            lab.run(lab.list(version))
    else:
        assert lab.run(lab.list({"name": "Fine", "sky": "snow"}, version)) == 2
        assert says in capsys.readouterr().err
    assert not lab.renders and not (lab.root / "out").exists()


def test_a_canvas_page_needs_the_models_own_colours(lab, capsys):
    page = lab.src["project"] / "index.html"
    page.write_bytes(ed.as_written(PAGE.replace("SCENE", "<canvas></canvas>")))
    assert lab.run(lab.list({"name": "A", "sky": "noir"})) == 2
    assert "Write sky(spec, v)" in capsys.readouterr().err


def test_two_versions_with_one_page_and_an_unknown_name_are_refused(lab, capsys):
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "noir"})) == 2
    assert lab.run(lab.list({"name": "A", "sky": "noir"}), "--only", "C") == 2
    err = capsys.readouterr().err
    assert "came out as the same page" in err and "no version called C" in err


def test_a_spec_that_no_longer_builds_the_approved_page_is_refused(lab, capsys):
    lab.src["page"] = "0" * 64
    code = lab.edit("def sky(s, v): return s.replace('SCENE', 'NIGHT')")
    assert lab.run(lab.list({"name": "A", "sky": "noir", "edit": code})) == 2
    assert "no longer builds the page he approved" in capsys.readouterr().err


# ---------------------------------------------------------------- a version that comes out wrong

def test_good_versions_are_delivered_and_each_bad_one_is_named_and_kept_back(lab, capsys):
    names = {"Good": {}, "Short": dict(frames=80), "Flash": dict(flash=40), "Small": dict(size="540x960"), "Messy": {}}
    lab.movie = {"v-" + ed.slug(n): m for n, m in names.items()}
    lab.errors = {"v-messy": ["text_overlap"]}
    skies = ["noir", "snow", "sunset", "vicepastel", "dusk"] if "dusk" in ed.skies().SKIES else [*ed.skies().SKIES][:5]
    assert lab.run(lab.list(*[{"name": n, "sky": s} for n, s in zip(names, skies)])) == 1
    out = capsys.readouterr().out
    assert sorted(p.name for p in (lab.root / "out/one-versions").glob("*.mp4")) == ["One - 01 Approved.mp4", "One - 02 Good.mp4"]
    for name, why in (("Short", "frames 80 instead of 90"), ("Flash", "a one-frame flash at frame 40"), ("Small", "width 540"), ("Messy", "text_overlap")):
        assert any(name in line and "FAILED" in line and why in line for line in out.splitlines()), (name, out)
    good = lab.root / "out/one-versions/One - 02 Good.mp4"
    assert ed.packets(good, "a") == lab.src["sound"]
    page = (lab.root / "out/one-versions/overview.html").read_text(encoding="utf8")
    assert "02%20Good.mp4" in page and "Flash.mp4" not in page and "<b>Flash</b> is not here: a one-frame flash" in page


def test_a_version_drawn_by_the_second_route_is_made_again_alone(lab, capsys):
    lab.stalls = {"v-a": 1, "v-c": 9}
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"}, {"name": "C", "sky": "sunset"})) == 0
    assert sorted(lab.renders[:3]) == ["v-a", "v-b", "v-c"] and sorted(lab.renders[3:]) == ["v-a", "v-c"]
    out = capsys.readouterr().out
    assert "NOTE C was drawn by HyperFrames' second route again" in out and "NOTE A" not in out
    routes = [json.loads((lab.src["project"] / f"skies/v-{n}/receipt.json").read_text())["second_route"] for n in "abc"]
    assert routes == [False, False, True]


@pytest.mark.parametrize("line,hit", [
    ("[Render] capture failed; re-rendering via a fresh screenshot session", True),
    ("[Render] parallel capture stalled; retrying on a fresh screenshot session", True),
    ("[Render] drawElement renderer stalled; re-rendering via screenshot", True),
    ("[Render] drawElement self-verification failed; re-rendering via screenshot", False),
    ("[initSession:drawelement] screenshot fallback: 5 clip-boundary frame(s) (8759ms)", False)])
def test_only_a_route_change_caused_by_load_is_worth_a_second_try(line, hit):
    assert bool(ed.SECOND_ROUTE.search(line)) is hit


def test_an_error_the_approved_short_has_too_is_not_a_new_one(lab):
    lab.errors = {"v-a": ["old"], "sky": ["old"]}
    assert lab.run(lab.list({"name": "A", "sky": "noir"})) == 0


def test_a_flash_in_the_approved_file_does_not_hide_another_one():
    base = dict(flashes=[dict(frames=[10])], double_cuts=[], cuts=[dict(frame=50)], unexpected=[])
    got = dict(flashes=[dict(frames=[10]), dict(frames=[70])], double_cuts=[dict(frames=[30, 31])], cuts=[], unexpected=[5, 51, 80])
    assert ed.flash_faults(got, base, until=20) == (["a one-frame flash at frame 70", "a double cut at frame 30"], [80], [5], [])


def test_a_double_cut_is_only_forgiven_where_the_approved_short_moves_on_every_one_of_its_frames():
    got = dict(flashes=[], double_cuts=[dict(frames=[32, 33], changes=[32, 33, 34])], cuts=[], unexpected=[])
    moves = [0.0] * 32 + [19.1, 18.3, 16.5] + [0.0] * 5
    base = dict(flashes=[], double_cuts=[], cuts=[], unexpected=[])
    assert ed.flash_faults(got, {**base, "moves": moves}) == ([], [], [], [32])
    moves[33] = 1.5   # the approved picture holds there: a stray state of the version
    assert ed.flash_faults(got, {**base, "moves": moves})[0] == ["a double cut at frame 32"] == ed.flash_faults(got, base)[0]


def test_the_body_after_another_opening_must_be_the_approved_body(lab, capsys):
    code = lab.edit("def opening(s, v): return s.replace('SCENE', v['opening'])")
    lab.movie = {"v-same": dict(color="0x902020", after=(20, "0x3060a0")), "v-leaks": dict(color="0x902020", after=(30, "0x3060a0"))}
    rows = [{"name": n, "opening": n, "until": 20, "edit": code} for n in ("Same", "Leaks")]
    assert lab.run(lab.list(*rows)) == 1
    out = capsys.readouterr().out
    assert "FAILED Leaks: frame 2" in out and "of the shared body differs" in out
    receipt = json.loads((lab.src["project"] / "skies/v-same/receipt.json").read_text())
    assert receipt["body"]["frames"] == 70 and receipt["body"]["worst_db"] >= 38


# ---------------------------------------------------------------- finished before

def test_a_finished_version_is_kept_and_a_changed_one_is_made_again(lab):
    path = lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"})
    assert lab.run(path) == 0 and sorted(lab.renders) == ["v-a", "v-b"]
    assert lab.run(path) == 0 and len(lab.renders) == 2
    first = lab.root / "out/one-versions/One - 02 A.mp4"
    was = ed.sha(first)
    lab.movie = {"v-a": dict(color="0x205030")}
    assert lab.run(lab.list({"name": "A", "sky": "sunset"}, {"name": "B", "sky": "snow"})) == 0
    assert lab.renders[2:] == ["v-a"] and ed.sha(first) != was
    assert [ed.sha(p) for p in (first.parent / "earlier").iterdir()] == [was]


@pytest.mark.parametrize("change", ["asset", "movie", "tool"])
def test_anything_that_can_change_the_file_makes_it_again(lab, monkeypatch, change):
    path = lab.list({"name": "A", "sky": "noir"})
    assert lab.run(path) == 0
    if change == "asset":
        (lab.src["project"] / "assets/cues.m4a").write_bytes(b"other")
    elif change == "movie":
        (lab.src["project"] / "skies/v-a/receipt.json").write_text("{}")
        (lab.root / "out/one-versions/One - 02 A.mp4").unlink()
    else:
        import look_player
        monkeypatch.setattr(look_player, "render_tools", lambda *_a: {"hf": "y"})
    assert lab.run(path) == 0 and len(lab.renders) == 2


def test_a_file_the_command_did_not_make_is_never_replaced(lab, capsys):
    mine = lab.root / "out/one-versions/One - 02 A.mp4"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"something else")
    assert lab.run(lab.list({"name": "A", "sky": "noir"})) == 1
    assert mine.read_bytes() == b"something else" and "was not made by this list" in capsys.readouterr().out


def test_the_player_takes_one_finished_version(lab, capsys):
    path = lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"})
    assert lab.run(path, "player") == 2 and lab.run(path, "player", "--only", "A") == 2
    err = capsys.readouterr().err
    assert "one version at a time" in err and "is not finished yet" in err and not (lab.root / "work/one-a").exists()


# ---------------------------------------------------------------- the skeptic's points, 2026-12-23

OUT = "out/one-versions"


def files(lab, sub=""):
    return sorted(p.name for p in (lab.root / OUT / sub).glob("*.mp4"))


def cards(lab):
    return (lab.root / OUT / "overview.html").read_text(encoding="utf8")


def source(tmp_path, monkeypatch, *, record=True, **video):
    """The real source_of on an approved picture made here."""
    import edit_evidence, look_player
    home = tmp_path / "work/one"
    (home / "v2/sky/renders").mkdir(parents=True)
    for name in ("engine.json", "index.html"):
        (home / "v2/sky" / name).write_text("{}")
    movie = home / "beat/stitched/review-1/review.mp4"
    movie.parent.mkdir(parents=True)
    over, millis = video.pop("over", 0), video.pop("millis", False)
    raw = tmp_path / "raw.mp4"
    clip(raw, **video)
    n, rate = video.get("frames", FRAMES), video.get("rate", 30)
    stamps = ["-bsf:v", "setts=ts=round(TS*TB*1000)/1000/TB"] if millis else []
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(raw), "-f", "lavfi", "-i", "sine=f=300:r=48000", "-map", "0:v", "-map", "1:a", "-c:v", "copy", *stamps, "-af",
                    f"atrim=end_sample={round(n * 48000 / rate) + over}", "-c:a", "aac", "-movie_timescale", "48000", *(["-video_track_timescale", "16000"] if millis else []), str(movie)], check=True)
    if record:
        (home / "v2/sky/renders/promote.json").write_text(json.dumps({"picture_sha256": ed.sha(movie)}))
    monkeypatch.setattr(ed, "ROOT", tmp_path)
    monkeypatch.setattr(look_player, "marker", lambda p: {"engine": "sky", "html_sha256": "x"})
    monkeypatch.setattr(look_player, "composition", lambda p: {"rev": 1})
    monkeypatch.setattr(edit_evidence, "latest", lambda h: {"file_sha256": ed.sha(movie), "stitched": "review-1"})
    monkeypatch.setattr(edit_evidence, "approval_of", lambda h, p: "approved")
    return raw


def test_times_rounded_to_milliseconds_are_still_30_frames_a_second(tmp_path, monkeypatch):
    source(tmp_path, monkeypatch, frames=94, millis=True)
    movie = tmp_path / "work/one/beat/stitched/review-1/review.mp4"
    assert ed.probe(movie)["average"] != "30/1"   # what the first version of the command read
    assert ed.source_of({"source": "one"})["frames"] == 94


def test_a_sound_that_ends_a_fraction_of_a_frame_late_is_known_before_the_render_and_kept(tmp_path, monkeypatch):
    raw = source(tmp_path, monkeypatch, over=512)
    src = ed.source_of({"source": "one"})
    assert src["clock"]["end_samples"] == FRAMES * 1600 + 512
    ed.join_sound(raw, src, tmp_path / "done.mp4")
    import finish
    assert finish.check_timing(tmp_path / "done.mp4") == src["clock"] and ed.packets(tmp_path / "done.mp4", "a") == src["sound"]
    with pytest.raises(ed.Failed, match="does not lie where it lies"):
        ed.join_sound(raw, {**src, "clock": {**src["clock"], "end_samples": 1}}, tmp_path / "done.mp4")


@pytest.mark.parametrize("video,says", [
    (dict(over=4800), "must cover the same time"), (dict(size="540x960"), "540 x 960 at 30/1"), (dict(rate=25), "1080 x 1920 at 25/1"), (dict(record=False), "no record of an ordinary Sky render")])
def test_a_source_it_cannot_use_is_refused_with_the_true_reason(tmp_path, monkeypatch, video, says):
    source(tmp_path, monkeypatch, **video)
    with pytest.raises(ed.Refused, match=says):
        ed.source_of({"source": "one"})


def test_a_picture_finished_another_way_needs_a_word_in_the_list_and_is_named(tmp_path, monkeypatch):
    source(tmp_path, monkeypatch, record=False)
    assert ed.source_of({"source": "one", "other_route": True})["ordinary"] is False


def test_the_note_about_another_route_is_printed_and_kept(lab, capsys):
    lab.src["ordinary"] = False
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, other_route=True)) == 0
    assert "was not made by the ordinary Sky render" in capsys.readouterr().out
    assert json.loads((lab.src["project"] / "skies/v-a/receipt.json").read_text())["ordinary_source"] is False
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, other_route="yes")) == 2


def test_a_failed_remake_leaves_the_overview_and_the_folder(lab, capsys):
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"})) == 0
    lab.errors = {"v-a": ["text_overlap"]}
    assert lab.run(lab.list({"name": "A", "sky": "sunset"}, {"name": "B", "sky": "snow"})) == 1
    assert files(lab) == ["One - 01 Approved.mp4", "One - 03 B.mp4"] and len(files(lab, "earlier")) == 1
    page = cards(lab)
    assert "02%20A.mp4" not in page and "sunset" not in page and "<b>A</b> is not here" in page and "text_overlap" in page
    assert "outdated: One - 02 A.mp4" in capsys.readouterr().out


def test_only_one_version_does_not_keep_an_outdated_one_beside_it(lab, capsys):
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"}, {"name": "C", "sky": "vicepastel"})) == 0
    capsys.readouterr()
    index = lab.src["project"] / "skies/v-a/index.html"
    was = index.read_bytes()
    assert lab.run(lab.list({"name": "A", "sky": "sunset"}, {"name": "B", "sky": "dusk" if "dusk" in ed.skies().SKIES else "day", **({} if "dusk" in ed.skies().SKIES else {"screen": "full", "edit": lab.edit("def full(s, v): return s + '<i></i>'")})}, {"name": "C", "sky": "vicepastel"}), "--only", "B") == 0
    out, page = capsys.readouterr().out, cards(lab)
    assert files(lab) == ["One - 01 Approved.mp4", "One - 03 B.mp4", "One - 04 C.mp4"] and "02%20A.mp4" not in page and "04%20C.mp4" in page
    assert "outdated: One - 02 A.mp4" in out and "missing A:" in out and index.read_bytes() == was


def test_a_new_approved_picture_makes_every_old_version_outdated(lab):
    rows = {"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"}
    assert lab.run(lab.list(*rows)) == 0
    clip(lab.src["master"], sound=True, color="0x902020")
    lab.src.update(picture=ed.sha(lab.src["master"]), sound=ed.packets(lab.src["master"], "a"), clock=ed.sound_clock(lab.src["master"], FRAMES))
    assert lab.run(lab.list(*rows), "--only", "B") == 0
    assert files(lab) == ["One - 01 Approved.mp4", "One - 03 B.mp4"] and "02%20A.mp4" not in cards(lab) and len(files(lab, "earlier")) == 2


def test_a_version_added_at_the_front_only_renumbers_the_others(lab):
    a, b = {"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"}
    assert lab.run(lab.list(a, b)) == 0
    was = ed.sha(lab.root / OUT / "One - 02 A.mp4")
    assert lab.run(lab.list({"name": "C", "sky": "sunset"}, a, b)) == 0
    assert files(lab) == ["One - 01 Approved.mp4", "One - 02 C.mp4", "One - 03 A.mp4", "One - 04 B.mp4"] and lab.renders[2:] == ["v-c"]
    assert ed.sha(lab.root / OUT / "One - 03 A.mp4") == was and not (lab.root / OUT / "earlier").exists()


def test_two_lists_with_their_own_folders_do_not_disturb_each_other(lab):
    x, y = lab.list({"name": "A", "sky": "noir"}, out="out/x").read_text(), lab.list({"name": "A", "sky": "snow"}, out="out/y").read_text()
    for text in (x, y, x):
        (lab.root / "list.json").write_text(text)
        assert lab.run(lab.root / "list.json") == 0
    assert len(lab.renders) == 2


@pytest.mark.parametrize("stop", ["ledger", "move", "receipt"])
def test_a_stop_while_publishing_is_picked_up_by_the_next_run(lab, monkeypatch, stop):
    path = lab.list({"name": "A", "sky": "noir"})
    assert lab.run(path) == 0
    path = lab.list({"name": "A", "sky": "snow"})
    lab.movie = {"v-a": dict(color="0x205030")}
    write, replace = ed.write, ed.os.replace

    def stopping_write(p, value):
        if (stop == "ledger" and Path(p).name == "made.json" and value) or (stop == "receipt" and Path(p).name == "receipt.json"):
            raise KeyboardInterrupt
        write(p, value)

    def stopping_replace(a, b):
        if stop == "move" and Path(a).name == "done.mp4":
            raise KeyboardInterrupt
        replace(a, b)
    with monkeypatch.context() as m:
        m.setattr(ed, "write", stopping_write)
        m.setattr(ed.os, "replace", stopping_replace)
        with pytest.raises(KeyboardInterrupt):
            lab.run(path)
    assert lab.run(path) == 0
    assert files(lab) == ["One - 01 Approved.mp4", "One - 02 A.mp4"] and len(files(lab, "earlier")) == 1


def test_text_that_is_hard_to_read_is_said_kept_and_shown(lab, capsys):
    old, new = ("#old", "was so before", 2.5, 1.0), (".cap", "nobody can read this", 1.05, 2.0)
    lab.faint = {"sky": [old, ("#worse", "a bit pale", 2.9, 1.0)], "v-a": [old, new, ("#worse", "a bit pale", 1.4, 1.0)], "v-b": [old]}
    assert lab.run(lab.list({"name": "A", "sky": "noir"}, {"name": "B", "sky": "snow"})) == 0
    out, page = capsys.readouterr().out, cards(lab)
    assert "NOTE A hard to read: \"nobody can read this\" .cap at 2.00 s (1.05:1, needs 3:1)" in out and "a bit pale" in out and "was so before" not in out
    assert "Look at the NOTE lines of: A\n" in out and "2 texts hard to read" in page
    got = {n: json.loads((lab.src["project"] / f"skies/v-{n}/receipt.json").read_text()) for n in "ab"}
    assert got["a"]["layout"].startswith("2 texts hard to read") and len(got["a"]["hard_to_read"]) == 2 and got["b"]["layout"] == "clean"


def test_the_same_text_at_another_moment_is_a_new_finding():
    row = dict(key="k", selector=".cap", text="x", ratio=2.0, needs=3, message="", error=False, times=[1.0])
    assert ed.new_faint([row], [row]) == [] and ed.new_faint([{**row, "ratio": 1.95}], [row]) == []
    assert ed.new_faint([{**row, "times": [1.0, 4.0]}], [row]) and ed.new_faint([{**row, "ratio": 1.5}], [row]) and ed.new_faint([row], [])


def test_new_lint_warnings_and_cuts_in_the_opening_are_said(lab, capsys, monkeypatch):
    monkeypatch.setattr(ed, "lint", lambda folder: ([], ["L10: an old one", "L12: a new one"] if Path(folder).name == "v-a" else ["L7: an old one"]))
    code = lab.edit("def opening(s, v): return s.replace('SCENE', v['opening'])")
    lab.movie = {"v-a": dict(color="0xffffff", after=(20, "0x3060a0"))}
    assert lab.run(lab.list({"name": "A", "opening": "x", "until": 40, "edit": code})) == 0
    out = capsys.readouterr().out
    assert "NOTE A new motion lint warning: L12: a new one" in out and "an old one" not in out and "NOTE A has a hard cut inside its new opening, look at it: 0.67 s" in out


@pytest.mark.parametrize("box,found", [(None, False), ("36:36", True), ("40:24", True), ("14:14", True)])
def test_a_small_mark_left_in_the_shared_body_is_found(tmp_path, box, found):
    base = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30", "-frames:v", "40", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast"]
    subprocess.run([*base, "-qp", "16", str(tmp_path / "a.mp4")], check=True)
    vf = f"drawbox=x=500:y=700:w={box.split(':')[0]}:h={box.split(':')[1]}:c=0xff3020:t=fill:enable='between(n,20,30)'" if box else "null"
    subprocess.run([*base, "-vf", vf, "-qp", "12", str(tmp_path / "b.mp4")], check=True)
    if not found:
        got = ed.body_match(tmp_path / "b.mp4", tmp_path / "a.mp4", 10)
        assert got["frames"] == 30 and got["worst_block"] <= ed.SPOT / 2
        return
    with pytest.raises(ed.Failed, match=r"frames? from frame 20 \(0.67 s\) on, worst around x (49|5\d|6)\d*, y 7") as e:
        ed.body_match(tmp_path / "b.mp4", tmp_path / "a.mp4", 10)
    assert "11 frames" in str(e.value)


def test_an_empty_picture_is_not_a_version(tmp_path):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30", "-frames:v", "90", "-pix_fmt", "yuv420p", str(tmp_path / "a.mp4")], check=True)
    clip(tmp_path / "b.mp4", color="black")
    assert len(ed.blank(tmp_path / "b.mp4", tmp_path / "a.mp4")) == 3 and ed.blank(tmp_path / "a.mp4", tmp_path / "a.mp4") == [] and ed.blank(tmp_path / "b.mp4", tmp_path / "b.mp4") == []


def test_parallel_drawing_that_is_switched_off_is_said(lab, capsys, monkeypatch, tmp_path):
    lab.off = {"v-a"}
    monkeypatch.setattr(ed, "slow_machine", lambda: "HyperFrames has it switched off")
    assert lab.run(lab.list({"name": "A", "sky": "noir"})) == 0
    out = capsys.readouterr().out
    assert "NOTE HyperFrames has it switched off" in out and "NOTE A was drawn with HyperFrames' fast parallel drawing switched off" in out and lab.renders == ["v-a"]


def test_the_machines_switch_is_read_from_hyperframes_own_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(ed.Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.delenv("HF_DE_PARALLEL_ROUTER", raising=False)
    config = tmp_path / ".hyperframes/config.json"
    config.parent.mkdir()
    assert ed.slow_machine() is None
    strike = dict(reason="capture_error", at="2026-12-23T12:27:29Z", version="0.9.13")
    config.write_text(json.dumps({"deParallelRouterBreaker": {"strike": strike}}))
    assert ed.slow_machine() is None
    config.write_text(json.dumps({"deParallelRouterBreaker": {"trip": {**strike, "cleanRenders": 4}}}))
    assert "capture_error" in ed.slow_machine() and "after 16 more clean renders" in ed.slow_machine()


# ---------------------------------------------------------------- the ready colours

def test_repaint_is_what_recolor_writes(tmp_path):
    skies = ed.skies()
    text = "<style>" + " ".join(skies.DAY.values()) + f'</style><div class="ctr x" style="color:{skies.DAY["navy"]}">'
    src = tmp_path / "sky"
    src.mkdir()
    (src / "index.html").write_text(text, encoding="utf8")
    seen = {skies.repaint(text, n) for n in skies.SKIES}
    assert len(seen) == len(skies.SKIES) and text not in seen


def test_the_example_is_a_list_the_command_accepts(tmp_path, capsys):
    assert ed.main(["example"]) == 0
    p = tmp_path / "list.json"
    p.write_text(capsys.readouterr().out)
    assert len(ed.load_list(p)["versions"]) == 3
