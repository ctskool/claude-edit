"""The final built while he reviews: tools/beat_review/prefinal.py, and the small hooks in final.py, deliver.py, autofinal.py, gpu_lock.py and the player.

Real ffmpeg, the real stitch, deliver, finish.py, gates and output checks, on test_beat_final's small testsrc project. No browser and no HyperFrames:
the candidate is made here the way its builder's deliver step makes it, and the builder's own steps are tested with plain processes.

  python -m pytest tools/tests/test_prefinal.py -q
"""
import argparse, contextlib, io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS / "tests"), str(TOOLS), str(TOOLS / "beat_review"), str(TOOLS / "beat_render"), str(TOOLS / "beat_check")]
import deliver
import final
import gpu_lock
import sound_mix as sound
import store
import review
import autofinal
import prefinal
from test_beat_final import Base, write


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
        result = fn(*args, **kwargs)
    return result, out.getvalue()


class Candidate(Base):
    """A project with an approval record, a frozen bundle and its stitched final, as final.py build leaves them."""

    def setUp(self):
        super().setUp()
        self.addCleanup(patch.stopall)
        patch.object(deliver, "ROOT", self.work.parent).start()  # so work/<id>/prefinal/... is a candidate folder, and out/ is this test's
        self.out = self.work.parent / "out"
        self.bundle = final.freeze(self.project)
        self.picture = self.stitched(self.bundle)
        self.sha = store.read_json(self.root / "approvals" / "active.json")["file_sha256"]

    def ident(self):
        return {"mix": prefinal.listening.mix_id(self.project, self.sha, sound.sound_identity(self.project)),
                "picture_sha256": self.sha, "composition_rev": self.m["composition_rev"], "lock_revision": self.lock["revision"], "spec": prefinal.SPEC,
                "sound": sound.sound_identity(self.project), "home_files": prefinal.home_rows(self.home)}

    def make(self, ident=None):
        """The builder's deliver step and its seal, as build_in runs them. Returns the candidate folder."""
        ident = ident or self.ident()
        key = prefinal.key_of(ident)
        folder = prefinal.folder_of(self.project) / key
        staged = folder / "out"
        folder.mkdir(parents=True)
        base = prefinal.final_base(self.project)
        cbase = f"{base}-candidate-{key}"
        a = argparse.Namespace(project=str(self.project), base=cbase, mode="final", picture=None, adopt_picture=False, stitched=str(self.picture), fps=None, resolution=None,
                               source_swap=[], candidate=True, out=str(staged))
        code, out = quiet(deliver.deliver, a)
        self.assertEqual(code, 0, out)
        files, report = prefinal.seal(staged, cbase)
        store.write_json(folder / prefinal.STATE, {"stage": "ready", "pid": 1, "identity": ident, "final_base": base, "candidate_base": cbase, "steps": {},
                                                   "stitched": str(self.picture), "stitched_sha256": sound.file_hash(self.picture), "bundle": str(self.bundle),
                                                   "files": files, "output_report_folder": report, "ready": "now"})
        return folder

    def promote(self, sha=None, spec="1080p30"):
        stages = []
        result, out = quiet(prefinal.promote, self.project, sha or self.sha, spec, lambda name, **f: stages.append((name, f)), out_dir=self.out)
        return result, out, stages

    def published(self):
        base = prefinal.final_base(self.project)
        return [p for p in (self.out / f"{base}.mp4", self.out / f"{base}-delivery.json", self.out / "preview" / f"{base}_preview.mp4") if p.exists()]


