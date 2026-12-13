"""Regression tests exercising real loopback servers in isolated project folders.

No production projects, network services, or existing review listeners are used.
Run with python -B -m pytest tools/tests/test_review_sessions.py.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
import wave

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "beat_review")]
import review
from tools import review_server as sessions
from tools.beat_review import server as player1
from tools.beat_review_v2 import server as player2
from tools.beat_review_v2.test_server import FakeAPI, SHA, SHEET
from tools.cut_review import server as cut


@pytest.fixture
def home():
    with tempfile.TemporaryDirectory(prefix="review-test-") as d:
        yield Path(d)


def project(home, name="This-run", style="editorial"):
    path = home / name / "v2" / style
    path.mkdir(parents=True)
    return path


def make_player(directory, media=b"review picture", version=2):
    video = directory.parents[1] / "beat" / "stitched" / ("review-" + SHA[:16]) / "review.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(media)
    api = FakeAPI(video, directory / "still.jpg")
    api.data["beats"][0].update(start=0, end=2, changed=False)
    api.data["approvable"] = True
    api.data["approval"].update(kind="look", next="picture_ok")
    server = player2 if version == 2 else player1
    return api, lambda: server.make_handler(directory, api=api)


def make_cut(home, name="This-run", media=b"small camera"):
    raw = home / name / "raw"
    raw.mkdir(parents=True)
    # Prebuilt preview. core.videos will reuse it, without touching the GPU.
    source = raw / "camera.mp4"
    source.write_bytes(media)
    from tools.cut_review import core
    out = raw / "review_cam_0.mp4"
    out.write_bytes(media)
    core.write_json(str(out) + ".json", core.video_record(source, out))
    take = dict(path=str(source), start=0, start_frame=0, frames=60, dur=2)
    for key, data in dict(session=dict(fps=30, frames=60, files=[take]),
                          edl=dict(fps=30, keeps=[[0, 60]]), words=[["word", 0.2, 0.4]],
                          cut_words=[["word", 0.2, 0.4, 0]], cuts=[]).items():
        (raw / (key + ".json")).write_text(json.dumps(data), encoding="utf-8")
    with wave.open(str(raw / "a48.wav"), "wb") as audio:
        audio.setparams((2, 2, 48000, 0, "NONE", ""))
        audio.writeframes(b"\x00" * (2 * 48000 * 4))
    return raw


@contextmanager
def cut_server(raw):
    review = cut.Review(raw, render=False, draft=False, show=False)
    try:
        with sessions.launch("cut", raw, lambda: cut.make_handler(review), port=0) as server:
            yield server
    finally:
        review.close()
        review.A._mmap.close()


def http(server, path="", body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", server.info["port"], timeout=3)
    route = path if path.startswith("/") else urlsplit(server.url).path + path
    origin = "http://127.0.0.1:" + str(server.info["port"])
    try:
        hdr = {"Origin": origin, "Content-Type": "application/json", **(headers or {})}
        conn.request("POST" if body is not None else "GET", route, None if body is None else json.dumps(body), hdr)
        with conn.getresponse() as response:
            data = response.read()
            if response.headers.get_content_type() == "application/json":
                data = json.loads(data)
            return response.status, data
    finally:
        conn.close()


def test_project_isolation_collision_and_reconnect(home):
    a, b = project(home, "first-cut"), project(home, "second-cut")
    _, make_a = make_player(a)
    api_b, make_b = make_player(b)
    with sessions.launch("player", a, make_a, port=0) as first:
        # An occupied port fails BEFORE any side effects (preparation, indexing, etc).
        with pytest.raises(RuntimeError, match="reserve review port"):
            with sessions.launch("player", b, lambda: pytest.fail("should not initialize"), port=first.info["port"]):
                pytest.fail("occupied port was shared")
        with sessions.launch("player", b, make_b, port=0) as second:
            assert first.info["port"] != second.info["port"]
            for srv, directory in ((first, a), (second, b)):
                assert http(srv, "api/state")[1]["project"] == directory.parents[1].name
                assert sessions.active_review("player", directory) == srv.info
                assert http(srv, "/api/state")[0] == 410
                assert http(srv, urlsplit(srv.url).path.rstrip("/") + "?skin=wide")[0] == 307
            with sessions.launch("player", b, lambda: pytest.fail("should reuse"), port=0) as duplicate:
                assert duplicate.url == second.url and duplicate.worker is None
            with pytest.raises(RuntimeError, match="different settings"):
                with sessions.launch("player", b, make_b, port=0, options={"other": True}):
                    pytest.fail("settings ignored")
            stale = urlsplit(first.url).path
            for route in ("", "api/state", "media/picture/" + SHA[:16] + ".mp4"):
                assert http(second, stale + route)[0] == 410
            for path in ("notes", "drop_note", "approve", "waive", "go_back", "reconcile",
                         "native", "sound-preview", "sound/close"):
                assert http(second, stale + "api/" + path, {})[0] == 410
            assert not api_b.calls
            assert http(second, "api/notes", {"text": "Wrong"}, {"Origin": first.url})[0] == 403
            assert http(second, "identity", headers={"Host": "other.local:1234"})[0] == 403
        assert sessions.active_review("player", b) is None
        assert sessions.active_review("player", a) == first.info
    # A replacement of the same project must reject the earlier tab, even on port reuse.
    with sessions.launch("player", a, make_a, port=0) as reopened:
        assert http(reopened, urlsplit(first.url).path + "api/notes", {})[0] == 410


def test_rejected_posts_with_split_bodies_return_complete_errors(home):
    """Windows can abort the response if a handler exits before consuming the upload."""
    directory = project(home)
    api, make = make_player(directory)
    with sessions.launch("player", directory, make, port=0) as server:
        host = urlsplit(server.url).netloc
        live = urlsplit(server.url).path + "api/notes"
        body = json.dumps({"text": "A" * 16384}).encode()
        for _ in range(4):
            for path, request_host, origin, code, message in [
                ("/review/stale/older/api/notes", host, "http://" + host, 410, sessions.EXPIRED),
                (live, host, "http://localhost:1234", 403, "Reload the local review page."),
                (live, "other.local:1234", "http://" + host, 403, "Local requests only."),
            ]:
                conn = HTTPConnection("127.0.0.1", server.info["port"], timeout=3)
                try:
                    conn.putrequest("POST", path, skip_host=True)
                    conn.putheader("Host", request_host)
                    conn.putheader("Origin", origin)
                    conn.putheader("Content-Length", str(len(body)))
                    conn.endheaders(body[:10])
                    time.sleep(0.005)  # ensure the next chunk arrives separately
                    conn.send(body[10:])
                    with conn.getresponse() as response:
                        assert response.status == code
                        error = json.loads(response.read())["error"]
                        assert error == message
                finally:
                    conn.close()
        # A client that stops sending bytes cannot stall the rejection indefinitely.
        conn = HTTPConnection("127.0.0.1", server.info["port"], timeout=3)
        try:
            conn.request("POST", "/review/stale/older/api/notes", b"123", {"Content-Length": "500000000"})
            with conn.getresponse() as response:
                assert response.status == 410
                assert json.loads(response.read())["error"] == sessions.EXPIRED
        finally:
            conn.close()
        assert sessions.active_review("player", directory) == server.info
        assert not api.calls


def test_no_probe_from_a_copied_or_tampered_record(home, monkeypatch):
    original, copy = project(home, "run"), project(home / "snapshot", "run")
    assert sessions.active_review("player", original) is None
    assert not sessions._record("player", original).parent.exists()
    _, make = make_player(original)
    with sessions.launch("player", original, make, port=0) as live:
        real = sessions._record("player", original)
        other = sessions._record("player", copy)
        other.parent.mkdir(parents=True)
        shutil.copyfile(real, other)
        with monkeypatch.context() as m:
            m.setattr(sessions, "_answers", lambda *args: pytest.fail("unverified metadata must not be called"))
            assert sessions.active_review("player", copy) is None
            for change in [dict(url="https://example.invalid"), dict(project="other"), dict(kind="cut"),
                           dict(port=999999), dict(port="12"), dict(session="../"), dict(pid=None)]:
                real.write_text(json.dumps({**live.info, **change}), encoding="utf8")
                assert sessions.active_review("player", original) is None
            real.write_text("{", encoding="utf8")
            assert sessions.active_review("player", original) is None
        other.write_text(json.dumps({**live.info, "directory": str(copy.resolve())}), encoding="utf8")
        assert sessions.active_review("player", copy) is None
        real.write_text(json.dumps({**live.info, "pid": live.info["pid"] + 1}), encoding="utf8")
        assert sessions.active_review("player", original) is None


@pytest.mark.parametrize("version", [1, 2])
def test_scoped_player_media_and_stale_decisions(home, version):
    p = project(home, style="sky")
    api, make = make_player(p, version=version)
    with sessions.launch("player", p, make, port=0) as server:
        assert http(server, "?skin=wide")[0] == 200
        if version == 2:
            assert http(server, "skins/wide.css")[0] == 200
            assert http(server, "spectacle.js")[0] == 200
        status, state = http(server, "api/state")
        assert status == 200
        assert state["video"].startswith(urlsplit(server.url).path)
        assert http(server, state["video"], headers={"Range": "bytes=0-5"}) == (206, b"review")
        headers = {"X-Review-Picture": SHA, "X-Review-Sound": SHEET, "X-Review-Decision": "none/picture_ok"}
        for bad in [{"X-Review-Picture": "wrong"}, {"X-Review-Sound": "outdated"},
                    {"X-Review-Decision": "picture_ok/no_sound"}]:
            assert http(server, "api/approve", {"picture_sha": SHA}, {**headers, **bad})[0] == 409
        prior = api.data["approval"]
        api.data["approval"] = dict(kind="kit", state="approved", next="sound_ok")
        no_mix = {**headers, "X-Review-Decision": "approved/sound_ok"}
        assert http(server, "api/approve", {"picture_sha": SHA}, no_mix)[0] == 409
        api.data["approval"] = prior
        api.data["sound"]["listening"] = {"mix": "c" * 64}
        for key in ("", "a" * 64):
            assert http(server, "api/approve", {"picture_sha": SHA}, {**headers, "X-Review-Mix": key})[0] == 409
        headers["X-Review-Mix"] = "c" * 64
        assert http(server, "api/drop_note", {"id": "n1"})[0] == 409
        assert not api.calls
        api.data["notes"] = [dict(scope="frame", closed=False, older_picture=False)]
        assert http(server, "api/approve", {"picture_sha": SHA}, headers)[0] == 400
        assert not api.calls
        api.data["notes"] = []

        def on_approve(project, sha, *, expected_sound=None, expected_mix=None):
            assert expected_sound == SHEET
            assert expected_mix == "c" * 64
            api.calls.append(("approval", sha))
            time.sleep(0.04)
            api.data["approval"].update(state="picture_ok", next="no_sound")
        api.approve = on_approve
        with ThreadPoolExecutor(max_workers=2) as pool:
            def click(_):
                return http(server, "api/approve", {"picture_sha": SHA}, headers)[0]
            assert sorted(pool.map(click, range(2))) == [200, 409]
        assert api.calls == [("approval", SHA)]


def test_cut_atomic_transition_conflicting_tabs_and_recut(home):
    raw = make_cut(home)
    with cut_server(raw) as server:
        st = http(server, "state")[1]
        assert st["id"] == raw.parent.name
        assert http(server, "pcm?from=0&n=20&v=1") == (200, b"\x00" * 80)
        old = {"v": st["v"], "keeps": [[0, 25], [28, 55]]}
        assert http(server, "/save", old)[0] == 410
        assert http(server, "/approve", old)[0] == 410
        assert http(server, "approve", old, headers={"Origin": "https://example.invalid"})[0] == 403
        assert http(server, "approve", {})[0] == 409
        assert not (raw / "cut_review.json").exists()
        assert http(server, "save", old) == (200, {"v": 2, "keeps": old["keeps"]})
        for route in ("save", "approve"):
            assert http(server, route, old)[0] == 409
        assert http(server, "pcm?from=0&n=20&v=1")[0] == 409
        status, done = http(server, "approve", {**old, "v": 2})
        assert status == 200 and done["approved"]
        for name in ("edl", "cut_review"):
            assert json.loads((raw / (name + ".json")).read_text(encoding="utf8"))["keeps"] == old["keeps"]
        assert http(server, "approve", {**old, "v": 3})[0] == 409
        # A fresh cut by rawcut must never be overwritten by the in-memory pre-cut draft.
        (raw / "edl.json").write_text('{"keeps":[[0,10]]}', encoding="utf8")
        assert http(server, "state")[0] == 409
        assert sessions.active_review("cut", raw) is None
        assert http(server, "save", {"v": 3, "keeps": [[10, 52]]})[0] == 409


def test_cross_process_duplicate_reuses_verified_link(home):
    raw = make_cut(home)
    opts = dict(render=False, draft=False, show=False)
    review = cut.Review(raw, **opts)
    try:
        with sessions.launch("cut", raw, lambda: cut.make_handler(review), port=0, options=opts) as live:
            args = [sys.executable, "-B", "tools/cut_review/server.py", str(raw), "--no-render", "--no-draft", "--no-show", "--port", "0"]
            reply = subprocess.run(args, cwd=ROOT, timeout=12, check=True, capture_output=True, text=True)
            assert live.url in reply.stdout and "already running" in reply.stdout
            status = subprocess.run([sys.executable, "-B", "tools/review_server.py", "status", "cut", str(raw)],
                                    cwd=ROOT, timeout=5, check=True, capture_output=True, text=True)
            assert json.loads(status.stdout)["url"] == live.url
    finally:
        review.close()
        review.A._mmap.close()


@pytest.fixture(scope="module")
def browser():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as app:
        for channel in ("chrome", "msedge", None):
            try:
                client = app.chromium.launch(channel=channel, headless=True, args=[
                    "--disable-background-networking", "--disable-sync", "--mute-audio"])
                break
            except pw.Error:
                continue
        else:
            pytest.skip("Local Chrome or Edge required for H.264 playback")
        try:
            yield client
        finally:
            client.close()


@pytest.fixture(scope="module")
def sample():
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg required for browser playback fixture")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "fixture.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=144x256:r=30:d=2", "-c:v", "libx264", "-threads", "1",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(file)],
                       check=True, timeout=10)
        return file.read_bytes()


@contextmanager
def page_for(browser, server, query=""):
    page = browser.new_page()
    page.set_default_timeout(7500)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    own = urlsplit(server.url).netloc

    def local_only(route):
        if route.request.url.startswith(server.url):
            return route.continue_()
        if urlsplit(route.request.url).netloc == own:
            errors.append("lost project path on " + route.request.url)
        return route.abort()
    page.route("**/*", local_only)
    try:
        page.goto(server.url + query)
        yield page
        assert not errors
    finally:
        page.close()


def test_browser_cut_autosave_order_playback_and_stale_tab(home, sample, browser):
    raw = make_cut(home, media=sample)
    with cut_server(raw) as srv, page_for(browser, srv) as first, page_for(browser, srv) as old:
        for page in (first, old):
            page.wait_for_function("document.querySelector('#vid').readyState >= 2")
            assert "This-run" in page.title()
        with first.expect_response("**/pcm?*") as audio:
            first.locator("#play").click()
        assert audio.value.ok
        # Trigger a trim and approve before the HTTP response can return.
        first.evaluate("() => { halt(); seek(.5); trimTo('in'); document.querySelector('#approve').click(); }")
        first.wait_for_function("document.querySelector('#approve').textContent.includes('approved')")
        assert http(srv, "state")[1]["keeps"] == [[15, 60]]
        old.locator("#approve").click()
        old.wait_for_function("document.querySelector('#banner').textContent.includes('another tab')")
        assert old.locator("#approve").is_disabled()
        assert http(srv, "state")[1]["keeps"] == [[15, 60]]


@pytest.mark.parametrize("version", [1, 2])
def test_browser_player_scoped_video_and_approval(home, sample, browser, version):
    p = project(home)
    api, make = make_player(p, sample, version)
    api.data["sound"] = dict(identity=None, present=False, cues=[])
    api.data["approval"] = dict(state="none", next="approve", kind="longform")
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?skin=wide&noshow") as page:
        page.wait_for_function("document.querySelector('#v').readyState >= 2")
        assert "This-run" in page.title()
        with page.expect_response("**/api/approve") as posted:
            page.locator("#approve").click()
        assert posted.value.ok, posted.value.text()
        assert api.calls == [("approve", SHA)]


@pytest.mark.parametrize("version", [1, 2])
def test_cue_playback_includes_the_attack_without_moving_the_note_frame(home, sample, browser, version):
    p = project(home)
    api, make = make_player(p, sample, version)
    api.data["sound"]["cues"][0]["at"] = .44
    api.data["sound"]["silences"] = [dict(t=1.1, protect="proof", why="Retain the demo audio.")]
    api.data["sound"]["cues"].append(dict(index=1, t=1/30, name="start", gain_db=-9, event="intro"))
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?skin=wide&noshow") as page:
        page.wait_for_function("document.querySelector('#v').readyState >= 2 && document.querySelector('.sound-go')")
        # Listen through the real media element. Record the time given to play(),
        # independent of how many frames the local browser presents each second.
        page.evaluate("""() => {
            const v = document.querySelector('#v'), play = v.play.bind(v);
            v.play = () => { window.startTime = v.currentTime; return play(); };
        }""")

        def check(control, frame, start, *, step=False):
            page.locator(control).first.evaluate("el => el.click()")
            paused = """frame => {
                const v = document.querySelector('#v');
                return v.paused && !v.seeking && Math.floor(v.currentTime * 30) === frame;
            }"""
            page.wait_for_function(paused, arg=frame)
            if step:
                page.locator("#fwd").evaluate("el => el.click()")
                page.wait_for_function(paused, arg=frame+1)
            page.locator("#play").evaluate("el => el.click()")
            page.wait_for_function("!document.querySelector('#v').paused")
            assert page.evaluate("window.startTime") == pytest.approx(start, abs=.003)
            page.evaluate("document.querySelector('#v').pause()")

        check(".sound-go:has-text('pin')", 15, .19)
        check("button.cue[title^=pin]", 15, .19)
        check(".sound-go:has-text('start')", 1, 0)
        assert "Retain the demo audio." in page.locator(".quiet-event").inner_text()
        check(".quiet-event", 33, .85)
        check(".sound-go:has-text('pin')", 15, 16.5/30, step=True)
        assert all(c[0] == "sound-preview" for c in api.calls)


def test_new_mix_replaces_the_listening_source_before_a_decision(home, sample, browser):
    import threading
    p = project(home)
    api, make = make_player(p, sample)
    api.data["approval"] = dict(state="approved", kind="kit", next="sound_ok",
                                record=dict(created="2026-12-01T15:00"),
                                final=dict(stage="after sound"))
    replacement = "c" * 64
    bindings = {SHEET: dict(mix="d"*64, voice="e"*64), replacement: dict(mix="f"*64, voice="e"*64)}
    api.data["sound"]["listening"] = bindings[SHEET]
    allow = threading.Event()

    def listen(_, picture, sheet, voice_only=False):
        if sheet == replacement and not voice_only:
            if not allow.wait(15):
                raise RuntimeError("New mix held for too long")
        api.calls.append(("preview", picture, sheet, voice_only))
        output = p / (bindings[sheet]["voice" if voice_only else "mix"] + ".mp4")
        output.write_bytes(sample)
        return output

    api.sound_preview = listen
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("!document.querySelector('#approve').disabled && !document.querySelector('#sound-btn').disabled")
        assert page.locator("#approve").inner_text() == "Sound is good"
        url = page.locator("#v").get_attribute("src")
        assert SHEET[:16] in url and "-voice.mp4" not in url
        page.keyboard.press("s")
        page.wait_for_function("document.querySelector('#v').currentSrc.endsWith('-voice.mp4')")
        assert page.locator("#approve").is_enabled()  # deliberately comparing
        api.data["sound"] = {**api.data["sound"], "identity": replacement, "listening": bindings[replacement]}
        try:
            page.wait_for_function("document.querySelector('#approve').disabled")
            assert "mix" in page.locator("#why").inner_text().lower()
            assert not any(row[0] == "approve" for row in api.calls)
        finally:
            allow.set()
        page.wait_for_function("!document.querySelector('#approve').disabled")
        assert replacement[:16] in page.locator("#v").get_attribute("src")
        with page.expect_response("**/api/approve") as posted:
            page.locator("#approve").click()
        assert posted.value.request.headers["x-review-sound"] == replacement
        assert posted.value.request.headers["x-review-mix"] == bindings[replacement]["mix"]
        assert posted.value.ok, posted.value.text()
        assert api.approval_inputs == (replacement, bindings[replacement]["mix"])
        assert [row for row in api.calls if row[0] == "approve"] == [("approve", SHA)]


def test_a_playable_file_without_a_mix_identity_cannot_enable_a_sound_click(home, sample, browser):
    p = project(home)
    api, make = make_player(p, sample)
    api.data["approval"] = dict(state="approved", kind="kit", next="sound_ok",
                                record=dict(created="2026-12-01T15:00"), final=dict(stage="after sound"))
    api.data["sound"]["cues"] = []
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("document.querySelector('#v').currentSrc.includes('/media/sound-preview/') && document.querySelector('#v').readyState >= 2")
        assert page.locator("#approve").is_disabled()
        assert "mix" in page.locator("#why").inner_text().lower()
        assert not any(row[0] == "approve" for row in api.calls)


def test_empty_sheet_retry_waits_for_a_playable_voice_master(home, sample, browser):
    import threading
    p = project(home)
    api, make = make_player(p, sample)
    api.data["approval"] = dict(state="approved", kind="kit", next="sound_ok",
                                record=dict(created="2026-12-01T15:00"), final=dict(stage="after sound"))
    api.data["sound"]["cues"] = []
    api.data["sound"]["listening"] = dict(mix="d"*64)
    mastered = p / ("d"*64 + ".mp4")
    mastered.write_bytes(sample)
    attempts, allow = [], threading.Event()

    def listen(_, picture, sheet):
        attempts.append(sheet)
        if len(attempts) == 1:
            raise ValueError("interrupted voice master")
        if not allow.wait(15):
            raise RuntimeError("Voice master held too long")
        return mastered

    api.sound_preview = listen
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("document.querySelector('#sound-status').textContent.includes('interrupted voice master')")
        assert page.locator("#approve").is_disabled()
        # Hold an actual failed GET until after the retry has started.
        page.evaluate("""() => {
          const fetchNow = window.fetch;
          window.fetch = async (...args) => {
            if (args[0] !== 'api/state') return fetchNow(...args);
            window.fetch = fetchNow;
            const r = await fetchNow(...args);
            await new Promise(go => window.releaseFailedPoll = go);
            return r;
          };
        }""")
        try:
            page.wait_for_function("!!window.releaseFailedPoll")
            with page.expect_response("**/api/sound-preview"):
                page.locator("#sound-btn").click()
            page.evaluate("() => { window.releaseFailedPoll(); return new Promise(requestAnimationFrame); }")
            assert page.locator("#approve").is_disabled()
        finally:
            allow.set()
        page.wait_for_function("!document.querySelector('#approve').disabled")
        assert page.locator("#sound-status").inner_text() == "Voice at delivery level"
        assert "/media/sound-preview/" in page.locator("#v").get_attribute("src")
        assert attempts == [SHEET, SHEET]
        assert not api.calls


def test_stale_voice_and_unsaved_cue_cannot_enable_a_sound_click(home, sample, browser):
    p = project(home)
    api, make = make_player(p, sample)
    api.data["approval"] = dict(state="approved", kind="kit", next="sound_ok",
                                record=dict(created="2026-12-01T15:00"), final=dict(stage="after sound"))
    sound = api.data["sound"]
    sound["stale"] = True
    sound["listening"] = dict(mix="d"*64, voice="e"*64)
    calls = []

    def listen(_, picture, sheet, voice_only=False):
        calls.append(voice_only)
        output = p / (sound["listening"]["voice" if voice_only else "mix"] + ".mp4")
        output.write_bytes(sample)
        return output

    api.sound_preview = listen
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("document.querySelector('#sound-btn').textContent === 'Sound unavailable'")
        assert page.locator("#approve").is_disabled()
        assert not calls
        sound["stale"] = False
        page.wait_for_function("!document.querySelector('#approve').disabled && !document.querySelector('#sound-btn').disabled")
        assert sound["listening"]["mix"] in page.locator("#v").get_attribute("src")
        sound["stale"] = True
        page.wait_for_function("document.querySelector('#approve').disabled && document.querySelector('#v').src.includes('/media/picture/')")
        sound["listening"]["mix"] = "f"*64
        sound["stale"] = False
        page.wait_for_function("!document.querySelector('#approve').disabled && !document.querySelector('#sound-btn').disabled")
        assert sound["listening"]["mix"] in page.locator("#v").get_attribute("src")
        page.locator('button[data-tab="sound"]:visible').first.click()
        # A cue jump while switching tracks must override the pending resume.
        page.evaluate("""async () => {
            await document.querySelector('#v').play();
            document.querySelector('#sound-btn').click();
            document.querySelector('.sound-go').click();
        }""")
        page.wait_for_function("""() => {
            const v = document.querySelector('#v');
            return v.currentSrc.endsWith('-voice.mp4') && v.readyState >= 2 && !v.seeking
                && v.paused && Math.floor(v.currentTime * 30) === 15;
        }""")
        page.route("**/api/notes", lambda route: route.abort())
        page.locator("#sound-list .sound-row button.small").first.click()
        page.locator("#text").fill("Give this cue more space")
        page.locator("#text").press("Enter")
        page.wait_for_function("document.querySelector('#saved').textContent.includes('Not saved yet')")
        assert page.locator("#approve").is_disabled()
        assert "sound note" in page.locator("#why").inner_text().lower()
        assert not api.calls


def test_comparison_retry_and_rapid_switch_keep_the_paused_picture(home, sample, browser):
    p = project(home)
    api, make = make_player(p, sample)
    attempts = []

    def listen(_, picture, sheet, voice_only=False):
        if voice_only:
            attempts.append(sheet)
            if len(attempts) == 1:
                raise ValueError("interrupted voice build")
        return api.media

    api.sound_preview = listen
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        btn = page.locator("#sound-btn")
        page.wait_for_function("document.querySelector('#sound-btn').textContent === 'Retry voice'")
        btn.click()
        page.wait_for_function("document.querySelector('#sound-status').textContent === 'Final mix'")
        assert attempts == [SHEET, SHEET]
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.querySelector('#readout').textContent.includes('frame 1 ')")
        # Several keystrokes before loadedmetadata belong to the same paused position.
        page.evaluate("""() => {for (let i=0; i<5; i++) document.querySelector('#sound-btn').click()}""")
        page.wait_for_function("""() => {
            const v = document.querySelector('#v');
            return v.currentSrc.endsWith('-voice.mp4') && v.readyState >= 2 && !v.seeking
                && v.paused && Math.floor(v.currentTime * 30) === 1;
        }""")
        assert btn.get_attribute("aria-pressed") == "false"
        assert attempts == [SHEET, SHEET]


def test_browser_reload_after_preview_media_error(home, sample, browser):
    p = project(home)
    api, make = make_player(p, sample)
    api.data["sound"]["listening"] = dict(mix="d"*64, voice="e"*64)
    available = p / ("d"*64 + ".mp4")
    available.write_bytes(b"unplayable media")
    dry = p / ("e"*64 + ".mp4")
    dry.write_bytes(sample)
    api.sound_preview = lambda *args, voice_only=False: dry if voice_only else available
    api.data["approval"] = dict(state="approved", kind="kit", next="sound_ok",
                                record=dict(created="2026-12-01T15:00"), final=dict(stage="after sound"))
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("document.querySelector('#sound-status').textContent.includes('Browser could not play')")
        assert page.locator("#approve").is_disabled()
        available.write_bytes(sample)
        # The server should no longer offer a changed cache file, even on an old media URL.
        page.wait_for_function("document.querySelector('#sound-status').textContent.includes('Preview file changed')")
        page.locator("#sound-btn").click()
        page.wait_for_function("!document.querySelector('#approve').disabled")
        assert page.locator("#sound-status").inner_text() == "Final mix"
        assert not any(row[0] == "approve" for row in api.calls)


def note_fixture(p, media=b"playback"):
    api, make = make_player(p, media)
    store = p.parents[1] / "beat"
    pic = {"file": "review.mp4", "file_sha256": SHA, "composition_rev": "same", "lock_revision": "same",
           "stitched": "review-" + SHA[:16]}
    folder = store / "stitched" / pic["stitched"]
    (folder / "stitch.json").write_text(json.dumps(pic), encoding="utf8")
    (store / "current.json").write_text(json.dumps({"review": pic}), encoding="utf8")
    api.data["sound"] = dict(identity=None, present=False, cues=[])

    def add(project, body):
        saved = review.add_note(project, body)
        api.calls.append(saved)
        api.data["notes"] = review.read_notes(project)
        return saved
    api.add_note = add
    return api, make


def test_note_retry_is_scoped_to_project_and_does_not_repeat_side_effects(home):
    p = project(home)
    _, make = note_fixture(p)
    body = dict(text="Shift this", scope="video", frame=None, picture_sha=SHA, request_id="tab-note-7")
    with sessions.launch("player", p, make, port=0) as srv:
        def submit(_):
            status, saved = http(srv, "api/notes", body)
            assert status == 200
            return saved["id"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(submit, range(4)))
        assert len(set(ids)) == 1
        assert len(review.read_notes(p)) == 1
        for conflict in (dict(text="Not the same"), dict(picture_sha="b" * 64), dict(scope="sound")):
            assert http(srv, "api/notes", {**body, **conflict})[0] == 409
        assert http(srv, "api/notes", {**body, "request_id": []})[0] == 400
        review.drop_note(p, ids[0])
        marker = review.root_of(p) / "approvals" / "active.json"
        marker.parent.mkdir(exist_ok=True)
        marker.write_text(json.dumps({"file_sha256": SHA}), encoding="utf8")
        replay = http(srv, "api/notes", body)[1]
        assert replay["id"] == ids[0] and replay["closed"] and replay["dropped"]
        assert marker.is_file()  # a late retry cannot clear a later approval
        # Identical words on a deliberately new submission are a new note.
        assert http(srv, "api/notes", {**body, "request_id": "tab-note-8"})[1]["id"] != ids[0]
        assert len(review.read_notes(p)) == 2
        assert not marker.exists()
    other = project(home, "Other")
    note_fixture(other)
    assert review.add_note(other, body)["id"] != ids[0]
    assert len(review.read_notes(other)) == 1


def test_browser_acknowledgement_loss_then_reload_creates_one_note(home, sample, browser):
    p = project(home)
    api, make = note_fixture(p, sample)
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("document.querySelector('#v').readyState >= 2")
        def lose_reply(route):
            assert route.fetch().ok  # written at the server
            route.abort()  # browser never gets the response
        page.route("**/api/notes", lose_reply)
        page.locator("#whole-btn").click()
        page.locator("#text").fill("A single note")
        page.locator("#text").press("Enter")
        page.wait_for_function("document.querySelector('#saved').textContent.includes('Not saved yet')")
        page.unroute("**/api/notes", lose_reply)
        with page.expect_response("**/api/notes") as retried:
            page.reload()
        assert retried.value.ok
        page.wait_for_function("document.querySelector('#saved').textContent === 'Saved'")
        assert len(api.calls) == 2 and api.calls[0]["id"] == api.calls[1]["id"]
        assert len(review.read_notes(p)) == 1
        assert not page.evaluate("Object.keys(localStorage).some(k => k.includes(':pending:'))")


def test_scoped_player_sound_preview_and_native_media(home):
    p = project(home)
    _, make = make_player(p)
    with sessions.launch("player", p, make, port=0) as server:
        headers = {"X-Review-Picture": SHA}
        assert http(server, "api/native", {"beat_id": "b01"}, headers)[0] == 200
        req = {"picture_sha": SHA, "sheet_identity": SHEET}
        assert http(server, "api/sound-preview", req, headers)[0] == 200
        for _ in range(50):
            state = http(server, "api/state")[1]
            jobs = (state["native"]["b01"], state["sound_preview"])
            if all(job and job["state"] == "done" for job in jobs):
                break
            time.sleep(.01)
        for job in jobs:
            assert job["url"].startswith(urlsplit(server.url).path)
            assert http(server, job["url"])[1] == b"review picture"
        cached = http(server, "api/sound-preview", req, headers)[1]
        assert cached["url"] == jobs[1]["url"]


def test_owner_crash_releases_project_and_invalidates_old_tab(home):
    raw = make_cut(home)
    # A Windows venv may start a redirector. Confirm the PID of the actual
    # interpreter serving the disposable project, independently of the registry.
    owner_file = home / "expected-owner.pid"
    bootstrap = ("import os, pathlib, runpy, sys; "
                 "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='ascii'); "
                 "sys.argv = sys.argv[2:]; runpy.run_path(sys.argv[0], run_name='__main__')")
    args = [sys.executable, "-B", "-c", bootstrap, str(owner_file),
            "tools/cut_review/server.py", str(raw), "--no-render",
            "--no-draft", "--no-show", "--port", "0"]
    owner = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for _ in range(125):
            live = sessions.active_review("cut", raw)
            if live is not None or owner.poll() is not None:
                break
            time.sleep(.06)
        assert live and live["pid"] == int(owner_file.read_text(encoding="ascii"))
    finally:
        if owner.poll() is None:
            owner.terminate()  # this test's own disposable process
        owner.communicate(timeout=5)
    assert sessions.active_review("cut", raw, timeout=.1) is None
    assert not (raw / "cut_review.json").exists()
    with cut_server(raw) as resumed:
        assert resumed.info["session"] != live["session"]
        previous = urlsplit(live["url"]).path + "approve"
        assert http(resumed, previous, {"v": 1, "keeps": [[0, 20]]})[0] == 410
        assert not (raw / "cut_review.json").exists()


def test_check_list_goes_to_the_actual_frame_without_any_click_record(home, sample, browser):
    p = project(home)
    api, make = make_player(p, sample)
    message = "copy: '<2026>' is inside a captured page"
    api.data["unverified"] = {"copy": 1}
    api.data["unverified_items"] = [{"frame": 14, "id": "b01.copy2", "message": message}]
    api.data["sound"] = dict(identity=None, present=False, cues=[])
    with sessions.launch("player", p, make, port=0) as srv, page_for(browser, srv, "?noshow") as page:
        page.wait_for_function("document.querySelector('#v').readyState >= 2")
        page.locator("button[data-tab=checks]:visible").first.click()
        page.locator("#source-items summary").click()
        assert page.locator("#source-items .msg").inner_text() == message
        page.get_by_role("button", name="Jump to frame 14 for b01.copy2").click()
        page.wait_for_function("document.querySelector('#readout').textContent.includes('frame 14 ')")
        assert page.locator("#v").evaluate("v => v.paused && Math.floor(v.currentTime*30) === 14")
        assert api.calls == []
