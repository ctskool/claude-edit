"""Real, tiny cached H.264 slices. No camera files, network, Chrome or GPU capture required."""
from argparse import Namespace
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/beat_review"), str(KIT)]
import approval
import edit_evidence as evidence
from edit_files import write_json
from long_cache import SliceCache
import long_evidence as long
import project
import render_slices
import render_slices_x264
import to_player


def opts(rev, res="", partial=False, dry=False):
    return Namespace(rev=rev, res=res, partial=partial, dry=dry,
                     no_reel=False, no_ff=False, workers=1, jobs=1, background=True)


def render(home, args, gpu=False):
    engine = render_slices if gpu else render_slices_x264
    with long.Render(home, args, "nvenc" if gpu else "x264") as job:
        engine.render(args, job)
    return job.out


def load(home, rev="v1", until=None):
    to_player.load(Namespace(run=str(home), rev=rev, mp4=home / f"out/{home.name}-{rev}.mp4",
                             until=until, no_retime=False, sentences=False))
    return evidence.latest(home)


def status(home, verify=False):
    return project.inspect_project(home.parents[1], home.name, verify)


def receipt(home, pic):
    return home / f"beat/approvals/final-{pic['file_sha256'][:16]}.json"


def sound_or_picture(where, scenario):
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", *scenario, str(where)], check=True)


@pytest.fixture(scope="module")
def seeds(tmp_path_factory):
    if not all(shutil.which(cmd) for cmd in ("ffmpeg", "ffprobe", "node")):
        pytest.skip("requires local ffmpeg, ffprobe and node")
    base = tmp_path_factory.mktemp("cached")
    sound_or_picture(base / "voice.m4a", ["sine=frequency=550:sample_rate=48000:duration=1", "-c:a", "aac"])
    for name, shape in (("1080", "1920x1080"), ("4k", "3840x2160")):
        sound_or_picture(base / f"{name}.mp4", [f"color=c=navy:s={shape}:r=30:d=1", "-c:v", "libx264",
                                               "-preset", "ultrafast", "-threads", "2", "-pix_fmt", "yuv420p"])
    return base


def seed_slice(source, target, scale):
    """Stand in for a completed encode. A V3 fixture needs the same proof as a real slice."""
    tmp = target.with_name("_seed.mp4")
    shutil.copyfile(source, tmp)
    cache = SliceCache(target.parent, scale, 30, render_slices.frames)
    cache.publish(tmp, target, render_slices.frames(tmp, scale, 30))


