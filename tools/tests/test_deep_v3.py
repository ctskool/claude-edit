"""Deep review worker boundaries. Exercise real files, locks and CLI handoffs without a render."""
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.tests import test_beat_review as base

approval, review, store = base.approval, base.review, base.store


@pytest.fixture
def cut(tmp_path, monkeypatch):
    p = base.Project(tmp_path)
    monkeypatch.setattr(base, "video", lambda path, **kwargs: path.write_bytes(f"picture {p.pictures}".encode()))
    p.h = p.picture()
    p.tag = p.h[:16]
    p.folder = approval.approvals(p.root)
    p.active = p.folder / "active.json"
    p.running = p.folder / f"running-{p.tag}.json"
    p.pending = p.folder / f"reconcile-{p.tag}.json"
    p.record = p.folder / f"{p.tag}.json"
    p.video = Path(review.picture(p.project)["file"])
    stitch = p.video.parent / "stitch.json"
    profile = store.read_json(approval.PROFILES)["profiles"]["review"]
    store.write_json(stitch, {**store.read_json(stitch), "profile_hash": approval.evidence.digest(profile)})
    store.write_json(p.home / "run.json", {"editor": {"version": 3}})
    monkeypatch.setattr(approval.autofinal, "start", lambda *a, **k: pytest.fail("unexpected final"))
    monkeypatch.setattr(approval, "write_crops", lambda *a, **k: None)
    monkeypatch.setattr(approval, "qualification", lambda: {
        "pass_under": {"block": 6, "fine": 8, "chroma": 4},
        "fail_over": {"block": 12, "fine": 26, "chroma": 10}, "overlap": False})
    return p


def queue(p):
    with patch.object(approval.subprocess, "Popen") as spawn:
        spawn.return_value.pid = os.getpid()
        state = approval.start(p.project, p.h, deep=True)
        assert state["state"] == "running"
        command = spawn.call_args.args[0]
        return command[command.index("check"):]


def fake_render(p, folder, *, foreign_path=False):
    folder = Path(folder)
    dst = folder / "stitched" / p.video.parent.name
    shutil.copytree(p.video.parent, dst)
    shutil.copytree(p.root / "checks", folder / "checks")
    name = dst / "review.mp4"
    if foreign_path:
        name = Path("unavailable/other-checkout/stitched") / dst.name / "review.mp4"
    pic = review.picture(p.project)
    store.write_json(folder / "changes/0001.json", {**pic, "stitched": str(name), "checks_unfinished": []})
    return dst / "review.mp4"


def scores(worst=3):
    return {"frames_approved": 60, "frames_fresh": 60, "frames_compared": 60, "identical": 50,
            "width": 96, "height": 160, "worst_psnr": 40.0, "worst_block": worst, "worst_fine": 1.0,
            "worst_chroma": 1.0, "worst_frame": {}, "rows": {12: [40.0, worst, 1.0, 1.0, 0, 0]}}


def simulate(p, cmd, *, worst=3, during=None, change_fresh=None):
    def render(args, **kwargs):
        root = Path(args[args.index("--store") + 1])
        assert root.parent == p.home / "beat-fresh"
        assert not list(root.iterdir())
        file = fake_render(p, root)
        if change_fresh:
            change_fresh(file)
        return SimpleNamespace(returncode=0)

    def compare(approved, fresh):
        assert Path(approved) == p.video
        assert Path(fresh).read_bytes() == p.video.read_bytes()
        if during:
            during()
        return scores(worst)

    with patch.object(approval.subprocess, "run", side_effect=render), patch.object(approval, "compare", side_effect=compare):
        return approval.main(cmd)


def diagnostic(p):
    return ["check", str(p.project), "--picture", p.h]


@pytest.mark.parametrize("untrusted", ["", "bad/name", "A" * 64, "0" * 64])
def test_bad_or_stale_picture_refused_before_creating_a_store(cut, untrusted):
    p = cut
    with patch.object(approval.subprocess, "run") as render, pytest.raises(ValueError, match="hash|newest"):
        approval.main(["check", str(p.project), "--picture", untrusted])
    render.assert_not_called()
    assert not (p.home / "beat-fresh").exists()
    assert not list(p.folder.iterdir())


