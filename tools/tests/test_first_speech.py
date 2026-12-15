"""The fast path can save speech work. It can never decide the edit or pass a stale cut."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asr
import first_speech as fs
import rawcut as rc
from edit_files import write_json


class Worker:
    def __init__(self):
        self.stdin = self.stdout = None
        self.returncode = None
        self.killed = self.waited = False

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -1

    def wait(self):
        self.waited = True
        return self.returncode


@pytest.fixture
def rig(tmp_path, monkeypatch):
    state = NS(calls=[], workers=[], identity="A", fault=None, sampled=False, path=tmp_path, free=24000)

    def launch(cmd, **kwargs):
        w = Worker()
        state.workers.append(w)

        def process(data, timeout):
            file, windows, options = json.loads(data)
            audio = np.load(file, allow_pickle=False)
            starts = [int(audio[i]) for i, _ in windows]
            state.calls.append((starts, options))
            if state.fault == "timeout":
                raise subprocess.TimeoutExpired(cmd, timeout)
            if state.fault == "crash":
                w.returncode = 3
                return None, None
            if state.fault == "model":
                state.identity = "changed"
            w.returncode = 0
            if state.fault == "partial":
                return b"[]", None
            return json.dumps([[[[str(k), .01, .1]], not state.sampled] for k in starts]).encode(), None

        w.communicate = process
        return w

    monkeypatch.delenv("CLAUDE_EDIT_VERIFY_CACHE", raising=False)
    monkeypatch.setattr(fs, "_gpu", lambda: ("one", "driver", state.free))
    monkeypatch.setattr(fs, "_snapshot", lambda name: tmp_path if name in fs.REPOS else None)
    monkeypatch.setattr(fs, "_identity", lambda path, gpu, opts: fs._digest([state.identity, opts]))
    monkeypatch.setattr(fs, "_start", launch)
    return state


def recognize(rig, audio=None, prompt="same", name=fs.CHECK):
    with fs.SpeechPass(rig.path, name) as proc:
        if audio is None:
            audio = np.arange(20, dtype=np.float32)
        return proc.run(audio, [(0, 10), (10, 20)], {"initial_prompt": prompt})


def test_only_identical_float_input_reuses_raw_windows(rig, monkeypatch):
    first = recognize(rig)
    assert len(first) == 2 and len(rig.calls) == 1
    moved = np.r_[10:20, 0:10].astype(np.float32)
    assert recognize(rig, moved) == first[::-1] and len(rig.workers) == 1
    moved[3] = np.nextafter(moved[3], np.float32(100))
    assert recognize(rig, moved) == first[::-1] and rig.calls[-1][0] == [10]
    recognize(rig, moved, "new")
    rig.identity = "B"
    recognize(rig, moved, "new")
    monkeypatch.setenv("CLAUDE_EDIT_VERIFY_CACHE", "0")
    recognize(rig, moved, "new")
    assert [c[0] for c in rig.calls] == [[0, 10], [10], [10, 0], [10, 0], [10, 0]]
    assert all(w.waited for w in rig.workers)


def test_cache_corruption_rebuilds_only_affected_window(rig):
    expected = recognize(rig)
    file = rig.path / fs.CACHE
    data = json.loads(file.read_bytes())
    next(iter(data.values()))["words"][0][0] = "tampered"
    write_json(file, data)
    assert recognize(rig) == expected and rig.calls[-1][0] == [0]
    assert recognize(rig) == expected and len(rig.calls) == 2
    file.write_bytes(b'{"partial":')
    assert recognize(rig) == expected and rig.calls[-1][0] == [0, 10]


def test_no_sampling_or_source_results_saved(rig):
    rig.sampled = True
    recognize(rig)
    recognize(rig)
    assert len(rig.calls) == 2
    (rig.path / fs.CACHE).unlink(missing_ok=True)
    recognize(rig, name=fs.SOURCE)
    assert not (rig.path / fs.CACHE).exists()


@pytest.mark.parametrize("fault", ["timeout", "crash", "partial", "model"])
def test_fault_discards_partial_hits_and_closes_children(rig, fault):
    expected = recognize(rig)
    rig.fault = fault
    assert recognize(rig, np.r_[0:10, 20:30].astype(np.float32)) is None
    assert rig.calls[-1][0] == [20] and rig.workers[-1].waited
    if fault == "timeout":
        assert rig.workers[-1].killed
    rig.fault, rig.identity = None, "A"
    assert recognize(rig) == expected and len(rig.calls) == 2


def test_aborting_setup_cleans_up_both_models(rig):
    with pytest.raises(ValueError):
        with fs.SpeechPass(rig.path, fs.SOURCE, align_python="fake"):
            raise ValueError("bad recording")
    assert len(rig.workers) == 2 and all(w.waited and w.killed for w in rig.workers)


def test_no_cuda_memory_or_unknown_model_no_preload(rig):
    assert recognize(rig, name="custom") is None
    rig.free = 2000
    assert recognize(rig) is None and rig.workers == []


def test_cpu_and_mac_bypass_speculation(monkeypatch):
    monkeypatch.setenv("CLAUDE_EDIT_ASR", "cpu")
    assert fs._gpu() is None
    monkeypatch.delenv("CLAUDE_EDIT_ASR")
    monkeypatch.setattr(fs.sys, "platform", "darwin")
    assert fs._gpu() is None


def test_current_offsets_and_cross_window_tokens_are_merged_again(monkeypatch):
    options = []
    audio = np.zeros(32000, np.float32)
    monkeypatch.setattr(rc, "chunks", lambda x: [(0, 16000), (16000, 32000)])
    raw = [[[" open", .1, .9]], [["-source", 0, .1], [" 5", .11, .3], [".5", .3, .4], ["!", .4, .5]]]
    speech = NS(run=lambda *args: raw)
    expected = [["open-source", .1, 1.1], ["5.5", 1.11, 1.4]]
    assert rc.whisper(audio, fs.CHECK, speech) == expected

    def call(x, **kw):
        rows = raw[len(options)]
        options.append(kw)
        return [NS(temperature=0, words=[NS(word=w, start=s, end=e) for w, s, e in rows])], None

    monkeypatch.setattr(asr, "load_whisper", lambda name: NS(transcribe=call))
    assert rc.whisper(audio, fs.CHECK, NS(run=lambda *a: None)) == expected
    assert len(options) == 2 and all(o["word_timestamps"] and o["vad_filter"] and
                                    not o["condition_on_previous_text"] for o in options)


@pytest.mark.parametrize("fps", [30, 60, 30000 / 1001, 120])
def test_pcm_conversion_and_fades_match_original(tmp_path, fps):
    rng = np.random.default_rng(840)
    x = rng.uniform(-1, 1, size=(48000 * 8, 2)).astype(np.float32)
    wav = str(tmp_path / "a48.wav")
    rc.write_wav(wav, x, rc.SR)
    audio = rc.read_wav(wav)[0]
    keeps = [[1, 2], [5, 31], [52, 190]]
    ref = []
    ramp = np.linspace(0, 1, 384)[:, None]
    for a, b in keeps:
        c = audio[round(a / fps * rc.SR):round(b / fps * rc.SR)].copy()
        if len(c) > 768:
            c[:384] *= ramp
            c[-384:] *= ramp[::-1]
        ref.append(c)
    actual = rc.edited_session_audio(tmp_path, {"keeps": keeps, "fps": fps})
    assert actual.tobytes() == np.concatenate(ref).tobytes()


def test_stale_cut_cannot_install_results(monkeypatch, tmp_path):
    edl = {"fps": 30, "keeps": [[0, 10]]}
    write_json(tmp_path / "edl.json", edl)
    write_json(tmp_path / "cut_words.json", [["ok", .1, .2]])
    rc.write_wav(str(tmp_path / "a48.wav"), np.zeros((16000, 2), np.float32), 48000)

    def mutate(*args):
        write_json(tmp_path / "edl.json", dict(edl, keeps=[[0, 8]]))
        return [["ok", .1, .2]]

    monkeypatch.setattr(rc, "whisper", mutate)
    with pytest.raises(ValueError, match="cut changed"):
        rc._verify(NS(dir=str(tmp_path), model=fs.CHECK), None)
    assert not (tmp_path / "verify_words.json").exists() and not (tmp_path / "edit.wav").exists()


def test_prepare_never_replaces_an_existing_session(tmp_path):
    write_json(tmp_path / "session.json", {"name": "existing"})
    with pytest.raises(ValueError, match="existing session"):
        rc.prepare(NS(dir=tmp_path))
    assert rc.load(tmp_path, "session.json") == {"name": "existing"}


def test_parallel_setup_preserves_a_session_created_after_preflight(tmp_path):
    rc.require_new_session(tmp_path)
    write_json(tmp_path / "drops.json", {"words": [[1, 3]]})
    with pytest.raises(ValueError, match="existing session"):
        rc.install_session(tmp_path, {}, np.zeros((48000, 2), np.float32), fresh=True)
    assert rc.load(tmp_path, "drops.json") == {"words": [[1, 3]]}
    assert {f.name for f in tmp_path.iterdir()} == {"drops.json", ".cut-review.lock"}


def test_missing_speech_results_are_not_a_successful_check(tmp_path, monkeypatch):
    edl = {"fps": 30, "keeps": [[0, 10]]}
    write_json(tmp_path / "edl.json", edl)
    write_json(tmp_path / "cut_words.json", [["spoken", .1, .2]])
    rc.write_wav(str(tmp_path / "a48.wav"), np.zeros((16000, 2), np.float32), 48000)
    monkeypatch.setattr(rc, "whisper", lambda *args: [])
    with pytest.raises(ValueError, match="no speech"):
        rc._verify(NS(dir=str(tmp_path), model=fs.CHECK), None)
    assert not (tmp_path / "verify_words.json").exists()