@pytest.fixture
def home(tmp_path, seeds, monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("fixture should only join cached project slices")
    for engine in (render_slices, render_slices_x264):
        monkeypatch.setattr(engine, "worker_dir", unexpected)
    home = tmp_path / "work" / "test-long"
    project.run_state.init_run(tmp_path, home.name, template="charcoal", editor=project.config.resolve("long"))
    (home / "raw").mkdir()
    (home / "raw/edit.txt").write_text("[ 0.0] The first line.\n[ 0.6] Second.\n")
    (home / "full/assets").mkdir(parents=True)
    shutil.copyfile(seeds / "voice.m4a", home / "full/assets/voice.m4a")
    write_json(home / "full/faces.json", [{"t": 0, "place": "corner"}])
    tools = home / "full/tools"
    write_json(tools / "video.json", {"fps": 30, "end0": 1})
    write_json(tools / "segments.json", [[0, "All"]])
    write_json(tools / "slices.json", [{"id": "scene", "frame0": 0, "frames": 30, "key": "abc",
                                        "start": 0, "end": 1}])
    write_json(tools / "sections.json", {"sections": [{"start": 0, "title": "Opening"}]})
    (tools / "build.mjs").write_text("// Test fixture has a prebuilt timeline. No external programs.\n")
    for name in ("1080", "4k"):
        for prefix in ("", "nv-"):
            folder = home / "slices" / (prefix + name)
            folder.mkdir(parents=True)
            seed_slice(seeds / f"{name}.mp4", folder / "abc.mp4", 2 if name == "4k" else 1)
    return home


@pytest.mark.parametrize("gpu", [False, True])
def test_cached_join_leaves_other_resolution_clips_alone(home, seeds, gpu):
    """Switch from a 4K warm-up to a cached HD review, then change a clip."""
    tools = home / "full/tools"
    clip = {"id": "scene-v", "src": "screen", "start": 0, "end": 1,
            "file": "assets/clips/scene-v.mp4", "crop": [0, 0, 640, 360], "w": 320, "h": 180}
    write_json(tools / "clips.json", [clip])
    (tools / "make_clips.py").write_text("raise SystemExit('browser clip requested')\n")
    rows = evidence.read(tools / "slices.json")
    long.bind_cache(home, long.media(home), rows)
    store = home / "slices" / ("nv-1080" if gpu else "1080")
    cached = store / (rows[0]["key"] + ".mp4")
    seed_slice(seeds / "1080.mp4", cached, 1)
    prior = home / "full" / clip["file"]
    prior.parent.mkdir()
    shutil.copyfile(seeds / "4k.mp4", prior)
    result = render(home, opts("cached"), gpu)
    assert render_slices.frames(result, 1, 30) == 30
    assert evidence.sha(prior) == evidence.sha(seeds / "4k.mp4")

    # A different source recipe must still request the browser input before capture.
    write_json(tools / "clips.json", [{**clip, "start": 2, "end": 3}])
    with pytest.raises(SystemExit, match="browser clip requested"):
        render(home, opts("changed"), gpu)


def test_software_footage_needs_clips_only_for_forced_page_render(home, seeds, monkeypatch):
    tools = home / "full/tools"
    row, = evidence.read(tools / "slices.json")
    row["ff"] = {"src": "screen", "t0": 0, "h": 1080, "crop": [0, 0, 1920, 1080]}
    write_json(tools / "slices.json", [row])
    write_json(tools / "clips.json", [{"id": "scene-v", "src": "screen", "footage": "scene"}])
    (tools / "make_clips.py").write_text("import sys\nassert '--all' in sys.argv\nraise SystemExit('need all clips')\n")
    forced = opts("page")
    forced.no_ff = True
    with pytest.raises(SystemExit, match="need all clips"):
        render(home, forced)

    def encode(_home, _full, _row, _scale, _cfg, _holds, tmp, _log):
        shutil.copyfile(seeds / "1080.mp4", tmp)
        return 0

    monkeypatch.setattr(render_slices_x264, "ff_slice", encode)
    assert render_slices.frames(render(home, opts("footage")), 1, 30) == 30


def test_kept_reel_recomposites_without_touching_browser_clips(home, seeds, monkeypatch):
    tools = home / "full/tools"
    row, = evidence.read(tools / "slices.json")
    row["pg"] = {"pkey": "1234567890abcdef", "win": None, "place": "off", "moves": False}
    write_json(tools / "slices.json", [row])
    write_json(tools / "clips.json", [{"id": "scene-v", "src": "screen", "start": 0, "end": 1}])
    (tools / "make_clips.py").write_text("raise SystemExit('unexpected clip rebuild')\n")
    long.bind_cache(home, long.media(home), [row])
    cache = SliceCache(home / "slices/nv-1080", 1, 30, render_slices.frames)
    cache.reels.mkdir()
    reel = cache.reels / "1234123412341234.mp4"
    staged = cache.store / "_source.mp4"
    shutil.copyfile(seeds / "1080.mp4", staged)
    cache.publish(staged, reel, 30, pages={row["pg"]["pkey"]: [reel.name, 0, 30]})

    def encode(cmd, *_args, **_kwargs):
        assert str(reel) in cmd
        shutil.copyfile(reel, cmd[-1])
        return 0

    monkeypatch.setattr(render_slices, "run_watched", encode)
    args = opts("recomposite")
    args.no_gpu_decode = True
    assert render_slices.frames(render(home, args, gpu=True), 1, 30) == 30


def test_browser_worker_owns_its_assets_and_leaves_source_revisions_alone(tmp_path):
    from edit_files import media_revision

    full = tmp_path / "full"
    for rel in ("tools/build.mjs", "assets/face.mp4", "assets/stills/caption.png",
                "hyperframes.json", "package.json", "meta.json"):
        path = full / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"original")
    source = full / "assets/face.mp4"
    before = media_revision(source)
    with long.Render(tmp_path, opts("worker"), "nvenc") as job:
        one = render_slices.worker_dir(job, full, 1)
        two = render_slices_x264.worker_dir(job, full, 2)
        assert not (one / "assets/face.mp4").samefile(source)
        (one / "assets/face.mp4").write_bytes(b"worker")
        (one / "assets/stills/caption.png").write_bytes(b"changed")
        for root in (full, two):
            assert (root / "assets/face.mp4").read_bytes() == b"original"
            assert (root / "assets/stills/caption.png").read_bytes() == b"original"
    assert media_revision(source) == before
    assert not one.exists() and not two.exists()


