#!/usr/bin/env python3
"""Cuts the clips in tools/clips.json or the writer's tools/selection.json (from build.mjs) from this cut's own footage. Run from work/<id>/full.

  python tools/make_clips.py            the clips designed scenes show, when missing or changed
  python tools/make_clips.py --all      also the clips of scenes that are only footage (fullFace, screenFull)

screen = ../raw/cut.mp4 (his screen), cam = ../raw/cam_cut.mp4 (his camera). Crop and scale only, nothing generated.
Each clip covers its scene's seconds on the cut timeline exactly, at 30 fps. CLIP_SCALE=2 makes them at twice their
stage size for a 4K render; render_slices.py sets it and runs this itself before it renders.

A scene that is only footage is built by ffmpeg straight from the cut (slices.json `ff`), so its clip file is not
needed for a render and is skipped. --all makes those too: for `npx hyperframes preview`, a snapshot of such a scene,
or `hyperframes check` on the whole page. Prepared chapter copies use their own writer-clips/.

Any number of these may run at once in one folder (stills, a preflight and a render each start their own): a clip is made by
one of them, the others wait for that one and take it. A clip and its receipt are only ever replaced by finished files.
"""
import argparse, contextlib, hashlib, json, math, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

K = int(os.environ.get("CLIP_SCALE", "1"))   # 1 for the 1080p review render, 2 for the 4K final
SRC = {"screen": Path("../raw/cut.mp4"), "cam": Path("../raw/cam_cut.mp4")}
# V3 sends the same SHA-256 it used for the slice key. Standalone previews check their local source.
RAW_HASHES = json.loads(os.environ.get("CLAUDE_EDIT_RAW_HASHES", "{}"))
RAW_REVISIONS = json.loads(os.environ.get("CLAUDE_EDIT_RAW_REVISIONS", "{}"))
media_revision = remember_hash = exclusive = None
into_place = os.replace
# Run from work/<id>/full[-X] or use the shipped templates/charcoal/build_kit/tools/ script.
here = Path(__file__).resolve().parent
roots = [Path.cwd().parent.parent.parent]
if here.parts[-4:] == ("templates", "charcoal", "build_kit", "tools"):
    roots.insert(0, here.parents[3])
for root in roots:
    if (root / "tools/long_clips.py").is_file() and (root / "tools/project.py").is_file():
        sys.path.insert(0, str(root / "tools"))
        from long_clips import known_hash, media_revision
        with contextlib.suppress(ImportError):       # a project may stand beside older shared tools
            from long_clips import remember_hash
            from edit_files import exclusive
            from long_clips import into_place
        break
writer = Path(".writer.json").is_file()
page = Path("index.html")
selected = False
if page.is_file():
    with page.open("rb") as f:
        selected = b"<!-- Charcoal chapter selection -->" in f.read(128)
if selected or writer:
    raw = Path("tools/selection.json").read_bytes()
    footer = f"<!-- chapter map {hashlib.sha256(raw).hexdigest()} -->\n".encode()
    if not selected or not page.read_bytes().endswith(footer):
        sys.exit("Rebuild the current chapter selection before making previews.")
    scope = json.loads(raw)
    clips, rows = scope["clips"], scope["slices"]
else:
    clips = json.loads(Path("tools/clips.json").read_bytes())
    sl = Path("tools/slices.json")
    rows = json.loads(sl.read_bytes()) if sl.is_file() else []
    if isinstance(rows, dict):
        rows = rows.get("slices", [])
FF = {s["id"]: s.get("frames") for s in rows if s.get("ff")}
# tools/holds.json: pauses added to the project's media that raw/cut.mp4 does not have.
HOLDS = json.loads(Path("tools/holds.json").read_text()) if Path("tools/holds.json").exists() else []


def raw_t(t):
    """A time of the project (with its added and removed stretches) -> the time of raw/cut.mp4. HOLDS = [[at, d], ...]:
    at a time `at` of raw/cut.mp4, d seconds were added (d > 0) or the d seconds before it removed (d < 0)."""
    c = 0
    for at, d in sorted(HOLDS):
        if t >= at + c + d - 1e-6: c += d            # after this change
        elif t > at + c + min(d, 0): return at       # inside an added stretch: no such moment in raw/cut.mp4
        else: break
    return t - c


def picture_t(t):
    """The second to seek to so the clip's first frame has a picture (long_evidence.on_picture, the same rule).
    In a 30 fps recording the next picture can come more than half a frame after t: the clip then began one frame late."""
    try:
        fps = json.loads((SRC["screen"].parent / "edl.json").read_bytes()).get("fps", 60)
    except (OSError, ValueError):
        fps = 60
    if fps >= 59:
        return t
    up = math.ceil(t * fps - 1e-3) / fps
    return round(up - 0.004, 4) if up - t > 0.0155 else t


