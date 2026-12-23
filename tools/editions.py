"""Extra versions of an approved Sky short on the same spoken clock: other skies, full screen, another opening picture.

  python -B tools/editions.py example                        # a list to start from
  python -B tools/editions.py check <list.json>              # build every version, its checks and a still sheet, no render
  python -B tools/editions.py make  <list.json> [--only "Noir,Snow"] [--jobs 2]     # everything, and the overview page
  python -B tools/editions.py player <list.json> --only "Noir"     # one finished version in the ordinary beat player, as its own project

The list (JSON):
  {"source": "1201-my-short",               work/<id>, its picture approved and unchanged since
   "title": "My short",                     the start of every file name
   "edit": "versions/edit.py",              optional, the model's own code (below); beside the list or under work/<id>/
   "versions": [
     {"name": "Noir", "sky": "noir"},
     {"name": "Noir tall", "sky": "noir", "screen": "full"},
     {"name": "Second hook", "sky": "day", "opening": "b", "until": 92}]}      until: the frame the shared body starts at
Optional in the list: "approved": "<first 12+ characters of the picture's sha256>" when he approved it in chat and not with the
button, "out": "out/<folder>", "other_route": true (see below). Optional in a version: its own "edit", "images": a folder of new pictures for the page.

The design stays the model's. The edit file holds only what a version draws differently, as plain functions:
  opening(spec, v)   another picture for the opening beats: change spec.JS / SCENES / STAGE / CSS. The words, the voice and the length stay
  full(spec, v)      the layout for a full-screen version. The command takes his camera out of the page, the function fills its place
  sky(spec, v)       the colours of v["sky"] on a page that paints on a canvas
  page(html, v)      last touch on the finished page, returns the new text
They run in that order on a fresh copy of the approved spec. A page built from ordinary elements needs no sky():
templates/ivory/build_kit/looks/sky/skies.py has twenty skies for it.

What the command does for each version: builds it in work/<id>/v2/sky/skies/<name>/ (big files linked, not copied), proves that the
unedited spec still builds the approved page, proves that captions, words and length are the approved ones, runs motion lint and the
HyperFrames check, renders two at a time under one hold of the GPU queue, puts the approved sound on without encoding it again, checks size,
rate, frame count and the sound packet for packet, scans for flashes against the approved file, draws a version again on its own when
HyperFrames fell back to its slower second route, compares the body of an opening version block by block
with the same version without it, and writes out/<id>-versions/ with the files, made.json (a receipt per file) and an overview page. A version
that is already finished and unchanged is kept, and only gets a new number when the list moved it. A file whose version changed since goes to
earlier/ and off the overview. A failed version is named, never published, and the exit code is 1. A list it cannot do: exit code 2 and one plain sentence.
Lines that start with NOTE are for the eye: text that is hard to read where the approved short is not, new lint warnings, new hard cuts.
"other_route": the approved picture must come from the ordinary Sky render, by its own record (renders/promote.json). A picture that a script
of the project finished in another way is refused, because versions would lack that step; "other_route": true makes them all the same.
CLAUDE_EDIT_EDITIONS_JOBS=1 renders one at a time.

A new SPOKEN opening changes the clock, so it is its own project (hook-variants.md): this command refuses it.
"""
import argparse, concurrent.futures as cf, contextlib, hashlib, html as htm, json, os, re, runpy, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKS = ROOT / "templates/ivory/build_kit/looks"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/beat_review"), str(ROOT / "tools/beat_render"), str(ROOT / "tools/beat_check")]

LIST_KEYS = {"source", "title", "edit", "versions", "approved", "out", "other_route"}
VERSION_KEYS = {"name", "sky", "screen", "opening", "until", "edit", "images"}
CLOCK = ("END", "BEATS", "SOUNDS")
FACE = re.compile(r'<video id="face"[^>]*></video>')
JOBS = 2
EXAMPLE = {"source": "1201-my-short", "title": "My short", "edit": "versions/edit.py", "versions": [
    {"name": "Noir", "sky": "noir"}, {"name": "Noir tall", "sky": "noir", "screen": "full"},
    {"name": "Second hook", "sky": "day", "opening": "b", "until": 92}]}


class Refused(Exception):
    """Something the command cannot do. The message is one plain sentence."""


class Failed(Exception):
    """A version that did not pass a check."""


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while block := f.read(1 << 22):
            h.update(block)
    return h.hexdigest()


KNOWN = {}   # one hash per real file: every version links the same camera


def file_sha(path):
    s = os.stat(path)
    key = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
    if not s.st_ino or key not in KNOWN:
        KNOWN[key] = sha(path)
    return KNOWN[key]


def inputs_of(folder):
    """What look_player.render_inputs says, without reading a linked file once per version."""
    rows = {rel: file_sha(folder / rel) for rel in ("index.html", "hyperframes.json", "package.json")}
    return {**rows, **{p.relative_to(folder).as_posix(): file_sha(p) for p in sorted((folder / "assets").rglob("*")) if p.is_file()}}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf8")).hexdigest()


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return default


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf8")
    os.replace(tmp, path)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, flush=True)


# ---------------------------------------------------------------- the list

def skies():
    sys.path[:0] = [p for p in (str(LOOKS / "sky"), str(LOOKS / "blueprint")) if p not in sys.path]
    import skies as mod
    return mod


def load_list(path):
    path = Path(path).resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        raise Refused(f"There is no list at {path}.")
    except ValueError as e:
        raise Refused(f"The list is not valid JSON: {e}.")
    if not isinstance(data, dict):
        raise Refused("The list must be one JSON object with source and versions.")
    extra = set(data) - LIST_KEYS
    if extra:
        raise Refused(f"The list has keys this command does not know: {', '.join(sorted(extra))}.")
    if type(data.get("other_route", False)) is not bool:
        raise Refused('"other_route" is true or false.')
    for key in LIST_KEYS - {"versions", "other_route"}:
        if key in data and (not isinstance(data[key], str) or not data[key].strip()):
            raise Refused(f'"{key}" must be text.')
    if not data.get("source"):
        raise Refused('The list names no source: "source" is the approved project\'s folder in work/.')
    if not re.fullmatch(r"[\w.-]+", data["source"]) or data["source"].startswith("."):
        raise Refused(f'"source" must be the name of one folder in work/, not {data["source"]}.')
    rows = data.get("versions")
    if not isinstance(rows, list) or not rows:
        raise Refused("The list has no versions.")
    known, seen = set(skies().SKIES) | {"day"}, {}
    for i, v in enumerate(rows, 1):
        if not isinstance(v, dict) or not isinstance(v.get("name"), str) or not slug(v["name"]):
            raise Refused(f"Version {i} has no name.")
        name = v["name"]
        extra = set(v) - VERSION_KEYS
        if extra:
            hint = " A new spoken opening changes the length, so it is its own project (hook-variants.md)." if extra & {"voice", "words", "face", "take"} else ""
            raise Refused(f"{name} has keys this command does not know: {', '.join(sorted(extra))}.{hint}")
        if re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name != name.strip(" ."):
            raise Refused(f"{name} cannot be a file name.")
        if slug(name) in seen:
            raise Refused(f"Two versions would share one folder: {seen[slug(name)]} and {name}.")
        seen[slug(name)] = name
        v.setdefault("sky", "day")
        v.setdefault("screen", "split")
        if v["sky"] not in known:
            raise Refused(f"{name} asks for a sky called {v['sky']}, which does not exist. The skies are: day, {', '.join(skies().SKIES)}.")
        if v["screen"] not in ("split", "full"):
            raise Refused(f'{name}: "screen" is split or full, not {v["screen"]}.')
        for key in ("edit", "images", "opening"):
            if key in v and (not isinstance(v[key], str) or not v[key].strip()):
                raise Refused(f'{name}: "{key}" must be text.')
        if ("until" in v) != ("opening" in v):
            raise Refused(f'{name}: "opening" and "until" go together (until is the frame where the shared body starts).')
        if "until" in v and (type(v["until"]) is not int or v["until"] < 1):
            raise Refused(f'{name}: "until" must be a frame number above 0.')
    data["title"] = data.get("title") or data["source"]
    data["path"] = path
    return data


