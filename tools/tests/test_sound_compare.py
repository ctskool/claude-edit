"""Self-contained tests for private, anonymized comparisons. No project media or network."""

import base64
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import sound_compare as sc
import sound_audition as au
import sound_mix as sm

ROW = dict(
    first=3,
    end=105,
    title="A latch",
    question="Which feels right?",
    before="The latch moves quietly.",
    after="A soft catch as it closes.",
)


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    home = tmp_path_factory.mktemp("project with spaces")
    p = home / "work" / "t" / "v2" / "sky"
    assets = p / "assets"
    assets.mkdir(parents=True)
    voice = assets / "voice.wav"
    (p / "index.html").write_text('<audio src="assets/voice.wav"></audio>')
    au.ff(
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=265:duration=4:sample_rate=48000",
        "-af",
        "tremolo=f=4:d=.2",
        "-ac",
        2,
        voice,
    )
    au.ff("-f", "lavfi", "-i", "anullsrc=cl=stereo:r=48000:d=4", home / "original.wav")
    au.ff(
        "-i",
        Path(sm.SFX) / "es-knock-plastic.wav",
        "-af",
        "volume=.05,adelay=1450:all=1,apad",
        "-t",
        4,
        "-ar",
        48000,
        "-ac",
        2,
        assets / "cues.wav",
    )
    au.ff(
        "-f",
        "lavfi",
        "-i",
        "color=c=navy:s=90x160:d=4:r=30",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        home / "test.mp4",
    )
    pair = home / "pair"
    au.audition(p, home / "test.mp4", pair, stem_a=home / "original.wav", effects=True)
    return p, pair


@pytest.mark.parametrize(
    "patch",
    [
        {"first": True},
        {"first": -1},
        {"first": 100, "end": 75},
        {"end": 1.01},
        {"source": 0},
        {"source": 2},
        {"title": " "},
        {"answer": "B"},
        {"before": "line\nbreak"},
        {"then": []},
        {"then": "4-10"},
        {"then": [110, 115]},
        {"then": [[106, False]]},
        {"then": [[105, 106]]},
        {"then": [[104, 108]]},
        {"then": [[106, 106]]},
        {"then": [[110, 120], [115, 119]]},
    ],
)
def test_rejects_bad_windows(patch):
    with pytest.raises(ValueError):
        sc.checked_windows([dict(ROW, **patch)], 1)


@pytest.mark.parametrize(
    "src",
    [
        "anullsrc=r=48000:cl=stereo",
        "sine=frequency=500:sample_rate=48000:d=0.12",
        "sine=frequency=500:sample_rate=48000:d=2",
    ],
)
def test_audition_filter_itself_stops_exactly_on_the_picture(src):
    # Omit -t. The graph must also be finite for an empty sheet with an infinite silence source.
    expected = 37 * 1600
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            src,
            "-filter_complex",
            "[0:a]aformat=channel_layouts=stereo[m]" + au.to_picture(37 / 30) + "[out]",
            "-map",
            "[out]",
            "-ac",
            "2",
            "-f",
            "s16le",
            "-",
        ],
        timeout=6,
        check=True,
        capture_output=True,
    )
    assert len(result.stdout) == expected * 4


def test_balance_and_single_random_order():
    for n in range(1, 12):
        seq = sc.order(n, random.Random(n))
        assert len(seq) == n and abs(seq.count("A") - seq.count("B")) <= 1
        assert seq == sc.order(n, random.Random(n))
    assert sc.checked_windows([ROW, dict(ROW, source=2)], 2)[1]["source"] == 2


def test_labels_are_inert():
    raw = "</script><script>alert(1)</script> — __KEY__"
    html = sc.render([dict(ROW, title=raw)])
    assert raw not in html
    assert html.count("</script>") == 2
    assert r"\u003c/script>" in html
    assert "__KEY__" in html


