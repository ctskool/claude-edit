"""Manual, staged and speculative V3 deliveries on private 1.6 second edits.

Only the source-page render is synthesized. FFmpeg, the lock, both stitches,
input hashes, output validation, audio mastering and the delivery CLI entry
point run for real. No browser, source project or pre-existing file is used.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.tests import test_beat_final as kit
from tools.tests import test_beat_review as player
import prefinal

deliver, final, store = kit.deliver, kit.final, kit.store


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    # Reuse the historical suite's two-beat source and real closed-GOP stitching logic.
    kitcase = kit.Base()
    kitcase.media = media = tmp_path_factory.mktemp("manual")
    kit.ff("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=30:duration=1.6", "-c:v", "libx264",
           "-preset", "ultrafast", "-threads", "2", "-g", "15", media / "face.mp4")
    kit.ff("-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=1.6", "-ac", "2",
           "-c:a", "aac", media / "voice.m4a")
    shutil.copyfile(ROOT / "templates/ivory/build_kit/looks/collage/assets/vox/torn-strip.png", media / "card.png")
    kitcase.approve = lambda: None  # build the media-backed review and click record below
    try:
        kitcase.setUp()
        home, root = kitcase.home, kitcase.root
        store.write_json(home / "run.json", {"editor": {"version": 3}})
        review = kitcase.stitched(home, final.complete_profile("review"))
        record = store.read_json(review.parent / "stitch.json")
        entry = kit.stitcher.current_entry(record, review.parent)
        store.set_current(root, "review", entry, "UNVERIFIED")
        player.Project.report(SimpleNamespace(root=root), entry["file_sha256"], entry["composition_rev"])
        approval = player.approval.click_record(entry)
        store.write_json(root / "approvals" / (entry["file_sha256"][:16] + ".json"), approval)
        player.approval.activate(root, entry)
        bundle = final.freeze(kitcase.project)
        picture = kitcase.stitched(bundle)
        yield kitcase.work, review.relative_to(kitcase.work), picture.relative_to(kitcase.work)
    finally:
        kitcase.doCleanups()


@pytest.fixture
def edit(prepared, monkeypatch):
    source, review, picture = prepared
    with tempfile.TemporaryDirectory(prefix="mf-") as tmp:
        root = Path(tmp).resolve()
        work = root / "work"
        shutil.copytree(source, work)
        home = work / "p"
        project = home / "v2/editorial"
        monkeypatch.setattr(deliver, "ROOT", root)
        monkeypatch.setattr(deliver.PhoneCopy, "ENCODERS", [["-c:v", "libx264", "-threads", "2", "-preset", "ultrafast"]])
        h = store.read_json(home / "beat/current.json")["review"]["file_sha256"]
        yield SimpleNamespace(root=root, work=work, home=home, project=project, review=work / review,
                              picture=work / picture, bundle=(work / picture).parents[3], out=root / "out",
                              approvals=home / "beat/approvals", h=h, tag=h[:16], base="p_editorial_final")


def args(p, **fields):
    return argparse.Namespace(**(dict(project=str(p.project), base=p.base, mode="final", stitched=str(p.picture),
                                     picture=None, adopt_picture=False, fps=None, resolution=None,
                                     source_swap=[], candidate=False, out=None) | fields))


@pytest.mark.parametrize("damage", [None, "pcm", "movie", "receipt"])
def test_listening_master_reuse_still_runs_delivery_checks(edit, damage, monkeypatch):
    p = edit
    monkeypatch.setattr(deliver, "DEDUP", True)
    sound = player.review.sound_view(p.project)
    file = Path(player.review.sound_preview(p.project, p.h, sound["identity"]))
    stamp = file.with_suffix(".json")
    receipt = store.read_json(stamp)
    if damage == "pcm":
        store.write_json(stamp, {**receipt, "pcm_sha256": "1" * 64})
    if damage == "movie":
        file.write_bytes(b"bad" + file.read_bytes()[3:])
    if damage == "receipt":
        stamp.write_bytes(b"{")
    assert deliver.deliver(args(p)) == 0
    report = store.read_json(p.out / (p.base + "-delivery.json"))
    assert report["checks"]["output"]["statuses"]["O1"] == "PASS"
    if damage is None:
        assert report["listening_master"]["preview_sha256"] == kit.sound.file_hash(file)
        assert report["listening_master"]["pcm_sha256"] == kit.sound.file_hash(report["mix"])
    else:
        assert "listening_master" not in report
    assert report["output_sha256"] == kit.sound.file_hash(p.out / (p.base + ".mp4"))


def test_completed_file_stays_intact_when_the_listening_recipe_changes(edit, monkeypatch, tmp_path):
    import listening
    p = edit
    engine = player.approval.autofinal
    p.out.mkdir(exist_ok=True)
    delivered = p.out / (p.base + ".mp4")
    shutil.copyfile(p.picture, delivered)
    previous = final.evidence.inputs(p.project, p.h, "1080p30")
    receipt = dict(stage="done", spec="1080p30", file=str(delivered), inputs=previous,
                   output=final.evidence.output_record(delivered))
    stamp = engine.state_file(p.project, p.h)
    store.write_json(stamp, receipt)
    assert engine.status(p.project, p.h)["stage"] == "done"
    changed = tmp_path / "master.py"
    changed.write_text("new settings", encoding="utf8")
    before = stamp.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(listening.finish, "__file__", str(changed))
        assert engine.status(p.project, p.h)["stage"] == "after sound"
        assert player.approval.status(p.project)["next"] == "sound_ok"
    assert engine.status(p.project, p.h)["stage"] == "done"
    assert stamp.read_bytes() == before
    assert final.evidence.sha(delivered) == receipt["output"]["sha256"]


def test_manual_delivery_has_live_links_and_does_not_overwrite(edit):
    p = edit
    assert deliver.deliver(args(p)) == 0
    report = store.read_json(p.out / (p.base + "-delivery.json"))
    video = p.out / (p.base + ".mp4")
    assert report["approval"]["approved_file_sha256"] == p.h
    assert report["output"] == str(video)
    assert report["output_sha256"] == kit.sound.file_hash(video)
    assert report["preview_sha256"] == kit.sound.file_hash(report["preview"])
    assert store.read_json(report["checks"]["gates"]["report"])["video"] == str(video)
    assert report["checks"]["output"]["statuses"]["O1"] == "PASS"
    checked = p.bundle / "beat/stitched" / ("final-delivered-" + report["output_sha256"][:16]) / "final.mp4"
    assert checked.read_bytes() == video.read_bytes() and not checked.samefile(video)
    checked.write_bytes(b"damaged output check")
    assert report["output_sha256"] == kit.sound.file_hash(video)
    with pytest.raises(final.Refused, match="preserving"):
        final.check_delivered(final.validate_stitched(p.picture), video)
    assert checked.read_bytes() == b"damaged output check"
    assert not list(p.out.glob(".delivery-*"))
    saved = {path: kit.sound.file_hash(path) for path in p.out.rglob("*") if path.is_file()}
    with pytest.raises(ValueError, match="refusing to overwrite"):
        deliver.deliver(args(p))
    assert saved == {path: kit.sound.file_hash(path) for path in p.out.rglob("*") if path.is_file()}


@pytest.mark.parametrize("case,reason", [
    ("missing", "current review"), ("orphaned", "no approval record"), ("missing_media", "media missing"),
    ("changed", "media missing"), ("timing", "review timing"), ("source", "build is stale"),
    ("active", "another picture"), ("cut", "current cut"), ("findings", "findings"),
    ("sound_note", "sound notes"), ("obsolete", "current picture"), ("voice", "voice"),
])
def test_manual_route_requires_the_current_approval_and_sources(edit, case, reason):
    p = edit
    current = p.home / "beat/current.json"
    if case == "missing":
        current.unlink()
    elif case == "orphaned":
        (p.approvals / f"{p.tag}.json").rename(p.approvals / "historical-copy.json")
    elif case == "missing_media":
        p.review.unlink()
    elif case == "changed":
        p.review.write_bytes(b"other review bytes")
    elif case == "timing":
        lock = p.review.parent / "beats.lock.json"
        doc = store.read_json(lock)
        doc["beats"][0]["end_frame"] -= 1
        store.write_json(lock, doc)
    elif case == "source":
        (p.project / "tools_local/scenes.py").write_text("stale", encoding="utf8")
    elif case == "voice":
        (p.project / "assets/voice.m4a").write_bytes(b"a new narration under the same filename")
    elif case == "active":
        active = p.approvals / "active.json"
        store.write_json(active, {**store.read_json(active), "file_sha256": "0" * 64})
    elif case == "cut":
        store.write_json(p.home / "raw/session.json", {})
    elif case == "findings":
        next((p.home / "beat/checks").glob("*/output-*.json")).unlink()
    elif case == "sound_note":
        note = {"id": "n", "scope": "sound", "picture_sha": p.h, "text": "less", "frame": 1}
        (p.home / "notes.jsonl").write_text(json.dumps(note) + "\n", encoding="utf8")
    elif case == "obsolete":
        store.write_json(p.home / "beat/last_attempt.json", {"review": {
            **store.read_json(current)["review"], "file_sha256": "1" * 64}})
    with pytest.raises(ValueError, match=reason):
        deliver.deliver(args(p))
    assert not list(p.out.rglob("*.mp4"))
    assert not (final.editorial(p.bundle) / "renders" / f"{p.base}.render.json").exists()


@pytest.mark.parametrize("change", ["same-name-source", "stored-lock", "both-locks", "stitch", "none"])
def test_quick_kit_click_verifies_live_sources_before_activation(edit, change):
    p = edit
    active = p.approvals / "active.json"
    active.unlink()
    if change == "same-name-source":
        # Same filename, size and timestamps, different source bytes.
        source = p.project / "tools_local/scenes.py"
        before = source.stat()
        data = source.read_bytes()
        source.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
    elif change != "none":
        path = p.review.parent / ("stitch.json" if change == "stitch" else "beats.lock.json")
        record = store.read_json(path)
        record["beats"][0]["end_frame"] -= 1
        store.write_json(path, record)
        if change == "both-locks":
            store.write_json(p.project / "beats.lock.json", record)
            stitch = p.review.parent / "stitch.json"
            manifest = store.read_json(stitch)
            manifest["beats"][0]["end_frame"] -= 1
            store.write_json(stitch, manifest)
    with patch.object(player.approval.autofinal, "start", return_value={}) as launch:
        if change == "none":
            with patch.object(final.cut_binding, "require_review", wraps=final.cut_binding.require_review) as require:
                assert player.review.approve(p.project, p.h)["state"] == "approved"
            require.assert_called_once_with(p.home, verify=True)
            launch.assert_called_once()
            assert store.read_json(active)["file_sha256"] == p.h
        else:
            with pytest.raises(ValueError, match="timing|sources changed"):
                player.review.approve(p.project, p.h)
            launch.assert_not_called()
            assert not active.exists()


def test_missing_lock_cannot_turn_v3_into_an_unreviewed_plain_render(edit):
    p = edit
    (p.project / "beats.lock.json").unlink()
    with patch.object(deliver, "render") as renderer, pytest.raises(ValueError, match="needs --stitched"):
        deliver.deliver(args(p, stitched=None))
    renderer.assert_not_called()


def test_approval_cleared_during_export_never_publishes(edit):
    p = edit
    original = final.check_delivered

    def changed(*a, **kw):
        result = original(*a, **kw)
        (p.approvals / "active.json").unlink()
        return result

    with patch.object(final, "check_delivered", side_effect=changed), pytest.raises(ValueError, match="not the approved picture"):
        deliver.deliver(args(p))
    assert not list(p.out.rglob("*.mp4"))
    assert not list(p.out.rglob("*-delivery.json"))


def test_proxy_cannot_replace_an_existing_file(tmp_path):
    proxy = tmp_path / "earlier.proxy-1080.mp4"
    proxy.write_bytes(b"preserve")
    with patch.object(final.subprocess, "run") as command, pytest.raises(final.Refused, match="refusing to overwrite"):
        final.proxy_of(tmp_path / "video.mp4", proxy)
    command.assert_not_called()
    assert proxy.read_bytes() == b"preserve"


@pytest.mark.parametrize("mode", ["final", "picture-preview"])
def test_rejects_a_stitch_in_another_checkout_before_inspection(edit, prepared, mode):
    p = edit
    source, _, original = prepared
    with patch.object(final, "validate_stitched") as validate, pytest.raises(ValueError, match="local frozen bundle"):
        deliver.deliver(args(p, stitched=str(source / original), mode=mode))
    validate.assert_not_called()


def test_stitched_preview_cannot_select_a_foreign_output_check_folder(edit):
    p = edit
    record = p.review.parent / "stitch.json"
    store.write_json(record, {**store.read_json(record), "profile": "../foreign"})
    with patch.object(final, "validate_decoded") as decode, pytest.raises(final.Refused, match="stitched filename or profile"):
        final.accept(p.project, p.review, reviewed_final=False)
    decode.assert_not_called()


def test_candidate_must_stage_in_this_project(edit):
    p = edit
    path = p.work / "other/prefinal" / f"{p.tag}-00000000" / "out"
    with pytest.raises(ValueError, match="never out"):
        deliver.deliver(args(p, candidate=True, out=str(path), base=f"{p.base}-candidate-{path.parent.name}"))
    assert not path.exists()


def test_parallel_freeze_preserves_foreign_sibling_and_installs_one_bundle(edit):
    p = edit
    other = p.root / "partition" / "work" / p.home.name
    shutil.copytree(p.home, other)
    target = other.parent / p.bundle.name
    unrelated = target.with_name(target.name + ".building")
    unrelated.mkdir()
    (unrelated / "private").write_bytes(b"existing")
    with ThreadPoolExecutor(max_workers=2) as pool:
        homes = list(pool.map(final.freeze, [other / "v2/editorial"] * 2))
    assert homes == [target, target]
    assert final.bundle_problems(target) == []
    assert (unrelated / "private").read_bytes() == b"existing"
    assert not list(target.parent.glob(".freeze-*.building"))


def test_renderer_overrides_do_not_leak_into_the_next_review(edit):
    p = edit
    renderer = final.renderer
    before = (renderer.PROFILES, renderer.CHECK_SECONDS, renderer.Run.output_check, renderer.Run.source_check)
    with patch.object(renderer, "main", return_value=2), pytest.raises(ValueError, match="render stopped"):
        final.build(p.project, "1080p30", 1)
    assert before == (renderer.PROFILES, renderer.CHECK_SECONDS, renderer.Run.output_check, renderer.Run.source_check)


def candidate(p):
    active = store.read_json(p.approvals / "active.json")
    ident = {"picture_sha256": p.h, "composition_rev": active["composition_rev"],
             "lock_revision": active["lock_revision"], "spec": prefinal.SPEC,
             "sound": kit.sound.sound_identity(p.project), "home_files": prefinal.home_rows(p.home)}
    ident["mix"] = prefinal.listening.mix_id(p.project, p.h, ident["sound"])
    key = prefinal.key_of(ident)
    folder = prefinal.folder_of(p.project) / key
    folder.mkdir(parents=True)
    cbase = p.base + "-candidate-" + key
    state = {"stage": "ready", "pid": 1, "identity": ident, "final_base": p.base, "candidate_base": cbase,
             "stitched": str(p.picture), "stitched_sha256": kit.sound.file_hash(p.picture), "bundle": str(p.bundle)}
    return folder, state


def test_candidate_delivery_and_real_promotion(edit):
    p = edit
    folder, state = candidate(p)
    staged, cbase = folder / "out", state["candidate_base"]
    active = p.approvals / "active.json"
    saved = active.read_bytes()
    active.unlink()
    assert deliver.deliver(args(p, candidate=True, out=str(staged), base=cbase)) == 0
    files, report = prefinal.seal(staged, cbase)
    store.write_json(folder / prefinal.STATE, {**state, "files": files, "output_report_folder": report})
    assert not p.out.exists()
    assert store.read_json(staged / f"{cbase}-delivery.json")["approval"] is None
    assert prefinal.promote(p.project, p.h, prefinal.SPEC, lambda *a, **kw: None, out_dir=p.out) is None
    assert not p.out.exists()
    active.write_bytes(saved)
    voice = p.project / "assets/voice.m4a"
    original = voice.read_bytes()
    voice.write_bytes(b"new narration")
    assert prefinal.promote(p.project, p.h, prefinal.SPEC, lambda *a, **kw: None, out_dir=p.out) is None
    assert not p.out.exists()
    voice.write_bytes(original)

    def withdraw(stage, **fields):
        assert stage == "delivering"
        active.unlink()

    with patch.object(deliver, "_publish") as publish:
        assert prefinal.promote(p.project, p.h, prefinal.SPEC, withdraw, out_dir=p.out) is None
        publish.assert_not_called()
    assert not active.exists()
    active.write_bytes(saved)

    def reject(stage, **fields):
        if stage == "done":
            assert Path(fields["file"]).is_file()
            raise prefinal.autofinal.ChangedDuringDelivery("lost decision")

    with pytest.raises(prefinal.autofinal.ChangedDuringDelivery, match="lost decision"):
        prefinal.promote(p.project, p.h, prefinal.SPEC, reject, out_dir=p.out)
    assert not [file for file in p.out.rglob("*") if file.is_file()]
    assert "promoted" not in prefinal.state_of(folder)
    video = prefinal.promote(p.project, p.h, prefinal.SPEC, lambda *a, **kw: None, out_dir=p.out)
    assert video == p.out / (p.base + ".mp4")
    assert kit.sound.file_hash(video) == files[cbase + ".mp4"]
    assert store.read_json(p.out / f"{p.base}-delivery.json")["approval"]["approved_file_sha256"] == p.h
    assert store.read_json(p.out / f"{p.base}-gates.json")["video"] == str(video)
    (staged / f"{cbase}.mp4").write_bytes(b"a later speculative edit")
    assert kit.sound.file_hash(video) == files[cbase + ".mp4"]


@pytest.mark.parametrize("field", ["stitched", "bundle"])
def test_copied_candidate_never_reads_foreign_bundle_or_discards_hot_files(edit, field):
    p = edit
    folder, state = candidate(p)
    other = p.root / "other" / "work" / p.bundle.name
    protected = other / "v2/editorial/renders" / (state["candidate_base"] + ".mix.wav")
    protected.parent.mkdir(parents=True)
    protected.write_bytes(b"foreign")
    if field == "bundle":
        state[field] = str(other)
    else:
        state[field] = str(other / p.picture.relative_to(p.bundle))
    store.write_json(folder / prefinal.STATE, state)
    with patch.object(final, "bundle_problems") as read, patch.object(final, "validate_stitched") as validate:
        assert prefinal.promote(p.project, p.h, prefinal.SPEC, lambda *a, **kw: None, out_dir=p.out) is None
    read.assert_not_called()
    validate.assert_not_called()
    prefinal.discard(folder, "copied metadata")
    assert protected.read_bytes() == b"foreign"
    assert folder.is_dir()


def test_candidate_discard_preserves_report_outside_its_folder(edit):
    p = edit
    folder, state = candidate(p)
    marker = p.root / "other" / "final-delivered-retain" / "keep"
    marker.parent.mkdir(parents=True)
    marker.write_bytes(b"protected report")
    store.write_json(folder / prefinal.STATE, {**state, "output_report_folder": str(marker.parent)})
    prefinal.discard(folder, "finished")
    assert not folder.exists()
    assert marker.read_bytes() == b"protected report"


def test_publication_collision_preserves_competing_files_and_rolls_back_own_links(tmp_path):
    out, stage = tmp_path / "out", tmp_path / "staging"
    out.mkdir()
    base = "p_editorial_final"
    for rel in deliver._delivery_names(base):
        path = stage / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"{}")
    report = {"output_sha256": kit.sound.file_hash(stage / f"{base}.mp4"), "checks": {"gates": {}}}
    link = os.link
    video, manifest = out / f"{base}.mp4", out / f"{base}-delivery.json"

    def race(src, target):
        if target == manifest:
            # A separate writer wins the manifest and replaces our video before rollback.
            replacement = out / "new"
            replacement.write_bytes(b"their video")
            os.replace(replacement, video)
            manifest.write_bytes(b"their manifest")
        link(src, target)

    with patch.object(deliver.os, "link", side_effect=race), pytest.raises(FileExistsError):
        deliver._publish(stage, out, base, report)
    assert video.read_bytes() == b"their video"
    assert manifest.read_bytes() == b"their manifest"
    assert not list(out.glob("*-sheet.jpg"))
    assert not list((out / "preview").glob("*.mp4"))


def test_worker_digest_must_match_the_sound_frozen_for_delivery(edit):
    p = edit
    identity = final.evidence.inputs(p.project, p.h, "1080p30")
    different = final.evidence.digest({**identity, "sound": {"sheet_sha256": "a" * 64}})
    with pytest.raises(final.Refused, match="authorized at launch"):
        deliver.deliver(args(p, expected=different))
    assert not list(p.out.rglob("*.mp4"))
    proof = final.accept(p.project, p.picture, expected=final.evidence.digest(identity))
    assert proof["delivery_inputs"] == identity


@pytest.mark.parametrize("changed", ["sheet", "mixer", "master"])
def test_changed_sound_while_gpu_waits_stops_before_delivery(edit, monkeypatch, changed, tmp_path):
    import listening
    p = edit
    engine = player.approval.autofinal
    identity = final.evidence.inputs(p.project, p.h, "1080p30")
    steps = []

    def step(cmd, name):
        steps.append(name)
        assert name == "build"
        # The audition can change without a single byte in the cue list changing.
        if changed == "sheet":
            path = p.project / "sound.json"
            path.write_bytes(path.read_bytes() + b"\n")
        else:
            module = listening.finish if changed == "master" else listening.sound_mix
            replacement = tmp_path / f"new-{changed}.py"
            replacement.write_text("updated recipe", encoding="utf8")
            monkeypatch.setattr(module, "__file__", str(replacement))
        return f"built 1080p30: {p.picture}"

    monkeypatch.setattr(engine, "ROOT", p.root)
    monkeypatch.setattr(engine, "prefinal_delivered", lambda *a: False)
    monkeypatch.setattr(engine, "step", step)
    monkeypatch.setattr(engine, "checked_inputs", final.evidence.inputs)
    with pytest.raises(engine.ChangedDuringDelivery, match="approved inputs changed"):
        engine._build(p.project, p.h, "1080p30", authorized_inputs=identity)
    assert steps == ["build"] and not list(p.out.rglob("*.mp4"))
    assert store.read_json(engine.state_file(p.project, p.h))["stage"] == "error"


def test_sound_changed_while_linking_rolls_back_all_new_files(edit, monkeypatch):
    p = edit
    original = deliver._publish
    identity = final.evidence.inputs(p.project, p.h, "1080p30")

    def change(staging, out, base, report, *, confirm):
        def during_links():
            path = p.project / "sound.json"
            path.write_bytes(path.read_bytes() + b"\n")
            confirm()
        return original(staging, out, base, report, confirm=during_links)

    monkeypatch.setattr(deliver, "_publish", change)
    with pytest.raises(final.Refused, match="inputs changed"):
        deliver.deliver(args(p, expected=final.evidence.digest(identity)))
    assert not [f for f in p.out.rglob("*") if f.is_file()]