def find(rel, data, home, name, what):
    for base in (data["path"].parent, home):
        p = (base / rel).resolve()
        if p.exists():
            return p
    raise Refused(f"{name} names {what} {rel}, and there is no such file beside the list or in {home}.")


# ---------------------------------------------------------------- the approved source

def source_of(data):
    """The approved picture, its sound and its page. Refuses anything he has not approved, or that moved on since."""
    import edit_evidence as evidence
    import look_player
    home = ROOT / "work" / data["source"]
    project = home / "v2/sky"
    if not home.is_dir():
        raise Refused(f"There is no project work/{data['source']}.")
    marker = look_player.marker(project) if (project / "engine.json").is_file() else None
    if not marker or marker.get("engine") != "sky" or not (project / "index.html").is_file():
        raise Refused(f"work/{data['source']} is not a Sky short that has been in the player, and this command only makes versions of those.")
    pic = evidence.latest(home)
    if not pic:
        raise Refused(f"work/{data['source']} has no picture in the player yet.")
    typed = data.get("approved", "").lower()
    if typed and (len(typed) < 12 or not pic["file_sha256"].startswith(typed)):
        raise Refused(f"The list says he approved {typed}, but the picture in the player is {pic['file_sha256'][:16]}.")
    if not typed and evidence.approval_of(home, pic) != "approved":
        raise Refused(f"The picture in the player ({pic['file_sha256'][:16]}) is not approved. If he approved it in chat, add \"approved\": \"{pic['file_sha256'][:16]}\" to the list.")
    if not look_player.composition(project):
        raise Refused(f"work/{data['source']} has changed since the picture he approved, so versions of it would not match that picture.")
    master = home / "beat/stitched" / str(pic.get("stitched")) / "review.mp4"
    if not master.is_file() or sha(master) != pic["file_sha256"]:
        raise Refused(f"The approved file {master} is missing or changed.")
    info = probe(master)
    if info["audio"] is None:
        raise Refused("The approved file has no sound, and versions take their sound from it.")
    if (info["width"], info["height"], info["rate"]) != (1080, 1920, "30/1"):
        raise Refused(f"The approved file is {info['width']} x {info['height']} at {info['rate']} frames a second, and this command only makes 1080 x 1920 at 30.")
    if not steady(master, info["frames"]):
        raise Refused("The frames of the approved file are not evenly 1/30 s apart, so a version could not share its clock.")
    clock = sound_clock(master, info["frames"])
    made = read(project / "renders/promote.json", {})
    ordinary = made.get("picture_sha256") == pic["file_sha256"]
    if not ordinary and not data.get("other_route"):
        raise Refused("The approved picture has no record of an ordinary Sky render (v2/sky/renders/promote.json), so another script drew or finished it, "
                      "and versions would come out without that step. If the ordinary render is good enough for them, add \"other_route\": true to the list.")
    return dict(clock=clock, ordinary=ordinary, home=home, project=project, page=marker["html_sha256"], picture=pic["file_sha256"], master=master, frames=info["frames"],
                spec=evidence.local_spec(project, marker) if marker.get("spec") else None, sound=packets(master, "a"))


# ---------------------------------------------------------------- one page, in a process of its own

def load_edit(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("edition_edit", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(path).parent))
    spec.loader.exec_module(mod)
    return mod


def finish_page(text, v, edit=None, painted=False):
    """What happens to a version's page after the kit has written it: the model's last touch, the ready colours, no camera when full."""
    if edit and callable(getattr(edit, "page", None)):
        text = edit.page(text, v)
        if not isinstance(text, str):
            raise Refused(f"{v['name']}: page() must return the page's text.")
    if v["sky"] != "day" and not painted:
        text = skies().repaint(text, v["sky"])
    return FACE.sub("", text) if v["screen"] == "full" else text


def hook(v):
    """Puts a version's edits into the look's own route (plus.prep, sky.page), so the approved short.py runs as it is. The functions
    change the spec at the one point where the short's own code is complete and the kit's has not been added yet."""
    skies()
    import plus, sky
    edit = load_edit(v["edit_path"]) if v and v.get("edit_path") else None
    done = {}

    def measure(spec):
        return digest([[repr(getattr(spec, k, None)) for k in CLOCK], sha(spec.WORDS), str(Path(spec.VOICE).resolve())])

    def apply(spec):
        if not v or "edited" in done:
            return
        done["edited"], clock = True, measure(spec)
        for key, wanted in (("opening", bool(v.get("opening"))), ("full", v["screen"] == "full"), ("sky", v["sky"] != "day")):
            fn = getattr(edit, key, None)
            if not wanted or not callable(fn):
                continue
            parts = lambda: digest([str(getattr(spec, k, "")) for k in ("JS", "CSS", "SCENES", "STAGE", "HUD", "CHUNKS")])
            was = parts()
            fn(spec, v)
            if parts() == was:
                raise Refused(f"{v['name']}: {key}() in {Path(v['edit_path']).name} changed nothing on the page.")
            done[key] = True
        if clock != measure(spec):
            raise Refused(f"{v['name']} changes the words, the length, the beats or the sounds, and those belong to the approved short.")

    prep, pages = plus.prep, {plus: plus.page, sky: sky.page}

    def new_prep(spec):
        apply(spec)
        prep(spec)

    def wrapped(old):
        def new_page(spec):
            apply(spec)
            text = old(spec)
            return finish_page(text, v, edit, "sky" in done) if v else text
        return new_page
    plus.prep = new_prep
    for mod, old in pages.items():
        mod.page = wrapped(old)


def attach(short):
    """First line of a version's own short.py (made by `player`): the approved spec below it then builds this version, whatever command runs it."""
    here = Path(short).resolve().parent
    v = read(here / "version.json")
    if not v:
        sys.exit(f"{here / 'version.json'} is missing, and it says which version this is.")
    if v.get("edit_path"):
        v["edit_path"] = str(here / v["edit_path"])
    hook(v)


def _page(job):
    """Runs a short.py as it runs itself and stops where it would build: returns the page, or with job["load"] builds it and puts that file in the player."""
    skies()
    import bp, sky
    done = {}

    class Stop(BaseException):
        pass

    def stop(spec, argv, build, engine):
        if job.get("load"):
            import look_player
            out = build(spec)
            if sha(out / "index.html") != job["page"]:
                raise Refused("The new project does not build the page of the finished version.")
            look_player.load(spec, job["load"], engine)
            done["html"] = "loaded"
        else:
            done["html"] = sky.page(spec)
        raise Stop

    hook(job["version"])
    bp.run = stop
    sys.path.insert(0, str(Path(job["spec"]).parent))
    sys.argv = [str(job["spec"]), "check"]
    try:
        runpy.run_path(str(job["spec"]), run_name="__main__")
    except Stop:
        pass
    if "html" not in done:
        raise Refused("The approved short.py ended without building a page, so its versions have to be made by hand.")
    return done


def page(spec, version=None, **more):
    with tempfile.TemporaryDirectory(prefix="edition-") as d:
        write(Path(d) / "job.json", {"spec": str(spec), "version": version, **more})
        r = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "_page", str(Path(d) / "job.json"), str(Path(d) / "page.json")],
                           capture_output=True, text=True, encoding="utf8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, cwd=ROOT)
        got = read(Path(d) / "page.json")
    if not got:
        raise Refused(f"{version['name'] if version else 'The approved short.py'} could not be built: {(r.stderr.strip().splitlines() or ['no message'])[-1]}")
    if got.get("refused"):
        raise Refused(got["refused"])
    return got


