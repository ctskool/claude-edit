"""tools/ahead.py: the provisional copy made while he looks at a pilot. What it may never do (be shown, approved, delivered, or reach the real
project before his answer), what comes back when he approves, and what is thrown away when he changes the look. No HyperFrames render here."""
import json, os, subprocess, sys, tempfile, types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/beat_review"), str(ROOT / "tools/beat_render")]
import ahead  # noqa: E402

SPEC = "HEAD = 1\n\ndef opener():\n    return 'first look'\n\n\n# the rest\n\n\ndef later():\n    return ''\n"
FULL = SPEC.replace("return ''", "return 'all the later beats'")


def film(path, frames, box=None):
    vf = f"drawbox=x=200:y=200:w=400:h=300:c=white:t=fill:enable='between(n,{box[0]},{box[1]})'" if box else "null"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x204060:s=1080x1920:r=30", "-vf", vf, "-frames:v", str(frames),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True)


@pytest.fixture
def lab(monkeypatch):
    import cut_binding
    with tempfile.TemporaryDirectory(prefix="ahead-", ignore_cleanup_errors=True) as d:
        home = Path(d).resolve() / "work" / "one"
        project = home / "v2" / "sky"
        for folder in (project / "renders", project / "assets", home / "assets", home / "shared/shots", home / "raw"):
            folder.mkdir(parents=True)
        (project / "short.py").write_text(SPEC)
        (project / "index.html").write_text("pilot page")
        (project / "assets/cues.wav").write_bytes(b"cues")
        (home / "assets/face.mp4").write_bytes(b"face")
        (home / "words.json").write_text("[1]")
        (home / "facts.json").write_text('{"facts": []}')
        (home / "run.json").write_text("{}")
        (home / "raw/edl.json").write_text("{}")
        (home / "raw/cam.mp4").write_bytes(b"huge")
        film(project / "renders/pilot.mp4", 10)
        monkeypatch.setattr(cut_binding, "require_review", lambda h, verify=False: None)
        monkeypatch.setattr(cut_binding, "decision_id", lambda d: (Path(d) / "edl.json").read_text())
        monkeypatch.delenv(ahead.ENV, raising=False)
        yield types.SimpleNamespace(home=home, project=project, pilot=project / "renders/pilot.mp4", copy=home.with_name("one-ahead"))


def state(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file() and "ahead" not in p.relative_to(folder).parts}


def begin(lab):
    out = ahead.start(lab.project, lab.pilot)
    (out / "short.py").write_text(FULL)
    return out


def whole(out, box=None):
    (out / "renders").mkdir(exist_ok=True)
    film(out / "renders/one_whole.mp4", 30, box)
    (out / "renders/promote.json").write_text(json.dumps({"whole": "one_whole.mp4"}))
    (out / "renders/frames.json").write_text("{}")


def test_the_copy_is_real_files_without_recordings_or_renders(lab):
    before = state(lab.home)
    out = ahead.start(lab.project, lab.pilot)
    assert out == lab.copy / "v2/sky" and ahead.is_ahead(out) and not ahead.is_ahead(lab.project)
    assert not (lab.copy / "raw/cam.mp4").exists() and not (out / "renders").exists()
    assert (lab.copy / "assets/face.mp4").stat().st_ino != (lab.home / "assets/face.mp4").stat().st_ino
    (lab.copy / "assets/face.mp4").write_bytes(b"other")
    (out / "short.py").write_text(FULL)
    assert state(lab.home) == before


def test_switched_off_makes_nothing(lab, monkeypatch, capsys):
    monkeypatch.setenv(ahead.ENV, "0")
    assert ahead.main(["start", str(lab.project), "--pilot", str(lab.pilot)]) == 3
    assert "Wait for his answer" in capsys.readouterr().out and not lab.copy.exists()


def test_no_copy_before_the_cut_is_approved(lab, monkeypatch):
    import cut_binding

    def no(home, verify=False):
        raise ValueError("the current cut must be approved")
    monkeypatch.setattr(cut_binding, "require_review", no)
    with pytest.raises(ValueError, match="must be approved"):
        ahead.start(lab.project, lab.pilot)
    assert not lab.copy.exists()