def test_speech_requires_unchanged_level_alignment_and_context():
    rng = np.random.default_rng(12)
    voice = rng.normal(size=(48000, 2)) * 0.05
    clean = np.zeros_like(voice)
    fx = clean.copy()
    fx[4800:9500] = 0.09
    clips = {"A": voice, "B": voice + fx, "voice": voice, "A-fx": clean, "B-fx": fx}
    assert sc.speech_check(clips) == 0
    with pytest.raises(ValueError, match="speech differs"):
        sc.speech_check(dict(clips, B=voice * 1.05))
    with pytest.raises(ValueError, match="unmatched"):
        sc.speech_check(dict(clips, A=np.roll(voice, 1, axis=0)))
    with pytest.raises(ValueError, match="clean words"):
        sc.speech_check({**clips, "B-fx": voice})


def test_pair_binding_and_unchanged_voice(sample, tmp_path):
    p, pair = sample
    path, tracks, _, n = sc.validate(pair, p)
    assert n == 120 and path.is_file() and set(tracks) == {"A", "B", "A-fx", "B-fx"}
    other = tmp_path / "other"
    shutil.copytree(pair, other)
    report = json.loads((other / "report.json").read_text())

    def put(data):
        (other / "report.json").write_text(json.dumps(data))

    put(dict(report, voice_sha256="bad"))
    with pytest.raises(ValueError, match="narration"):
        sc.validate(other, p)
    put(dict(report, video={}))
    with pytest.raises(ValueError, match="picture"):
        sc.validate(other, p)
    report["treatments"]["B"]["fx_gain_db"] = 0
    put(report)
    with pytest.raises(ValueError, match="--effects"):
        sc.validate(other, p)
    report["treatments"]["B"]["fx_gain_db"] = 6
    put(report)
    with (other / "A-fx.m4a").open("ab") as f:
        f.write(b"tampered")
    with pytest.raises(ValueError, match="changed pair"):
        sc.validate(other, p)


def test_five_tracks_share_picture_voice_and_clock(sample, tmp_path):
    p, pair = sample

    def files():
        return {f: sm.file_hash(f) for base in (p, pair) for f in base.rglob("*") if f.is_file()}

    before = files()
    dst = tmp_path / "listen.html"
    stats = sc.build([sample], [ROW], dst, rng=random.Random(7))
    assert stats[0]["voice_spread_db"] <= 0.3
    page = dst.read_text(encoding="utf8")
    tracks = json.loads(page.split('id="takes">', 1)[1].split("</script>", 1)[0])
    row = tracks[0]
    assert row["new"] in {"A", "B"} and row["time"] == 102 / 30
    assert str(p) not in page and str(pair) not in page
    expected = stats[0]["video"]
    assert expected["packets"] == 102
    assert set(row["clips"]) == {"A", "B", "voice", "A-fx", "B-fx"}
    for name, b64 in row["clips"].items():
        file = tmp_path / (name + ".mp4")
        file.write_bytes(base64.b64decode(b64))
        assert au.video_fingerprint(file) == expected
        au.verify_audio(file, 102 / 30)
        if name.endswith("-fx"):
            assert bool(abs(sm.decode(file)).max() > 0.001) == (name[0] == row["new"])
    assert files() == before


def test_no_project_writes_and_no_partial_output(sample, tmp_path):
    p, pair = sample
    dst = tmp_path / "out.html"
    for path in [p / "compare.html", p.parents[1] / "study.html", pair / "x.html", tmp_path / "x.jpg"]:
        with pytest.raises(ValueError):
            sc.build([sample], [ROW], path)
        assert not path.exists()
    with pytest.raises(ValueError, match="outside the review"):
        sc.build([sample], [dict(ROW, end=121)], dst)
    assert not dst.exists()
    dst.write_text("existing")
    with pytest.raises(ValueError, match="new .html"):
        sc.build([sample], [ROW], dst)
    assert dst.read_text() == "existing"


