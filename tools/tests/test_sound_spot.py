"""Local fixtures only. No production projects, services or decisions."""

import json
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import sound_mix as sm
import sound_spot as sp
from finish import check_timing


def put(p, data):
    p.write_text(json.dumps(data), encoding="utf8")


def change(path, f):
    data = json.loads(path.read_text())
    f(data)
    put(path, data)


@pytest.fixture
def kit(tmp_path):
    home = tmp_path / "work" / "a name"
    p = home / "v2" / "editorial"
    (p / "assets").mkdir(parents=True)
    v = p / "assets" / "voice.wav"
    with wave.open(str(v), "wb") as w:
        w.setparams((1, 2, sp.SR, 0, "NONE", ""))
        t = np.arange(9 * sp.SR) / sp.SR
        w.writeframes((2500 * np.sin(t * 223 * 2 * np.pi)).astype("<i2").tobytes())
    (p / "index.html").write_text('<audio id="voice" src="assets/voice.wav"></audio>', encoding="utf8")
    anchor = dict(event_id="title", t=0.1, what="A block changes")
    action = dict(event_id="latch", t=1.5, what="Second block locks in")
    layout = dict(event_id="switch", t=4.2, what="Takeover")
    beat = dict(
        id="one",
        start=0,
        end=4,
        layout="split",
        anchor=anchor,
        actions=[action],
        sub_anchors=[],
        proof_span=None,
    )
    plan = dict(
        duration=9,
        cta_start=8,
        beats=[beat, dict(beat, id="two", start=4, end=9, layout="full-graphic", anchor=layout, actions=[])],
    )
    put(p / "plan.json", plan)
    put(
        p / "events.json",
        dict(
            html_sha256=sm.file_hash(p / "index.html"),
            events=[
                dict(anchor, target="#b1-head", kind="anchor", expect="present", beat_id="one"),
                dict(action, target="#replacement", kind="action", expect="change", beat_id="one"),
                dict(layout, target="#wide", kind="anchor", expect="appear", beat_id="two"),
            ],
        ),
    )
    put(home / "words.json", [dict(text="block", start=1.4, end=1.8)])
    put(home / "beats.json", plan)
    return p


def choices(**edits):
    return dict(
        dict(
            event_id="latch",
            job="main",
            why="Feel the replacement seat.",
            choices=["es-knock-snap", {"name": "es-knock-snap", "trim_db": -6}],
        ),
        **edits,
    )


def test_map_identifies_heading_and_layout(kit):
    rows = sp.map_events(kit)
    assert [r["review"] for r in rows] == [["check actual action"], [], ["layout"]]
    assert rows[1]["target"] == "#replacement"
    assert sp.layout_hint(rows[1]) == ""
    assert "no offset" in sp.layout_hint(rows[2])
    assert rows[2]["layout_s"] == 4


@pytest.mark.parametrize(
    ("mark", "hint"),
    [
        (4.0, ""),
        (4.072, "0 to 8"),
        (4.08, "try offset_ms 0."),
        (4.1, "no offset"),
        (3.98, "20 to 80"),
        (3.71, "no offset"),
    ],
)
def test_layout_marker_shows_the_remaining_offset_range(mark, hint):
    result = sp.layout_hint(dict(layout_s=4, t=mark))
    assert hint in result if hint else result == ""


