"""The change reel is local, optional and bound to one exact review movie."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/beat_review"), str(ROOT)]
import review_marks as marks

DIGEST = "a" * 64
PICTURE = {"file_sha256": DIGEST}
RANGES = [[20, 40, "New opening"], [100, 114, "Second shot"]]


def test_ranges_are_sorted_and_adjacent_changes_can_touch():
    sheet = marks.sheet_for(DIGEST, 240, 30, [[40, 50, " After "], RANGES[0]], 40)
    assert sheet["marks"] == [RANGES[0], [40, 50, "After"]]


@pytest.mark.parametrize("rows", [
    [[-1, 1, "negative"]], [[1, 241, "past end"]], [[1, 1, "empty"]], [[True, 2, "boolean"]],
    [[1.5, 2, "float"]], [[1, 2, " "]], [[1, 2, "two\nlines"]], [[1, 2, "a" * 101]],
    [RANGES[0], [39, 50, "overlap"]], [[1, 2]], [None], [RANGES[0]] * 201,
])
def test_reject_invalid_ranges(rows):
    with pytest.raises(ValueError):
        marks.sheet_for(DIGEST, 240, 30, rows)


def test_no_files_for_stale_pictures_or_corrupt_highlights(tmp_path):
    assert marks.read(tmp_path, PICTURE, 240, 30) is None
    assert not list(tmp_path.iterdir())
    path = marks.path_for(tmp_path, DIGEST)
    sheet = marks.sheet_for(DIGEST, 240, 30, RANGES, 22)
    path.write_text(json.dumps(sheet), encoding="utf-8")
    assert marks.read(tmp_path, PICTURE, 240, 30) == sheet
    assert marks.read(tmp_path, PICTURE, 240, 24) is None
    assert marks.read(tmp_path, PICTURE, 239, 30) is None
    assert marks.read(tmp_path, {"file_sha256": "b" * 64}, 240, 30) is None
    for obj in (dict(sheet, picture_sha="b" * 64), dict(sheet, focus=40), dict(sheet, marks=[]), None):
        path.write_text(json.dumps(obj), encoding="utf-8")
        assert marks.read(tmp_path, PICTURE, 240, 30) is None
    for data in (b"{", b" " * (marks.MAX_BYTES + 1)):
        path.write_bytes(data)
        assert marks.read(tmp_path, PICTURE, 240, 30) is None
    with pytest.raises(ValueError):
        marks.path_for(tmp_path, "../bad")


def test_change_reel_and_hot_reload_in_real_player(tmp_path, monkeypatch):
    if not shutil.which("ffmpeg"):
        pytest.skip("requires ffmpeg")
    from tools.tests.beat_fixture import review_project
    from tools.tests.test_beat_player import chrome_path, local_context
    from tools.beat_review_v2.server import make_handler
    from playwright.sync_api import sync_playwright

    if not chrome_path():
        pytest.skip("requires Chrome")
    monkeypatch.setenv("CLAUDE_EDIT_PREFINAL", "0")
    project, picture = review_project(tmp_path)
    sha = picture["file_sha256"]
    args = [sys.executable, "-B", str(ROOT / "tools/beat_review/review_marks.py"), str(project)]

    def publish(*flags, ok=True):
        p = subprocess.run(args + list(flags), cwd=ROOT, capture_output=True, text=True, timeout=30)
        assert (p.returncode == 0) == ok, p.stderr

    publish("--picture", "b" * 64, "--mark", "2", "5", "Old picture", ok=False)
    assert not list((tmp_path / "beat").glob("review-marks-*"))
    publish("--picture", sha, "--mark", "24", "42", "Closer", "--mark", "168", "186", "Wide <b>shot</b>", "--focus", "170")
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(project)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=str(chrome_path()), headless=True)
                ctx = local_context(browser, viewport={"width": 1280, "height": 800})
                page = ctx.new_page()
                page.set_default_timeout(12000)
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(f"http://127.0.0.1:{server.server_port}/?noshow")
                page.wait_for_function("document.querySelector('#v').readyState >= 2")
                page.wait_for_selector(".rev-track button")
                assert page.locator(".rev-track button").count() == 2
                assert page.locator(".rev-jumps button").count() == 2
                assert not page.locator(".rev-jumps b").count()
                page.locator(".rev-track button").nth(1).click()
                page.wait_for_function("beatReview.frame() === 168")
                page.keyboard.press("[")
                page.wait_for_function("beatReview.frame() === 24")
                page.locator('.revision-tools button[aria-pressed]').click()
                page.wait_for_function("beatReview.frame() === 185 && document.querySelector('#v').paused")
                page.set_viewport_size({"width": 375, "height": 812})
                assert page.evaluate("document.documentElement.scrollWidth") <= 375
                publish("--mark", "48", "90", "Replacement")
                page.wait_for_function("document.querySelectorAll('.rev-track button').length === 1")
                assert page.locator(".rev-jumps button").count() == 1
                publish("--clear")
                page.wait_for_selector(".revision-tools", state="detached")
                assert not page.locator(".rev-jumps button").count()
                assert not errors
                ctx.close()
                browser.close()
        finally:
            server.shutdown()
            worker.join(timeout=5)
    assert (tmp_path / "notes.jsonl").read_bytes() == b""
    assert not list((tmp_path / "beat/approvals").glob("*.json*"))
