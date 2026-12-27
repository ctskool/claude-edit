"""A hand-built look's short (blueprint, sky) in the beat review player, with notes by beat, rounds and Approve.

Those looks are not kit builds: one spec file, one HyperFrames composition, one whole render. So there is no ownership
map, no per-beat segments and no check reports. This writes what the player and review.py need instead:

  <project>/engine.json                         which engine and spec built this index.html (review.py reads it where a kit
                                                project has ownership.json: composition() below)
  <project>/plan.json                           the spoken line of each beat
  work/<id>/beat/stitched/review-<sha16>/       review.mp4, beats.lock.json, stitch.json
  work/<id>/beat/current.json                   which picture is the newest
  work/<id>/beat/checks/<rev16>/look-<sha16>.json   the only automatic check there is: the file's length and its sound

<project> is the spec's OUT and must be work/<id>/v2/<look>, the layout the player expects. Keep the spec file inside it
(short.py), so a round snapshots it and Go back restores it.

A beat reads "changed" in the player when its frames differ from the picture before (the frames are compared; a kit short
compares segment keys).

What `player` draws (picture() below), on by default on Windows since 2026-12-23 (off elsewhere unless each is set to 1): only the frames that changed since the kept whole render, on the
same graphics-card route, joined into it packet by packet (look_partial.py, LOOK_PARTIAL=0 for off); nothing at all when only the cues
changed (mixed()); the whole short whenever it is not certain. The review picture is that render finished as the final is, so nothing is
encoded twice (LOOK_DIRECT_PICTURE=0 for the old cut per beat).

The spec's own `player` command renders and calls load(); nothing here is run by hand:
  python work/<id>/v2/<look>/short.py player              the whole short at the first picture, what changed after that
  python work/<id>/v2/<look>/short.py sound               SOUND_V3 only, after picture approval. Stream copy the review and master.
  python work/<id>/v2/<look>/short.py sound --from <full current review SHA-256>   revise a delivered mix or remove the last cue.
  python work/<id>/v2/<look>/short.py player --partial b04 b05      only these beats filmed again (picture() below). EXPERIMENTAL and slower than a
                                                                    whole render as measured 2026-11-22 (each stretch pays about 1 min 50 s of HyperFrames start-up, in
                                                                    software capture, and the stills check a few minutes more): do not use it in a run yet
  python -B tools/beat_review_v2/server.py work/<id>/v2/<look>
Notes are a normal round: review.freeze(project), edit the spec, `player` again, review.close_round(project, done=[...]).
His Approve click on a picture with no cues (SOUNDS = [], the review rounds) approves the picture and asks for sound; on a picture with cues it
starts the final, 1080p30 unless he asked for 4K (autofinal.py runs the spec's `final`). Every click is logged for `clicks.py wait`.
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "beat_render")]
from sound_mix import file_hash  # noqa: E402
import store  # noqa: E402
import edit_evidence as evidence  # noqa: E402
import ahead  # noqa: E402
import look_partial  # noqa: E402

MARK = "engine.json"
PROFILE = "review"
CMP = (90, 160)        # frames are compared at this size
CHANGED = 30           # a block this far from the old picture (of 255) is a change. Measured on the sky rea short 2026-11-22: the same frames through
                       # two encodes stay under 6, through HyperFrames' two capture paths (GPU whole render, software ranged render) under 20, and a changed word is over 200


def marker(project):
    return store.read_json(Path(project) / MARK)


def audio_inputs(project):
    """An unchanged HTML file alone cannot distinguish a voice-only picture from the sounded revision."""
    return {rel: file_hash(Path(project) / rel) for rel in ("assets/cues.wav", "assets/voice.m4a", "sound.txt")}


def sound_only(spec, build, engine, *, from_sha=None):
    """Load a new, unapproved audio revision, without a browser render or a change to any frame."""
    import sound_look
    ahead.refuse(spec.OUT, "sound")
    return sound_look.publish(spec, build, engine, from_sha=from_sha)


def source_map(project):
    p = Path(project)
    home = p.parents[1]
    from cut_binding import review_sources
    sources = review_sources(p)
    return {**({"review_sources": sources} if sources is not None else {}),
            "words": file_hash(home / "words.json"),
            "beats": file_hash(home / "beats.json") if (home / "beats.json").is_file() else None,
            "plan": evidence.digest(evidence.object_at(p / "plan.json"))}


def visual_revision(media, timing, lock):
    # An audio-only revision can inherit the original picture-only approval. Only
    # the cue stem is exempt. The SHA of the new mix still requires its own decision.
    return evidence.digest({"assets": {k: v for k, v in media.items() if k != "assets/cues.wav"},
                            "sources": timing, "lock": lock})


def valid_timing(project, pic, marker):
    """Verify the exact rendered frame map and stitch, including identical-byte recuts."""
    if marker.get("schema") != 3:
        return True
    root = Path(project).parents[1] / "beat/stitched"
    name = pic.get("stitched", "")
    if not name or Path(name).name != name:
        return False
    folder = evidence.inside(root, name)
    lock = evidence.object_at(folder / "beats.lock.json")
    stitch = evidence.object_at(folder / "stitch.json")
    revision = visual_revision(marker["render_inputs"], marker["sources"], lock)
    return (revision == marker.get("lock_revision") == pic.get("lock_revision")
            and all(stitch.get(k) == pic[k] for k in evidence.FIELDS)
            and [(r["beat_id"], r["start_frame"], r["end_frame"]) for r in lock.get("beats", [])]
            == [(r["beat_id"], r["start_frame"], r["end_frame"]) for r in stitch.get("beats", [])])


def composition(project, *, verify=True, editing_sound=False):
    """The marker, if it is the marker of this index.html; None once the project has moved on. What ownership.load is to a kit project."""
    m = marker(project)
    try:
        if m and "audio_inputs" in m and audio_inputs(project) != m["audio_inputs"]:
            return None
        if m and m.get("schema") == 3:
            if source_map(project) != m["sources"]:
                return None
            if verify and render_inputs(project) != m["render_inputs"]:
                return None
            if not editing_sound and file_hash(evidence.local_spec(project, m)) != m["spec_sha256"]:
                return None
        return m if m and file_hash(Path(project) / "index.html") == m["html_sha256"] else None
    except (OSError, KeyError, ValueError):
        return None


def project_of(spec):
    out = Path(spec.OUT).resolve()
    if out.parent.name != "v2" or out.parents[2] != ROOT / "work":
        sys.exit(f"the player needs OUT = work/<id>/v2/<look>, not {out}")
    if not getattr(spec, "BEATS", None) or spec.BEATS[0] != 0:
        sys.exit("the player needs BEATS in the spec: the second each beat of his cut starts, the first one 0")
    return out


def probe(mp4):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=codec_type,nb_read_packets,r_frame_rate", "-of", "json", str(mp4)],
                       capture_output=True, text=True, check=True)
    streams = json.loads(r.stdout)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    num, den = map(int, v["r_frame_rate"].split("/"))
    return num / den, int(v["nb_read_packets"]), any(s["codec_type"] == "audio" for s in streams)


def small_frames(mp4):
    import numpy as np
    w, h = CMP
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-map", "0:v:0", "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)


def changed_beats(new_mp4, beats, old_folder):
    """Beat ids whose frames differ from the picture before. Every beat when there is no picture before to compare, or its beats sit elsewhere."""
    old = store.read_json(old_folder / "stitch.json") if old_folder else None
    if not old or not (old_folder / "review.mp4").is_file():
        return {b["beat_id"] for b in beats}, {}
    old_rows = {b["beat_id"]: b for b in old["beats"]}
    a, b_ = small_frames(old_folder / "review.mp4"), small_frames(new_mp4)
    changed = set()
    for b in beats:
        o = old_rows.get(b["beat_id"])
        s, e = b["start_frame"], b["end_frame"]
        if not o or (o["start_frame"], o["end_frame"]) != (s, e) or e > len(a) or e > len(b_):
            changed.add(b["beat_id"])
        elif int(abs(a[s:e] - b_[s:e]).max()) > CHANGED:
            changed.add(b["beat_id"])
    return changed, {i: r["key"] for i, r in old_rows.items()}


# ---- the review picture, whole or only the beats a note touched
#
# The picture is kept as one segment per beat (renders/parts/bNN.mp4, each a closed GOP with the same encoder settings) plus the
# sound as one wav. A whole render is cut into them once; a note round films only the named beats again (hyperframes render
# --start/--end), swaps their segments and their stretch of sound, and joins the set with no re-encode. So a beat nobody touched
# is the same bytes round after round.
# One spec builds the whole page and things carry across beats (a blueprint region stays on the sheet, the sky guide walks on),
# so naming the beats is not proof the others did not move: each other beat is checked with stills of the new page against the
# picture before, and any that moved is filmed too.

ENC = ["-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", "-bf", "2", "-video_track_timescale", "15360",
       "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
TOP = 92               # rows of the 160 compared in the stills check: the graphics and the caption seam, not his face


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def beat_rows(spec, fps, total):
    starts = [round(t * fps) for t in spec.BEATS]
    rows = [{"beat_id": f"b{i + 1:02d}", "start_frame": s, "end_frame": starts[i + 1] if i + 1 < len(starts) else total} for i, s in enumerate(starts)]
    bad = [r["beat_id"] for r in rows if r["end_frame"] <= r["start_frame"]]
    if bad:
        sys.exit(f"empty beat {bad[0]}: BEATS must rise and end before the short does ({total} frames)")
    return rows


def cut(src, rows, offset, parts, fps):
    """Each row's frames of src (which starts at frame `offset` of the short) into its own segment."""
    for r in rows:
        s, e = r["start_frame"] - offset, r["end_frame"] - offset
        ff("-i", src, "-an", "-vf", f"trim=start_frame={s}:end_frame={e},setpts=PTS-STARTPTS", "-r", fps, *ENC, parts / f"{r['beat_id']}.mp4")
        if probe(parts / f"{r['beat_id']}.mp4")[1] != e - s:
            sys.exit(f"{r['beat_id']} cut to the wrong length from {src}")


