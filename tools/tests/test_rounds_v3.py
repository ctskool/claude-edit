"""Review recovery on real file layouts. No renderer, server or approval."""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.tests import test_beat_review as base

review, store = base.review, base.store
rf = review.round_files


@pytest.fixture
def p(tmp_path, monkeypatch):
    project = base.Project(tmp_path)
    monkeypatch.setattr(base, "video", lambda path, **kw: path.write_bytes(f"video {project.pictures}".encode()))
    project.h = project.picture()
    review.close_round(project.project)
    project.folder = project.root / "rounds"
    project.first = project.folder / "0000.json"
    project.row = store.read_json(project.first)
    project.html = project.project / "index.html"
    return project


def second(p):
    p.build("v2")
    p.h2 = p.picture()
    p.extra = p.project / "new.js"
    p.extra.write_text("x = 2")
    review.close_round(p.project)


def test_back_preserves_newer_sources_and_original_approval_is_not_reissued(p):
    second(p)
    review.go_back(p.project, 0)
    assert not p.extra.exists()
    assert p.html.read_text() == "v1" and review.picture(p.project)["file_sha256"] == p.h
    left = store.read_json(next(p.folder.glob("left-*.json")))
    assert left["head"] == 1 and rf.digest(left["manifest"]) == left["manifest_digest"]
    assert (p.folder / "blobs" / left["manifest"]["new.js"]).read_text() == "x = 2"
    assert not (p.root / "approvals/active.json").exists()
    review.go_back(p.project, 1)
    assert p.extra.read_text() == "x = 2" and p.html.read_text() == "v2"


@pytest.mark.parametrize("which", ["marker", "bytes", "damaged_video", "lock", "name", "manifest", "foreign", "legacy"])
def test_wrong_identity_or_lost_blob_never_replaces_current(p, which):
    r = p.row
    second(p)
    if which == "marker":
        r["manifest"]["ownership.json"] = rf.sha(p.project / "ownership.json")
        r["manifest_digest"] = rf.digest(r["manifest"])
    if which == "bytes":
        (p.folder / "blobs" / r["manifest"]["index.html"]).write_bytes(b"corrupt")
    if which == "damaged_video":
        Path(r["entry"]["file"]).write_bytes(b"corrupt")
    if which == "lock":
        r["entry"]["lock_revision"] = "elsewhere"
    if which == "name":
        r["n"] = 42
    if which == "manifest":
        r["manifest"].pop("index.html")
    if which == "foreign":
        r["style"] = "sky"
    if which == "legacy":
        r.pop("style")
        (p.project.parent / "sky").mkdir()
    store.write_json(p.first, r)
    before = (p.root / "current.json").read_bytes()
    with pytest.raises(ValueError):
        review.go_back(p.project, 0)
    assert before == (p.root / "current.json").read_bytes()
    assert p.html.read_text() == "v2" and p.extra.read_text() == "x = 2"


@pytest.mark.parametrize("rel", ["..", "../run.json", "./x", "home/head.json", "c:/temp", "x//y", "a\\b",
                                 ".git/config", "a/.", "d/n. ", "/named", "a:stream", "home/../run.json"])
def test_no_traversal_or_ambiguous_names(tmp_path, rel):
    with pytest.raises(ValueError):
        rf.destination(tmp_path, rel, review.HOME)


def test_link_rejected_without_touching_target(p, tmp_path):
    outside = tmp_path / "original"
    outside.write_text("unchanged")
    link = p.project / "linked"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("OS does not grant creation of symlinks")
    with pytest.raises(ValueError):
        rf.destination(p.project, "linked", review.HOME)
    assert outside.read_text() == "unchanged"


