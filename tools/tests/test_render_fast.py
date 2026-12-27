"""The fast browser route of the charcoal renderer: render_fast.mjs (HyperFrames, changed in memory) and render_slices.py's
own part of it (small working copies, the next reel made ready early, one 4K drawing for review and final)."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools"), str(Path(__file__).parent)]
import render_slices                                            # noqa: E402
from long_cache import SliceCache                               # noqa: E402
from test_long_v3 import evidence, home, long, opts, render, seeds, write_json  # noqa: E402,F401

HF = ROOT / "node_modules/hyperframes"
FAST = (KIT / "render_fast.mjs").as_uri()


def node(code, **env):
    return subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, encoding="utf8",
                          env={**os.environ, **env}, cwd=ROOT)


def test_every_change_applies_to_the_pinned_files_and_still_parses(tmp_path):
    out = node(f"""import fs from 'node:fs'; import {{qualified}} from {json.dumps(FAST)};
      const all = qualified({json.dumps(str(HF))}); let n = 0;
      for (const [url, text] of all) {{ fs.writeFileSync({json.dumps(str(tmp_path))} + '/' + n++ + '.mjs', text);
        if (text === fs.readFileSync(new URL(url), 'utf8')) throw Error('unchanged ' + url); }}
      console.log(n);""")
    assert out.stdout.strip() == "4", out.stderr
    for file in tmp_path.glob("*.mjs"):
        assert subprocess.run(["node", "--check", str(file)], capture_output=True).returncode == 0


@pytest.mark.parametrize("change", ["version", "bytes"])
def test_another_hyperframes_gets_the_ordinary_render(tmp_path, change):
    pinned = ["chunk-AB6DKVKC.js", "chunk-N43XGFAZ.js", "chunk-SM4F4H3T.js", "chunk-TSCUYZ4B.js"]
    (tmp_path / "dist").mkdir(); (tmp_path / "bin").mkdir()
    for name in pinned: shutil.copyfile(HF / "dist" / name, tmp_path / "dist" / name)
    package = json.loads((HF / "package.json").read_text(encoding="utf8"))
    if change == "version": package["version"] = "0.9.14"
    else: (tmp_path / "dist" / pinned[2]).write_bytes((HF / "dist" / pinned[2]).read_bytes() + b"\n")
    (tmp_path / "package.json").write_text(json.dumps(package))
    (tmp_path / "bin/hyperframes.mjs").write_text("console.log('ordinary command ran')\n")
    out = subprocess.run(["node", "--import", FAST, str(tmp_path / "bin/hyperframes.mjs"), "render"], capture_output=True, text=True)
    assert out.returncode == 0 and "ordinary command ran" in out.stdout and "ordinary render" in out.stderr


def test_clip_frames_are_found_again_only_for_the_same_clip_and_ffmpeg(tmp_path):
    """The key of a clip's extracted frames: equal in a second working copy, different after any write to the clip."""
    own = tmp_path / "full/assets/a.mp4"; own.parent.mkdir(parents=True); own.write_bytes(b"one clip")
    tool = tmp_path / "ffmpeg.exe"; tool.write_bytes(b"cutter")

    def key(folder):
        copy = tmp_path / folder / "assets/a.mp4"; copy.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(own, copy)
        out = subprocess.run(["node", "--input-type=module", "-e", f"""
          import {{qualified}} from {json.dumps(FAST)}; import * as editFs from 'node:fs'; import * as editPath from 'node:path';
          const text = [...qualified({json.dumps(str(HF))}).values()].find((t) => t.includes('function editClipIdentity'));
          const from = text.indexOf('function editClipIdentity'), to = text.indexOf('function canonicalKeyBlob');
          console.log(JSON.stringify((0, eval)('(editFs, editPath) => (' + text.slice(from, to) + ')')(editFs, editPath)({json.dumps(str(copy))}, 1)));"""],
                             capture_output=True, text=True, cwd=tmp_path / folder,
                             env={**os.environ, "CLAUDE_EDIT_RENDER_SOURCE": str(tmp_path / "full"), "HYPERFRAMES_FFMPEG_PATH": str(tool)})
        assert out.returncode == 0, out.stderr
        return out.stdout

    first = key("w1")
    assert "a.mp4" in first and key("w2") == first
    stat = own.stat(); own.write_bytes(b"two clip"); os.utime(own, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    second = key("w3")                                          # same size, same write time, other bytes
    assert second != first
    tool.write_bytes(b"another cutter")
    assert key("w4") != second


@pytest.fixture
def full(tmp_path, monkeypatch):
    monkeypatch.setattr(render_slices, "BIG", 10)
    folder = tmp_path / "full"
    for rel, data in (("tools/build.mjs", b"//"), ("assets/face.mp4", b"x" * 50), ("assets/media/shown.mp4", b"y" * 50),
                      ("assets/media/Built-Name.mp4", b"z" * 50), ("assets/small.png", b"s"), ("hyperframes.json", b"{}"),
                      ("package.json", b"{}"), ("meta.json", b"{}")):
        (folder / rel).parent.mkdir(parents=True, exist_ok=True); (folder / rel).write_bytes(data)
    return folder


def test_a_working_copy_has_what_the_page_names_and_lists_the_rest(full, tmp_path):
    with long.Render(tmp_path, opts("lean"), "nvenc") as job:
        w = render_slices.lean_dir(job, full, 1)
        assert sorted(p.name for p in (w / "assets").rglob("*") if p.is_file()) == ["small.png"]
        (w / "index.html").write_text('<video src="assets/media/shown.mp4"></video>')
        (w / "compositions/a.html").write_text('v.src = "assets/media/" + "built-name" + ".mp4"')
        assert render_slices.add_clips(w, full) == ["assets/face.mp4"]
        assert (w / "assets/media/shown.mp4").read_bytes() == b"y" * 50 and (w / "assets/media/Built-Name.mp4").is_file()
        (w / "assets/media/shown.mp4").write_bytes(b"worker")
        assert (full / "assets/media/shown.mp4").read_bytes() == b"y" * 50
    assert not w.exists()


@pytest.fixture
def designed(home, monkeypatch):
    """One designed scene, nothing kept: it has to be drawn."""
    tools = home / "full/tools"
    row, = evidence.read(tools / "slices.json")
    row["pg"] = {"pkey": "1234567890abcdef", "win": None, "place": "off", "moves": False}
    write_json(tools / "slices.json", [row]); write_json(tools / "clips.json", [])
    for name in ("nv-1080", "nv-4k"):
        shutil.rmtree(home / "slices" / name)
    for name in ("hyperframes.json", "package.json", "meta.json"):
        (home / "full" / name).write_text("{}")
    (home / "full/index.html").write_text(""); (home / "full/compositions").mkdir(exist_ok=True)
    (tools / "build.mjs").write_text("import fs from 'node:fs'; fs.writeFileSync('index.html', process.argv.slice(2).join(' '));\n")
    return home


def drawer(folder, body):
    """A stand-in for bin/hyperframes.mjs. `out` and `fourK` are what it was asked for."""
    file = folder / "drawer.mjs"
    file.write_text("import fs from 'node:fs'; const a = process.argv, out = a[a.indexOf('-o') + 1], fourK = a.includes('4k');\n" + body)
    return file


GATE = ("const g = process.env.CLAUDE_EDIT_RENDER_GATE; while (!fs.existsSync(g)) await new Promise((r) => setTimeout(r, 20));\n")


WORKER_DIR = render_slices.worker_dir


def ordinary(monkeypatch, seeds, calls):
    real = render_slices.run

    def run(cmd, cwd, log, env=None):
        if isinstance(cmd, str) and cmd.startswith("npx hyperframes"):
            calls.append(cmd)
            shutil.copyfile(seeds / ("4k.mp4" if "4k" in cmd else "1080.mp4"), cmd.split('-o "')[1].rstrip('"'))
            return 0
        return real(cmd, cwd, log, env)
    monkeypatch.setattr(render_slices, "run", run)
    monkeypatch.setattr(render_slices, "worker_dir", render_slices.lean_dir)


def args(rev, res=""):
    a = opts(rev); a.res = res; a.no_gpu_decode = True
    return a


def cut_in_software(monkeypatch, seeds):
    def encode(cmd, *_args, **_kwargs):
        shutil.copyfile(seeds / ("4k.mp4" if "nv-4k" in str(Path(cmd[-1]).parent) else "1080.mp4"), cmd[-1])
        return 0
    monkeypatch.setattr(render_slices, "run_watched", encode)


def test_the_review_is_drawn_at_1080p_first_and_the_4k_after_it(designed, seeds, monkeypatch):
    """He waits for the review, not for the final: 23 minutes at 4K for an 18 minute video (2026-12-23)."""
    cut_in_software(monkeypatch, seeds); ordinary(monkeypatch, seeds, [])
    log = designed / "draws.txt"
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(designed, GATE + f"""
      fs.appendFileSync({json.dumps(str(log))}, fourK + ' ');
      fs.copyFileSync(fourK ? {json.dumps(str(seeds / '4k.mp4'))} : {json.dumps(str(seeds / '1080.mp4'))}, out);"""))
    assert render_slices.DRAW_4K is False
    assert render_slices.frames(render(designed, args("one"), gpu=True), 1, 30) == 30
    assert log.read_text().split() == ["false"]
    assert render_slices.frames(render(designed, args("two", "4k"), gpu=True), 2, 30) == 30
    assert log.read_text().split() == ["false", "true"]