def read_wav(path):
    import wave
    import numpy as np
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).copy(), w.getframerate()


def write_wav(path, data, rate):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(data.shape[1]); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data.tobytes())


def join(parts, rows, dst):
    lst = parts / "list.txt"
    lst.write_text("".join(f"file '{(parts / (r['beat_id'] + '.mp4')).as_posix()}'\n" for r in rows), encoding="utf8")
    ff("-f", "concat", "-safe", "0", "-i", lst, "-i", parts / "audio.wav", "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "pcm_s16le", dst)


def moved_beats(out, hf, rows, named, before, fps):
    """Beats outside `named` whose stills of the new page differ from the picture before: two moments each, the middle and just before the end."""
    import numpy as np
    spot = out / "renders" / "spot"
    shutil.rmtree(spot, ignore_errors=True)
    want = {}
    for r in rows:
        if r["beat_id"] not in named:
            for n in {(r["start_frame"] + r["end_frame"]) // 2, r["end_frame"] - 2}:
                want[n] = r["beat_id"]
    if not want:
        return set()
    times = {n: f"{n / fps:.3f}".rstrip("0").rstrip(".") for n in want}
    if hf(f'snapshot --at {",".join(times.values())} --no-end --keep -o "renders/spot"', out):
        sys.exit("the stills check did not run: use `player` with no beats for a whole render")
    old = small_frames(before)
    w, h = CMP
    moved = set()
    for n, beat in want.items():
        png = spot / f"at-{times[n]}s.png"
        if not png.is_file():
            sys.exit(f"the stills check wrote no {png.name}: use `player` with no beats for a whole render")
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        new = np.frombuffer(raw, np.uint8).reshape(h, w).astype(np.int16)
        if int(abs(new[:TOP] - old[n][:TOP]).max()) > CHANGED:
            moved.add(beat)
    return moved


def preflight(spec, out, at):
    """Sky and Blueprint share one build for the normal HyperFrames check and all stills."""
    import edit_checks
    from edit_files import media_revision

    def stamp():
        files = [out / name for name in ("index.html", "package.json", "hyperframes.json", "short.py")]
        files.extend((out / "assets").rglob("*"))
        return {path: media_revision(path) for path in files if path.is_file()}

    if not getattr(spec, "BEATS", None) or spec.BEATS[0] != 0:
        raise ValueError("BEATS must cover the opening frame")
    fps, total = 30, round(spec.END * 30)
    rows = beat_rows(spec, fps, total)
    serial = "--serial" in at
    at = [t for t in at if t != "--serial"]
    times = edit_checks.snapshot_times(",".join(at) if at else None, fps, total, rows)
    before = stamp()
    parent = store.root_of(out) / "checks" if out.parent.name == "v2" else out / "checks"
    folder = edit_checks.output_dir(parent)
    package = ROOT / "node_modules/hyperframes"
    if store.read_json(package / "package.json", {}).get("version") != "0.9.13":
        raise ValueError("install the pinned HyperFrames version before preflight")
    # The same `hyperframes check`, its samples dealt out over several browsers (tools/page_check.py; CLAUDE_EDIT_PAGE_CHECK=0 for the plain command).
    jobs = [edit_checks.Check("layout", [sys.executable, "-B", ROOT / "tools/page_check.py", out, "check"], out),
            edit_checks.stills(out, folder, times)]
    from creative.watch import enabled
    if enabled([out / "index.html"]):
        jobs.append(edit_checks.Check("motion", [sys.executable, "-B", ROOT / "tools/creative/watch.py", out], ROOT))
    report = edit_checks.run(jobs, folder, serial)
    report.update(times=times, beats=rows)
    code = max(row["exit"] for row in report["checks"].values())
    if stamp() != before or not edit_checks.complete_stills(folder, times):
        print("Inputs changed or snapshots are missing. Rebuild and recheck.")
        code = 4
    print("Inspect the stills and findings. Run the separate player command after review.")
    return edit_checks.finish(folder, report, code)


def picture(spec, out, hf, finish, names=(), turn=None):
    """Renders the review picture and returns the finished file. names: the beats a note touched; none means the whole short.
    With none, and `turn` (what is held while a browser draws, bp.py gives it), only what changed since the last whole render is drawn, and
    nothing at all when only the cues did (look_partial.py, mixed()). Without `turn` the whole short is drawn."""
    project = project_of(spec)
    root = store.open_store(store.root_of(project))
    fps, total = 30, round(spec.END * 30)
    rows = beat_rows(spec, fps, total)
    parts = out / "renders" / "parts"
    meta = store.read_json(parts / "parts.json")
    current = (store.read_json(root / "current.json", {}).get(PROFILE) or {})
    ranges = [[r["start_frame"], r["end_frame"]] for r in rows]
    names = set(names)
    unknown = names - {r["beat_id"] for r in rows}
    if unknown:
        sys.exit(f"no beat {sorted(unknown)[0]} in this short")
    why = None
    if not names:
        why = "asked for"
    elif not meta or meta.get("picture") != current.get("file_sha256") or not Path(current.get("file", "")).is_file():
        why = "the kept segments are not the newest picture's (first picture, or the player went back a round)"
    elif meta["ranges"] != ranges:
        why = "the beats moved"
    raw = out / "renders" / f"{spec.NAME}_raw.mkv"
    bind = None
    earlier = store.read_json(out / "renders" / BIND) if promote_enabled() else None
    small = turn is not None and direct_enabled() and promote_enabled() and look_partial.enabled()
    if why and small:
        ready = mixed(spec, out, finish, earlier, total)
        if ready:
            return ready
    if promote_enabled():
        (out / "renders" / BIND).unlink(missing_ok=True)   # only a whole render below writes a new one
    if why:
        if not small:
            print(f"whole render: {why}")   # look_partial.py says what it draws and why
        whole = out / "renders" / f"{spec.NAME}_whole.mp4"
        before = render_inputs(out) if promote_enabled() else None
        note = None
        if small:
            tools = render_tools()
            note = look_partial.draw(out, whole, rows, total, before, earlier, tools, turn=turn)
        if note is None:
            # Never a half-known state: without its list the next round draws the whole short again.
            look_partial.remember(out / "renders", None, None)
            if hf(f'render -o "renders/{whole.name}"', out):
                sys.exit("the render failed")
        if probe(whole)[1] != total:
            sys.exit(f"the render is {probe(whole)[1]} frames and END says {total}")
        if before is not None:
            bind = (whole, before)
        shutil.rmtree(parts, ignore_errors=True); parts.mkdir(parents=True)
        if direct_enabled():
            # The default on Windows (LOOK_DIRECT_PICTURE=0 is the old way): the review picture is the whole render finished as the final is (no per-beat re-encode). The segments only
            # feed `player --partial`; with none kept and no parts.json, a later --partial round renders whole ("the kept segments are not ...")
            final = out / "renders" / f"{spec.NAME}.mp4"
            finish(whole, final)
            if probe(final)[1] != total:
                sys.exit(f"the finished picture is {probe(final)[1]} frames, not {total}")
            print(f"drew {note['drawn'] if note else total} of {total} frames, finished straight from HyperFrames' own encode")
            if bind:
                video = look_partial.video_id(whole) if note else None
                rec = write_bind(out, bind[0], final, total, bind[1], video=video, film=note and note["film"], drawn={k: v for k, v in note.items() if k not in ("list", "film")} if note else None)
                look_partial.remember(out / "renders", note if rec else None, video)
            return final
        cut(whole, rows, 0, parts, fps)
        ff("-i", whole, "-vn", "-ar", "48000", "-c:a", "pcm_s16le", parts / "audio.wav")
        filmed = [r["beat_id"] for r in rows]
    else:
        moved = moved_beats(out, hf, rows, names, current["file"], fps)
        if moved:
            print(f"also moved, by the stills check: {', '.join(sorted(moved))}")
        todo = [r for r in rows if r["beat_id"] in names | moved]
        runs = []
        for r in todo:  # neighbours are filmed as one stretch
            if runs and runs[-1][-1]["end_frame"] == r["start_frame"]: runs[-1].append(r)
            else: runs.append([r])
        audio, rate = read_wav(parts / "audio.wav")
        for run in runs:
            s, e = run[0]["start_frame"], run[-1]["end_frame"]
            clip = out / "renders" / "part.mp4"
            if hf(f'render --start {s / fps:.6f} --end {e / fps:.6f} -o "renders/{clip.name}"', out):
                sys.exit("the render failed")
            if probe(clip)[1] != e - s:
                sys.exit(f"{run[0]['beat_id']}..{run[-1]['beat_id']} rendered {probe(clip)[1]} frames, not {e - s}: use `player` with no beats for a whole render")
            cut(clip, run, s, parts, fps)
            ff("-i", clip, "-vn", "-ar", rate, "-ac", audio.shape[1], "-c:a", "pcm_s16le", parts / "part.wav")
            new, _ = read_wav(parts / "part.wav")
            a, b = round(s / fps * rate), round(e / fps * rate)
            new = new[:b - a]
            audio[a:a + len(new)] = new
        write_wav(parts / "audio.wav", audio, rate)
        filmed = [r["beat_id"] for r in todo]
    join(parts, rows, raw)
    final = out / "renders" / f"{spec.NAME}.mp4"
    finish(raw, final)
    if probe(final)[1] != total:
        sys.exit(f"the joined picture is {probe(final)[1]} frames, not {total}")
    store.write_json(parts / "parts.json", {"picture": file_hash(final), "ranges": ranges, "filmed": filmed})
    print(f"filmed {len(filmed)} of {len(rows)} beats: {', '.join(filmed)}")
    if bind:
        write_bind(out, bind[0], final, total, bind[1])
    return final


# ---- promote (on by default on Windows since 2026-11-29, off elsewhere unless LOOK_PROMOTE=1; LOOK_PROMOTE=0 turns it off): the 1080p30 final without a second render
#
# The review picture above is NOT the final's file: its frames are cut out of the whole render and encoded again (ENC), and its sound goes
# through a wav. The 1080p30 final (`final <rev>`, bp.render) renders the same composition again and finishes that render directly. HyperFrames
# renders the same inputs to the same bytes (measured 2026-11-29 on Windows: a sky short's review render and its final render, two hours
# apart, are one sha256; never measured on another system), so finishing the kept whole render gives the final's file, byte for byte, in the time finish.py takes.
# With the switch on, a whole render writes renders/promote.json: the whole render's hash, the review picture cut from it, and the hash of every
# file the render read plus the tools that made it. `promote <rev> <picture_sha>` refuses (and the normal final runs) unless all of it still holds.

PROMOTE_ENV = "LOOK_PROMOTE"
BIND = "promote.json"
KIT = ROOT / "templates" / "ivory" / "build_kit"


class Refused(Exception):
    pass


def promote_enabled():
    # [Chase, 2026-11-29: "Yes, turn both on"]. On by default only on Windows, where it was measured; elsewhere off unless LOOK_PROMOTE=1. =0 is the old path
    return os.environ.get(PROMOTE_ENV, "1" if sys.platform == "win32" else "0") != "0"


def mixed(spec, out, finish, rec, total):
    """Nothing the browser draws changed since the last whole render: the same picture, packet for packet, with the cues of now under the original
    voice. Returns the finished picture, or None when something has to be drawn. The mix is the one `sound` makes (sound_audition.mix_stem)."""
    import sound_audition as audition
    if not rec or rec.get("schema") != 1 or not rec.get("video") or rec.get("frames") != total:
        return None
    renders = out / "renders"
    whole = renders / str(rec.get("whole"))
    if whole.name != rec.get("whole") or not whole.is_file() or not rec.get("inputs"):
        return None
    now, tools = render_inputs(out), render_tools()
    moved = {k for k in {*now, *rec["inputs"]} if now.get(k) != rec["inputs"].get(k)}
    if moved - {"assets/cues.wav"} or tools != rec.get("tools") or not now.get("assets/cues.wav") or file_hash(whole) != rec.get("whole_sha256"):
        return None
    final = renders / f"{spec.NAME}.mp4"
    if moved:
        with tempfile.TemporaryDirectory(dir=renders, prefix="audio-") as d:
            wav, master = Path(d) / "mix.wav", Path(d) / "sound.mov"
            try:
                audition.mix_stem(out / "assets/voice.m4a", out / "assets/cues.wav", spec.END, wav)
                audition.put_audio(whole, wav, master)
            except (ValueError, subprocess.CalledProcessError) as e:
                print(f"the new sound could not be laid under the kept picture ({e}): drawing instead")
                return None
            if look_partial.video_id(master) != rec["video"] or probe(master) != (30, total, True):
                print("the kept picture did not come through the sound change untouched: drawing instead")
                return None
            whole = renders / f"sound-{file_hash(master)}.mov"
            os.replace(master, whole)
    finish(whole, final)
    if probe(final)[1] != total or look_partial.video_id(final) != rec["video"]:
        print("the kept picture did not come through the sound change untouched: drawing instead")
        return None
    print(f"drew nothing: {'only the cues changed' if moved else 'nothing changed'} since the last render, every video packet is the same")
    write_bind(out, whole, final, total, now, video=rec["video"], drawn={"drawn": 0})
    return final


DIRECT_ENV = "LOOK_DIRECT_PICTURE"


def direct_enabled():
    """On by default on Windows since 2026-12-23, off elsewhere unless set to 1 (LOOK_DIRECT_PICTURE=0 turns it off): a whole review render is finished straight from HyperFrames' file instead of cut into per-beat
    segments, encoded again (ENC) and joined. Measured 2026-11-29 on an 84 s sky short: 93 s of cut saved, and the picture he reviews is then the
    same file `final <rev>` makes (one encode, not two)."""
    return os.environ.get(DIRECT_ENV, "1" if sys.platform == "win32" else "0") != "0"


def render_inputs(out):
    """sha256 of every file a HyperFrames render of <out> reads: the page, its two project files, everything under assets/."""
    out = Path(out)
    rows = {rel: (file_hash(out / rel) if (out / rel).is_file() else None) for rel in ("index.html", "hyperframes.json", "package.json")}
    if (out / "assets").is_dir():
        for p in sorted((out / "assets").rglob("*")):
            if p.is_file():
                rows[p.relative_to(out).as_posix()] = file_hash(p)
    return rows


def render_tools():
    """What turns those inputs into the final besides them: the render and finish commands (bp.py, finish.py), ffmpeg, node, HyperFrames'
    Chrome, and the environment variables HyperFrames reads. A change to any refuses a promote: the final would be rendered by something else."""
    def first_line(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()[0]
        except (OSError, IndexError):
            return None
    chrome = Path.home() / ".cache" / "hyperframes" / "chrome"
    return {"bp.py": file_hash(KIT / "looks" / "blueprint" / "bp.py"), "finish.py": file_hash(ROOT / "tools" / "finish.py"),
            "ffmpeg": first_line(["ffmpeg", "-version"]), "node": first_line(["node", "--version"]),
            "chrome": sorted(p.relative_to(chrome).as_posix() for p in chrome.glob("*/*")) if chrome.is_dir() else None,
            # names in the clear, values as one hash: HF_ also matches Hugging Face's variables (HF_TOKEN), which must never be written to a file
            "env": env_digest({k: v for k, v in os.environ.items() if k.startswith(("PRODUCER_", "HF_", "HYPERFRAMES_"))})}


def env_digest(env):
    import hashlib
    return {"names": sorted(env), "sha256": hashlib.sha256(json.dumps(sorted(env.items())).encode("utf8")).hexdigest()}


def write_bind(out, whole, picture, total, before, *, video=None, film=None, drawn=None):
    out = Path(out)
    after = render_inputs(out)
    if after != before:
        print("promote: an input changed during the render, so this picture gets no promote record")
        return None
    whole_sha = file_hash(whole)
    if film and whole_sha != film:      # CLAUDE_EDIT_LOCK_TAIL=1: another `player` put its film there while this one was being finished
        print("promote: another render took the place of this one, so this picture gets no promote record")
        return None
    rec = {"schema": 1, "whole": Path(whole).name, "whole_sha256": whole_sha, "picture_sha256": file_hash(picture),
           "frames": total, "inputs": after, "tools": render_tools()}
    if video:
        rec["video"] = video    # its picture, whatever its sound (look_partial.py)
    if drawn:
        rec["drawn"] = drawn    # which of its frames this round drew, and which render the others are from
    store.write_json(out / "renders" / BIND, rec)
    return rec


def promote(spec, out, finish, rev, picture_sha):
    """The approved picture's 1080p30 final from the whole render it was cut from: refuses unless that render, every input it read and the tools
    that made it are exactly as they were. Returns the finished file, where `final <rev>` puts it."""
    out = Path(out)
    ahead.refuse(out, "a final")
    rec = store.read_json(out / "renders" / BIND)
    if not rec or rec.get("schema") != 1:
        raise Refused(f"no {BIND}: the approved picture was not rendered whole with {PROMOTE_ENV}=1")
    current = marker(out) or {}
    if ("sound_source" in rec or "audio_inputs" in current) and (
            not current.get("audio_inputs") or composition(out) is None):
        raise Refused("the reviewed sound or picture no longer matches the composition")
    if rec["picture_sha256"] != picture_sha:
        raise Refused("the kept whole render is not the approved picture's")
    if file_hash(out / "index.html") != rev or rec["inputs"].get("index.html") != rev:
        raise Refused("index.html is not the approved composition")
    if not isinstance(rec.get("whole"), str) or Path(rec["whole"]).name != rec["whole"]:
        raise Refused("invalid retained render name")
    whole = evidence.inside(out / "renders", rec["whole"])
    if not whole.is_file() or file_hash(whole) != rec["whole_sha256"]:
        raise Refused(f"{whole.name} is gone or was written over")
    total = round(spec.END * 30)
    fps, frames, audio = probe(whole)
    if abs(fps - 30) > 1e-6 or frames != total or frames != rec["frames"] or not audio:
        raise Refused(f"{whole.name} is {frames} frames at {fps} fps (audio: {audio}); the final is {total} at 30")
    now = render_inputs(out)
    moved = sorted(k for k in set(now) | set(rec["inputs"]) if now.get(k) != rec["inputs"].get(k))
    if moved:
        raise Refused(f"changed since the render: {', '.join(moved[:6])}{' ...' if len(moved) > 6 else ''}")
    tools = render_tools()
    moved = sorted(k for k in set(tools) | set(rec["tools"]) if tools.get(k) != rec["tools"].get(k))
    if moved:
        raise Refused(f"the tools changed since the render: {', '.join(moved)}")
    final = out / "renders" / f"{spec.NAME}_final1080.mp4"      # where bp.render puts a 1080 final (tag _final1080) in a player project
    finish(whole, final)
    fps, frames, audio = probe(final)
    if frames != total or not audio:
        raise Refused(f"the finished file is {frames} frames (audio: {audio}), not {total}")
    return final


def load(spec, mp4, engine, *, unchanged_video_of=None):
    project = project_of(spec)
    if ahead.is_ahead(project):
        print(f"whole picture of the provisional copy: {mp4}\nnot loaded in the player: he has not answered about the pilot (tools/ahead.py)")
        return None
    home, root = project.parents[1], store.open_store(store.root_of(project))
    mp4 = Path(mp4).resolve()
    fps, total, audio = probe(mp4)
    if abs(fps - round(fps)) > 1e-6:
        sys.exit(f"the player needs a whole frame rate, got {fps}")
    fps = int(round(fps))

    words = json.loads(Path(spec.WORDS).read_text(encoding="utf8"))
    starts = [round(t * fps) for t in spec.BEATS]
    beats = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else total
        if e <= s:
            sys.exit(f"beat {i + 1} is empty: BEATS must rise and end before the render does ({total} frames)")
        say = " ".join(w["text"] for w in words if s <= round(w["start"] * fps) < e)
        beats.append({"beat_id": f"b{i + 1:02d}", "start_frame": s, "end_frame": e, "say": say})

    html = file_hash(project / "index.html")
    rev, sha = html, file_hash(mp4)
    guarded = bool(getattr(spec, "SOUND_V3", False) or evidence.object_at(home / "run.json").get("editor", {}).get("version") == 3)
    timing = {"schema": 1, "fps": fps, "total_frames": total, "duration": round(total / fps, 3),
              "beats": [{"beat_id": b["beat_id"], "start_frame": b["start_frame"], "end_frame": b["end_frame"],
                         "plan_start": round(b["start_frame"] / fps, 3), "plan_end": round(b["end_frame"] / fps, 3),
                         "layout": "split"} for b in beats]}
    plan = {"beats": [{"id": b["beat_id"], "say": b["say"]} for b in beats]}
    lock_revision = rev
    if guarded:
        if not getattr(spec, "__file__", None) or Path(spec.__file__).resolve().parent != project:
            raise Refused("review needs this look's own local spec")
        if Path(spec.WORDS).resolve() != home / "words.json":
            raise Refused("use the local words.json in this project's folder")
        media = render_inputs(project)
        binding = evidence.object_at(project / "renders" / BIND)
        if binding.get("picture_sha256") == sha and binding.get("inputs") != media:
            raise Refused("the sources changed after rendering")
        sources = source_map(project)
        sources["plan"] = evidence.digest(plan)
        lock_revision = visual_revision(media, sources, timing)
        spec_sha = file_hash(Path(spec.__file__))
    folder = root / "stitched" / f"{PROFILE}-{sha[:16]}"
    existing = evidence.object_at(folder / "stitch.json")
    if guarded and existing and existing.get("lock_revision") != lock_revision:
        # Do not overwrite a previous beat map just because both outputs have identical bytes.
        folder = folder.with_name(f"{folder.name}-{lock_revision[:16]}")
    before = store.read_json(root / "current.json", {})
    old_name = (before.get(PROFILE) or {}).get("stitched")
    old_folder = root / "stitched" / old_name if old_name and old_name != folder.name else None
    if unchanged_video_of:
        # Only a verified audio-only derivative can bypass decoding two full pictures.
        from sound_audition import video_fingerprint
        if not old_folder or before[PROFILE].get("file_sha256") != unchanged_video_of:
            raise Refused("review picture changed while mixing")
        old = store.read_json(old_folder / "stitch.json", {})
        if [(r["beat_id"], r["start_frame"], r["end_frame"]) for r in old.get("beats", [])] != [
                (b["beat_id"], b["start_frame"], b["end_frame"]) for b in beats]:
            raise Refused("beat boundaries changed while mixing")
        prior = old_folder / "review.mp4"
        if file_hash(prior) != unchanged_video_of or video_fingerprint(prior) != video_fingerprint(mp4):
            raise Refused("review video packets or timing changed")
        changed, old_keys = set(), {r["beat_id"]: r["key"] for r in old["beats"]}
    else:
        changed, old_keys = changed_beats(mp4, beats, old_folder)
    for b in beats:
        b["key"] = f"{sha[:16]}-{b['beat_id']}" if b["beat_id"] in changed or b["beat_id"] not in old_keys else old_keys[b["beat_id"]]

    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / f"{PROFILE}.mp4"
    if dst.exists() and file_hash(dst) != sha:
        raise Refused("the stored picture no longer matches its fingerprint")
    if not dst.exists():
        shutil.copy2(mp4, dst)  # a real copy, never a hard link: the next render writes over the same file in renders/, and a link would take this picture with it
    if file_hash(dst) != sha:
        raise Refused("the encoded preview changed during player setup")
    store.write_json(folder / "beats.lock.json", timing)
    store.write_json(folder / "stitch.json", {"file": f"{PROFILE}.mp4", "file_sha256": sha, "composition_rev": rev, "lock_revision": lock_revision,
        "beats": [{k: b[k] for k in ("beat_id", "key", "start_frame", "end_frame")} for b in beats]})

    # The one check a whole render can have without a kit build: it is the length the spec says, and it has his voice.
    problems = []
    if abs(total / fps - spec.END) > 2 / fps:
        problems.append(f"the render is {total / fps:.2f} s and the spec's END is {spec.END}")
    if not audio:
        problems.append("the render has no sound")
    checks = root / "checks" / rev[:16]
    checks.mkdir(parents=True, exist_ok=True)
    txt = project / "sound.txt"   # the build lists the cues it mixed into this render; none means his Approve click is "picture good", not the final (approval.py)
    cues = sum(1 for line in txt.read_text(encoding="utf-8").splitlines() if len(line.split(None, 6)) == 7 and line.split(None, 6)[3] == "voice") if txt.is_file() else 0
    store.write_json(checks / f"look-{sha[:16]}.json", {"engine": engine, "problems": problems, "cues": cues, "checked": ["length against END", "a sound stream"],
        "not_checked": "everything a kit build checks (motion lint, flashes, copy, geometry): his watch in the player is the check"})

    store.write_json(project / "plan.json", plan)
    spec_file = Path(spec.__file__).resolve() if getattr(spec, "__file__", None) else None
    inside = bool(spec_file and project in spec_file.parents)
    marker_data = {"schema": 1, "engine": engine, "name": spec.NAME, "spec": str(spec_file) if spec_file else None,
                   "html_sha256": html, "composition_rev": rev}
    if getattr(spec, "SOUND_V3", False):
        marker_data["audio_inputs"] = audio_inputs(project)
    if guarded:
        if (source_map(project) != sources or file_hash(spec_file) != spec_sha or render_inputs(project) != media):
            raise Refused("the source files changed while loading the review")
        marker_data.update(schema=3, spec_sha256=spec_sha, sources=sources, lock_revision=lock_revision, render_inputs=media)
    store.write_json(project / MARK, marker_data)
    attempts = store.read_json(root / "last_attempt.json", {})
    if attempts.pop(PROFILE, None) is not None:
        store.write_json(root / "last_attempt.json", attempts)
    store.write_json(root / "current.json", {**before, PROFILE: {"stitched": folder.name, "file": str(dst), "file_sha256": sha, "composition_rev": rev,
                                                                 "lock_revision": lock_revision, "status": "FAIL" if problems else "UNVERIFIED"}})
    print(f"{len(beats)} beats, {total} frames at {fps} fps, picture {sha[:16]}, changed: {', '.join(sorted(changed)) if old_folder else 'first picture'}")
    for p in problems:
        print("FAIL", p)
    if not inside:
        print(f"NOTE the spec ({spec_file}) is outside {project}: Go back in the player cannot restore it. Keep it there as short.py")
    if not (home / "raw" / "cut_words.json").is_file():
        print(f"NOTE no {home / 'raw' / 'cut_words.json'}: a note will not name the word under it")
    print(f"player: python -B tools/beat_review_v2/server.py {project.relative_to(ROOT).as_posix()}")
    return folder
