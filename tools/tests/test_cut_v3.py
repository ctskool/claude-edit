"""The cut, the review decision and the saved media must always describe the same take."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cut_binding as cb
from cut_review import core
from edit_evidence import read
from edit_files import write_json
import project
import rawcut


@pytest.fixture
def take(tmp_path):
    raw = tmp_path / "work/study/raw"
    raw.mkdir(parents=True)
    write_json(raw.parent / "run.json", {"editor": {"version": 3}})
    source = raw / "demo.mkv"
    source.write_bytes(b"stand-in for untouched footage")
    session = {"fps": 30, "frames": 90, "width": 640, "height": 360,
               "files": [{"path": str(source), "start_frame": 0, "frames": 90, "start": 0, "dur": 3}]}
    session["media_stamps"] = cb.source_stamps(session)
    write_json(raw / "session.json", session)
    wave = np.sin(np.arange(3 * 48000) * 2 * np.pi * 220 / 48000) * .1
    wave *= np.repeat([1., .6, .3], 48000)
    rawcut.write_wav(str(raw / "a48.wav"), np.column_stack((wave, wave)), 48000)
    rawcut.write_wav(str(raw / "a16.wav"), wave[::3], 16000)
    words = [["one", .2, .85], ["two", 1.1, 1.85], ["three.", 2.12, 2.75]]
    write_json(raw / "words.json", words)
    write_json(raw / "drops.json", {"transcript": cb.word_id(words), "words": []})
    args = NS(dir=str(raw), gap=.12, pad_in=.08, pad_out=.1, min_cut=.3,
              ignore_review=False, draft=False, low=False)
    rawcut.write_words_txt(str(raw), session, words)
    rawcut.cut(args)
    return NS(raw=raw, home=raw.parent, src=source, words=words, args=args, session=session)


def accept_fixture(k):
    """Only ever applied to the synthetic three-word tone in pytest's private directory."""
    result = core.approve_chat(k.raw, cb.decision_id(k.raw), "Synthetic fixture response")
    assert result["words"] == 3
    return read(k.raw / "edl.json")


def document(k, *, draft=True):
    edl = read(k.raw / "edl.json")
    out = k.raw / "cut.mp4"
    out.write_bytes(b"rendered")
    rendered = {"keeps": edl["keeps"], "inputs": edl["inputs"], "encoder": rawcut.ENC, "dur": edl["dur"],
                "outputs": {"cut.mp4": cb.record_output(out)}, "reviewed": not draft, "draft": draft}
    write_json(k.raw / "rendered.json", rendered)
    return rendered


@pytest.mark.parametrize("drops", [
    [], {"words": [1]}, {"secs": [1]}, {"words": [[3,3]]}, {"words": [[0,-1]]},
    {"words": [[False,0]]}, {"words": [[1.1,2]]}, {"secs": [[0,float("nan")]]},
    {"secs": [[2,2]]}, {"secs": [[1,4]]}, {"words": "1"}, {"secs": [[-.2,.2]]},
])
def test_malformed_ranges_refused(drops):
    with pytest.raises(ValueError):
        cb.validate_drops([["ok"]]*3, drops, 3.)


def test_index_binds_words_and_preserves_manual_timing(take):
    k = take
    d = k.raw / "drops.json"
    assert cb.word_id(k.words) in (k.raw / "words.txt").read_text(encoding="utf8").splitlines()[0]
    write_json(d, {"words": [[0,0]]})
    with pytest.raises(ValueError, match="transcript"):
        rawcut.cut(k.args)
    choice = {"transcript": cb.word_id(k.words), "words": [[0,0]]}
    write_json(d, choice)
    k.words[0][1] = .18
    write_json(k.raw / "words.json", k.words)
    rawcut.cut(k.args)
    assert [row[3] for row in read(k.raw / "cut_words.json")] == [1, 2]
    write_json(d, {**choice, "reasons": {"0-0":"start again"}})
    core.load_state(k.raw)
    write_json(k.raw / "words.json", k.words[::-1])
    with pytest.raises(ValueError, match="transcript"):
        rawcut.cut(k.args)
    with pytest.raises(ValueError, match="transcript"):
        core.load_state(k.raw)


