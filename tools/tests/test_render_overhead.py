"""The render's fixed overhead: tools/beat_render/run.py's CLAUDE_EDIT_RENDER_OVERLAP, CLAUDE_EDIT_LOCK_TAIL and CLAUDE_EDIT_RENDER_LPT, and gpu_lock.Hold.

No browser and no render: the checks and captures are stand-ins that record when they ran and whether this run held the lock then.
The lock is a folder of the test's own.

  python -m pytest tools/tests/test_render_overhead.py -q
"""
import json, os, random, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "beat_render")]
import gpu_lock
import run as renderer

SWITCHES = ("CLAUDE_EDIT_RENDER_OVERLAP", "CLAUDE_EDIT_LOCK_TAIL", "CLAUDE_EDIT_RENDER_LPT")


def old_assign(beats, workers):
    """run.assign as it was before the switches, word for word."""
    slots = [[] for _ in range(workers)]
    loads = [0] * workers
    for b in sorted(beats, key=lambda x: x["start_frame"]):
        i = loads.index(min(loads))
        slots[i].append(b)
        loads[i] += b["end_frame"] - b["start_frame"]
    return [s for s in slots if s]


def beats_of(lengths):
    out, at = [], 0
    for i, n in enumerate(lengths):
        out.append({"beat_id": f"b{i + 1:02d}", "start_frame": at, "end_frame": at + n})
        at += n
    return out


class LockFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.patches = [patch.object(gpu_lock, "LOCK", Path(tmp.name) / ".gpu-lock"), patch.object(gpu_lock, "WAITERS", Path(tmp.name) / ".gpu-lock-waiters")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        env = patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(gpu_lock.ENV, None)

    def mine(self):
        o = gpu_lock.owner()
        return bool(o and o.get("pid") == os.getpid())


class Hold(LockFolder):
    def test_take_and_release_leave_the_folder_as_held_does(self):
        with gpu_lock.scoped("review draft t") as hold:
            self.assertTrue(self.mine())
            self.assertEqual(os.environ.get(gpu_lock.ENV), str(os.getpid()))
            hold.release("source check")
            self.assertFalse(gpu_lock.LOCK.exists())
            self.assertIsNone(os.environ.get(gpu_lock.ENV))
            hold.take()
            self.assertTrue(self.mine())
        self.assertFalse(gpu_lock.LOCK.exists())
        rec = hold.record()
        self.assertEqual((rec["takes"], rec["released_early_at"], rec["outer"]), (2, ["source check"], False))

    def test_release_never_removes_someone_elses_lock(self):
        hold = gpu_lock.Hold("t")
        hold.take()
        (gpu_lock.LOCK / "owner.json").write_text(json.dumps({"who": "other", "pid": 4242, "since": "now"}), encoding="utf8")  # a holder that cleared us as stale
        hold.release()
        self.assertEqual(gpu_lock.owner()["pid"], 4242)
        gpu_lock.release()

    def test_under_an_outer_holder_it_does_nothing(self):
        os.environ[gpu_lock.ENV] = "1"
        with gpu_lock.scoped("t") as hold:
            self.assertTrue(hold.outer)
            self.assertFalse(gpu_lock.LOCK.exists())
            hold.release()
            hold.take()
            self.assertFalse(gpu_lock.LOCK.exists())
        self.assertEqual(os.environ.get(gpu_lock.ENV), "1")

    def test_taking_it_again_waits_for_whoever_took_it_meanwhile(self):
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(sleeper.kill)
        hold = gpu_lock.Hold("t")
        hold.take()
        hold.release()
        gpu_lock.LOCK.mkdir(parents=True)
        (gpu_lock.LOCK / "owner.json").write_text(json.dumps({"who": "next render", "pid": sleeper.pid, "since": "now", "yields": True}), encoding="utf8")
        got = threading.Event()
        threading.Thread(target=lambda: (hold.take(), got.set()), daemon=True).start()
        time.sleep(1.2)
        self.assertFalse(got.is_set(), "it must wait its turn")
        self.assertTrue((gpu_lock.WAITERS / f"{os.getpid()}.json").is_file(), "a yielding holder sees it wait, as with gpu_lock.take")
        gpu_lock.release()
        self.assertTrue(got.wait(5))
        self.assertTrue(self.mine())
        hold.release()


class Fake(renderer.Run):
    """A Run with no project: only what run_checks and recheck_references touch."""

    def __init__(self, log, hold=None, source_s=0.6, output_s=0.6):
        self.log, self.hold, self.side = log, hold, []
        self.source_s, self.output_s = source_s, output_s
        self.beats = {"b01": {"beat_id": "b01", "start_frame": 0, "end_frame": 10}}
        self.root = Path(tempfile.mkdtemp())
        self.audit_job = self.bed_job = None

    def held_now(self):
        o = gpu_lock.owner()
        return bool(o and o.get("pid") == os.getpid())

    def source_check(self, picture, beats):
        self.log.append(("source start", time.monotonic(), self.held_now()))
        time.sleep(self.source_s)
        self.log.append(("source end", time.monotonic(), self.held_now()))
        return "PASS", True

    def output_check(self, picture):
        self.log.append(("output start", time.monotonic(), self.held_now()))
        time.sleep(self.output_s)
        self.log.append(("output end", time.monotonic(), self.held_now()))
        return "UNVERIFIED", True

    def recapture(self, tmp, beats, extra, name):
        self.log.append(("recapture", time.monotonic(), self.held_now()))

    def forget_refs(self, beat):
        pass

    def ref_jobs(self, beats, extra=None):
        return []


def at(log, name):
    return next(row for row in log if row[0] == name)


class Checks(LockFolder):
    def test_off_is_source_then_output_with_no_hold(self):
        log = []
        with patch.object(renderer, "OVERLAP", False):
            self.assertEqual(Fake(log).run_checks("p.mp4", ["b01"]), ({"source": "PASS", "output": "UNVERIFIED"}, []))
        self.assertEqual([r[0] for r in log], ["source start", "source end", "output start", "output end"])

    def test_lock_tail_lets_go_after_the_source_check_only(self):
        log = []
        with gpu_lock.scoped("t") as hold, patch.object(renderer, "OVERLAP", False):
            result = Fake(log, hold).run_checks("p.mp4", ["b01"])
        self.assertEqual(result, ({"source": "PASS", "output": "UNVERIFIED"}, []))
        self.assertTrue(at(log, "source start")[2] and at(log, "source end")[2], "the browser check runs under the lock")
        self.assertFalse(at(log, "output start")[2], "the CPU check runs after it is given back")
        self.assertEqual(hold.record()["released_early_at"], ["source check"])

    def test_overlap_runs_both_at_once_and_lets_go_when_the_source_check_ends(self):
        log = []
        with gpu_lock.scoped("t") as hold, patch.object(renderer, "OVERLAP", True):
            started = time.monotonic()
            result = Fake(log, hold, source_s=0.5, output_s=1.5).run_checks("p.mp4", ["b01"])
            wall = time.monotonic() - started
        self.assertEqual(result, ({"source": "PASS", "output": "UNVERIFIED"}, []))
        self.assertLess(at(log, "output start")[1], at(log, "source end")[1], "side by side")
        self.assertLess(wall, 1.9)
        self.assertTrue(at(log, "source end")[2])
        self.assertFalse(at(log, "output end")[2], "the lock went with the source check")

    def test_overlap_alone_keeps_the_lock_to_the_end(self):
        log = []
        with patch.object(renderer, "OVERLAP", True):
            fake = Fake(log)
            self.assertEqual(fake.run_checks("p.mp4", ["b01"])[0], {"source": "PASS", "output": "UNVERIFIED"})

    def test_a_recheck_takes_the_lock_again_for_its_capture_only(self):
        log = []
        root = Path(tempfile.mkdtemp())
        rev, sha = "r" * 16, "s" * 16
        (root / "checks" / rev).mkdir(parents=True)
        (root / "checks" / rev / f"output-{sha}.json").write_text(json.dumps({"checks": {"O5": {"failed_beats": ["b01"]}}}), encoding="utf8")
        with gpu_lock.scoped("t") as hold:
            fake = Fake(log, hold, output_s=0.05)
            fake.root = root
            hold.release("source check")
            change = {"checks": {"source": "PASS", "output": "FAIL"}, "checks_unfinished": [], "rendered": []}
            fake.recheck_references(change, {"composition_rev": rev + "x", "file_sha256": sha + "y"}, "p.mp4", root)
            self.assertFalse(self.mine())
        self.assertTrue(at(log, "recapture")[2], "a capture runs under the lock")
        self.assertFalse(at(log, "output start")[2])
        self.assertEqual(hold.record()["takes"], 2)

    def test_an_exception_beside_the_main_line_comes_back_at_its_result(self):
        class Boom(Fake):
            def output_check(self, picture):
                raise RuntimeError("decode failed")
        with patch.object(renderer, "OVERLAP", True):
            with self.assertRaises(RuntimeError):
                Boom([]).run_checks("p.mp4", ["b01"])


class Assign(unittest.TestCase):
    def test_off_is_the_old_assignment_exactly(self):
        rng = random.Random(7)
        with patch.object(renderer, "LPT", False):
            for _ in range(300):
                beats = beats_of([rng.randint(20, 400) for _ in range(rng.randint(1, 30))])
                rng.shuffle(beats)
                for workers in (1, 2, 4, 6):
                    self.assertEqual(renderer.assign(beats, workers), old_assign(beats, workers))

    def test_lpt_gives_each_beat_once_in_time_order_per_worker(self):
        rng = random.Random(11)
        with patch.object(renderer, "LPT", True):
            for _ in range(300):
                beats = beats_of([rng.randint(20, 400) for _ in range(rng.randint(1, 30))])
                for workers in (1, 2, 4):
                    slots = renderer.assign(beats, workers)
                    self.assertEqual(sorted(b["beat_id"] for s in slots for b in s), sorted(b["beat_id"] for b in beats))
                    for s in slots:
                        self.assertEqual(s, sorted(s, key=lambda b: b["start_frame"]))

    def test_lpt_evens_out_a_real_short(self):
        # a 1127 short's beats: in time order the busiest worker got 732 frames and walled 55 s while another took 44 s
        lengths = [152, 62, 115, 288, 181, 198, 206, 156, 98, 101, 218, 133, 40, 150, 219, 213]
        load = lambda slots: max(sum(b["end_frame"] - b["start_frame"] for b in s) for s in slots)
        with patch.object(renderer, "LPT", False):
            before = load(renderer.assign(beats_of(lengths), 4))
        with patch.object(renderer, "LPT", True):
            after = load(renderer.assign(beats_of(lengths), 4))
        self.assertEqual(before, 732)
        self.assertLess(after, 660)


class Switches(LockFolder):
    def test_defaults(self):
        """Since 2026-11-29 [Chase: "Yes, turn them on"] the overlap and the lock tail are on by default on Windows (off elsewhere unless set
        to 1), and 0 turns them off; longest-first stays off."""
        env = {k: v for k, v in os.environ.items() if k not in SWITCHES}
        code = "import run; print(run.OVERLAP, run.LOCK_TAIL, run.LPT)"
        out = subprocess.run([sys.executable, "-c", code], cwd=TOOLS / "beat_render", env=env, capture_output=True, text=True)
        on = str(sys.platform == "win32")
        self.assertEqual(out.stdout.strip(), f"{on} {on} False", out.stderr)
        out = subprocess.run([sys.executable, "-c", code], cwd=TOOLS / "beat_render", env={**env, **{k: "0" for k in SWITCHES}}, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "False False False", out.stderr)
        out = subprocess.run([sys.executable, "-c", code], cwd=TOOLS / "beat_render", env={**env, **{k: "1" for k in SWITCHES}}, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "True True True", out.stderr)

    def test_off_takes_the_lock_with_held_as_before(self):
        seen = []

        class Stop(Exception):
            pass

        real = renderer.Run

        def fake_run(args):
            r = real.__new__(real)
            r.root, r.hold = Path("x/beat"), None
            return r

        def fake_locked(run, args, started):
            seen.append(run.hold)
            return 0

        for tail, want in ((False, "held"), (True, "scoped")):
            used = []
            with patch.object(renderer, "LOCK_TAIL", tail), patch.object(renderer, "Run", side_effect=fake_run), patch.object(renderer, "locked_main", side_effect=fake_locked), \
                    patch.object(gpu_lock, "held", wraps=gpu_lock.held) as held, patch.object(gpu_lock, "scoped", wraps=gpu_lock.scoped) as scoped, \
                    patch.object(gpu_lock, "take"), patch.object(gpu_lock, "release"), patch.dict(os.environ, {}, clear=False):
                os.environ.pop(gpu_lock.ENV, None)
                renderer.main(["draft", "p"])
                used = ["held" if held.called else None, "scoped" if scoped.called else None]
            self.assertIn(want, used)
            if not tail:
                self.assertFalse(scoped.called)
                self.assertIsNone(seen[-1])
            else:
                self.assertIsInstance(seen[-1], gpu_lock.Hold)


if __name__ == "__main__":
    unittest.main()