@pytest.mark.parametrize("line", ["OUT = 'work/one/v2/sky'", r"OUT = r'C:\x\work\one\v2'"])
def test_a_spec_that_names_its_folder_is_not_copied(lab, line):
    (lab.project / "short.py").write_text(line)
    with pytest.raises(ahead.Refused, match="names its own folder"):
        ahead.start(lab.project, lab.pilot)


def test_every_way_to_show_approve_or_deliver_refuses_the_copy(lab, monkeypatch):
    import approval, autofinal, deliver, final, look_player, project
    from tools.beat_review import server
    out = begin(lab)
    calls = [lambda: server.serve(out), lambda: approval.start(out, "0" * 64), lambda: approval._start(out, "0" * 64, False, None, None),
             lambda: autofinal.start(out), lambda: final.freeze(out),
             lambda: deliver.deliver(types.SimpleNamespace(base="x", project=str(out))), lambda: project.project_home(lab.home.parents[1], "one-ahead")]
    for call in calls:
        with pytest.raises(ValueError, match="provisional copy"):
            call()
    spec = types.SimpleNamespace(OUT=out, BEATS=[0], __file__=str(out / "short.py"))
    monkeypatch.setattr(look_player, "ROOT", lab.home.parents[1])
    assert look_player.load(spec, out / "nothing.mp4", "sky") is None
    assert not (lab.copy / "beat/current.json").exists() and not (lab.copy / "beat/approvals").exists()


def test_a_look_gets_no_sound_round_and_no_final_from_the_copy(lab):
    import look_player
    out = begin(lab)
    with pytest.raises(ValueError, match="sound refused: this is the provisional copy"):
        look_player.sound_only(types.SimpleNamespace(OUT=out), None, "sky")
    with pytest.raises(ValueError, match="a final refused: this is the provisional copy"):
        look_player.promote(None, out, None, "0" * 64, "0" * 64)


def test_approved_brings_the_rest_and_the_picture_and_approves_nothing(lab):
    out = begin(lab)
    (lab.copy / "shared/shots/new.png").write_bytes(b"png")
    whole(out)
    write, checked, kept = ahead.adopt(lab.project, "approved")
    assert checked and (lab.project / "short.py").read_text() == FULL
    assert (lab.home / "shared/shots/new.png").read_bytes() == b"png" and (lab.project / "renders/one_whole.mp4").is_file()
    assert not lab.copy.exists() and not (lab.home / "beat").exists()
    record = json.loads((kept / "record.json").read_text(encoding="utf8"))
    assert record["result"] == "adopted" and record["his_words"] == "approved"
    assert (lab.home / "run.json").read_text() == "{}"


def test_no_answer_no_adoption(lab):
    begin(lab)
    before = state(lab.home)
    with pytest.raises(ahead.Refused, match="exact words"):
        ahead.adopt(lab.project, "  ")
    assert state(lab.home) == before and lab.copy.is_dir()


def test_his_change_to_the_pilot_and_the_later_beats_both_stay(lab):
    begin(lab)
    (lab.project / "short.py").write_text(SPEC.replace("first look", "his change"))
    ahead.adopt(lab.project, "make the opener bigger")
    text = (lab.project / "short.py").read_text()
    assert "his change" in text and "all the later beats" in text


@pytest.mark.parametrize("case", ["same lines", "cut moved", "pilot differs", "pilot replaced"])
def test_any_doubt_leaves_both_sides_as_they_were(lab, case):
    out = begin(lab)
    if case == "same lines":
        (lab.project / "short.py").write_text(SPEC.replace("return ''", "return 'something else'"))
    elif case == "cut moved":
        (lab.home / "words.json").write_text("[2]")
    elif case == "pilot differs":
        whole(out, box=(4, 6))
    else:
        whole(out)
        film(lab.pilot, 9)
    before, copy = state(lab.home), state(lab.copy)
    with pytest.raises(ahead.Refused) as e:
        ahead.adopt(lab.project, "approved")
    assert state(lab.home) == before and state(lab.copy) == copy
    if case == "pilot differs":
        assert "4-6" in str(e.value) and (lab.home / "ahead/pilot-differs.png").is_file()
        ahead.adopt(lab.project, "approved", expected="the box arrives with the next beat")


