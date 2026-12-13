"""Advisory impact preview from the renderer's own input graph. No compile, cache write or render."""
from collections import Counter
from pathlib import Path
import re
import sys

import editor_config
from edit_evidence import object_at, inside, sha

HERE = Path(__file__).resolve().parent
KIT = editor_config.LOOKS.parent
LITERAL = re.compile(r"(?i)(?<![\w-])(?:#[a-f0-9]{8}|#[a-f0-9]{6}|#[a-f0-9]{3,4}|(?:rgb|hsl)a?\([^)]+\))(?![\w-])")
TRIAL_LOOKS = ("charcoal-light", "inverse", "neo-brutalist", "collage")


def variants(project, targets=TRIAL_LOOKS):
    """Call out project-only colors the target remaps miss. No automatic brand color substitutions."""
    if not (project / "tools_local").is_dir():
        raise ValueError("check kit variants in a complete v2/editorial working copy")
    remaps = {}
    for target in targets:
        if target not in editor_config.looks() or editor_config.style_for(target) != "editorial":
            raise ValueError(f"{target} is not a kit recolor")
        table = object_at(editor_config.LOOKS / target / "look.json").get("remap", {})
        remaps[target] = {color.lower() for color in table}
    rows = {}
    files = ("scenes.py", "timeline.js", "style.css")
    missing = []
    for name in files:
        src = project / "tools_local" / name
        if not src.is_file():
            missing.append(name)
            continue
        template = (KIT / "tools_local" / name).read_text(encoding="utf-8-sig")
        common = Counter(line.strip() for line in template.splitlines())
        for n, line in enumerate(src.read_text(encoding="utf-8-sig").splitlines(), 1):
            if common[line.strip()]:
                common[line.strip()] -= 1
                continue
            for m in LITERAL.finditer(line):
                color = m.group().lower()
                exposed = [look for look, keys in remaps.items() if name == "style.css" or color not in keys]
                if not exposed:
                    continue
                row = rows.setdefault((name, color), dict(source=name, color=color, lines=[], looks=exposed))
                if n not in row["lines"]:
                    row["lines"].append(n)
    return dict(mode="variants", targets=list(targets), missing=missing, findings=list(rows.values()),
                next="Inspect fixed colors once in the source before copying. Use theme variables for UI colors. "
                     "Keep intentional brand colors and compare the stills in each look.")


def preview(project, pic):
    """The renderer rechecks its live engine, page and every byte. This preview never authorizes reuse."""
    sys.path.insert(0, str(HERE / "beat_render"))
    import lock as beat_lock
    import ownership
    import run as renderer
    import store
    m = ownership.load(project)
    if not m:
        return dict(mode="build", next="Build tools_local first. No valid map for this HTML.")
    lock = beat_lock.load(project)
    if lock["revision"] != m["lock_revision"]:
        return dict(mode="build", next="Build again. The beat lock changed.")
    stale = renderer.stale_files(project, m)
    if stale:
        return dict(mode="build", stale=stale,
                    next="Rebuild the sources and run impact again. Do not quote a partial render yet.")
    if not pic:
        return dict(mode="draft", total=len(lock["beats"]), next="First review. Use draft after the checks.")
    root = project.parents[1] / "beat"
    previous = inside(root / "stitched", pic["stitched"])
    old = object_at(previous / "ownership.json")
    record = object_at(previous / "stitch.json")
    if not old or not record or record.get("file_sha256") != pic.get("file_sha256"):
        return dict(mode="draft", next="No matching prior stitch and ownership map. Use draft, not a predicted partial.")
    diff = ownership.invalidate(old, m, lock)
    _, profile, _ = renderer.load_profile("review", None)
    engine = record["engine_hash"]
    keys = {b["beat_id"]: ownership.input_key(b, lock, m, profile, engine) for b in lock["beats"]}
    old_keys = {b["beat_id"]: b["key"] for b in record["beats"]}

    def cached(beat):
        try:
            return store.intact(root, profile, keys[beat], touch=False) is not None
        except (KeyError, ValueError, OSError):
            return False

    todo, missed = renderer.render_set(lock, keys, diff["beats"], cached, old_keys,
                                      engine_changed=record["profile_hash"] != profile)
    if missed:
        return dict(mode="audit", stale=missed, next="A changed input escaped invalidation. Check its owners.")
    frames = sum(b["end_frame"] - b["start_frame"] for b in lock["beats"] if b["beat_id"] in todo)
    # The spoken bed and source times are part of a V3 review. A voice-only change
    # can reuse every video segment, yet still requires a new stitch and decision.
    movie = previous / "review.mp4"
    identical = (m["composition_rev"] == record.get("composition_rev") == pic.get("composition_rev")
                 and record.get("lock_revision") == pic.get("lock_revision") == m["lock_revision"]
                 and movie.is_file() and sha(movie) == pic["file_sha256"])
    mode = ("none" if not todo and not diff["beats"] and identical else "restitch" if not todo
            else "full" if len(todo) == len(keys) else "partial")
    return dict(mode=mode, total=len(keys), affected=diff["beats"], render=todo,
                reusable=[b for b in keys if b not in todo], frames=frames, total_frames=lock["total_frames"],
                owners=diff["owners_changed"], reasons=diff["all_reasons"], new_media_plan=diff["new_media_plan"],
                next=("No picture work predicted. Check separate sound and note status." if mode == "none"
                      else "Use run.py change after QA. The live renderer rechecks the engine and every reused segment."),
                assumption="Estimate assumes the same browser engine. The renderer checks the live environment.")


def report(info, command, *, targets=None):
    project = Path(info["path"])
    if command == "variants":
        if info["kind"] != "kit":
            raise ValueError("custom looks and long form have separate variant workflows")
        return variants(project, list(dict.fromkeys(targets)) if targets else [look for look in TRIAL_LOOKS if look != info["look"]])
    if info["cut"] == "changed":
        return dict(mode="retime", next="Reconcile the approved cut, prep, words and timings first.")
    if info["kind"] == "long":
        return dict(mode="slices", next="Inspect render_slices.py --dry in the chapter workspace. Keep unchanged slice keys.")
    if info["kind"] == "look":
        return dict(mode="look", next="For sound only, use the verified audio path on V3-enabled looks. "
                    "Use the spec's whole-picture player for visual changes.")
    return preview(project, info["picture"])


def describe(result):
    lines = [f"Scope      {result['mode']}"]
    if result.get("targets"):
        lines.append("Looks      " + ", ".join(result["targets"]))
    if result.get("missing"):
        lines.append("Missing sources: " + ", ".join(result["missing"]))
    for row in result.get("findings", []):
        lines.append(f"{row['source']}:{','.join(map(str,row['lines']))}  {row['color']}  "
                     f"unmapped in {', '.join(row['looks'])}")
    if "render" in result:
        lines.append(f"Render     {len(result['render'])}/{result['total']} beats, "
                     f"{result['frames']}/{result['total_frames']} frames   {', '.join(result['render'])}")
        lines.append(f"Reusable   {len(result['reusable'])} segments   {', '.join(result['reusable'])}")
    for key in ("stale", "owners", "reasons"):
        if result.get(key):
            lines.append(f"{key.title():<11}" + ", ".join(result[key][:15]))
    if result.get("assumption"):
        lines.append(result["assumption"])
    return "\n".join(lines + [result["next"]])