def test_one_4k_drawing_serves_the_review_and_the_4k_pass(designed, seeds, monkeypatch, capsys):
    monkeypatch.setattr(render_slices, "DRAW_4K", True)
    cut_in_software(monkeypatch, seeds); calls = []; ordinary(monkeypatch, seeds, calls)
    log = designed / "draws.txt"
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(designed, GATE + f"""
      fs.appendFileSync({json.dumps(str(log))}, fourK + ' ');
      fs.copyFileSync(fourK ? {json.dumps(str(seeds / '4k.mp4'))} : {json.dumps(str(seeds / '1080.mp4'))}, out);"""))
    assert render_slices.frames(render(designed, args("one"), gpu=True), 1, 30) == 30
    assert render_slices.frames(render(designed, args("two", "4k"), gpu=True), 2, 30) == 30
    assert log.read_text().split() == ["true"] and not calls
    assert "1 from kept browser renders" in capsys.readouterr().out
    assert not list(designed.glob(".worker-*"))


@pytest.mark.parametrize("ends, says", [("print('  1. 0:00.50 WRONG PICTURE')", False), ("raise SystemExit('cannot read it')", True), ("import os; os._exit(9)", True)])
def test_a_picture_check_that_stopped_is_said_last_and_the_film_stands(designed, seeds, monkeypatch, capfd, ends, says):
    cut_in_software(monkeypatch, seeds); ordinary(monkeypatch, seeds, [])
    monkeypatch.setattr(render_slices, "FAST", False)
    stub, real = designed / "stub.py", subprocess.run
    stub.write_text(ends)
    monkeypatch.setattr(subprocess, "run", lambda cmd, *a, **k: real([str(stub) if str(x).endswith("picture_check.py") else x for x in cmd]
                                                                     if isinstance(cmd, list) else cmd, *a, **k))
    film = render(designed, args("one"), gpu=True)              # no error: the exit code of the render stays what it was
    last = capfd.readouterr().out.splitlines()[-1]
    assert film.is_file() and ("PICTURE CHECK DID NOT FINISH" in last) == says
    if says:
        assert f'picture_check.py" "{film}" --project "{designed}"' in last