def test_unchanged_excerpt_is_not_a_contrast(sample, tmp_path):
    path = tmp_path / "no.html"
    with pytest.raises(ValueError, match="no change"):
        sc.build([sample], [dict(ROW, first=69, end=120)], path)
    assert not path.exists()


def test_three_phrases_use_exact_frames_and_samples():
    row = dict(ROW, first=2, end=12, then=[[19, 36], [37, 48]])
    count, vf, af = sc.edit_filters(row)
    expected = [*range(2, 12), *[11] * sc.PAUSE, *range(19, 36), *[35] * sc.PAUSE, *range(37, 48)]
    assert count == len(expected)
    y = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "nullsrc=s=18x32:r=30:d=2,geq=lum='32+N*3':cb=128:cr=128",
            "-vf",
            vf + ",crop=2:2:0:0,format=yuv420p",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout
    assert np.frombuffer(y, "u1").reshape(-1, 6)[:, 0].tolist() == [32 + 3 * i for i in expected]
    # A different signed amplitude every frame exposes one-frame drift or wrong joins.
    x = np.repeat(np.arange(60, dtype="<f4") / 100, 1600)
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            "48000",
            "-ac",
            "1",
            "-i",
            "-",
            "-af",
            af,
            "-f",
            "f32le",
            "-",
        ],
        input=x.tobytes(),
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout
    out = np.frombuffer(raw, dtype="<f4").reshape(count, 1600)
    labels = [*range(2, 12), *[0] * sc.PAUSE, *range(19, 36), *[0] * sc.PAUSE, *range(37, 48)]
    np.testing.assert_allclose(out[:, 800], np.array(labels) / 100, atol=1e-6)
    assert np.max(abs(out[10 : 10 + sc.PAUSE])) == 0


def test_returns_stay_on_the_same_take(sample, tmp_path):
    dst = tmp_path / "returns.html"
    row = dict(ROW, first=0, end=25, then=[[30, 68], [77, 120]])
    stats = sc.build([sample], [row], dst, rng=random.Random(4))[0]
    assert [x["first"] for x in stats["phrases"]] == [0, 30, 77]
    assert all(x["voice_spread_db"] <= 0.3 for x in stats["phrases"])
    text = dst.read_text(encoding="utf8")
    result = json.loads(text.split('id="takes">', 1)[1].split("</script>", 1)[0])[0]
    assert result["then"] == row["then"]
    total = 25 + 38 + 43 + 2 * sc.PAUSE
    assert stats["video"]["packets"] == total
    for key, data in result["clips"].items():
        p = tmp_path / (key + ".mp4")
        p.write_bytes(base64.b64decode(data))
        assert au.video_fingerprint(p) == stats["video"]
        assert au.verify_audio(p, total / 30) == total * 1600
        pcm = sm.decode(p)
        assert max(abs(pcm[26 * 1600 : 34 * 1600])) < 0.0001
        if key == result["new"] + "-fx":
            assert 48 < np.argmax(abs(pcm)) / 1600 < 53


def test_detect_an_unbalanced_return_even_when_combined_level_matches(tmp_path):
    rng = np.random.default_rng(82)
    dry = rng.normal(size=(48000, 2)) * 0.05
    silence = np.zeros((1600 * sc.PAUSE, 2))
    x = np.concatenate([dry, silence, dry])
    y = np.concatenate([dry * 1.08, silence, dry * 0.92])
    fx = np.zeros_like(x)
    data = {"voice": x, "A": x, "B": y, "A-fx": fx, "B-fx": fx}
    assert sc.speech_check(data) < 0.1
    with pytest.raises(ValueError, match="speech differs"):
        sc.check_parts(dict(ROW, first=0, end=30, then=[[60, 90]]), data, tmp_path)


def test_return_past_end_stops_before_writing(sample, tmp_path):
    path = tmp_path / "absent.html"
    with pytest.raises(ValueError, match="outside the review"):
        sc.build([sample], [dict(ROW, then=[[115, 121]])], path)
    assert not path.exists()