class Promote(Candidate):
    def test_the_candidate_is_staged_without_approval_and_never_in_out(self):
        folder = self.make()
        report = json.loads(next((folder / "out").glob("*-delivery.json")).read_text(encoding="utf8"))
        self.assertIsNone(report["approval"])
        self.assertEqual(report["checks"]["output"]["statuses"]["O1"], "PASS")
        self.assertEqual(self.published(), [])

    def test_his_click_delivers_the_same_bytes_with_the_approval(self):
        folder = self.make()
        state = prefinal.state_of(folder)
        video, out, stages = self.promote()
        self.assertIsNotNone(video, out)
        self.assertEqual(sound.file_hash(video), state["files"][f"{state['candidate_base']}.mp4"])
        manifest = json.loads((self.out / f"{prefinal.final_base(self.project)}-delivery.json").read_text(encoding="utf8"))
        self.assertEqual(manifest["approval"]["approved_file_sha256"], self.sha)
        self.assertEqual(manifest["output"], str(video))
        self.assertEqual(manifest["prefinal"]["candidate"], folder.name)
        self.assertEqual([s[0] for s in stages], ["delivering", "done"])
        self.assertIn("PASS delivery manifest binds this exact output file", out)
        self.assertTrue(prefinal.state_of(folder)["promoted"])

    def test_wrong_picture(self):
        self.make()
        video, out, _ = self.promote(sha="0" * 64)
        self.assertIsNone(video)
        self.assertIn("no finished candidate", out)
        self.assertEqual(self.published(), [])

    def test_a_candidate_bound_to_another_picture_in_its_record(self):
        ident = {**self.ident(), "picture_sha256": "a" * 64}
        folder = self.make(ident)
        target = folder.with_name(self.sha[:16] + folder.name[16:])
        folder.rename(target)  # a folder name that lies: the record inside still binds
        video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("another picture", out)

    def test_no_approval_record(self):
        self.make()
        shutil.rmtree(self.root / "approvals")
        video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("no approval record", out)
        self.assertEqual(self.published(), [])

    def test_a_later_picture_cleared_the_approval(self):
        self.make()
        (self.root / "approvals" / "active.json").unlink()
        video, out, _ = self.promote()
        self.assertIsNone(video)

    def test_stale_sound(self):
        self.make()
        sheet = sound.sheet_of(self.project)
        sheet["empty_reason"] = "Changed after the candidate."
        write(self.project / "sound.json", sheet)
        video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("sound sheet", out)

    def test_changed_master_cannot_promote_a_candidate_from_the_prior_mix(self):
        import listening
        self.make()
        with patch.object(listening.finish, "__file__", str(self.project / "sound.json")):
            video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("mix", out)
        self.assertFalse(list(self.out.rglob("*.mp4")))

    def test_unbound_mix_cannot_promote_even_with_matching_cues(self):
        ident = self.ident()
        ident.pop("mix", None)
        self.make(ident)
        video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("mix", out)
        self.assertFalse(list(self.out.rglob("*.mp4")))

    def test_stale_waivers(self):
        self.make()
        write(self.home / "waivers.json", [])
        video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("waiver", out)

    def test_the_project_moved_on(self):
        self.make()
        (self.project / "tools_local" / "timeline.js").write_text("const END = 1.6, FPS = 30;\n// a note round\n", encoding="utf8")
        video, out, _ = self.promote()
        self.assertIsNone(video)

    def test_half_built(self):
        folder = self.make()
        store.write_json(folder / prefinal.STATE, {**prefinal.state_of(folder), "stage": "deliver"})
        video, out, _ = self.promote()
        self.assertIsNone(video)
        self.assertIn("no finished candidate", out)

    def test_failed(self):
        folder = self.make()
        store.write_json(folder / prefinal.STATE, {**prefinal.state_of(folder), "stage": "failed", "why": "gates failed"})
        video, out, _ = self.promote()
        self.assertIsNone(video)

    def test_staged_bytes_changed_after_their_checks(self):
        folder = self.make()
        video = next((folder / "out").glob("*-candidate-*.mp4"))
        with open(video, "ab") as f:
            f.write(b"\0")
        result, out, _ = self.promote()
        self.assertIsNone(result)
        self.assertIn("changed after its checks passed", out)
        self.assertEqual(self.published(), [])

    def test_a_staged_manifest_that_failed(self):
        folder = self.make()
        s = prefinal.state_of(folder)
        path = folder / "out" / f"{s['candidate_base']}-delivery.json"
        report = json.loads(path.read_text(encoding="utf8"))
        report["status"] = "FAIL"
        path.write_text(json.dumps(report), encoding="utf8")
        store.write_json(folder / prefinal.STATE, {**s, "files": {**s["files"], path.relative_to(folder / "out").as_posix(): sound.file_hash(path)}})
        result, out, _ = self.promote()
        self.assertIsNone(result)
        self.assertIn("manifest", out)

    def test_seal_refuses_a_failed_delivery(self):
        folder = self.make()
        s = prefinal.state_of(folder)
        path = folder / "out" / f"{s['candidate_base']}-delivery.json"
        report = json.loads(path.read_text(encoding="utf8"))
        report["status"] = "FAIL"
        path.write_text(json.dumps(report), encoding="utf8")
        with self.assertRaises(ValueError):
            prefinal.seal(folder / "out", s["candidate_base"])

    def test_a_damaged_bundle(self):
        self.make()
        with open(final.editorial(self.bundle) / "assets" / "card.png", "ab") as f:
            f.write(b"\0")
        result, out, _ = self.promote()
        self.assertIsNone(result)
        self.assertIn("frozen bundle", out)

    def test_a_check_that_fails_at_delivery_removes_what_was_copied(self):
        self.make()
        real = subprocess.run
        def failing(cmd, *a, **k):
            if "check-media" in [str(c) for c in cmd]:
                return subprocess.CompletedProcess(cmd, 1, "FAIL delivered loudness", "")
            return real(cmd, *a, **k)
        with patch.object(prefinal.subprocess, "run", side_effect=failing):
            result, out, _ = self.promote()
        self.assertIsNone(result)
        self.assertIn("what was copied is removed", out)
        self.assertEqual(self.published(), [])

    def test_never_over_a_delivery(self):
        self.make()
        self.out.mkdir(exist_ok=True)
        (self.out / f"{prefinal.final_base(self.project)}.mp4").write_bytes(b"x")
        result, out, _ = self.promote()
        self.assertIsNone(result)
        self.assertIn("refusing to overwrite", out)

    def test_only_1080p30(self):
        self.make()
        result, out, _ = self.promote(spec="4k30")
        self.assertIsNone(result)


