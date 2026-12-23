"""Prep orchestration and integrity. A tiny in-process encoder stands in for x264.
The full-size, independently cold process comparison is recorded in docs/v3/prep.md.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cut_binding as cb
import prep_source as ps
from edit_files import write_json


@pytest.fixture
def cut(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="prep-v3-") as folder:
        root = Path(folder).resolve()
        work, raw = root / "work", root / "raw"
        raw.mkdir()
        video, cam = raw / "cut.mp4", raw / "cam_cut.mp4"
        edit = {"keeps": [[0, 30]], "dur": 1.0}
        write_json(raw / "edl.json", edit)
        write_json(raw / "cut_words.json", [["ready", .0, .6, 0]])
        write_json(raw / "rendered.json", {**edit, "draft": True, "reviewed": False})
        video.write_bytes(b"split-1")
        cam.write_bytes(b"camera1")
        runs, analyses = [], []

        def analyze(a, camera):
            analyses.append(camera)
            meta = {"width": 1080, "height": 1920, "face_top_px": 998, "face_region": [1080, 922],
                    "face_retime": None if a.no_retime else "face_map.json", "duration": 1.0, "source": a.video}
            if camera:
                meta["camera_crops"] = {"half": "2530:2160:626:0", "full": "1214:2160:1284:0", "wide": "3840:2160:0:0"}
            return meta

        def encode(args):
            if args[0] == "ffmpeg":
                output = Path(args[-1])
                runs.append((output.name, args[args.index("-vf") + 1] if "-vf" in args else None))
                output.write_bytes(video.read_bytes() + output.name.encode())
                return
            source = Path(args[2])
            data = source.read_bytes()
            fmap = Path(args[args.index("--map") + 1])
            reuse = "--reuse" in args
            if reuse:
                assert cb.object_at(fmap)["frames"] == data.hex()
            else:
                write_json(fmap, {"src": str(source), "frames": data.hex()})
            for i, flag in enumerate(args):
                if flag == "--out":
                    out = Path(args[i + 1])
                    runs.append((out.name, reuse))
                    out.write_bytes(data + out.name.encode())

        def run(*args):
            return ps.main([str(video), str(work), "--face-top", ".52", *args])

        monkeypatch.setattr(ps, "run", encode)
        monkeypatch.setattr(ps, "analyze", analyze)
        monkeypatch.setenv("FACE_RETIME_SHARED_DECODE", "1")                     # its default is off outside Windows
        yield SimpleNamespace(work=work, raw=raw, assets=work / "assets", runs=runs, analyses=analyses,
                              video=video, cam=cam, edit=edit, run=run, encode=encode,
                              wait=lambda stage: ps.main(["--wait", stage, str(work)]))


def test_cold_half_then_extend_without_retouching_prior_outputs(cut):
    c = cut
    assert c.run("--wait-draft", "--needed", "half") == 0
    assert [n for n, _ in c.runs] == [ps.VOICE, ps.HALF]
    assert c.wait("half") == 0
    assert c.wait("all") == c.wait("4k") == c.wait("full") == c.wait("wide") == 2
    state = ps.load_state(c.work)
    assert state["cut"] == "draft" and state["plan"] == ps.requested("all", True)
    prior = [c.assets / ps.HALF, c.assets / ps.VOICE, c.work / "face_map.json",
             c.work / "metadata.json", c.work / "transcript.json"]
    stamps = {p: (p.stat().st_mtime_ns, cb.sha(p)) for p in prior}
    write_json(c.raw / "rendered.json", {**c.edit, "reviewed": True})
    c.run("--needed", "half")
    assert ps.load_state(c.work)["cut"] == "approved"
    c.run("--needed", "4k,full")
    assert c.wait("4k,full") == 0 and c.wait("all") == 2
    c.run()   # legacy command is still all
    assert c.wait("all") == c.wait("wide") == 0
    assert c.analyses == [True]
    assert c.runs[1:] == [(ps.HALF, False), (ps.FOUR, True), (ps.FULL, True), (ps.WIDE, True)]
    assert all((p.stat().st_mtime_ns, cb.sha(p)) == stamps[p] for p in prior)
    assert cb.object_at(c.work / "face_map.json")["src"] == str(c.cam)
    c.run()
    assert len(c.runs) == 5


def test_default_all_and_links_across_changed_camera_then_late_extension(cut, monkeypatch):
    c = cut
    monkeypatch.setenv("FACE_RETIME_SHARED_DECODE", "1")
    c.run()
    assert c.wait("all") == 0
    assert [n for n, _ in c.runs] == [ps.VOICE, ps.HALF, ps.FOUR, ps.FULL, ps.WIDE]
    project = c.work / "v2" / "editorial" / "assets"
    project.mkdir(parents=True)
    for name, _ in c.runs:
        os.link(c.assets / name, project / name)
    fallback = c.work / "v2" / "copied" / "assets" / ps.HALF
    fallback.parent.mkdir(parents=True)
    fallback.write_bytes((c.assets / ps.HALF).read_bytes())
    manual = c.work / "v2" / "manual" / "assets" / ps.HALF
    manual.parent.mkdir(parents=True)
    manual.write_bytes(b"manual")
    c.cam.write_bytes(b"camera2")  # unchanged source name and size
    assert c.wait("half") == 3
    c.run("--needed", "half")
    assert c.wait("half") == 0 and c.wait("all") == 2
    assert c.runs[-1] == (ps.HALF, False)
    assert (project / ps.HALF).read_bytes().startswith(b"camera2")
    for name in (ps.VOICE, ps.HALF):
        assert (project / name).samefile(c.assets / name)
    for name in (ps.FOUR, ps.FULL, ps.WIDE):
        assert not (project / name).exists() and not (c.assets / name).exists()
    c.run("--needed", "full")
    assert (project / ps.FULL).samefile(c.assets / ps.FULL)
    assert (project / ps.FULL).read_bytes().startswith(b"camera2")
    assert manual.read_bytes() == b"manual"
    assert fallback.read_bytes() == (c.assets / ps.HALF).read_bytes()
    assert len(list(c.work.glob("previous-prep-*/face_full.mp4"))) == 1


def test_output_integrity_includes_voice_metadata_map_and_spine_words(cut):
    c = cut
    c.run("--needed", "half")
    for path in [c.assets / ps.HALF, c.assets / ps.VOICE, c.work / "metadata.json",
                 c.work / "face_map.json", c.work / "transcript.json"]:
        before = path.read_bytes()
        path.write_bytes(b"?" * len(before))
        assert c.wait("half") == 2
        c.run("--needed", "half")
        assert c.wait("half") == 0
        assert path.read_bytes() == before
    assert c.runs[-1] == (ps.HALF, False)
    write_json(c.raw / "cut_words.json", [["again", .0, .6, 0]])
    assert c.wait("half") == 3


def test_a_reused_process_id_without_a_lock_is_not_a_writer(cut):
    c = cut
    c.run("--needed", "half")
    state = ps.load_state(c.work)
    state["pid"] = os.getpid()
    ps.save_state(c.work, state)
    assert not ps.writer_active(c.work, state)
    assert c.wait("all") == 2


def test_never_follows_a_stale_absolute_project_link(cut):
    c = cut
    c.run("--needed", "half")
    foreign = c.work.parent / "old" / "v2" / "editorial" / "assets" / ps.HALF
    foreign.parent.mkdir(parents=True)
    state = ps.load_state(c.work)
    state["relink"][ps.HALF] = [str(foreign)]
    ps.save_state(c.work, state)
    with pytest.raises(ValueError, match="foreign project link"):
        c.run("--needed", "half")
    assert not foreign.exists()


def test_empty_encoder_output_and_unreadable_journal_fail_closed(cut, monkeypatch):
    c = cut
    c.run("--needed", "half")
    digest = cb.sha(c.assets / ps.HALF)

    def empty(args):
        c.encode(args)
        Path(args[-1]).write_bytes(b"")

    monkeypatch.setattr(ps, "run", empty)
    with pytest.raises(ValueError, match="empty prep output"):
        c.run("--needed", "4k")
    assert c.wait("4k") == 2 and c.wait("half") == 0
    state = c.assets / "prep.json"
    state.write_bytes(b"{")
    with pytest.raises(ValueError, match="cannot read"):
        c.run("--needed", "half")
    assert state.read_bytes() == b"{" and cb.sha(c.assets / ps.HALF) == digest


def test_source_replaced_mid_encode_does_not_publish(cut, monkeypatch):
    c = cut
    c.run("--needed", "half")
    prior = cb.sha(c.assets / ps.HALF)

    def replace(args):
        c.encode(args)
        c.cam.write_bytes(b"camera3")

    monkeypatch.setattr(ps, "run", replace)
    with pytest.raises(ValueError, match="cut changed"):
        c.run("--needed", "4k")
    assert not (c.assets / ps.FOUR).exists() and cb.sha(c.assets / ps.HALF) == prior
    assert c.wait("half") == 3 and ps.load_state(c.work)["pid"] is None
    monkeypatch.setattr(ps, "run", c.encode)
    c.run("--needed", "4k")
    assert c.wait("4k") == 0
    assert (c.assets / ps.FOUR).read_bytes().startswith(b"camera3")


def test_no_camera_legacy_filter_paths_and_transcript_resume(cut):
    c = cut
    c.cam.unlink()
    c.run("--no-retime", "--no-transcribe", "--needed", "full")
    assert c.wait("full") == 0 and c.wait("all") == 2
    assert c.runs == [(ps.VOICE, None), (ps.HALF, "crop=1080:922:0:998,scale=1280:-2,fps=30"),
                      (ps.FULL, "crop=518:922:281:998,scale=1080:1920,fps=30")]
    assert not (c.work / "transcript.json").exists()
    c.run("--no-retime")
    assert c.wait("all") == 0 and c.wait("wide") == 2
    assert len(c.runs) == 4 and c.runs[-1] == (ps.FOUR, "crop=1080:922:0:998,fps=30")
    assert cb.object_at(c.work / "transcript.json")["text"] == "Ready"
    with pytest.raises(ValueError, match="clean camera"):
        c.run("--needed", "wide")
    with pytest.raises(ValueError, match="comma-separated"):
        c.run("--needed", "ful")
    c.cam.write_bytes(b"camera1")
    assert c.wait("half") == 3  # automatic camera appeared


def test_draft_and_ready_share_current_render_checks(cut, monkeypatch):
    c = cut
    write_json(c.raw / "session.json", {"session": "test"})
    write_json(c.raw / "words.json", [["ready", 0, .6]])
    (c.raw / "a48.wav").write_bytes(b"voice")
    write_json(c.raw / "cuts.json", [])
    edit = {**c.edit, "inputs": cb.inputs(c.raw)}
    with pytest.raises(ValueError, match="cut words or joins changed"):
        cb.validate_cut(c.raw, edit)
    edit["timings"] = cb.detail_id(cb.read(c.raw / "cut_words.json"), [])
    write_json(c.raw / "edl.json", edit)
    stale = {**edit, "draft": True, "outputs": {n: cb.record_output(c.raw / n) for n in ("cut.mp4", "cam_cut.mp4")}}
    write_json(c.raw / "rendered.json", {**stale, "inputs": "previous"})
    with pytest.raises(ValueError, match="incomplete or stale"):
        c.run("--needed", "half")
    waits = []

    def resume(_):
        assert not waits
        waits.append(True)
        write_json(c.raw / "rendered.json", stale)

    monkeypatch.setattr(ps.time, "sleep", resume)
    c.run("--wait-draft", "--needed", "half")
    assert waits and c.wait("half") == 0
    write_json(c.raw / "drops.json", {"words": [[0, 0]]})
    assert c.wait("half") == 3
    with pytest.raises(ValueError, match="incomplete or stale"):
        c.run("--needed", "half")


def test_one_writer_releases_half_before_all_and_second_reuses_it(cut, monkeypatch):
    c = cut
    started, resume = threading.Event(), threading.Event()

    def slow(args):
        if any(str(x).endswith(ps.FOUR) for x in args):   # the 4K file shares its decode with the ones after it
            started.set()
            assert resume.wait(timeout=8)
        c.encode(args)

    monkeypatch.setattr(ps, "run", slow)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(c.run)
        assert started.wait(timeout=8)
        second = pool.submit(c.run, "--needed", "full")
        try:
            assert c.wait("half") == 0 and not second.done()
        finally:
            resume.set()
        assert first.result(timeout=8) == second.result(timeout=8) == 0
    assert [n for n, _ in c.runs] == [ps.VOICE, ps.HALF, ps.FOUR, ps.FULL, ps.WIDE]
    assert c.wait("4k,full") == 0


def test_portrait_camera_uses_whole_take_for_full_and_head_window_for_half(monkeypatch):
    args = SimpleNamespace(video="selfie.mp4", face_top=.15, face_bottom=.63,
                           no_retime=False, full_source=True)
    monkeypatch.setattr(ps, "probe", lambda _p: dict(width=1080, height=1920))
    meta = ps.analyze(args, False)
    jobs = {k: crop for k, crop, _ in ps.face_jobs(meta)}
    assert jobs[ps.HALF] == jobs[ps.FOUR] == "1080:920:0:288"
    assert jobs[ps.FULL] == "1080:1920:0:0"
    args.full_source = False
    ordinary = {k: crop for k, crop, _ in ps.face_jobs(ps.analyze(args, False))}
    assert ordinary[ps.HALF] == jobs[ps.HALF] and ordinary[ps.FULL] != jobs[ps.FULL]


@pytest.mark.parametrize("w,h", [(1920, 1080), (320, 640), (1081, 1920)])
def test_full_source_refuses_non_portrait_takes_and_camera_overrides(monkeypatch, w, h):
    args = SimpleNamespace(video="split.mp4", face_top=.15, face_bottom=.63,
                           no_retime=False, full_source=True)
    monkeypatch.setattr(ps, "probe", lambda _p: dict(width=w, height=h))
    with pytest.raises(ValueError, match="9:16 portrait"):
        ps.analyze(args, False)
    with pytest.raises(SystemExit):
        ps.main(["take.mp4", "unused", "--full-source", "--camera", "unrelated.mp4"])


def test_full_source_is_bound_to_the_crop_settings(cut):
    cut.run("--needed", "half", "--no-camera")
    first = ps.load_state(cut.work)
    cut.run("--needed", "half", "--full-source")
    second = ps.load_state(cut.work)
    assert second["args"]["full_source"] and not second["args"]["camera"]
    assert second["input_id"] != first["input_id"]
    calls = len(cut.runs)
    cut.run("--needed", "half", "--full-source")
    assert len(cut.runs) == calls


@pytest.mark.parametrize("switch,needed,groups", [
    ("1", ("--needed", "4k"), [[ps.HALF, ps.FOUR]]),                               # a Sky short waits for the 4K file: one decode
    ("1", (), [[ps.HALF], [ps.FOUR, ps.FULL, ps.WIDE]]),                           # a kit starts on the half: it still comes first
    ("0", ("--needed", "4k"), [[ps.HALF], [ps.FOUR]]),                              # the old way, asked for by name
])
def test_files_that_share_one_decode(cut, monkeypatch, switch, needed, groups):
    calls = []

    def count(args):
        if args[0] != "ffmpeg":
            calls.append([Path(args[i + 1]).name for i, x in enumerate(args) if x == "--out"])
        return cut.encode(args)
    monkeypatch.setattr(ps, "run", count)
    monkeypatch.setenv("FACE_RETIME_SHARED_DECODE", switch)
    cut.run(*needed)
    assert calls == groups
    assert cut.wait("4k" if needed else "all") == 0
