"""Damage, interrupted writes and page-offset recovery in an isolated charcoal cache."""
from argparse import Namespace
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "templates/charcoal/build_kit")]
import edit_evidence as ev
from edit_files import write_json
from long_cache import SliceCache, sidecar
import long_evidence as long
import render_slices
import render_slices_x264


def unexpected_probe(*args):
    raise AssertionError("a measured slice must only need its bytes checked")


def work(tmp_path, *, version=3, probe=unexpected_probe):
    home = tmp_path / "work/cache-test"
    if version:
        write_json(home / "run.json", {"editor": {"version": version, "format": "long"}})
    store = home / "slices/nv-1080"
    (store / "reels").mkdir(parents=True, exist_ok=True)
    return SliceCache(store, 1, 30, probe)


def put(cache, name="a4158893b24e425a.mp4", *, data=b"fresh encoded bytes", frames=42, pages=None):
    tmp = cache.store / "_stage.mp4"
    tmp.write_bytes(data)
    dest = (cache.store if pages is None else cache.reels) / name
    cache.publish(tmp, dest, frames, pages=pages)
    return dest


def test_absent_proof_only_a_miss_in_v3_existing_file_is_safe(tmp_path):
    cache = work(tmp_path, version=0, probe=lambda *_: 42)
    path = cache.store / "opening.mp4"
    path.write_bytes(b"earlier unbound bytes")
    assert cache.hit(path, 42)
    cache.check_join([{"mp4": path, "frames": 42}], [ev.output_record(path)])
    assert not cache.hit(path, 43)
    guarded = work(tmp_path)
    assert not guarded.hit(path, 42)
    assert path.read_bytes() == b"earlier unbound bytes"
    assert not sidecar(path).exists()
    put(guarded, path.name)
    assert path.read_bytes() == b"fresh encoded bytes"
    saved, = (cache.store / "unverified").glob("*/opening.mp4")
    assert saved.read_bytes() == b"earlier unbound bytes"


def test_same_size_timestamp_and_name_do_not_hide_different_picture(tmp_path):
    cache = work(tmp_path)
    path = put(cache)
    assert cache.hit(path, 42)
    old = path.stat()
    replaced = b"x" * old.st_size
    path.write_bytes(replaced)
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert not work(tmp_path).hit(path, 42)
    with pytest.raises(ValueError, match="changed before join"):
        cache.check_join([{"mp4": path, "frames": 42}], [ev.output_record(path)])
    put(cache)
    assert [p.read_bytes() for p in (cache.store / "unverified").glob("*/" + path.name)] == [replaced]


def test_measured_key_rate_size_and_frame_count_are_bound(tmp_path):
    cache = work(tmp_path)
    path = put(cache)
    assert work(tmp_path).hit(path, 42)
    assert not cache.hit(path, 40)
    assert not SliceCache(cache.store, 2, 30, unexpected_probe).hit(path, 42)
    assert not SliceCache(cache.store, 1, 60, unexpected_probe).hit(path, 42)
    foreign = cache.store / "other.mp4"
    shutil.copy2(path, foreign)
    shutil.copy2(sidecar(path), sidecar(foreign))
    assert not cache.hit(foreign, 42)
    receipt = ev.read(sidecar(path))
    write_json(sidecar(path), {**receipt, "frames": 40})
    assert not cache.hit(path, 40)
    sidecar(path).write_text("{")
    assert not cache.hit(path, 42)


def test_failed_encoder_and_missing_receipt_never_make_a_false_hit(tmp_path, monkeypatch):
    cache = work(tmp_path)
    path = put(cache)
    sidecar(path).unlink()
    assert not cache.hit(path, 42)
    assert path.exists()
    import long_cache
    monkeypatch.setattr(long_cache, "write_json", lambda *_: (_ for _ in ()).throw(OSError("no space")))
    with pytest.raises(OSError, match="no space"):
        put(cache)
    assert not SliceCache(cache.store, 1, 30, unexpected_probe).hit(path, 42)
    assert len(list((cache.store / "unverified").glob("*/" + path.name))) == 1


