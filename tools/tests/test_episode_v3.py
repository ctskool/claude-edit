"""Exercise the real Charcoal writer handoff without a host or private footage."""
import base64
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import assemble_chapters
import chapter_scope
import doctor
import edit_evidence
import joins_check
import layout_gate
import long_evidence
import project
import run_state
import scene_still
import storyboard
import writers


def save(path, item):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(item), encoding="utf8")


def build(folder, *options, success=True):
    p = subprocess.run(["node", "tools/build.mjs", *options], cwd=folder, text=True,
                       encoding="utf8", capture_output=True)
    assert (p.returncode == 0) == success, (p.stdout, p.stderr)
    return p


@pytest.fixture
def episode(tmp_path):
    h = tmp_path / "work/episode"
    f = h / "full"
    shutil.copytree(KIT / "tools", f / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (f / "compositions").mkdir()
    (f / "tools/sections").mkdir(exist_ok=True)
    save(f / "tools/video.json", {"id": h.name, "fps": 30, "end0": 12,
                                   "face": {"radius": 113}, "series": {"label": "part", "count": 4}})
    save(f / "tools/retime.json", [[1.5, 1]])
    words = [["Begin", 0.0, .3, 0], ["Continue", 4.1, 4.5, 1], ["End", 12, 12.3, 2]]
    save(f / "assets/words.json", words)
    save(h / "raw/cut_words.json", words)
    save(h / "raw/edl.json", {"fps": 30, "keeps": [[0, 120], [150, 240], [270, 360], [390, 480]]})
    save(h / "raw/cuts.json", [{"t": t, "big": True} for t in (4, 7, 10)])
    for j, name in enumerate(("enter", "look", "hold", "exit")):
        a, b = j * 3, (j + 1) * 3
        (f / f"tools/sections/{j:02}-{name}.mjs").write_text(
            'import { face, scene } from "../kit.mjs";\n'
            f'face({a},"right",0); scene("{name}",{a},{b},'
            '{html:"<div>Read this</div>", tl:()=>"", exit:false});\n', encoding="utf8")
    (h / "BUILD-BRIEF.md").write_text("Private direction. Keep the discovery for the demo.")
    return h


def test_parallel_owners_nonadjacent_timing_and_global_proof(episode):
    h = episode
    f = h / "full"
    build(f)
    original = edit_evidence.long_sources(h)
    before = (f / "tools/slices.json").read_bytes()
    slots = writers.prepare(h, ["A=00-enter,02-hold", "B=01-look,03-exit"], copy_assets=True)
    for key, d in slots.items():
        ids = "00,02" if key == "A" else "01,03"
        assert not (d / "tools/slices.json").exists()
        assert not (d / "tools/sections.json").exists()
        assert not (d / "assets/words.json").samefile(f / "assets/words.json")
        assert sorted(p.stem[:2] for p in (d / "tools/sections").iterdir()) == ids.split(",")
        build(d, "--sections=" + ids)
        assert not (d / "tools/slices.json").exists()
        assert joins_check.main([str(h), "--writer", key]) == 0
    a = joins_check.check(h, writer="A")
    b = joins_check.check(h, writer="B")
    assert a["windows"] == [[0, 120], [210, 300]] and a["joins"] == 1
    assert b["windows"] == [[120, 210], [300, 390]] and b["joins"] == 2
    assert a["frames"] + b["frames"] == joins_check.check(h)["frames"] == 390
    assert a["joins"] + b["joins"] == joins_check.check(h)["joins"] == 3
    assert (f / "tools/slices.json").read_bytes() == before
    assert edit_evidence.long_sources(h) == original
    for path in (slots["B"], f):
        samples = layout_gate.sample_times(chapter_scope.current_slices(path), {"exit"})
        assert samples[0] == ("exit", 10.5)
        assert all(10 <= t < 13 for _, t in samples)
    assert 'src="assets/vendor/gsap.min.js"' in (f / "index.html").read_text(encoding="utf8")


def test_selection_never_replaces_a_full_check_and_failed_build_is_stale(episode):
    f = episode / "full"
    build(f)
    save(f / "tools/clips.json", [{"id": "full-only"}])
    before = edit_evidence.long_sources(episode)
    full_map = (f / "tools/slices.json").read_bytes()
    build(f, "--sections=01")
    assert (f / "tools/slices.json").read_bytes() == full_map
    assert edit_evidence.long_sources(episode) == before
    assert [s["id"] for s in chapter_scope.current_slices(f)] == ["look"]
    for pilot in [False, True]:
        with pytest.raises(ValueError, match="selected sections"):
            joins_check.check(episode, partial=pilot)
    build(f, "--sections=01,08", success=False)
    with pytest.raises(ValueError):
        chapter_scope.current_slices(f)
    build(f)
    assert not chapter_scope.is_selection(f)
    assert len(chapter_scope.current_slices(f)) == 4
    assert json.loads((f / "tools/clips.json").read_bytes()) == []


def test_chapter_still_binds_bytes_without_invalidating_other_pictures(episode, capsys):
    full = episode / "full"
    save(episode / "run.json", {"id": episode.name, "editor": {"version": 3, "format": "long"}})
    source = ROOT / "templates/ivory/build_kit/looks/collage/assets/vox/torn-strip.png"
    chapter = full / "tools/sections/01-look.mjs"
    original = chapter.read_text()

    def keys():
        build(full)
        rows = chapter_scope.current_slices(full)
        long_evidence.bind_cache(episode, long_evidence.media(episode), rows)
        return {r["id"]: (r["key"], r["pg"]["pkey"]) for r in rows}

    before = keys()
    scene_still.main([str(episode), str(source)])
    printed = capsys.readouterr()
    assert not printed.err
    dest = scene_still.pack(episode, source)
    assert dest.name in printed.out
    assert chapter.read_text() == original
    assert keys() == before
    url = json.loads(dest.read_bytes())
    assert url.startswith("data:image/png;base64,")
    assert base64.b64decode(url.split(",")[1]) == source.read_bytes()
    assert dest.relative_to(full).as_posix() in edit_evidence.long_build_sources(episode)
    chapter.write_text(printed.out + original.replace('"<div>Read this</div>"', '`<img src="${still}">`'))
    after = keys()
    assert {k for k in before if before[k] != after[k]} == {"look"}
    assert all(x != y for x, y in zip(before["look"], after["look"]))
    assert url in (full / "compositions/look.html").read_text(encoding="utf8")
    slot = writers.prepare(episode, ["A=01-look"], copy_assets=True)["A"]
    build(slot, "--sections=01")
    assert url in (slot / "compositions/look.html").read_text(encoding="utf8")
    bound = edit_evidence.long_sources(episode)
    dest.write_text('"changed"')
    assert edit_evidence.long_sources(episode) != bound
    with pytest.raises(ValueError, match="Preserving"):
        scene_still.pack(episode, source)
    assert dest.read_text() == '"changed"'


def test_still_import_warns_about_edits_inside_shared_assets(episode, capsys):
    save(episode / "run.json", {"editor": {"version": 3}})
    src = episode / "full/assets/image.png"
    shutil.copyfile(ROOT / "templates/ivory/build_kit/looks/collage/assets/vox/torn-strip.png", src)
    scene_still.main([str(episode), str(src)])
    result = capsys.readouterr()
    assert "shared cache" in result.err and result.out.startswith("import still")


def test_still_package_requires_working_v3_project_and_picture(episode):
    with pytest.raises(ValueError, match="working V3"):
        scene_still.pack(episode, episode / "BUILD-BRIEF.md")
    save(episode / "run.json", {"editor": {"version": 3}})
    with pytest.raises(OSError):
        scene_still.pack(episode, episode / "BUILD-BRIEF.md")
    assert not (episode / "full/tools/scene-stills").exists()


@pytest.mark.parametrize("sections", [(), ("--sections=01,03",)])
def test_isolated_preview_keeps_selected_timing_and_owns_its_media(episode, sections):
    full = episode / "full"
    build(full, *sections)
    wanted = {"exit", "look"}
    for name in ("face.mp4", "voice.m4a", "vendor/gsap.min.js", "clips/unused.mp4"):
        path = full / "assets" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"private test media")
    rows = chapter_scope.current_slices(full)
    page = (full / "index.html").read_bytes()
    dst = episode / "preview"
    layout_gate.preview_copy(full, dst, rows, wanted)
    preview = (dst / "index.html").read_text(encoding="utf8")
    assert layout_gate.HOST.findall(preview) == ["look", "exit"]
    assert {p.stem for p in (dst / "compositions").glob("*")} == wanted
    assert 'src="outputs/assets/face.mp4"' in preview
    assert 'src="outputs/assets/voice.m4a"' in preview
    assert 'src="assets/vendor/gsap.min.js"' in preview
    assert (dst / "assets/vendor/gsap.min.js").exists()
    assert not list(dst.rglob("unused.mp4"))
    assert not (dst / "outputs/assets/face.mp4").samefile(full / "assets/face.mp4")
    assert (full / "index.html").read_bytes() == page
    assert chapter_scope.current_slices(full) == rows
    assert layout_gate.sample_times(rows, wanted)[0] == ("look", 4.5)


