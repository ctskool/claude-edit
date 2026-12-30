"""Small V3 integration fixtures. Only temp roots. No service, ambient project or shell state."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest import mock
from contextlib import redirect_stdout, redirect_stderr

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import editor_config
import edit_evidence as ev
import edit_files
import project
import run_state
from beat_review import clicks
from edit_files import write_json


def put(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def snap(root):
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, ev.sha(p) if p.is_file() else None)
            for p in root.rglob("*")}


def cli(root, *args, code=0):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        got = project.main(["--root", str(root), *args])
    assert got == code, (out.getvalue(), err.getvalue())
    return (err if code else out).getvalue()


@pytest.fixture
def kit(tmp_path):
    home = tmp_path / "work/case"
    folder = home / "v2/editorial"
    cli(tmp_path, "init", "case", "--model", "fixture", "--codex")
    index = put(folder / "index.html", b"fake markup")
    auth = put(folder / "tools_local/scenes.py", b"pass\n")
    put(folder / "assets/voice.m4a", b"voice")
    video = put(home / "beat/stitched/review-sample/review.mp4", b"picture")
    fsha = ev.sha(video)
    iden = dict(file_sha256=fsha, composition_rev="c"*64, lock_revision="b"*64)
    pic = dict(iden, stitched="review-sample", status="PASS")
    current = home / "beat/current.json"
    write_json(current, {"review": pic})
    marker = dict(composition_rev=pic["composition_rev"], lock_revision=pic["lock_revision"],
                  html_sha256=ev.sha(index), authoring={"tools_local/scenes.py": ev.sha(auth)})
    marker["review_sources"] = {"voice_sha256": ev.sha(folder / "assets/voice.m4a")}
    write_json(video.with_name("stitch.json"), {**iden, **marker["review_sources"]})
    write_json(folder / "ownership.json", marker)
    write_json(folder / "beats.lock.json", {"revision": pic["lock_revision"]})
    write_json(folder / "plan.json", {"look": "charcoal", "bottom": "split", "allow_full_face": False})
    app = home / "beat/approvals"
    record = dict(approved_file_sha256=fsha, composition_rev=pic["composition_rev"],
                  lock_revision=pic["lock_revision"], result="APPROVED")
    decision = app / (fsha[:16] + ".json")
    active = app / "active.json"
    write_json(decision, record)
    write_json(active, iden)
    final = app / ("final-" + fsha[:16] + ".json")
    sheet = folder / "sound.json"
    write_json(sheet, {"picture_rev": "revision", "cues": [], "empty_reason": "isolated fixture"})
    filename = put(tmp_path / "out/case_editorial_final.mp4", b"example output")
    inputs = ev.inputs(folder, fsha, "1080p30")
    receipt = {"schema": 3, "file": str(filename), "spec": "1080p30", "stage": "done",
               "inputs": inputs, "output": ev.output_record(filename)}
    write_json(final, receipt)
    return SimpleNamespace(root=tmp_path, home=home, folder=folder, app=app, picture=pic,
                           index=index, auth=auth, current=current, video=video, sheet=sheet, sha=fsha,
                           iden=iden, record=record, decision=decision, active=active, final=final,
                           output=filename, receipt=receipt, marker=marker)


def status(k):
    return project.inspect_project(k.root, "case")


@pytest.mark.parametrize("args,template,style,look", [
    ([], "ivory", "editorial", "charcoal"),
    (["--look", "ivory"], "ivory", "editorial", "ivory"),
    (["--look", "sky"], "ivory", "sky", "sky"),
    (["--look", "blueprint"], "ivory", "blueprint", "blueprint"),
    (["--look", "parallax"], "ivory", "editorial", "parallax"),
    (["--look", "prism"], "ivory", "prism", "prism"),
    (["--format", "long"], "charcoal", "editorial", "charcoal"),
])
def test_resolved_settings_survive_resume_without_backfill(tmp_path, args, template, style, look):
    cfg = json.loads(cli(tmp_path, "init", "fresh", *args))
    assert (cfg["template"], cfg["style"], cfg["look"]) == (template, style, look)
    before = snap(tmp_path)
    assert json.loads(cli(tmp_path, "status", "fresh", "--json"))["style"] == style
    assert ev.object_at(tmp_path / "work/fresh/run.json")["editor"] == cfg
    assert "already exists" in cli(tmp_path, "init", "fresh", code=2)
    assert before == snap(tmp_path)


@pytest.mark.parametrize("name", ["../main", "project-final-" + "a"*16, "a/b", "a:b", "."])
def test_reject_frozen_or_nonproject_names(tmp_path, name):
    assert cli(tmp_path, "init", name, code=2)
    assert snap(tmp_path) == {}


def test_invalid_hybrid_settings_and_revisions(tmp_path):
    assert cli(tmp_path, "init", "case", "--look", "sky", "--bottom", "popout", code=2)
    assert cli(tmp_path, "init", "case", "--full-face", " ", code=2)
    assert cli(tmp_path, "init", "case", "--format", "long", "--look", "ivory", code=2)
    cfg = editor_config.resolve("short")
    assert not cfg["allow_full_face"]
    assert len(editor_config.validate_plan(cfg, {})) == 3
    assert editor_config.validate_plan(cfg, dict(cfg, allow_full_face=True))
    assert not editor_config.validate_plan(cfg, dict(cfg, allow_full_face=True,
                                                    allow_full_face_source="Show my whole face here"))
    assert not editor_config.validate_plan(cfg, dict(cfg, look="paper", look_source="revision: use paper"))
    assert editor_config.validate_plan(cfg, dict(cfg, bottom="popout"))


def test_read_reconciles_evidence_but_never_rewrites_history(kit):
    k = kit
    before = snap(k.root)
    s = status(k)
    assert s["phase"] == "delivered" and s["delivery"]["status"] == "recorded"
    assert s["timing"]["final"] == "pending"
    assert ev.check_output(k.output, k.receipt["output"], True) == "verified"
    assert json.loads(cli(k.root, "status", "case", "--json"))["phase"] == "delivered"
    assert before == snap(k.root)


def test_active_must_match_all_fields_not_just_bytes(kit):
    k = kit
    for key in ev.FIELDS:
        write_json(k.active, dict(k.iden, **{key: "1"*64}))
        s = status(k)
        assert s["approval"] == "inactive" and s["delivery"]["status"] == "historical"
        with pytest.raises(ValueError, match="active matching"):
            ev.inputs(k.folder, k.sha, "1080p30")
    write_json(k.active, k.iden)
    write_json(k.decision, dict(k.record, result="IN_PROGRESS"))
    assert status(k)["approval"] != "approved"


def test_latest_attempt_wins_over_current_and_old_delivery(kit):
    k = kit
    failed = dict(k.picture, status="FAIL", file_sha256="3"*64)
    write_json(k.home / "beat/last_attempt.json", {"review": failed})
    s = status(k)
    assert s["approval"] == "inactive" and s["delivery"]["status"] == "unbound"
    assert s["picture"]["source"] == "last_attempt" and s["phase"] != "delivered"
    assert s["picture_state"] == "check_required"


def test_matching_partial_look_approval_does_not_authorize_final(kit):
    k = kit
    k.decision.unlink()
    k.active.unlink()
    partial = k.app / ("picture-ok-" + k.sha[:16] + ".json")
    write_json(partial, dict(k.record, result="PICTURE_OK"))
    assert ev.approval_of(k.home, k.picture) == "picture_ok"
    write_json(partial, dict(k.record, result="PICTURE_OK", lock_revision="old"))
    assert ev.approval_of(k.home, k.picture) == "none"


def test_custom_spec_must_be_in_its_own_project(kit):
    k = kit
    good = put(k.folder/"short.py", b"# test")
    assert ev.local_spec(k.folder, {"spec": "short.py"}) == good
    bad = put(k.home/"short.py", b"raise AssertionError")
    for file in (bad, k.index, k.root/"not-here.py"):
        with pytest.raises(ValueError):
            ev.local_spec(k.folder, {"spec": str(file)})


def test_revision_names_cover_partial_artifacts_and_never_overwrite(kit):
    k = kit
    out = k.output.parent
    assert ev.free_base(k.folder, out, "1080p30") == "case_editorial_final_r2"
    put(out/"preview/case_editorial_final_r2_preview.mp4", b"old")
    assert ev.free_base(k.folder, out, "1080p30") == "case_editorial_final_r3"
    file = put(out/"case_editorial_final_r3.mp4", b"new")
    write_json(k.final, dict(k.receipt, file="X:/old-checkout/out/" + file.name, output=ev.output_record(file)))
    assert status(k)["delivery"]["file"] == str(file)
    assert k.output.read_bytes() == b"example output"
    for wrong in ("other_editorial_final.mp4", "case_editorial_final_r1.mp4", "case_sky_final.mp4",
                  "case_editorial_final_4k30.mp4", "case_editorial_final_r2_preview.mp4"):
        with pytest.raises(ValueError):
            ev.recorded_file(k.folder, dict(k.receipt, file=wrong))


@pytest.mark.parametrize("problem,expected", [
    ("missing", "missing"), ("rewritten", "changed"), ("wrong_style","wrong_output"),
    ("malformed", "wrong_output"), ("missing_inputs", "wrong_output"), ("missing_sound", "stale_inputs"),
    ("cue", "stale_inputs"), ("voice", "stale_inputs"), ("waiver", "stale_inputs"),
    ("moved", "historical"), ("bad_spec", "unknown_spec"), ("stopped", "interrupted"),
])
def test_invalid_final_is_never_reported_delivered(kit, problem, expected):
    k = kit
    if problem == "missing":
        k.output.unlink()
    if problem == "rewritten":
        k.output.write_bytes(b"truncated")
    if problem == "wrong_style":
        write_json(k.final, dict(k.receipt, inputs={**k.receipt["inputs"], "style": "sky"}))
    if problem == "malformed":
        write_json(k.final, dict(k.receipt, output={}))
    if problem == "missing_inputs":
        write_json(k.final, {key: v for key, v in k.receipt.items() if key != "inputs"})
    if problem == "missing_sound":
        k.sheet.unlink()
    if problem == "cue":
        write_json(k.sheet, {"picture_rev": "revision", "cues": [], "empty_reason": "changed"})
    if problem == "voice":
        (k.folder/"assets/voice.m4a").write_bytes(b"other")
    if problem == "waiver":
        write_json(k.home/"waivers.json", {"waived":["test"]})
    if problem == "moved":
        k.active.unlink()
    if problem == "bad_spec":
        write_json(k.final, dict(k.receipt, spec="4k"))
    if problem == "stopped":
        write_json(k.final, {"stage": "building", "pid": -1})
    s = status(k)
    assert s["delivery"]["status"] == expected
    assert s["phase"] != "delivered"


def test_deep_detects_same_length_same_timestamp_changes(kit):
    k = kit
    r = k.receipt["output"]
    k.output.write_bytes(b"?" * r["size"])
    os.utime(k.output, ns=(r["mtime_ns"], r["mtime_ns"]))
    assert project.current_output(k.home, k.folder, k.picture, "kit", True)["status"] == "changed"
    k.video.write_bytes(b"damaged")
    assert project.inspect_picture(k.home, k.folder, k.picture, "kit", True)[0] == "changed"


def test_source_drift_or_missing_review_is_not_current(kit):
    k = kit
    k.auth.write_text("changed")
    assert status(k)["phase"] == "picture_check"
    k.video.unlink()
    assert status(k)["phase"] == "archived"


def test_bad_json_renders_actionable_error_and_leaves_files_alone(kit):
    kit.current.write_text("{oops", encoding="utf8")
    before = snap(kit.root)
    assert "current.json" in cli(kit.root, "status", "case", "--json", code=2)
    assert before == snap(kit.root)


def test_note_ledger_only_closes_done_on_current_head_and_sound_independently(kit):
    k = kit
    notes = [dict(id=i, scope=scope, picture_sha=k.sha) for i, scope in
             [("r1","frame"), ("r2","frame"), ("r3","sound"), ("r4","frame")]]
    (k.home/"notes.jsonl").write_text("".join(json.dumps(n)+"\n" for n in notes))
    rounds = k.home / "beat/rounds"
    write_json(rounds/"0001.json", {"n":1, "parent":None, "note_ids":["r1"]})
    write_json(rounds/"0002.json", {"n":2, "parent":1, "note_ids":["r2"]})
    write_json(rounds/"head.json", {"n":1})
    write_json(rounds/"frozen.json", {"note_ids":["r4"]})
    got = status(k)
    assert got["phase"] == "note_round"
    assert got["notes"] == {"older":["r2"],"picture":["r4"],"sound":["r3"],"frozen":["r4"]}
    write_json(k.home/"sound_rounds.json", [{"done":["r3"],"not_done":{}}])
    assert not status(k)["notes"]["sound"]
    write_json(rounds/"0001.json", {"n":1, "parent":1})
    assert "damaged review history" in cli(k.root, "status","case", code=2)


def test_cursor_catches_fast_click_ignores_other_project_revision_and_picks_up_final(kit):
    k = kit
    root = k.home / "beat"
    before = status(k)["cursor"]
    clicks.log(root, "approved", "9"*64)
    clicks.log(root, "sound_ok", k.sha)
    clicks.log(root, "final_done", k.sha)
    first = clicks.wait(root, start=before, picture=k.sha, timeout=0)
    assert (first["event"], first["cursor"]) == ("sound_ok", 2)
    done = clicks.wait(root, final=True, start=first["cursor"], picture=k.sha, timeout=0)
    assert done["event"] == "final_done" and done["cursor"] == status(k)["cursor"]
    assert clicks.wait(root, start=done["cursor"], timeout=0) is None
    with pytest.raises(ValueError, match="truncated"):
        clicks.wait(root, start=done["cursor"] + 1, timeout=0)


def test_process_crash_releases_lease_and_retries_preserve_writes(tmp_path):
    lease = tmp_path / "lease"
    code = ("import os, sys; from edit_files import exclusive; "
            "lock=exclusive(sys.argv[1],timeout=0); lock.__enter__(); os._exit(7)")
    with edit_files.exclusive(lease):
        with pytest.raises(TimeoutError):
            with edit_files.exclusive(lease, timeout=0):
                pytest.fail("duplicate lock")
    child = subprocess.run([sys.executable,"-B","-c",code,str(lease)],cwd=TOOLS)
    assert child.returncode == 7
    with edit_files.exclusive(lease, timeout=0):
        assert edit_files.process_alive(os.getpid()) is True
    target = put(tmp_path/"data", b"old")
    with mock.patch.object(edit_files.os,"replace",side_effect=PermissionError("busy")):
        with pytest.raises(PermissionError):
            edit_files.write_text(target,"new")
    assert target.read_bytes() == b"old"
    assert not list(tmp_path.glob(".edit-*.tmp"))


def test_concurrent_stage_writers_never_lose_other_stages(tmp_path):
    cli(tmp_path,"init","case")
    stages = ["intake","spine","cut_listen","facts_assets_beats"]
    procs = [subprocess.Popen([sys.executable, "-B", str(TOOLS/"run_state.py"), "--root", str(tmp_path),
                               "start", "case", name],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
             for name in stages]
    for p in procs:
        out, err = p.communicate(timeout=40)
        assert p.returncode == 0, (out,err)
    data = run_state.load_run(tmp_path, "case")
    assert {row["name"] for row in data["stages"] if row["status"]=="running"} == set(stages)


def test_same_size_substitution_holds_review_even_without_prep(kit):
    import os
    from cut_binding import check_active_project
    voice = kit.folder / "assets/voice.m4a"
    check_active_project(kit.home)
    old = voice.stat()
    voice.write_bytes(b"other")
    os.utime(voice, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert status(kit)["picture_state"] == "changed"
    with pytest.raises(ValueError, match="voice or timing"):
        check_active_project(kit.home)
    voice.write_bytes(b"voice")
    file = kit.home / "beat/stitched/review-sample/stitch.json"
    write_json(file, {**ev.object_at(file), "voice_sha256": "f" * 64})
    assert status(kit)["picture_state"] == "changed"
    with pytest.raises(ValueError, match="heard in review"):
        check_active_project(kit.home)


def test_variant_audit_can_check_the_active_look_and_distinguish_custom_css(kit):
    p = kit.folder / "tools_local"
    put(p / "style.css", b".my-plate { background: #423f3b; }")
    put(p / "scenes.py", b"stroke='#423f3b'")
    put(p / "timeline.js", b"")
    args = ["variants", "case", "--look", "charcoal-light", "--json"]
    r = json.loads(cli(kit.root, *args))
    assert len(r["findings"]) == 1 and r["findings"][0]["source"] == "style.css"
    put(p / "style.css", b".my-plate { background: var(--bd); }")
    assert not json.loads(cli(kit.root, *args))["findings"]
    assert "not a kit recolor" in cli(kit.root, "variants", "case", "--look", "sky", code=2)



def test_late_flagged_note_on_an_old_picture_does_not_hide_a_checked_delivery(kit):
    note = dict(id="old", picture_sha="a"*64, scope="frame")
    (kit.home / "notes.jsonl").write_text(json.dumps(note) + "\n")
    got = status(kit)
    assert got["phase"] == "delivered" and got["notes"]["older"] == ["old"]
    assert got["delivery"]["status"] == "recorded"


@pytest.mark.parametrize("problem", [None, "bad_bytes", "other_export", "wrong_decision", "wrong_style", "unfinished", "broken_record"])
def test_prior_outputs_never_authorize_or_obscure_a_new_review(kit, problem):
    k = kit
    new = {**k.picture, "file_sha256": "9" * 64, "source": "current"}
    if problem == "bad_bytes":
        st = k.output.stat()
        k.output.write_bytes(b"x" * st.st_size)
        os.utime(k.output, ns=(st.st_atime_ns, st.st_mtime_ns))
    if problem == "other_export":
        put(k.output.with_name("case_editorial_final_r2.mp4"), b"another")
    if problem == "wrong_decision":
        write_json(k.decision, {**k.record, "composition_rev": "f" * 64})
    if problem == "wrong_style":
        wrong = {**k.receipt["inputs"], "style": "sky"}
        write_json(k.final, {**k.receipt, "inputs": wrong})
    if problem == "unfinished":
        write_json(k.final, {**k.receipt, "stage": "waiting"})
    if problem == "broken_record":
        k.final.write_text("{")
    before = snap(k.root)
    result = project.current_output(k.home, k.folder, new, "kit", verify=True)
    assert before == snap(k.root) and "file" not in result
    if not problem:
        assert result == {"status": "none", "files": [], "prior_files": [k.output.name]}
    else:
        assert result["status"] == "unbound" and result["files"]


def test_draft_keeps_authored_work_when_timing_is_missing(tmp_path):
    cfg = json.loads(cli(tmp_path, "init", "demo", "--model", "test"))
    home = tmp_path / "work/demo"
    folder = home / "v2/editorial"
    assert project.inspect_project(tmp_path, "demo")["phase"] == "timing_only"
    plan = {**cfg, "beats": [{"id": "b01"}, {"id": "b02"}]}
    write_json(folder / "plan.json", plan)
    before = snap(home)
    pending = project.inspect_project(tmp_path, "demo")
    assert pending["phase"] == "authored_draft" and pending["plan_only"]
    assert "2 planned beats" in project.display(pending) and "--from-plan" in pending["next"]
    assert before == snap(home)
    write_json(folder / "already-started.json", {})
    assert "--from-plan" not in project.inspect_project(tmp_path, "demo")["next"]
    write_json(home / "beats.json", {"beats": plan["beats"]})
    before = snap(home)
    row = project.inspect_project(tmp_path, "demo")
    assert row["phase"] == "authored_draft" and row["draft_beats"] == 2
    assert row["approval"] != "approved" and row["cut"] == "unknown"
    assert "2 planned beats" in project.display(row)
    assert before == snap(home)
    write_json(home / "raw/session.json", {"files": []})
    assert project.inspect_project(tmp_path, "demo")["phase"] == "spine"
    write_json(home / "raw/cut_review.json", {"approved": False})
    # A cut record without its bound edit list needs recovery ahead of the draft.
    result = project.inspect_project(tmp_path, "demo")
    assert result["phase"] == "cut_changed"
    assert any("edl.json" in issue for issue in result["warnings"])
    write_json(home / "raw/edl.json", {"keeps": [[1, 5]]})
    result = project.inspect_project(tmp_path, "demo")
    assert result["phase"] == "cut_changed"
    assert any("transcript" in issue for issue in result["warnings"])


def test_quick_status_mentions_unresolved_source_frames_and_newer_changes(kit):
    checks = kit.home / "beat/checks" / kit.iden["composition_rev"][:16]
    tag = kit.sha[:16]
    sample = {"event_id": "b01.copy2", "status": "UNVERIFIED", "kind": "copy", "frame": 14}
    report = dict(events=[sample], findings=[], scope=["b01"])
    partial = checks / f"source-aaaabbbb-{tag}.json"
    write_json(partial, report)
    write_json(checks / "source-8888888888888888.json", dict(report, events=[dict(sample, event_id="x")]))
    before = snap(kit.root)
    info = status(kit)
    assert info["unverified_source"] == {"copy": 1}
    assert "changed beats only" in project.display(info)
    assert before == snap(kit.root)
    write_json(checks / f"source-{tag}.json", dict(report, events=[dict(sample, status="PASS")], scope="all"))
    stamp = partial.stat().st_mtime - 5
    os.utime(partial, (stamp, stamp))
    assert "unverified_source" not in status(kit)
    put(checks / f"source-ccddee00-{tag}.json", b'{"events":')
    broken = checks / f"source-ccddee00-{tag}.json"
    newer = (checks / f"source-{tag}.json").stat().st_mtime + 5
    os.utime(broken, (newer, newer))
    damaged = status(kit)
    assert damaged["phase"] == "picture_check"
    assert "Invalid source report" in project.display(damaged)
