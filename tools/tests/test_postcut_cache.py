"""V3 artwork and clip identity tests. All files are disposable."""
from argparse import Namespace
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path.insert(0, str(ROOT / "tools"))
from edit_files import media_revision, write_json
from edit_evidence import read, sha
from long_art import GSAP
from long_cache import SliceCache
import long_clips
import long_evidence as long

ROW = {"id": "intro", "key": "recipe", "pg": {"pkey": "page", "win": {"x": 1}}, "frames": 30, "frame0": 0}
PAGE = """<template><style>.bg { background: url("assets/stills/one.png") }</style>
<img src="assets/stills/a%20b.png" /><video src="assets/media/open.mp4"></video>
<script>
  const tl = gsap.timeline({ paused: true });
  tl.fromTo("#reveal", { opacity: 0 }, { opacity: 1, duration: 0.14, ease: "none" }, 0.2);
  window.__timelines = window.__timelines || {};
  window.__timelines["intro"] = tl;
</script></template>"""


@pytest.fixture
def picture(tmp_path):
    home = tmp_path / "work/movie"
    write_json(home / "run.json", {"editor": {"version": 3, "format": "long"}})
    full = home / "full"
    (full / "tools").mkdir(parents=True)
    for name in ("build.mjs", "kit.mjs"):
        shutil.copyfile(KIT / "tools" / name, full / "tools" / name)
    (full / "compositions").mkdir()
    (full / "compositions/intro.html").write_text(PAGE, encoding="utf8")
    assets = {"vendor/gsap.min.js": GSAP, "stills/one.png": "a", "media/open.mp4": "b",
              "stills/a b.png": "c", "fonts/body.woff2": "font", "face.mp4": "cam"}
    return home, {"full/assets/" + p: {"sha256": value} for p, value in assets.items()}


def keys(home, records, previous=None):
    rows = [deepcopy(ROW)]
    job = long.Render(home, Namespace(rev="example", partial=False, dry=True, res=""), "nvenc")
    job.legacy_keys = {}
    long.bind_cache(home, records, rows, previous=previous, legacy=job.legacy_keys)
    return rows[0], job


def test_unrelated_late_art_only_changes_whole_review(picture):
    home, records = picture
    first, _ = keys(home, records)
    complete = records | {"full/assets/stills/later.png": {"sha256": "before"},
                          "full/assets/media/later.mp4": {"sha256": "other"}}
    assert long.media_hash(complete) != long.media_hash(records)
    assert keys(home, complete)[0] == first
    complete["full/assets/stills/later.png"]["sha256"] = "after"
    assert keys(home, complete)[0] == first
    for name in ("stills/one.png", "stills/a b.png", "media/open.mp4", "fonts/body.woff2", "vendor/gsap.min.js"):
        changed, _ = keys(home, complete | {"full/assets/" + name: {"sha256": "different"}})
        assert changed["key"] != first["key"] and changed["pg"]["pkey"] != first["pg"]["pkey"]
    camera, _ = keys(home, complete | {"full/assets/face.mp4": {"sha256": "new"}})
    assert camera["key"] != first["key"] and camera["pg"]["pkey"] == first["pg"]["pkey"]


@pytest.mark.parametrize("extra", [
    '<script>document.querySelector("img").src = computeURL()</script>',
    '<div style="background:image-set(var(--image) 2x)"></div>',
    '<style>@import "external.css"</style>',
    '<div onclick="load()"></div>', '<img srcset="first.png 1x, other.png 2x">',
    '<img src="assets/stills/missing.png">', '<object data="file.svg"></object>',
    '<div data-composition-src="side.html"></div>', '<style>div{background:u\\72l(asset)}</style>',
    '<img src="https://example.invalid/picture.png">', '<svg><use href="other.svg"/></svg>',
    '<script>tl.to("#demo", {attr: {src: choice}}, 0);</script>',
])
def test_ambiguous_pages_keep_global_key(picture, extra):
    home, records = picture
    (home / "full/compositions/intro.html").write_text(PAGE + extra, encoding="utf8")
    first, job = keys(home, records)
    assert not job.legacy_keys
    changed, _ = keys(home, records | {"full/assets/stills/extra.png": {"sha256": "a"}})
    assert changed["key"] != first["key"] and changed["pg"]["pkey"] != first["pg"]["pkey"]


