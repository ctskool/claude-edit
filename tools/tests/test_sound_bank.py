"""The same bundled recordings must work in kit choices and hand-built Shorts."""

from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/tests")]
import sound_bank as bank
import sound_design as sd
import sound_mix as sm
import sound_solve as ss
import sound_spot as spot
from test_sound_design_v3 import kit
from test_sound_look_v3 import look


def test_every_bundled_recording_and_timing_family():
    assert bank.verify() == 74
    assert len({s["family"] for s in ss.SHORTS_SFX.values()}) == 13
    assert set(ss.SHORTS_SFX) == {p.stem for p in Path(sm.SFX).glob("iv1-*.wav")}
    assert len(set(ss.SHORTS_SFX) & spot.TIMED_RUNS) == 19
    assert len(set(ss.SHORTS_SFX) & set(ss.MOVES)) == 11
    assert ss.FAMILY["strike"] == ["pencil-a", "pencil-b"]
    assert ss.MOVES is ss.FAMILY["move"]


def test_peak_search_requires_the_measured_time(monkeypatch):
    arc = ss.SHORTS_SFX["iv1-arc"]
    monkeypatch.setitem(arc, "peak_from_attack_ms", arc["peak_from_attack_ms"] + 5)
    with pytest.raises(ValueError, match="iv1-arc peak time differs"):
        bank.verify()


def test_precut_is_read_only_and_must_match_its_checksum(tmp_path, monkeypatch):
    name = "iv1-socket"
    d = Path(sm.SFX)
    (tmp_path / "sfx.json").write_bytes((d / "sfx.json").read_bytes())
    p = tmp_path / (name + ".wav")
    p.write_bytes((d / p.name).read_bytes())
    monkeypatch.setattr(sm, "SFX", str(tmp_path))
    before = p.stat().st_mtime_ns
    sm.slices([name])
    assert p.stat().st_mtime_ns == before
    p.write_bytes((d / "iv1-cartridge.wav").read_bytes())
    for test in [lambda: sm.slices([name]), lambda: sd.slice_samples(name, tmp_path)]:
        with pytest.raises(ValueError, match="differs"):
            test()
    p.unlink()
    with pytest.raises(ValueError, match="missing"):
        sm.slices([name])


def test_normal_crop_matches_on_screen_changes():
    four = spot.runs("count", 3, 3.6, timing=True, ticks=4)
    assert [r["name"] for r in four] == ["iv1-four"]
    assert four[0]["ticks_ms"] == [0, 200, 400, 600]
    rows = bank.search("count", span_ms=967, ticks=7)
    assert [r["name"] for r in rows] == ["iv1-carbon"]
    assert rows[0]["ticks_ms"] == [72, 207, 337, 472, 607, 737, 967]
    assert rows[0]["ticks_ms"] == spot.runs("count", 12.033333, 13, timing=True, ticks=7)[0]["ticks_ms"]
    assert bank.search("count", span_ms=1130, ticks=7) == []
    assert bank.search("move", peak_ms=500)[0]["name"] == "iv1-arc"
    assert bank.search(query="CONNECTOR")[0]["name"] == "iv1-socket"
    assert bank.search("type", span_ms=1500)[0]["name"] == "iv1-command"
    assert bank.search("type", span_ms=2040)[0]["name"] == "iv1-prompt"
    for kind, n in (("typing", 5), ("count", 1), ("count", 2.5), ("count", False)):
        with pytest.raises(ValueError, match="ticks"):
            spot.runs(kind, 1, 2, ticks=n)


@pytest.mark.parametrize("options", [
    dict(family="move", span_ms=90), dict(peak_ms=-1), dict(family="count", ticks=1),
    dict(family="type", ticks=4), dict(family="click", ticks=5), dict(family="unknown"),
])
def test_invalid_search_inputs(options):
    with pytest.raises(ValueError):
        bank.search(**options)


def test_full_set_in_both_cue_formats():
    voice = .1 * np.sin(np.arange(8 * sm.SR) * (2 * np.pi * 223 / sm.SR))
    ref = sm.voice_reference(voice)
    for name, rec in ss.SHORTS_SFX.items():
        family = rec["family"]
        event = {"event_id": "seen", "t": 1.25, "what": rec["use"]}
        opts = spot.starting_level(name, {})
        assert opts == ({"trim_db": -1} if family in {"type", "count"} else {})
        if family == "count":
            hits = sd.bursts(sd.slice_samples(name, Path(sm.SFX)))
            opts["until"] = 1.25 + (hits[-1] - hits[0]) / 1000
        if family == "type":
            opts["until"] = 1.25 + rec["to"] - (rec["attack_ms"] + 12) / 1000
        row = dict(name=name, event_id="seen", why=rec["use"], job="main", **opts)

        def make(look):
            return sd.cue(row, event, voice, ref, [], Path(sm.SFX), ss.SHORTS_SFX, look=look)

        composed, baked = make(False), make(True)
        assert composed.pop("file") == "assets/sfx/" + name + ".wav"
        assert baked.pop("file") == name + ".wav"
        assert composed == baked
        assert baked["gain"] > 0 and baked["meter"]["peak_dbfs"] <= -8
        assert baked["dur"] > 0 and 0 <= baked["meter"]["attack_ms"] <= 80
        if family == "count":
            assert abs(baked["meter"]["last_tick"] - opts["until"]) <= .02001
        if family in {"type", "count"}:
            assert spot.starting_level(name, {"trim_db": -4}) == {"trim_db": -4}
            del row["until"]
            with pytest.raises(ValueError, match="needs until"):
                make(True)


def test_kit_composition_checks_each_selected_file(kit):
    names = ["iv1-socket", "iv1-four", "iv1-prompt"]
    dest = kit / "assets/sfx"
    for name in names:
        (dest / (name + ".wav")).write_bytes((Path(sm.SFX) / (name + ".wav")).read_bytes())
    brief = spot.draft({"cues": [
        dict(name=names[0], event_id="plate", job="main", why="The plug clicks home."),
        dict(name=names[1], event_id="bars", job="main", why="Four steps.", until=3.9),
        dict(name=names[2], event_id="typing", job="detail", why="A prompt fills.", until=7.12),
    ]})
    sheet = sd.compose(kit, brief, write=False)
    assert [Path(r["file"]).stem for r in sheet["cues"]] == names
    assert not (kit / "sound.json").exists()
    (dest / "iv1-four.wav").write_bytes((dest / "iv1-socket.wav").read_bytes())
    with pytest.raises(ValueError, match="approved palette"):
        sd.kit_candidate(kit, brief)
    assert sm.check_sheet(kit, candidate=sheet) != 0


@pytest.mark.parametrize("look", ["sky", "blueprint"], indirect=True)
def test_sound_preview_leaves_picture_intact(look, tmp_path):
    spec, _, review, whole, _ = look
    original = [sm.file_hash(p) for p in (review, whole)]
    spec.SOUNDS = [(1.2, "iv1-cartridge", "main", "The cartridge locks into the slot.")]
    result = tmp_path / "shorts-sfx-cues.wav"
    lines = sd.look_stem(spec, result, voice_path=spec.VOICE)
    assert len(lines) == 1 and "iv1-cartridge" in lines[0]
    assert result.is_file() and len(sm.decode(result)) == int(spec.END * sm.SR)
    assert [sm.file_hash(p) for p in (review, whole)] == original