def test_layout_attack_observes_the_audio_crop():
    pcm = np.zeros(sp.SR)
    pcm[sp.SR // 10 : sp.SR // 5] = 0.05
    cue = dict(at=6.99, dur=0.25, media_start=0.06, meter={"attack_ms": 1})
    assert sp.check_layout_attack(cue, pcm, 7) == 30
    assert sp.check_layout_attack(dict(cue, dur=0.01), pcm, 7) is None
    assert sp.check_layout_attack(dict(cue, media_start=0.5), pcm, 7) is None


def test_word_replay_uses_matched_voiced_blocks_not_empty_pauses():
    t = np.arange(sp.SR) / sp.SR
    y = np.repeat((0.1 * np.sin(2 * np.pi * 650 * t))[:, None], 2, axis=1)
    words = [
        dict(start=0.1, end=0.21, text="early"),
        dict(start=0.4, end=0.56, text="one"),
        dict(start=0.56, end=0.56, text="empty"),
        dict(start=0.72, end=0.9, text="pause"),
    ]
    voice = y.copy()
    voice[round(0.60 * sp.SR) :] = 0
    power = sp.speech_bins(voice)
    cue = y / 4
    cue[round(0.3 * sp.SR) :] *= 2
    rows = sp.word_levels(words, power, cue)
    assert [x["word"] for x in rows] == ["one", "early"]
    assert [x["effect_minus_voice_db"] for x in rows] == pytest.approx([-6, -12], abs=0.12)
    partial = sp.word_levels(words, power, cue[round(0.327 * sp.SR) :], round(0.327 * sp.SR))
    assert len(partial) == 1 and partial[0]["effect_minus_voice_db"] == rows[0]["effect_minus_voice_db"]
    assert sp.word_levels(words, power, np.zeros_like(y)) == []
    cue[:, 1] *= -1
    assert sp.word_levels(words, power, cue) == []


def test_replay_finds_short_burst_against_long_word():
    t = np.arange(2 * sp.SR) / sp.SR
    v = np.repeat((0.12 * np.sin(2 * np.pi * 1000 * t))[:, None], 2, axis=1)
    effects = v * 0.25
    effects[sp.SR :] = 0
    effects[round(1.3 * sp.SR) : round(1.32 * sp.SR)] = v[round(1.3 * sp.SR) : round(1.32 * sp.SR)] * 0.5
    words = [dict(start=i / 10, end=(i + 1) / 10, text=str(i)) for i in range(8)]
    words.append(dict(start=1, end=1.9, text="long name"))
    rows = sp.word_levels(words, sp.speech_bins(v), effects)
    assert rows[-1]["word"] == "long name"
    assert rows[-1]["effect_minus_voice_db"] < -22
    assert rows[-1]["burst_over_mean_voice_db"] == pytest.approx(-6.0, abs=0.2)
    assert rows[-1]["t"] == pytest.approx(1.31)
    assert sp.brief_contacts(rows) == [rows[-1]]
    assert not sp.brief_contacts(rows[:6])
    assert not sp.brief_contacts([])


def test_short_unmeasured_words_near_real_effects_get_a_listen_but_no_level(kit, tmp_path):
    words = [
        dict(start=0.1, end=0.1, text="away"),
        dict(start=1.4, end=1.4, text="from"),
        dict(start=1.575, end=1.58, text="to"),
        dict(start=1.81, end=2.04, text="next"),
        dict(start=1.98, end=1.98, text="after"),
    ]
    put(kit.parents[1] / "words.json", words)
    trial = sp.audition(kit, choices(options={"offset_ms": 0}), tmp_path / "gaps")["takes"][0]
    assert trial["shape"]["untimed"] == [dict(word="from", t=1.4), dict(word="to", t=1.575)]
    assert not trial["shape"]["words"]
    no_cue = []
    y = np.zeros((sp.SR * 3, 2))
    assert sp.word_levels(words, sp.speech_bins(y), y, untimed=no_cue) == []
    assert no_cue == []


def test_whole_sheet_replay_agrees_with_a_single_take_and_rejects_stale(kit, tmp_path):
    a = sp.audition(kit, choices(), tmp_path / "latch")["takes"][0]
    b = sp.audition(
        kit, choices(event_id="switch", job="structure", choices=["es-swish-soft"]), tmp_path / "switch"
    )["takes"][0]
    for t in [a, b]:
        dst = kit / t["cue"]["file"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((Path(sm.SFX) / dst.name).read_bytes())
    sheet = dict(version=1, cues=[a["cue"], b["cue"]], picture_rev=sm.picture_rev(kit))
    path = tmp_path / "study.json"
    put(path, sheet)
    layouts = []
    assert sp.review_words(kit, path, layouts=layouts) == a["shape"]["words"]
    ms = b["shape"]["from_layout_ms"]
    assert ms == 200 + b["cue"]["meter"]["attack_ms"]
    assert layouts == [dict(event_id="switch", layout_s=4, attack_ms=ms)]
    assert not (kit / "sound.json").exists()
    put(kit / "sound.json", sheet)
    assert sp.review_words(kit)[0]["word"] == "block"
    change(kit / "sound.json", lambda d: d.update(picture_rev="stale"))
    with pytest.raises(ValueError, match="current kit"):
        sp.review_words(kit)
    with (kit / a["cue"]["file"]).open("ab") as f:
        f.write(b"hand edit")
    with pytest.raises(ValueError, match="differs"):
        sp.review_words(kit, path)


@pytest.mark.parametrize("name", ["sky", "blueprint", "prism"])
def test_replay_uses_bound_look_audio_only(kit, name):
    p = kit.with_name(name)
    kit.rename(p)
    (p / "short.py").write_text('raise RuntimeError("never import")')
    fx = p / "assets/cues.wav"
    fx.write_bytes((p / "assets/voice.wav").read_bytes())
    names = ["assets/voice.wav", "assets/cues.wav"]
    put(p / "engine.json", {"audio_inputs": {n: sm.file_hash(p / n) for n in names}})
    assert sp.review_words(p)[0]["effect_minus_voice_db"] == 0
    with pytest.raises(ValueError, match="stem"):
        sp.review_words(p, p / "sound.json")
    with fx.open("ab") as f:
        f.write(b"changed")
    with pytest.raises(ValueError, match="stale"):
        sp.review_words(p)


def test_stale_or_missing_targets(kit, tmp_path):
    change(kit / "events.json", lambda d: d["events"][1].update(target=None))
    with pytest.raises(ValueError, match="binding"):
        sp.audition(kit, choices(), tmp_path / "bad")
    change(kit / "events.json", lambda d: d["events"][1].update(t=2.0))
    with pytest.raises(ValueError, match="stale"):
        sp.map_events(kit)
    change(kit / "events.json", lambda d: d["events"].pop())
    with pytest.raises(ValueError, match="missing"):
        sp.map_events(kit)


def test_voice_control_precise_trim_and_no_project_writes(kit, tmp_path):
    def identities():
        return {p: sm.file_hash(p) for p in kit.parents[1].rglob("*") if p.is_file()}

    before = identities()
    out = tmp_path / "study"
    info = sp.audition(kit, choices(), out)
    assert identities() == before
    assert [r["cue"]["stressed_word"] for r in info["takes"]] == ["block", "block"]
    assert info["shared_gain"] == 1
    x = sp.read_pcm(out / "listen.wav")
    with wave.open(str(out / "narrow.wav")) as w:
        assert w.getnchannels() == 1 and w.getnframes() == len(x)
    gap = 8 * sp.FRAME
    step = (len(x) + gap) // 3
    n = step - gap
    a, b = x[step : step + n] - x[:n], x[2 * step :] - x[:n]
    assert 20 * np.log10(np.linalg.norm(a) / np.linalg.norm(b)) == pytest.approx(6, abs=0.01)
    assert np.all(a[: sp.SR] == 0)
    assert np.all(a[2 * sp.SR :] == 0)
    assert abs(info["takes"][0]["reel_s"] - step / sp.SR) < 0.00006
    assert (out / "report.json").is_file()
    with pytest.raises(ValueError, match="new folder"):
        sp.audition(kit, choices(), out)
    with pytest.raises(ValueError, match="outside"):
        sp.audition(kit, choices(), kit / "study")


def test_blind_replay_hides_the_order_until_reveal(kit, tmp_path):
    pair = tmp_path / "covered"
    spec = choices()
    regular = tmp_path / "reference"
    sp.audition(kit, spec, regular)
    proc = subprocess.run(
        [sys.executable, "-B", str(Path(sp.__file__)), "listen", str(kit), str(pair), "--blind"],
        input=json.dumps(spec).encode(),
        capture_output=True,
        check=True,
    )
    assert (
        b"hidden repeat" in proc.stdout and b"es-knock" not in proc.stdout and b"Voice first" not in proc.stdout
    )
    result = json.loads((pair / "report.json").read_text())
    order = [row["take"] for row in result["blind"]]
    assert len(order) == 4 and set(order) == {0, 1, 2}
    for filename in ("listen.wav", "narrow.wav"):
        with wave.open(str(regular / filename)) as f:
            gap = 8 * sp.FRAME
            step = (f.getnframes() + gap) // 3
            width = f.getnchannels() * f.getsampwidth()
            base = f.readframes(f.getnframes())
        with wave.open(str(pair / filename)) as f:
            assert f.getnframes() == 4 * step - gap
            for i, entry in enumerate(result["blind"]):
                assert round(entry["reel_s"] * 30) == i * step // sp.FRAME
                start = entry["take"] * step * width
                f.setpos(i * step)
                expected = base[start : start + (step - gap) * width]
                assert f.readframes(step - gap) == expected
                if filename == "listen.wav":
                    assert entry["file"] == f"{i + 1:02d}.wav"
                    with wave.open(str(pair / entry["file"])) as numbered:
                        assert numbered.getparams()[:3] == (2, 2, sp.SR)
                        assert numbered.getnframes() == step - gap
                        assert numbered.readframes(step) == expected
                    assert (result["source_end"] - result["source_start"]) * sp.SR == pytest.approx(step - gap)
    assert [r["choice"]["name"] for r in result["takes"]] == ["es-knock-snap"] * 2
    for i, take in enumerate(result["takes"], 1):
        assert take["reel_s"] == result["blind"][order.index(i)]["reel_s"]


@pytest.mark.parametrize(
    "bad",
    [
        {"event_id": "unknown"},
        {"t": 2},
        {"choices": ["whoosh-b"]},
        {"choices": ["whoosh-a"]},
        {"choices": ["impact"]},
        {"choices": ["../extra"]},
        {"event_id": "switch"},
        {"options": {"offset_ms": 90}},
        {"options": {"trim_db": 2}},
        {"choices": ["typing"]},
        {"choices": []},
        {"options": {"event_id": "title"}},
        {"choices": [{"name": "click", "gain": 1}]},
    ],
)
def test_wrong_event_or_ineligible_choice(kit, tmp_path, bad):
    with pytest.raises(ValueError):
        sp.audition(kit, choices(**bad), tmp_path / "no")
    assert not (tmp_path / "no").exists()


def test_protected_spans_and_camera(kit, tmp_path):
    out = tmp_path / "no"
    change(kit / "plan.json", lambda p: p["beats"][0].update(proof_span=[1.55, 1.75]))
    with pytest.raises(ValueError, match="proof"):
        sp.audition(kit, choices(), out)
    change(kit / "plan.json", lambda p: p["beats"][0].update(proof_span={"start": 1.44, "end": 1.499}))
    with pytest.raises(ValueError, match="proof"):
        sp.audition(kit, choices(options=dict(offset_ms=0)), out)
    change(kit / "plan.json", lambda p: p["beats"][0].update(proof_span=None, layout="full-face"))
    with pytest.raises(ValueError, match="full-face"):
        sp.audition(kit, choices(), out)
    change(kit / "events.json", lambda e: e["events"][1].update(target="#face"))
    with pytest.raises(ValueError, match="camera"):
        sp.audition(kit, choices(), out)
    assert not out.exists()


@pytest.mark.parametrize("name", ["sky", "blueprint", "prism"])
def test_looks_use_parent_timeline_without_importing_spec(kit, tmp_path, name):
    p = kit.with_name(name)
    kit.rename(p)
    (p / "short.py").write_text('raise RuntimeError("Never execute")')
    put(p / "plan.json", {"beats": []})
    c = choices()
    del c["event_id"]
    with pytest.raises(ValueError, match="CTA"):
        sp.audition(p, dict(c, t=7.98), tmp_path / "no")
    ok = sp.audition(p, dict(c, t=1.5), tmp_path / "yes")
    assert len(ok["takes"]) == 2


def test_late_rise_true_mono_and_quiet_voice():
    x = np.full((sp.SR, 2), 0.01)
    x[sp.SR // 2 :] *= 4
    assert sp.motion(x, 0)["rise_db"] == pytest.approx(12.0, abs=0.1)
    x[:, 1] *= -1
    stats = sp.balance(x, np.zeros_like(x))
    assert stats["narrow_change_db"] < -80 and "relative_db" not in stats


def test_no_publication_if_sources_change(kit, tmp_path, monkeypatch):
    original = sp.sample

    def touched(*args):
        put(kit.parents[1] / "words.json", [])
        return original(*args)

    monkeypatch.setattr(sp, "sample", touched)
    with pytest.raises(ValueError, match="source changed"):
        sp.audition(kit, choices(), tmp_path / "no")
    assert not (tmp_path / "no").exists()


def test_picture_comparison_clock_and_correct_narration(kit, tmp_path):
    def make(audio, dst):
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=90x160:r=30:d=9",
                *audio,
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                str(dst),
            ],
            check=True,
        )

    bad = tmp_path / "other.mp4"
    make(["-f", "lavfi", "-i", "sine=frequency=818:duration=9"], bad)
    with pytest.raises(ValueError, match="narration"):
        sp.trace(bad, 1.32, 1.9, (0, 0, 0.8, 0.8), kit)
    with pytest.raises(ValueError, match="narration"):
        sp.audition(kit, choices(), tmp_path / "bad", bad)
    assert not (tmp_path / "bad").exists()
    good = tmp_path / "correct.mp4"
    make(["-i", str(kit / "assets/voice.wav")], good)
    rows = sp.trace(good, 1.32, 1.91, (0, 0, 0.8, 0.8), kit)
    assert rows[0]["word"] == rows[-1]["word"] == ""
    assert next(r for r in rows if r["frame"] == 45)["word"] == "block"
    assert all(-45 < r["voice_dbfs"] < -15 for r in rows)
    report = sp.audition(kit, choices(), tmp_path / "ok", good)
    timing = check_timing(tmp_path / "ok/compare.mp4")
    assert timing["end_samples"] == report["video"]["frames"] * sp.FRAME
    assert report["video"]["voice_correlation"] > 0.95

    def first_frame(path, frame):
        pixels = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-vf",
                f"select=eq(n\\,{frame}),scale=90:160",
                "-frames:v",
                "1",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            ],
            check=True,
            capture_output=True,
        ).stdout
        return np.frombuffer(pixels, dtype=np.uint8).astype(float)

    reference = first_frame(good, round(report["source_start"] * 30))
    for position in [0] + [round(r["reel_s"] * 30) for r in report["takes"]]:
        frame = first_frame(tmp_path / "ok/compare.mp4", position)
        assert np.mean(abs(frame - reference)) < 4
    hidden = sp.audition(kit, choices(), tmp_path / "shuffled", good, blind=True)
    timing = check_timing(tmp_path / "shuffled/compare.mp4")
    assert timing["end_samples"] == hidden["video"]["frames"] * sp.FRAME
    assert len(hidden["blind"]) == 4 and hidden["video"]["frames"] > report["video"]["frames"]
    for trial in hidden["blind"]:
        frame = first_frame(tmp_path / "shuffled/compare.mp4", round(trial["reel_s"] * 30))
        assert np.mean(abs(frame - reference)) < 4