def test_preview_rejects_stale_hosts_or_missing_media(episode):
    full = episode / "full"
    build(full)
    rows = chapter_scope.current_slices(full)
    dst = episode / "preview"
    with pytest.raises(ValueError, match="hosts"):
        layout_gate.preview_copy(full, dst, rows[::-1], {"look"})
    with pytest.raises(ValueError, match="clock"):
        layout_gate.preview_copy(full, dst, [{**r, "end": r["end"] + 1} for r in rows], {"look"})
    with pytest.raises(ValueError, match="media"):
        layout_gate.preview_copy(full, dst, rows, {"look"})
    (full / "compositions/look.html").write_text('<div data-composition-src="child.html"></div>')
    with pytest.raises(ValueError, match="Nested"):
        layout_gate.preview_copy(full, dst, rows, {"look"})


def test_preview_runs_both_checks_and_distinguishes_full_report(episode, monkeypatch):
    full = episode / "full"
    build(full)
    (full / "assets/face.mp4").write_bytes(b"camera")
    (full / "assets/voice.m4a").write_bytes(b"voice")
    calls = {}
    monkeypatch.setenv("CLAUDE_EDIT_LAYOUT_SPLIT", "0")          # the ordinary route; test_layout_shards.py has the split one

    def check(folder, times, end, start=0):
        calls["check"] = (folder, times, start, end)
        return {"browserSkipped": False, "layout": {"samples": times, "truncated": False, "findings": []},
                "runtime": {"ok": True, "findings": []}}

    def audit(folder, times):
        calls["audit"] = (folder, times)
        return {"samples": len(times), "errors": [], "failed_requests": [],
                "findings": [{"host": "look", "time": t, "code": "text_cut", "selector": "#label",
                              "text": "Cut"} for t in times]}

    monkeypatch.setattr(layout_gate, "run_check", check)
    monkeypatch.setattr(layout_gate, "run_audit", audit)
    report = episode / "result.json"
    rows = chapter_scope.current_slices(full)
    times = sorted({t for _, t in layout_gate.sample_times(rows, {"look"})})
    for option in ("--preview-scenes", "--scenes"):
        monkeypatch.setattr(sys, "argv", ["layout", str(episode), option, "look", "--json", str(report)])
        with pytest.raises(SystemExit) as result:
            layout_gate.main()
        assert result.value.code == 1
        data = json.loads(report.read_bytes())
        assert data["samples"] == len(times) and data["rows"][0]["fail"]
        isolated = option == "--preview-scenes"
        assert ("scope" in data) == isolated
        if isolated:
            assert data["scope"] == "isolated-preview" and data["scenes"] == ["look"]
        assert calls["check"][1] == calls["audit"][1] == times
        assert calls["check"][2:] == ((3.95, 7.05) if isolated else (0, 13))
        assert (calls["check"][0] != calls["audit"][0]) == isolated
        assert all(not call[0].exists() for call in calls.values())
    for args in (["--no-audit"], ["--scenes", "look"]):
        monkeypatch.setattr(sys, "argv", ["layout", str(episode), "--preview-scenes", "look", *args])
        with pytest.raises(SystemExit) as result:
            layout_gate.main()
        assert result.value.code == 2


