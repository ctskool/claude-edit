"""The charcoal kit's footage.py: the right picture for a second, one small copy per clip, clips the kit can use, and nothing
that a render reads. Small generated clips; the graphics card is not needed. (tools/footage.py is test_creative_footage.py.)"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path.insert(0, str(ROOT / "tools"))
import edit_files
import gpu_lock

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
SCRIPT = KIT / "footage.py"
W, H = 320, 180


def load(path=SCRIPT, name="kit_footage"):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fo = load()


# ---- clips whose every frame says which one it is: eight blocks, black or white ----
def picture(n):
    a = np.full((H, W, 3), 60, np.uint8)
    for bit in range(8):
        x, y = 20 + (bit % 4) * 72, 30 + (bit // 4) * 70
        a[y:y + 56, x:x + 60] = 235 if n >> bit & 1 else 16
    return a


def number(image, box=(0, 0, W, H)):
    im = image if isinstance(image, Image.Image) else Image.open(image)
    im = im.convert("L")
    k = im.width / box[2]
    out = 0
    for bit in range(8):
        x, y = 50 + (bit % 4) * 72 - box[0], 58 + (bit // 4) * 70 - box[1]
        out |= (im.getpixel((int(x * k), int(y * k))) > 125) << bit
    return out


def clip(path, frames=60, times="N/30", *before, codec=("-c:v", "libx264", "-preset", "ultrafast", "-crf", "12"), after=(), rate=30, first=0):
    """times: when frame N starts, an ffmpeg expression in seconds."""
    path.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *before, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(rate), "-i", "-",
                        "-filter_complex", f"[{1 if before else 0}:v]settb=1/60000,setpts='({times})/TB',format=yuv420p[v]", "-map", "[v]",
                        *(("-map", "0:a", "-c:a", "aac") if before else ()), "-fps_mode", "passthrough", "-enc_time_base", "1:60000", *codec, *after, str(path)],
                       input=b"".join(picture(n).tobytes() for n in range(first, first + frames)), capture_output=True)
    assert r.returncode == 0, r.stderr.decode()
    return path


SOUND = ("-f", "lavfi", "-t", "3", "-i", "sine=440")
KINDS = {
    "steady 30": lambda p: clip(p / "a.mp4"),
    "steady 60": lambda p: clip(p / "a.mp4", 120, "N/60", rate=60),
    "film 24": lambda p: clip(p / "a.mp4", 48, "N/24", rate=24),
    "uneven times": lambda p: clip(p / "a.mp4", 60, "N/30+0.011*mod(N\\,3)+0.4*gte(N\\,20)"),
    "picture after the sound": lambda p: clip(p / "a.mp4", 60, "0.35+N/30", *SOUND),
    "clock starts at five": lambda p: clip(p / "a.mkv", 60, "5+N/30", after=("-copyts",)),
    "b-frames": lambda p: clip(p / "a.mp4", codec=("-c:v", "libx264", "-preset", "medium", "-bf", "3", "-g", "250", "-crf", "14")),
}


@pytest.fixture
def film(tmp_path):
    home = tmp_path / "work/1201-film"
    for f in ("raw", "capture", "shared", "full-A/tools", "full-A/assets/media", "full/assets", "full/tools"):
        (home / f).mkdir(parents=True)
    return home


ENCODERS = fo.encoders


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    """No card, no job of this computer in the way, no background process unless a test asks."""
    monkeypatch.setenv("CLAUDE_EDIT_FOOTAGE_PROXY", "1")
    real = fo.recipes
    monkeypatch.setattr(fo, "recipes", lambda *a: list(real(*a))[1:])
    monkeypatch.setattr(fo, "encoders", lambda: [([], ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "8", "-g", "15", "-bf", "0"])])
    monkeypatch.setattr(gpu_lock, "LOCK", tmp_path / "work/.gpu-lock")
    monkeypatch.setattr(fo, "_seen", [float("inf"), None])                 # long_warm.busy() looks at the whole computer


def starts(path):
    """When each frame starts, counted from where -ss counts."""
    begin = fo.probe(path)["begin"]
    return [t - begin for t in fo.frame_times(path)]


def expected(times, t):
    return max([i for i, s in enumerate(times) if s <= t + .001], default=0)


def shots(home, clip_path, at, tmp, **more):
    """The pictures the tool puts on its sheet, as numbers."""
    seen = []
    real = fo.stills.small
    fo.stills.small = lambda file, cell: seen.append((Path(file).name, number(file))) or real(file, cell)
    try:
        a = fo.argparse.Namespace(**{"at": at, "start": None, "to": None, "every": None, "count": None, "crop": None, "cell": None, "full": False, "words": False, **more})
        paths, text = fo.look(home, clip_path, a, tmp, "x")
    finally:
        fo.stills.small = real
    assert all(p.is_file() for p in paths)
    return [n for _, n in seen], text


# ---- the picture of a second ----
@pytest.mark.parametrize("kind", KINDS)
def test_a_second_shows_the_frame_on_screen(kind, film, tmp_path):
    src = KINDS[kind](film / "shared")
    times = starts(src)
    asked = [t for i in (0, 7, 20, len(times) - 1) for t in (times[i], times[i] + .012, max(0, times[i] - .004))]
    end = fo.probe(src)["end"]
    asked = [t for t in asked if t < end]
    want = [expected(times, t) for t in asked]
    out = tmp_path / "out"
    out.mkdir()
    small, text = shots(film, src, asked, out)
    assert "small copy, just made" in text
    key = fo.identity(src)
    copy, info = fo.ready(film, key)
    assert starts(copy) == pytest.approx([t - info["off"] for t in times], abs=.0006)
    full, text = shots(film, src, asked[3:9], out, full=True)
    assert "from the source" in text
    assert small == want
    assert full == want[3:9]
    assert abs(info["end"] - times[-1] - 1 / info["fps"]) < .03               # and it knows where the film ends


@pytest.mark.parametrize("kind", KINDS)
def test_a_cut_shows_what_the_sheet_showed(kind, film, tmp_path):
    src = KINDS[kind](film / "shared")
    times = starts(src)
    begin = times[12] + .009
    assert fo.main([str(film / "full-A"), "--cut", f"c={src.name}:{begin:.4f}:{begin + 1:.4f}", f"fast={src.name}:{begin:.4f}:{begin + 1:.4f}:speed=2"]) == 0
    for name, speed, n in (("c", 1, 30), ("fast", 2, 15)):
        out = film / f"full-A/assets/media/{name}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-fps_mode", "passthrough", str(tmp_path / f"{name}-%03d.png")], check=True)
        got = [number(p) for p in sorted(tmp_path.glob(f"{name}-*.png"))]
        assert got == [expected(times, begin + i / 30 * speed) for i in range(n)]


def test_crops_are_in_source_pixels(film, tmp_path):
    src = clip(film / "shared/a.mp4")
    box = (0, 20, 160, 160)
    a = fo.argparse.Namespace(at=[1.], start=None, to=None, every=None, count=None, crop=list(box), cell=160, full=False, words=False)
    (page,), _ = fo.look(film, src, a, tmp_path, "x")
    with Image.open(page) as im:
        im = im.convert("L")
        assert im.width == 160
        for bit in (0, 1, 4, 5):                                            # the four blocks in that half
            x, y = 50 + (bit % 4) * 72, 58 + (bit // 4) * 70 - 20
            assert (im.getpixel((x, y)) > 125) == bool(30 >> bit & 1)
    with pytest.raises(fo.Refused, match="not inside"):
        fo.look(film, src, fo.argparse.Namespace(**{**vars(a), "crop": [200, 0, 200, 100]}), tmp_path, "x")


# ---- the small copy ----
def test_five_ask_at_once_and_one_is_made(film):
    src = clip(film / "shared/a.mp4", 90)
    log = film / "made.txt"
    code = f"""
