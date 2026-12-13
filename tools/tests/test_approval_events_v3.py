"""Exercise real player decisions and the listener on tiny synthetic projects. No worker is run."""
import os
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.tests import test_beat_review as base

approval, review, store = base.approval, base.review, base.store
clicks = approval.clicks


@pytest.fixture
def player(tmp_path, monkeypatch):
    p = base.Project(tmp_path)
    p.worker = Mock()
    p.worker.return_value.pid = os.getpid()
    monkeypatch.setattr(approval.subprocess, "Popen", p.worker)
    monkeypatch.setattr(base, "video", lambda file, **kw: file.write_bytes(b"review"))
    p.h = p.picture()
    stitch = Path(review.picture(p.project)["file"]).with_name("stitch.json")
    profile = store.read_json(approval.PROFILES)["profiles"]["review"]
    store.write_json(stitch, {**store.read_json(stitch), "profile_hash": approval.evidence.digest(profile)})
    store.write_json(p.home / "run.json", {"editor": {"version": 3}})
    p.record = p.root / "approvals" / f"{p.h[:16]}.json"
    return p


def test_reading_player_state_never_initializes_a_draft_or_approval(player, tmp_path):
    draft = tmp_path / "untouched" / "v2/editorial"
    draft.mkdir(parents=True)
    assert review.state(draft)["picture"] is None
    assert not (draft.parents[1] / "beat").exists()

    def snapshot():
        return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in player.home.rglob("*")}

    before = snapshot()
    assert review.state(player.project)["approval"]["state"] == "none"
    assert review.sound_notes(player.project) == []
    assert approval.autofinal.status(player.project, player.h) is None
    assert snapshot() == before
    assert not player.record.parent.exists()
    player.worker.assert_not_called()


@pytest.mark.parametrize("name,body", [
    ("{tag}.json", b'{"result":'), ("active.json", b'{'), ("{tag}.json", b"{}"),
    ("running-{tag}.json", b'{"pid": 7}'), ("picture-ok-{tag}.json", b"[]"),
])
def test_an_unreadable_decision_cannot_reappear_as_a_blank_approval(player, name, body):
    path = player.record.with_name(name.format(tag=player.h[:16]))
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(body)
    status = review.state(player.project)["approval"]
    assert status["state"] == "error" and path.name in status["why"] and not status.get("next")
    assert path.read_bytes() == body
    player.worker.assert_not_called()


def test_in_flight_picture_change_never_pairs_a_new_decision_with_old_pixels(player, monkeypatch):
    original = review.picture(player.project)
    replacement = {**original, "file_sha256": "d" * 64}

    def change(_):
        monkeypatch.setattr(review, "picture", lambda p: replacement)
        return {"state": "approved"}

    monkeypatch.setattr(approval, "status", change)
    with pytest.raises(ValueError, match="changed during inspection"):
        review.state(player.project)


def withdraw_note(p):
    note = review.add_note(p.project, {"scope": "video", "text": "change the end", "picture_sha": p.h})
    with pytest.raises(ValueError, match="still open"):
        review.approve(p.project, p.h)
    review.drop_note(p.project, note["id"])
    assert approval.status(p.project)["state"] == "none"


def next_click(p, cursor):
    return clicks.wait(p.root, picture=p.h, start=cursor, timeout=0)


def silent_sheet(p):
    return {"version": 1, "picture_rev": base.sound_mix.picture_rev(p.project), "cues": [],
            "empty_reason": "Leave the words alone."}


@pytest.mark.parametrize("kind,event", [("kit", "approved"), ("longform", "longform_ok")])
def test_reactivation_wakes_listener_once_and_preserves_record(player, kind, event):
    p = player
    if kind == "longform":
        store.write_json(p.project / review.LONGFORM, {})
    review.approve(p.project, p.h)
    first = next_click(p, 0)
    assert first["event"] == event
    record = p.record.read_bytes()
    withdraw_note(p)
    assert next_click(p, first["cursor"]) is None
    assert review.approve(p.project, p.h)["state"] == "approved"
    second = next_click(p, first["cursor"])
    assert second["event"] == event
    if kind == "kit":
        assert second["final"] == "after sound" and "no sound.json" in second["why"]
    review.approve(p.project, p.h)
    assert next_click(p, second["cursor"]) is None
    assert p.record.read_bytes() == record
    p.worker.assert_not_called()


def test_repeating_live_approval_never_retries_failed_final(player):
    p = player
    store.write_json(p.project / "sound.json", silent_sheet(p))
    review.approve(p.project, p.h)
    receipt = approval.autofinal.state_file(p.project, p.h)
    failure = {"stage": "error", "why": "check the build first"}
    store.write_json(receipt, failure)
    assert review.approve(p.project, p.h)["final"] == failure
    assert next_click(p, 1) is None
    p.worker.assert_called_once()