@pytest.mark.parametrize("bad", ["browser", "truncated", "missing", "audit", "request", "pageerror", "runtime", "fields"])
def test_incomplete_preview_never_passes(tmp_path, monkeypatch, bad):
    layout = {"samples": [1.0], "truncated": False, "findings": []}
    report = {"browserSkipped": False, "layout": layout, "runtime": {"ok": True, "findings": []}}
    audit = {"samples": 1, "errors": [], "failed_requests": [], "findings": []}
    if bad == "browser":
        report["browserSkipped"] = True
    if bad == "truncated":
        layout["truncated"] = True
    if bad == "missing":
        layout["samples"] = []
    if bad == "audit":
        audit["samples"] = 0
    if bad == "request":
        report["runtime"]["findings"].append({"code": "http_error"})
    if bad == "pageerror":
        audit["errors"].append("bad script")
    if bad == "runtime":
        report["runtime"]["ok"] = False
    if bad == "fields":
        del audit["findings"]
    monkeypatch.setattr(layout_gate, "run_check", lambda *_: report)
    monkeypatch.setattr(layout_gate, "run_audit", lambda *_: audit)
    with pytest.raises(ValueError, match="Incomplete preview"):
        layout_gate.preview_checks(tmp_path, [1.0], [{"id": "look", "start": 0, "end": 2}], {"look"}, 2)


def test_staged_copy_detects_conflict_but_updated_direction_is_advisory(episode, capsys):
    h = episode
    slot = writers.prepare(h, ["A=01-look"], copy_assets=True)["A"]
    build(slot, "--sections=01")
    (h / "BUILD-BRIEF.md").write_text("A changed promise.")
    assert joins_check.check(h, writer="A")["joins"] == 1
    assert "Direction changed" in capsys.readouterr().err
    rel = "tools/sections/01-look.mjs"
    (slot / rel).write_text((slot / rel).read_text() + "// new scene\n")
    with pytest.raises(ValueError, match="stale chapter"):
        chapter_scope.current_slices(slot)
    build(slot, "--sections=01")
    (h / "full" / rel).write_text("// Hand edit by the lead")
    with pytest.raises(ValueError, match="changed in full"):
        joins_check.check(h, writer="A")
    shutil.copy2(slot / rel, h / "full" / rel)
    assert joins_check.check(h, writer="A")["frames"] == 90
    save(h / "full/tools/retime.json", [])
    with pytest.raises(ValueError, match="retime"):
        joins_check.check(h, writer="A")


def test_stale_page_input_or_different_words_cannot_claim_local_checks(episode):
    h = episode
    d = writers.prepare(h, ["B=02-hold"], copy_assets=True)["B"]
    build(d, "--sections=02")
    (d / "compositions/hold.html").write_text("changed")
    with pytest.raises(ValueError, match="hold.html"):
        joins_check.check(h, writer="B")
    build(d, "--sections=02")
    save(h / "raw/cut_words.json", [["Changed", 0.0, .2, 0]])
    with pytest.raises(ValueError, match="draft words"):
        joins_check.check(h, writer="B")
    save(d / "assets/words.json", [])
    with pytest.raises(ValueError, match="words.json"):
        joins_check.check(h, writer="B")
    assert joins_check.main([str(h), "--writer", "../full"]) == 2


@pytest.mark.parametrize("bad", ["B=00-enter", "B=00-different", "B=1", "B=02-../out", "../B=02-s", "a=02-hold"])
def test_invalid_assignment_aborts_before_any_writer_is_created(episode, bad):
    with pytest.raises(ValueError):
        writers.prepare(episode, ["A=00-enter", bad], copy_assets=True)
    assert not list(episode.glob("full-*"))