def test_a_failed_write_is_taken_back(lab, monkeypatch):
    begin(lab)
    (lab.copy / "shared/shots/new.png").write_bytes(b"png")
    before, real = state(lab.home), os.replace

    def broken(a, b):
        if Path(b).name == "short.py" and str(a).endswith(".new"):
            raise PermissionError("open in another program")
        return real(a, b)
    monkeypatch.setattr(ahead.os, "replace", broken)
    with pytest.raises(PermissionError):
        ahead.adopt(lab.project, "approved")
    assert state(lab.home) == before and lab.copy.is_dir()


def test_a_look_change_keeps_only_facts_and_captures(lab):
    out = begin(lab)
    (lab.copy / "shared/shots/new.png").write_bytes(b"png")
    (lab.copy / "facts.json").write_text('{"facts": ["checked"]}')
    whole(out)
    write, kept = ahead.drop(lab.project, "make these graphics better")
    assert set(write) == {"facts.json", "shared/shots/new.png"}
    assert (lab.project / "short.py").read_text() == SPEC and not lab.copy.exists()
    assert not (lab.project / "renders/one_whole.mp4").exists()
    assert (kept / "v2/sky/short.py").read_text() == FULL


def test_kit_beats_come_over_by_content_key(lab):
    begin(lab)
    seg = lab.copy / "beat/segments/p/key"
    seg.mkdir(parents=True)
    (seg / "segment.json").write_text("{}")
    (seg / "segment.mp4").write_bytes(b"beat")
    ahead.adopt(lab.project, "approved")
    assert (lab.home / "beat/segments/p/key/segment.mp4").read_bytes() == b"beat"
    assert not (lab.home / "beat/current.json").exists()


@pytest.mark.skipif(not (ROOT / "node_modules/hyperframes/package.json").is_file(), reason="needs the installed HyperFrames")
def test_a_first_look_render_makes_its_own_folder(lab, monkeypatch):
    """look_partial.draw opened its work folder in renders/ before anything had made it."""
    import look_partial
    seen = []

    def stop(*a, **k):
        seen.append(Path(k["dir"]).is_dir())
        raise RuntimeError("far enough")
    monkeypatch.setattr(look_partial.tempfile, "TemporaryDirectory", stop)
    with pytest.raises(RuntimeError):
        look_partial.draw(lab.project, lab.project / "fresh/one_whole.mp4", [], 30, {}, None, {})
    assert seen == [True]


def test_the_copy_is_no_video_of_its_own_in_the_metrics(lab):
    import run_state
    begin(lab)
    text = run_state.report(lab.home.parents[1]).read_text(encoding="utf8")
    assert "| one |" in text and "one-ahead" not in text


@pytest.mark.parametrize("name,text", [("raw/cut_review.json", '{"approved": "made in the copy"}'), ("raw/edl.json", '{"keeps": []}'), ("words.json", "[7]"), ("raw/new.json", "{}")])
def test_the_cut_and_its_approval_never_come_from_the_copy(lab, name, text):
    begin(lab)
    (lab.copy / name).write_text(text)
    before = state(lab.home)
    with pytest.raises(ahead.Refused, match="changed the cut, its approval or its word times: " + name):
        ahead.adopt(lab.project, "approved")
    assert state(lab.home) == before and lab.copy.is_dir()


@pytest.mark.parametrize("close", ["adopt", "drop"])
def test_files_no_list_knows_are_kept_aside(lab, close):
    begin(lab)
    (lab.copy / "RUN.md").write_text("his direction")
    (lab.copy / "evidence").mkdir()
    (lab.copy / "evidence/page.png").write_bytes(b"png")
    kept = getattr(ahead, close)(lab.project, "his words")[-1]
    assert (kept / "left/RUN.md").read_text() == "his direction" and (kept / "left/evidence/page.png").is_file()
    assert not (lab.home / "RUN.md").exists() and json.loads((kept / "record.json").read_text(encoding="utf8"))["left"] == ["RUN.md", "evidence/page.png"]


