"""Local no-render tests for Prism Trial Reel drafts."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import trial_drafts as draft


def h(data):
    return hashlib.sha256(data.encode()).hexdigest()


class LocalPlans(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.main, self.other = self.root / "Looks", self.root / "Actions"
        self.main.mkdir()
        self.other.mkdir()
        self.out = self.root / "Draft"
        self.copy = "Keep this caption.\n\nOriginal line breaks 🎬"
        self.read = draft.ed.load
        self.save = draft.ed.write_json
        self.inspect = self.mock(draft.gv, "inspect", (1080, 1920, 989, "30/1"))
        self.audio = self.mock(draft.ed, "sound", h("voice"))
        def clip(folder, label, file, code):
            path = folder / file
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(code.encode())
            return dict(file=file, sha256=h(code), label=label, tint="#ccddee", caption="About " + label)
        main = []
        self.fixtures = []
        self.actions, self.proof = [], []
        for name in ("Original", "Frost", "Arcade", "Dusk", "Paper"):
            main.append(clip(self.main, name, name + ".mp4", name))
            group = dict(fps=30, seconds=989/30, width=432, audio=h("voice"), clock=h("words"), title="PC",
                         cues=[[0, "Begin"]], preview_sha256=h(name + "-preview"))
            self.fixtures.append(group)
            arms = [clip(self.other, action, name + "/" + action + ".mp4",
                         name if action == "Drag" else name + action) for action in ("Drag", "Fold", "Paste")]
            self.actions.append(dict(group, opening=dict(finish=name, start=44/30, study=False), tracks=arms))
            self.proof.append(dict(sets=["drag", "fold", "paste"], fps=30, frames=989, join=44,
                                    movies=[row["sha256"] for row in arms], finish=name.lower(), control=h(name),
                                    review=[dict(first=3), dict(first=3.5)]))
        self.doc = dict(group, tracks=main)
        self.write()

    def mock(self, module, name, value):
        p = patch.object(module, name, return_value=value)
        self.addCleanup(p.stop)
        return p.start()

    def write(self, single=False):
        self.save(self.main/"gallery.json", self.doc)
        self.save(self.other/"gallery.json", self.actions[-1] if single else dict(self.actions[0], finishes=self.actions))
        self.save(self.other/"opening-check.json", self.proof[-1] if single else dict(self.proof[0], finishes=self.proof))

    def plan(self, *advanced):
        return draft.collect(self.main, self.copy, self.other if advanced else None, advanced)

    def test_control_only(self):
        data = self.plan()
        self.assertEqual(set(data), {draft.LOOKS, draft.LOG})
        self.assertEqual(len(data[draft.LOOKS]), 5)
        for row in data[draft.LOOKS]:
            self.assertEqual(set(row), {"video", "caption", "trial"})
            self.assertEqual(row["trial"], "auto")
            self.assertEqual(row["caption"], self.copy)
            self.assertTrue(Path(row["video"]).is_absolute())

    def test_two_selected_finishes(self):
        data = self.plan("paper", "DUSK")
        log = data[draft.LOG]
        self.assertEqual(log["control"], "Drag")
        self.assertEqual([(v["finish"], v["action"]) for v in log["entries"][5:]],
                         [("Paper", "Paste"), ("Dusk", "Fold"), ("Dusk", "Paste"), ("Paper", "Fold")])
        self.assertEqual(len(set(z["sha256"] for z in log["entries"])), 9)

    def test_single_finish(self):
        self.write(single=True)
        self.assertEqual(len(self.plan("Paper")[draft.ACTIONS]), 2)

    def test_full_set_without_duplicate_controls(self):
        data = self.plan(*(x["label"] for x in self.doc["tracks"]))
        self.assertEqual(len(data[draft.ACTIONS]), 10)
        self.assertEqual(len(set(r["sha256"] for r in data[draft.LOG]["entries"])), 15)

    def test_multiple_finish_choices(self):
        for first in self.doc["tracks"]:
            for other in self.doc["tracks"]:
                if other != first:
                    rows = self.plan(first["label"], other["label"])[draft.ACTIONS]
                    self.assertEqual(len({r["video"] for r in rows}), 4)

    def test_round_trip_and_no_overwrite(self):
        data = self.plan("Frost", "Arcade")
        draft.write_folder(self.out, data)
        self.assertEqual(draft.verify(self.out), data)
        with self.assertRaises(FileExistsError):
            draft.write_folder(self.out, data)

    def test_caption_change(self):
        draft.write_folder(self.out, self.plan())
        (self.out/draft.COPY).write_text("Different copy")
        with self.assertRaises(ValueError):
            draft.verify(self.out)

    def test_caption_drift_even_if_text_and_rows_match(self):
        draft.write_folder(self.out, self.plan("Frost"))
        (self.out/draft.COPY).write_text("Other copy")
        for name in (draft.LOOKS, draft.ACTIONS):
            data = self.read(self.out/name)
            for row in data:
                row["caption"] = "Other copy"
            self.save(self.out/name, data)
        with self.assertRaisesRegex(ValueError, "Checks"):
            draft.verify(self.out)

    def test_public_flag_change(self):
        draft.write_folder(self.out, self.plan("Paper"))
        path = self.out/draft.ACTIONS
        data = self.read(path)
        data[0]["trial"] = "off"
        self.save(path, data)
        with self.assertRaises(ValueError):
            draft.verify(self.out)

    def test_detect_stale_followups(self):
        draft.write_folder(self.out, self.plan())
        self.save(self.out/draft.ACTIONS, [])
        with self.assertRaises(ValueError):
            draft.verify(self.out)

    def test_changed_file(self):
        (self.other/"Paper/Fold.mp4").write_bytes(b"other recording")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.plan("Paper")

    def test_wrong_control(self):
        p = self.other / "Paper/Drag.mp4"
        p.write_bytes(b"Different cut")
        self.actions[-1]["tracks"][0]["sha256"] = self.proof[-1]["control"] = self.proof[-1]["movies"][0] = h("Different cut")
        self.write()
        with self.assertRaisesRegex(ValueError, "control differs"):
            self.plan("Paper")

    def test_excerpts(self):
        self.actions[-1]["opening"]["study"] = True
        self.write(single=True)
        with self.assertRaisesRegex(ValueError, "full edits"):
            self.plan("Paper")

    def test_join_or_check_changed(self):
        for field, value in (("join", 43), ("movies", []), ("review", []), ("frames", 9891)):
            old = self.proof[-1][field]
            self.proof[-1][field] = value
            self.write(single=True)
            with self.assertRaises(ValueError):
                self.plan("Paper")
            self.proof[-1][field] = old

    def test_clock_change(self):
        self.actions[-1]["clock"] = h("other words")
        self.write(single=True)
        with self.assertRaisesRegex(ValueError, "timebase"):
            self.plan("Paper")

    def test_speech(self):
        self.audio.return_value = h("another mix")
        with self.assertRaisesRegex(ValueError, "voice"):
            self.plan()

    def test_wrong_duration(self):
        self.inspect.return_value = (1080, 1920, 1024, "30/1")
        with self.assertRaisesRegex(ValueError, "duration"):
            self.plan()

    def test_no_new_look_or_duplicate(self):
        for choices in [("Pink",), ("Frost", "frost")]:
            with self.assertRaises(ValueError):
                self.plan(*choices)

    def test_no_empty_caption(self):
        with self.assertRaises(ValueError):
            draft.collect(self.main, "\n ")

    def test_no_paths_outside_the_gallery(self):
        for value in ("../other.mp4", "D:/movie.mp4", "/file.mp4", "https://example.com/p.mp4", "d/../../f.mp4"):
            self.doc["tracks"][0]["file"] = value
            self.write()
            with self.assertRaisesRegex(ValueError, "individual MP4"):
                self.plan()

    def test_60fps(self):
        self.inspect.return_value = (1080, 1920, 1978, "60/1")
        self.doc["fps"] = self.actions[-1]["fps"] = self.proof[-1]["fps"] = 60
        self.proof[-1].update(join=88, frames=1978)
        self.write(single=True)
        report = self.plan("Paper")[draft.LOG]
        self.assertEqual((report["fps"], report["frames"], report["join"]), (60, 1978, 88))


if __name__ == "__main__":
    unittest.main()