class DeliverCandidate(Candidate):
    def test_candidate_needs_its_own_folder(self):
        a = argparse.Namespace(project=str(self.project), base="x", mode="final", picture=None, adopt_picture=False, stitched=str(self.picture), fps=None, resolution=None,
                               source_swap=[], candidate=True, out=str(self.out))
        self.refused("never out/", deliver.deliver, a)

    def test_without_candidate_the_record_is_still_required(self):
        shutil.rmtree(self.root / "approvals")
        a = argparse.Namespace(project=str(self.project), base="x", mode="final", picture=None, adopt_picture=False, stitched=str(self.picture), fps=None, resolution=None, source_swap=[])
        self.refused("no approval record", deliver.deliver, a)

    def test_accept_as_candidate_reads_no_record_and_otherwise_the_same(self):
        shutil.rmtree(self.root / "approvals")
        self.refused("no approval record", final.accept, self.project, self.picture)
        seen = final.accept(self.project, self.picture, candidate=True)
        self.assertIsNone(seen["approval"])
        self.assertEqual(seen["frames"], self.lock["total_frames"])
        write(self.project / "sound.json", {**sound.sheet_of(self.project), "empty_reason": "moved"})
        self.refused("old sound", final.accept, self.project, self.picture, candidate=True)

    def test_build_as_candidate_skips_only_the_record(self):
        shutil.rmtree(self.root / "approvals")
        self.refused("no approval record", final.build, self.project, "1080p30", 1)
        with patch.object(final, "renderer_for", return_value="final"), patch.object(final.renderer, "main", return_value=2):  # the render is not under test: the refusal before it is
            self.refused("the render stopped", final.build, self.project, "1080p30", 1, candidate=True)


class AutofinalHook(Candidate):
    def run_final(self):
        with patch.object(autofinal.look_player, "marker", return_value=None), patch.object(autofinal, "step", side_effect=RuntimeError("today's build ran")) as step:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                try:
                    autofinal._build(self.project, self.sha, "1080p30", authorized_inputs=None)
                except RuntimeError:
                    pass
        return step, out.getvalue()

    def test_switch_off_is_the_old_path(self):
        self.make()
        with patch.dict(os.environ, {prefinal.ENV: "0"}), patch.object(prefinal, "promote") as promote:
            step, _ = self.run_final()
        promote.assert_not_called()
        self.assertIn("final.py", " ".join(str(c) for c in step.call_args.args[0]))
        self.assertEqual(autofinal.status(self.project, self.sha)["stage"], "error")  # the stubbed build "failed": that is today's path running

    def test_default_is_on_and_0_turns_it_off(self):
        """On by default since 2026-11-29 [Chase: "Yes, turn both on"]."""
        self.assertTrue(prefinal.ENABLED)
        with patch.dict(os.environ):
            os.environ.pop(prefinal.ENV, None)
            self.assertTrue(prefinal.enabled())
            os.environ[prefinal.ENV] = "0"
            self.assertFalse(prefinal.enabled())

    def test_switch_on_with_no_candidate_falls_back(self):
        with patch.dict(os.environ, {prefinal.ENV: "1"}):
            step, out = self.run_final()
        step.assert_called_once()
        self.assertIn("prefinal: not used", out)

    def test_switch_on_with_a_good_candidate_delivers_it(self):
        self.make()
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "ROOT", self.work.parent):
            step, out = self.run_final()
        step.assert_not_called()
        s = autofinal.status(self.project, self.sha)
        self.assertEqual(s["stage"], "done", out)
        self.assertTrue(Path(s["file"]).is_file())

    def test_a_promote_that_raises_falls_back(self):
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "promote", side_effect=KeyError("x")):
            step, out = self.run_final()
        step.assert_called_once()