def test_manual_check_never_activates_or_replaces_a_directory(cut):
    p = cut
    destination = p.home / "beat-fresh" / p.tag
    destination.mkdir(parents=True)
    (destination / "existing").write_bytes(b"keep")
    assert simulate(p, diagnostic(p)) == 0
    assert (destination / "existing").read_bytes() == b"keep"
    assert list(destination.parent.iterdir()) == [destination]
    assert not list(p.folder.iterdir())


def test_diagnostic_reuse_stays_local_and_cannot_take_a_queued_check(cut):
    p = cut
    path = p.home / "copied"
    local = fake_render(p, path, foreign_path=True)
    invitation = queue(p)
    queued = p.running.read_bytes()
    with patch.object(approval, "compare", return_value=scores()) as compare:
        assert approval.main(diagnostic(p) + ["--reuse-fresh", str(path)]) == 0
        assert compare.call_args.args[1] == local
        assert approval.run_check(p.project, p.h, reuse=path) == "PASS"
    assert p.running.read_bytes() == queued
    assert not p.record.exists() and not p.active.exists()
    assert simulate(p, invitation) == 0
    assert store.read_json(p.active)["file_sha256"] == p.h


def test_manual_reuse_on_a_legacy_project_also_has_no_approval_side_effects(cut):
    p = cut
    (p.home / "run.json").unlink()
    path = p.home / "legacy"
    fake_render(p, path)
    with patch.object(approval, "compare", return_value=scores(8)):
        assert approval.main(diagnostic(p) + ["--reuse-fresh", str(path)]) == 0
    assert not list(p.folder.iterdir())


def test_worker_requires_pid_and_invitation_and_cannot_replay(cut):
    p = cut
    cmd = queue(p)
    original = store.read_json(p.running)
    with pytest.raises(ValueError, match="not queued"):
        approval.main(cmd[:-1] + ["other"])
    assert store.read_json(p.running) == original
    store.write_json(p.running, {**original, "pid": os.getpid() + 1})
    with pytest.raises(ValueError, match="not queued"):
        approval.main(cmd)
    assert not p.active.exists()
    store.write_json(p.running, original)
    assert simulate(p, cmd) == 0
    saved = p.record.read_bytes()
    with pytest.raises(ValueError, match="not queued"):
        approval.main(cmd)
    assert p.record.read_bytes() == saved


@pytest.mark.parametrize("mutate", ["new-picture", "file", "timing", "html", "cut"])
def test_changed_inputs_during_comparison_cannot_land_an_approval(cut, mutate):
    p = cut
    cmd = queue(p)

    def change():
        if mutate == "new-picture":
            p.picture()
        elif mutate == "file":
            p.video.write_bytes(b"replacement")
        elif mutate == "timing":
            store.write_json(p.project / "beats.lock.json", {**p.lock, "total_frames": 99})
        elif mutate == "html":
            p.build("another build")
        else:
            store.write_json(p.home / "raw/edl.json", {"keeps": [[2, 3]]})

    expected = "cut must be approved" if mutate == "cut" else "changed|newest|timing"
    with pytest.raises(ValueError, match=expected):
        simulate(p, cmd, during=change)
    assert not p.active.exists() and not p.record.exists() and not p.running.exists()


def test_changed_after_launch_never_starts_a_render(cut):
    p = cut
    cmd = queue(p)
    store.write_json(p.home / "raw/edl.json", {"keeps": [[0, 30]]})
    with patch.object(approval.subprocess, "run") as runner, pytest.raises(ValueError, match="cut must be approved"):
        approval.main(cmd)
    runner.assert_not_called()
    assert not p.active.exists() and not p.running.exists()


def test_fresh_bytes_checked_before_comparison(cut):
    p = cut
    with pytest.raises(ValueError, match="fresh file"):
        simulate(p, queue(p), change_fresh=lambda file: file.write_bytes(b"corrupt"))
    assert not p.active.exists() and not p.record.exists()


def test_note_arriving_during_check_preserves_pass_but_holds_the_decision(cut):
    p = cut
    note = {"text": "change the first shot", "scope": "video", "picture_sha": p.h}
    assert simulate(p, queue(p), during=lambda: review.add_note(p.project, note)) == 0
    assert store.read_json(p.record)["result"] == "PASS"
    assert review.open_notes(p.project, p.root, review.picture(p.project))
    assert not p.active.exists()