def test_current_chat_only_and_no_implicit_approval(take):
    k = take
    rev = cb.decision_id(k.raw)
    assert project.cut_state(k.home) == "waiting"
    with pytest.raises(ValueError, match="actual words"):
        core.approve_chat(k.raw, rev, " ")
    st = core.load_state(k.raw)
    st["general"] = "I still have a note."
    core.save_draft(k.raw, st)
    with pytest.raises(ValueError, match="changed"):
        core.approve_chat(k.raw, rev, "synthetic")
    k.args.ignore_review = True
    with pytest.raises(ValueError, match="no matching"):
        rawcut.render(k.args)
    before = cb.decision_id(k.raw)
    edl = accept_fixture(k)
    assert project.cut_state(k.home) == "approved_waiting_render"
    rec = read(k.raw / "cut_review.json")
    assert rec["approved_chat"]["revision"] == before
    assert cb.approval_matches(edl, rec)
    with pytest.raises(ValueError, match="already approved"):
        core.approve_chat(k.raw, cb.decision_id(k.raw), "synthetic")


def test_unchanged_approval_reuses_verified_pair_without_reencoding(take, monkeypatch):
    k = take
    document(k)
    before = cb.stamp(k.raw / "cut.mp4")
    with pytest.raises(ValueError, match="approved"):
        cb.require_review(k.home)
    monkeypatch.setattr(rawcut, "read_wav", lambda *_: pytest.fail("should not rebuild"))
    edl = accept_fixture(k)
    with pytest.raises(ValueError, match="approved"):
        cb.require_review(k.home)
    rawcut.render(k.args)
    assert project.cut_state(k.home, verify=True) == "approved"
    assert cb.stamp(k.raw / "cut.mp4") == before
    cb.require_review(k.home)
    k.args.draft = True
    rawcut.render(k.args)
    assert project.cut_state(k.home) == "approved"
    assert cb.current_render(k.raw, edl, read(k.raw / "rendered.json"))


def test_full_verification_catches_same_stamp_swap(take):
    k = take
    edl = accept_fixture(k)
    doc = document(k, draft=False)
    out = k.raw / "cut.mp4"
    meta = out.stat()
    out.write_bytes(b"tampered")
    os.utime(out, ns=(meta.st_atime_ns, meta.st_mtime_ns))
    assert not cb.current_render(k.raw, edl, doc)
    assert not cb.current_render(k.raw, edl, doc, verify=True)
    assert project.cut_state(k.home) == "changed"
    assert project.cut_state(k.home, verify=True) == "changed"


@pytest.mark.parametrize("name", ["session.json", "words.json", "edl.json", "cut_words.json", "cuts.json",
                                   "cut_review.json", "rendered.json", "cut.mp4", "demo.mkv", "a16.wav", "a48.wav"])
def test_lost_component_cannot_authorize_picture(take, name):
    k = take
    accept_fixture(k)
    document(k, draft=False)
    (k.raw/name).unlink()
    with pytest.raises(ValueError):
        cb.require_review(k.home)
    assert project.cut_state(k.home) != "approved"


def test_camera_presence_must_match_kept_takes_and_record(take):
    k = take
    edl = accept_fixture(k)
    doc = document(k, draft=False)
    path = k.raw / "cam_cut.mp4"
    path.write_bytes(b"obsolete camera")
    assert not cb.current_render(k.raw, edl, doc)
    doc["outputs"][path.name] = cb.record_output(path)
    assert not cb.current_render(k.raw, edl, doc)
    files = [{"frames": 15, "start_frame": 0, "camera": {"path": str(path)}},
             {"frames": 15, "start_frame": 15}]
    assert cb.expected_outputs({"files": files}, [[0,15]]) == {"cut.mp4", "cam_cut.mp4"}
    assert cb.expected_outputs({"files": files}, [[0,30]]) == {"cut.mp4"}


def test_recut_retains_manual_join_and_requires_new_decision(take):
    k = take
    st = core.load_state(k.raw)
    st["keeps"][0][0] += 1
    core.apply(k.raw, st)
    assert core.load_state(k.raw)["approved"]
    rawcut.cut(k.args)
    new = core.load_state(k.raw)
    assert new["keeps"] == st["keeps"] and not new["approved"]
    with pytest.raises(ValueError, match="approval"):
        rawcut.render(k.args)


def test_two_reorders_apply_to_current_media_and_preserve_first_backup(take):
    k = take
    wav = (k.raw / "a16.wav").read_bytes()
    rawcut.move(NS(dir=str(k.raw),frm=2,to=3,before=0))
    rawcut.move(NS(dir=str(k.raw),frm=2,to=3,before=0))
    assert [row[0] for row in read(k.raw / "words.json")] == ["two", "three.", "one"]
    samples, _ = rawcut.read_wav(str(k.raw / "a16.wav"))
    assert np.allclose(np.abs(samples.reshape(3,-1)).max(axis=1), [.06,.03,.10], atol=.001)
    assert (k.raw / "a16.pre-move.wav").read_bytes() == wav
    assert read(k.raw / "words.pre-move.json") == k.words
    assert project.cut_state(k.home) == "changed"