@pytest.mark.parametrize("bad", ["{", "[]", '{"k":["../bad.mp4",0,7]}',
                                   '{"k":["a4158893b24e425a.mp4",3,7]}'])
def test_rebuilds_page_lookup_from_measured_offsets_not_untrusted_index(tmp_path, bad):
    cache = work(tmp_path)
    mapping = {"k": ["a4158893b24e425a.mp4", 20, 7]}
    path = put(cache, pages=mapping)
    cache.index.write_text(bad)
    assert cache.page_index() == mapping
    assert cache.cached_page("k", 7) == (path, 20)
    assert not cache.cached_page("k", 8)
    cache.save_index()
    assert ev.read(cache.index) == mapping
    prior, = (cache.store / "unverified").glob("*/pages.json")
    assert prior.read_text() == bad
    # A size-preserving replacement must never become source pixels for a newly rendered slice.
    path.write_bytes(b"x" * path.stat().st_size)
    new = work(tmp_path)
    new.page_index()
    assert new.cached_page("k", 7) is None
    new.prune(set())
    assert path.exists()


def test_corrupt_legacy_index_cannot_remove_or_redirect_unknown_reels(tmp_path):
    cache = work(tmp_path, version=0)
    old = cache.reels / "old.mp4"
    old.write_bytes(b"untracked")
    cache.index.write_text('{"k":["../old.mp4",0,5]}')
    assert not cache.page_index()
    assert not cache.cached_page("k", 5)
    cache.prune(set())
    assert old.read_bytes() == b"untracked"


def test_broken_pointer_then_same_pages_are_persisted(tmp_path):
    cache = work(tmp_path)
    pages = {"k": ["a4158893b24e425a.mp4", 2, 10]}
    write_json(cache.index, pages)
    index = cache.page_index()
    assert not index
    path = put(cache, pages=pages)
    index.update(pages)
    cache.save_index()
    assert ev.read(cache.index) == pages
    cache.prune({"k"})
    assert path.exists()
    cache.prune(set())
    assert not path.exists() and not sidecar(path).exists()


@pytest.mark.parametrize("data", [{"k": ["a4158893b24e425a.mp4", 40, 5]},
                                   {"k": ["../a4158893b24e425a.mp4", 0, 5]},
                                   {"k": ["a4158893b24e425a.mp4", -1, 5]},
                                   {"k": ["a4158893b24e425a.mp4", True, 5]},
                                   {"k": ["a4158893b24e425a.mp4", 0, 0]}])
def test_bad_page_ranges_refused(tmp_path, data):
    with pytest.raises(ValueError, match="offsets"):
        put(work(tmp_path), pages=data)


def test_visual_retime_preserves_background_and_changes_only_affected_keys(tmp_path):
    home = work(tmp_path).store.parents[1]
    tools = home / "full/tools"
    write_json(tools / "video.json", {"face": {"radius": 36}})

    def keys(frame=120, t0=4):
        rows = [{"id": "scene", "key": "full", "frame0": frame,
                 "pg": {"win": {"x": 1, "y": 2, "scale": 1}, "pkey": "page"}},
                {"id": "shot", "key": "footage", "ff": {"src": "cam", "t0": t0}}]
        long.bind_cache(home, long.media(home), rows)
        return rows[0]["pg"]["pkey"], rows[0]["key"], rows[1]["key"]

    original = keys()
    moved = keys(frame=121)
    assert moved[0] == original[0] and moved[1] != original[1] and moved[2] == original[2]
    write_json(tools / "video.json", {"face": {"radius": 50}})
    rounded = keys()
    assert rounded[0] == original[0] and rounded[1] != original[1] and rounded[2] == original[2]
    assert keys(t0=5)[2] != original[2]
    write_json(tools / "holds.json", [[1, 1]])
    assert keys()[2] != original[2]
    assert keys(t0=5)[2] == original[2]  # effective source time is 4 s again
    write_json(tools / "clips.json", [{"id": "scene-v", "src": "cam", "start": 1, "end": 3}])
    clipped = keys()
    assert clipped[0] != original[0]
    write_json(tools / "clips.json", [{"id": "scene-v", "src": "cam", "start": 1, "end": 4}])
    assert keys()[0] != clipped[0]