def test_pilot_never_promotes_even_on_identical_bytes(home):
    render(home, opts("v1"))
    pilot = load(home, until=.5)
    assert status(home)["scope"] == "pilot"
    approval.start(home / "v2/editorial", pilot["file_sha256"])
    assert status(home)["phase"] == "long_build"
    with pytest.raises(ValueError, match="full review"):
        render(home, opts("final", "4k"))
    with pytest.raises(ValueError, match="full review"):
        long.approve_chat(home, pilot["file_sha256"], "fixture only")
    full = load(home)
    assert full["file_sha256"] != pilot["file_sha256"]
    assert full["lock_revision"] != pilot["lock_revision"]
    assert status(home)["approval"] != "approved"
    assert (home / f"beat/approvals/{pilot['file_sha256'][:16]}.json").is_file()
    assert load(home) == full
    with pytest.raises(ValueError, match="active"):
        render(home, opts("final", "4k"))
    assert approval.start(home / "v2/editorial", full["file_sha256"])["state"] == "approved"
    assert status(home, True)["phase"] == "long_final"


def test_cached_warmup_and_final_on_both_join_routes(home):
    render(home, opts("v1"), gpu=True)
    pic = load(home)
    render(home, opts("4k-v1", "4k"), gpu=True)
    render(home, opts("final", "4k", dry=True))
    assert not receipt(home, pic).exists()
    assert status(home)["delivery"]["status"] == "none"
    with pytest.raises(ValueError, match="active"):
        render(home, opts("final", "4k"), gpu=True)
    approval.start(home / "v2/editorial", pic["file_sha256"])
    first = render(home, opts("final", "4k"))
    old = evidence.read(receipt(home, pic))
    assert old["stage"] == "done" and old["file"] == "out/test-long-final.mp4"
    assert old["output"]["sha256"] == evidence.sha(first)
    assert old["output"]["frames"] == 30
    assert old["slices"][0]["sha256"] == evidence.sha(home / "slices/4k/abc.mp4")
    assert abs(old["loudness"]["lufs"] + 14) < .5
    assert old["loudness"]["audio_clock"]["end_samples"] == 48000
    assert old["loudness"]["dbtp"] <= old["loudness"]["target_dbtp"]
    assert old["loudness"]["limiter_dbtp"] < old["loudness"]["target_dbtp"]
    assert status(home, True)["delivery"]["status"] == "verified"
    with pytest.raises(FileExistsError, match="final_r2"):
        render(home, opts("final", "4k"))
    assert evidence.read(receipt(home, pic)) == old
    second = render(home, opts("final_r2", "4k"), gpu=True)
    assert first.exists() and second.exists() and old["output"]["sha256"] == evidence.sha(first)
    assert status(home, True)["delivery"]["file"] == str(second)
    assert [evidence.read(p) for p in receipt(home, pic).parent.glob("archive/*.json")] == [old]
    second.write_bytes(b"broken")
    assert status(home, True)["delivery"]["status"] == "changed"


def test_sources_changed_at_load_approval_and_join(home, monkeypatch):
    render(home, opts("v1"))
    chapter = home / "full/tools/chapter.mjs"
    chapter.write_text("changed")
    with pytest.raises(ValueError, match="Chapter"):
        load(home)
    chapter.unlink()
    pic = load(home)
    with pytest.raises(ValueError, match="actual"):
        long.approve_chat(home, pic["file_sha256"], "  ")
    with pytest.raises(ValueError, match="SHA-256"):
        long.approve_chat(home, "bad", "fixture only")
    assert status(home)["approval"] == "none"
    long.approve_chat(home, pic["file_sha256"], "Test fixture approval only")
    assert status(home)["approval"] == "approved"
    chapter.write_text("changed")
    assert status(home)["picture_state"] == "changed"
    with pytest.raises(ValueError, match="Chapter"):
        render(home, opts("final", "4k"))
    chapter.unlink()
    publish = long.Render.publish
    def changed(*args, **kwargs):
        chapter.write_text("changed during join")
        return publish(*args, **kwargs)
    monkeypatch.setattr(long.Render, "publish", changed)
    with pytest.raises(ValueError, match="Chapter"):
        render(home, opts("final", "4k"))
    assert not (home / "out/test-long-final.mp4").exists()
    assert evidence.read(receipt(home, pic))["stage"] == "error"