def test_last_literal_assignment_owns_the_binding(kit):
    owners = kit / "tools_local" / "owners.py"
    owners.parent.mkdir()
    owners.write_text(
        "EVENT_BINDS = {'latch':(None,'#placeholder','appear')}\n"
        "EVENT_BINDS: dict = {'latch':(None,'#replacement','change')}\n"
        "raise RuntimeError('never execute the project')"
    )
    assert sp.map_events(kit)[1]["target"] == "#replacement"
    for invalid in ("(None,'#replacement','present')", "(None,'#old','change')"):
        owners.write_text("EVENT_BINDS = {}\nEVENT_BINDS = {'latch':" + invalid + "}")
        with pytest.raises(ValueError, match="stale binding"):
            sp.map_events(kit)


def test_catches_an_action_added_to_a_table_that_gets_overwritten(kit):
    owners = kit / "tools_local" / "owners.py"
    owners.parent.mkdir()
    owners.write_text(
        "EVENT_BINDS = {'latch': (None, '#replacement', 'change')}\n"
        "EVENT_BINDS = {'skip': ('scene.sc-other', '#other', 'appear')}"
    )
    change(kit / "events.json", lambda d: d["events"][1].update(target=None, expect=None))
    with pytest.raises(ValueError, match="latch was overwritten"):
        sp.map_events(kit)