def test_software_keeps_the_actual_card_layout_and_a_changed_card_misses_cache(tmp_path, monkeypatch):
    home = work(tmp_path).store.parents[1]
    full = home / "full"
    path = full / "cards/example.html"
    path.parent.mkdir(parents=True)
    path.write_text("first")
    card = {"html": "cards/example.html", "x": 96, "y": 128, "w": 640, "h": 360, "r": 16}
    ff = {"card": card, "crop": [0, 0, 640, 360], "src": "screen", "h": 1080, "t0": 1}
    row = {"id": "layout", "key": "layout", "ff": ff, "frame0": 30, "frames": 10}
    write_json(full / "tools/slices.json", [row])

    def current():
        rows = ev.read(full / "tools/slices.json")
        long.bind_cache(home, long.media(home), rows)
        assert rows[0]["ff"]["card"]["assets"] == ""  # HTML-only card still has a valid cache tag.
        return rows[0]["key"]

    before = current()
    path.write_text("other")
    assert before != current()
    commands = []
    monkeypatch.setattr(render_slices, "card_stills", lambda *_: (full / "bg.png", full / "mask.png"))
    monkeypatch.setattr(render_slices_x264, "run", lambda cmd, *_: commands.append(cmd) or 0)
    render_slices_x264.ff_slice(home, full, row, 1, {}, [], home / "result.mp4", home / "log.txt")
    cmd, = commands
    assert "libx264" in cmd and "h264_nvenc" not in cmd and str(full / "mask.png") in cmd
    assert "overlay=96:128" in cmd[cmd.index("-filter_complex") + 1]


def test_real_software_render_and_recovery(tmp_path, capsys):
    if not all(shutil.which(command) for command in ("ffmpeg", "ffprobe", "node")):
        pytest.skip("requires local ffmpeg, ffprobe and node")
    home = work(tmp_path).store.parents[1]
    tools = home / "full/tools"
    tools.mkdir(parents=True)
    (home / "full/assets").mkdir()
    (home / "raw").mkdir()
    (tools / "build.mjs").write_text("// known rendered project layout")
    write_json(tools / "sections.json", {"sections": [{"start": 0, "title": "Opening"}]})
    write_json(tools / "video.json", {"fps": 30, "end0": .3})
    write_json(tools / "slices.json", [{"id": "cam", "frame0": 0, "frames": 9, "key": "cam",
                "start": 0, "end": .3, "ff": {"src": "cam", "crop": [0, 0, 640, 360],
                                             "h": 1080, "t0": 0, "place": "off", "win": None}}])

    def media(filter_, dest, *opts):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "lavfi", "-i", filter_,
                        *opts, str(dest)], check=True)

    media("sine=sample_rate=48000:duration=0.3", home / "full/assets/voice.m4a", "-c:a", "aac")
    media("color=navy:s=640x360:r=30:d=0.3", home / "raw/cam_cut.mp4", "-c:v", "libx264", "-threads", "2")

    def render(rev):
        args = Namespace(rev=rev, res="", partial=True, dry=False, no_ff=False, workers=1, background=True)
        with long.Render(home, args, "x264") as job:
            render_slices_x264.render(args, job)
        return ev.sha(job.out), capsys.readouterr().out

    initial, text = render("pilot")
    assert "0 re-used" in text
    same, text = render("pilot-two")
    assert initial == same and "1 re-used" in text
    cache = home / "slices/1080"
    path, = cache.glob("*.mp4")
    bad = home / "other.mp4"
    media("color=orange:s=1920x1080:r=30:d=0.3", bad, "-c:v", "libx264", "-threads", "2")
    assert render_slices.frames(bad, 1, 30) == 9
    shutil.copyfile(bad, path)
    fixed, text = render("pilot-recovery")
    assert fixed == initial and "0 re-used" in text
    archived, = (cache / "unverified").glob("*/*.mp4")
    assert ev.sha(archived) == ev.sha(bad)
