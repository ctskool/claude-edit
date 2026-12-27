"""Preflight scheduling and quality gates. No paid services, active project or GPU."""
import importlib.util
from pathlib import Path
import shutil
import sys
from threading import Event
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(TOOLS), str(KIT)]
import edit_checks as checks
from edit_files import write_json
from edit_evidence import read


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


short = module("short_preflight", TOOLS / "beat_render/preflight.py")
episode = module("long_preflight", KIT / "preflight.py")


def test_overlapping_checks_wait_for_media_and_keep_their_exit_codes(tmp_path, monkeypatch):
    launched, finished = Event(), Event()

    def task(check, folder):
        if check.name == "layout":
            assert finished.is_set()
        elif check.name == "cues":
            launched.set()
            assert finished.wait(5)
        elif check.name == "clips":
            assert launched.wait(5)
            finished.set()
        log = folder / (check.name + ".log")
        log.write_text(check.name)
        return {"exit": 1 if check.name == "cues" else 0, "seconds": .2, "log": log.name}

    monkeypatch.setattr(checks, "perform", task)
    jobs = [checks.Check(k, [], tmp_path) for k in ("clips", "cues")]
    jobs.append(checks.Check("layout", [], tmp_path, after="clips"))
    result = checks.run(jobs, tmp_path)["checks"]
    assert result["cues"]["exit"] == 1 and result["layout"]["exit"] == 0


@pytest.mark.parametrize("serial", [False, True])
def test_failed_clip_blocks_layout_only(tmp_path, serial):
    ok = [sys.executable, "-c", "print('completed')"]
    fail = [sys.executable, "-c", "raise SystemExit(2)"]
    jobs = [checks.Check("clips", fail, tmp_path), checks.Check("joins", ok, tmp_path),
            checks.Check("layout", ok, tmp_path, after="clips")]
    results = checks.run(jobs, tmp_path, serial)["checks"]
    assert results["joins"]["exit"] == 0 and results["clips"]["exit"] == 2
    assert results["layout"]["skipped_after"] == "clips"
    assert not (tmp_path / "layout.log").exists()
    assert "completed" in (tmp_path / "joins.log").read_text()


def test_still_selection_preserves_chosen_order_and_covers_unseen_scenes(tmp_path):
    beats = [{"start_frame": 0, "end_frame": 60}, {"start_frame": 60, "end_frame": 90}]
    owners = [{"kind": "scene", "frames": [[0, 15], [20, 21]]}]
    times = checks.snapshot_times("1.2,0,1.20", 30, 90, beats, owners)
    assert times[:2] == ["1.2", "0"] and len(times) == 4
    assert {round(float(t) * 30) for t in times} == {36, 0, 74, 20}
    for bad in ("-1", "3", "inf", "nan", "1,,2"):
        with pytest.raises(ValueError):
            checks.snapshot_times(bad, 30, 90, beats)
    dest = tmp_path / "stills"
    dest.mkdir()
    assert not checks.complete_stills(tmp_path, times)
    edges = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x00IEND\xaeB\x60\x82"
    for name in times:
        (dest / f"at-{round(float(name), 3):g}s.png").write_bytes(edges)
    assert checks.complete_stills(tmp_path, times)
    log = tmp_path / "stills.log"
    for warning in ("video will appear black/stale", "frame may be missing them", "Fonts FAILED: Test",
                    "@hyperframes/engine unavailable"):
        log.write_text(warning)
        assert not checks.complete_stills(tmp_path, times)
    log.unlink()
    (dest / "at-0s.png").write_bytes(edges[:-3])
    assert not checks.complete_stills(tmp_path, times)


def test_still_just_before_cut_does_not_cover_next_beat_or_single_frame():
    beats = [{"start_frame": 0, "end_frame": 30}, {"start_frame": 30, "end_frame": 31},
             {"start_frame": 31, "end_frame": 32}]
    times = list(map(float, checks.snapshot_times(".9999", 30, 32, beats)))
    assert len(times) == 3 and times[0] == .9999
    assert 1 < times[1] < 31 / 30 <= times[2] < 32 / 30
    assert len({round(t, 3) for t in times}) == 3


def test_incomplete_source_lint_and_geometry_results_stay_visible():
    ok = dict(source=0, media=0, geometry=0, lint=0, stills=0)
    assert short.outcome(ok, True) == 0
    assert short.outcome(ok, False) == 4
    for failed in ("source", "lint"):
        assert short.outcome(dict(ok, **{failed: 1}), True) == 1
    for missing in ok:
        assert short.outcome(dict(ok, **{missing: 4}), True) == 4
    assert short.outcome(dict(ok, geometry=1), True) == 3
    assert short.outcome(dict(ok, source=3), True) == 3


def test_early_beat_feedback_is_scoped_and_cannot_become_a_review(tmp_path, monkeypatch):
    def execute(jobs, folder, serial):
        assert {j.name for j in jobs} == {"source", "geometry"}
        for job in jobs:
            assert job.args[job.args.index("--beats") + 1] == "a,b"
        return {"checks": {job.name: {"exit": 0} for job in jobs}}

    monkeypatch.setattr(checks, "run", execute)
    page = SimpleNamespace(root=tmp_path / "beat", project=tmp_path, map={"composition_rev": "demo"},
                           beats={"a": {}, "b": {}}, require_snapshot=lambda *_: None)
    assert short.check(page, "b,a", None, False) == 0
    for bad in ("", "a,", "c"):
        with pytest.raises(ValueError):
            short.check(page, bad, None, False)

    def changed(*_):
        raise short.renderer.Refused("page changed")
    page.require_snapshot = changed
    assert short.check(page, "b,a", None, False) == 4
    assert not (page.root / "current.json").exists()


