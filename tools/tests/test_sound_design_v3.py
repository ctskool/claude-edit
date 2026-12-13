"""V3 sound direction. Real slices, synthetic narration. Never opens an existing edit."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import wave

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import sound_design as sd
import sound_mix as sm


def put(path, data):
    path.write_text(json.dumps(data), encoding="utf8")


@pytest.fixture
def kit():
    with tempfile.TemporaryDirectory(prefix="v3-sound-") as d:
        home = Path(d) / "work" / "fixture"
        project = home / "v2" / "editorial"
        sfx = project / "assets" / "sfx"
        sfx.mkdir(parents=True)
        for name in ["es-knock-plastic", "es-knock-snap", "es-count-key-8", "typing", "deep-hit", "es-swish-blade"]:
            shutil.copy2(Path(sm.SFX) / f"{name}.wav", sfx)
        t = np.arange(12 * sd.SR) / sd.SR
        x = np.sin(t * 220 * np.pi * 2) * 3000
        x[sd.SR * 3:sd.SR * 6] *= .55
        with wave.open(str(project / "assets/voice.wav"), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sd.SR)
            wav.writeframes(x.astype("<i2").tobytes())
        (project / "index.html").write_text('<audio id="voice" src="assets/voice.wav"></audio>', encoding="utf8")
        plan = {"duration": 12, "cta_start": 11, "beats": [
            {"id": "a", "start": 0, "end": 7, "layout": "split",
             "anchor": {"event_id": "title", "t": 0, "what": "title"},
             "actions": [{"event_id": "plate", "t": 1.3, "what": "A block lands"},
                         {"event_id": "bars", "t": 3.3, "what": "Three bars grow"},
                         {"event_id": "typing", "t": 5.1, "what": "Type the prompt"}]},
            {"id": "b", "start": 7, "end": 12, "layout": "split",
             "anchor": {"event_id": "page", "t": 7, "what": "A page fills the frame"},
             "actions": [{"event_id": "cta", "t": 11.2, "what": "placeholder"}]}]}
        put(project / "plan.json", plan)
        put(home / "words.json", [{"text": "faster", "start": 3.32, "end": 3.8}])
        yield project


def choice(event_id="plate", name="es-knock-plastic", **opts):
    return {"event_id": event_id, "job": "main", "name": name, "why": "Land the block firmly.", **opts}


def sheet(p, *rows):
    return sd.kit_candidate(p, {"cues": list(rows)})


def test_verified_timing_levels_and_trim_in_real_audio(kit):
    result = sheet(kit, choice(), choice("bars", "es-count-key-8", until=3.6),
                   choice("typing", "typing", job="detail", until=6.555))
    assert sm.check_sheet(kit, candidate=result) == 0
    a, b, c = result["cues"]
    assert b["stressed_word"] == "faster" and b["meter"]["below_voice_db"] >= 11
    assert min(a["meter"]["voice_db"] - row["meter"]["voice_db"] for row in (b, c)) > 4
    assert b["meter"]["last_tick"] == pytest.approx(3.6)
    assert c["fade_out"] == .05 and c["at"] + c["dur"] == pytest.approx(6.555)
    assert all(row["meter"]["peak_dbfs"] <= -8 and 0 <= row["meter"]["attack_ms"] <= 80 for row in (a, b, c))
    # Confirm the audible stem itself, not just the schedule written to JSON.
    args, graph = sm.cue_graph(result["cues"], kit)
    cue_wav = kit.parents[1] / "test.wav"
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", *args, "-filter_complex", graph, "-map", "[m]", cue_wav], check=True)
    stem = sm.decode(cue_wav)
    assert np.max(np.abs(stem[-100:])) < .01
    count = stem[3*sd.SR:4*sd.SR]
    assert abs(sd.bursts(count)[-1] - 600) <= 5
    assert not np.any(stem[:sd.SR])
    assert not (kit / "sound.json").exists()


def test_silences_and_empty_reason(kit):
    assert sd.kit_candidate(kit, {"cues": [], "empty_reason": "Quiet demo."})["cues"] == []
    with pytest.raises(ValueError, match="empty_reason"):
        sheet(kit)
    with pytest.raises(ValueError, match="frame zero"):
        sheet(kit, choice("title"))
    p = sm.plan_of(kit)
    p["beats"][1]["layout"] = "full-graphic"
    put(kit / "plan.json", p)
    assert sd.kit_candidate(kit, {"cues": [], "empty_reason": "Requested voice only."})["cues"] == []
    with pytest.raises(ValueError, match="layout cue"):
        sheet(kit, choice())
    with pytest.raises(ValueError, match="approved move"):
        sheet(kit, choice("page"))
    assert sheet(kit, choice("page", "es-swish-blade", job="structure"))["cues"][0]["t"] == 7


def takeover(kit, proof=None):
    plan = sm.plan_of(kit)
    page = plan["beats"][1]
    page["layout"] = "full-graphic"
    if proof:
        page["proof_span"] = proof
    put(kit / "plan.json", plan)
    return plan


@pytest.mark.parametrize("proof", [[7, 8], {"start": 6.5, "end": 7.25}])
def test_takeover_keeps_other_cues_but_leaves_proof_audible(kit, proof, capsys):
    plan = takeover(kit, proof)
    result = sd.compose(kit, {"cues": [choice()]})
    assert [r["event_id"] for r in result["cues"]] == ["plate"]
    quiet, = result["silences"]
    assert (quiet["event_id"], quiet["t"], quiet["protect"]) == ("page", 7, "proof")
    assert "page" in capsys.readouterr().err
    with pytest.raises(ValueError, match="proof|placement"):
        sd.compose(kit, {"cues": [choice(), choice("page", "es-swish-blade", job="structure")]})
    put(kit / "sound.json", result)
    del plan["beats"][1]["proof_span"]
    put(kit / "plan.json", plan)
    with pytest.raises(ValueError, match="proof"):
        sm.rebind(kit, "the proof audio changed")


def test_purposeful_speech_gap_survives_other_edits_and_cannot_hide_a_cue(kit):
    takeover(kit)
    why = "The move masks the opening of the product name."
    gap = {"page": why}
    result = sd.compose(kit, {"cues": [choice()], "protect_speech": gap})
    note, = result["silences"]
    assert note == dict(event_id="page", t=7, protect="speech", why=why)
    put(kit / "sound.json", result)
    updated = sd.kit_candidate(kit, {"edits": [choice(name="es-knock-snap")]})
    assert updated["silences"] == result["silences"]
    restored = sd.kit_candidate(kit, {"edits": [choice("page", "es-swish-blade", job="structure")]})
    assert not restored.get("silences")
    with pytest.raises(ValueError, match="both|same|already"):
        sd.kit_candidate(kit, {"cues": [choice("page", "es-swish-blade")], "protect_speech": gap})
    for incorrect in [{"plate": why}, {"unknown": why}, {"page": "  "}, ["page"]]:
        with pytest.raises(ValueError, match="protect_speech"):
            sd.kit_candidate(kit, {"cues": [choice()], "protect_speech": incorrect})
    result["silences"][0]["t"] = 8
    assert sm.check_sheet(kit, candidate=result) != 0


def test_spacing_exception_is_visible_and_rechecked(kit):
    plan = takeover(kit)
    plan["beats"][0]["actions"][0]["t"] = 6.25
    put(kit / "plan.json", plan)
    result = sd.compose(kit, {"cues": [choice()]})
    assert result["silences"][0]["protect"] == "spacing"
    put(kit / "sound.json", result)
    with pytest.raises(ValueError, match="layout cue"):
        sd.kit_candidate(kit, {"edits": [dict(event_id="plate", drop=True), choice("bars")]})
    plan["beats"][1]["layout"] = "split"
    put(kit / "plan.json", plan)
    with pytest.raises(ValueError, match="quiet event"):
        sm.rebind(kit, "back to split")


def test_no_out_of_palette_sound_or_changed_slice_even_with_matching_name(kit):
    with pytest.raises(ValueError, match="vetted"):
        sheet(kit, choice(name="../whoosh"))
    with pytest.raises(ValueError, match="requested_by"):
        sheet(kit, choice(name="deep-hit"))
    assert sheet(kit, choice(name="deep-hit", requested_by="test request"))["cues"][0]["requested_by"]
    (kit / "assets/sfx/es-knock-plastic.wav").write_bytes(b"other bytes")
    with pytest.raises(ValueError, match="approved palette"):
        sheet(kit, choice())


def test_no_silent_file_substitutions_and_no_formulas(kit):
    with pytest.raises(ValueError, match="unknown event"):
        sheet(kit, choice("missing"))
    with pytest.raises(ValueError, match="until"):
        sheet(kit, choice("typing", "typing"))
    with pytest.raises(ValueError, match="until"):
        sheet(kit, choice("bars", "es-count-key-8"))
    with pytest.raises(ValueError, match="does not fit"):
        sheet(kit, choice("bars", "es-count-key-8", until=5))
    with pytest.raises(ValueError, match="offset_ms"):
        sheet(kit, choice(offset_ms=-10))
    with pytest.raises(ValueError, match="finite"):
        sheet(kit, choice(trim_db=float("nan")))
    with pytest.raises(ValueError, match="unsupported"):
        sheet(kit, choice(event_count_target=8))
    assert sheet(kit, choice(offset_ms=0))["cues"][0]["meter"]["attack_ms"] == 0


def test_cta_proof_and_tails_block_before_publication(kit):
    for span in ([1.32, 1.50], {"start": 1.32, "end": 1.50}):
        plan = sm.plan_of(kit)
        plan["beats"][0]["proof_span"] = span
        put(kit / "plan.json", plan)
        with pytest.raises(ValueError, match="placement"):
            sd.compose(kit, {"cues": [choice()]})
    with pytest.raises(ValueError, match="placement"):
        sd.compose(kit, {"cues": [choice("cta")]})
    assert not (kit / "sound.json").exists()


def test_guarded_note_edit_preserves_other_cues(kit, monkeypatch):
    baseline = sheet(kit, choice(), choice("bars", "es-count-key-8", until=3.6))
    path = kit / "sound.json"
    put(path, baseline)
    with pytest.raises(ValueError, match="checkout"):
        sd.approved_kit(kit)
    monkeypatch.setattr(sd, "ROOT", kit.parents[3])
    with pytest.raises(ValueError, match="approval"):
        sd.compose(kit, {"edits": [choice()]}, write=True)
    digest = sm.file_hash(path)
    monkeypatch.setattr(sd, "approved_kit", lambda project: "test-picture")
    edits = {"edits": [choice(name="es-knock-snap", trim_db=-2)]}
    updated = sd.kit_candidate(kit, edits)
    assert updated["cues"][1] == baseline["cues"][1]
    with pytest.raises(ValueError, match="base_sha256"):
        sd.commit_sheet(kit, edits, updated, "test-picture")
    with pytest.raises(ValueError, match="picture changed"):
        sd.commit_sheet(kit, {**edits, "base_sha256": digest}, updated, "different-picture")
    assert sm.file_hash(path) == digest
    sd.commit_sheet(kit, {**edits, "base_sha256": digest}, updated, "test-picture")
    assert sm.sheet_of(kit) == updated and sd.inspect_sheet(kit)["base_sha256"] != digest
    assert len(sd.kit_candidate(kit, {"edits": [{"event_id": "plate", "drop": True}]})["cues"]) == 1
    with pytest.raises(ValueError, match="drop"):
        sd.kit_candidate(kit, {"edits": [{"event_id": "missing", "drop": True}]})
    (kit / "index.html").write_text("changed", encoding="utf8")
    with pytest.raises(ValueError, match="current picture"):
        sd.kit_candidate(kit, edits)


def test_kit_write_disallows_unreviewed_raw_change_even_with_picture_approval(kit, monkeypatch):
    import edit_evidence as ev
    home = kit.parents[1]
    monkeypatch.setattr(sd, "ROOT", kit.parents[3])
    monkeypatch.setattr(ev, "latest", lambda root: {"source": "current", "file_sha256": "fixture"})
    monkeypatch.setattr(ev, "approval_of", lambda root, pic: "approved")
    put(home / "run.json", {"editor": {"version": 3}})
    (home / "raw").mkdir()
    put(home / "raw/session.json", {"id": "fixture"})
    with pytest.raises(ValueError, match="cut"):
        sd.approved_kit(kit)
    assert not (kit / "sound.json").exists()


def test_count_window_and_masking(kit):
    x = sd.slice_samples("es-count-key-8", kit / "assets" / "sfx")
    assert sd.count_crop(x, 500)[-1] == 500
    assert sd.count_crop(x, 300)[-1] == 300
    y = np.ones(int(.015 * sd.SR))
    speech = np.zeros(sd.SR)
    speech[int(.1*sd.SR):int(.145*sd.SR)] = .2
    assert sd.overlap_delay(speech, y, .1) >= 45
    assert sd.overlap_delay(np.zeros_like(speech), y, .1) == 20
    with pytest.raises(ValueError, match="silent"):
        sm.voice_reference(np.zeros(sd.SR))
    with pytest.raises(ValueError, match="fade_out"):
        sm.cue_graph([{**sheet(kit, choice())["cues"][0], "fade_out": 5}], kit)


def test_stale_timing_damaged_files_and_foreign_media(kit):
    current = sheet(kit, choice())
    current["cues"][0]["t"] += .1
    assert sm.check_sheet(kit, candidate=current) == 1
    current["cues"][0]["t"] -= .1
    original = kit / current["cues"][0]["file"]
    current["cues"][0]["file"] = str(Path(sm.SFX) / original.name)
    assert sm.check_sheet(kit, candidate=current) == 1
    current["cues"][0]["file"] = original.relative_to(kit).as_posix()
    original.write_bytes(original.read_bytes()[:-8])
    assert sm.check_sheet(kit, candidate=current) == 1
    plan = sm.plan_of(kit)
    plan["beats"][0]["actions"][1]["event_id"] = "plate"
    put(kit / "plan.json", plan)
    with pytest.raises(ValueError, match="duplicated"):
        sheet(kit, choice())


def test_stage_fresh_kit_and_repeat_preserve_picture_and_only_copy_selected(kit, monkeypatch, capsys):
    import io
    folder = kit / "assets/sfx"
    folder.rename(kit / "unused-fixture-slices")
    revision = sm.picture_rev(kit)
    brief = {"cues": [choice(), choice("bars", "es-count-key-8", until=3.6)]}
    monkeypatch.setattr(sd, "ROOT", kit.parents[3])
    with pytest.raises(ValueError, match="approval"):
        sd.stage(kit, brief)
    assert not folder.exists()
    monkeypatch.setattr(sd, "approved_kit", lambda p: "test-picture")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(brief).encode("utf-8-sig"))))
    assert sd.main(["stage", str(kit)]) == 0
    copied = ["es-count-key-8.wav", "es-knock-plastic.wav"]
    assert json.loads(capsys.readouterr().out) == {"copied": copied, "existing": []}
    assert sorted(p.name for p in folder.iterdir()) == copied
    files = list(folder.iterdir())
    assert all(p.stat().st_nlink == 1 and sm.file_hash(p) == sm.file_hash(Path(sm.SFX) / p.name) for p in files)
    before = [p.stat().st_mtime_ns for p in files]
    assert sd.stage(kit, brief) == {"copied": [], "existing": copied}
    assert before == [p.stat().st_mtime_ns for p in files]
    assert sm.picture_rev(kit) == revision and not (kit / "sound.json").exists()
    written = sd.compose(kit, brief, write=True)
    assert sm.sheet_of(kit) == written and written["picture_rev"] == revision


def test_stage_rejects_unvetted_invalid_and_colliding_files_before_copy(kit, monkeypatch):
    monkeypatch.setattr(sd, "approved_kit", lambda p: "test-picture")
    folder = kit / "assets/sfx"
    for row, why in [(choice(name="../whoosh"), "vetted"), (choice(name="deep-hit"), "requested_by"),
                     (choice("cta", "film-burn"), "placement")]:
        with pytest.raises(ValueError, match=why):
            sd.stage(kit, {"cues": [row]})
    hand_edit = folder / "es-knock-plastic.wav"
    hand_edit.write_bytes(b"keep this hand edit")
    with pytest.raises(ValueError, match="preserving different"):
        sd.stage(kit, {"cues": [choice(), choice("bars", "film-burn")]})
    assert hand_edit.read_bytes() == b"keep this hand edit"
    assert not (folder / "film-burn.wav").exists()
    assert not (kit / "sound.json").exists()


def test_stage_revision_requires_digest_and_preserves_previous_files(kit, monkeypatch):
    monkeypatch.setattr(sd, "approved_kit", lambda p: "test-picture")
    current = kit / "sound.json"
    put(current, sheet(kit, choice(), choice("bars", "es-count-key-8", until=3.6)))
    digest = sm.file_hash(current)
    edits = {"edits": [choice(name="es-knock-wood")]}
    with pytest.raises(ValueError, match="base_sha256"):
        sd.stage(kit, edits)
    assert not (kit / "assets/sfx/es-knock-wood.wav").exists()
    edits["base_sha256"] = digest
    assert sd.stage(kit, edits) == {"copied": ["es-knock-wood.wav"], "existing": []}
    assert sm.file_hash(current) == digest
    assert (kit / "assets/sfx/es-knock-plastic.wav").is_file()
    assert sd.stage(kit, {"base_sha256": digest, "edits": [{"event_id": "bars", "drop": True}]}) == {
        "copied": [], "existing": []}


def test_stage_refuses_linked_slice_and_racing_hand_edit(kit, monkeypatch):
    monkeypatch.setattr(sd, "approved_kit", lambda p: "test-picture")
    existing = kit / "assets/sfx/es-knock-plastic.wav"
    (kit / "synthetic-alias.wav").hardlink_to(existing)
    with pytest.raises(ValueError, match="linked"):
        sd.stage(kit, {"cues": [choice()]})
    new = kit / "assets/sfx/es-knock-wood.wav"
    original = Path.open

    def hand_edit(path, mode="r", *args, **kwargs):
        if path == new and mode == "xb":
            path.write_bytes(b"concurrent hand edit")
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", hand_edit)
    with pytest.raises(FileExistsError):
        sd.stage(kit, {"cues": [choice(name="es-knock-wood")]})
    assert new.read_bytes() == b"concurrent hand edit"


def test_pcm_duration_fast_path(kit, monkeypatch):
    monkeypatch.setattr(sm, "probe", lambda _p: pytest.fail("do not spawn ffprobe for a PCM slice"))
    assert abs(sm.slice_duration(kit / "assets/sfx/es-count-key-8.wav") - .570) < .002
    assert sm.check_sheet(kit, candidate=sheet(kit, choice())) == 0