@pytest.mark.parametrize("bad", ["[]", "{'latch':False}", "{'latch':('missing',)}", "guess()"])
def test_unreadable_binding_table_is_actionable(kit, bad):
    owners = kit / "tools_local" / "owners.py"
    owners.parent.mkdir()
    owners.write_text("EVENT_BINDS = " + bad)
    with pytest.raises(ValueError, match="EVENT_BINDS"):
        sp.map_events(kit)


def test_rejects_stale_actor_kind_or_html(kit):
    owners = kit / "tools_local" / "owners.py"
    owners.parent.mkdir()
    # An older kit may initialize an empty table, followed by populated bindings.
    owners.write_text(
        "EVENT_BINDS = {}\nEVENT_BINDS = {'latch':(None,'#replacement')}\n"
        "raise RuntimeError('never import a spec')"
    )
    assert sp.map_events(kit)[1]["review"] == []
    owners.write_text("EVENT_BINDS = {'latch':(None,'#other')}")
    with pytest.raises(ValueError, match="stale binding"):
        sp.map_events(kit)
    owners.write_text("EVENT_BINDS = {'latch':(None,'#replacement')}")
    for key, wrong, correct in [("beat_id", "two", "one"), ("kind", "anchor", "action")]:
        change(kit / "events.json", lambda d, k=key, v=wrong: d["events"][1].update({k: v}))
        with pytest.raises(ValueError, match="stale"):
            sp.map_events(kit)
        change(kit / "events.json", lambda d, k=key, v=correct: d["events"][1].update({k: v}))
    (kit / "index.html").write_text("changed")
    with pytest.raises(ValueError, match="stale"):
        sp.map_events(kit)


def test_try_two_roles_isolates_emphasis_at_the_same_event(kit, tmp_path):
    same = {"name": "es-knock-snap", "offset_ms": 5}
    spec = choices(choices=[same, dict(same, job="detail", why="The following label gives the answer.")])
    a, b = sp.audition(kit, spec, tmp_path / "roles")["takes"]
    assert (a["choice"]["job"], b["cue"]["job"]) == ("main", "detail")
    assert b["cue"]["placement"].endswith(b["choice"]["why"])
    assert a["cue"]["at"] == b["cue"]["at"]
    assert 20 * np.log10(a["cue"]["gain"] / b["cue"]["gain"]) == pytest.approx(4, abs=0.01)
    with pytest.raises(ValueError, match="job"):
        sp.audition(kit, choices(choices=[dict(same, job="overdrive")]), tmp_path / "no")


def test_focus_renders_measures_and_exports_only_a_real_choice(kit, tmp_path):
    focus = choices(
        choices=[
            dict(name="es-page-next", offset_ms=15),
            dict(name=" es-page-next ", focus_s=1.715),
            dict(name="es-page-next", focus_s=1.50),
            dict(name="es-page-next", focus_s=1.90),
        ]
    )
    a, b, c, d = sp.audition(kit, focus, tmp_path / "one")["takes"]
    assert b["choice"]["name"] == "es-page-next" and "focus_s" not in b["choice"]
    assert 0 < b["choice"]["offset_ms"] < 80
    assert abs(b["shape"]["miss_ms"]) <= 1 and abs(a["shape"]["center_s"] - 1.715) > 0.03
    assert c["choice"]["offset_ms"] == 0 and c["shape"]["miss_ms"] > 0
    assert d["choice"]["offset_ms"] == 80 and d["shape"]["miss_ms"] < 0
    exported = b["choice"]
    cue = sp.audition(
        kit, choices(choices=[dict(name=exported["name"], offset_ms=exported["offset_ms"])]), tmp_path / "two"
    )["takes"][0]["cue"]
    assert cue == b["cue"]


