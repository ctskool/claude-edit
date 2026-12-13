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
"""
import hashlib, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

K = int(os.environ.get("CLIP_SCALE", "1"))   # 1 for the 1080p review render, 2 for the 4K final
SRC = {"screen": Path("../raw/cut.mp4"), "cam": Path("../raw/cam_cut.mp4")}
# V3 sends the same SHA-256 it used for the slice key. Standalone previews check their local source.
RAW_HASHES = json.loads(os.environ.get("CLAUDE_EDIT_RAW_HASHES", "{}"))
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


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def source_key(src):
    if RAW_HASHES.get(src):
        return {"raw_sha256": RAW_HASHES[src]}
    # A standalone layout preview need not scan a 4K episode for every scene.
    # Outside a checkout the script still works, hashing each source once.
    root = Path.cwd().parent.parent.parent
    if (root / "tools/edit_files.py").is_file() and (root / "tools/project.py").is_file():
        sys.path.insert(0, str(root / "tools"))
        from edit_files import media_revision
        return {"raw_revision": media_revision(SRC[src])}
    return {"raw_sha256": sha(SRC[src])}


def make(c, source):
    out = Path(c["file"])
    side = out.with_suffix(".json")
    x, y, w, h = c["crop"]
    # A full shot starts and ends on snapped frames. Rounding its duration can be one frame short.
    frames = FF.get(c.get("footage")) or round((c["end"] - c["start"]) * 30 + 1e-6)
    width, height = ((c[axis] * K + 1) // 2 * 2 for axis in ("w", "h"))
    recipe = {key: c[key] for key in ("src", "crop", "w", "h")}
    recipe.update(start=round(raw_t(c["start"]), 3), end=round(raw_t(c["end"]), 3),
                  k=K, frames=frames, **source)
    if out.is_file() and side.is_file():
        try:
            saved = json.loads(side.read_bytes())
            if isinstance(saved, dict) and saved.pop("clip_sha256", None) == sha(out) and saved == recipe:
                return f"ok    {c['id']}"
        except (ValueError, OSError):
            pass

    # Keep the previous complete pair usable if FFmpeg fails or a seek runs short.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".cut-") as td:
        stage = Path(td) / "new.mp4"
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
        receipt = Path(td) / "new.json"
        receipt.write_text(json.dumps(dict(recipe, clip_sha256=sha(stage)), sort_keys=True), encoding="utf8")
        os.replace(stage, out)
        os.replace(receipt, side)
    return f"made  {c['id']} ({frames} frames)"


def main():
    folder = Path("writer-clips" if writer else "assets/clips")
    if folder.resolve() != folder.absolute():
        raise ValueError(f"expected a local {folder} directory")
    folder.mkdir(parents=True, exist_ok=True)
    pending = {}
    for c in clips:
        if c.get("footage") in FF and "--all" not in sys.argv:
            continue
        out = Path(c["file"])
        if (out.parent != folder or out.suffix != ".mp4" or out.resolve() != out.absolute()
                or out.with_suffix(".json").resolve() != out.with_suffix(".json").absolute()):
            raise ValueError(f"invalid clip path: {out}")
        if pending.setdefault(out, c) != c:
            raise ValueError(f"conflicting clip recipes for {out}")
    keys = {src: source_key(src) for src in {c["src"] for c in pending.values()}}
    with ThreadPoolExecutor(3) as ex:
        lines = list(ex.map(lambda c: make(c, keys[c["src"]]), pending.values()))
    for line in lines:
        print(line)
    print(f"{len(lines)} of {len(clips)} clips needed ({len(clips) - len(lines)} skipped)")
    return 1 if any(x.startswith("FAIL") for x in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