class NoteRounds(Candidate):
    def test_a_new_picture_throws_the_old_candidate_away(self):
        old = self.make()
        new = {**self.ident(), "picture_sha256": "b" * 64}
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "eligible", return_value=(new, None)), \
                patch.object(prefinal.review, "picture", return_value={"file_sha256": "b" * 64}), patch.object(prefinal.subprocess, "Popen") as popen:
            popen.return_value.pid = 4321
            quiet(prefinal.kick, self.project)
        self.assertFalse(old.exists())
        self.assertTrue((prefinal.folder_of(self.project) / prefinal.key_of(new)).is_dir())
        popen.assert_called_once()

    def test_a_new_sound_sheet_throws_it_away_too(self):
        old = self.make()
        new = {**self.ident(), "sound": {"sheet_sha256": "c" * 64, "cue_files": {}}}
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "eligible", return_value=(new, None)), \
                patch.object(prefinal.review, "picture", return_value={"file_sha256": self.sha}), patch.object(prefinal.subprocess, "Popen") as popen:
            popen.return_value.pid = 4321
            quiet(prefinal.kick, self.project)
        self.assertFalse(old.exists())

    def test_a_note_stops_the_builder_and_starts_nothing(self):
        folder = self.make()
        store.write_json(folder / prefinal.STATE, {**prefinal.state_of(folder), "stage": "build", "pid": 999})
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "eligible", return_value=(None, "notes are open on this picture")), \
                patch.object(prefinal.review, "picture", return_value={"file_sha256": self.sha}), patch.object(prefinal.store, "alive", return_value=True), \
                patch.object(prefinal, "is_builder", return_value=True), patch.object(prefinal, "kill_tree") as kill, patch.object(prefinal.subprocess, "Popen") as popen:
            quiet(prefinal.kick, self.project)
        kill.assert_called_once_with(999)
        popen.assert_not_called()
        self.assertEqual(prefinal.state_of(folder)["stage"], "stopped")

    def test_a_pid_that_is_not_a_builder_is_never_killed(self):
        folder = self.make()
        store.write_json(folder / prefinal.STATE, {**prefinal.state_of(folder), "stage": "build", "pid": 999})
        with patch.object(prefinal.store, "alive", return_value=True), patch.object(prefinal, "is_builder", return_value=False), patch.object(prefinal, "kill_tree") as kill:
            prefinal.stop(folder, "test")
        kill.assert_not_called()

    def test_a_failed_candidate_is_not_built_again_by_itself(self):
        folder = self.make()
        store.write_json(folder / prefinal.STATE, {**prefinal.state_of(folder), "stage": "failed"})
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "eligible", return_value=(self.ident(), None)), \
                patch.object(prefinal.review, "picture", return_value={"file_sha256": self.sha}), patch.object(prefinal.subprocess, "Popen") as popen:
            quiet(prefinal.kick, self.project)
        popen.assert_not_called()

    def test_the_final_running_leaves_the_candidate_alone(self):
        folder = self.make()
        with patch.dict(os.environ, {prefinal.ENV: "1"}), patch.object(prefinal, "eligible", return_value=(None, "the final itself is waiting")), \
                patch.object(prefinal.review, "picture", return_value={"file_sha256": self.sha}), patch.object(prefinal, "stop") as stop:
            quiet(prefinal.kick, self.project)
        stop.assert_not_called()
        self.assertEqual(prefinal.state_of(folder)["stage"], "ready")

    def test_off_does_nothing(self):
        with patch.dict(os.environ, {prefinal.ENV: "0"}), patch.object(prefinal, "eligible") as e:
            self.assertEqual(prefinal.kick(self.project), {"state": "off"})
        e.assert_not_called()


class Eligible(Candidate):
    def test_no_review_picture_no_candidate(self):
        ident, why = prefinal.eligible(self.project)
        self.assertIsNone(ident)
        self.assertIn("no review picture", why)

    def test_4k_is_never_built_early(self):
        write(self.home / "final.json", {"spec": "4k30"})
        ident, why = prefinal.eligible(self.project)
        self.assertIsNone(ident)
        self.assertIn("authorized_by", why)