@pytest.mark.parametrize(
    "item",
    [
        dict(name="es-knock-plastic", focus_s=1.49),
        dict(name="es-page-next", focus_s=8),
        dict(name="es-page-next", focus_s=1.6, offset_ms=30),
        dict(name="es-page-next", focus_s=1.8, until=1.7),
        dict(name="typing", focus_s=1.8, until=2.08),
        dict(name="es-count-key-8", focus_s=1.8, until=2.08),
        dict(name=" switch", focus_s=True),
        dict(name="not-approved", focus_s=1.54),
    ],
)
def test_focus_cannot_override_timing_or_source(kit, tmp_path, item):
    with pytest.raises(ValueError):
        sp.audition(kit, choices(choices=[item]), tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_local_trace_uses_visible_frames_and_crop_after_seek(tmp_path):
    dst = tmp_path / "match.mp4"
    frames = np.zeros((135, 80, 80), dtype=np.uint8)
    frames[94:, 0:35, 0:35] = 241
    frames[105:, 41:, 41:] = 110
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "-s",
            "80x80",
            "-r",
            "30",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "0",
            str(dst),
        ],
        check=True,
        input=frames.tobytes(),
    )
    region = [0, 0, 0.3, 0.3]
    rows = sp.trace(dst, 3.06, 3.7, region)
    assert rows[0]["frame"] == 92 and rows[-1]["frame"] == 110
    assert [r["frame"] for r in rows if r["change"] > 0.1] == [94]
    assert max(rows, key=lambda r: r["change"])["t"] == round(94 / 30, 6)
    assert max(r["change"] for r in sp.trace(dst, 3.06, 3.35, [0.6, 0.6, 1, 1])) == 0
    for start, end, box in [
        (-1, 2, region),
        (0, 0.01, region),
        (1, 11, region),
        (2, 5, region),
        (2, 3, [0.4, 0, 0.2, 0.2]),
        (2, 3, [0, 0, 0.01, 0.01]),
    ]:
        with pytest.raises(ValueError):
            sp.trace(dst, start, end, box)


def test_runs_identifies_actual_slices_without_changing_duration(kit, tmp_path):
    def original(rows):
        return [r for r in rows if not r["name"].startswith("iv1-")]

    assert original(sp.runs("count", 1.5, 2.467)) == [dict(name="es-count-key-12", first_ms=67, last_ms=967, ticks=12)]
    assert original(sp.runs("count", 1.5, 3)) == []
    assert {r["name"] for r in sp.runs("count", 1.5, 3)} == {"iv1-decimal", "iv1-rolling", "iv1-carry"}
    assert sp.runs("typing", 1.5, 91) == []
    for kind, end in [("count", 2.07), ("typing", 3.52)]:
        fits = sp.runs(kind, 1.5, end)
        assert fits
        options = [
            dict(name=r["name"], until=end, **({"offset_ms": r["min_offset_ms"]} if kind == "typing" else {}))
            for r in fits
        ]
        takes = sp.audition(kit, choices(choices=options), tmp_path / kind)["takes"]
        assert len(takes) == len(fits)
        if kind == "count":
            for t, r in zip(takes, fits, strict=True):
                assert t["cue"]["meter"]["last_tick"] == pytest.approx(1.5 + r["last_ms"] / 1000)
    with pytest.raises(ValueError):
        sp.runs("typing", 1.7, 1.5)


@pytest.mark.parametrize("length", [0.265, 0.32, 0.54, 0.57, 0.60, 0.867, 0.9, 0.967])
def test_tick_positions_match_the_real_cropped_take(kit, tmp_path, length):
    until = 1.5 + length
    options = sp.runs("count", 1.5, until, timing=True)
    assert options
    takes = []
    for index in range(0, len(options), 12):
        spec = choices(choices=[dict(name=r["name"], until=until) for r in options[index:index + 12]])
        takes.extend(sp.audition(kit, spec, tmp_path / f"audition-{index}")["takes"])
    for take, row in zip(takes, options, strict=True):
        hits = row["ticks_ms"]
        assert len(hits) == row["ticks"]
        assert hits[0] == row["first_ms"] and hits[-1] == row["last_ms"]
        assert take["shape"]["ticks_ms"] == hits
        assert all(a < b for a, b in zip(hits[:-1], hits[1:], strict=True))
        direct = sp.sample(take["cue"], row["name"])
        played = sp.sd.bursts(direct.mean(axis=1))
        assert played == [t - round((take["cue"]["at"] - 1.5) * 1000) for t in hits]


def test_a_tick_recording_can_lose_a_hit_when_shortened():
    a, b = [sp.runs("count", 1.5, end, timing=True)[0] for end in (2.367, 2.4)]
    assert a["name"] == b["name"] == "es-count-key-12"
    assert (a["ticks"], b["ticks"]) == (11, 12)
    assert (a["ticks_ms"][0], b["ticks_ms"][0]) == (7, 0)
    assert a["ticks_ms"][-1] - a["ticks_ms"][-2] == 270


def test_typing_can_fit_but_run_out_of_audible_keys():
    opts = {r["name"]: r for r in sp.runs("typing", 32.46, 34.48, timing=True)}
    assert opts["typing-b"]["raw_quiet_end_ms"] > 900
    assert opts["typing"]["raw_quiet_end_ms"] < 80
    for span in (0.005, 0.067, 0.31, 2.08, 5.94):
        for item in sp.runs("typing", 1.1, 1.1 + span, timing=True):
            assert 0 <= item["raw_quiet_end_ms"] <= round(span * 1000)


def test_phrase_cuts_seek_quiet_moments():
    v = np.full(6 * sp.SR, 0.05)
    v[55 * sp.FRAME - 740 : 55 * sp.FRAME + 740] = 0
    v[110 * sp.FRAME - 740 : 110 * sp.FRAME + 740] = 0
    words = [dict(start=2.0, end=3.48, text="term")]
    assert sp.quiet_edge(v, 66, -1, words) == 55 * sp.FRAME
    assert sp.quiet_edge(v, 93, 1, words) == 110 * sp.FRAME