def test_copy_is_additive_and_accepts_unwritten_chapters(episode):
    h = episode
    slots = writers.prepare(h, ["X=04-new"], copy_assets=True)
    assert not list((slots["X"] / "tools/sections").iterdir())
    with pytest.raises(ValueError, match="preserving"):
        writers.prepare(h, ["Y=03-exit", "X=04-new"], copy_assets=True)
    assert not (h / "full-Y").exists()
    with pytest.raises(ValueError, match="current name"):
        writers.prepare(h, ["Y=03-wrong"], copy_assets=True)
    assert not (h / "full-Y").exists()


def test_gap_inside_one_chapter_is_not_a_boundary_between_writers(episode):
    d = writers.prepare(episode, ["A=01-look"], copy_assets=True)["A"]
    (d / "tools/sections/01-look.mjs").write_text(
        'import {face,fullFace} from "../kit.mjs"; face(3,"off",0);'
        'fullFace("before",3,4); fullFace("after",5,6);')
    assert "gap inside" in build(d, "--sections=01", success=False).stderr
    for opt in ("--sections=", "--sections=,01", "--sections=01,"):
        build(d, opt, success=False)


def test_long_resume_surfaces_only_the_project_brief(episode):
    h = episode
    state = run_state.init_run(h.parents[1], h.name, template="charcoal", editor={"version": 3, "format": "long"})
    assert str(h / "BUILD-BRIEF.md") in project.inspect_project(h.parents[1], h.name)["handoff"]
    save(h / "run.json", {**state, "template": "ivory", "editor": {"version": 3, "format": "short"}})
    assert str(h / "BUILD-BRIEF.md") not in project.inspect_project(h.parents[1], h.name)["handoff"]


def test_legacy_and_linked_storyboards_preserve_order_escaping_and_privacy(episode, monkeypatch):
    sb = episode / "storyboard"
    name = "Review v1"
    spec = {"title": "A <video>", "rows": [{"title": "First", "stills": ["a.jpg"], "say": "Me & you"},
                                          {"title": "Middle", "screen": "A diagram"},
                                          {"title": "End", "stills": ["a.jpg"], "wording": "Example"}]}
    save(sb / f"{name}.json", spec)
    (sb / "a.jpg").write_bytes(b"stub")
    calls = []

    def encode(path):
        calls.append(path)
        return "data:image/jpeg;base64,Preview"

    monkeypatch.setattr(storyboard, "image_data", encode)
    legacy = storyboard.build(episode, name).read_text(encoding="utf8")
    assert calls == [sb / "a.jpg"]
    assert "Private direction" not in legacy
    assert "A &lt;video&gt;" in legacy and "Me &amp; you" in legacy
    assert legacy.count('data-number="') == 3
    spec.update(direction="Something <specific>", sound="Voice only",
                threads=[{"name": 'Return & "change"', "rows": [3, 1]}])
    save(sb / f"{name}.json", spec)
    linked = storyboard.build(episode, name).read_text(encoding="utf8")
    assert 'data-rows="1,3"' in linked and "Return &amp; &quot;change&quot;" in linked
    assert "Something &lt;specific&gt;" in linked and "Voice only" in linked
    assert linked.index('id="row-1"') < linked.index('id="row-2"') < linked.index('id="row-3"')
    assert "Private direction" not in linked
    assert len(calls) == 2


@pytest.mark.parametrize("rows", [[1], [1, 1], [1, 0], [1, 3], [True, 2], [1, "2"]])
def test_invalid_link_cannot_renumber_or_silently_hide_scenes(rows):
    with pytest.raises(ValueError, match="distinct existing"):
        storyboard.check_spec({"rows": [{"title": "one"}, {"title": "two"}],
                               "threads": [{"name": "linked", "rows": rows}]})


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), "1", False])
def test_bad_capture_time_cannot_reach_hyperframes(bad):
    with pytest.raises(ValueError):
        storyboard.check_spec({"rows": [{"title": "shot", "at": [bad]}]})


def test_failed_snapshot_cannot_pass_with_an_old_file_or_replace_the_board(episode, monkeypatch):
    sb = episode / "storyboard"
    name = "storyboard-v1"
    save(sb / f"{name}.json", {"rows": [{"title": "Read", "at": [3.5]}]})
    output = sb / f"{name}.html"
    output.write_text("old board")
    p = sb / "stills" / name / "at-3.5s.png"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"old")
    (episode / "full/index.html").write_text("draft")
    monkeypatch.setattr(storyboard, "HF", Path(__file__))
    monkeypatch.setattr(storyboard.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 1, "", "capture failed"))
    with pytest.raises(ValueError, match="snapshot missing"):
        storyboard.build(episode)
    assert output.read_text() == "old board" and p.read_bytes() == b"old"
    with pytest.raises(ValueError, match="name"):
        storyboard.build(episode, "../outside")