def short_sources(k):
    """A synthetic approved three-word cut and prep. The same kept media is also a valid draft."""
    accept_fixture(k)
    rendered = document(k, draft=False)
    write_json(k.home / "run.json", {"editor": {"version": 3, "format": "short", "style": "editorial"}})
    p = k.home / "v2/editorial"
    (p / "assets").mkdir(parents=True)
    voice = p / "assets/voice.m4a"
    voice.write_bytes(b"primary voice")
    for name in ("metadata.json", "words.json", "beats.json", "face_map.json"):
        write_json(k.home / name, {"data": name})
    prep = {"schema": 2, "input_id": "input", "args": {"camera": False},
            "inputs": {str(k.raw / f): cb.sha(k.raw / f) for f in ("cut.mp4", "cut_words.json")},
            "support": {f: {"input_id": "input", "sha256": cb.sha(k.home / f)}
                        for f in ("metadata.json", "face_map.json")},
            "outputs": {"voice.m4a": {"input_id": "input", "sha256": cb.sha(voice)},
                        "face_half.mp4": {"input_id": "input", "sha256": "d" * 64}}}
    write_json(k.home / "assets/prep.json", prep)
    m = {"review_sources": cb.review_sources(p), "shared": {"files": {"assets/face_half.mp4": "d" * 64}}}
    write_json(p / "ownership.json", m)
    write_json(k.home / "beat/current.json", {"review": {"file_sha256": "a"*64, "composition_rev": "rev",
                                                         "lock_revision": "lock", "stitched": "newest"}})
    write_json(k.home / "beat/stitched/newest/stitch.json", {"voice_sha256": cb.sha(voice)})
    cb.require_review(k.home, verify=True)
    return p, m, rendered, prep


@pytest.mark.parametrize("changed", ["keeps", "map", "prep", "half", "retime", "voice", "input", "relink"])
def test_created_short_does_not_inherit_decision_after_recut_or_media_change(take, changed):
    k = take
    p, m, rendered, prep = short_sources(k)
    if changed == "keeps":
        rendered["keeps"][0][0] += 1
        write_json(k.raw / "rendered.json", rendered)
    if changed == "map":
        write_json(k.home / "face_map.json", {})
    if changed == "prep":
        prep["inputs"][str(k.raw / "cut.mp4")] = "a" * 64
    if changed == "half":
        m["shared"]["files"]["assets/face_half.mp4"] = "a" * 64
        write_json(p / "ownership.json", m)
    if changed == "retime":
        write_json(k.home / "beats.json", {"data": "retimed"})
    if changed == "voice":
        (p / "assets/voice.m4a").write_bytes(b"another voice")
    if changed == "input":
        prep["outputs"]["voice.m4a"]["input_id"] = "other"
    if changed == "relink":
        prep["relink"] = {"face_half.mp4": ["v2/editorial/assets/face_half.mp4"]}
    write_json(k.home / "assets/prep.json", prep)
    with pytest.raises(ValueError):
        cb.require_review(k.home, verify=True)


def test_verified_4k_swap_and_custom_face_need_the_prepared_bytes(take):
    k = take
    p, m, _, prep = short_sources(k)
    with pytest.raises(ValueError, match="not prepared"):
        cb.check_prepared(p, m, four_k=True)
    full = k.home / "assets/face_half_4k.mp4"
    full.write_bytes(b"first")
    prep["outputs"][full.name] = {"input_id": "input", "sha256": cb.sha(full)}
    write_json(k.home / "assets/prep.json", prep)
    cb.check_prepared(p, m, four_k=True)
    look = {"sources": {"review_sources": m["review_sources"]}, "render_inputs": {"assets/face.mp4": cb.sha(full)}}
    cb.check_prepared(p, look)
    full.write_bytes(b"other")
    with pytest.raises(ValueError, match="swap"):
        cb.check_prepared(p, m, four_k=True)
    look["render_inputs"]["assets/face.mp4"] = cb.sha(full)
    with pytest.raises(ValueError, match="custom camera"):
        cb.check_prepared(p, look)


def test_incomplete_v3_render_is_not_treated_as_a_standalone_import(take):
    import prep_source
    (take.raw / "edl.json").unlink()
    assert not prep_source.cut_current(take.raw / "cut.mp4", {})
    assert prep_source.cut_current(take.raw / "import.mp4", {})