@pytest.mark.parametrize("field", ["approved_file_sha256", "composition_rev", "lock_revision", "fresh_file_sha256", "result"])
def test_reconcile_must_be_for_this_exact_check(cut, field):
    p = cut
    assert simulate(p, queue(p), worst=8) == 0
    held = store.read_json(p.pending)
    held["record"][field] = "different"
    store.write_json(p.pending, held)
    with pytest.raises(ValueError, match="not from"):
        review.reconcile(p.project, p.h, "noise")
    assert p.pending.exists() and not p.record.exists() and not p.active.exists()


def test_pending_reconcile_needs_a_decision_and_live_inputs(cut):
    p = cut
    assert simulate(p, queue(p), worst=8) == 0
    with pytest.raises(ValueError, match="pending regions"):
        review.approve(p.project, p.h)
    p.video.write_bytes(b"new")
    with pytest.raises(ValueError, match="changed on disk"):
        review.reconcile(p.project, p.h, "looks good")
    p.video.write_bytes(b"picture 1")
    assert review.reconcile(p.project, p.h, "inspected the differences")["state"] == "approved"
    assert store.read_json(p.record)["result"] == "RECONCILED"
    assert not p.pending.exists()


def test_unbound_or_replaced_pending_comparison_is_not_enough(cut):
    p = cut
    assert simulate(p, queue(p), worst=8) == 0
    store.write_json(p.folder / f"compare-{p.tag}.json", {"pending": "another comparison"})
    with pytest.raises(ValueError, match="not from"):
        review.reconcile(p.project, p.h, "reviewed")
    assert p.pending.exists() and not p.record.exists() and not p.active.exists()


def test_pending_reconcile_stops_on_a_new_blocking_finding(cut):
    p = cut
    assert simulate(p, queue(p), worst=8) == 0
    check = p.root / "checks" / p.map["composition_rev"][:16] / f"output-{p.tag}.json"
    check.unlink()
    with pytest.raises(ValueError, match="outstanding findings"):
        review.reconcile(p.project, p.h, "reviewed")
    assert p.pending.exists() and not p.record.exists() and not p.active.exists()


@pytest.mark.parametrize("which", ["original", "fresh"])
def test_deep_check_refuses_another_render_profile(cut, which):
    p = cut

    def change_profile(file):
        stitch = file.parent / "stitch.json"
        store.write_json(stitch, {**store.read_json(stitch), "profile_hash": "0" * 64})

    if which == "original":
        change_profile(p.video)
        with pytest.raises(ValueError, match="profile"):
            queue(p)
    else:
        with pytest.raises(ValueError, match="fresh file"):
            simulate(p, queue(p), change_fresh=change_profile)
    assert not p.record.exists() and not p.active.exists()


@pytest.mark.parametrize("change", ["marker", "lock", "stitch"])
def test_custom_approval_requires_the_reviewed_frame_map(cut, change):
    p = cut
    marker = {"schema": 3, "composition_rev": p.map["composition_rev"], "render_inputs": {}, "sources": {}}
    revision = review.look_player.visual_revision({}, {}, p.lock)
    marker["lock_revision"] = "another" if change == "marker" else revision
    current = p.root / "current.json"
    store.write_json(current, {"review": {**store.read_json(current)["review"], "lock_revision": revision}})
    stitch = p.video.parent / "stitch.json"
    store.write_json(stitch, {**store.read_json(stitch), "lock_revision": revision})
    if change in ("lock", "stitch"):
        changed = stitch if change == "stitch" else stitch.with_name("beats.lock.json")
        record = store.read_json(changed)
        record["beats"][0]["end_frame"] += 1
        store.write_json(changed, record)
    reason = "beat timing" if change == "marker" else "custom look timing"
    with patch.object(review, "kind_of", return_value="look"), patch.object(review, "composition", return_value=marker):
        with pytest.raises(ValueError, match=reason):
            approval.start(p.project, p.h)
    assert not p.active.exists() and not p.record.exists()
    assert not list(p.folder.glob("picture-ok-*.json"))