def test_parallel_and_creative_direction_are_shared_on_both_hosts():
    skill = ROOT / ".claude/skills/claude-edit"
    for path in ("long.md", "SKILL.md"):
        assert "(creative/episode.md)" in (skill / path).read_text(encoding="utf8")
    assert "claude-edit/SKILL.md" in (ROOT / ".agents/skills/claude-edit-v3/SKILL.md").read_text(encoding="utf8")
    brief = (KIT / "BUILD-BRIEF.md").read_text(encoding="utf8")
    assert brief.index("creative/episode.md") < brief.index("sections.md")
    for path in (KIT / "BUILD-BRIEF.md", KIT / "REVIEW-BRIEF.md", KIT.parent / "sections.md"):
        text = path.read_text(encoding="utf8")
        for phrase in ("the same layout twice in a row", "at least every 3 to 4 seconds",
                       "one idea per spoken sentence", "as the style to match"):
            assert phrase not in text
    assert "One builder when he asks" in (KIT.parent / "CARD.md").read_text(encoding="utf8")
    assert "--writer X" in brief


def test_long_revision_tools_are_reachable_from_the_skill_and_writer_brief():
    route = (ROOT / ".claude/skills/claude-edit/long.md").read_text(encoding="utf8")
    guide = (ROOT / "docs/v3/long.md").read_text(encoding="utf8")
    assert "long.md#fast-feedback-during-revisions" in route and "## Fast feedback during revisions" in guide
    for script in ("layout_gate.py", "scene_still.py"):
        assert script in route and f"templates/charcoal/build_kit/{script} " in guide and (KIT / script).is_file()
    for doc in (KIT / "BUILD-BRIEF.md", KIT.parent / "CARD.md"):
        instructions = doc.read_text(encoding="utf8")
        assert "--preview-scenes" in instructions and "--scenes" in instructions


def test_default_copies_isolate_artwork_from_the_lead_and_peer_during_render(episode):
    f = episode / "full"
    for name in ("face.mp4", "voice.m4a", "stills/original.png", "clips/cache.mp4"):
        file = f / "assets" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"initial")
    before = edit_evidence.long_sources(episode)
    slots = writers.prepare(episode, ["A=00-enter", "B=02-hold"])
    a, b = slots["A"], slots["B"]
    for d in (a, b):
        assert not (d / "assets").samefile(f / "assets")
        for name in ("stills/original.png", "words.json"):
            assert not (d / "assets" / name).samefile(f / "assets" / name)
        assert not (d / "assets/clips").exists()
        assert (d / "assets/face.mp4").read_bytes() == b"initial"
    (a / "assets/stills/new.png").write_bytes(b"chapter illustration")
    (a / "assets/media/new.mp4").write_bytes(b"local recording")
    for folder in (f, b):
        assert not (folder / "assets/stills/new.png").exists()
        assert not (folder / "assets/media/new.mp4").exists()
    assert edit_evidence.long_sources(episode) == before
    build(a, "--sections=00")
    preview = layout_gate.working_copy(a)
    try:
        assert (preview / "assets/stills/new.png").read_bytes() == b"chapter illustration"
        assert (preview / "assets/voice.m4a").read_bytes() == b"initial"
    finally:
        shutil.rmtree(preview)
    (f / "assets/new.mp4").write_bytes(b"new track")
    (f / "assets/new.mp4").replace(f / "assets/face.mp4")
    assert (a / "assets/face.mp4").read_bytes() == b"initial"


def test_missing_number_cannot_be_satisfied_by_a_different_chapter(episode):
    with pytest.raises(ValueError, match="current name"):
        writers.prepare(episode, ["A=1-different"])
    s = episode / "full/tools/sections"
    (s / "01-look.mjs").rename(s / "10-look.mjs")
    a = writers.prepare(episode, ["A=1-intro,10-look"])["A"]
    assert "no section matching 1" in build(a, "--sections=1,10", success=False).stderr
    assert "repeated section" in build(a, "--sections=10,10", success=False).stderr
    build(a, "--sections=10")


def test_one_frame_hole_cannot_hide_a_join_in_writer_or_final(episode):
    f = episode / "full"
    (f / "tools/sections/00-enter.mjs").write_text(
        'import {face,fullFace} from "../kit.mjs"; face(0,"off",0);'
        'fullFace("before",0,1); fullFace("after",1.001,3);')
    assert "gap inside" in build(f, "--sections=00", success=False).stderr
    assert "gap between" in build(f, success=False).stderr


@pytest.mark.parametrize("file", ["holds.json", "local.mjs"])
def test_source_time_and_shared_helpers_are_current(episode, file):
    d = writers.prepare(episode, ["A=02-hold"])["A"]
    build(d, "--sections=02")
    path = episode / "full/tools" / file
    path.write_text("[[3,1]]" if file == "holds.json" else "export const value=1;")
    with pytest.raises(ValueError, match=file):
        joins_check.check(episode, writer="A")
    shutil.copy2(path, d / "tools" / file)
    with pytest.raises(ValueError, match="stale chapter"):
        chapter_scope.current_slices(d)
    build(d, "--sections=02")
    assert joins_check.check(episode, writer="A")["frames"] == 90


def test_writer_cannot_silently_move_its_clock_or_fall_back_to_an_old_build(episode):
    d = writers.prepare(episode, ["A=02-hold"])["A"]
    build(d, "--sections=02")
    path = d / "tools/selection.json"
    selected = json.loads(path.read_bytes())
    selected["slices"][0]["frame0"] += 1
    save(path, selected)
    with pytest.raises(ValueError, match="clock"):
        joins_check.check(episode, writer="A")
    save(d / "tools/slices.json", selected["slices"])
    (d / "index.html").write_text("old preview")
    with pytest.raises(ValueError, match="--sections"):
        chapter_scope.current_slices(d)