def as_written(text):
    """The bytes look builds write: Path.write_text in the platform's own line ends."""
    return text.replace("\n", os.linesep).encode("utf8")


def clock_line(text):
    m = re.search(r"^.*?const D = (\{.*?\});$", text, re.M)
    return m.group(1) if m else None


def build_page(src, v, base):
    """The version's page text, or a refusal. base: the approved page's text."""
    name = v["name"]
    if v["screen"] == "full" and "full" not in v["functions"]:
        raise Refused(f"{name} is full screen, and only a layout made for this short can fill the space of his camera: write full(spec, v) in an edit file.")
    if v.get("opening") and "opening" not in v["functions"]:
        raise Refused(f"{name} has another opening, and its picture is the model's to design: write opening(spec, v) in an edit file.")
    if v["sky"] != "day" and "sky" not in v["functions"] and re.search(r"<canvas|getContext\(", base):
        raise Refused(f"{name}: this short paints its scenes on a canvas, where the ready {v['sky']} colours do not reach. Write sky(spec, v) in an edit file.")
    if v["functions"]:
        if not src["spec"]:
            raise Refused(f"work/{src['home'].name} has no local short.py to build {name} from.")
        text = page(src["spec"], v)["html"]
    else:
        text = finish_page(base, v)
    if clock_line(text) is None or clock_line(text) != clock_line(base):
        raise Refused(f"{name} changes the captions or the length, and those belong to the approved short.")
    faces = FACE.findall(base)
    if v["screen"] == "full":
        if "assets/face.mp4" in text:
            raise Refused(f"{name} is full screen but its page still uses his camera file.")
    elif FACE.findall(text) != faces:
        raise Refused(f"{name} is a split version, but its edit removed or changed his camera.")
    for tag in ("voice", "cues"):
        pick = re.compile(rf'<audio id="{tag}"[^>]*></audio>')
        if pick.findall(text) != pick.findall(base):
            raise Refused(f"{name} changes the page's sound, and the sound belongs to the approved short.")
    if text == base:
        raise Refused(f"{name} came out exactly like the approved short.")
    return text


# ---------------------------------------------------------------- files

def set_aside(path, mark):
    """An outdated file goes to earlier/ beside it. Nothing this command made is ever deleted or written over."""
    earlier = path.parent / "earlier"
    earlier.mkdir(exist_ok=True)
    os.replace(path, earlier / f"{path.stem} {mark[:8]}{path.suffix}")


def link(src, dst):
    """A second name for a big file that is only read. A plain copy where links do not work."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def files_of(src, v):
    """Every file of the version's folder but its page: name in the folder, and where it comes from."""
    files = {}
    for p in [src["project"] / "package.json", src["project"] / "hyperframes.json", *sorted((src["project"] / "assets").rglob("*"))]:
        if p.is_file() and not (v["screen"] == "full" and p.name == "face.mp4" and p.parent.name == "assets"):
            files[p.relative_to(src["project"]).as_posix()] = p
    for p in sorted(Path(v["images_path"]).rglob("*")) if v.get("images_path") else ():
        if p.is_file():
            rel = "assets/img/" + p.relative_to(v["images_path"]).as_posix()
            if rel in files and sha(files[rel]) != sha(p):
                raise Refused(f"{v['name']}: the new picture {p.name} has the name of one the approved short uses. Give it another name.")
            files[rel] = p
    return files


def identity(src, v, text):
    """Everything that can change the finished file, from the originals, so asking writes nothing."""
    from look_player import render_tools
    inputs = {"index.html": hashlib.sha256(as_written(text)).hexdigest(), **{rel: file_sha(p) for rel, p in files_of(src, v).items()}}
    return digest({"inputs": inputs, "tools": {**render_tools(), "editions.py": sha(__file__), "flash_scan.py": sha(ROOT / "tools/flash_scan.py"),
                   "motionlint.py": sha(ROOT / "tools/motionlint.py")}, "picture": src["picture"], "until": v.get("until"), "name": v["name"]}), inputs


def lay_out(src, v, text, folder):
    """Fills the version's folder and returns its identity."""
    key, inputs = identity(src, v, text)
    files = files_of(src, v)
    keep = {"index.html", *files}
    if folder.is_dir():
        for p in sorted(folder.rglob("*"), reverse=True):   # what an earlier list left here and this one does not use
            rel = p.relative_to(folder).as_posix()
            if p.is_file() and rel.startswith("assets/") and rel not in keep:
                p.unlink()
    for rel, p in files.items():
        dst = folder / rel
        if dst.exists():
            if dst.samefile(p) or (dst.stat().st_size == p.stat().st_size and file_sha(dst) == file_sha(p)):
                continue
            dst.unlink()
        if p.stat().st_size > 1_000_000 and p.is_relative_to(src["project"]):
            link(p, dst)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dst)
    folder.mkdir(parents=True, exist_ok=True)
    data = as_written(text)
    if not (folder / "index.html").is_file() or (folder / "index.html").read_bytes() != data:
        (folder / "index.html").write_bytes(data)
    if inputs_of(folder) != inputs:
        raise Refused(f"{v['name']}: a file of the approved short changed while its folder was filled. Run the command again.")
    return key


# ---------------------------------------------------------------- media

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries",
                        "stream=codec_type,codec_name,r_frame_rate,avg_frame_rate,start_time,width,height,duration,nb_read_packets,sample_rate,channels,pix_fmt",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    rows = json.loads(r.stdout)["streams"]
    v = next(s for s in rows if s["codec_type"] == "video")
    return dict(width=v["width"], height=v["height"], rate=v["r_frame_rate"], average=v["avg_frame_rate"], frames=int(v["nb_read_packets"]), codec=v["codec_name"], pixels=v["pix_fmt"],
                start=float(v["start_time"]), audio=next((s for s in rows if s["codec_type"] == "audio"), None))


def packets(path, kind):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", f"0:{kind}:0", "-c", "copy", "-f", "hash", "-hash", "sha256", "-"],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip().split("=")[-1]


def steady(path, frames):
    """Every frame nearest to its own place on a 30 a second clock. The file's average rate cannot say that: the review picture's times are
    rounded to milliseconds, beat by beat, and 2844 frames at 30 then read as 711000/23699 (a real short, at most 4 ms off)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    times = sorted(float(x.strip().rstrip(",")) for x in r.stdout.split() if x.strip(", \r"))
    return len(times) == frames and all(abs(t - i / 30) < 1 / 60 for i, t in enumerate(times))


def sound_clock(path, frames):
    """The approved sound's own clock, which every version must repeat exactly. Its last AAC packet may end a fraction of a frame after the picture."""
    import finish
    try:
        clock = finish.check_timing(path)
    except ValueError as e:
        raise Refused(f"The sound of the approved file is not the kind this editor makes ({e}), so it cannot be put on a version unchanged.")
    over = clock["end_samples"] - frames * 1600
    if clock["start_samples"] != 0 or clock["duration_samples"] != clock["end_samples"] or abs(over) >= 1024:
        raise Refused(f"In the approved file the sound runs from {clock['start_samples'] / 48000:.3f} to {clock['end_samples'] / 48000:.3f} s and the picture to {frames / 30:.3f} s. "
                      "They must cover the same time before versions are made.")
    return clock


