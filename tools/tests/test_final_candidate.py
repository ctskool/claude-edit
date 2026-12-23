"""The 4K join prepared while he watches: published only for the exact review he approved, refused for anything else."""
from argparse import Namespace
import json
import os
import subprocess

import pytest

import test_long_v3 as base
from test_long_v3 import approval, evidence, home, load, long, opts, receipt, render, render_slices, seeds, status, write_json  # noqa: F401
import file_proof
from long_cache import sidecar


def candidate(home, gpu=True, **kw):
    engine = render_slices if gpu else base.render_slices_x264
    args = Namespace(**vars(opts("4k-candidate", "4k")) | {"candidate": True} | kw)
    with long.Render(home, args, "nvenc" if gpu else "x264") as job:
        engine.render(args, job)
    return long.candidate_records(home)


def reviewed(home, approve=False):
    render(home, opts("v1"), gpu=True)
    pic = load(home)
    if approve:
        approval.start(home / "v2/editorial", pic["file_sha256"])
    return pic


def approve(home, pic):
    assert approval.start(home / "v2/editorial", pic["file_sha256"])["state"] == "approved"


def streams(path):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0", "-c", "copy", "-f", "streamhash", "-"],
                          check=True, capture_output=True, text=True).stdout


def frames_and_sound(path):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0", "-f", "streamhash", "-"],
                          check=True, capture_output=True, text=True).stdout


@pytest.fixture
def joins(monkeypatch):
    """How many times a file was joined, and how many were decoded and measured."""
    count = {"join": 0, "decode": 0}
    run, measure = subprocess.run, render_slices.measure

    def counted(cmd, *a, **k):
        count["join"] += isinstance(cmd, list) and "concat" in cmd
        return run(cmd, *a, **k)

    def measured(path, decode=False):
        count["decode"] += decode
        return measure(path, decode)

    monkeypatch.setattr(render_slices.subprocess, "run", counted)
    monkeypatch.setattr(render_slices, "measure", measured)
    return count


def no_final(home):
    return not list((home / "out").glob("*final*"))


@pytest.mark.parametrize("gpu", [True, False])
def test_approval_publishes_the_prepared_bytes_and_equals_an_ordinary_final(home, joins, gpu):
    pic = reviewed(home)
    (folder, data), = candidate(home, gpu)
    made = folder / "candidate.mp4"
    assert no_final(home) and evidence.sha(made) == data["output"]["sha256"]
    assert status(home)["delivery"] == {"files": [], "status": "none"}
    with pytest.raises(ValueError, match="active"):
        render(home, opts("final", "4k"), gpu)
    assert no_final(home) and made.is_file()
    approve(home, pic)
    joins.update(join=0, decode=0)
    first = render(home, opts("final", "4k"), gpu)
    assert joins == {"join": 0, "decode": 0} and not made.exists() and not long.candidate_records(home)
    record = evidence.read(receipt(home, pic))
    assert record["stage"] == "done" and record["output"]["sha256"] == evidence.sha(first) == data["output"]["sha256"]
    assert record["output"]["name"] == first.name and record["output"]["mtime_ns"] == first.stat().st_mtime_ns
    assert status(home, True)["delivery"]["status"] == "verified"
    # The ordinary route on the same slices: same packets, same decoded frames and sound, same record.
    second = render(home, opts("final_r2", "4k"), gpu)
    assert joins == {"join": 1, "decode": 1}
    other = evidence.read(receipt(home, pic))
    assert streams(first) == streams(second) and frames_and_sound(first) == frames_and_sound(second)
    assert record["loudness"] == other["loudness"] and record["chapters_sha256"] == other["chapters_sha256"]
    assert record["slices"] == other["slices"] and record["inputs"] == other["inputs"]
    assert status(home, True)["delivery"]["status"] == "verified"


def test_second_request_for_the_same_review_does_no_work(home, joins):
    reviewed(home)
    before, = candidate(home)
    joins.update(join=0, decode=0)
    assert candidate(home) == [before] and joins == {"join": 0, "decode": 0}


@pytest.mark.parametrize("name", ["full/tools/chapter.mjs", "docs/report.md", "full/assets/art.svg", "raw/cut_words.json"])
def test_changed_source_refuses_the_final_with_a_candidate_waiting(home, name):
    pic = reviewed(home)
    candidate(home)
    approve(home, pic)
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[]")
    with pytest.raises(ValueError, match="changed since rendering"):
        render(home, opts("final", "4k"), gpu=True)
    assert no_final(home)
    path.unlink()
    render(home, opts("final", "4k"), gpu=True)


def test_changed_voice_refuses_and_a_new_review_never_gets_the_old_sound(home, seeds):
    pic = reviewed(home)
    (old, _), = candidate(home)
    approve(home, pic)
    louder = home / "full/assets/louder.m4a"
    base.sound_or_picture(louder, ["sine=frequency=700:sample_rate=48000:duration=1", "-c:a", "aac"])
    louder.replace(home / "full/assets/voice.m4a")
    with pytest.raises(ValueError, match="changed since rendering"):
        render(home, opts("final", "4k"), gpu=True)
    render(home, opts("v2"), gpu=True)
    new = load(home, "v2")
    approve(home, new)
    prepared = streams(old / "candidate.mp4")
    out = render(home, opts("final", "4k"), gpu=True)
    assert streams(out) != prepared and not old.exists()
    assert status(home, True)["delivery"]["status"] == "verified"


