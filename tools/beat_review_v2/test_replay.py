"""Read-only Edit Replay contract. Run with python -B tools/beat_review_v2/test_replay.py."""
from contextlib import contextmanager
import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.dont_write_bytecode = True
from tools import edit_evidence as proof, review_server
from tools.beat_review_v2 import server
from tools.beat_review_v2.replay import service, build

MEDIA = b"approved master bytes"
SHA = hashlib.sha256(MEDIA).hexdigest()
TAG = SHA[:16]


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def wait_for(fn, timeout=5):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        phase = fn()
        if phase not in ("preparing", "waiting"):
            return phase
        time.sleep(.02)
    raise AssertionError("Replay worker did not finish")


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        switch = patch.dict(os.environ, {"CLAUDE_EDIT_REPLAY": "1", "CLAUDE_EDIT_HASH_PROOFS": "0"})
        switch.start()
        self.addCleanup(switch.stop)
        root = Path(self.tmp.name).resolve()
        self.home = root/"work"/"sample"
        self.p = self.home/"v2"/"editorial"
        self.p.mkdir(parents=True)
        self.appr = self.home/"beat"/"approvals"
        self.rec = self.appr/f"final-{TAG}.json"
        self.file = root/"out"/"sample_editorial_final.mp4"
        self.file.parent.mkdir()
        self.file.write_bytes(MEDIA)
        self.pic = dict(file_sha256=SHA, lock_revision="lock1", composition_rev="comp1")
        self.review = dict(self.pic, status="PASS", stitched="review-"+TAG)
        save(self.home/"beat"/"current.json", {"review": self.review})
        save(self.appr/"active.json", self.pic)
        self.decision = dict(approved_file_sha256=SHA, lock_revision="lock1",
                             composition_rev="comp1", result="APPROVED")
        save(self.appr/(TAG+".json"), self.decision)
        self.receipt = dict(schema=3, stage="done", spec="1080p30", file=str(self.file),
                            inputs=dict(self.pic, style="editorial", spec="1080p30"),
                            output=proof.output_record(self.file))
        save(self.rec, self.receipt)
        self.view = dict(approval=dict(state="approved", record=self.decision, next=None,
                                       final=self.receipt, kind="kit"), picture=self.pic, notes=[])
        self.player = service.Replay(self.p, self)

    def state(self, project):
        self.assertEqual(project, self.p)
        return self.view

    def result(self):
        return wait_for(lambda: self.player.job["phase"])

    def test_replay_assets_ship_with_the_player(self):
        folder = Path(service.__file__).parent
        for filename in ("build.m4a", "build-levels.json", "mark.txt", "index.html",
                         *service.STATIC, *(name + ".js" for name in service.JS)):
            self.assertGreater((folder / filename).stat().st_size, 0, filename)
        player = (folder.parent / "index.html").read_text(encoding="utf-8")
        self.assertIn("edit-replay/bridge.js", player)
        self.assertIn("syncHighlights()", player)

    def test_requires_matching_active_approval(self):
        self.assertEqual(self.player.status(SHA)["phase"], "available")
        self.assertIsNone(self.player.job)
        self.assertEqual(self.player.status("b"*64, True)["phase"], "unavailable")
        save(self.appr/f"running-{TAG}.json", {"stage":"checking"})
        self.assertIsNone(self.player.current(SHA))
        (self.appr/f"running-{TAG}.json").unlink()
        save(self.appr/"active.json", dict(self.pic, composition_rev="another"))
        self.assertIsNone(self.player.current(SHA))
        save(self.appr/"active.json", self.pic)
        save(self.appr/(TAG+".json"), dict(self.decision, result="PICTURE_OK"))
        self.assertIsNone(self.player.current(SHA))

    def test_rejects_intermediate_or_wrong_receipts(self):
        for change in [dict(stage="building"), dict(stage="after sound"), dict(stage="error"),
                       dict(schema=2), dict(output={}), dict(file="other_edit_final.mp4"),
                       dict(inputs=dict(self.receipt["inputs"], lock_revision="changed")),
                       dict(inputs=dict(self.receipt["inputs"], style="different"))]:
            with self.subTest(change=change):
                save(self.rec, dict(self.receipt, **change))
                self.assertEqual(self.player.status(SHA, True)["phase"], "unavailable")
        self.assertIsNone(self.player.job)

    def test_stale_picture_and_pilot_are_ineligible(self):
        other = self.home/"beat"/"last_attempt.json"
        save(other, {"review":dict(self.review, status="FAIL")})
        self.assertIsNone(self.player.current(SHA))
        other.unlink()
        save(self.p/"longform.json", {})
        self.assertIsNone(self.player.current(SHA))

    def test_archive_requires_exact_approved_picture_and_only_missing_stem(self):
        save(self.p/"engine.json", {"spec":"video.py"})
        (self.p/"video.py").write_text("raise RuntimeError('must never execute')")
        self.receipt["inputs"] = dict(proof.inputs(self.p,SHA,"1080p30"),cue_stem="d"*64)
        save(self.rec,self.receipt)
        self.assertEqual(service.verify(self.p,self.player.current(SHA)), "archive")
        (self.p/"sound.txt").write_text("different")
        with self.assertRaises(ValueError):
            service.verify(self.p,self.player.current(SHA))
        (self.p/"sound.txt").unlink()
        self.file.write_bytes(b"x"*len(MEDIA))
        with self.assertRaises(ValueError):
            service.verify(self.p,self.player.current(SHA))

    def test_changed_master_rejected_even_if_size_and_mtime_match(self):
        st = self.file.stat()
        good = self.player.current(SHA)
        self.assertEqual(service.verify(self.p,good),"current")
        self.file.write_bytes(b"x"*len(MEDIA))
        os.utime(self.file,ns=(st.st_atime_ns,st.st_mtime_ns))
        modified = self.player.current(SHA)
        self.assertNotEqual(good["key"],modified["key"])
        with self.assertRaises(ValueError):
            service.verify(self.p,modified)

    def test_prepare_once_and_invalidate_on_sound_change(self):
        before = {f:f.read_bytes() for f in self.home.rglob("*") if f.is_file()}
        with patch.object(build, "prepare", return_value=(b"{}", b"montage")) as create:
            statuses = [self.player.status(SHA, True) for _ in range(10)]
            self.assertEqual(self.result(),"ready")
            self.assertEqual(create.call_count,1)
            ready = self.player.status(SHA)
            self.assertEqual(ready["access"],"current")
            self.assertTrue(all(r["key"]==ready["key"] for r in statuses))
            self.assertIsNotNone(self.player.asset(ready["key"]))
        self.assertEqual(before, {f:f.read_bytes() for f in self.home.rglob("*") if f.is_file()})
        save(self.p/"sound.json", {"cues":[]})
        self.assertIsNone(self.player.asset(ready["key"]))
        self.assertEqual(self.player.status(SHA)["phase"],"available")

    def test_revision_changed_while_preparing(self):
        def alter(*_):
            save(self.appr/"active.json",{})
            return b"{}", b"montage"
        with patch.object(build,"prepare",side_effect=alter), self.assertLogs(service.LOG, level="ERROR"):
            self.player.status(SHA,True)
            self.assertEqual(self.result(),"error")
        self.assertIsNone(self.player.asset(self.player.job["delivery"]["key"]))

    def test_failure_does_not_loop_or_change_the_approval(self):
        self.view["approval"]["next"] = "sound_ok"
        with patch.object(build,"prepare",return_value=(b"{}",b"montage")) as create:
            with self.assertLogs(service.LOG, level="ERROR"):
                self.player.status(SHA, True)
                self.assertEqual(self.result(),"error")
            self.view["approval"]["next"] = None
            self.assertEqual(self.player.status(SHA,True)["phase"],"error")
            self.assertFalse(create.called)
            self.player.job["failed"] -= 2
            self.player.status(SHA,True,True)
            self.assertEqual(self.result(),"ready")
        self.assertEqual(proof.object_at(self.appr/(TAG+".json")),self.decision)

    @contextmanager
    def serve(self):
        handler = server.make_handler(self.p, api=self)
        srv = ThreadingHTTPServer(("127.0.0.1",0), handler)
        info = dict(kind="player",project="sample",session="only-this-session",directory=str(self.p),
                    port=srv.server_port, pid=os.getpid(), options={"version":2})
        srv.RequestHandlerClass = review_server._scoped(handler, info)
        thread = threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            yield review_server._url(info)
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join()

    def test_scoped_http_and_range_playback(self):
        with self.serve() as root, patch.object(build,"prepare",return_value=(b'{"title":"Demo"}',b"preview")):
            url = root+"edit-replay/"
            def get(path,**headers):
                with urlopen(Request(url+path,headers=headers),timeout=5) as r:
                    return r.status, r.read()
            self.assertIn(b"EditReplay",get("bridge.js")[1])
            self.assertIn(b"function createShow",get("renderer.js")[1])
            self.assertIn(b"@font-face",get("editor.css")[1])
            self.assertEqual(get("fonts/inter-600.woff2")[0],200)
            status = "status/"+SHA
            ready = json.loads(get(status+"?prepare=1")[1])
            self.assertEqual(wait_for(lambda:json.loads(get(status)[1])["phase"]), "ready")
            key = ready["key"]+"/"
            self.assertIn(b"../player.js",get(key+"index.html")[1])
            self.assertEqual(get(key+"intro.mp4")[1],b"preview")
            self.assertEqual(get(key+"master.mp4",Range="bytes=1-5"), (206,MEDIA[1:6]))
            self.assertEqual(json.loads(get(key+"project.json")[1]),{"title":"Demo"})
            for path in ("service.py","fonts/../build.py","a"*64+"/master.mp4",key+"review.json"):
                with self.assertRaises(HTTPError):
                    get(path)
            with self.assertRaises(HTTPError) as expired:
                urlopen(url.replace("only-this-session","wrong-session")+"bridge.js",timeout=5)
            self.assertEqual(expired.exception.code,410)
            save(self.appr/"active.json",{})
            with self.assertRaises(HTTPError) as revoked:
                get(key+"master.mp4")
            self.assertEqual(revoked.exception.code,410)
            with patch.dict(os.environ, {"CLAUDE_EDIT_REPLAY":"0"}):
                self.assertEqual(get("bridge.js")[1],b"")
                with self.assertRaises(HTTPError):
                    get(status)

    def test_scene_metadata_and_optional_timing(self):
        beats=[dict(id="b01",start_frame=0,end_frame=20,script="First beat"),
               dict(id="b02",start_frame=20,end_frame=50,script="Last beat")]
        data=build.scene_list(self.home,{"beats":beats},50,25)
        self.assertEqual([x["start"] for x in data],[0,.8])
        self.assertEqual(build.cue_map(self.p,self.home,50,25),([],[],False))
        self.assertEqual(build.camera(self.home,2,25),([[0,2]],2))
        beats[1]["start_frame"]=10
        with self.assertRaises(ValueError):
            build.scene_list(self.home,{"beats":beats},50,25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