def test_cut_assets_and_clip_cache(home):
    still = home / "full/assets/art.svg"
    still.write_text("old")
    slices = evidence.read(home / "full/tools/slices.json")
    long.bind_cache(home, long.media(home), slices)
    seed_slice(home / "slices/1080/abc.mp4", home / f"slices/1080/{slices[0]['key']}.mp4", 1)
    render(home, opts("v1"))
    load(home)
    (home / "full/assets/clips").mkdir()
    (home / "full/assets/clips/cut.mp4").write_bytes(b"regenerated")
    assert status(home, True)["picture_state"] == "verified"
    t = still.stat()
    still.write_text("new")
    os.utime(still, ns=(t.st_atime_ns, t.st_mtime_ns))
    assert status(home)["picture_state"] == "changed"
    assert status(home, True)["picture_state"] == "changed"
    (home / "raw/edit.txt").write_text("changed")
    assert status(home)["picture_state"] == "changed"


@pytest.mark.parametrize("how", ["linked", "always linked", "written", "written, time put back"])
def test_only_a_second_name_may_appear_while_media_is_checked(home, monkeypatch, how):
    asset = home / "full/assets/media/film.mp4"
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_bytes(b"film" * 100000)
    saved, real, reads = asset.stat(), long.output_record, []
    monkeypatch.setattr(long.time, "sleep", lambda s: None)

    def busy(path):
        record = real(path)
        if path == asset:
            reads.append(record["sha256"])
            if how == "always linked" or len(reads) == 1:
                if "linked" in how:
                    os.link(asset, home / f"copy-{len(reads)}.mp4")
                else:
                    asset.write_bytes(b"FILM" * 100000)
                    if "back" in how:
                        os.utime(asset, ns=(saved.st_atime_ns, saved.st_mtime_ns))
        return record
    monkeypatch.setattr(long, "output_record", busy)
    if how in ("always linked", "written"):
        with pytest.raises(ValueError, match="changed while checking"):
            long.media(home)
        assert len(reads) == (5 if "linked" in how else 1)
    else:
        found = long.media(home)["full/assets/media/film.mp4"]
        assert len(reads) == 2 and found["sha256"] == evidence.sha(asset)          # what is in the file now
        assert (reads[0] == reads[1]) == (how == "linked")


def test_declared_partial_and_wrong_output(home):
    render(home, opts("preview", partial=True))
    load(home, "preview")
    assert status(home)["scope"] == "pilot"
    with pytest.raises(ValueError, match="whole cut"):
        render(home, opts("final", "4k", partial=True))
    with pytest.raises(ValueError, match="whole cut"):
        render(home, opts("final"))
    with pytest.raises(ValueError, match="revision"):
        render(home, opts("final_copy", "4k"))
    with pytest.raises(ValueError, match="revision"):
        render(home, opts("../../oops"))
    wrong = home / "slices/1080/abc.mp4"
    shutil.copyfile(home / "slices/4k/abc.mp4", wrong)
    assert render_slices.frames(wrong, 1) == -1
    with long.Render(home, opts("bad"), "x264") as job:
        job.prepare(evidence.read(home / "full/tools/slices.json"), 30)
        for mismatch in ({"width": 18}, {"frames": 25}, {"fps": 60}):
            with pytest.raises(ValueError, match="size"):
                job.publish(wrong, None, job.record | mismatch, [], {})
    assert not (home / "out/test-long-bad.mp4").exists()


def test_legacy_source_and_shape_never_infer_consent(home):
    write_json(home / long.MARKER, {"schema": 1, "final": "render_slices.py --rev final --res 4k"})
    with pytest.raises(ValueError, match="full review"):
        render(home, opts("final", "4k"))
    with pytest.raises(ValueError, match="discontinuous"):
        long.slice_frames([{"id": "test", "frame0": 1, "frames": 3, "key": "abc"}])
    with pytest.raises(ValueError, match="discontinuous"):
        long.slice_frames([{"id": "test", "frames": 3, "key": "../../escape"}])