@pytest.mark.parametrize("body", ["process.exit(1);", "fs.writeFileSync(out, 'half a film');", GATE + "process.exit(86);"])
def test_a_failed_fast_reel_is_drawn_the_ordinary_way_and_says_so(designed, seeds, monkeypatch, capsys, body):
    cut_in_software(monkeypatch, seeds); calls = []; ordinary(monkeypatch, seeds, calls)
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(designed, body))
    assert render_slices.frames(render(designed, args("back"), gpu=True), 1, 30) == 30
    assert len(calls) == 1 and "the ordinary way" in capsys.readouterr().out


def test_the_switches_bring_back_the_old_route(designed, seeds, monkeypatch):
    cut_in_software(monkeypatch, seeds); calls = []; ordinary(monkeypatch, seeds, calls)
    monkeypatch.setattr(render_slices, "FAST", False); monkeypatch.setattr(render_slices, "DRAW_4K", False)
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(designed, "throw Error('not this one');"))
    assert render_slices.frames(render(designed, args("old"), gpu=True), 1, 30) == 30
    assert len(calls) == 1 and "4k" not in calls[0]


def test_little_disk_space_draws_the_review_at_1080p(designed, seeds, monkeypatch, capsys):
    monkeypatch.setattr(render_slices, "DRAW_4K", True)
    cut_in_software(monkeypatch, seeds); calls = []; ordinary(monkeypatch, seeds, calls)
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(designed, "process.exit(1);"))
    monkeypatch.setattr(render_slices.shutil, "disk_usage", lambda _p: SimpleNamespace(free=1 << 30))
    assert render_slices.frames(render(designed, args("small"), gpu=True), 1, 30) == 30
    assert "4k" not in calls[0] and "too little to draw" in capsys.readouterr().out