def test_a_picture_older_than_the_copy_is_not_called_checked(lab):
    out = begin(lab)
    whole(out)
    made = (out / "renders/one_whole.mp4").stat().st_mtime
    os.utime(out / "short.py", (made + 5, made + 5))
    _, checked, kept = ahead.adopt(lab.project, "approved")
    assert not checked and json.loads((kept / "record.json").read_text(encoding="utf8"))["changed_after_its_picture"] == ["v2/sky/short.py"]


def test_what_is_left_of_a_finished_copy_is_not_taken_for_one(lab, monkeypatch):
    begin(lab)
    with monkeypatch.context() as m:
        m.setattr(ahead.shutil, "rmtree", lambda *a, **k: None)     # something still had a file in it open
        ahead.adopt(lab.project, "approved")
    held = lab.copy.with_name("one-ahead.closing")
    assert held.is_dir()
    with pytest.raises(ahead.Refused, match="no provisional copy"):
        ahead.read(lab.copy)
    begin(lab)
    ahead.adopt(lab.project, "approved")
    assert not held.exists()


def test_a_late_write_into_a_closed_copy_is_named_and_not_a_copy(lab):
    begin(lab)
    ahead.adopt(lab.project, "approved")
    (lab.copy / "v2/sky/renders").mkdir(parents=True)
    (lab.copy / "v2/sky/renders/frames.json").write_text("{}")
    for call in (lambda: ahead.start(lab.project, lab.pilot), lambda: ahead.drop(lab.project, "no"), lambda: ahead.adopt(lab.project, "yes")):
        with pytest.raises(ahead.Refused, match="delete the folder"):
            call()
    assert (lab.copy / "v2/sky/renders/frames.json").is_file()


def test_a_program_at_work_in_the_copy_is_seen(lab, monkeypatch):
    pytest.importorskip("psutil")
    begin(lab)
    assert not ahead.working(lab.copy)
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", str(lab.copy / "v2/sky")])
    try:
        assert any(f"({p.pid})" in name for name in ahead.working(lab.copy))
        assert not ahead.working(lab.copy.with_name("two-ahead"))
        before = state(lab.home)
        monkeypatch.setattr(ahead, "os", types.SimpleNamespace(**{**vars(os), "name": "posix"}))     # there no system refuses the rename
        for call in (lambda: ahead.adopt(lab.project, "yes"), lambda: ahead.drop(lab.project, "no")):
            with pytest.raises(ahead.Refused, match="still working in"):
                call()
        assert state(lab.home) == before and ahead.is_ahead(lab.copy)
    finally:
        p.kill()
        p.wait()


def test_the_refusal_says_that_the_disk_is_nearly_full(lab, monkeypatch):
    monkeypatch.setattr(ahead.shutil, "disk_usage", lambda path: types.SimpleNamespace(free=15_000_000_000))
    with pytest.raises(ahead.Refused, match="less than 20 GB"):
        ahead.start(lab.project, lab.pilot)


def test_a_copy_that_was_cut_off_is_not_forgotten(lab):
    begin(lab)
    os.replace(lab.copy, lab.copy.with_name("one-ahead.closing"))
    with pytest.raises(ahead.Refused, match="was cut off"):
        ahead.start(lab.project, lab.pilot)
    assert not lab.copy.exists()


def test_code_that_names_the_copy_does_not_come_over(lab):
    out = begin(lab)
    (out / "short.py").write_text(FULL + "X = r'C:\\x\\work\\one-ahead\\shared\\a.png'\n")
    before = state(lab.home)
    with pytest.raises(ahead.Refused, match="names the copy's own folder"):
        ahead.adopt(lab.project, "approved")
    assert state(lab.home) == before and lab.copy.is_dir()