def test_motion_end_uses_both_channels_and_the_real_energy():
    x = np.zeros((4800, 2))
    x[:2400, 0] = 0.1
    x[2400:, 1] = -0.2
    assert sp.motion(x, 0, end_sample=2400)["energy_after_pct"] == 80
    assert sp.motion(x, 0, end_sample=2400)["energy_95_from_end_ms"] == 47
    assert sp.motion(x, 0, end_sample=-100)["energy_after_pct"] == 100
    late = sp.motion(x, 0, end_sample=9600)
    assert late["energy_after_pct"] == 0 and late["energy_95_from_end_ms"] == -103
    assert "energy_after_pct" not in sp.motion(x, 0)


def test_the_visible_end_is_not_an_audio_trim(kit, tmp_path):
    spec = choices(
        choices=[
            dict(name="marker", offset_ms=20),
            dict(name="marker", offset_ms=0, until=1.66),
            dict(name="es-knock-snap", offset_ms=0),
        ]
    )
    without = sp.audition(kit, spec, tmp_path / "control")
    marked = sp.audition(kit, dict(spec, motion_end_s=1.66), tmp_path / "marked")
    assert [x["cue"] for x in without["takes"]] == [x["cue"] for x in marked["takes"]]
    for x in marked["takes"]:
        assert "motion_end_s" not in x["choice"]
        assert x["shape"]["motion_end_s"] == 1.66
    a, b, c = [x["shape"] for x in marked["takes"]]
    assert a["energy_after_pct"] == pytest.approx(67.7, abs=0.2)
    assert a["energy_95_from_end_ms"] > 80
    assert b["energy_after_pct"] == c["energy_after_pct"] == 0
    assert c["energy_95_from_end_ms"] < b["energy_95_from_end_ms"] < 0
    assert (tmp_path / "control/listen.wav").read_bytes() == (tmp_path / "marked/listen.wav").read_bytes()


def test_listen_keeps_the_end_of_a_long_gesture(kit, tmp_path):
    spec = choices(motion_end_s=3.9, choices=["es-knock-snap"])
    r = sp.audition(kit, spec, tmp_path / "long")
    assert r["source_end"] >= 3.9
    assert r["takes"][0]["shape"]["energy_95_from_end_ms"] < -2000


@pytest.mark.parametrize("stop", [None, True, 1.5, 1.499, 8.4, "2.5", float("inf")])
def test_movement_end_must_describe_this_gesture(kit, tmp_path, stop):
    with pytest.raises(ValueError, match="motion_end_s"):
        sp.audition(kit, choices(motion_end_s=stop), tmp_path / "stop")
    assert not (tmp_path / "stop").exists()


def test_fixed_tail_reuses_production_settings_and_exact_leading_audio(kit, tmp_path):
    spec = choices(options={"offset_ms": 0}, choices=["es-page-next", {"name": "es-page-next", "until": 1.6}])
    natural = sp.audition(kit, spec, tmp_path / "natural")
    gains = [a["cue"]["gain"] for a in natural["takes"]]
    assert max(gains) / min(gains) > 1.25
    r = sp.audition(kit, spec, tmp_path / "fixed", fixed_gain=True)
    assert r["fixed_gain"]["variable"] == "tail"
    assert r["fixed_gain"]["natural_gains"] == gains
    assert r["fixed_gain"]["spread_db"] > 2
    full, short = r["takes"]
    assert full["cue"]["gain"] == short["cue"]["gain"] == min(gains)
    assert "trim_db" not in full["choice"]
    assert short["choice"]["trim_db"] < -2
    a, b = (sp.sample(one["cue"], "es-page-next") for one in r["takes"])
    n = len(b) - round(short["cue"]["fade_out"] * sp.SR)
    assert len(a) > len(b) and n > 0
    assert np.array_equal(a[:n], b[:n])
    recovered = [dict(t["choice"]) for t in r["takes"]]
    for row in recovered:
        row.pop("event_id")
    replay = sp.audition(kit, choices(choices=recovered), tmp_path / "replay")
    assert [t["cue"] for t in replay["takes"]] == [t["cue"] for t in r["takes"]]
    assert (tmp_path / "replay/listen.wav").read_bytes() == (tmp_path / "fixed/listen.wav").read_bytes()


@pytest.mark.parametrize("look", ["editorial", "sky", "blueprint", "prism"])
def test_fixed_timing_uses_identical_audio_across_a_voice_level_change(kit, tmp_path, look):
    path = kit / "assets/voice.wav"
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, sp.SR, 0, "NONE", ""))
        t = np.arange(sp.SR * 9) / sp.SR
        f.writeframes((np.where(t < 1.58, 15000, 2600) * np.sin(t * 2 * np.pi * 400)).astype("<i2").tobytes())
    spec = choices(choices=[dict(name="es-page-next", offset_ms=i) for i in (0, 35, 80)])
    if look != "editorial":
        dest = kit.with_name(look)
        kit.rename(dest)
        kit = dest
        spec.pop("event_id")
        spec["t"] = 1.5
    trial = sp.audition(kit, spec, tmp_path / "matched", fixed_gain=True)
    stat = trial["fixed_gain"]
    assert stat["variable"] == "timing" and stat["spread_db"] > 1
    assert {t["cue"]["gain"] for t in trial["takes"]} == {min(stat["natural_gains"])}
    base = trial["takes"][0]
    proof = sp.sample(base["cue"], "es-page-next")
    for t in trial["takes"]:
        assert np.array_equal(proof, sp.sample(t["cue"], "es-page-next"))
        assert t["cue"]["meter"]["attack_ms"] == t["choice"]["offset_ms"]
        assert t["choice"].get("trim_db", 0) <= 0
        assert t["cue"]["meter"]["peak_dbfs"] <= -8
        assert t["cue"]["meter"]["below_voice_db"] >= 11


def test_fixed_trim_can_leave_a_peak_ceiling_without_boosting_other_cues():
    def realization(r):
        val = min(0.2, 10 ** (r.get("trim_db", 0) / 20) * (2 if r["offset_ms"] == 0 else 0.06))
        gain = np.floor(val * 1e7) / 1e7
        if not gain:
            raise ValueError("one trim mutes the cue, omit this event instead")
        return dict(gain=gain, at=r["offset_ms"] / 1000, media_start=0, dur=0.24)

    rows = [dict(job="main", name="one", offset_ms=t, trim_db=-1) for t in (0, 80)]
    plans = [(r, realization(r), None) for r in rows]
    goal = sp.match_gains(plans, realization)["gain"]
    assert plans[0][0]["trim_db"] < -30 and plans[1][0]["trim_db"] == -1
    assert all(realization(p[0])["gain"] == goal for p in plans)