def test_pointer_failure_rolls_back_deleted_and_overwritten_files(p, monkeypatch):
    second(p)
    before = (p.root / "current.json").read_bytes()
    monkeypatch.setattr(review, "set_head", lambda *_: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        review.go_back(p.project, 0)
    assert p.html.read_text() == "v2" and p.extra.read_text() == "x = 2"
    assert (p.root / "current.json").read_bytes() == before
    assert review.head_of(p.root)["n"] == 1
    assert not list(p.folder.glob("restore-*"))
    assert not (p.root / "run.lock").exists()


@pytest.mark.parametrize(("file", "body"), [("0000.json", "{"), ("head.json", "{"),
                                            ("head.json", '{"n":null}'), ("head.json", '{"n":true}'),
                                            ("head.json", '{"n":5}'), ("0000.json", "[]")])
def test_damaged_history_is_not_overwritten_on_resume(p, file, body):
    path = p.folder / file
    path.write_text(body)
    with pytest.raises(ValueError):
        review.close_round(p.project)
    with pytest.raises(ValueError):
        review.freeze(p.project)
    assert path.read_text() == body


def test_same_encoded_bytes_prefer_current_timeline_then_refuse_ambiguous_older_note(p):
    current = review.picture(p.project)
    previous = Path(current["file"]).parent
    other = previous.parent / (previous.name + "-other")
    shutil.copytree(previous, other)
    row = store.read_json(other / "stitch.json")
    store.write_json(other / "stitch.json", {**row, "lock_revision": "lock2"})
    store.write_json(p.root / "current.json", {"review": {**current, "stitched": other.name, "lock_revision": "lock2"}})
    assert review.picture_named(p.root, p.h)["lock_revision"] == "lock2"
    p.picture()
    with pytest.raises(ValueError, match="timeline"):
        review.picture_named(p.root, p.h)


def test_render_lock_prevents_restoration_until_writer_releases(p):
    second(p)
    store.lock(p.root)
    try:
        with pytest.raises((ValueError, RuntimeError, FileExistsError)):
            review.go_back(p.project, 0)
        assert p.html.read_text() == "v2"
    finally:
        store.unlock(p.root)
    assert review.go_back(p.project, 0)["picture_sha"] == p.h



def test_bad_explicit_format_is_not_treated_as_default(p):
    af = base.approval.autofinal
    spec = p.home / "final.json"
    for raw in ("{", "[]", '{"spec":""}', '{"spec":"unknown"}'):
        spec.write_text(raw)
        with pytest.raises(ValueError):
            af.spec_of(p.project)
        assert af.spec_of(p.project, "4k30") == "4k30"


@pytest.mark.parametrize("ext", [".proxy-1080.mp4", ".render.json", ".mix.wav", ".mux.mov"])
def test_failed_bundle_reserves_its_actual_render_location(p, ext):
    renders = p.home.parent / "t-final-123456abcdef1234/v2/editorial/renders"
    renders.mkdir(parents=True)
    file = renders / ("t_editorial_final" + ext)
    file.write_text("do not touch")
    out = p.home.parents[1] / "out"
    assert review.evidence.free_base(p.project, out, "1080p30", renders=renders) == "t_editorial_final_r2"
    assert file.read_text() == "do not touch"


def test_real_custom_delivery_requires_matching_media_tracks(p, tmp_path):
    import subprocess
    af = base.approval.autofinal
    pic = review.picture(p.project)
    lock = Path(pic["file"]).with_name("beats.lock.json")
    store.write_json(lock, {"total_frames": 12, "fps": 30})
    movie = tmp_path / "native.mp4"
    command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
               "color=navy:s=1080x1920:r=30:d=0.4", "-f", "lavfi", "-i", "sine=r=48000:d=0.4",
               "-c:v", "libx264", "-preset", "ultrafast", "-bf", "0", "-threads", "2",
               "-c:a", "aac", "-movie_timescale", "48000"]
    subprocess.run([*command, movie], check=True)
    af.validate_look_media(movie, pic, "1080p30")
    with pytest.raises(ValueError, match="dimensions"):
        af.validate_look_media(movie, pic, "4k30")
    for filename, mode in (("no-audio.mp4", ["-an"]), ("rate.mp4", ["-ar", "44100"]),
                           ("short.mp4", ["-af", "atrim=0:0.18"])):
        file = tmp_path / filename
        subprocess.run([*command, *mode, file], check=True)
        with pytest.raises((ValueError, RuntimeError)):
            af.validate_look_media(file, pic, "1080p30")
    store.write_json(lock, {"total_frames": 13, "fps": 30})
    with pytest.raises(ValueError, match="frame count"):
        af.validate_look_media(movie, pic, "1080p30")
