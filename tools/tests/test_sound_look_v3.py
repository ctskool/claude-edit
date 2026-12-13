"""Sound-only rounds for hand-built looks, using generated fixtures and real FFmpeg. No renderer."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "templates/ivory/build_kit/looks/blueprint")]
import bp
import edit_evidence as ev
from edit_files import write_json
import finish
import look_player as lp
import sound_audition as aud
import project as state


def audio(path):
    return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
                                    "-c", "copy", "-f", "hash", "-hash", "sha256", "-"])


@pytest.fixture
def look(monkeypatch, tmp_path, request):
    monkeypatch.setenv("LOOK_PROMOTE", "1")
    monkeypatch.setattr(lp, "ROOT", tmp_path)
    monkeypatch.setattr(bp, "REPO", tmp_path)
    monkeypatch.setattr(lp, "render_tools", lambda: {"fixture": "fixed"})
    (tmp_path / "work").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v3-sound-look-", dir=tmp_path / "work") as d:
        home = Path(d).resolve()
        p = home / "v2" / getattr(request, "param", "sky")
        render = p / "renders"
        render.mkdir(parents=True)
        voice = home / "voice.m4a"
        aud.ff("-f", "lavfi", "-i", "sine=f=220:r=48000:d=4", "-c:a", "aac", voice)
        write_json(home / "words.json", [{"start": .4, "end": 1.7, "text": "Demo"}])
        write_json(home / "beats.json", {"cta_start": 3.5, "beats": []})
        (p / "short.py").write_text("# test fixture", encoding="utf8")
        spec = SimpleNamespace(NAME="fixture", OUT=p, END=4.0, WORDS=home / "words.json", VOICE=voice,
                               BEATS=[0, 2], SOUNDS=[], SOUND_V3=True, __file__=str(p / "short.py"), html="page")

        def build(data):
            out = data.OUT
            assets = out / "assets"
            assets.mkdir(parents=True, exist_ok=True)
            shutil.copy2(data.VOICE, assets / "voice.m4a")
            (assets / "source.bin").write_bytes(b"first")
            (out / "index.html").write_text(data.html, encoding="utf8")
            bp.write_report(out, bp.mix(data, assets / "cues.wav"))
            return out

        build(spec)
        review, whole = render / "review.mp4", render / "original.mp4"
        for movie, colour in [(review, "navy"), (whole, "teal")]:
            aud.ff("-f", "lavfi", "-i", f"color=c={colour}:s=180x320:r=30:d=4",
                   "-i", voice, "-c:v", "libx264", "-c:a", "copy", movie)
        rec = lp.write_bind(p, whole, review, 120, lp.render_inputs(p))
        lp.load(spec, review, p.name)
        spec.SOUNDS = [(1.2, "es-knock-plastic", "detail", "Cartridge contacts the slot.")]

        def simulate_picture_ok(**fields):
            # Authorize the candidate in memory only, never grant a final approval.
            real = ev.object_at
            fake = home / "beat" / "approvals" / f"picture-ok-{rec['picture_sha256'][:16]}.json"

            def read(path):
                if path == fake:
                    return {"result": "PICTURE_OK", "approved_file_sha256": rec["picture_sha256"], **fields}
                return real(path)

            monkeypatch.setattr(ev, "object_at", read)

        monkeypatch.setattr(bp, "hf", lambda *a, **kw: pytest.fail("must not launch the renderer"))
        yield spec, build, review, whole, simulate_picture_ok


def delivered_fixture(look):
    """Local synthetic delivery evidence. Never call an approval or final worker."""
    spec, build, _, _, grant = look
    p = spec.OUT
    home = p.parents[1]
    prior = ev.latest(home)
    grant(composition_rev=prior["composition_rev"], lock_revision=prior["lock_revision"])
    folder = lp.sound_only(spec, build, "sky")
    pic = ev.latest(home)
    approvals = home / "beat/approvals"
    tag = pic["file_sha256"][:16]
    record, active = approvals / f"{tag}.json", approvals / "active.json"
    write_json(record, {"result": "APPROVED", "approved_file_sha256": pic["file_sha256"],
                        "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"]})
    write_json(active, {k: pic[k] for k in ev.FIELDS})
    file = lp.ROOT / "out" / (ev.output_base(p, "1080p30") + ".mp4")
    file.parent.mkdir()
    shutil.copy2(folder / "review.mp4", file)
    receipt = approvals / f"final-{tag}.json"
    write_json(receipt, {"stage": "done", "schema": 3, "file": str(file), "spec": "1080p30",
                         "inputs": ev.inputs(p, pic["file_sha256"], "1080p30"), "output": ev.output_record(file)})
    # An edit to the local spec precedes the command. The reviewed spec hash lives in engine.json.
    Path(spec.__file__).write_text("# changed sound choices", encoding="utf8")
    spec.SOUNDS = [(1.2, "es-knock-wood", "detail", "Try a softer contact.")]
    return pic, record, active, receipt, file


def test_late_revision_leaves_delivery_and_reverts_to_a_fresh_review(look, monkeypatch):
    spec, build, review, whole, _ = look
    home, p = spec.OUT.parents[1], spec.OUT
    original = spec.SOUNDS
    pic, record, active, receipt, file = delivered_fixture(look)
    history = {path: path.read_bytes() for path in (record, receipt, file)}
    old = pic["file_sha256"]
    with pytest.raises(SystemExit, match="--from"):
        bp.run(spec, ["sound"], build, "sky")
    with pytest.raises(SystemExit, match="--from"):
        bp.run(spec, ["sound", "--from", old[:16]], build, "sky")
    assert ev.latest(home) == pic and active.is_file()
    fresh = bp.run(spec, ["sound", "--from", old], build, "sky") / "review.mp4"
    current = ev.latest(home)
    assert current["file_sha256"] != old and not active.exists()
    assert ev.approval_of(home, current) == "none"
    info = state.current_output(home, p, current, "look", verify=True)
    assert info == {"status": "none", "files": [], "prior_files": [file.name]}
    assert aud.video_fingerprint(fresh) == aud.video_fingerprint(review)
    kept = p / "renders" / ev.object_at(p / "renders/promote.json")["whole"]
    assert aud.video_fingerprint(kept) == aud.video_fingerprint(whole)
    assert ev.free_base(p, file.parent, "1080p30") == file.stem + "_r2"
    with pytest.raises(SystemExit, match="--from"):
        bp.run(spec, ["sound", "--from", old], build, "sky")
    # Rebuilding the earlier choice produces the same media. Give the new review its own decision.
    spec.SOUNDS = original
    reverted = bp.run(spec, ["sound"], build, "sky") / "review.mp4"
    again = ev.latest(home)
    assert again["file_sha256"] not in (old, current["file_sha256"])
    assert ev.approval_of(home, again) == "none" and not active.exists()
    assert aud.video_fingerprint(reverted) == aud.video_fingerprint(file)
    assert audio(reverted) == audio(file) != audio(fresh)
    assert finish.check_timing(reverted) == finish.check_timing(file)
    assert history == {path: path.read_bytes() for path in history}
    monkeypatch.syspath_prepend(str(ROOT / "tools/beat_review"))
    import approval
    assert approval.status(p)["next"] == "approve"


@pytest.mark.parametrize("look", ["blueprint"], indirect=True)
def test_last_cue_removal_is_explicit_and_returns_a_voice_only_review(look, monkeypatch):
    spec, build, review, whole, grant = look
    home, p = spec.OUT.parents[1], spec.OUT
    grant()
    lp.sound_only(spec, build, p.name)
    before = ev.latest(home)
    choices = spec.SOUNDS
    spec.SOUNDS = []
    for args in ([], ["--from"], ["--wrong", before["file_sha256"]], ["--from", "0" * 64]):
        with pytest.raises(SystemExit, match="--from"):
            bp.run(spec, ["sound", *args], build, p.name)
        assert ev.latest(home) == before
    silent = bp.run(spec, ["sound", "--from", before["file_sha256"]], build, p.name) / "review.mp4"
    now = ev.latest(home)
    assert ev.approval_of(home, now) == "none"
    assert now["file_sha256"] != before["file_sha256"]
    assert aud.video_fingerprint(silent) == aud.video_fingerprint(review)
    kept = p / "renders" / ev.object_at(p / "renders/promote.json")["whole"]
    assert aud.video_fingerprint(kept) == aud.video_fingerprint(whole)
    assert not (p / "sound.txt").read_text(encoding="utf8").strip()
    assert not lp.read_wav(p / "assets/cues.wav")[0].any()
    aud.measures(silent)
    monkeypatch.syspath_prepend(str(ROOT / "tools/beat_review"))
    import approval
    assert approval.status(p)["next"] == "picture_ok"
    # The same voice-only mix can occur more than once in an undecided round.
    spec.SOUNDS = choices
    lp.sound_only(spec, build, p.name)
    spec.SOUNDS = []
    again = lp.sound_only(spec, build, p.name, from_sha=ev.latest(home)["file_sha256"]) / "review.mp4"
    assert again != silent and audio(again) == audio(silent)
    assert aud.video_fingerprint(again) == aud.video_fingerprint(silent)
    assert approval.status(p)["next"] == "picture_ok"


def test_late_revision_refuses_running_changed_or_unverified_delivery_and_rolls_back(look, monkeypatch):
    spec, build, _, _, _ = look
    home, p = spec.OUT.parents[1], spec.OUT
    pic, record, active, receipt, file = delivered_fixture(look)
    before = {path: path.read_bytes() for path in (record, active, receipt, file, p / "engine.json",
                                                   p / "renders/promote.json", p / "assets/cues.wav", p / "sound.txt")}
    def revise():
        lp.sound_only(spec, build, "sky", from_sha=pic["file_sha256"])

    data = ev.object_at(receipt)
    for changed in ({"stage": "waiting"}, {"stage": "error"}, {"schema": 1},
                    {"inputs": {**data["inputs"], "voice": "other"}}):
        write_json(receipt, {**data, **changed})
        with pytest.raises(lp.Refused):
            revise()
    receipt.write_bytes(before[receipt])
    file.write_bytes(b"changed")
    with pytest.raises(lp.Refused, match="delivery"):
        revise()
    file.write_bytes(before[file])
    from edit_files import exclusive
    with exclusive(active.parent / ".worker.lock"), pytest.raises(TimeoutError):
        revise()

    def fail(*args, **kwargs):
        assert not active.exists()
        raise ValueError("load interrupted")

    monkeypatch.setattr(lp, "load", fail)
    with pytest.raises(ValueError, match="interrupted"):
        revise()
    assert ev.latest(home) == pic and ev.approval_of(home, pic) == "approved"
    assert before == {path: path.read_bytes() for path in before}


def test_round_preserves_two_distinct_video_streams_and_requires_new_approval(look, monkeypatch):
    spec, build, review, whole, grant = look
    home, p = spec.OUT.parents[1], spec.OUT
    old = ev.latest(home)
    grant(composition_rev=old["composition_rev"], lock_revision=old["lock_revision"])
    monkeypatch.setattr(lp, "small_frames", lambda _p: pytest.fail("no decoding required"))
    loaded = bp.run(spec, ["sound"], build, "sky")
    pic = ev.latest(home)
    assert pic["file_sha256"] != old["file_sha256"]
    assert ev.approval_of(home, pic) == "none"
    assert not list((home / "beat/approvals").glob("*.json"))
    current = loaded / "review.mp4"
    assert aud.video_fingerprint(current) == aud.video_fingerprint(review) != aud.video_fingerprint(whole)
    before = (p / "sound.txt").stat().st_mtime_ns
    build(spec)
    assert (p / "sound.txt").stat().st_mtime_ns == before
    assert lp.composition(p)
    candidate = lp.promote(spec, p, finish.loudnorm, pic["composition_rev"], pic["file_sha256"])
    assert aud.video_fingerprint(candidate) == aud.video_fingerprint(whole)

    assert audio(candidate) == audio(current)
    with pytest.raises(lp.Refused, match="identical"):
        lp.sound_only(spec, build, "sky")
    first_choice = spec.SOUNDS
    spec.SOUNDS = [(1.2, "es-knock-wood", "detail", "Try a softer contact.", {"trim_db": -1})]
    nxt = lp.sound_only(spec, build, "sky")
    assert aud.video_fingerprint(nxt / "review.mp4") == aud.video_fingerprint(review)
    assert audio(nxt / "review.mp4") != audio(current)
    assert not list((home / "beat/approvals").glob("*.json"))
    # A note can restore the exact earlier mix. The stored review file has the old timestamp.
    monkeypatch.syspath_prepend(str(ROOT / "tools/beat_review"))
    import review
    spec.SOUNDS = first_choice
    again = lp.sound_only(spec, build, "sky")
    assert again == loaded and ev.latest(home)["file_sha256"] == pic["file_sha256"]
    assert (p / "sound.txt").stat().st_mtime_ns > current.stat().st_mtime_ns
    assert not review.baked_view(p)["stale"]
    stem = p / "assets/cues.wav"
    saved, before = stem.read_bytes(), stem.stat()
    stem.write_bytes(saved[:-1] + bytes([saved[-1] ^ 1]))
    os.utime(stem, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert review.baked_view(p)["stale"] and review.baked_view(p)["cues"][0]["stale"]
    stem.write_bytes(saved)
    assert not review.baked_view(p)["stale"]
    (p / "sound.txt").write_text("new text", encoding="utf8")
    assert lp.composition(p) is None
    with pytest.raises(lp.Refused, match="reviewed sound"):
        lp.promote(spec, p, finish.loudnorm, pic["composition_rev"], pic["file_sha256"])


def test_no_consent_or_drift_never_alters_active_review(look):
    spec, build, review, whole, grant = look
    p, home = spec.OUT, spec.OUT.parents[1]
    prior, inputs = ev.latest(home), lp.render_inputs(p)
    with pytest.raises(lp.Refused, match="approval"):
        lp.sound_only(spec, build, "sky")
    grant()
    spec.html = "a new design"
    with pytest.raises(lp.Refused, match="visual or voice"):
        lp.sound_only(spec, build, "sky")
    spec.html = "page"
    spec.SOUNDS = [(3.55, "es-knock-plastic", "detail", "Inside the CTA")]
    with pytest.raises(ValueError, match="failed"):
        lp.sound_only(spec, build, "sky")
    spec.SOUND_V3 = False
    with pytest.raises(lp.Refused, match="SOUND_V3"):
        lp.sound_only(spec, build, "sky")
    assert ev.latest(home) == prior and lp.render_inputs(p) == inputs
    spec.SOUND_V3 = True
    spec.OUT = home / "other"
    with pytest.raises(SystemExit, match="copied spec"):
        bp.run(spec, ["check"], lambda *_: pytest.fail("never build through an old OUT"), "sky")
    spec.OUT = p
    marker = ev.object_at(p / "engine.json")
    marker["spec"] = str(home / "elsewhere.py")
    write_json(p / "engine.json", marker)
    with pytest.raises(lp.Refused, match="local spec"):
        lp.sound_only(spec, build, "sky")


def test_partial_consent_requires_the_same_composition_lock_and_current_cut(look):
    import sound_look
    spec, _, _, _, grant = look
    home = spec.OUT.parents[1]
    pic = ev.latest(home)
    for stale in ("composition_rev", "lock_revision"):
        fields = {k: pic[k] for k in ("composition_rev", "lock_revision")}
        grant(**{**fields, stale: "stale"})
        with pytest.raises(lp.Refused, match="picture approval"):
            sound_look.baseline(spec, "sky")
    grant()   # a file-only legacy partial approval still requires the current V3 cut
    write_json(home / "run.json", {"editor": {"version": 3}})
    (home / "raw").mkdir()
    write_json(home / "raw/session.json", {"id": "fixture"})
    with pytest.raises(ValueError, match="cut"):
        sound_look.baseline(spec, "sky")


def test_atomic_failure_leaves_current_picture_and_binding_unchanged(look, monkeypatch):
    spec, build, _, _, grant = look
    p = spec.OUT
    home = p.parents[1]
    grant()
    prior = ev.latest(home)
    original = lp.render_inputs(p), ev.object_at(p / "renders/promote.json"), lp.composition(p)

    def fail(*a, **kw):
        raise ValueError("interrupted while loading")

    monkeypatch.setattr(lp, "load", fail)
    with pytest.raises(ValueError, match="interrupted"):
        lp.sound_only(spec, build, "sky")
    assert ev.latest(home) == prior
    assert original == (lp.render_inputs(p), ev.object_at(p / "renders/promote.json"), lp.composition(p))


def test_matched_audition_preserves_video_and_never_replaces_existing_output(look):
    spec, build, review, _, _ = look
    p = spec.OUT
    home = p.parents[1]
    saved = home / "before.wav"
    shutil.copy2(p / "assets/cues.wav", saved)
    choices = home / "actions.json"
    write_json(choices, {"actions": spec.SOUNDS})
    out = home / "comparison"
    current = ev.latest(home)
    prior = lp.render_inputs(p)
    result = aud.audition(p, review, out, stem_a=saved, choices_b=choices, effects=True)
    assert result["choices_b_sha256"] == lp.file_hash(choices)
    assert prior == lp.render_inputs(p)
    assert ev.latest(home) == current
    assert result["video"] == aud.video_fingerprint(review)
    assert {p.name for p in out.iterdir()} == {"A.mp4", "A.m4a", "A-fx.m4a", "B.mp4", "B.m4a", "B-fx.m4a", "report.json"}
    assert result["treatments"]["A"]["audio_sha256"] != result["treatments"]["B"]["audio_sha256"]
    assert result["treatments"]["A"]["fx_gain_db"] == result["treatments"]["B"]["fx_gain_db"] == 6
    assert all(data["video_verified"] for data in result["treatments"].values())
    with pytest.raises(ValueError, match="fresh folder"):
        aud.audition(p, review, out, stem_a=saved)


@pytest.mark.parametrize("changed", ["source", "words", "beats", "plan", "lock", "stitch"])
def test_current_look_requires_the_same_assets_and_timing(look, changed):
    spec, build, _, _, grant = look
    home, project = spec.OUT.parents[1], spec.OUT
    pic = ev.latest(home)
    marker = lp.composition(project)
    folder = home / "beat/stitched" / pic["stitched"]
    grant(composition_rev=pic["composition_rev"], lock_revision=pic["lock_revision"])
    assert marker and lp.valid_timing(project, pic, marker)
    if changed == "source":
        file = project / "assets/source.bin"
        old = file.stat()
        file.write_bytes(b"other")
        os.utime(file, ns=(old.st_atime_ns, old.st_mtime_ns))
    elif changed in ("words", "beats"):
        write_json(home / f"{changed}.json", [])
    elif changed == "plan":
        write_json(project / "plan.json", {"beats": []})
    else:
        file = folder / ("beats.lock.json" if changed == "lock" else "stitch.json")
        data = ev.object_at(file)
        data["beats"][0]["end_frame"] -= 1
        write_json(file, data)
    if changed in ("lock", "stitch"):
        assert not lp.valid_timing(project, pic, marker)
    else:
        assert lp.composition(project) is None
    with pytest.raises(lp.Refused):
        lp.sound_only(spec, build, "sky")
    assert ev.latest(home) == pic


def test_refreshes_same_size_look_input_without_modifying_previous_links(tmp_path):
    src, dst, saved = (tmp_path / name for name in ("camera", "assets/face.mp4", "before"))
    src.write_bytes(b"first")
    bp.sync_input(src, dst)
    os.link(dst, saved)
    bp.sync_input(src, dst)
    assert dst.samefile(saved)
    stamp = src.stat()
    src.write_bytes(b"other")
    os.utime(src, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    bp.sync_input(src, dst)
    assert dst.read_bytes() == b"other"
    assert saved.read_bytes() == b"first"
    src.write_bytes(b"")
    with pytest.raises(ValueError):
        bp.sync_input(src, dst)
    assert dst.read_bytes() == b"other"


def test_legacy_load_still_accepts_its_recorded_composition(tmp_path):
    page = tmp_path / "index.html"
    page.write_text("legacy")
    marker = {"html_sha256": ev.sha(page), "engine": "sky", "composition_rev": ev.sha(page)}
    write_json(tmp_path / "engine.json", marker)
    assert lp.composition(tmp_path) == marker
    assert lp.valid_timing(tmp_path, {}, marker)