def test_a_reel_that_never_draws_is_ended_with_its_folder(full, tmp_path, monkeypatch):
    import psutil
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(tmp_path, "setInterval(() => {}, 1000);"))
    (full / "tools/build.mjs").write_text("import fs from 'node:fs'; fs.writeFileSync('index.html', '');")
    with long.Render(tmp_path, opts("stop"), "nvenc") as job:
        reel = render_slices.Reel(job, full, 1, "--reel=", [{"id": "a"}], 1, tmp_path / "o.mp4", tmp_path / "o.log")
        assert reel.p.poll() is None
        reel.stop()
        assert not psutil.pid_exists(reel.p.pid) or reel.p.poll() is not None
        assert not reel.w.exists()


def test_a_render_needs_a_name(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["render_slices.py", "work/x"])
    with pytest.raises(SystemExit) as stop:
        render_slices.main()
    assert stop.value.code == 2


def test_rendering_ahead_uses_the_fast_route_and_falls_back(monkeypatch, tmp_path):
    """--warm draws through draw_reel: the fast launcher first, the ordinary command when that stops."""
    ran = []
    fake = tmp_path / "hyperframes.mjs"; fake.write_text("")
    monkeypatch.setattr(render_slices, "HF_BIN", fake)
    for fast_ends, commands in ((0, 2), (86, 3)):
        ran.clear()
        monkeypatch.setattr(render_slices, "run", lambda cmd, *_: ran.append(cmd) or (fast_ends if isinstance(cmd, list) and "render" in cmd else 0))
        assert render_slices.draw_reel(tmp_path, ["a", "b"], tmp_path / "o.mp4", "4k", tmp_path / "o.log") == 0
        assert len(ran) == commands and "4k" in ran[1] and "--reel=a,b" in ran[0]


@pytest.mark.parametrize("late", ["page", "artwork"])
def test_an_edit_saved_while_another_reel_draws_is_not_kept_under_the_old_keys(designed, seeds, monkeypatch, late):
    """Reel 2 copies its page while reel 1 draws. It used to take today's files and keep the picture as the earlier page's."""
    cut_in_software(monkeypatch, seeds); calls = []; ordinary(monkeypatch, seeds, calls)
    monkeypatch.setattr(render_slices, "worker_dir", WORKER_DIR)
    full = designed / "full"; page = full / "tools/build.mjs"; art = full / "assets/still.png"
    art.parent.mkdir(exist_ok=True); art.write_bytes(b"as planned")
    monkeypatch.setattr(render_slices, "HF_BIN", drawer(designed, GATE + f"""
      fs.appendFileSync({json.dumps(str(designed / 'drawn.txt'))}, String(fs.readFileSync('tools/build.mjs', 'utf8').includes('LATER')));
      fs.copyFileSync(fourK ? {json.dumps(str(seeds / '4k.mp4'))} : {json.dumps(str(seeds / '1080.mp4'))}, out);"""))
    real = render_slices.lean_dir

    def edited(job, FULL, i):
        if late == "page": page.write_text(page.read_text() + "// LATER\n")
        else: art.write_bytes(b"another picture")
        return real(job, FULL, i)
    monkeypatch.setattr(render_slices, "lean_dir", edited)
    with pytest.raises((ValueError, SystemExit)):
        render(designed, args("late"), gpu=True)
    if late == "page": assert (designed / "drawn.txt").read_text() == "false"
    else: assert not calls and not list((designed / "slices").rglob("reels/*.mp4"))