@pytest.mark.parametrize("failure,code", [("", 0), ("missing cue", 1), ("missing media", 4), ("stale", 4),
                                           ("join", 1), ("layout", 1)])
def test_chapter_preflight_flags_missing_and_stale_measurements(tmp_path, monkeypatch, failure, code):
    home = tmp_path / "movie"
    full = home / "full"
    write_json(full / "tools/slices.json", [{"id": "intro", "frame0": 0, "frames": 60}])
    (full / "index.html").write_text("test")

    def execute(jobs, folder, serial):
        assert [j.name for j in jobs] == ["cues", "joins", "clips", "layout", "edges", "lines"]
        assert jobs[3].after == "clips" and "--preview-scenes" in jobs[3].args
        assert jobs[4].args[-1] == jobs[5].args[-1] == "intro"
        assert "--partial" in jobs[1].args
        if failure == "stale":
            (full / "index.html").write_text("edited")
        (folder / "cues.log").write_text("01-test.mjs MISSING caption" if failure == "missing cue" else "")
        (folder / "edges.log").write_text("look intro: its last 1 frame\nedges: 1 to look at")
        (folder / "lines.log").write_text("look intro: a bright line 14 px wide in the recording along the right edge; end the crop at x 3810\nedge lines: 1 to look at")
        write_json(folder / "layout.json", {"samples": 4, "rows": [],
                                            "missing_media": ["lost"] if failure == "missing media" else []})
        return {"checks": {j.name: {"exit": int(failure == j.name.rstrip("s"))} for j in jobs}}

    monkeypatch.setattr(checks, "run", execute)
    assert episode.main([str(home), "--partial", "--scenes", "intro"]) == code
    (log,) = (home / "checks").glob("preflight-*/preflight.json")
    assert read(log)["partial"] and read(log)["scenes"] == ["intro"] and read(log)["exit"] == code
    assert read(log)["edges"] == ["look intro: its last 1 frame"]       # advice: it never changes the code
    line = "intro: a bright line 14 px wide in the recording along the right edge; end the crop at x 3810"
    assert line in read(log)["scene_times"]["look"] and [i["text"] for i in read(log)["answer"]] == [line]       # the writer answers it
    for bad in ("missing", "intro,", "../elsewhere"):
        with pytest.raises(ValueError):
            episode.main([str(home), "--scenes", bad])


def test_isolated_feedback_prepares_only_required_clips_and_keeps_custom_builders(tmp_path):
    project = tmp_path / "full"
    (project / "tools").mkdir(parents=True)
    (project / "compositions").mkdir()
    local = project / "tools/make_clips.py"
    shutil.copyfile(KIT / "tools/make_clips.py", local)
    (project / "index.html").write_text('<video src="assets/face.mp4"></video>')
    for name in ("one", "two"):
        (project / f"compositions/{name}.html").write_text(f'<video src="assets/clips/{name}.mp4"></video>')
    cmd = episode.clip_command(project, {"one"})
    assert cmd[cmd.index("--preview-files") + 1:] == ["assets/clips/one.mp4"]
    assert "--preview-files" not in episode.clip_command(project, set())
    local.write_text("# customized")
    assert episode.clip_command(project, {"one"})[-2:] == [local, "--all"]


@pytest.mark.parametrize("serial, failure, code", [
    (False, "", 0), (True, "layout", 1), (False, "stale", 4), (True, "incomplete", 4)
])
def test_look_preflight_checks_a_single_build_without_starting_the_player(tmp_path, monkeypatch, serial,
                                                                         failure, code):
    import look_player
    monkeypatch.setattr(look_player, "ROOT", tmp_path)
    write_json(tmp_path / "node_modules/hyperframes/package.json", {"version": "0.9.13"})
    out = tmp_path / "work/example/v2/sky"
    out.mkdir(parents=True)
    page = out / "index.html"
    page.write_text("current build")
    spec = SimpleNamespace(BEATS=[0, 1, 2], END=3)

    def execute(jobs, folder, sequential):
        assert sequential == serial and [j.name for j in jobs] == ["layout", "stills"]
        assert all(j.cwd == out for j in jobs) and jobs[0].args[-1] == "check"
        if failure == "stale":
            page.write_text("another build")
        return {"checks": {j.name: {"exit": int(j.name == failure)} for j in jobs}}

    monkeypatch.setattr(checks, "run", execute)
    monkeypatch.setattr(checks, "complete_stills", lambda *_: failure != "incomplete")
    assert look_player.preflight(spec, out, [".12", "1.6"] + (["--serial"] if serial else [])) == code
    root = out.parents[1] / "beat"
    (report,) = (root / "checks").glob("preflight-*/preflight.json")
    saved = read(report)
    assert saved["times"][:2] == ["0.12", "1.6"] and len(saved["times"]) == len(saved["beats"]) == 3
    assert saved["exit"] == code and not (root / "current.json").exists()
    spec.BEATS = [.01, 1]
    with pytest.raises(ValueError, match="opening"):
        look_player.preflight(spec, out, [])
    spec.BEATS = [0, 1, 1.002]
    with pytest.raises(SystemExit, match="empty beat"):
        look_player.preflight(spec, out, [])