def test_wait_reports_replaced_picture_on_next_poll(player, monkeypatch):
    p = player
    clock = Mock(wraps=clicks.time)
    clock.monotonic.side_effect = [0, 0, 1, 2]

    def replace_picture(_seconds):
        current = p.root / "current.json"
        picture = store.read_json(current)["review"]
        store.write_json(current, {"review": {**picture, "file_sha256": "f" * 64}})
        clicks.log(p.root, "approved", "f" * 64)

    clock.sleep.side_effect = replace_picture
    monkeypatch.setattr(clicks, "time", clock)
    with pytest.raises(ValueError, match="picture changed"):
        clicks.wait(p.root, picture=p.h, start=0, timeout=2)
    clock.sleep.assert_called_once()


def test_reactivation_with_ready_sound_is_a_picture_click(player):
    p = player
    review.approve(p.project, p.h)
    withdraw_note(p)
    store.write_json(p.project / "sound.json", silent_sheet(p))
    assert review.approve(p.project, p.h)["final"]["stage"] == "waiting"
    event = next_click(p, 1)
    assert (event["event"], event["final"]) == ("approved", "waiting")
    review.approve(p.project, p.h)
    assert next_click(p, event["cursor"]) is None
    p.worker.assert_called_once()


@pytest.mark.parametrize("issue,why", [("missing", "missing cue media"), ("structure", "list of cues"),
                                       ("empty", "empty_reason"), ("anchor", "stale")])
def test_bad_sound_keeps_picture_click_and_repair_needs_listening_decision(player, issue, why):
    p = player
    path = p.project / "sound.json"
    sheet = silent_sheet(p)
    if issue in {"missing", "anchor"}:
        sheet["cues"] = [{"file": "cue.wav", "event_id": "gone", "t": .25, "gain": .1}]
        if issue == "anchor":
            (p.project / "cue.wav").write_bytes(b"fixture")
    elif issue == "structure":
        sheet = []
    else:
        del sheet["empty_reason"]
    store.write_json(path, sheet)
    state = review.approve(p.project, p.h)
    assert state["state"] == "approved" and state["next"] is None
    assert why in state["waits"]
    event = next_click(p, 0)
    assert (event["event"], event["final"]) == ("approved", "after sound")
    assert why in event["why"]
    store.write_json(path, silent_sheet(p))
    assert approval.status(p.project)["next"] == "sound_ok"
    p.worker.assert_not_called()
    assert review.approve(p.project, p.h)["final"]["stage"] == "waiting"
    assert next_click(p, event["cursor"])["event"] == "sound_ok"
    p.worker.assert_called_once()


@pytest.mark.parametrize("failure", ["spec", "spawn", "after_sound"])
def test_failure_to_start_wakes_listener_and_retains_decision(player, failure):
    p = player
    cursor = 0
    if failure == "after_sound":
        review.approve(p.project, p.h)
        cursor = next_click(p, 0)["cursor"]
    store.write_json(p.project / "sound.json", silent_sheet(p))
    if failure == "spec":
        store.write_json(p.home / "final.json", {"spec": "4k60"})
    else:
        p.worker.side_effect = OSError("launch refused")
    with pytest.raises((ValueError, OSError), match="4k60|launch refused"):
        review.approve(p.project, p.h)
    event = next_click(p, cursor)
    assert event["event"] == "final_error"
    state = approval.status(p.project)
    assert state["state"] == "approved"
    assert state["final"]["stage"] == "error" and state["final"]["why"] == event["why"]
    assert p.record.is_file()
    review.approve(p.project, p.h)
    assert next_click(p, event["cursor"]) is None
    assert p.worker.call_count == (failure != "spec")


def test_failed_launch_cannot_replace_an_existing_receipt(player, monkeypatch):
    p = player
    path = approval.autofinal.state_file(p.project, p.h)
    receipt = {"stage": "done", "file": "previous.mp4", "spec": "1080p30"}
    store.write_json(path, receipt)
    monkeypatch.setattr(approval.autofinal, "start", Mock(side_effect=ValueError("inputs changed")))
    with pytest.raises(ValueError, match="inputs changed"):
        review.approve(p.project, p.h)
    assert next_click(p, 0)["event"] == "final_error"
    assert store.read_json(path) == receipt


def test_mix_saved_during_picture_check_cannot_borrow_listening_click(player, monkeypatch):
    p = player
    path = p.project / "sound.json"
    review.approve(p.project, p.h)
    sheet = silent_sheet(p)
    store.write_json(path, sheet)
    heard = review.sound_view(p.project)["identity"]
    original = approval._check_picture

    def alternate(*args, **kwargs):
        checked = original(*args, **kwargs)
        store.write_json(path, {**sheet, "empty_reason": "A different revision."})
        return checked

    monkeypatch.setattr(approval, "_check_picture", alternate)
    with pytest.raises(RuntimeError, match="sound changed"):
        review.approve(p.project, p.h, expected_sound=heard)
    assert approval.status(p.project)["next"] == "sound_ok"
    assert next_click(p, 1) is None
    p.worker.assert_not_called()