import importlib.util, sys
sys.path.insert(0, {str(ROOT / 'tools')!r})
s = importlib.util.spec_from_file_location('f', {str(SCRIPT)!r}); fo = importlib.util.module_from_spec(s); s.loader.exec_module(fo)
real = fo.recipes
def once(*a):
    open({str(log)!r}, 'a').write('made\\n')
    return list(real(*a))[1:]
fo.recipes = once
sys.exit(fo.main([{str(film / 'full-A')!r}, 'a', '--count', '4']))
"""
    running = [subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(5)]
    for p in running:
        out, err = p.communicate(timeout=60)
        assert p.returncode == 0 and "sheet " in out, out + err
    assert log.read_text().split() == ["made"]
    assert [p.suffix for p in (film / ".footage/small").iterdir() if p.suffix != ".json"] == [".mp4"]


def test_a_half_made_copy_is_never_read(film, monkeypatch):
    src = clip(film / "shared/a.mp4")
    key = fo.identity(src)
    folder = fo.cache(film) / "small"
    folder.mkdir()
    (folder / f"{key}.999.part").write_bytes(b"half")                       # somebody was stopped here
    (folder / f"{key}.json").write_text(json.dumps({"same": True}))
    assert fo.ready(film, key) is None
    seen = []
    real = os.replace
    monkeypatch.setattr(fo.os, "replace", lambda a, b: (seen.append(fo.ready(film, key)), real(a, b)))
    assert fo.make_small(film, src, key)
    assert seen[-1] is None and fo.ready(film, key)
    assert not list(folder.glob("*.part"))


def test_another_file_under_the_same_name(film, tmp_path):
    src = clip(film / "shared/a.mp4", 60)
    stamp = src.stat()
    assert shots(film, src, [1.], tmp_path)[0] == [30]
    other = clip(tmp_path / "b.mp4", 60, first=100)
    body = other.read_bytes()
    src.write_bytes(body[:stamp.st_size].ljust(stamp.st_size, b"\0"))        # same size, same write time
    os.utime(src, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert src.stat().st_size == stamp.st_size and src.stat().st_mtime_ns == stamp.st_mtime_ns
    old = fo.identity(src)
    src.write_bytes(body)
    assert shots(film, src, [1.], tmp_path)[0] == [130]
    assert old != fo.identity(src)
    linked = tmp_path / "linked.mp4"
    os.link(src, linked)
    assert fo.identity(linked) == fo.identity(src)                           # another name for the same bytes keeps its copy


def test_a_copy_with_other_frames_is_not_used(film, tmp_path, monkeypatch):
    src = clip(film / "shared/a.mp4")
    real = fo.recipes
    monkeypatch.setattr(fo, "recipes", lambda *a: [[x if x != "passthrough" else "cfr" for x in c[:-1]] + ["-r", "15", c[-1]] for c in real(*a)])
    got, text = shots(film, src, [1., 1.5], tmp_path)
    assert got == [30, 45] and "from the source" in text
    assert fo.ready(film, fo.identity(src)) is None


def test_a_long_clip_is_not_waited_for(film, tmp_path, monkeypatch):
    src = clip(film / "shared/a.mp4")
    monkeypatch.setattr(fo, "QUICK", 0)
    asked = []
    monkeypatch.setattr(fo, "ahead", lambda home, first=None: asked.append(first))
    got, text = shots(film, src, [1.], tmp_path)
    assert got == [30] and "being made" in text and asked == [src]


def test_a_computer_without_a_card_looks_and_cuts(film, tmp_path, monkeypatch):
    """ffmpeg does not start at all when it is told to read or write with a card that is not there."""
    real, refused = fo.run, []

    def run(cmd):
        if {"cuda", "h264_nvenc"} & {str(c) for c in cmd}:
            refused.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, "", "no card")
        return real(cmd)
    monkeypatch.setenv("CLAUDE_EDIT_FOOTAGE_PROXY", "0")         # the source itself, not the copy these tests make without a card
    monkeypatch.setattr(fo, "encoders", ENCODERS)
    monkeypatch.setattr(fo, "run", run)
    src = clip(film / "shared/a.mp4")
    assert shots(film, src, [1.], tmp_path)[0] == [30]
    assert fo.main([str(film / "full-A"), "--cut", "one=a:0.5:1.5"]) == 0
    assert (film / "full-A/assets/media/one.mp4").is_file() and len(refused) == 2


def test_switched_off(film, tmp_path, monkeypatch, capsys):
    src = clip(film / "shared/a.mp4")
    monkeypatch.setenv("CLAUDE_EDIT_FOOTAGE_PROXY", "0")
    assert shots(film, src, [1.], tmp_path)[0] == [30]
    assert fo.prepare(film) == 0 and "nothing prepared" in capsys.readouterr().out
    assert not (film / ".footage/small").exists()


# ---- the command ----
def test_look_names_words_and_mistakes(film, capsys):
    clip(film / "raw/cut.mp4")
    clip(film / "capture/plates/demo_app.mp4")
    (film / "raw/cut_words.json").write_text(json.dumps([["this", 0.2, 0.5, 1], ["can", .6, .8, 2], ["build", 1.0, 1.4, 3]]))
    assert fo.main([str(film / "full-A"), "raw/cut.mp4", "demo_app", "--from", "0.5", "--to", "1.5", "--every", "0.5", "--words"]) == 0
    out = capsys.readouterr().out
    assert "raw/cut.mp4: 2 pictures, 0.5 to 1 s of 2 s" in out and "can@0.6 build@1" in out and out.count("sheet ") == 2
    assert fo.words_for((film / "raw/cut.mp4").resolve(), film).at(1.1) == "this can [build]"
    assert fo.main([str(film), "nothere"]) == 2 and "capture/plates/demo_app.mp4" in capsys.readouterr().err
    assert fo.main([str(film), "demo_app", "--at", "1,7"]) == 1 and "the clip ends at 2 s" in capsys.readouterr().out
    assert fo.main([str(film), "demo_app", "--at", "1,2"]) == 0 and "2 pictures" in capsys.readouterr().out     # exactly its length: its last picture
    clip(film / "capture/plates/fast/demo_app.mp4", 10)                         # another version, one folder down: the bare name stays the first
    assert fo.find("demo_app", film, None) == (film / "capture/plates/demo_app.mp4").resolve()
    clip(film / "shared/demo_app.mp4", 10)
    assert fo.main([str(film), "demo_app"]) == 2 and "more than one clip" in capsys.readouterr().err


def test_media_page_names_clips_elsewhere(film, tmp_path):
    a = clip(tmp_path / "other job/film/x_4k.mp4", 10)
    b = clip(film / "shared/b.mp4", 10)
    (film / "MEDIA.md").write_text(f"| `{(tmp_path / 'other job').as_posix()}` | `film/x_4k.mp4` |\n`capture/*.mp4` `missing.mp4` shared/b.mp4\n", encoding="utf8")
    assert fo.clips(film) == [b, a.resolve()]


# ---- cuts ----
def streams(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,pix_fmt,color_range,color_space,color_transfer,color_primaries,has_b_frames"
                        ":packet=flags", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout)


def test_a_joined_video_keeps_the_clip_it_has(film, capsys):
    """The join refuses another file under a name it has. The writer hears it at the cut, not the lead at the join."""
    clip(film / "shared/a.mp4", 60, "N/30")
    out = film / "full-A/assets/media/one.mp4"
    assert fo.main([str(film / "full-A"), "--cut", "one=a:0:1"]) == 0
    (film / "full/assets/media").mkdir(parents=True, exist_ok=True)
    shutil.copy2(out, film / "full/assets/media/one.mp4")
    before = out.read_bytes()
    capsys.readouterr()
    assert fo.main([str(film / "full-A"), "--cut", "one=a:0.5:1.5"]) != 0
    assert "one2" in "".join(capsys.readouterr()) and out.read_bytes() == before
    assert fo.main([str(film / "full-A"), "--cut", "one2=a:0.5:1.5"]) == 0


def test_a_cut_is_made_the_way_the_kit_wants_it(film, capsys):
    src = clip(film / "shared/a.mp4", 60, "N/30", *SOUND)
    out = film / "full-A/assets/media/one.mp4"
    assert fo.main([str(film / "full-A"), "--cut", "one=a:0.5:1.5:crop=0,0,161,90:scale=320"]) == 0
    assert "320x180  30 frames = 1 s" in capsys.readouterr().out
    data = streams(out)
    (v,) = data["streams"]                                                  # no sound
    assert (v["width"], v["height"], v["r_frame_rate"], v["pix_fmt"], v["has_b_frames"]) == (320, 180, "30/1", "yuv420p", 0)
    assert [v[k] for k in ("color_range", "color_space", "color_transfer", "color_primaries")] == ["tv", "bt709", "bt709", "bt709"]
    assert [i for i, p in enumerate(data["packets"]) if "K" in p["flags"]] == [0, 15]
    before = out.stat().st_mtime_ns
    assert fo.main([str(film / "full-A"), "--cut", "one=a:0.5:1.5:crop=0,0,161,90:scale=320"]) == 0
    assert "already there" in capsys.readouterr().out and out.stat().st_mtime_ns == before
    out.write_bytes(b"somebody else's")
    assert fo.main([str(film / "full-A"), "--cut", "one=a:0.5:1.5:crop=0,0,161,90:scale=320"]) == 0
    assert "made" in capsys.readouterr().out and out.stat().st_size > 1000


def test_a_capture_keeps_its_colours(film, tmp_path):
    """Page captures come as full range with the older matrix; the kit wants normal range bt709."""
    src = film / "shared/page.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "gradients=s=640x360:r=30:d=1:c0=0x101820:c1=0x806030:seed=2", "-vf", "scale=out_color_matrix=bt601:out_range=pc,format=yuvj420p",
                    "-c:v", "libx264", "-qp", "4", "-color_range", "pc", "-colorspace", "bt470bg", str(src)], check=True)
    assert fo.main([str(film / "full-A"), "--cut", "page=page:0:0.5"]) == 0

    def colours(file):
        out = tmp_path / (file.stem + file.parent.name + ".png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(file), "-frames:v", "1", "-vf", f"scale=out_range=pc:flags={fo.TRUE},format=gbrp", str(out)], check=True)
        return np.asarray(Image.open(out).convert("RGB"), float)
    shift = (colours(film / "full-A/assets/media/page.mp4") - colours(src)).mean((0, 1))
    assert abs(shift).max() < .4, shift                                      # it was -1.3 on green without fo.TRUE


def test_a_clip_that_runs_out_is_refused(film, tmp_path, capsys):
    clip(film / "shared/a.mp4")                                             # 2 s
    media = film / "full-A/assets/media"
    assert fo.main([str(film / "full-A"), "--cut", "x=a:1:2.5", "y=a:1:2"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  x: a.mp4 ends at 2 s, 0.5 s before the 2.5 s" in out and "made  y.mp4" in out
    assert [p.name for p in media.iterdir()] == ["y.mp4"]                   # no half file, no aside folder
    assert fo.main([str(film / "full-A"), "--cut", "x=a:1:2.5:hold=0", "z=a:1:end:hold=1"]) == 0
    out = capsys.readouterr().out
    assert "45 frames" in out and "still for the last 0.5 s" in out and "60 frames" in out
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(media / "z.mp4"), "-fps_mode", "passthrough", str(tmp_path / "z-%03d.png")], check=True)
    assert [number(p) for p in sorted(tmp_path.glob("z-*.png"))] == [*range(30, 60), *[59] * 30]


def test_a_clip_that_says_it_is_longer_than_it_is(film, monkeypatch, capsys):
    clip(film / "shared/a.mp4")
    real = fo.probe
    monkeypatch.setattr(fo, "probe", lambda p: {**real(p), "end": 9.})
    old = film / "full-A/assets/media/x.mp4"
    old.write_bytes(b"the clip from before")
    assert fo.main([str(film / "full-A"), "--cut", "x=a:1:3"]) == 1
    assert "runs out of pictures" in capsys.readouterr().out and old.read_bytes() == b"the clip from before"
    assert fo.main([str(film / "full-A"), "--cut", "x=a:5:6"]) == 1           # nothing at all came out
    assert "runs out of pictures" in capsys.readouterr().out and old.read_bytes() == b"the clip from before"


@pytest.mark.parametrize("spec, why", [("x=a", "cannot read"), ("x=a:2:1", "no sense"), ("x=a:0:1:crop=1,2", "no sense"), ("x=a:0:1:speed=0", "no sense"),
                                       ("x=a:0:1:zoom=2", "cannot read"), ("../x=a:0:1", "cannot read"), ("x=b:0:1", "no clip b")])
def test_cuts_that_cannot_be_read(film, spec, why, capsys):
    clip(film / "shared/a.mp4", 10)
    assert fo.main([str(film / "full-A"), "--cut", spec]) == 2 and why in capsys.readouterr().err


def test_a_cut_needs_a_copy(film, capsys):
    clip(film / "shared/a.mp4", 10)
    assert fo.main([str(film), "--cut", "x=a:0:0.2"]) == 2 and "full-X" in capsys.readouterr().err
    assert fo.main([str(film / "full-A"), "--cut", "x=a:0:0.2", "X=a:0:0.1"]) == 2 and "two clips called" in capsys.readouterr().err


# ---- ahead ----
def test_prepare_makes_everything_once(film, capsys):
    clip(film / "raw/cut.mp4")
    clip(film / "capture/p.mp4")
    clip(film / "shared/s.mp4")
    (film / "shared/broken.mp4").write_bytes(b"no film")
    assert fo.main([str(film), "--prepare"]) == 0
    out = capsys.readouterr().out
    assert "3 small copies and 3 overview sheet(s)" in out and "shared/broken.mp4: no readable picture in it" in out
    assert sorted(p.name for p in (film / ".footage/overview").glob("*.jpg")) == ["capture_p.jpg", "raw_cut.jpg", "shared_s.jpg"]
    assert fo.main([str(film), "--prepare"]) == 0 and "0 small copies and 0 overview" in capsys.readouterr().out
    (film / "shared/s.mp4").unlink()                                        # its copy goes with it
    fo.prepare(film)
    assert len(list((film / ".footage/small").glob("*.mp4"))) == 2


def test_prepare_gives_way_to_a_render(film, monkeypatch, capsys):
    src = clip(film / "shared/s.mp4", 250)
    real = fo.recipes
    monkeypatch.setattr(fo, "recipes", lambda *a: [[c[0], "-re", *c[1:]] for c in real(*a)])          # about eight seconds
    (film / ".footage").mkdir()
    done = threading.Thread(target=fo.prepare, args=(film,))
    done.start()
    small = film / ".footage/small"
    until = time.time() + 20
    while not list(small.glob("*.part")) and time.time() < until:
        time.sleep(.05)
    assert list(small.glob("*.part"))
    gpu_lock.LOCK.mkdir(parents=True)
    (gpu_lock.LOCK / "owner.json").write_text(json.dumps({"who": "the final", "pid": os.getpid()}))
    t = time.time()
    while list(small.glob("*.part")) and time.time() < t + 10:
        time.sleep(.05)
    assert time.time() - t < 3 and not list(small.glob("*.mp4"))             # stopped, and nothing of it left
    time.sleep(1)
    assert done.is_alive() and not list(small.glob("*.part"))                # it waits
    monkeypatch.setattr(fo, "recipes", real)
    shutil.rmtree(gpu_lock.LOCK)
    done.join(30)
    assert not done.is_alive() and fo.ready(film, fo.identity(src))
    out = capsys.readouterr().out
    assert "stopped for the final" in out and "waiting for the final" in out


def test_a_dead_holder_is_nobody(film):
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    gpu_lock.LOCK.mkdir(parents=True)
    (gpu_lock.LOCK / "owner.json").write_text(json.dumps({"who": "crashed", "pid": gone.pid}))
    assert fo.busy() is None


# ---- after_cut.py starts it, and nothing of the video knows about it ----
def after_cut():
    sys.path.insert(0, str(KIT))
    try:
        return load(KIT / "after_cut.py", "kit_after_cut")
    finally:
        sys.path.remove(str(KIT))


def test_after_cut_starts_it_and_never_fails_for_it(film, monkeypatch, capsys):
    ac = after_cut()
    (film / "after-cut").mkdir()
    calls = []
    monkeypatch.setattr(ac.subprocess, "Popen", lambda cmd, **k: calls.append((cmd, k)))
    ac.footage_ahead(film)
    (cmd, how), = calls
    assert cmd[-3:] == [str(KIT / "footage.py"), str(film), "--prepare"] and how["stdin"] == subprocess.DEVNULL

    def no(*a, **k):
        raise OSError("no more processes")
    monkeypatch.setattr(ac.subprocess, "Popen", no)
    ac.footage_ahead(film)
    assert "not being made (no more processes)" in capsys.readouterr().err


def test_after_cut_does_not_wait(film):
    ac = after_cut()
    (film / "after-cut").mkdir()
    clip(film / "shared/s.mp4", 10)
    t = time.time()
    ac.footage_ahead(film)
    assert time.time() - t < 2
    log = film / "after-cut/footage.log"
    until = time.time() + 40
    while time.time() < until and "overview sheet(s) made" not in log.read_text(encoding="utf8"):
        time.sleep(.2)
        if "waiting for" in log.read_text(encoding="utf8"):                 # something heavy runs on this computer: it gave way
            (film / "shared/s.mp4").unlink()
            return
    assert "1 small copy and 1 overview" in log.read_text(encoding="utf8")


def test_no_render_reads_it(film):
    import edit_evidence
    import long_evidence
    clip(film / "shared/s.mp4", 10)
    (film / "full/index.html").write_text("<p>film</p>")
    before = edit_evidence.long_build_sources(film)
    fo.prepare(film)
    assert list((film / ".footage/small").glob("*.mp4"))
    assert edit_evidence.long_build_sources(film) == before
    assert (film / ".footage/.gitignore").read_text() == "*\n"
    for text in (Path(long_evidence.__file__), ROOT / "tools/long_keys.py", KIT / "writers.py"):
        assert ".footage" not in text.read_text(encoding="utf8")