def join_sound(raw, src, dst):
    """The version's picture with the approved sound. Both are copied, never encoded, and both are proven to be the originals."""
    import finish
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(raw), "-i", str(src["master"]), "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "-1",
                    "-map_chapters", "-1", "-c", "copy", "-movflags", "+faststart", "-movie_timescale", "48000", str(dst)], check=True)
    got = probe(dst)
    want = dict(width=1080, height=1920, rate="30/1", average="30/1", frames=src["frames"], codec="h264", pixels="yuv420p", start=0.0)
    wrong = [f"{k} {got[k]} instead of {x}" for k, x in want.items() if got[k] != x]
    if wrong:
        raise Failed("the render is " + ", ".join(wrong))
    if packets(dst, "a") != src["sound"]:
        raise Failed("its sound is not the approved sound")
    video = packets(raw, "v")
    if packets(dst, "v") != video:
        raise Failed("the picture changed when the sound was added")
    try:
        clock = finish.check_timing(dst)
    except ValueError as e:
        raise Failed(f"its sound could not be read back: {e}")
    if clock != src["clock"]:
        raise Failed(f"its sound does not lie where it lies in the approved file: {clock} instead of {src['clock']}")
    return video


GRID = (72, 128)   # blocks of 15 x 15 pixels
SPOT = 24          # mean difference of one block, 0 to 255, in brightness or either colour. Real renders stay under half of it


def body_match(a, b, start, floor=38.0, spot=SPOT):
    """From frame `start` on, the part an opening version shares with the version it came from: the whole frame's PSNR, and every block of
    15 x 15 pixels on its own, because a small mark left on screen hardly moves the number of a whole frame. Frames are paired by number."""
    import numpy as np
    log = Path(tempfile.mkdtemp(prefix="edition-psnr-"))
    w, h = GRID
    try:
        cut = f"trim=start_frame={start},settb=1/30,setpts=N,format=yuv420p,split"
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(a), "-i", str(b), "-filter_complex",
                            f"[0:v]{cut}[a][c];[1:v]{cut}[b][d];[a][b]psnr=stats_file=psnr.txt,nullsink;"
                            f"[c][d]blend=all_mode=difference,scale={w}:{h}:flags=area,format=yuv444p[out]",
                            "-map", "[out]", "-f", "rawvideo", "-"], check=True, cwd=log, stdout=subprocess.PIPE)
        rows = [(float(m[2]) if m[2] != "inf" else 99.0, start + int(m[1]) - 1) for m in re.finditer(r"n:(\d+).*?psnr_avg:(\S+)", (log / "psnr.txt").read_text())]
    finally:
        shutil.rmtree(log, ignore_errors=True)
    blocks = np.frombuffer(r.stdout, np.uint8)
    if not rows or blocks.size != len(rows) * 3 * w * h:
        raise Failed("its body could not be compared")
    low, frame = min(rows)
    if low < floor:
        raise Failed(f"frame {frame} of the shared body differs from the version it came from ({low:.1f} dB). The opening changed something after frame {start}")
    blocks = blocks.reshape(len(rows), 3, h, w).max(axis=1)
    peaks = blocks.reshape(len(rows), -1).max(axis=1)
    at = int(peaks.argmax())
    y, x = divmod(int(blocks[at].argmax()), w)
    if peaks[at] > spot:
        many = int((peaks > spot).sum())
        first = start + int((peaks > spot).argmax())
        raise Failed(f"the shared body has something the version it came from does not: {many} frame{'s' * (many != 1)} from frame {first} ({first / 30:.2f} s) on, "
                     f"worst around x {round((x + .5) * 1080 / w)}, y {round((y + .5) * 1920 / h)}. The opening left something on screen or changed it")
    return {"frames": len(rows), "worst_db": round(low, 2), "worst_frame": frame, "worst_block": int(peaks[at]), "worst_block_frame": start + at}


def blank(movie, master):
    """Seconds at which the version shows one flat colour and the approved picture does not."""
    import numpy as np

    def detail(path):
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf", "fps=1,scale=54:96:flags=area,format=gray", "-f", "rawvideo", "-"], check=True, stdout=subprocess.PIPE)
        return np.frombuffer(r.stdout, np.uint8).reshape(-1, 96 * 54).std(axis=1)
    return [i for i, (new, old) in enumerate(zip(detail(movie), detail(master))) if new < 1 and old >= 4]


# ---------------------------------------------------------------- checks

def flash(movie, out, times):
    cmd = [sys.executable, "-B", str(ROOT / "tools/flash_scan.py"), str(movie), "--json", str(out)]
    if times:
        cmd += ["--expect-times", ",".join(str(t) for t in times)]
    out.unlink(missing_ok=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, cwd=ROOT)
    got = read(out)
    if not got:
        raise Failed("the flash scan did not run: " + (r.stderr or r.stdout).strip()[-200:])
    return got


def cut_times(scan):
    """The cuts of a scan as the times the next one expects. With none expected, every hard cut is a new one."""
    return sorted({round(c["frame"] / 30, 6) for c in scan["cuts"]}) or [0.0]