def test_piece_cache_requires_known_content_even_with_identical_timestamps(tmp_path):
    piece = tmp_path / "s-1234567890abcdef.mp4"
    piece.write_bytes(b"first")
    record = cb.record_output(piece)
    assert cb.valid_piece(piece, record)
    assert not cb.valid_piece(piece, record["stamp"])
    before = piece.stat()
    piece.write_bytes(b"other")
    os.utime(piece, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert cb.stamp(piece) == record["stamp"]
    assert not cb.valid_piece(piece, record)


@pytest.mark.parametrize("name", ["a48.wav", "a16.wav"])
def test_deep_check_catches_original_voice_replacement_even_with_same_stamp(take, name):
    k = take
    write_json(k.raw / "session.json", dict(k.session, audio_hashes=cb.audio_hashes(k.raw)))
    rawcut.cut(k.args)
    media = document(k)
    edl = read(k.raw / "edl.json")
    assert cb.current_render(k.raw, edl, media, verify=True)
    path = k.raw / name
    info = path.stat()
    data = path.read_bytes()
    path.write_bytes(data[:-3] + b"abc")
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
    assert not cb.current_render(k.raw, edl, media, verify=True)
    with pytest.raises(ValueError, match="session audio"):
        rawcut.cut(k.args)


@pytest.mark.parametrize("accepted", [False, True])
def test_status_verifies_source_audio_before_a_render_exists(take, accepted):
    k = take
    write_json(k.raw / "session.json", dict(k.session, audio_hashes=cb.audio_hashes(k.raw)))
    rawcut.cut(k.args)
    if accepted:
        accept_fixture(k)
    assert project.cut_state(k.home, verify=True) == ("approved_waiting_render" if accepted else "waiting")
    audio = k.raw / "a48.wav"
    meta = audio.stat()
    audio.write_bytes(audio.read_bytes()[:-3] + b"abc")
    os.utime(audio, ns=(meta.st_atime_ns, meta.st_mtime_ns))
    assert project.cut_state(k.home, verify=True) == "changed"


def test_move_carries_human_changes_with_source_and_leaves_old_decision_behind(take):
    k = take
    st = core.load_state(k.raw)
    st.update(keeps=[[30,90]], general="drop one", notes=[{"f": 68, "text": "three"}])
    assert core.apply(k.raw, st)["words"] == 2
    old = read(k.raw / "cut_review.json")
    rawcut.move(NS(dir=str(k.raw), frm=2, to=3, before=0))
    assert next(k.raw.glob("_history/*/cut_review.json")).is_file()
    assert read(next(k.raw.glob("_history/*/cut_review.json"))) == old
    words = read(k.raw / "words.json")
    assert [row[0] for row in words] == ["three.", "one", "two"]
    write_json(k.raw / "drops.json", {"transcript": cb.word_id(words, read(k.raw / "session.json")), "words": []})
    rawcut.cut(k.args)
    moved = core.load_state(k.raw)
    assert not moved["approved"]
    assert moved["general"] == "drop one"
    assert moved["notes"] == [{"f": 8, "text": "three"}]
    assert [words[i][0] for i in core.kept_words(words, moved)] == ["three.", "two"]
    # Deliberately restore a no-longer-corresponding review file. It cannot trim the new timeline.
    write_json(k.raw / "cut_review.json", old)
    fresh = core.load_state(k.raw)
    assert fresh["keeps"] == fresh["auto"] and not fresh["approved"] and not fresh["general"]


def test_lip_sync_change_preserves_corrections_and_requires_listen(take):
    k = take
    st = core.load_state(k.raw)
    st["keeps"][0][0] += 1
    core.apply(k.raw, st)
    rawcut.sync(NS(dir=str(k.raw), take=None, pic_delay=.083))
    rawcut.cut(k.args)
    fresh = core.load_state(k.raw)
    assert fresh["keeps"] == st["keeps"] and not fresh["approved"]


@pytest.mark.parametrize("file", ["edl", "cut_words", "cuts"])
@pytest.mark.parametrize("lost", [True, False])
def test_automatic_backup_is_checked_before_second_approval(take, file, lost):
    k = take
    accept_fixture(k)
    st = core.load_state(k.raw)
    st.update(keeps=[[0,61]], approved=None)
    core.save_draft(k.raw, st)
    bad = k.raw / f"{file}.auto.json"
    if lost:
        bad.unlink()
    else:
        write_json(bad, {**read(bad), "keeps": [[0,44]]} if file == "edl" else [["wrong"]])
    with pytest.raises(ValueError, match="backup"):
        core.load_state(k.raw)
    with pytest.raises(ValueError, match="backup"):
        core.approve_chat(k.raw, cb.decision_id(k.raw), "Synthetic fixture response")
    assert project.cut_state(k.home, verify=True) == "changed"
    assert len(read(k.raw / "cut_words.json")) == 3
    rawcut.cut(k.args)
    assert core.approve_chat(k.raw, cb.decision_id(k.raw), "Synthetic fixture response")["words"] == 2


def test_source_replacement_retires_transcript_and_old_manual_edits(take):
    k = take
    accept_fixture(k)
    new_take = k.raw / "other.mkv"
    new_take.write_bytes(b"unrelated footage")
    audio = np.zeros((3 * 48000, 2), dtype=np.float32)
    record = dict(k.session, files=[dict(k.session["files"][0], path=str(new_take))])
    rawcut.install_session(k.raw, record, audio)
    assert project.cut_state(k.home) == "source"
    with pytest.raises(ValueError, match="transcript"):
        rawcut.cut(k.args)
    for name in ("cut_review.json", "words.json", "drops.json", "edl.json"):
        assert not (k.raw / name).exists()
        assert len(list(k.raw.glob(f"_history/*/{name}"))) == 1
    assert read(next(k.raw.glob("_history/*/words.json"))) == k.words
    # Same session with identical audio must leave a timing correction alone.
    corrections = [["another", .1, .48]]
    write_json(k.raw / "words.json", corrections)
    before = cb.stamp(k.raw / "a48.wav")
    rawcut.install_session(k.raw, record, audio)
    assert cb.stamp(k.raw / "a48.wav") == before
    assert read(k.raw / "words.json") == corrections
    rawcut.install_session(k.raw, record, audio + .05)
    assert not (k.raw / "words.json").exists()


def test_camera_preview_requires_source_identity_and_unchanged_media(take, monkeypatch):
    k = take
    other = k.raw / "older.mkv"
    other.write_bytes(b"other recording")
    os.utime(other, ns=(1_000_000_000, 1_000_000_000))
    calls = []

    def fake_encode(cmd, **kw):
        if cmd[0] == "ffprobe":                                       # asked whether the file can be copied in stretches: no
            return NS(returncode=1, stdout="")
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(Path(cmd[cmd.index("-i")+1]).read_bytes())
        return NS(returncode=0)

    monkeypatch.setattr(core.subprocess, "run", fake_encode)
    preview = k.raw / "review_cam_0.mp4"
    preview.write_bytes(b"previous output without a receipt")
    core.videos(k.raw, k.session)
    assert preview.read_bytes() == k.src.read_bytes()
    core.videos(k.raw, k.session)
    assert len(calls) == 1
    second = dict(k.session, files=[dict(k.session["files"][0], path=str(other))])
    core.videos(k.raw, second)
    assert preview.read_bytes() == other.read_bytes()
    before = cb.stamp(preview)
    preview.write_bytes(b"!" * before[0])
    os.utime(preview, ns=(before[1], before[1]))
    core.videos(k.raw, second)
    assert preview.read_bytes() == other.read_bytes() and len(calls) == 3


@pytest.mark.parametrize("drop", [{"words": [[0, 0]]}, {"secs": [[0., 1.]]}])
def test_reordered_identical_lines_require_new_take_choice(take, drop):
    k = take
    for row in k.words:
        row[0] = "again"
    write_json(k.raw / "words.json", k.words)
    old_id = cb.word_id(k.words)
    write_json(k.raw / "drops.json", dict(drop, transcript=old_id))
    rawcut.cut(k.args)
    rawcut.move(NS(dir=str(k.raw), frm=2, to=3, before=0))
    words = read(k.raw / "words.json")
    assert cb.word_id(words) == old_id  # same printed script but different physical takes
    with pytest.raises(ValueError, match="transcript"):
        rawcut.cut(k.args)
    new_id = (k.raw / "words.txt").read_text(encoding="utf8").splitlines()[0].split()[1]
    session = read(k.raw / "session.json")
    assert new_id == cb.word_id(words, session) and new_id != old_id
    words[0][1] += .01
    write_json(k.raw / "words.json", words)
    write_json(k.raw / "drops.json", dict(drop, transcript=new_id))
    rawcut.cut(k.args)
    assert [w[3] for w in read(k.raw / "cut_words.json")] == [1, 2]
    rawcut.sync(NS(dir=str(k.raw), take=None, pic_delay=.083))
    rawcut.cut(k.args)
    assert cb.word_id(words, read(k.raw / "session.json")) == new_id


def test_same_length_same_write_time_replacement_retires_the_cut_and_proxy(take):
    k = take
    exact = read(k.raw / "edl.json")
    old = k.src.stat()
    preview = k.raw / "review_cam_0.mp4"
    preview.write_bytes(b"camera")
    write_json(str(preview) + ".json", core.video_record(k.src, preview))
    slot = {"src": str(k.src), "vid": 0}
    assert core.video_current(k.raw, slot, verify=True)
    k.src.write_bytes(b"!" * old.st_size)
    os.utime(k.src, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert cb.stamp(k.src) == [old.st_size, old.st_mtime_ns]
    assert not core.video_current(k.raw, slot)
    with pytest.raises(ValueError, match="recording changed on disk"):
        cb.validate_cut(k.raw, exact, verify=True)
    assert project.cut_state(k.home) == "changed"


def test_same_length_replacement_during_session_cannot_replace_current_work(take):
    k = take
    before = {p: p.read_bytes() for p in k.raw.iterdir() if p.is_file() and p != k.src}
    old = k.src.stat()
    captured = cb.source_stamps(k.session)
    k.src.write_bytes(b"*" * old.st_size)
    os.utime(k.src, ns=(old.st_atime_ns, old.st_mtime_ns))
    new_audio = np.zeros((3*48000, 2), dtype=np.float32)
    with pytest.raises(ValueError, match="changed during session"):
        rawcut.install_session(k.raw, dict(k.session), new_audio, captured=captured)
    assert all(p.read_bytes() == data for p, data in before.items())
    assert not (k.raw / "_history").exists()


def test_old_two_field_source_stamps_still_validate_without_a_migration(take):
    k = take
    legacy = {str(k.src): cb.stamp(k.src)}
    session = dict(k.session, media_stamps=legacy)
    write_json(k.raw / "session.json", session)
    rawcut.cut(k.args)
    cb.validate_cut(k.raw, read(k.raw / "edl.json"), verify=True)
    assert read(k.raw / "session.json") == session


@pytest.mark.parametrize("format_,filter_,supported", [
    (["h264", "yuv420p", "progressive"], "setpts=N/(30*TB)", True),
    (["h264", "yuv420p", "progressive"], "tpad=start=1,setpts=N/(30*TB)", False),
    (["hevc", "yuv420p10le", "progressive"], "setpts=N/(30*TB)", False),
    (["h264", "yuv420p", "tt"], "setpts=N/(30*TB)", False),
    (None, "setpts=N/(30*TB)", False),
])
def test_direct_frames_preserves_the_fallback_and_restricts_the_format(format_, filter_, supported):
    command = ["ffmpeg", "-hwaccel", "cuda", "-i", "take.mkv", "-pix_fmt", "yuv420p",
               "-vf", filter_, "-frames:v", "25", "done.part.mp4"]
    original = list(command)
    selected = rawcut.direct_frames(command, {"take.mkv": format_})
    assert command == original
    if supported:
        assert selected[:5] == ["ffmpeg", "-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]
        assert selected[selected.index("-pix_fmt")+1] == "cuda"
        assert selected[-5:] == command[-5:]
    else:
        assert selected is None


def test_render_queue_preserves_timeline_and_does_not_race_a_repeat():
    started = []

    class Pool:
        def submit(self, fn, job):
            started.append(job[1])
            return object()

    def job(name, frames):
        return ["ffmpeg", "-frames:v", str(frames)], name

    short, long = job("cut-1", 50), job("cut-2", 400)
    slots = rawcut.queue_pieces(Pool(), None, [short, long, short])
    assert started == ["cut-2", "cut-1"]
    assert slots[0] is slots[2] and slots[0] is not slots[1]


@pytest.fixture(params=[True, False], ids=["fast_join", "old_join"])
def joining(request, monkeypatch):
    """Both ways to put a cut together. Returns the wrapper for a fake ffmpeg that answers the separate sound encode."""
    monkeypatch.setattr(rawcut, "FAST_JOIN", request.param)
    monkeypatch.setattr(rawcut, "ffmpeg_version", lambda: "ffmpeg version test")

    def sound(encode):
        def run(cmd, **kwargs):
            if "0:a" in cmd:
                assert request.param and "concat" not in cmd
                Path(cmd[-1]).write_bytes(b"sound")
                return NS(returncode=0, stderr="")
            return encode(cmd, **kwargs)
        return run
    return sound


@pytest.mark.parametrize("mode", ["hardware", "fallback", "cpu_decode", "off"])
def test_draft_uses_same_fps_and_can_fall_back_from_a_driver_error(take, monkeypatch, mode, joining):
    k = take
    k.session["files"][0]["video_format"] = ["h264", "yuv420p", "progressive"]
    write_json(k.raw / "session.json", k.session)
    rawcut.cut(k.args)
    k.args.draft = True
    edl = read(k.raw / "edl.json")
    wanted = sum(b-a for a, b in edl["keeps"])
    if mode == "off":
        monkeypatch.setenv("RAWCUT_DIRECT_FRAMES", "0")
    else:
        monkeypatch.delenv("RAWCUT_DIRECT_FRAMES", raising=False)
    stages = []

    def encode(cmd, **kwargs):
        if "concat" in cmd:
            Path(cmd[-1]).write_bytes(b"the joined cut")
        else:
            direct = "-hwaccel_output_format" in cmd
            stage = "direct" if direct else ("download" if "-hwaccel" in cmd else "cpu")
            stages.append(stage)
            if (direct and mode != "hardware") or (stage == "download" and mode == "cpu_decode"):
                return NS(returncode=1, stderr="unsupported")
            assert int(cmd[cmd.index("-frames:v")+1]) == wanted
            assert cmd[cmd.index("-vf")+1] == "setpts=N/(30*TB)"
            if stage != "direct":
                assert cmd[cmd.index("-pix_fmt")+1] == "yuv420p"
            Path(cmd[-1]).write_bytes(b"frames")
        return NS(returncode=0, stderr="")

    monkeypatch.setattr(rawcut.subprocess, "run", joining(encode))
    monkeypatch.setattr(rawcut, "ffprobe", lambda *a: {"streams": [{"nb_read_packets": wanted}]})
    rawcut.render(k.args)
    expected = {"hardware": ["direct"], "fallback": ["direct", "download"],
                "cpu_decode": ["direct", "download", "cpu"], "off": ["download"]}
    assert stages == expected[mode]
    assert cb.current_render(k.raw, edl, read(k.raw / "rendered.json"), verify=True)


@pytest.mark.parametrize("stored_hashes", [True, False])
def test_refresh_of_identical_earlier_v3_recording_preserves_active_edits(take, stored_hashes):
    k = take
    camera = k.raw / "old-cam.mkv"
    camera.write_bytes(b"other stream")
    row = dict(k.session["files"][0], camera={"path": str(camera), "lag": 0, "seek_off": 0, "frames": 90})
    old = dict(k.session, files=[row])
    old["media_stamps"] = cb.source_stamps(old, legacy=True)
    audio = np.zeros((3 * 48000, 2), dtype=np.float32)
    rawcut.write_wav(str(k.raw / "a48.wav"), audio, 48000)
    rawcut.write_wav(str(k.raw / "a16.wav"), audio.mean(1)[::3], 16000)
    if stored_hashes:
        old["audio_hashes"] = cb.audio_hashes(k.raw)
    write_json(k.raw / "session.json", old)
    rawcut.cut(k.args)
    decision = accept_fixture(k)
    before = {p: (p.read_bytes(), cb.stamp(p)) for p in k.raw.iterdir() if p.is_file() and p.suffix != ".lock"}
    fmt = ["h264", "yuv420p", "progressive"]
    new = dict(old, files=[dict(row, video_format=fmt, camera=dict(row["camera"], video_format=fmt))])
    rawcut.install_session(k.raw, new, audio, captured=cb.source_stamps(new))
    assert all((p.read_bytes(), cb.stamp(p)) == state for p, state in before.items())
    assert not (k.raw / "_history").exists()
    cb.validate_cut(k.raw, decision, verify=True)
    assert cb.approval_matches(decision, read(k.raw / "cut_review.json"))
    # A real change must still retire the indices even when there was no old hash.
    rawcut.install_session(k.raw, new, audio + .025)
    assert not (k.raw / "words.json").exists()
    assert read(next(k.raw.glob("_history/*/words.json"))) == k.words


def test_waiting_to_install_session_cannot_retire_work_after_source_changes(take, monkeypatch):
    import contextlib
    k = take
    captured = cb.source_stamps(k.session)
    real_lock = rawcut.exclusive

    @contextlib.contextmanager
    def waiting(path):
        with real_lock(path):
            k.src.write_bytes(b"external replacement during wait")
            yield

    monkeypatch.setattr(rawcut, "exclusive", waiting)
    with pytest.raises(ValueError, match="recording changed during session"):
        rawcut.install_session(k.raw, dict(k.session), np.zeros((3 * 48000, 2)), captured=captured)
    assert read(k.raw / "words.json") == k.words
    assert read(k.raw / "session.json") == k.session
    assert not (k.raw / "_history").exists()


def test_snapshot_from_another_take_cannot_pass_as_this_cut(take, monkeypatch):
    k = take
    k.args.draft = True
    other = k.raw / "unrelated.mkv"
    other.write_bytes(b"previous")
    old = dict(k.session, files=[dict(k.session["files"][0], path=str(other))])
    old["media_stamps"] = cb.source_stamps(old)
    load = rawcut.load
    stale = [old]

    def before_refresh(directory, filename, *args):
        if filename == "session.json" and stale:
            return stale.pop()
        return load(directory, filename, *args)

    monkeypatch.setattr(rawcut, "load", before_refresh)
    monkeypatch.setattr(rawcut.subprocess, "run", lambda *a, **kw: pytest.fail("encoded an unrelated source"))
    with pytest.raises(ValueError, match="session changed"):
        rawcut.render(k.args)
    assert not (k.raw / "rendered.json").exists()


@pytest.mark.parametrize("overlap", [True, False])
def test_duplicate_take_pieces_encode_once_and_appear_twice(take, monkeypatch, overlap, joining):
    k = take
    k.args.draft = True
    row = dict(k.session["files"][0], frames=30, file_frames=90)
    session = dict(k.session, frames=60, files=[row, dict(row, start_frame=30)])
    write_json(k.raw / "session.json", session)
    edl = dict(read(k.raw / "edl.json"), inputs=cb.inputs(k.raw), keeps=[[0, 30], [30, 60]], dur=2.)
    write_json(k.raw / "edl.json", edl)
    encoded = []

    def encode(cmd, **kwargs):
        if "concat" in cmd:
            lines = Path(cmd[cmd.index("-i") + 1]).read_text().splitlines()
            assert len(lines) == 4 and lines[:2] == lines[2:]
            Path(cmd[-1]).write_bytes(b"joined")
        else:
            encoded.append(cmd[-1])
            Path(cmd[-1]).write_bytes(b"frames")
        return NS(returncode=0, stderr="")

    monkeypatch.setattr(rawcut, "OVERLAP_RENDER", overlap)
    monkeypatch.setattr(rawcut.subprocess, "run", joining(encode))
    monkeypatch.setattr(rawcut, "ffprobe", lambda *a: {"streams": [{"nb_read_packets": 60}]})
    rawcut.render(k.args)
    assert len(encoded) == 1
    assert cb.current_render(k.raw, edl, read(k.raw / "rendered.json"), verify=True)


@pytest.mark.parametrize("mode", ["short", "persistent", "broken_concat"])
def test_short_encode_repairs_only_the_bad_piece_and_never_journals_a_persistent_error(take, monkeypatch, mode, joining):
    k = take
    k.args.draft = True
    k.session["files"][0]["video_format"] = ["h264", "yuv420p", "progressive"]
    write_json(k.raw / "session.json", k.session)
    edl = dict(read(k.raw / "edl.json"), inputs=cb.inputs(k.raw), keeps=[[0, 30], [50, 70]], dur=50/30)
    write_json(k.raw / "edl.json", edl)
    steps = []
    counts = {}

    def encode(cmd, **kwargs):
        if "concat" in cmd:
            if mode == "broken_concat" and sum(counts.values()) < 50:
                raise rawcut.subprocess.CalledProcessError(1, cmd)
            Path(cmd[-1]).write_bytes(b"joined")
        else:
            n = int(cmd[cmd.index("-frames:v") + 1])
            direct = "-hwaccel_output_format" in cmd
            steps.append((n, direct))
            got = n - 2 if n == 30 and (direct or mode == "persistent") else n
            counts[Path(cmd[-1]).name.replace(".part.mp4", ".mp4")] = got
            Path(cmd[-1]).write_bytes(bytes(got))
        return NS(returncode=0, stderr="")

    def probe(path, *args):
        count = counts.get(Path(path).name, sum(counts.values()))
        return {"streams": [{"nb_read_packets": str(count)}]}

    monkeypatch.delenv("RAWCUT_DIRECT_FRAMES", raising=False)
    monkeypatch.setattr(rawcut.subprocess, "run", joining(encode))
    monkeypatch.setattr(rawcut, "ffprobe", probe)
    if mode == "persistent":
        with pytest.raises(ValueError, match="FRAME COUNT"):
            rawcut.render(k.args)
        assert not (k.raw / "rendered.json").exists()
        cache = read(k.raw / "_pieces/pieces.json")
        assert [counts[key] for key in cache if not key.startswith("a-")] == [20]
        # A normal retry must not re-use the known short piece.
        mode = "short"
        monkeypatch.setenv("RAWCUT_DIRECT_FRAMES", "0")
        rawcut.render(k.args)
        assert steps.pop() == (30, False)
    else:
        rawcut.render(k.args)
    assert sorted(steps) == [(20, True), (30, False), (30, True)]
    assert cb.current_render(k.raw, edl, read(k.raw / "rendered.json"), verify=True)
