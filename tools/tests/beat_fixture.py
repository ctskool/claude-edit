"""Disposable stand-ins for the deleted editorial project.

Only the cut boundaries are historical, from the committed render evidence.
Callers supply temporary roots. No project footage or downloads required.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("fixtures") / "ivory-metadata.json"
KIT = ROOT / "templates/ivory/build_kit"
sys.path.insert(0, str(ROOT / "tools/beat_render"))
import lock
import store


def editorial():
    """Build an actual lock from seconds, keeping the sub-frame cuts that exposed rounding faults."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    full = {4, 8, 14, 20, 24, 27, 32, 36, 40, 47, 55}
    beats = [{**b, "layout": "full-face" if i in full else "split", "say": f"Line {i} on the timeline"}
             for i, b in enumerate(manifest["starts"], 1)]
    plan = {"beats": beats}
    return plan, lock.derive(plan, manifest["duration"], manifest["fps"])


def picture(path, *, old=False):
    """Two visibly different, seekable H.264 cuts. Moving shapes make adjacent frames distinguishable."""
    _, timeline = editorial()
    # Use subdued chroma on the test chart at thumbnail size. Chrome and ffmpeg use different
    # chroma upsampling kernels. Luma remains sharp, including movement on every frame.
    source = f"testsrc2=size=144x256:rate={timeline['fps']},hue=s=0.25" + (",hflip" if old else "")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source,
                    "-frames:v", str(timeline["total_frames"]), "-c:v", "libx264", "-preset", "ultrafast",
                    "-g", "30", "-bf", "0", "-threads", "2", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(path)], check=True, timeout=60)


def review_project(root):
    """Real, disposable picture/lock/stitch and note storage, with baseline check reports for the player."""
    plan, timeline = editorial()
    project = root / "v2/editorial"
    project.mkdir(parents=True)
    store.write_json(project / "plan.json", plan)
    store.write_json(project / "beats.lock.json", timeline)
    store.write_json(root / "raw/cut_words.json", [[b["say"], b["start"], b["end"], i] for i, b in enumerate(plan["beats"])])
    (root / "notes.jsonl").touch()
    beat = store.open_store(root / "beat")
    clip = beat / "tmp/review.mp4"
    picture(clip)
    digest = hashlib.sha256(clip.read_bytes()).hexdigest()
    rev = hashlib.sha256((project / "plan.json").read_bytes()).hexdigest()
    folder = beat / "stitched" / f"review-{digest[:16]}-{rev[:16]}"
    folder.mkdir()
    clip.rename(folder / "review.mp4")
    shutil.copy(project / "beats.lock.json", folder)
    entry = {"stitched": folder.name, "file": "review.mp4", "file_sha256": digest, "composition_rev": rev,
             "lock_revision": timeline["revision"], "status": "UNVERIFIED"}
    store.write_json(beat / "current.json", {"review": entry})
    store.write_json(folder / "stitch.json", {**entry, "profile": "review",
                                            "beats": [dict(b, key=b["beat_id"]) for b in timeline["beats"]]})
    checks = beat / "checks" / rev[:16]
    store.write_json(checks / f"output-{digest[:16]}.json", {"checks": {"O5": {"status": "PASS", "failed": []}}})
    store.write_json(checks / f"source-{digest[:16]}.json", {"findings": [], "events": []})
    return project, entry