def test_artwork_invalidates_visual_cache_and_preserves_legacy(home):
    def keys():
        s = [{"key": "page", "id": "scene", "pg": {"pkey": "background"}},
             {"key": "shot", "id": "shot", "ff": {"src": "cam"}}]
        long.bind_cache(home, long.media(home), s)
        return s[0]["key"], s[0]["pg"]["pkey"], s[1]["key"]
    art = home / "full/assets/art.svg"
    art.write_text("<svg/>")
    original = keys()
    (home / "full/assets/words.json").write_text("[]")
    assert keys() == original
    art.write_text("<svg></svg>")
    replaced = keys()
    assert original[:2] != replaced[:2] and original[2] == replaced[2]
    (home / "run.json").unlink()
    assert keys() == ("page", "background", "shot")


def test_generated_clip_recipe_tracks_replaced_source(home):
    full = home / "full"
    write_json(full / "tools/clips.json", [{"id": "scene-v", "src": "screen", "crop": [0, 0, 64, 64],
                                           "start": 0, "end": .5, "w": 64, "h": 64,
                                           "file": "assets/clips/scene-v.mp4"}])
    def clip():
        with long.Render(home, opts("cache"), "x264") as job:
            job.prepare(evidence.read(full / "tools/slices.json"), 30)
            proc = subprocess.run([sys.executable, "-B", str(KIT / "tools/make_clips.py")], cwd=full,
                                  check=True, env=job.clip_env(1), text=True, capture_output=True)
            return proc.stdout.splitlines()[0]
    source = home / "raw/cut.mp4"
    shutil.copyfile(home / "slices/1080/abc.mp4", source)
    assert clip().startswith("made")
    assert clip().startswith("ok")
    shutil.copyfile(home / "slices/4k/abc.mp4", source)
    assert clip().startswith("made")
    assert evidence.read(full / "assets/clips/scene-v.json")["raw_sha256"] == evidence.sha(source)


def test_obs_cut_guard_and_approval_revocation(home):
    render(home, opts("v1"))
    pic = load(home)
    session = home / "raw/session.json"
    write_json(session, {"test": True})
    with pytest.raises(ValueError, match="cut"):
        long.approve_chat(home, pic["file_sha256"], "fixture only")
    session.unlink()
    approval.start(home / "v2/editorial", pic["file_sha256"])
    with pytest.raises(ValueError, match="active"):
        with long.Render(home, opts("final", "4k"), "nvenc") as job:
            (home / "beat/approvals/active.json").unlink()
            job.prepare(evidence.read(home / "full/tools/slices.json"), 30)
    assert status(home)["delivery"]["status"] == "failed"


def test_bad_load_cannot_replace_current(home):
    render(home, opts("v1"))
    pic = load(home)
    marker = evidence.read(home / long.MARKER)
    (home / "out/test-long-v1-render.json").unlink()
    with pytest.raises(ValueError, match="receipt"):
        load(home)
    assert evidence.read(home / long.MARKER) == marker and evidence.latest(home) == pic
    write_json(home / "v2/editorial/ownership.json", {"kind": "kit"})
    with pytest.raises(ValueError, match="another editor"):
        load(home)
    assert evidence.latest(home) == pic


def test_live_and_interrupted_receipts(home):
    render(home, opts("v1"))
    pic = load(home)
    approval.start(home / "v2/editorial", pic["file_sha256"])
    path = receipt(home, pic)
    live = {"stage": "rendering", "pid": os.getpid()}
    write_json(path, live)
    with pytest.raises(ValueError, match="still rendering"):
        render(home, opts("final", "4k"))
    assert status(home)["delivery"]["status"] == "running"
    assert evidence.read(path) == live
    write_json(path, live | {"pid": -1})
    assert status(home)["delivery"]["status"] == "interrupted"
    with pytest.raises(RuntimeError, match="stopped"):
        with long.Render(home, opts("final", "4k"), "x264"):
            raise RuntimeError("stopped in fixture")
    assert status(home)["delivery"]["status"] == "failed"
    assert [evidence.read(p)["pid"] for p in path.parent.glob("archive/*.json")] == [-1]


def test_worker_is_private_and_never_clears_w1(home):
    original = home / "w1"
    original.mkdir()
    (original / "keep.txt").write_text("existing work")
    with long.Render(home, opts("draft"), "x264") as job:
        first = job.worker(1)
        second = job.worker(1)
        assert first != second and first.parent == home
        assert first.exists() and second.exists()
    assert not first.exists() and not second.exists()
    assert (original / "keep.txt").read_text() == "existing work"