class Lock(unittest.TestCase):
    """gpu_lock's yielding holder, in a lock folder of the test's own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(patch.stopall)
        patch.object(gpu_lock, "LOCK", Path(tmp.name) / ".gpu-lock").start()
        patch.object(gpu_lock, "WAITERS", Path(tmp.name) / ".gpu-lock-waiters").start()
        patch.object(prefinal, "GRACE", 0.6).start()
        patch.object(prefinal, "POLL", 0.1).start()
        self.sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(self.sleeper.kill)

    def hold(self, yields):
        gpu_lock.LOCK.mkdir(parents=True)
        (gpu_lock.LOCK / "owner.json").write_text(json.dumps({"who": "t", "pid": os.getpid(), "since": "now", **({"yields": True} if yields else {})}), encoding="utf8")

    def waiter_files(self):
        return list(gpu_lock.WAITERS.glob("*.json")) if gpu_lock.WAITERS.is_dir() else []

    def test_a_waiter_marks_itself_only_for_a_yielding_holder(self):
        self.hold(yields=False)
        t = threading.Thread(target=lambda: quiet(gpu_lock.take, "review render", 4242), daemon=True)
        t.start()
        time.sleep(1.5)
        self.assertEqual(self.waiter_files(), [])
        gpu_lock.release()
        t.join(10)
        self.assertFalse(t.is_alive())
        gpu_lock.release()
        self.hold(yields=True)
        t = threading.Thread(target=lambda: quiet(gpu_lock.take, "review render", 4243), daemon=True)
        t.start()
        time.sleep(1.5)
        self.assertEqual([p.name for p in self.waiter_files()], ["4243.json"])
        gpu_lock.release()
        t.join(5)
        self.assertFalse(t.is_alive(), "a waiter on a yielding holder looks again within a second")
        self.assertEqual(self.waiter_files(), [])
        self.assertEqual(gpu_lock.owner()["pid"], 4243)

    def test_nudge_does_nothing_without_a_yielding_holder(self):
        with gpu_lock.nudge("native beat"):
            self.assertEqual(self.waiter_files(), [])
        self.hold(yields=True)
        with gpu_lock.nudge("native beat"):
            self.assertEqual([p.name for p in self.waiter_files()], [f"{os.getpid()}.json"])
        self.assertEqual(self.waiter_files(), [])

    def test_the_candidate_never_takes_the_lock_while_someone_waits(self):
        gpu_lock.mark_waiting(self.sleeper.pid, "review render")
        ends = time.monotonic() + 2.5
        with patch.object(prefinal, "RECHECK", 0.5):
            took = prefinal.take_yielding("candidate", lambda: time.monotonic() < ends)
        self.assertFalse(took)
        self.assertFalse(gpu_lock.LOCK.exists())

    def test_the_candidate_takes_a_free_lock_after_the_grace_and_marks_it_yielding(self):
        started = time.monotonic()
        self.assertTrue(prefinal.take_yielding("candidate", lambda: True))
        self.assertGreaterEqual(time.monotonic() - started, 0.6)
        self.assertTrue(gpu_lock.owner()["yields"])
        prefinal.release_if(os.getpid())
        self.assertFalse(gpu_lock.LOCK.exists())

    def test_a_waiter_stops_the_step_at_once(self):
        log = Path(tempfile.mkdtemp()) / "candidate.log"
        threading.Timer(1.0, gpu_lock.mark_waiting, args=(self.sleeper.pid, "review render")).start()
        started = time.monotonic()
        verdict, _ = prefinal.run_step([sys.executable, "-c", "import time; time.sleep(60)"], log, lambda: True)
        self.assertEqual(verdict, "yielded")
        self.assertLess(time.monotonic() - started, 10)

    def test_a_stale_candidate_stops_its_step(self):
        log = Path(tempfile.mkdtemp()) / "candidate.log"
        with patch.object(prefinal, "RECHECK", 0.3):
            verdict, _ = prefinal.run_step([sys.executable, "-c", "import time; time.sleep(60)"], log, lambda: False)
        self.assertEqual(verdict, "stale")

    def test_a_step_that_fails_says_so(self):
        log = Path(tempfile.mkdtemp()) / "candidate.log"
        verdict, text = prefinal.run_step([sys.executable, "-c", "print('REFUSED: x'); raise SystemExit(2)"], log, lambda: True)
        self.assertEqual((verdict, text.strip()), ("failed", "REFUSED: x"))


if __name__ == "__main__":
    unittest.main()