def test_custom_stage_missing_page_and_dynamic_timeline_keep_global_key(picture):
    home, records = picture
    page = home / "full/compositions/intro.html"
    page.unlink()
    assert not keys(home, records)[1].legacy_keys
    page.write_text(PAGE.replace("opacity: 0", "opacity: pick()"), encoding="utf8")
    assert not keys(home, records)[1].legacy_keys
    page.write_text(PAGE, encoding="utf8")
    (home / "full/tools/build.mjs").write_text("// custom host", encoding="utf8")
    assert not keys(home, records)[1].legacy_keys


def test_previous_pilot_still_needs_the_normal_byte_proof(picture):
    home, original = picture
    first, job = keys(home, original)
    old_key, old_page = job.legacy_keys[first["key"]][0]
    store = home / "slices/nv-1080"
    (store / "reels").mkdir(parents=True)
    cache = SliceCache(store, 1, 30, None)
    stage = store / "_new.mp4"
    stage.write_bytes(b"known pilot")
    path = store / (old_key + ".mp4")
    cache.publish(stage, path, 30)
    stage.write_bytes(b"known reel")
    reel = cache.reels / "1234567890abcdef.mp4"
    cache.publish(stage, reel, 60, pages={old_page: [reel.name, 12, 30]})
    cache.page_index()
    current = original | {"full/assets/stills/new.png": {"sha256": "new"}}
    prior = long.media_hashes(original)
    fresh, job = keys(home, current, prior)
    assert job.reuse(cache, fresh) and fresh["mp4"] == path and fresh["key"] == old_key
    # After full review replaces the player marker, recover only a matching pilot list.
    next_row, later = keys(home, current, long.media_hashes(current))
    assert not later.reuse(cache, next_row)
    marker = home / "out/example-pilot-render.json"
    write_json(marker, {"schema": 3, "scope": "full", "media": original})
    (marker.parent / "broken-render.json").write_text("{")
    next_row, later = keys(home, current, long.media_hashes(current))
    assert not later.reuse(cache, next_row)
    write_json(marker, {"schema": 3, "scope": "pilot", "media": original})
    next_row, later = keys(home, current, long.media_hashes(current))
    assert later.reuse(cache, next_row) and next_row["mp4"] == path
    changed = current | {"full/assets/stills/one.png": {"sha256": "modified"}}
    row, job = keys(home, changed, prior)
    assert not job.reuse(cache, row) and job.cached_page(cache, row) is None
    row, job = keys(home, current | {"full/assets/face.mp4": {"sha256": "new"}}, prior)
    assert not job.reuse(cache, row) and job.cached_page(cache, row) == (reel, 12)
    path.write_bytes(b"wrong pilot")
    row, job = keys(home, current, prior)
    assert not job.reuse(cache, row)
    assert not job.reuse(SliceCache(store, 2, 30, None), row)


def test_clip_builder_respects_local_changes(tmp_path, monkeypatch):
    local = tmp_path / "tools/make_clips.py"
    local.parent.mkdir()
    local.write_bytes(b"old\n")
    monkeypatch.setattr(long_clips, "PREVIOUS", sha(local))
    local.write_bytes(b"old\r\n")
    assert long_clips.builder(tmp_path) == KIT / "tools/make_clips.py"
    local.write_bytes(b"custom recipe\n")
    assert long_clips.builder(tmp_path) == local


def test_source_receipt_needs_matching_local_revision(tmp_path):
    home = tmp_path / "project"
    src = home / "raw/cut.mp4"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"original")
    sig = sha(src)
    rev = media_revision(src)
    record = {"stamp": rev[:2], "sha256": sig, "revision": rev[2]}
    write_json(home / "raw/rendered.json", {"outputs": {src.name: record}})
    assert long_clips.known_hash(src, rev) == sig
    src.write_bytes(b"modified")
    os.utime(src, ns=(rev[1], rev[1]))
    assert long_clips.known_hash(src, media_revision(src)) is None
    size, mtime, change = media_revision(src)
    write_json(home / "v2/editorial/longform.json", {"media": {"raw/cut.mp4": {
        "size": size, "mtime_ns": mtime, "revision": change, "sha256": sha(src)}}})
    assert long_clips.known_hash(src, media_revision(src)) == sha(src) != sig


def test_a_raw_file_is_read_whole_only_once(tmp_path):
    src = tmp_path / "raw/cut.mp4"
    src.parent.mkdir()
    src.write_bytes(b"original")
    rev = media_revision(src)
    assert long_clips.known_hash(src, rev) is None
    long_clips.remember_hash(src, rev, sha(src))
    long_clips.remember_hash(src.with_name("cam_cut.mp4"), [1, 2, "x"], "0" * 64)
    assert long_clips.known_hash(src, rev) == sha(src)
    src.write_bytes(b"modified")
    os.utime(src, ns=(rev[1], rev[1]))
    assert long_clips.known_hash(src, media_revision(src)) is None
    (tmp_path / "checks/.raw-hashes.json").write_text("[broken")
    assert long_clips.known_hash(src, rev) is None