def changes(movie):
    """How much every frame differs from the one before it, measured as the flash scan does (grey, 90 x 160, 0 to 255)."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(movie), "-fps_mode", "passthrough", "-vf", "scale=90:160,format=gray", "-f", "rawvideo", "-"], check=True, stdout=subprocess.PIPE)
    f = np.frombuffer(r.stdout, np.uint8).reshape(-1, 160 * 90).astype(np.int16)
    return [0.0] + [round(float(np.abs(b - a).mean()), 1) for a, b in zip(f, f[1:])]


SEEN = 2.0   # the scan's own floor for a change that shows


def flash_faults(got, base, until=0):
    """(flashes and double cuts the approved file does not have, hard cuts it does not have after the opening, those in the opening, double cuts
    where the approved file visibly changes on every one of the same frames too). Only the first are a fault, as in the scan itself. A darker sky can
    make an old scene change count as a hard cut, and one fast move of the approved short count as a double cut (a real short, 2026-12-23)."""
    def first(rows):
        return [r["frames"][0] for r in rows]
    moves = base.get("moves") or []
    faults, fast = [f"a one-frame flash at frame {f}" for f in first(got["flashes"]) if not any(abs(f - o) <= 1 for o in first(base["flashes"]))], []
    for r in got["double_cuts"]:
        f = r["frames"][0]
        if any(abs(f - o) <= 1 for o in first(base["double_cuts"])):
            continue
        at = r.get("changes") or []
        if at and all(i < len(moves) and moves[i] >= SEEN for i in at):
            fast.append(f)
        else:
            faults.append(f"a double cut at frame {f}")
    cuts = [c["frame"] for c in base["cuts"]]
    new = [f for f in got["unexpected"] if not any(abs(f - c) <= 1 for c in cuts)]
    return faults, [f for f in new if f >= until], [f for f in new if f < until], fast


def lint(folder):
    import motionlint
    errors, warns, _, _ = motionlint.inspect_page(folder / "index.html", "editorial")
    return errors, warns


HF = ROOT / "node_modules/hyperframes"
# HyperFrames gives a capture worker 30 s to start and a page 60 s to load. On a full machine that is too short, and it then draws the whole
# film a second time by another route (screenshots), with other encoder settings and a bigger, slightly different file. Both happened on
# 2026-12-23. These are only limits on waiting: a longer one changes no pixel.
PATIENCE = {"HF_DE_PARALLEL_PHASE_TIMEOUT_MS": "300000", "PRODUCER_PAGE_NAVIGATION_TIMEOUT_MS": "300000", "PRODUCER_PLAYER_READY_TIMEOUT_MS": "300000"}
ROUTER_OFF = re.compile(r"[Pp]arallel drawElement capture is off for this install")
SECOND_ROUTE = re.compile(r"(?:re-rendering|retrying) (?:via a|on a) fresh screenshot session|renderer stalled; re-rendering via screenshot")


def slow_machine():
    """HyperFrames switches its fast parallel drawing off for the whole machine after two failed renders and then uses screenshots. It says so
    only in the log of each render. Asked before the first render, read only."""
    trip = ((read(Path.home() / ".hyperframes/config.json", {}) or {}).get("deParallelRouterBreaker") or {}).get("trip")
    if not trip or trip.get("version") != "0.9.13" or os.environ.get("HF_DE_PARALLEL_ROUTER", "").strip():
        return None
    return (f"HyperFrames has its fast parallel drawing switched off on this machine since {trip.get('at', 'an earlier render')} ({trip.get('reason', 'no reason given')}), so these renders take "
            f"longer. It comes back by itself after {max(1, 20 - int(trip.get('cleanRenders') or 0))} more clean renders")


def hyperframes(args, cwd, log):
    from beat_render import tied
    if read(HF / "package.json", {}).get("version") != "0.9.13":
        raise Refused("HyperFrames 0.9.13 is not installed in node_modules, and the approved short was rendered with it.")
    with open(log, "wb") as f:
        return tied.spawn(["node", str(HF / "bin/hyperframes.mjs"), *args], cwd=cwd, env={**PATIENCE, **os.environ, "PYTHONUTF8": "1"}, stdout=f, stderr=subprocess.STDOUT).wait()


def layout(folder, log):
    """The ordinary HyperFrames check: its report, or a failure when there is none."""
    hyperframes(["check", "--json", "--max-issues", "1000"], folder, log)
    text = log.read_text(encoding="utf8", errors="replace")
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        raise Failed(f"the layout check gave no report, see {log}")


def layout_errors(report):
    """Every error of every part of the check, without the file path. A report that is not ok always has at least one."""
    rows = {f"{part}: {r.get('code')} {r.get('selector') or ''} {r.get('message', '')}".strip()
            for part, body in report.items() if isinstance(body, dict) for r in body.get("findings") or [] if r.get("severity") == "error"}
    return rows or ({"the check failed without naming an error"} if not report.get("ok") else set())


def faint_texts(report):
    """Every text the check measured as too close to its background, errors and warnings alike. HyperFrames calls it a warning when it met the
    element once, and a caption is on screen once: a version with no readable caption at all has only warnings."""
    rows = [r for body in report.values() if isinstance(body, dict) for r in body.get("findings") or [] if str(r.get("code", "")).startswith("contrast")]
    return [dict(key=digest([r.get("selector"), r.get("dataAttributes"), r.get("sourceFile")]), selector=r.get("selector") or "", text=" ".join(str(r.get("text") or "").split())[:60],
                 ratio=r.get("ratio"), needs=r.get("requiredRatio"), message=r.get("message", ""), error=r.get("severity") == "error", times=r.get("times") or [r.get("time") or 0]) for r in rows]


def new_faint(rows, base):
    """Those the approved short does not have: another element, another moment, or clearly less contrast than there."""
    out = []
    for r in rows:
        same = [b for b in base if b["key"] == r["key"]]
        times = [t for b in same for t in b["times"]]
        if (not same or any(all(abs(t - o) > 0.05 for o in times) for t in r["times"])
                or (r["ratio"] or 0) < 0.95 * min(b["ratio"] or 0 for b in same)):
            out.append(r)
    return sorted(out, key=lambda r: (r["ratio"] or 0, r["times"][0]))


def faint_line(r):
    said = f"\"{r['text']}\" " if r["text"] else ""
    how = f"{r['ratio']}:1, needs {r['needs']}:1" if r["ratio"] and r["needs"] else r["message"]
    return f"{said}{r['selector']} at {', '.join(f'{t:.2f}' for t in r['times'][:4])} s ({how})"


def stills(folder, times):
    import edit_checks
    out = folder / "stills"
    shutil.rmtree(out, ignore_errors=True)
    code = hyperframes(["snapshot", "--at", ",".join(times), "--no-end", "--keep", "--output", str(out)], folder, folder / "stills.log")
    if code or not edit_checks.complete_stills(folder, times):
        raise Failed("its stills are not complete, see stills.log")
    return sheet(sorted(out.glob("at-*.png"), key=lambda p: float(p.stem[3:-1])), folder / "sheet.jpg")


def sheet(files, dst, cols=6):
    from PIL import Image, ImageDraw
    w, h = 270, 480
    board = Image.new("RGB", (cols * (w + 6), -(-len(files) // cols) * (h + 24)), "#11151c")
    draw = ImageDraw.Draw(board)
    for i, f in enumerate(files):
        x, y = i % cols * (w + 6), i // cols * (h + 24)
        with Image.open(f) as im:
            board.paste(im.convert("RGB").resize((w, h), Image.LANCZOS), (x, y))
        draw.text((x + 5, y + h + 5), f.stem.removeprefix("at-"), fill="white")
    board.save(dst, quality=92)
    return dst


# ---------------------------------------------------------------- the set

class Set:
    def __init__(self, path, only=None):
        self.data = load_list(path)
        self.src = source_of(self.data)
        self.base = (self.src["project"] / "index.html").read_text(encoding="utf8")
        self.versions = self.data["versions"]
        self.out = (ROOT / self.data["out"]).resolve() if self.data.get("out") else ROOT / "out" / (self.data["source"] + "-versions")
        if not self.out.is_relative_to(ROOT / "out") or self.out == ROOT / "out":
            raise Refused("\"out\" must be a folder inside out/.")
        for v in self.versions:
            rel = v.get("edit") or self.data.get("edit")
            v["functions"] = []
            if rel and (v.get("edit") or v["sky"] != "day" or v["screen"] == "full" or v.get("opening")):
                v["edit_path"] = str(find(rel, self.data, self.src["home"], v["name"], "the edit file"))
                try:
                    mod = load_edit(v["edit_path"])
                except Exception as e:
                    raise Refused(f"The edit file {Path(v['edit_path']).name} does not run: {type(e).__name__}: {e}.")
                has = [k for k in ("opening", "full", "sky", "page") if callable(getattr(mod, k, None))]
                wanted = {"opening": bool(v.get("opening")), "full": v["screen"] == "full", "sky": v["sky"] != "day", "page": True}
                v["functions"] = [k for k in has if wanted[k]]
            if v.get("images"):
                v["images_path"] = str(find(v["images"], self.data, self.src["home"], v["name"], "the pictures folder"))
                if not Path(v["images_path"]).is_dir():
                    raise Refused(f'{v["name"]}: "images" must be a folder.')
            if v.get("until", 0) >= self.src["frames"]:
                raise Refused(f"{v['name']}: the body starts at frame {v['until']}, but the short has only {self.src['frames']} frames.")
            v["folder"] = str(self.src["project"] / "skies" / ("v-" + slug(v["name"])))
        self.ledger, self.missing = self.out / "made.json", {}
        names = [n.strip() for n in only.split(",")] if only else [v["name"] for v in self.versions]
        wrong = [n for n in names if n not in [v["name"] for v in self.versions]]
        if wrong:
            raise Refused(f"The list has no version called {', '.join(wrong)}.")
        self.picked = [v for v in self.versions if v["name"] in names]

    def file(self, v):
        return self.out / f"{self.data['title']} - {self.versions.index(v) + 2:02d} {v['name']}.mp4"

    def build(self):
        """All pages first: a list with one impossible version stops here, before anything is written or rendered."""
        with cf.ThreadPoolExecutor(4) as pool:
            proof = None
            if any(v["functions"] for v in self.picked):
                proof = pool.submit(page, self.src["spec"]) if self.src["spec"] else None
            texts = list(pool.map(lambda v: build_page(self.src, v, self.base), self.picked))
            if proof and hashlib.sha256(as_written(proof.result()["html"])).hexdigest() != self.src["page"]:
                raise Refused("The approved short.py no longer builds the page he approved, so a version of it would differ in more than its version. Rebuild and approve the short first.")
        seen = {}
        for v, text in zip(self.picked, texts):
            if text in seen:
                raise Refused(f"{seen[text]} and {v['name']} came out as the same page.")
            seen[text] = v["name"]
        need = sum(80 << 20 for _ in self.picked) + (1 << 30)
        if shutil.disk_usage(ROOT).free < need + (10 << 30):
            raise Refused(f"There is too little free disk for {len(self.picked)} renders.")
        for v, text in zip(self.picked, texts):
            v["key"] = lay_out(self.src, v, text, Path(v["folder"]))
            v["page"] = sha(Path(v["folder"]) / "index.html")
            say("built", v["name"], v["page"][:16])

    def others(self):
        """The versions this run leaves alone: what their file would have to be made from today. Nothing of theirs is written."""
        def ask(v):
            try:
                v["key"] = identity(self.src, v, build_page(self.src, v, self.base))[0]
            except Refused as e:
                v["key"], self.missing[v["name"]] = None, str(e)
        with cf.ThreadPoolExecutor(4) as pool:
            list(pool.map(ask, [v for v in self.versions if v not in self.picked]))

    def finished(self, v):
        """The receipt of a file made from exactly what this version is now. When the list only moved it, the file gets its new number."""
        rows = read(self.ledger, {})
        for name, got in rows.items():
            old = self.out / name
            if v.get("key") and got.get("key") == v["key"] and old.is_file() and sha(old) == got["sha256"]:
                now = self.file(v)
                if old != now:
                    if now.exists():
                        continue
                    try:
                        os.replace(old, now)
                    except OSError:
                        raise Refused(f"{old.name} has a new number in the list, but it is open somewhere. Close it and run the command again.")
                    rows[now.name] = got = {**rows.pop(name), "file": str(now)}
                    write(self.ledger, rows)
                    say("renamed", old.name, "to", now.name)
                return got
        return None

    def tidy(self):
        """Files of this list that are not what the list and the approved picture say now leave the folder, so none can stand under a new label."""
        rows, keys = read(self.ledger, {}), {v["key"] for v in self.versions if v.get("key")}
        for name, got in list(rows.items()):
            if got.get("list") != str(self.data["path"]) or got.get("key") in keys:
                continue
            old = self.out / name
            if old.is_file() and sha(old) == got["sha256"]:
                try:
                    set_aside(old, got["sha256"])
                except OSError:
                    say("NOTE", name, "is outdated and open somewhere, so it could not be moved to earlier/. It is not on the overview")
                    continue
                say("outdated:", name, "was made from something that has changed since. It is in earlier/ now")
            del rows[name]
            write(self.ledger, rows)

    def reference(self):
        """The approved page's own findings, once: what it has, a version may have."""
        path = self.src["project"] / "skies" / "approved.json"
        key = digest([self.src["page"], self.src["picture"], sha(__file__), sha(ROOT / "tools/flash_scan.py"), sha(ROOT / "tools/motionlint.py")])
        got = read(path, {})
        if got.get("key") != key:
            path.parent.mkdir(exist_ok=True)
            out = path.with_name("approved-flash.json")
            got = {"key": key, "flash": {**flash(self.src["master"], out, None), "moves": changes(self.src["master"])}, "lint": lint(self.src["project"])}
            write(path, got)
        return got

    def approved_layout(self):
        """The approved page's errors and faint texts. Only asked when a version has any, and kept for the next run."""
        path = self.src["project"] / "skies/approved-layout.json"
        with self.lock:
            if self.base_layout is None:
                got = read(path, {})
                if got.get("key") != self.ref["key"]:
                    report = layout(self.src["project"], path.with_name("approved-check.json"))
                    got = {"key": self.ref["key"], "errors": sorted(layout_errors(report)), "faint": faint_texts(report)}
                    write(path, got)
                self.base_layout = set(got["errors"]), got["faint"]
        return self.base_layout

    def check(self, v):
        folder = Path(v["folder"])
        bare = lambda rows: {re.sub(r"^L\d+", "", r) for r in rows}   # without the line number, which moves with every edit
        errors, warns = lint(folder)
        base_errors, base_warns = map(bare, self.ref["lint"])
        new = [e for e in errors if not bare([e]) <= base_errors]
        if new:
            raise Failed("motion lint: " + "; ".join(new[:3]))
        report = layout(folder, folder / "check.json")
        errors, faint = layout_errors(report), faint_texts(report)
        base_errors, base_faint = self.approved_layout() if errors or faint else (set(), [])
        faint = new_faint(faint, base_faint)
        fresh = {e for e in errors - base_errors if not e.startswith("contrast: contrast")} | {"contrast: " + faint_line(r) for r in faint if r["error"]}
        if fresh:
            raise Failed(f"the layout check found: {'; '.join(sorted(fresh)[:3])} (all in {folder / 'check.json'})")
        said = "clean" if not errors else "only errors the approved short has too"
        if faint:
            said = f"{len(faint)} text{'s' * (len(faint) != 1)} hard to read that the approved short does not have"
        got = {"lint_new_warnings": [w for w in warns if not bare([w]) <= base_warns], "layout": said, "hard_to_read": [faint_line(r) for r in faint]}
        for what, rows in (("hard to read:", got["hard_to_read"]), ("new motion lint warning:", got["lint_new_warnings"])):
            for row in rows:
                say("NOTE", v["name"], what, row)
        return got

    def render(self, v):
        folder = Path(v["folder"])
        raw = folder / "renders" / "raw.mp4"
        raw.parent.mkdir(exist_ok=True)
        raw.unlink(missing_ok=True)
        started = time.monotonic()
        code = hyperframes(["render", "-o", "renders/raw.mp4"], folder, folder / "render.log")
        if code or not raw.is_file():
            raise Failed(f"the render stopped (exit {code}), see {folder / 'render.log'}")
        if sha(folder / "index.html") != v["page"]:
            raise Failed("its page changed while it rendered")
        log = (folder / "render.log").read_text(encoding="utf8", errors="replace")
        v["second_route"], v["router_off"] = bool(SECOND_ROUTE.search(log)), bool(ROUTER_OFF.search(log))
        return round(time.monotonic() - started, 1)

    def one(self, v, last=False):
        """One version from its page to its checked file. None: HyperFrames fell back to its second route, so it has to be drawn again alone."""
        folder = Path(v["folder"])
        say("start", v["name"])
        with cf.ThreadPoolExecutor(1) as pool:
            checking = None if v.get("checked") else pool.submit(self.check, v)
            seconds = self.render(v)
            v["checked"] = checked = v.get("checked") or checking.result()
        if v["second_route"]:
            if not last:
                say(v["name"], "was drawn by HyperFrames' second route because the machine was full. It is made again on its own at the end")
                return None
            say("NOTE", v["name"], "was drawn by HyperFrames' second route again (screenshots). The checks passed, the file is bigger than its siblings")
        if v["router_off"]:
            say("NOTE", v["name"], "was drawn with HyperFrames' fast parallel drawing switched off on this machine. The checks are the same, it only takes longer")
        done = folder / "renders" / "done.mp4"
        video = join_sound(folder / "renders/raw.mp4", self.src, done)
        until = v.get("until", 0)
        scan = flash(done, folder / "flash.json", cut_times(self.ref["flash"]))
        faults, new_cuts, opening_cuts, fast = flash_faults(scan, self.ref["flash"], until)
        if faults:
            raise Failed("; ".join(faults[:4]))
        if new_cuts:
            say("NOTE", v["name"], "reads as a hard cut where the approved short does not, look at it: " + ", ".join(f"{f / 30:.2f} s" for f in new_cuts))
        if fast:
            say("NOTE", v["name"], "reads as a double cut in a fast move the approved short has on the same frames, look at it: " + ", ".join(f"{f / 30:.2f} s" for f in fast))
        if opening_cuts:
            say("NOTE", v["name"], "has a hard cut inside its new opening, look at it: " + ", ".join(f"{f / 30:.2f} s" for f in opening_cuts))
        empty = [s for s in blank(done, self.src["master"]) if s * 30 >= until]
        if empty:
            raise Failed(f"the picture is one flat colour at {', '.join(f'{s} s' for s in empty[:6])}, where the approved short is not")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(done), "-vf", "fps=1,scale=216:-2,tile=12x12", "-frames:v", "1", str(folder / "sheet.jpg")], check=True)
        receipt = {"key": v["key"], "name": v["name"], "sky": v["sky"], "screen": v["screen"], "source": self.data["source"], "approved": self.src["picture"],
                   "page": v["page"], "frames": self.src["frames"], "video": video, "sound": self.src["sound"], "render_s": seconds, **checked,
                   "second_route": v["second_route"], "parallel_off": v["router_off"], "ordinary_source": self.src["ordinary"], "new_hard_cuts": new_cuts, "cuts_in_the_opening": opening_cuts, "fast_moves": fast}
        (folder / "renders/raw.mp4").unlink()
        return receipt

    def compare_body(self, v, receipt):
        """An opening version against the same sky and screen without the opening, or the approved picture when that is what it came from."""
        if not v.get("opening"):
            return
        done = Path(v["folder"]) / "renders/done.mp4"
        twin = next((w for w in self.versions if not w.get("opening") and (w["sky"], w["screen"]) == (v["sky"], v["screen"]) and w.get("edit") == v.get("edit")), None)
        other = None
        if twin:
            other = next((p for p in (Path(twin["folder"]) / "renders/done.mp4", self.file(twin)) if p.is_file()), None)
        elif v["sky"] == "day" and v["screen"] == "split":
            other = self.src["master"]
        if other:
            receipt["body"] = body_match(done, other, v["until"])
        else:
            receipt["body"] = "not compared: the list has no version with this sky and screen and the approved opening"
            say("NOTE", v["name"], receipt["body"])

    def publish(self, v, receipt):
        """The receipt goes into made.json before the file moves, so a stop at any point leaves only files the next run recognises."""
        done, dst = Path(v["folder"]) / "renders/done.mp4", self.file(v)
        self.out.mkdir(parents=True, exist_ok=True)
        rows = read(self.ledger, {})
        if dst.exists():   # an older version of this one: kept, never written over
            was = sha(dst)
            if was != rows.get(dst.name, {}).get("sha256"):
                raise Failed(f"{dst.name} is already in the folder and was not made by this list. Move it away first")
            set_aside(dst, was)
        receipt = {**receipt, "file": str(dst), "sha256": sha(done), "list": str(self.data["path"])}
        write(self.ledger, {**rows, dst.name: receipt})
        os.replace(done, dst)
        write(Path(v["folder"]) / "receipt.json", receipt)

    def make(self, jobs):
        import gpu_lock, qos_watch
        self.lock, self.base_layout = threading.Lock(), None
        fails, receipts, again = {}, {}, []
        self.others()
        self.tidy()
        if not self.src["ordinary"]:
            say("NOTE the approved picture was not made by the ordinary Sky render. The versions are, so they can differ from it in more than their version")
        todo = [v for v in self.picked if not self.finished(v)]
        for v in self.picked:
            if v not in todo:
                say("kept", v["name"], "(finished before, nothing changed)")
        if todo:
            slow = slow_machine()
            if slow:
                say("NOTE", slow)
            self.ref = self.reference()
            calm = qos_watch.start()
            try:
                def take(v, job):
                    try:
                        got = job()
                        if got is None:
                            again.append(v)
                            return
                        receipts[v["name"]] = got
                        say("rendered and checked", v["name"], f"{got['render_s']} s")
                    except Exception as e:
                        fails[v["name"]] = str(e) if isinstance(e, (Failed, Refused)) else f"{type(e).__name__}: {e}"
                with gpu_lock.held(f"{len(todo)} versions of {self.data['source']}"):
                    with cf.ThreadPoolExecutor(max(1, jobs)) as pool:
                        running = {pool.submit(self.one, v): v for v in todo}
                        for job in cf.as_completed(running):
                            take(running[job], job.result)
                    for v in again:
                        take(v, lambda: self.one(v, last=True))
            finally:
                calm()
            for v in todo:
                if v["name"] in receipts:
                    try:
                        self.compare_body(v, receipts[v["name"]])
                    except Failed as e:
                        fails[v["name"]] = str(e)
            for v in todo:
                if v["name"] in receipts and v["name"] not in fails:
                    try:
                        self.publish(v, receipts[v["name"]])
                    except Failed as e:
                        fails[v["name"]] = str(e)
                    except OSError as e:
                        fails[v["name"]] = f"its file could not be put in place ({e.strerror or e}). Is the older one open somewhere?"
        for name, why in fails.items():
            say("FAILED", name + ":", why)
        self.missing.update(fails)
        self.overview()
        return fails

    def overview(self):
        """Only files that are what the list says now. Every other version of the list is named as missing."""
        rows = {v["name"]: got for v in self.versions if (got := self.finished(v))}
        where = self.out / "overview.html"
        if not rows and not where.is_file():
            return
        first = self.out / f"{self.data['title']} - 01 Approved.mp4"
        if not first.is_file() or sha(first) != self.src["picture"]:
            shutil.copyfile(self.src["master"], first)
        cards = [("Approved", "the original", first.name, "")]
        for v in self.versions:
            if v["name"] in rows:
                faint = len(rows[v["name"]].get("hard_to_read") or [])
                cards.append((v["name"], ("full screen, " if v["screen"] == "full" else "") + ("the approved sky" if v["sky"] == "day" else v["sky"]) + (", another opening" if v.get("opening") else ""),
                              self.file(v).name, f"{faint} text{'s' * (faint != 1)} hard to read" if faint else ""))
        gone = [(v["name"], self.missing.get(v["name"]) or "not made since it, the approved picture or a tool changed") for v in self.versions if v["name"] not in rows]
        for name, why in gone:
            if name not in [v["name"] for v in self.picked]:
                say("missing", name + ":", why)
        where.write_text(overview_page(self.data["title"], cards, gone), encoding="utf8")
        say("overview", where)
        self.look_at = [name for name, got in rows.items() if got.get("hard_to_read") or got.get("lint_new_warnings") or got.get("new_hard_cuts") or got.get("cuts_in_the_opening") or got.get("fast_moves")]