def test_guard_if_a_file_arrives_during_publication(home, monkeypatch):
    publish = long.Render.publish

    def collision(self, *args, **kwargs):
        self.chapters.write_text("existing chapter list")
        return publish(self, *args, **kwargs)

    monkeypatch.setattr(long.Render, "publish", collision)
    with pytest.raises(FileExistsError):
        render(home, opts("v1"))
    assert not (home / "out/test-long-v1.mp4").exists()
    assert (home / "out/test-long-v1-chapters.txt").read_text() == "existing chapter list"


def test_segment_map_uses_the_selected_cut_clock(home):
    tools = home / "full/tools"
    write_json(tools / "retime.json", [[.5, .6]])
    write_json(tools / "segments.json", [[0, "Start"], [.6, "End"]])
    marker = {"scope": "full", "fps": 30, "frames": 30}
    with pytest.raises(ValueError, match="no-retime"):
        to_player.beat_map(home, marker)
    lock, plan = to_player.beat_map(home, marker, no_retime=True)
    assert [(b["start_frame"], b["end_frame"]) for b in lock["beats"]] == [(0, 16), (16, 30)]
    assert plan["beats"][-1]["say"] == "END  |  Second."


def test_pilot_partial_packets_preserve_narration(tmp_path, seeds):
    """The 30 fps clock cycles through all AAC packet endings every 16 frames."""
    import finish
    voice = seeds / "voice.m4a"
    packets = ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=data_hash",
               "-show_data_hash", "sha256", "-of", "csv=p=0"]
    def hashes(f):
        return [line.strip(b",") for line in subprocess.check_output([*packets, str(f)]).splitlines()
                if b"SHA256:" in line]

    reference = hashes(voice)
    for count in range(13, 29):
        excerpt = tmp_path / f"{count}.m4a"
        args, levels = render_slices.voice_options(voice, count, 30, final=False, precise=True)
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", voice, *args, excerpt], check=True)
        timing = finish.picture_clock(excerpt, count, 30)
        assert not levels and timing["end_samples"] == 1600 * count
        actual = hashes(excerpt)
        assert actual and actual == reference[:len(actual)]
    with pytest.raises(ValueError, match="sample 0"):
        finish.picture_clock(excerpt, count + 1, 30)


def test_long_master_peak_limiting_keeps_picture_clock(tmp_path, seeds):
    import finish
    voice = tmp_path / "voice.wav"
    dst = tmp_path / "master.m4a"
    signal = r"(0.055+0.75*exp(-pow((t-1.5)/0.005\,2)))*sin(2*PI*497*t)"
    sound_or_picture(voice, [f"aevalsrc={signal}:s=48000:d=7.533333", "-ac", "2", "-c:a", "pcm_f32le"])
    args, levels = render_slices.voice_options(voice, 226, 30, final=True, precise=True)
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", voice, *args, dst], check=True)
    assert finish.picture_clock(dst, 226, 30)["end_samples"] == 361600
    assert levels["target_lufs"] == -14 and levels["target_dbtp"] == -1


def test_join_does_not_pad_short_speech_to_get_a_passing_receipt(home):
    short = home / "full/assets/short.m4a"
    sound_or_picture(short, ["sine=frequency=550:sample_rate=48000:duration=0.93", "-c:a", "aac"])
    short.replace(home / "full/assets/voice.m4a")
    with pytest.raises(ValueError, match="sample 0"):
        render(home, opts("v1"))
    assert not list((home / "out").glob("test-long-v1*"))


def test_post_codec_overshoot_must_not_create_a_delivery(home, monkeypatch):
    render(home, opts("v1"))
    pic = load(home)
    approval.start(home / "v2/editorial", pic["file_sha256"])
    original = render_slices.measure

    def too_hot(path, decode=False):
        result = original(path, decode)
        if decode:
            result["input_tp"] = "-0.60"
        return result

    monkeypatch.setattr(render_slices, "measure", too_hot)
    with pytest.raises(ValueError, match="true peak limit"):
        render(home, opts("final", "4k"))
    assert not list((home / "out").glob("test-long-final*"))
    assert evidence.read(receipt(home, pic))["stage"] == "error"