def test_revoked_failed_or_missing_approval_refuses(home):
    pic = reviewed(home)
    (folder, _), = candidate(home)
    active = home / "beat/approvals/active.json"
    decision = home / f"beat/approvals/{pic['file_sha256'][:16]}.json"
    approve(home, pic)
    kept = active.read_bytes(), decision.read_bytes()
    active.unlink()
    with pytest.raises(ValueError, match="active"):
        render(home, opts("final", "4k"), gpu=True)
    active.write_bytes(kept[0])
    write_json(decision, evidence.read(decision) | {"result": "FAIL"})
    with pytest.raises(ValueError, match="active"):
        render(home, opts("final", "4k"), gpu=True)
    decision.write_bytes(kept[1])
    (home / "notes.jsonl").write_text(json.dumps({"id": "n1", "picture_sha": pic["file_sha256"], "scope": "frame"}) + "\n")
    with pytest.raises(ValueError, match="open notes"):
        render(home, opts("final", "4k"), gpu=True)
    (home / "notes.jsonl").unlink()
    assert no_final(home) and (folder / "candidate.mp4").is_file()
    render(home, opts("final", "4k"), gpu=True)


def test_approval_revoked_in_the_last_moment_publishes_nothing(home, monkeypatch):
    pic = reviewed(home)
    (folder, data), = candidate(home)
    approve(home, pic)
    publish = long.Render.publish

    def late(self, *a, **k):
        (home / "beat/approvals/active.json").unlink()
        return publish(self, *a, **k)

    monkeypatch.setattr(long.Render, "publish", late)
    with pytest.raises(ValueError, match="active"):
        render(home, opts("final", "4k"), gpu=True)
    assert no_final(home) and evidence.read(receipt(home, pic))["stage"] == "error"
    assert evidence.sha(folder / "candidate.mp4") == data["output"]["sha256"]


def test_pilot_scope_gets_slices_only_and_its_click_opens_no_final(home, capsys):
    render(home, opts("v1"), gpu=True)
    pilot = load(home, until=.5)
    assert not candidate(home)
    assert "No final candidate" in capsys.readouterr().out
    approval.start(home / "v2/editorial", pilot["file_sha256"])
    with pytest.raises(ValueError, match="full review"):
        render(home, opts("final", "4k"), gpu=True)
    assert not candidate(home, partial=True)
    full = load(home)
    (folder, data), = candidate(home)
    assert data["key"]["review"]["file_sha256"] == full["file_sha256"] != pilot["file_sha256"]
    # Back on the pilot, the full candidate is no use either.
    load(home, until=.5)
    with pytest.raises(ValueError, match="full review"):
        render(home, opts("final", "4k"), gpu=True)
    assert no_final(home)


def test_candidate_belongs_to_one_review_even_when_the_picture_is_the_same(home, joins):
    reviewed(home)
    (folder, _), = candidate(home)
    render(home, opts("v2"), gpu=True)
    second = load(home, "v2")
    approve(home, second)
    joins.update(join=0, decode=0)
    render(home, opts("final", "4k"), gpu=True)
    assert joins == {"join": 1, "decode": 1} and not folder.exists()
    assert evidence.read(receipt(home, second))["inputs"]["composition_rev"] == "v2"