# raw/cut_frames.json (rawcut.py render): which pieces, by content, each cut file is joined from.
# Used by default on Windows, elsewhere only with CLIP_REUSE=1; 0 ignores it.
try:
    TIMELINE = json.loads(Path("../raw/cut_frames.json").read_bytes()) if os.environ.get("CLIP_REUSE", "1" if sys.platform == "win32" else "0") != "0" else {}
except (OSError, ValueError):
    TIMELINE = {}


def shown(recipe):
    """What a clip's frames are, whatever their place in the cut: [[piece sha256, first frame, frames], ...] as one hash.

    After his Approve the whole cut file is new, but most shots show the same encoded frames a little earlier or later.
    A clip made from exactly those frames is still right. None (then only an exact recipe counts) when the cut has no
    record for these bytes, does not run at 30 fps, or the clip leaves the cut."""
    row = TIMELINE.get(SRC[recipe["src"]].name) if isinstance(TIMELINE, dict) else None
    if not isinstance(row, dict) or row.get("sha256") != recipe["raw_sha256"] or row.get("fps") != 30:
        return None
    # ffmpeg's -ss drops the frames before the asked time; the first one shown is the next whole frame. When that one is
    # half a frame or more away, the file's own clock starts one frame in, so that belongs to what the clip is.
    ms = round(recipe["start"] * 1000)
    first = -(-ms * 30 // 1000)
    wait = first * 1000 - ms * 30
    want, at, out = recipe["frames"], 0, [(wait > 500) - (wait < 500)]
    for piece, n in row["pieces"]:
        a, b = max(first, at), min(first + want, at + n)
        if a < b:
            out.append([piece, a - at, b - a])
        at += n
    if first < 0 or sum(o[2] for o in out[1:]) != want:
        return None
    return hashlib.sha256(json.dumps(out).encode()).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def source_key(src):
    """Hash unbound footage once. Recheck the renderer's source revision when present."""
    path, fresh = SRC[src], False
    rev = media_revision(path) if media_revision else None
    expected = RAW_HASHES.get(src)
    if rev and expected and RAW_REVISIONS.get(src) == rev:
        value = expected
    else:
        value = known_hash(path, rev) if rev else None
        fresh = not value
        value = value or sha(path)
    if (expected and expected != value) or (rev and media_revision(path) != rev):
        raise ValueError(f"cut changed before preparing clips from {path}")
    if fresh and rev and remember_hash:
        remember_hash(path, rev, value)
    return value, rev


def chapter_folders():
    """Only borrow from local chapter copies of this episode. Never write to them."""
    if writer or Path.cwd().name != "full":
        return
    for slot in sorted(Path.cwd().parent.glob("full-*")):
        folder = slot / "writer-clips"
        receipt = slot / ".writer.json"
        if (slot == slot.resolve() and receipt.is_file() and receipt.resolve() == receipt
                and folder.is_dir() and folder.resolve() == folder):
            yield folder


def match(path, recipe, rev):
    """Return the expected byte hash only for an exact recipe. Check the actual bytes separately."""
    side = path.with_suffix(".json")
    try:
        if (not side.is_file() or not path.is_file() or side.resolve() != side.absolute()
                or path.resolve() != path.absolute() or not path.stat().st_size):
            return None
        saved = json.loads(side.read_bytes())
        if not isinstance(saved, dict):
            return None
        checksum = saved.pop("clip_sha256", None)
        # Older chapter copies recorded a revision of the same local raw file.
        if rev and "raw_sha256" not in saved and saved.get("raw_revision") == rev:
            saved.pop("raw_revision")
            saved["raw_sha256"] = recipe["raw_sha256"]
        frames = saved.pop("shown", None)
        want = {key: value for key, value in recipe.items() if key != "shown"}
        if frames and frames == recipe.get("shown"):              # the same frames at another place in a newer cut
            saved.update({key: want[key] for key in ("start", "end", "raw_sha256")})
        return checksum if saved == want else None
    except (OSError, ValueError):
        return None


@contextlib.contextmanager
def turn(out):
    """One process at a time makes a clip. The lock ends with its process, however that ends. Without one (older shared
    tools, a folder that cannot lock, ten minutes of waiting) the clip is made here too: nobody writes into another's file."""
    with contextlib.ExitStack() as held:
        if exclusive:
            with contextlib.suppress(OSError):
                held.enter_context(exclusive(Path(".hyperframes/clip-locks") / f"{out.parent.name}-{out.stem}.lock", timeout=600))
        yield


def publish(stage, out, recipe, checksum, rev):
    if rev and media_revision(SRC[recipe["src"]]) != rev:
        raise ValueError("cut changed while preparing a clip")
    receipt = stage.with_suffix(".json")
    receipt.write_text(json.dumps(dict(recipe, clip_sha256=checksum), sort_keys=True), encoding="utf8")
    into_place(stage, out)
    into_place(receipt, out.with_suffix(".json"))


def make(c, source, chapters):
    out = Path(c["file"])
    with turn(out):
        try:
            return cut(c, out, source, chapters)
        except PermissionError as error:
            return f"FAIL  {c['id']}: {out.name} is in use by another program ({error}). Run it again in a moment."


def cut(c, out, source, chapters):
    source_hash, rev = source
    x, y, w, h = c["crop"]
    # A full shot starts and ends on snapped frames. Rounding its duration can be one frame short.
    frames = FF.get(c.get("footage")) or round((c["end"] - c["start"]) * 30 + 1e-6)
    width, height = ((c[axis] * K + 1) // 2 * 2 for axis in ("w", "h"))
    recipe = {key: c[key] for key in ("src", "crop", "w", "h")}
    recipe.update(start=round(picture_t(raw_t(c["start"])), 3), end=round(raw_t(c["end"]), 3),
                  k=K, frames=frames, raw_sha256=source_hash)
    frames_shown = shown(recipe)
    if frames_shown:
        recipe["shown"] = frames_shown
    checksum = match(out, recipe, rev)
    if checksum and sha(out) == checksum:
        side = out.with_suffix(".json")
        receipt = json.dumps(dict(recipe, clip_sha256=checksum), sort_keys=True)
        if side.read_text(encoding="utf8") != receipt:            # the clip stands, its place in the cut moved
            fresh = out.with_suffix(f".json.{os.getpid()}")
            fresh.write_text(receipt, encoding="utf8")
            into_place(fresh, side)
        return f"ok    {c['id']}"

    # Copy independently, then hash the staged bytes. A chapter may still be changing.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".cut-", ignore_cleanup_errors=True) as td:
        stage = Path(td) / "new.mp4"
        for folder in chapters:
            candidate = folder / out.name
            checksum = match(candidate, recipe, rev)
            if not checksum:
                continue
            try:
                shutil.copyfile(candidate, stage)
                if sha(stage) == checksum:
                    break
            except OSError:
                pass
            stage.unlink(missing_ok=True)
        else:
            checksum = None
        if checksum:
            publish(stage, out, recipe, checksum, rev)
            return f"copied {c['id']}"

        # Keep the previous complete pair usable if FFmpeg fails or a seek runs short.
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-ss", f"{recipe['start']:.3f}", "-i", str(SRC[c["src"]]),
               "-frames:v", str(frames), "-an", "-vf", f"fps=30,crop={w}:{h}:{x}:{y},scale={width}:{height}:flags=lanczos",
               "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-g", "30", "-pix_fmt", "yuv420p", str(stage)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            return f"FAIL  {c['id']}: {r.stderr[-300:]}"
        data = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                                        "-show_entries", "stream=width,height,nb_read_packets", "-of", "json", str(stage)])
        stream = (json.loads(data).get("streams") or [{}])[0]
        if (stream.get("width"), stream.get("height"), str(stream.get("nb_read_packets"))) != (width, height, str(frames)):
            return f"FAIL  {c['id']}: expected {width}x{height} and {frames} frames, got {stream}"
        publish(stage, out, recipe, sha(stage), rev)
    return f"made  {c['id']} ({frames} frames)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--preview-files", nargs="*", help="only these local files for an isolated layout preview")
    args = parser.parse_args()
    only = set(args.preview_files) if args.preview_files is not None else None
    folder = Path("writer-clips" if writer else "assets/clips")
    if folder.resolve() != folder.absolute():
        raise ValueError(f"expected a local {folder} directory")
    folder.mkdir(parents=True, exist_ok=True)
    pending = {}
    for c in clips:
        if only is not None and c["file"] not in only:
            continue
        if c.get("footage") in FF and not args.all and only is None:
            continue
        out = Path(c["file"])
        if (out.parent != folder or out.suffix != ".mp4" or out.resolve() != out.absolute()
                or out.with_suffix(".json").resolve() != out.with_suffix(".json").absolute()):
            raise ValueError(f"invalid clip path: {out}")
        if pending.setdefault(out, c) != c:
            raise ValueError(f"conflicting clip recipes for {out}")
    if only and only != {c["file"] for c in pending.values()}:
        raise ValueError("preview references a clip missing from the current build")
    keys = {src: source_key(src) for src in {c["src"] for c in pending.values()}}
    chapters = list(chapter_folders()) if pending else []
    with ThreadPoolExecutor(int(os.environ.get("CLAUDE_EDIT_CLIP_WORKERS", "3"))) as ex:
        lines = list(ex.map(lambda c: make(c, keys[c["src"]], chapters), pending.values()))
    if any(rev and media_revision(SRC[src]) != rev for src, (_, rev) in keys.items()):
        raise ValueError("cut changed during clip preparation")
    for line in lines:
        print(line)
    copied = sum(line.startswith("copied ") for line in lines)
    print(f"{len(lines)} of {len(clips)} clips needed ({len(clips) - len(lines)} skipped, {copied} from chapters)")
    return 1 if any(x.startswith("FAIL") for x in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