def test_staged_screen_preview_uses_snapped_frame_count_and_private_output(episode):
    f = episode / "full"
    (f / "tools/sections/00-enter.mjs").write_text(
        'import {face,screenFull} from "../kit.mjs"; face(0,"off",0);'
        'screenFull("scene",0.033,0.277,{crop:[0,0,64,36]});')
    build(f, "--sections=00")
    assert chapter_scope.selection(f)["clips"][0]["file"] == "assets/clips/scene-v.mp4"
    assert not (f / "tools/clips.json").exists()
    d = writers.prepare(episode, ["A=00-enter"])["A"]
    build(d, "--sections=00")
    clip = chapter_scope.selection(d)["clips"][0]
    assert clip["file"] == "writer-clips/scene-v.mp4"
    assert round((clip["end"] - clip["start"]) * 30) == 7
    assert chapter_scope.current_slices(d)[0]["frames"] == 8
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", "testsrc2=s=64x36:r=30:d=1",
                    "-c:v", "libx264", str(episode / "raw/cut.mp4")], check=True)
    for expected in ("made", "ok"):
        r = subprocess.run([sys.executable, "-B", "tools/make_clips.py", "--all"], cwd=d,
                           capture_output=True, text=True, check=True)
        assert expected in r.stdout
    target = d / clip["file"]
    assert json.loads(target.with_suffix(".json").read_bytes())["frames"] == 8
    assert int(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
              "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(target)])) == 8
    assert not (f / "assets/clips").exists()



def test_doctor_checks_the_runtime_before_offline_scaffolding(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "run", lambda *args: (0, ""))
    assert doctor.check_layout(ROOT).status == "PASS"
    assert "Charcoal" in doctor.check_node_packages(tmp_path).detail
    assert doctor.check_node_packages(tmp_path).status == "FAIL"
    runtime = tmp_path / "node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js"
    runtime.parent.mkdir(parents=True)
    runtime.write_bytes(b"runtime")
    assert doctor.check_node_packages(tmp_path).status == "PASS"


def test_comparison_pairs_require_matching_geometry_and_sound(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("compare_bundle", ROOT / "tools/compare/build.py")
    compare = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compare)
    monkeypatch.setattr(compare, "ROOT", tmp_path)
    # No package install for this synthetic test. The actual players exercise the licensed fonts.
    for face, weight in (("inter", 500), ("inter", 700), ("jetbrains-mono", 500)):
        package = tmp_path / "node_modules/@fontsource" / face
        (package / "files").mkdir(exist_ok=True, parents=True)
        (package / "files" / f"{face}-latin-{weight}-normal.woff2").write_bytes(b"font")
        (package / "LICENSE").write_text("test")
    dest = tmp_path / "comparison"
    dest.mkdir()
    clips = [{"file": "a.mp4"}, {"file": "b.mp4"}]
    for c in clips:
        (tmp_path / c["file"]).write_bytes(c["file"].encode())
    definition = tmp_path / "definition.json"
    save(definition, [{"clips": clips}])
    geometry = [(1920, 1080), (1080, 1920)]

    def media(*args):
        width, height = geometry[int(Path(args[-1]).stem[-1])]
        streams = [dict(codec_type="video", width=width, height=height, nb_frames=30, duration="1.0")]
        if sound:
            streams.append({"codec_type": "audio"})
        return json.dumps({"streams": streams}).encode()

    monkeypatch.setattr(compare, "media", media)
    monkeypatch.setattr(compare, "waveform", lambda _: [20])
    sound = True
    with pytest.raises(ValueError, match="orientation mismatch"):
        compare.bundle(definition, dest)
    for dims, wide in [((1920, 1080), True), ((1080, 1920), False)]:
        geometry[:] = [dims, dims]
        compare.bundle(definition, dest)
        assert json.loads((dest / "media.json").read_bytes())[0]["wide"] is wide
    sound = False
    with pytest.raises(ValueError, match="with audio"):
        compare.bundle(definition, dest)



@pytest.mark.parametrize("physical", [False, True])
def test_sync_after_draft_and_recut_preserves_in_progress_work(episode, physical):
    f = episode / "full"
    (f / "assets/voice.m4a").write_bytes(b"stand-in")
    save(f / "tools/holds.json", [[3,1]])
    slots = writers.prepare(episode, ["A=00-enter", "B=01-look"], copy_assets=physical)
    for d in slots.values():
        sec = next((d / "tools/sections").glob("*.mjs"))
        sec.write_bytes(sec.read_bytes() + b"// local work\n")
        (d / "assets/stills/art.webp").write_bytes(b"illustration")
        build(d, "--sections=" + sec.stem[:2])
    assert writers.sync(episode, ["A", "B"]) == {"A": [], "B": []}
    assert chapter_scope.current_slices(slots["A"])
    (f / "assets/face.mp4").write_bytes(b"first face track")
    (f / "assets/latest.m4a").write_bytes(b"real voice")
    (f / "assets/latest.m4a").replace(f / "assets/voice.m4a")
    assert writers.main([str(episode), "--sync", "A", "B"]) == 0
    for d in slots.values():
        assert (d / "assets/voice.m4a").read_bytes() == b"real voice"
        assert (d / "assets/face.mp4").read_bytes() == b"first face track"
        if physical:
            assert not (d / "assets/face.mp4").samefile(f / "assets/face.mp4")
        with pytest.raises(ValueError, match="Rebuild"):
            chapter_scope.current_slices(d)
    (f / "tools/holds.json").unlink()
    save(f / "tools/retime.json", [[2,1]])
    (f / "tools/local.mjs").write_text("export const a=2;")
    save(f / "assets/words.json", [["New", 0, .5, 0]])
    shutil.copy2(f / "assets/words.json", episode / "raw/cut_words.json")
    changed = writers.sync(episode, ["A", "B"])
    assert all(set(changes) == {"tools/retime.json", "assets/words.json", "tools/holds.json",
                                 "tools/local.mjs"} for changes in changed.values())
    for key, d in slots.items():
        sec = next((d / "tools/sections").glob("*.mjs"))
        assert b"local work" in sec.read_bytes()
        assert (d / "assets/stills/art.webp").read_bytes() == b"illustration"
        assert not (d / "tools/holds.json").exists()
        build(d, "--sections=" + sec.stem[:2])
        assert not joins_check.check(episode, writer=key)["bad"]
    assert writers.sync(episode, ["A", "B"]) == {"A": [], "B": []}
    assert chapter_scope.current_slices(slots["B"])


def test_sync_conflict_or_invalid_slot_leaves_other_writers_unchanged(episode):
    slots = writers.prepare(episode, ["A=00-enter", "B=01-look"])
    rel = "tools/retime.json"
    originals = (slots["A"] / rel).read_bytes()
    save(episode / "full" / rel, [[3,1]])
    save(slots["B"] / rel, [[4,2]])
    for names in (["A", "B"], ["A", "../x"], ["A", "missing"], ["A", "a"]):
        with pytest.raises(ValueError):
            writers.sync(episode, names)
        assert (slots["A"] / rel).read_bytes() == originals
        assert json.loads((slots["B"] / rel).read_bytes()) == [[4,2]]
        assert not list(episode.glob(".writer-sync-*"))


def test_collect_only_selected_work_preserves_prior_versions_and_allows_corrections(episode):
    f = episode / "full"
    build(f)
    first, unselected = "tools/sections/00-enter.mjs", "tools/sections/01-look.mjs"
    original = (f / first).read_bytes()
    second = (f / unselected).read_bytes()
    forms = {rel: (f / rel).read_bytes() for rel in ("tools/slices.json", "tools/clips.json", "index.html")}
    added = "tools/sections/03-exit.mjs"
    third = (f / added).read_bytes()
    (f / added).unlink()
    slots = writers.prepare(episode, ["A=00-enter,01-look", "B=03-exit"])
    a, b = slots["A"], slots["B"]
    (a / first).write_bytes(original + b"// revision 1\n")
    (a / unselected).write_text("unfinished work")
    (b / added).write_bytes(third)
    (a / "assets/stills/omit.webp").write_bytes(b"unused trial")
    asset = "assets/stills/a-selected.webp"
    (a / asset).write_bytes(b"current")
    build(a, "--sections=00")
    build(b, "--sections=03")
    files, history = assemble_chapters.integrate(episode, ["A", "B"], ["A:stills/a-selected.webp"])
    assert set(files) == {first, added, asset}
    assert (history / first).read_bytes() == original and history.parent == episode
    assert (f / first).read_bytes() == (a / first).read_bytes()
    assert (f / unselected).read_bytes() == second
    assert (f / added).read_bytes() == third
    assert not (f / "assets/stills/omit.webp").exists()
    assert (f / asset).read_bytes() == b"current" and not (a / asset).samefile(f / asset)
    assert all((f / rel).read_bytes() == expected for rel, expected in forms.items())
    assert assemble_chapters.integrate(episode, ["A", "B"], ["A:stills/a-selected.webp"]) == ([], None)
    (a / first).write_bytes(original + b"// revision 2\n")
    build(a, "--sections=00")
    assert writers.main([str(episode), "--integrate", "A"]) == 0
    assert (f / first).read_bytes() == (a / first).read_bytes()
    (a / asset).write_bytes(b"new")
    with pytest.raises(ValueError, match="preserving existing asset"):
        assemble_chapters.integrate(episode, ["A"], ["A:stills/a-selected.webp"])
    assert (f / asset).read_bytes() == b"current"
    build(f)
    assert joins_check.check(episode)["frames"] == 390


def test_a_file_a_chapter_reads_while_it_builds_comes_along(episode):
    """A chapter read media/order.json with fs.readFileSync. The page never names it, and the joined build stopped."""
    f = episode / "full"
    a = writers.prepare(episode, ["A=00-enter"])["A"]
    rel = "tools/sections/00-enter.mjs"
    (a / "assets/media").mkdir(exist_ok=True)
    (a / "assets/media/a-order.json").write_text("[1]")
    (a / "assets/media/a-spare.json").write_text("[2]")
    (a / rel).write_bytes(b'import { readFileSync } from "node:fs";\nconst order = JSON.parse(readFileSync("assets/media/" + "a-order.json", "utf8"));\n'
                          + (a / rel).read_bytes() + b'\n// a-spare.json is only talked about\n')
    build(a, "--sections=00")
    files, _ = assemble_chapters.integrate(episode, ["A"])
    assert "assets/media/a-order.json" in files and "assets/media/a-spare.json" not in files
    build(f)


@pytest.mark.parametrize("reason", ["competing", "stale", "duplicate", "unlisted", "traversal", "case"])
def test_collect_preflights_every_writer_before_the_first_copy(episode, reason):
    f = episode / "full"
    slots = writers.prepare(episode, ["A=00-enter", "B=01-look"])
    a, b = slots["A"], slots["B"]
    first, second = "tools/sections/00-enter.mjs", "tools/sections/01-look.mjs"
    (a / first).write_bytes((a / first).read_bytes() + b"// ready\n")
    build(a, "--sections=00")
    build(b, "--sections=01")
    names, assets = ["A", "B"], []
    if reason == "competing":
        (f / second).write_bytes(b"lead work")
    elif reason == "stale":
        (b / second).write_bytes(b"last minute change")
    elif reason == "duplicate":
        c = writers.prepare(episode, ["C=00-enter"])["C"]
        build(c, "--sections=00")
        names.append("C")
    elif reason == "unlisted":
        assets = ["C:stills/change.png"]
    elif reason == "traversal":
        assets = ["A:media/../../.writer.json"]
    else:
        names.append("a")
    before = edit_evidence.long_sources(episode)
    with pytest.raises(ValueError):
        assemble_chapters.integrate(episode, names, assets)
    assert edit_evidence.long_sources(episode) == before


def test_collect_recovers_previous_chapter_if_second_copy_fails(episode, monkeypatch):
    f = episode / "full"
    a = writers.prepare(episode, ["A=00-enter,01-look"])["A"]
    for name in ("00-enter", "01-look"):
        file = a / f"tools/sections/{name}.mjs"
        file.write_bytes(file.read_bytes() + b"// ready\n")
    build(a, "--sections=00,01")
    before = edit_evidence.long_sources(episode)
    replace = assemble_chapters.os.replace

    def fail_later(source, target):
        if Path(target) == f / "tools/sections/01-look.mjs":
            raise PermissionError("busy")
        return replace(source, target)

    monkeypatch.setattr(assemble_chapters.os, "replace", fail_later)
    with pytest.raises(PermissionError, match="busy"):
        assemble_chapters.integrate(episode, ["A"])
    assert edit_evidence.long_sources(episode) == before


@pytest.mark.parametrize("locked", ["assets/voice.m4a", ".writer.json"])
def test_interrupted_physical_sync_can_be_retried(episode, monkeypatch, locked):
    f = episode / "full"
    a = writers.prepare(episode, ["A=00-enter"], copy_assets=True)["A"]
    for name in writers.TRACKS:
        (f / name).write_bytes(b"finished media")
    replace = writers.os.replace

    def block(source, target):
        if Path(target) == a / locked:
            raise PermissionError("in use")
        return replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(writers.os, "replace", block)
        with pytest.raises(PermissionError, match="in use"):
            writers.sync(episode, ["A"])
    face = a / "assets/face.mp4"
    assert face.read_bytes() == b"finished media" and not face.samefile(f / "assets/face.mp4")
    assert set(writers.sync(episode, ["A"])["A"]) == set(writers.TRACKS)
    assert not writers.sync(episode, ["A"])["A"]
    face.write_bytes(b"real local change")
    (f / "assets/face.mp4").write_bytes(b"new cut")
    with pytest.raises(ValueError, match="local change"):
        writers.sync(episode, ["A"])
    assert face.read_bytes() == b"real local change"



def test_sync_repairs_a_missing_copy_and_detects_unexpected_local_edits(episode):
    f = episode / "full"
    (f / "assets/face.mp4").write_bytes(b"face")
    a = writers.prepare(episode, ["A=00-enter"])["A"]
    face = a / "assets/face.mp4"
    face.unlink()
    assert writers.sync(episode, ["A"])["A"] == ["assets/face.mp4"]
    assert face.read_bytes() == b"face"
    (a / "tools/retime.json").write_text("[]")
    with pytest.raises(ValueError, match="local change"):
        writers.sync(episode, ["A"])


def test_collect_finds_used_private_files_and_rejects_an_absent_source(episode):
    f = episode / "full"
    a = writers.prepare(episode, ["A=00-enter"])["A"]
    rel = "tools/sections/00-enter.mjs"
    old = (a / rel).read_text()
    edited = old.replace("<div>Read this</div>",
                         "<img src='assets/stills/our%20image.png?rev=2'>"
                         "<div style='background:url(./assets/media/texture.svg)'>assets/stills/no.png</div>")
    (a / rel).write_text(edited)
    files = ["assets/stills/our image.png", "assets/media/texture.svg"]
    (a / files[0]).write_bytes(b"selected")
    build(a, "--sections=00")
    with pytest.raises(ValueError, match="texture.svg"):
        assemble_chapters.integrate(episode, ["A"])
    assert (f / rel).read_text() == old and not (f / files[0]).exists()
    (a / files[1]).write_bytes(b"texture")
    changes, _ = assemble_chapters.integrate(episode, ["A"])
    assert set(changes) == {rel, *files}
    assert (f / files[0]).read_bytes() == b"selected"
    assert (f / files[1]).read_bytes() == b"texture"