@pytest.mark.parametrize(
    "options",
    [
        ["es-page-next"],
        ["es-page-next", "es-knock-snap"],
        ["es-page-next", "es-page-next"],
        ["es-page-next", dict(name="es-page-next", trim_db=-2)],
        ["es-page-next", dict(name="es-page-next", job="detail")],
        ["es-page-next", dict(name="es-page-next", offset_ms=60, until=1.66)],
        [dict(name="es-count-key-12", until=2.367), dict(name="es-count-key-12", until=2.4)],
    ],
)
def test_fixed_gain_refuses_confounded_trials(kit, tmp_path, options):
    with pytest.raises(ValueError, match="fixed gain"):
        sp.audition(kit, choices(choices=options), tmp_path / "no", fixed_gain=True)
    assert not (tmp_path / "no").exists()


def test_guide_replays_the_actual_crop_and_identical_mix(kit, tmp_path):
    entry = choices(options=dict(offset_ms=20), choices=["bell", dict(name="bell", until=1.81)])
    out = tmp_path / "identical"
    control = tmp_path / "normal"
    sp.audition(kit, entry, control)
    info = sp.audition(kit, entry, out, guide=True)
    for path in ["listen.wav", "narrow.wav"]:
        assert (out / path).read_bytes() == (control / path).read_bytes()
    assert info["guide"]["solo_gain_db"] == 6
    assert len(info["guide"]["files"]) == 2
    count = round((info["source_end"] - info["source_start"]) * sp.SR)
    step = count + 8 * sp.FRAME
    mix = sp.read_pcm(out / "listen.wav")
    for f, t in zip(info["guide"]["files"], info["takes"], strict=True):
        x = sp.read_pcm(out / f["file"])
        fx = sp.sample(t["cue"], "bell") * info["shared_gain"] * 10 ** (0.3)
        a = round(0.2 * sp.SR)
        b = a + len(fx)
        assert (x[:a] == 0).all()
        assert np.max(np.abs(x[a:b] - fx)) < 2 / 32768
        assert f["mix_sample"] == b + round(0.4 * sp.SR)
        assert not x[b : f["mix_sample"]].any()
        z = f["take"] * step
        assert np.array_equal(x[f["mix_sample"] :], mix[z : z + count])


def test_guide_scales_both_solos_down_together_and_leaves_the_phrase_alone(tmp_path):
    z = np.zeros((sp.SR, 2))
    x, y = z + 0.8, z + 0.4
    m = sp.write_guides(tmp_path, [z, x, y], [(s, dict(cue=dict(at=0))) for s in (x, y)], 0, 1.0)
    assert 0 < m["solo_gain_db"] < 6
    a, b = [sp.read_pcm(tmp_path / r["file"]) for r in m["files"]]
    assert abs(a.max() - 0.94) < 0.0001 and abs(b.max() - 0.47) < 0.0001
    assert abs(a[-1, 0] - 0.8) < 0.0001 and abs(b[-1, 0] - 0.4) < 0.0001


def test_guide_cannot_spoil_a_blind_rehearsal(kit, tmp_path):
    out = tmp_path / "trial"
    with pytest.raises(ValueError, match="blind"):
        sp.audition(kit, choices(), out, guide=True, blind=True)
    assert not out.exists()
    spec = choices(choices=["es-page-next", dict(name="es-page-next", until=1.6)])
    cmd = [
        sys.executable,
        "-B",
        str(Path(sp.__file__)),
        "listen",
        str(kit),
        str(out),
        "--fixed-gain",
        "--blind",
    ]
    p = subprocess.run(cmd, input=json.dumps(spec).encode(), check=True, capture_output=True)
    assert b"es-page" not in p.stdout and b"spread" not in p.stdout
    assert not list(out.glob("guide-*"))
    report = json.loads((out / "report.json").read_text())
    assert len(report["blind"]) == 4 and report["fixed_gain"]["variable"] == "tail"


def test_cli_points_out_volume_changes_and_only_changes_by_request(kit, tmp_path):
    spec = choices(choices=["es-page-next", dict(name="es-page-next", until=1.6)])

    def run(dst, *flags):
        cmd = [sys.executable, "-B", str(Path(sp.__file__)), "listen", str(kit), str(tmp_path / dst), *flags]
        return subprocess.run(cmd, input=json.dumps(spec).encode(), capture_output=True, check=True).stdout

    normal = run("normal")
    assert b"different gains" in normal and b"--fixed-gain" in normal
    assert not (tmp_path / "normal/guide-01.wav").exists()
    assert "fixed_gain" not in json.loads((tmp_path / "normal/report.json").read_text())
    locked = run("locked", "--guide", "--fixed-gain")
    assert b"different gains" not in locked
    assert b"Comparing tail" in locked and b"guide-" in locked
    assert (tmp_path / "locked/guide-02.wav").is_file()


def test_fixed_gain_refuses_changes_to_the_cut_while_searching():
    rows = [
        (dict(name="x", job="main"), dict(at=2, media_start=0, dur=length, gain=0.01 * length), None)
        for length in [1, 2]
    ]

    def moved(_):
        return dict(at=1, media_start=0, dur=2, gain=0.01)

    with pytest.raises(ValueError, match="cue changed"):
        sp.match_gains(rows, moved)

    def invalid(_):
        raise ValueError("missing slice")

    with pytest.raises(ValueError, match="missing slice"):
        sp.match_gains(rows, invalid)