@pytest.mark.parametrize("name", ["prompt-audit-report.md", "pull.json", "captures/labels.txt"])
def test_direct_document_source_change_invalidates_a_checked_review(home, name):
    docs = home / "docs"
    doc = docs / name
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_bytes(b'{"headline":"one"}')
    render(home, opts("v1"))
    pic = load(home)
    approval.start(home / "v2/editorial", pic["file_sha256"])
    marker = evidence.read(home / long.MARKER)
    assert not long.source_issue(home, marker, verify=True)
    # A regular project note and review thumbnail aren't chapter inputs.
    (home / "RUN.md").write_text("new feedback")
    (docs / "review.jpg").write_bytes(b"thumbnail")
    assert not long.source_issue(home, marker, verify=True)
    st = doc.stat()
    doc.write_bytes(b'{"headline":"two"}')
    os.utime(doc, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert long.source_issue(home, marker)
    assert long.source_issue(home, marker, verify=True)
    assert status(home, True)["phase"] != "long_final"
    with pytest.raises(ValueError, match="Chapter"):
        render(home, opts("final", "4k"))
    assert not (home / "out/test-long-final.mp4").exists()
    doc.write_bytes(b'{"headline":"one"}')
    assert not long.source_issue(home, marker, verify=True)
    doc.unlink()
    assert long.source_issue(home, marker, verify=True)


@pytest.mark.parametrize("name", ["docs/report.md", "full/tools/sections/part.mjs", "full/assets/words.json"])
def test_chapter_inputs_change_during_build_cannot_be_stamped_as_current(home, name):
    doc = home / name
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text("before")
    with long.Render(home, opts("draft"), "nvenc") as job:
        doc.write_text("after")
        with pytest.raises(ValueError, match="during chapter build"):
            job.prepare(evidence.read(home / "full/tools/slices.json"), 30)
    assert not (home / "out/test-long-draft-render.json").exists()


def test_clip_corruption_and_bad_replacement_cannot_destroy_previous_copy(home):
    full = home / "full"
    source = home / "raw/cut.mp4"
    shutil.copyfile(home / "slices/1080/abc.mp4", source)
    path = full / "assets/clips/scene-v.mp4"
    clip = {"id": "scene-v", "src": "screen", "crop": [0, 0, 64, 64], "start": 0, "end": .5,
            "w": 64, "h": 64, "file": "assets/clips/scene-v.mp4"}

    def build(*rows, should_fail=False):
        write_json(full / "tools/clips.json", list(rows))
        proc = subprocess.run([sys.executable, "-B", str(KIT / "tools/make_clips.py"), "--all"], cwd=full,
                              text=True, capture_output=True)
        assert bool(proc.returncode) == should_fail, (proc.stdout, proc.stderr)
        return proc.stdout

    assert "made" in build(clip)
    first, stamp = path.read_bytes(), path.stat()
    assert "ok" in build(clip)
    path.write_bytes(b"x" * len(first))
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert "made" in build(clip)
    assert first == path.read_bytes()
    # A successful encoder can run out of source frames early.
    for failure in [dict(clip, end=2), dict(clip, crop=[0, 0, 9000, 8000])]:
        build(failure, should_fail=True)
        assert first == path.read_bytes()
        assert "ok" in build(clip)
    assert build(clip, clip).count("made") == 0
    build(clip, dict(clip, end=.8), should_fail=True)
    path.with_suffix(".json").write_text("{broken")
    assert "made" in build(clip)
    assert first == path.read_bytes()
    build(dict(clip, file="../raw/cut.mp4"), should_fail=True)
    assert evidence.sha(source) == evidence.sha(home / "slices/1080/abc.mp4")


def test_unbound_clip_rebuilds_after_new_footage_even_if_the_recipe_is_unchanged(home):
    full = home / "full"
    source = home / "raw/cut.mp4"
    shutil.copyfile(home / "slices/1080/abc.mp4", source)
    write_json(full / "tools/clips.json", [{"id": "scene-v", "src": "screen", "crop": [0, 0, 64, 64],
                                           "start": 0, "end": .5, "w": 64, "h": 64,
                                           "file": "assets/clips/scene-v.mp4"}])

    def run():
        return subprocess.run([sys.executable, "-B", str(KIT / "tools/make_clips.py")], cwd=full,
                              text=True, capture_output=True, check=True).stdout

    assert "made" in run()
    assert "ok" in run()
    shutil.copyfile(home / "slices/4k/abc.mp4", source)
    assert "made" in run()