def test_projects_with_a_builder_shipped_before_use_todays(tmp_path, monkeypatch):
    local = tmp_path / "tools/make_clips.py"
    local.parent.mkdir()
    before = b"# a builder shipped earlier\n"
    local.write_bytes(before)
    assert long_clips.builder(tmp_path) == local                       # unknown: the project's own tool stays
    assert sha256(before).hexdigest() not in long_clips.PREVIOUS and len(long_clips.PREVIOUS) >= 2
    monkeypatch.setattr(long_clips, "PREVIOUS", {*long_clips.PREVIOUS, sha256(before).hexdigest()})
    assert long_clips.builder(tmp_path) == KIT / "tools/make_clips.py"
    local.write_bytes(before.replace(b"\n", b"\r\n"))                   # line endings do not make it another tool
    assert long_clips.builder(tmp_path) == KIT / "tools/make_clips.py"


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="requires local FFmpeg")
def test_real_clip_copy_reuse_and_refusals(tmp_path):
    full = tmp_path / "full"
    full.mkdir()
    src = tmp_path / "raw/cut.mp4"
    src.parent.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                    "testsrc2=size=96x80:rate=30:duration=2", "-c:v", "libx264", str(src)], check=True)
    builder = KIT / "tools/make_clips.py"
    spec = {"src": "screen", "crop": [0, 2, 80, 72], "w": 64, "h": 48, "id": "intro-a",
            "start": .3, "end": .8, "file": "assets/clips/intro-a.mp4"}
    local = full / spec["file"]
    side = local.with_suffix(".json")
    chapter = tmp_path / "full-A/writer-clips" / local.name
    proof = chapter.with_suffix(".json")
    recipe = full / "tools/clips.json"
    write_json(recipe, [spec])
    revision = media_revision(src)
    expected = {"CLAUDE_EDIT_RAW_HASHES": json.dumps({"screen": sha(src)}),
                "CLAUDE_EDIT_RAW_REVISIONS": json.dumps({"screen": revision})}

    def make(result, *flags, scale=1, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_EDIT_RAW_")}
        env.update(CLIP_SCALE=str(scale), **extra)
        run = subprocess.run([sys.executable, "-B", str(builder), *flags], cwd=full, env=env,
                             capture_output=True, text=True)
        assert (run.returncode == 0) == (result != "refused"), run.stdout + run.stderr
        if result == "refused":
            return run.stderr
        assert run.stdout.split()[0] == result, run.stdout
        record = read(side)
        assert record["clip_sha256"] == sha(local) and record["raw_sha256"] == sha(src)
        return record

    original = make("made")
    assert original["frames"] == 15
    assert make("ok", **expected) == original
    chapter.parent.mkdir(parents=True)
    write_json(chapter.parent.parent / ".writer.json", {"chapter": "A"})
    local.rename(chapter)
    side.rename(proof)
    assert make("copied", "--all", "--preview-files", spec["file"]) == original
    assert not local.samefile(chapter)
    # A previous writer receipt referred to the exact local raw file by revision.
    older = dict(original, raw_revision=revision)
    del older["raw_sha256"]
    write_json(proof, older)
    local.unlink()
    assert make("copied", **expected) == original
    write_json(proof, dict(older, raw_revision=[1, 2, "wrong"]))
    local.unlink()
    assert make("made") == original
    write_json(proof, original)
    for edit in (dict(crop=[2, 2, 80, 72]), dict(w=60), dict(start=.4, end=.9), dict(end=.9)):
        write_json(recipe, [{**spec, **edit}])
        assert make("made") != original
    write_json(recipe, [spec])
    write_json(full / "tools/holds.json", [[.1, .1]])
    assert make("made")["start"] == .2
    write_json(full / "tools/holds.json", [])
    assert make("made", scale=2)["k"] == 2
    assert make("copied") == original
    # Neither matching metadata nor an identical file length proves the bytes.
    for path in (chapter, local):
        path.write_bytes(b"x" * path.stat().st_size)
    assert make("made") == original
    assert read(proof) == original and sha(chapter) != original["clip_sha256"]
    assert "cut changed" in make("refused", CLAUDE_EDIT_RAW_HASHES=json.dumps({"screen": "0" * 64}))
    assert "missing from the current build" in make("refused", "--preview-files", "assets/clips/missing.mp4")
    assert not list(local.parent.glob(".cut-*"))