def test_first_pass_pins_only_timed_runs_and_never_rewrites_hand_choices():
    names = set(sp.ss.FAMILY["type"] + sp.ss.FAMILY["count"])
    assert len([name for name in names if not name.startswith("iv1-")]) == 9
    assert len(names) == 28
    extras = {"es-key-tick-r1", "es-key-down-r1", "es-typing-key-thock", "click", "es-swish-blade"}
    rows = [
        dict(name=k, event_id=str(i), job="main", why="Visible action", until=8.2)
        for i, k in enumerate(sorted(names | extras))
    ]
    hand = [dict(rows[0], name="typing", trim_db=v) for v in (0, -2, -7)]
    spec = dict(cues=rows + hand, protect_speech={"b": "Soft name"})
    before = json.dumps(spec)
    printed = sp.draft(spec)
    assert json.dumps(spec) == before
    assert printed == sp.draft(printed)
    assert printed["protect_speech"] == spec["protect_speech"]
    assert printed["cues"] == [dict(r, trim_db=-1) if r["name"] in names else r for r in rows] + hand
    assert sp.draft({"cues": [], "empty_reason": "The voice alone."})["cues"] == []


def test_first_pass_accepts_utf8_look_data_and_preserves_every_other_field():
    source = {"actions": [
        [1.1, "es-knock-plastic", "main", "Connect."],
        [2.5, "typing", "detail", "Écrire.", {"until": 3.8, "offset_ms": 17}],
        [4.7, "es-count-key-12", "main", "Count.", {"until": 5.6, "trim_db": -3}],
    ]}
    proc = subprocess.run(
        [sys.executable, "-B", str(Path(sp.__file__)), "draft"],
        input=json.dumps(source, ensure_ascii=False).encode("utf-8-sig"), capture_output=True, check=True,
    )
    source["actions"][1][4]["trim_db"] = -1
    assert json.loads(proc.stdout) == source
    assert sp.draft(source) == source


@pytest.mark.parametrize("data", [
    {"edits": [], "base_sha256": "x"},
    {"cues": [], "base_sha256": "x"},
    {"actions": [], "cues": []},
    {"actions": [[1, "typing", "detail", "Write.", {"until": 2, "trim_db": True}]]},
    {"actions": [[1, "typing", "detail", "Write.", {"until": 2, "gain": 1}]]},
    {"cues": [{"name": "typing", "until": 4, "trim_db": 1}]},
    {"cues": [{"name": "typing"}]},
    {"cues": [{"name": "es-count-key-8", "until": 0}]},
    {"cues": [{"file": "typing.wav", "gain": 1}]},
])
def test_draft_refuses_revisions_and_invalid_controls(data):
    with pytest.raises(ValueError):
        sp.draft(data)


@pytest.mark.parametrize("look", ["editorial", "sky", "blueprint", "prism"])
@pytest.mark.parametrize(("name", "job", "end"), [("typing", "detail", 3.5), ("es-count-key-12", "main", 2.467)])
def test_new_run_choice_replays_exactly_and_can_still_be_overridden(kit, tmp_path, look, name, job, end):
    spec = choices(job=job, options=dict(until=end), choices=[
        name, dict(name=name, trim_db=-1), dict(name=name, trim_db=-7), dict(name=name, trim_db=0),
    ])
    if look != "editorial":
        kit = kit.rename(kit.with_name(look))
        spec.pop("event_id")
        spec["t"] = 1.5
    initial, explicit, soft, untrimmed = sp.audition(kit, spec, tmp_path / "run")["takes"]
    assert initial["choice"]["trim_db"] == -1
    assert initial["cue"] == explicit["cue"]
    assert initial["cue"]["gain"] > soft["cue"]["gain"]
    assert untrimmed["choice"]["trim_db"] == 0
    assert untrimmed["cue"]["gain"] >= initial["cue"]["gain"]
    assert initial["cue"]["meter"]["peak_dbfs"] <= -8
    if look == "editorial":
        assert "action" not in initial
        assert initial["choice"] == sp.draft({"cues": [
            dict(event_id="latch", name=name, job=job, why=spec["why"], until=end)
        ]})["cues"][0]
    else:
        action = [1.5, name, job, spec["why"], dict(until=end)]
        assert initial["action"] == sp.draft({"actions": [action]})["actions"][0]
    spec["options"]["trim_db"] = -5
    spec["choices"] = [name]
    replay = sp.audition(kit, spec, tmp_path / "hand")["takes"][0]
    assert replay["choice"]["trim_db"] == -5


@pytest.mark.parametrize("channels", [1, 2])
def test_peak_hint_finds_a_short_spike_even_if_it_cancels_in_mono(tmp_path, channels):
    import sound_audition as au

    samples = np.zeros((3 * sp.SR, channels), dtype="<i2")
    samples[sp.SR // 2, :] = 3000
    samples[round(2.25 * sp.SR), :] = [32000, -32000][:channels]
    path = tmp_path / "short clip.wav"
    with wave.open(str(path), "wb") as f:
        f.setparams((channels, 2, sp.SR, 0, "NONE", ""))
        f.writeframes(samples.tobytes())
    before = sm.file_hash(path)
    assert au.peak_time(path) == pytest.approx(2.25, abs=1 / sp.SR)
    with pytest.raises(ValueError, match=r"short clip.wav master outside house limits.*Replay near 2.250"):
        au.measures(path)
    proc = subprocess.run(
        [sys.executable, "-B", str(Path(sp.__file__)), "peak", str(path)],
        check=True, capture_output=True, text=True,
    )
    assert "near 2.250 s" in proc.stdout and "check-media" in proc.stdout
    assert sm.file_hash(path) == before


def test_peak_hint_is_optional_and_never_changes_the_gate(monkeypatch):
    import sound_audition as au

    monkeypatch.setattr(sm, "probe", lambda p: {"streams": [{"codec_type": "audio"}], "format": {"duration": "5"}})
    monkeypatch.setattr(au, "loudness", lambda p: (-14, -0.2))
    with pytest.raises(ValueError, match="master outside house limits.*-0.2 dBTP$"):
        au.measures("out.mp4")
    monkeypatch.setattr(au, "peak_time", lambda p: pytest.fail("unneeded peak scan"))
    monkeypatch.setattr(au, "loudness", lambda p: (-14, -1.5))
    assert au.measures("out.mp4")["duration"] == 5.0
    monkeypatch.setattr(au, "loudness", lambda p: (-17, -2.2))
    with pytest.raises(ValueError, match="master outside house limits.*-2.2 dBTP$"):
        au.measures("out.mp4")