def overview_page(title, cards, gone=()):
    from urllib.parse import quote
    e = htm.escape
    body = "".join(f'<figure><video src="{quote(file)}" preload="metadata" playsinline muted></video><figcaption><b>{e(name)}</b><span>{e(what)}{f"<em>{e(note)}</em>" if note else ""}</span></figcaption></figure>'
                   for name, what, file, note in cards)
    lost = "".join(f"<p><b>{e(name)}</b> is not here: {e(why)}</p>" for name, why in gone)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#0c0c0d;color:#f2efe9;font:15px/1.4 Hanken Grotesk,Segoe UI,sans-serif}}
header{{position:sticky;top:0;z-index:2;display:flex;gap:18px;align-items:center;padding:14px 24px;background:#0c0c0df2;border-bottom:1px solid #2a2927}}
h1{{font-size:18px;font-weight:650;margin:0}}button{{font:inherit;color:#0c0c0d;background:#ff7241;border:0;border-radius:6px;padding:7px 16px;cursor:pointer}}
button:focus-visible,input:focus-visible,video:focus-visible{{outline:2px solid #ff7241;outline-offset:3px}}input{{flex:1;accent-color:#ff7241}}
output{{font:12px Geist Mono,Consolas,monospace;min-width:88px;text-align:right;color:#b5b0a7}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:22px;padding:24px}}figure{{margin:0}}
video{{width:100%;aspect-ratio:9/16;display:block;background:#000;border-radius:8px;cursor:pointer}}figure.on video{{box-shadow:0 0 0 2px #ff7241}}
figcaption{{display:flex;justify-content:space-between;gap:10px;padding:9px 2px}}figcaption span{{color:#a09b92;text-align:right}}
em{{display:block;font-style:normal;color:#ff7241}}aside{{padding:0 24px 24px;color:#b5b0a7}}aside:empty{{display:none}}aside p{{margin:0 0 6px}}aside b{{color:#f2efe9}}</style></head><body>
<header><h1>{e(title)}</h1><button id="go">Play all</button><input id="at" type="range" min="0" max="1000" value="0" aria-label="Position"><output id="now">0:00</output></header>
<main>{body}</main><aside>{lost}</aside><script>
const all=[...document.querySelectorAll('video')],go=document.getElementById('go'),at=document.getElementById('at'),now=document.getElementById('now');let lead=all[0],on=false;
const hear=v=>{{lead=v;all.forEach(x=>{{x.muted=x!==v;x.parentNode.classList.toggle('on',x===v)}})}};
const play=x=>{{on=x;go.textContent=x?'Pause':'Play all';all.forEach(v=>{{v.currentTime=lead.currentTime;x?v.play().catch(()=>{{}}):v.pause()}})}};
go.onclick=()=>play(!on);all.forEach(v=>v.onclick=()=>{{const same=v===lead&&!v.muted;hear(v);play(same?!on:true)}});
at.oninput=()=>all.forEach(v=>v.currentTime=at.value/1000*(lead.duration||0));
setInterval(()=>{{if(!lead.duration)return;if(document.activeElement!==at||on)at.value=lead.currentTime/lead.duration*1000;now.textContent=Math.floor(lead.currentTime/60)+':'+String(Math.floor(lead.currentTime%60)).padStart(2,'0');
if(on){{all.forEach(v=>{{if(Math.abs(v.currentTime-lead.currentTime)>.12)v.currentTime=lead.currentTime}});if(lead.ended)play(false)}}}},250);
hear(lead);</script></body></html>"""


# ---------------------------------------------------------------- one version in the ordinary player

HEAD = '''"""{name}, a version of {source} (tools/editions.py). Below the next line: the approved short.py, unchanged."""
import pathlib, sys; sys.path.append(str(pathlib.Path(__file__).resolve().parents[4] / "tools")); import editions; editions.attach(__file__)
'''


def to_player(group, v):
    """A finished version as an ordinary project of its own, its file loaded in the beat player. No approval comes with it."""
    src, got = group.src, group.finished(v)
    if not got:
        raise Refused(f"{v['name']} is not finished yet, or its list changed. Run make first.")
    home = ROOT / "work" / f"{src['home'].name}-{slug(v['name'])}"
    if home.exists():
        raise Refused(f"work/{home.name} exists already. Carry on in that project.")
    if not src["spec"]:
        raise Refused(f"work/{src['home'].name} has no local short.py to make a project from.")
    try:
        out = home / "v2/sky"
        out.mkdir(parents=True)
        for name in ("words.json", "beats.json", "facts.json", "metadata.json"):
            if (src["home"] / name).is_file():
                shutil.copyfile(src["home"] / name, home / name)
        for name in ("img", "assets"):
            if (src["home"] / name).is_dir():
                shutil.copytree(src["home"] / name, home / name, ignore=shutil.ignore_patterns("prep.json", "*.part"))
        if v.get("images_path"):
            shutil.copytree(v["images_path"], home / "img", dirs_exist_ok=True)
        for p in src["project"].iterdir():   # the spec's own modules and data, not what a build or the player wrote
            if p.is_file() and p.suffix in (".py", ".js", ".json", ".css") and p.name not in ("engine.json", "plan.json", "package.json", "hyperframes.json"):
                shutil.copyfile(p, out / p.name)
        note = {k: v[k] for k in ("name", "sky", "screen", "opening", "until") if k in v}
        if v.get("edit_path"):
            shutil.copytree(Path(v["edit_path"]).parent, out / "version", ignore=shutil.ignore_patterns("__pycache__", "*.mp4"))
            note["edit_path"] = "version/" + Path(v["edit_path"]).name
        write(out / "version.json", {**note, "source": src["home"].name, "approved_source": src["picture"]})
        spec = out / "short.py"
        text = src["spec"].read_text(encoding="utf-8-sig")
        spec.write_text(HEAD.format(name=v["name"].replace('"', "'"), source=src["home"].name) + text, encoding="utf8")
        subprocess.run([sys.executable, "-B", str(ROOT / "tools/run_state.py"), "init", home.name, "--template", "ivory"], check=True, stdout=subprocess.DEVNULL, cwd=ROOT)
        page(spec, None, load=got["file"], page=got["page"])
    except BaseException:
        shutil.rmtree(home, ignore_errors=True)   # nothing half made: this call created the folder
        raise
    say("in the player:", f"python -B tools/beat_review_v2/server.py work/{home.name}/v2/sky")
    return home


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8", errors="replace")
        sys.stderr.reconfigure(encoding="utf8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["_page"]:
        try:
            got = _page(json.loads(Path(argv[1]).read_text(encoding="utf8")))
        except Refused as e:
            got = {"refused": str(e)}
        write(argv[2], got)
        return 0
    if argv[:1] == ["example"]:
        print(json.dumps(EXAMPLE, indent=1))
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "make", "player"])
    ap.add_argument("list")
    ap.add_argument("--only", help="names from the list, with commas")
    ap.add_argument("--jobs", type=int, default=int(os.environ.get("CLAUDE_EDIT_EDITIONS_JOBS") or JOBS), help=f"renders at the same time (default {JOBS})")
    a = ap.parse_args(argv)
    try:
        group = Set(a.list, a.only)
        group.build()
        if a.command == "check":
            return look(group)
        if a.command == "player":
            if len(group.picked) != 1:
                raise Refused("The player takes one version at a time: name it with --only.")
            to_player(group, group.picked[0])
            return 0
        fails = group.make(a.jobs)
    except Refused as e:
        print("Cannot do this list. " + str(e), file=sys.stderr)
        return 2
    except Failed as e:
        print("Stopped before any version: " + str(e), file=sys.stderr)
        return 1
    look_at = [n for n in getattr(group, "look_at", []) if n in [v["name"] for v in group.picked]]
    print(f"{len(group.picked) - len(fails)} of {len(group.picked)} versions finished in {group.out}" + (f". Look at the NOTE lines of: {', '.join(look_at)}" if look_at else ""))
    return 1 if fails else 0


def look(group):
    """Checks and one still a beat for every version, before any render."""
    import edit_checks
    group.lock, group.base_layout, group.ref = threading.Lock(), None, group.reference()
    rows = beats(group)
    times = edit_checks.snapshot_times(None, 30, group.src["frames"], rows)
    fails = {}

    def both(v):
        with cf.ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(group.check, v), pool.submit(stills, Path(v["folder"]), times)]
            return [j.result() for j in jobs][1]
    with cf.ThreadPoolExecutor(2) as pool:
        jobs = {pool.submit(both, v): v for v in group.picked}
        for j in cf.as_completed(jobs):
            name = jobs[j]["name"]
            try:
                say("look at", j.result())
            except Failed as e:
                fails[name] = str(e)
                say("FAILED", name + ":", e)
    return 1 if fails else 0


def beats(group):
    pic = read(group.src["master"].with_name("beats.lock.json"), {})
    rows = pic.get("beats") or [{"start_frame": 0, "end_frame": group.src["frames"]}]
    return [{"start_frame": r["start_frame"], "end_frame": r["end_frame"]} for r in rows]


if __name__ == "__main__":
    sys.exit(main())