def test_new_mix_before_launch_preserves_picture_only_decision(player, monkeypatch):
    p = player
    original = approval._check_picture

    def arrive(*args, **kwargs):
        checked = original(*args, **kwargs)
        store.write_json(p.project / "sound.json", silent_sheet(p))
        return checked

    monkeypatch.setattr(approval, "_check_picture", arrive)
    state = review.approve(p.project, p.h, expected_sound="")
    assert state["state"] == "approved" and state["next"] == "sound_ok"
    assert next_click(p, 0)["event"] == "approved"
    p.worker.assert_not_called()
    heard = review.sound_view(p.project)["identity"]
    review.approve(p.project, p.h, expected_sound=heard)
    p.worker.assert_called_once()
    cmd = p.worker.call_args.args[0]
    identity = approval.evidence.inputs(p.project, p.h, "1080p30")
    assert approval.evidence.digest(identity["sound"]) == heard
    assert cmd[cmd.index("--expected") + 1] == approval.evidence.digest(identity)


def test_edited_file_between_header_and_worker_keeps_listening_decision_pending(player, monkeypatch):
    p = player
    review.approve(p.project, p.h)
    sheet = silent_sheet(p)
    path = p.project / "sound.json"
    store.write_json(path, sheet)
    heard = review.sound_view(p.project)["identity"]
    original = approval.evidence.inputs

    def changed(*args, **kwargs):
        store.write_json(path, {**sheet, "empty_reason": "Manual change."})
        return original(*args, **kwargs)

    monkeypatch.setattr(approval.evidence, "inputs", changed)
    with pytest.raises(RuntimeError, match="sound changed"):
        review.approve(p.project, p.h, expected_sound=heard)
    assert approval.status(p.project)["next"] == "sound_ok"
    assert next_click(p, 1) is None
    p.worker.assert_not_called()


def test_sound_view_reads_the_same_sheet_it_identifies(player, monkeypatch):
    p = player
    path = p.project / "sound.json"
    cue = p.project / "cue.wav"
    cue.write_bytes(b"first")
    sheet = {**silent_sheet(p),
             "cues": [{"file": "cue.wav", "t": .25, "event_id": "here", "gain": .1}]}
    store.write_json(path, sheet)
    original = review.sound_view(p.project)
    assert original["identity"] and original["cues"][0]["gain"] == .1
    file_hash = review.sound_mix.file_hash

    def swap(file):
        if Path(file) == cue:
            store.write_json(path, silent_sheet(p))
        return file_hash(file)

    monkeypatch.setattr(review.sound_mix, "file_hash", swap)
    current = review.sound_view(p.project)
    assert current == original
    following = review.sound_view(p.project)
    assert following["identity"] and following["identity"] != original["identity"]
    assert following["cues"] == []


def test_changed_master_between_header_and_launch_requires_new_listen(player, monkeypatch, tmp_path):
    import listening
    p = player
    plan = p.project / "plan.json"
    store.write_json(plan, {**store.read_json(plan), "duration": 2})
    voice = p.project / "assets/voice.m4a"
    voice.parent.mkdir(exist_ok=True)
    voice.write_bytes(b"fixture voice")
    review.approve(p.project, p.h)
    store.write_json(p.project / "sound.json", silent_sheet(p))
    sound = review.state(p.project)["sound"]
    heard, mix = sound["identity"], sound["listening"]["mix"]
    original = approval.evidence.inputs
    replacement = tmp_path / "changed-master.py"
    replacement.write_text("a new mastering recipe", encoding="utf8")

    def changed(*args, **kwargs):
        monkeypatch.setattr(listening.finish, "__file__", str(replacement))
        return original(*args, **kwargs)

    monkeypatch.setattr(approval.evidence, "inputs", changed)
    with pytest.raises(RuntimeError, match="sound changed"):
        review.approve(p.project, p.h, expected_sound=heard, expected_mix=mix)
    assert approval.status(p.project)["next"] == "sound_ok"
    assert next_click(p, 1) is None
    p.worker.assert_not_called()
    latest = review.state(p.project)["sound"]
    assert latest["identity"] == heard and latest["listening"]["mix"] != mix
    review.approve(p.project, p.h, expected_sound=heard, expected_mix=latest["listening"]["mix"])
    p.worker.assert_called_once()
    expected = approval.evidence.inputs(p.project, p.h, "1080p30")
    assert expected["mix"] == latest["listening"]["mix"]
    cmd = p.worker.call_args.args[0]
    assert cmd[cmd.index("--expected") + 1] == approval.evidence.digest(expected)