@pytest.mark.parametrize("damage", ["same_size_and_time", "short", "gone", "record", "loudness", "no_record"])
def test_damaged_candidate_is_never_published(home, joins, damage, capsys):
    pic = reviewed(home)
    (folder, data), = candidate(home)
    video, record = folder / "candidate.mp4", folder / "candidate.json"
    st = video.stat()
    body = bytearray(video.read_bytes())
    if damage == "same_size_and_time":
        body[len(body) // 2] ^= 1
        video.write_bytes(body)
        os.utime(video, ns=(st.st_atime_ns, st.st_mtime_ns))
    elif damage == "short":
        video.write_bytes(body[:-9])
    elif damage == "gone":
        video.unlink()
    elif damage == "record":
        record.write_text("{")
    elif damage == "loudness":
        write_json(record, evidence.read(record) | {"loudness": data["loudness"] | {"lufs": -3}})
    else:
        record.unlink()
    approve(home, pic)
    joins.update(join=0, decode=0)
    out = render(home, opts("final", "4k"), gpu=True)
    assert joins == {"join": 1, "decode": 1}
    assert evidence.sha(out) == evidence.read(receipt(home, pic))["output"]["sha256"]
    assert streams(out) and status(home, True)["delivery"]["status"] == "verified"


@pytest.mark.parametrize("proofs", ["0", ""])
def test_damaged_slice_is_noticed_although_the_candidate_is_whole(home, monkeypatch, tmp_path, proofs):
    monkeypatch.setenv(file_proof.SWITCH, proofs and str(tmp_path / "proofs") if proofs != "0" else "0")
    monkeypatch.setattr(file_proof, "MIN", 0)
    pic = reviewed(home)
    candidate(home)
    approve(home, pic)
    path = home / "slices/nv-4k/abc.mp4"
    st, body = path.stat(), bytearray(path.read_bytes())
    body[len(body) // 2] ^= 1
    path.write_bytes(body)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    # The renderer wants to draw it again. In this fixture there is nothing to draw with.
    with pytest.raises((AssertionError, SystemExit, KeyError)):
        render(home, opts("final", "4k"), gpu=True)
    assert no_final(home) and evidence.read(receipt(home, pic))["stage"] == "error"


def test_different_slices_or_tools_join_again(home, joins, seeds, monkeypatch):
    pic = reviewed(home)
    candidate(home)
    approve(home, pic)
    # Same key, another valid encode of it: the final must be the file made from today's slice.
    path = home / "slices/nv-4k/abc.mp4"
    base.sound_or_picture(home / "other.mp4", ["color=c=maroon:s=3840x2160:r=30:d=1", "-c:v", "libx264", "-preset", "ultrafast",
                                               "-threads", "2", "-pix_fmt", "yuv420p"])
    base.seed_slice(home / "other.mp4", path, 2)
    joins.update(join=0, decode=0)
    first = render(home, opts("final", "4k"), gpu=True)
    assert joins == {"join": 1, "decode": 1}
    assert evidence.read(receipt(home, pic))["slices"][0]["sha256"] == evidence.sha(path)
    candidate(home)
    monkeypatch.setattr(long, "maker", lambda backend: "a different ffmpeg")
    joins.update(join=0, decode=0)
    second = render(home, opts("final_r2", "4k"), gpu=True)
    assert joins == {"join": 1, "decode": 1} and streams(first) == streams(second)


def test_switch_makes_an_ordinary_final(home, joins, monkeypatch):
    pic = reviewed(home)
    candidate(home)
    approve(home, pic)
    monkeypatch.setenv("CLAUDE_EDIT_FINAL_CANDIDATE", "0")
    joins.update(join=0, decode=0)
    render(home, opts("final", "4k"), gpu=True)
    assert joins == {"join": 1, "decode": 1} and status(home, True)["delivery"]["status"] == "verified"


def test_project_edited_while_the_candidate_was_made_keeps_nothing(home, monkeypatch):
    reviewed(home)
    keep = long.Render.keep_candidate

    def edited(self, *a, **k):
        (home / "full/tools/chapter.mjs").write_text("late edit")
        return keep(self, *a, **k)

    monkeypatch.setattr(long.Render, "keep_candidate", edited)
    with pytest.raises(ValueError, match="candidate not kept"):
        candidate(home)
    assert not long.candidate_records(home) and not list((home / long.CANDIDATES).glob("*/*.mp4"))


def test_too_loud_or_undecodable_joins_never_become_candidates(home, monkeypatch):
    reviewed(home)
    original = render_slices.measure

    def too_hot(path, decode=False):
        return original(path, decode) | ({"input_tp": "-0.60"} if decode else {})

    monkeypatch.setattr(render_slices, "measure", too_hot)
    with pytest.raises(ValueError, match="true peak limit"):
        candidate(home)
    monkeypatch.setattr(render_slices, "measure", original)
    assert not long.candidate_records(home)


def test_bitstream_damage_behind_a_valid_checksum_fails_the_decode_check(home, seeds):
    """A slice can carry the right checksum of wrong bytes. Only decoding every frame in software sees it:
    NVDEC accepted all 48 damaged copies of real 4K slices without a word."""
    reviewed(home)
    noisy = home / "noisy.mp4"
    base.sound_or_picture(noisy, ["testsrc2=s=3840x2160:r=30:d=1", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2",
                                  "-pix_fmt", "yuv420p"])
    body = bytearray(noisy.read_bytes())
    at = body.index(b"mdat") + (len(body) - body.index(b"mdat")) // 2
    body[at:at + 24] = bytes(b ^ 0x5A for b in body[at:at + 24])
    noisy.write_bytes(body)
    path = home / "slices/nv-4k/abc.mp4"
    base.seed_slice(noisy, path, 2)
    assert evidence.read(sidecar(path))["frames"] == 30
    with pytest.raises((subprocess.CalledProcessError, ValueError)):
        candidate(home)
    assert not long.candidate_records(home)


def test_a_stopped_join_leaves_nothing_behind_for_good(home):
    """A killed candidate cannot clean up after itself: its staging folder can hold a whole 4K movie."""
    reviewed(home)
    left = home / "out/.join-killed"
    left.mkdir()
    (left / "movie.mp4").write_bytes(b"x" * 1000)
    kept = home / "out/notes"
    kept.mkdir()
    assert candidate(home) and not left.exists() and kept.is_dir()


def test_candidate_option_refuses_misuse(home):
    for args in (opts("final", "4k"), opts("v9")):
        args.candidate = True
        with pytest.raises(ValueError, match="candidate"):
            render(home, args)
