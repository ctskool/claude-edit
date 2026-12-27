"""The split and remembered measurement behind layout_gate.py.

Only one scene of a charcoal page is ever on screen, so a scene can be measured on a small page: the same stage, clock,
ground, face window and narration with the other scenes left out. Groups of scenes run in several browsers at once
(layout_shards.mjs, HyperFrames' own check code plus the kit's audit), and the raw findings of a scene are kept and used
again while nothing that can change them has changed.

What a kept scene is bound to (scene_key): its page, every file the page or the stage names by content, files it asked
for while it ran, the stage page without the other scenes, what the face window does during the scene, its length and
sample times on its own clock, the project's HyperFrames settings, the measuring code, HyperFrames and the browser.
Anything not recognised makes it a miss, or sends the whole check to the ordinary assembled route (NotSplit).

Both switches are on by default on Windows, where they were measured, and off elsewhere unless set to 1. Neither has run
on macOS or Linux.
  CLAUDE_EDIT_LAYOUT_SPLIT=0   always the ordinary route: `hyperframes check` on the assembled page, then the audit
  CLAUDE_EDIT_LAYOUT_SEEN=0    split, but measure every scene again
  CLAUDE_EDIT_LAYOUT_LANES=n   at most n browsers for one check (default by cores and free memory)
"""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

KIT = Path(__file__).resolve().parent
SHORTS = KIT.parents[2]
sys.path.insert(0, str(SHORTS / "tools"))
import browser_budget  # noqa: E402
from beat_render import tied  # noqa: E402
from edit_files import exclusive, write_text  # noqa: E402

LANE = KIT / "layout_shards.mjs"
HF = SHORTS / "node_modules/hyperframes"
ENGINE = (LANE, KIT / "layout_shards.py", KIT / "layout_audit.mjs", SHORTS / "tools/beat_render/measure.mjs",
          SHORTS / "tools/beat_render/hf.mjs", HF / "package.json")
SILENT = 150                     # seconds without a word from a lane before it counts as stuck
MACHINE_LANES = 10               # browsers all layout checks on this machine may use together
FORMAT = 4


class NotSplit(Exception):
    """This page needs the ordinary assembled check. The text says why."""


def off(name):
    return os.environ.get(name, "1" if sys.platform == "win32" else "0") == "0"


# ---------------------------------------------------------------- the page

HOST = re.compile(r'[ \t]*<div id="([\w.-]+)" class="scene" data-composition-id="\1" '
                  r'data-composition-src="compositions/\1\.html" ([^>]*)></div>\r?\n?')
HOST_ATTRS = re.compile(r'data-start="([\d.]+)" data-duration="([\d.]+)"((?: [\w-]+="[^"]*")*)')
GROUND = re.compile(r'(<div id="ground-clip" data-layout-ignore><pre id="ground">)([^<]*)(</pre></div>)')
GROUND_MOVE = re.compile(r'^[ \t]*tl\.fromTo\("#ground", \{ x: 0 \}, \{ x: -?[\d.]+, duration: [\d.]+, ease: "none" \}, 0\);[ \t]*\r?\n', re.M)
FACE_LINE = re.compile(r'^[ \t]*tl\.(set|fromTo)\("#facewin", (.*), ([\d.]+)\);[ \t]*\r?$', re.M)
FACE_FIRST = re.compile(r'gsap\.set\("#facewin", \{ transformOrigin: "0 0", \.\.\.(\{[^{}]*\})(, opacity: 0)? \}\);')
COMMENT = re.compile(r"<!--.*?-->|^[ \t]*//[^\n]*$", re.S | re.M)
# Where the page's length stands in the builder's ordinary page: the whole video on its own clock, his camera as one film
# under it. Each must be there exactly once. A reel or a page that starts later has another clock.
LENGTHS = [re.compile(x) for x in (
    r'(<div id="root" data-composition-id="main" data-start="0" data-duration=")([\d.]+)(")',
    r'(<video id="face" class="clip" src="assets/face\.mp4" data-start="0" data-duration=")([\d.]+)(" data-media-start="0\.004")',
    r'(const clock = \{ t: 0 \};\s+const main = gsap\.timeline\(\{ paused: true \}\);\s+main\.fromTo\(clock, \{ t: 0 \}, \{ t: )([\d.]+, duration: [\d.]+)(, ease: "none", onUpdate: \(\) => tl\.time\(clock\.t, false\) \}, 0\);\s+tl\.time\(0, false\);)')]
VOICE_LENGTH = re.compile(r'(<audio id="voice" src="assets/voice\.m4a" data-start="0" data-duration=")([\d.]+)(" data-media-start="0")')
EMBEDDED = re.compile(r"base64,[A-Za-z0-9+/=]{64,}")
FILE_END = re.compile(r"\.(?:html?|css|m?js|json|svg|png|jpe?g|webp|gif|avif|bmp|ico|woff2?|ttf|otf|mp4|mov|webm|m4a|mp3|wav|m4v|txt|csv|glb|gltf|bin|wasm|lottie|srt|vtt)\b", re.I)
FILE_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_@%+~./-")


def light(text):
    """The page with every embedded font or picture replaced by its hash: the same information, quick to read."""
    return EMBEDDED.sub(lambda m: "base64," + hashlib.sha256(m[0].encode()).hexdigest(), text)


def names_in(text):
    """Everything in a page that looks like a file name, sorted."""
    out = set()
    for m in FILE_END.finditer(text):
        i = m.start()
        while i and (text[i - 1] in FILE_CHARS or (text[i - 1] > "\x7f" and text[i - 1].isalnum())):
            i -= 1
        if i < m.start():
            out.add(text[i:m.end()])
    return sorted(out)


def values(text):
    """{ x: 1, y: 2, opacity: 0 } or { ...{ x: 1 }, duration: 0.3 } -> dict, or None when it is anything else."""
    text = text.strip()
    if not (text.startswith("{") and text.endswith("}")):
        return None
    text = re.sub(r"\.\.\.\{([^{}]*)\}", r"\1", text[1:-1])
    out = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        m = re.fullmatch(r'(\w+): (-?[\d.]+|"[\w. ]*"|true|false)', part)
        if not m:
            return None
        out[m[1]] = m[2]
    return out


def split_pair(text):
    """The two objects of a fromTo call."""
    depth = 0
    for i, c in enumerate(text):
        depth += (c == "{") - (c == "}")
        if not depth and c == ",":
            return text[:i], text[i + 1:]
    return text, ""


class Page:
    """index.html taken apart: the scene hosts, the face window's moves, and everything else as the stage."""

    def __init__(self, full):
        self.full = Path(full)
        self.text = (self.full / "index.html").read_text(encoding="utf8")
        text = self.text
        self.hosts = {}
        for m in HOST.finditer(text):
            a = HOST_ATTRS.fullmatch(m[2])
            if not a or m[1] in self.hosts:
                raise NotSplit(f"scene host {m[1]} is not the builder's")
            self.hosts[m[1]] = (float(a[1]), float(a[2]), a[3])
        if not self.hosts or text.count("data-composition-src") != len(self.hosts):
            raise NotSplit("scene hosts are not the builder's")
        end = -1.
        for sid, (start, length, _) in sorted(self.hosts.items(), key=lambda kv: kv[1][0]):
            if length <= 0 or start < end - .0015:
                raise NotSplit(f"scene {sid} is on screen together with another scene")
            end = start + length
        m = re.search(r'data-composition-id="main"[^>]*data-duration="([\d.]+)"', text)
        if not m or end > float(m[1]) + .05:
            raise NotSplit("the page's clock does not cover its scenes")
        self.duration = float(m[1])
        shell = light(HOST.sub("", text))
        self.body, shell = shell, COMMENT.sub("", shell)
        self.names = names_in(shell)
        if any(len(x.findall(shell)) != 1 for x in LENGTHS):
            # Not the ordinary page: every word of it counts, the list of scenes and their times included.
            self.moves, self.first, self.shell = None, {}, light(text)
            return
        for x in (*LENGTHS, VOICE_LENGTH):
            shell = x.sub(r"\1\3", shell)
        self.moves, self.first = self.face_moves(shell)
        if self.moves is not None:
            shell = FACE_FIRST.sub("", FACE_LINE.sub("", shell))
        shell = GROUND_MOVE.sub("", GROUND.sub(r"\1\3", shell))
        self.shell = re.sub(r"\s*\n\s*", "\n", shell)

    def face_moves(self, shell):
        """[(start, end, before, after, text)], or None when a line is not one the builder writes: then every face line stays
        in the stage text, times included, and any change of the cut measures every scene again."""
        lines = [x for x in shell.splitlines() if '"#facewin"' in x and "tl." in x]
        first = FACE_FIRST.search(shell)
        if len(lines) != len(FACE_LINE.findall(shell)) or ("#facewin" in shell and lines and not first):
            return None, {}
        state = {**(values(first[1]) or {}), "opacity": "0" if first[2] else "1"} if first else {}
        moves = []
        for m in FACE_LINE.finditer(shell):
            t = float(m[3])
            a, b = (m[2], "") if m[1] == "set" else split_pair(m[2])
            before, after = values(a), values(b) if b else None
            if before is None or (b and after is None):
                return None, {}
            if m[1] == "set":
                moves.append((t, t, {}, before, f"set {a}"))
            else:
                length = float(after.pop("duration", "0.5"))
                for name in ("ease", "immediateRender", "overwrite"):
                    after.pop(name, None)
                moves.append((t, t + length, before, after, f"fromTo {m[2]}"))
        if moves != sorted(moves, key=lambda x: x[0]):
            return None, {}
        return moves, state

    def face_during(self, start, end):
        """(where the face window stands when the scene opens and what it does until the scene closes, when it does that in
        milliseconds of the scene's clock)"""
        if self.moves is None:
            return "in the stage", []
        state, during = dict(self.first), []
        for a, b, _, after, text in self.moves:
            if b <= start + .0015:
                state.update(after)
            elif a < end - .0015:
                during.append((round((a - start) * 1000), text))
        if not during and state.get("opacity") == "0" and set(state) <= {"x", "y", "scale", "opacity"}:
            return "hidden", []
        return [sorted(state.items()), [text for _, text in during]], [t for t, _ in during]

    def with_scenes(self, ids):
        return HOST.sub(lambda m: m[0] if m[1] in ids else "", self.text)


# ---------------------------------------------------------------- what only the assembled page can show

SHARED_CSS = re.compile(r"@(?!media\b|supports\b|container\b|font-face\b|(?:-webkit-)?keyframes\b)[\w-]+")
WIDE_JS = re.compile(r"\bglobalThis\b|\blocalStorage\b|\bsessionStorage\b|\bcustomElements\b|\.prototype\b|\bdocument\.(?:body|documentElement|head|write\w*|title|styleSheets|adoptedStyleSheets|cookie|fonts)\b"
                     r"|\bgsap\.(?:defaults|config|ticker|globalTimeline|registerEase|registerEffect|registerPlugin|updateRoot|exportRoot|killTweensOf)\b|\bCustomEase\b|\bwindow\.(?:parent|top|document)\b"
                     r"|\b(?:Math|Date|performance)\.\w+\s*=[^=]|\bsetInterval\b|\baddEventListener\b")
WINDOW_SET = re.compile(r"\bwindow(?:\.(\w+)|\[[\"']([^\"']+)[\"']\])\s*(?:[-+*/|&?]{0,2})=(?!=)")


CSS_MARK = re.compile(r"""\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|[{};]""", re.S)


def css_blocks(css):
    """(head, body) of every top-level rule, body None for a statement."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    start, depth, head = 0, 0, ""
    for m in CSS_MARK.finditer(css):
        c = m[0]
        if c == "{":
            if not depth:
                head, start = css[start:m.start()].strip(), m.end()
            depth += 1
        elif c == "}":
            depth -= 1
            if not depth:
                yield head, css[start:m.start()]
                start = m.end()
        elif c == ";" and not depth:
            if css[start:m.start()].strip():
                yield css[start:m.start()].strip(), None
            start = m.end()


def shared_by(html):
    """(names a scene defines for the whole page: {name: definition}, reasons it can reach other scenes).

    HyperFrames puts every selector of a scene under that scene and runs its script inside a function whose document is the
    scene. What still reaches the whole page: a bare * rule, at-rules (fonts and keyframes by name), and a script that
    writes to window, the document or gsap itself."""
    names, wide = {}, []

    def walk(css):
        for head, body in css_blocks(css):
            if body is None:
                wide.append(head[:60])
            elif head.startswith("@font-face"):
                d = {k.strip().lower(): " ".join(v.split()) for k, _, v in (x.partition(":") for x in body.split(";")) if v}
                names["font " + "/".join(d.get(k, "") for k in ("font-family", "font-weight", "font-style", "unicode-range"))] = json.dumps(d, sort_keys=True)
            elif re.match(r"@(-webkit-)?keyframes\b", head):
                names["keyframes " + head.split()[-1]] = " ".join(body.split())
            elif SHARED_CSS.match(head):
                wide.append(head[:60])
            elif head.startswith("@"):
                walk(body)
            elif "*" in (s.strip() for s in head.split(",")):
                wide.append("a bare * rule")

    for m in re.finditer(r"<style[^>]*>(.*?)</style>", html, re.S | re.I):
        walk(m[1])
    if re.search(r"<link\b[^>]*stylesheet", html, re.I):
        wide.append("a linked stylesheet")
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S | re.I):
        script = re.sub(r"/\*.*?\*/|(?<![:\"'])//[^\n]*", "", m[2], flags=re.S)
        if re.search(r"\bsrc=|type=[\"']module", m[1]):
            wide.append("a linked or module script")
        wide += [x[0] for x in WIDE_JS.finditer(script)]
        for w in WINDOW_SET.finditer(script):
            name = w[1] or w[2]
            if name != "__timelines":
                names["window." + name] = script
    if "data-composition-src" in html:
        wide.append("a composition inside the scene")
    return names, wide


def assembled_only(page, scenes):
    """The cheap assembled check: the one thing small pages cannot show is a scene reaching into another scene. Every scene
    of the page is read for it, also the ones that are not measured again. Returns the reasons, most telling first."""
    seen, reasons = {}, []
    for name, text in shared_by(re.sub(r"<div id=\"root\".*", "", page.shell, flags=re.S))[0].items():
        seen[name] = ("the stage", text)
    ids = dict.fromkeys(stage_ids(page.body), "the stage")
    for sid, html in scenes.items():
        names, wide = shared_by(html)
        reasons += [f"{sid}: {x}" for x in sorted(set(wide))]
        for name, text in names.items():
            other = seen.setdefault(name, (sid, text))
            if other[1] != text or (name.startswith("window.") and other[0] != sid):
                reasons.append(f"{sid} and {other[0]} both define {name}")
        for name in set(re.findall(r'\sid="([^"]+)"', re.sub(r"<script.*?</script>|<style.*?</style>", "", html, flags=re.S | re.I))) - {"root"}:
            other = ids.setdefault(name, sid)
            if other != sid:
                reasons.append(f"{sid} and {other} both use the id {name}")
    return reasons


# ---------------------------------------------------------------- samples

HOLD = .2                        # seconds between the first and last look at an overlap for the finer grid to count it more than once:
                                 # two looks in a row (7 frames) do, so whatever stays half a second always counts, as do most from 0.27 s
GRID = 7                         # frames between two looks for text on text: whatever stays half a second is seen twice


def scene_frames(row, host, step, grid):
    """When a scene is looked at, counted in frames from its first: (first frame, the gate's own samples in seconds and in frames,
    a finer grid, how many milliseconds the first frame stands behind the scene's own clock).

    The finer grid lies between the samples for text on text, which `hyperframes check` also looks for between its own.
    None of it depends on where in the video the scene stands."""
    first, last = round(row["start"] * 30), round(row["end"] * 30)
    if abs(first / 30 - row["start"]) > .0011 or abs(last / 30 - row["end"]) > .0011 or last <= first:
        raise NotSplit(f"scene {row['id']} does not start and end on frames")
    times = sorted({t for _, t in grid([row], None, step)})
    base = [int((t - first / 30) * 30 + .02) for t in times]
    start, length, _ = host
    near = {b + d for b in base for d in (0, 1)}
    fine = [f for f in range(GRID, last - first - 2, GRID) if f not in near and (first + f) / 30 < start + length - .05]
    return first, times, base, fine, round((first / 30 - start) * 1000)


# ---------------------------------------------------------------- what a verdict is bound to

def digest(*parts):
    h = hashlib.sha256()
    for part in parts:
        raw = part if isinstance(part, bytes) else json.dumps(part, sort_keys=True, ensure_ascii=False).encode()
        h.update(str(len(raw)).encode() + b":" + raw)
    return h.hexdigest()


class Seen:
    """One small file per measured scene and one list of file hashes, in work/<id>/checks/.layout-seen/."""

    def __init__(self, folder):
        self.folder = Path(folder) if folder else None
        self.hashes, self.dirty = {}, False
        if self.folder:
            with contextlib.suppress(OSError, ValueError, AttributeError, KeyError, TypeError):
                known = json.loads((self.folder / "files.json").read_text("utf8"))
                if known["format"] == FORMAT:
                    self.hashes = {k: v for k, v in known["files"].items() if isinstance(v, list) and len(v) == 4}

    def sha(self, path, stat=None):
        """Content hash, remembered while size, both times and the file's identity stay the same."""
        st = stat or os.stat(path)
        key, stamp = os.path.normcase(os.path.abspath(path)), [st.st_size, st.st_mtime_ns, st.st_ino]
        old = self.hashes.get(key)
        # A file written within the last seconds can be written again inside the same clock tick.
        if old and old[:3] == stamp and time.time_ns() - st.st_mtime_ns > 3_000_000_000:
            return old[3]
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
        self.hashes[key] = [*stamp, h.hexdigest()]
        self.dirty = True
        return h.hexdigest()

    def shape(self, path):
        """What a layout check can see of a plain h264 film: that it is opaque, its size and its length. Not its picture:
        both tools read a film's pixels only to find clear ones, and this format has none. -> (key, seconds)"""
        st = os.stat(path)
        key, stamp = "shape " + os.path.normcase(os.path.abspath(path)), [st.st_size, st.st_mtime_ns, st.st_ino]
        old = self.hashes.get(key)
        if old and old[:3] == stamp and time.time_ns() - st.st_mtime_ns > 3_000_000_000:
            return tuple(old[3])
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=codec_name,profile,pix_fmt,width,height,sample_aspect_ratio,duration:stream_tags=alpha_mode,rotate:stream_side_data=rotation",
                              "-of", "json", str(path)], capture_output=True, text=True)
        info = json.loads(out.stdout or "{}").get("streams") or []
        if out.returncode or not info or info[0].get("codec_name") != "h264" or not str(info[0].get("pix_fmt")).startswith(("yuv420p", "yuvj420p")):
            return self.sha(path, st), None      # it may have clear pixels: bind to every byte
        length = float(info[0].pop("duration", 0) or 0)
        self.hashes[key] = [*stamp, [digest(info[0]), length]]
        self.dirty = True
        return tuple(self.hashes[key][3])

    def kept(self, key):
        """[{clock, layout, audit, asked}], newest first: what was found the times this scene was measured."""
        if not self.folder:
            return []
        try:
            data = json.loads((self.folder / key[:2] / (key + ".json")).read_text("utf8"))
            if data["key"] == key and data["format"] == FORMAT:
                return [x for x in data["times"] if {"clock", "layout", "audit", "asked"} <= set(x)]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return []

    def get(self, key, clock):
        """The page gives every start in whole milliseconds, so the same scene moved by whole frames can read one apart."""
        def near(x):
            return len(x["clock"]) == len(clock) and all(abs(a - b) <= 1 for a, b in zip(x["clock"], clock))
        return min(filter(near, self.kept(key)), key=lambda x: sum(abs(a - b) for a, b in zip(x["clock"], clock)), default=None)

    def put(self, key, clock, data):
        if self.folder:
            others = [x for x in self.kept(key) if x["clock"] != clock][:7]
            write_text(self.folder / key[:2] / (key + ".json"),
                       json.dumps({"key": key, "format": FORMAT, "times": [{"clock": clock, **data}, *others]}, ensure_ascii=False))

    def close(self):
        if self.folder and self.dirty:
            self.dirty = False
            live = {k: v for k, v in self.hashes.items() if k == "browser" or os.path.exists(k.removeprefix("shape "))}
            with contextlib.suppress(OSError):
                write_text(self.folder / "files.json", json.dumps({"format": FORMAT, "files": live}))
            old = time.time() - 30 * 86400
            with contextlib.suppress(OSError):
                for f in self.folder.glob("??/*.json"):
                    if f.stat().st_mtime < old:
                        f.unlink()


def browser_stamp():
    """The browser HyperFrames would launch: its path and file stamp."""
    probe = ("import {pathToFileURL} from 'node:url';const fs=await import('node:fs');"
             f"const d={json.dumps((HF / 'dist').as_posix())};let m;"
             "for(const f of fs.readdirSync(d))if(/^manager-.*\\.js$/.test(f)&&!m?.ensureBrowser)m=await import(pathToFileURL(d+'/'+f));"
             "const b=await m.ensureBrowser();const s=fs.statSync(b.executablePath);"
             "console.log('@'+JSON.stringify([b.executablePath,s.size,s.mtimeMs]));process.exit(0)")
    out = subprocess.run(["node", "--input-type=module", "-e", probe], cwd=SHORTS, capture_output=True, text=True, encoding="utf8", timeout=120).stdout
    line = next((x for x in out.splitlines() if x.startswith("@")), None)
    if not line:
        raise NotSplit("HyperFrames has no browser ready")
    return line


def engine(seen):
    """Everything that measures. The browser is looked up once and trusted while its file has the same stamp."""
    kept = seen.hashes.get("browser")
    stamp = None
    if kept:
        with contextlib.suppress(OSError, ValueError, KeyError, IndexError):
            path, size, mtime = json.loads(kept[3][1:])
            st = os.stat(path)
            if st.st_size == size and abs(st.st_mtime_ns / 1e6 - mtime) < 2 and kept[0] == seen.sha(HF / "package.json"):
                stamp = kept[3]
    if not stamp:
        stamp = browser_stamp()
        seen.hashes["browser"] = [seen.sha(HF / "package.json"), 0, 0, stamp]
        seen.dirty = True
    pins = [seen.sha(HF / m) for m in re.findall(r"^ '(dist/[^']+)':", LANE.read_text("utf8"), re.M)]
    return digest([seen.sha(p) for p in ENGINE], pins, stamp, FORMAT)


class Files:
    """What a name in a page stands for right now. A name that is no file counts as missing, which is also a fact."""

    def __init__(self, full, seen):
        self.full, self.seen, self.known = Path(full), seen, {}

    def __call__(self, name):
        if name not in self.known:
            value = None
            path = self.full / name.lstrip("/")
            with contextlib.suppress(OSError, ValueError):
                if ".." in Path(name).parts:         # written from inside compositions/
                    path = Path(os.path.normpath(self.full / "compositions" / name))
                    if not path.is_relative_to(self.full):
                        self.known[name] = ["outside this project", time.time_ns()]     # never the same twice
                        return self.known[name]
                if path.is_file():
                    value = list(self.seen.shape(path)) if path.suffix.lower() == ".mp4" else self.seen.sha(path)
            self.known[name] = value
        return self.known[name]

    def read(self, names):
        """Reading and probing in parallel; the answers are remembered here."""
        with ThreadPoolExecutor(12) as pool:
            list(pool.map(self, sorted(set(names) - set(self.known))))

    def camera(self, end):
        """His camera runs under the whole edit, so its length changes with every cut. A scene only needs it to reach its end."""
        shape = self("assets/face.mp4")
        return shape and [shape[0], shape[1] is None or shape[1] > end - .1]


def home_names(html):
    """A chapter copy keeps its clips in writer-clips/, the assembled edit in assets/clips/. The bytes are what counts."""
    return html.replace("writer-clips/", "assets/clips/")


# A script that can load a file by a name it puts together. What such a scene's page asked for all counts for the scene.
SCRIPTS = re.compile(r"<script[^>]*>.*?</script>", re.S | re.I)
LOADS = re.compile(r"\.src\b|\.href\b|\bsrcset\b|\bfetch\s*\(|XMLHttpRequest|\bImage\s*\(|\bimport\s*\(|setAttribute|\.load\s*\(|url\([^)]*(?:\$\{|[\"'`]\s*\+)"
                   r"|innerHTML|outerHTML|insertAdjacentHTML|createElement|Worker\s*\(|\bFontFace\b|Loader\b")


def asked_for(files, name):
    """A file a page asked for, under its name in the assembled edit."""
    found = files(name)
    return files(name.replace("assets/clips/", "writer-clips/", 1)) if found is None and name.startswith("assets/clips/") else found


def stage_files(page, files, end):
    special = {"assets/face.mp4": files.camera(end), "assets/voice.m4a": files("assets/voice.m4a") is not None}   # sound has no layout
    return [[n, special[n] if n in special else files(n)] for n in page.names]


def scene_key(page, sid, html, named, files, frames, behind, tool, settings):
    """(hash of everything that decides what is found, the scene's clock in milliseconds)"""
    start, length, attrs = page.hosts[sid]
    face, moves = page.face_during(start, start + length)
    return (digest(tool, settings, page.shell, stage_files(page, files, start + length), home_names(html),
                   sorted([home_names(n), files(n)] for n in named), face, attrs, frames),
            [behind, round(length * 1000), *moves])


# ---------------------------------------------------------------- the browsers

@contextlib.contextmanager
def lanes_for(wanted):
    """How many browsers this check may use now, with the slots held machine-wide: several writers check at once."""
    cores = os.cpu_count() or 1
    limit = os.environ.get("CLAUDE_EDIT_LAYOUT_LANES")
    most = int(limit) if limit and limit.isdigit() and int(limit) else max(1, min(
        8, cores // 3, int((free_memory() - 3e9) // 1.1e9), browser_budget.for_checks()))      # stills somebody waits for come first
    slots, folder = [], Path(tempfile.gettempdir()) / "claude-edit-layout-lanes"
    try:
        for i in range(max(1, min(MACHINE_LANES, cores // 2))):
            if len(slots) >= min(most, wanted):
                break
            slot = exclusive(folder / str(i), timeout=0)
            try:
                slot.__enter__()
            except (TimeoutError, OSError):
                continue
            slots.append(slot)
        yield max(1, len(slots))                 # with every slot taken one browser still works: slower, never stuck
    finally:
        for slot in slots:
            slot.__exit__(None, None, None)


def free_memory():
    try:
        import psutil
        return psutil.virtual_memory().available
    except ImportError:
        try:
            return int(subprocess.check_output(["node", "-p", "require('node:os').freemem()"], timeout=10))
        except (OSError, ValueError, subprocess.SubprocessError):
            return 4e9


class Lane:
    def __init__(self, copy, log):
        env = dict(os.environ, CI="1")
        self.proc = tied.spawn(["node", str(LANE), str(copy)], cwd=SHORTS, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=log, env=env)
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for raw in self.proc.stdout:
            if raw.startswith(b"@"):
                self.lines.put(json.loads(raw[1:]))
        self.lines.put(None)

    def say(self):
        """The next message, or None when the lane is gone or has been silent for too long."""
        try:
            return self.lines.get(timeout=SILENT)
        except queue.Empty:
            return None

    def close(self):
        with contextlib.suppress(OSError):
            self.proc.stdin.close()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            if os.name == "nt":                  # the browser this lane started goes with it
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
            else:
                self.proc.kill()
            self.proc.wait(10)
        self.proc.stdout.close()


MISSES = 8                       # failed groups in one check before it stops trying
MOST = 14                        # scenes on one page: past this a page's own size slows every sample


def groups(todo, lanes):
    """Neighbouring scenes together, equal amounts of work. One group for each browser, or some more when there are many
    scenes, so a slow group does not leave the other browsers idle."""
    many = len(todo) > MOST * lanes / 2
    n = min(len(todo), max(math.ceil(len(todo) / MOST), math.ceil(lanes * 1.5) if many else lanes))
    cost = [len(j["base"]) + 2 for j in todo]
    ends, total, run = [], sum(cost), 0
    for c in cost:                               # which of the n equal parts of the work this scene's middle falls in
        ends.append(min(n - 1, int((run + c / 2) * n / total)))
        run += c
    out, part = [], None
    for job, where in zip(todo, ends):
        if where != part or len(out[-1]) >= MOST:
            out.append([])
            part = where
        out[-1].append(job)
    return sorted(out, key=lambda g: -sum(len(j["base"]) for j in g))


class Unmeasured(NotSplit):
    """Nothing is wrong with the page: a browser did not get through. What was finished is kept, so another go is short."""


def measure(page, copy, todo, trace=lambda *_: None):
    """{scene id: findings}, plus page errors and failed requests. A group that fails is tried again on a fresh lane as two
    smaller ones: a full computer is slow, not wrong. What was finished before giving up goes along with the error."""
    results, problems = {}, {"errors": [], "failed_requests": [], "runtime": []}
    work = Path(copy) / "_layout"
    work.mkdir()
    with lanes_for(min(len(todo), 64)) as lanes:
        shards = groups(todo, lanes)
        lanes = min(lanes, len(shards))
        waiting, lock, failed = queue.Queue(), threading.Lock(), []
        left, made = [0], [0]

        def add(group, tries):
            with lock:
                i = made[0]
                made[0] += 1
                left[0] += 1
            index = work / f"{i}.html"
            index.write_text(page.with_scenes({j["id"] for j in group}), encoding="utf8", newline="")
            waiting.put((i, tries, {"shard": i, "index": str(index), "out": str(work / f"{i}.json"), "scenes": group}))

        for group in shards:
            add(group, 1)
        misses = [0]

        def run(n):
            lane = None
            with (work / f"lane-{n}.log").open("wb") as log:
                try:
                    while not failed and left[0]:
                        try:
                            i, tries, job = waiting.get(timeout=.2)
                        except queue.Empty:
                            continue
                        t0 = time.time()
                        if lane is None:
                            lane = Lane(copy, log)
                            first = lane.say()
                            if not first or not first.get("ready"):
                                raise NotSplit("the split check does not know this HyperFrames")
                        reason = "the browser lane stopped"
                        with contextlib.suppress(OSError):
                            lane.proc.stdin.write(json.dumps(job).encode() + b"\n")
                            lane.proc.stdin.flush()
                            while (said := lane.say()) and not (said.get("done") or said.get("failed")):
                                pass
                            reason = said.get("failed", "") if said else reason
                        answer = None
                        if not reason:
                            answer = json.loads(Path(job["out"]).read_text("utf8"))
                            want = {j["id"]: len(j["base"]) for j in job["scenes"]}
                            if not answer["ready"] or {k: v["samples"] for k, v in answer["scenes"].items()} != want:
                                answer, reason = None, "incomplete measurement"
                        if answer is None:
                            lane.close()
                            lane = None
                            group = job["scenes"]
                            with lock:
                                misses[0] += 1
                            if len(group) == 1 and tries >= 2 or misses[0] > MISSES:
                                raise Unmeasured(f"{', '.join(j['id'] for j in group)[:120]} could not be measured ({reason[:300]})")
                            trace(f"group {i} failed ({reason[:120]}), trying it in smaller parts")
                            half = (len(group) + 1) // 2
                            for part in (group[:half], group[half:]) if len(group) > 1 else (group,):
                                add(part, tries + 1)
                            with lock:
                                left[0] -= 1
                            continue
                        with lock:
                            clean = not any(answer[k] for k in problems)
                            for k in problems:
                                problems[k] += answer[k]
                            for sid, r in answer["scenes"].items():
                                results[sid] = {**r, "asked": answer.get("asked", []), "clean": clean}
                            left[0] -= 1
                            trace(f"group {i}: {len(job['scenes'])} scenes, {answer['samples']} samples, page {answer['open_ms']} ms, all {answer['ms']} ms, lane {n}, {time.time() - t0:.1f} s")
                except Exception as error:       # noqa: BLE001 - one lane's failure decides for all of them
                    failed.append(error)
                finally:
                    if lane:
                        lane.close()

        threads = [threading.Thread(target=run, args=(n,)) for n in range(lanes)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    if failed:
        error = failed[0] if isinstance(failed[0], NotSplit) else Unmeasured(f"{type(failed[0]).__name__}: {failed[0]}")
        error.results = results
        raise error
    return results, problems, lanes


# ---------------------------------------------------------------- the whole thing

def last_frame(row):
    return round(row["end"] * 30)



def local(record, start):
    """Findings on the scene's own clock, the way they are kept."""
    back = lambda t: round(t - start, 4)          # noqa: E731
    return {"layout": [{**f, "time": back(f["time"]), "times": [back(t) for t in f.get("times") or [f["time"]]]} for f in record["layout"]],
            "audit": [{**f, "time": back(f["time"])} for f in record["audit"]]}


def stage_ids(shell):
    """The ids of the stage. `hyperframes check` names an element by its id, else by its class, which a scene may use too."""
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", shell[max(shell.find("<body"), 0):], flags=re.S | re.I)
    tags = re.findall(r"<[a-z][^>]*>", body, re.I)
    for tag in tags:
        if not re.search(r"\sid=\"", tag) and re.search(r"\s(?:class|data-start|data-layout-name|data-composition-id)=", tag):
            raise NotSplit("the stage has an element with a class and no id: " + tag[:60])
    return {m[1] for tag in tags for m in re.finditer(r'\sid="([^"]+)"', tag)}


def across(findings, stage_ids):
    """A finding on the stage itself is one finding for the whole page, as `hyperframes check` groups it, not one per scene.
    Two scenes can each have a span.opt: those stay two."""
    out, stage = [], {}
    for f in findings:
        first = re.match(r"#([\w-]+)", f["selector"])
        if not first or first[1] not in stage_ids:
            out.append(f)
            continue
        old = stage.setdefault((f.get("sourceFile"), f["selector"], f["code"]), f)
        if old is f:
            out.append(f)
        else:
            old["times"] = sorted({*old["times"], *f["times"]})
            old["time"] = min(old["time"], f["time"])
    return out


def seen_folder(full):
    full = Path(full)
    if off("CLAUDE_EDIT_LAYOUT_SEEN") or not re.fullmatch(r"full(-[\w-]+)?", full.name):
        return None
    return full.parent / "checks" / ".layout-seen"


def check(*args, **kwargs):
    """Any surprise in here sends the check to the ordinary route, with its name."""
    try:
        return _check(*args, **kwargs)
    except Exception as error:                   # noqa: BLE001
        raise error if isinstance(error, NotSplit) else NotSplit(f"{type(error).__name__}: {error}") from error


def _check(full, rows, step, grid, copier, times=None, keep=False):
    """Findings of these scenes in the two reports layout_gate.py reads, plus what it did. Raises NotSplit.

    `times` replaces the sample times ({id: (base, fine, probe)}, video seconds): the parity tests use it to look at exactly
    the moments an ordinary run looked at. Nothing is kept then."""
    t0 = time.time()
    trace = (lambda *a: print("[layout]", *a, file=sys.stderr)) if os.environ.get("CLAUDE_EDIT_LAYOUT_TRACE") == "1" else lambda *a: None
    full = Path(full)
    page = Page(full)
    ids = [r["id"] for r in rows]
    if set(ids) - set(page.hosts) or len(set(ids)) != len(ids):
        raise NotSplit("a scene of this build is not on the page")
    if any(abs(r["start"] - page.hosts[r["id"]][0]) > .035 or abs(r["end"] - sum(page.hosts[r["id"]][:2])) > .035 for r in rows):
        raise NotSplit("the scene list and the page do not agree on the clock")
    raw = {sid: (full / f"compositions/{sid}.html").read_bytes() for sid in page.hosts}
    html = {sid: light(b.decode("utf8")) for sid, b in raw.items()}
    named = {r["id"]: names_in(html[r["id"]]) for r in rows}
    reasons = assembled_only(page, html)
    if reasons:
        raise NotSplit("scenes that reach outside themselves: " + "; ".join(reasons[:4]) + (f" and {len(reasons) - 4} more" if len(reasons) > 4 else ""))
    stage = stage_ids(page.body)
    seen = Seen(None if times else seen_folder(full))
    files = Files(full, seen)

    def read_ahead(names):
        files.read(names)
        seen.close()                             # what was read once stays known, whatever happens next

    kept, todo, keys, count, samples = {}, [], {}, {}, 0
    if not times:
        settings = [[n, files(n)] for n in ("hyperframes.json", "package.json", "meta.json")]
        read_ahead([*page.names, *(n for names in named.values() for n in names)])
        tool = engine(seen)
    for row in rows:
        sid = row["id"]
        if times:
            base, fine, probe = times[sid]
        else:
            first, base, b, f, behind = scene_frames(row, page.hosts[sid], step, grid)
            keys[sid] = scene_key(page, sid, html[sid], named[sid], files, [last_frame(row) - first, b, f], behind, tool, settings)
            old = seen.get(*keys[sid])
            if old and any(asked_for(files, n) != value for n, value in old["asked"]):
                old = None
            samples += len(b)
            count[sid] = len(b)
            if old:
                kept[sid] = old
                continue
            # Measured at the very moments the ordinary route takes, its rounding to milliseconds included.
            fine, probe = [round((first + n) / 30, 6) for n in f], []
            if base[-1] > page.duration:
                raise NotSplit(f"scene {sid} runs past the page's clock")
        if times:
            samples += len(base)
            count[sid] = len(base)
        todo.append({"id": sid, "base": base, "overlap": fine, "probe": probe, "hold": 0 if times else HOLD})
    trace(f"{len(kept)} of {len(ids)} scenes unchanged, {len(todo)} to measure, read in {time.time() - t0:.2f} s")
    problems, lanes = {"errors": [], "failed_requests": [], "runtime": []}, 0
    if todo:
        copy, stopped = copier(full), None
        try:
            results, problems, lanes = measure(page, copy, todo, trace)
        except Unmeasured as error:
            stopped, results = error, getattr(error, "results", {})
            todo = [job for job in todo if job["id"] in results]
        finally:
            if keep:
                print(f"working copy kept: {copy}", file=sys.stderr)
            else:
                for _ in range(5):                   # the browser can hold the folder for a moment after it exits
                    shutil.rmtree(copy, ignore_errors=True)
                    if not Path(copy).exists():
                        break
                    time.sleep(1)
        # Only what was still true at the end may be used again.
        again = Files(full, seen)
        again.read(files.known)
        same = not times and Page(full).text == page.text
        theirs = {n for job in todo for n in named[job["id"]]}       # what the scenes that shared a page name themselves
        for job in todo:
            sid = job["id"]
            start = page.hosts[sid][0]
            found = local(results[sid], start)
            known = set(named[sid]) | set(page.names)
            mine = known if any(LOADS.search(x) for x in SCRIPTS.findall(html[sid])) else known | theirs
            asked = [n for n in results[sid]["asked"] if n not in mine]
            kept[sid] = {**found, "asked": [[home_names(n), files(n)] for n in asked]}
            fresh = same and results[sid]["clean"] and (full / f"compositions/{sid}.html").read_bytes() == raw[sid]
            if fresh and all(again(n) == files(n) for n in [*known, *asked]) and "://" not in " ".join(asked):
                seen.put(*keys[sid], kept[sid])
        if stopped:
            seen.close()
            raise stopped
    seen.close()
    rep, aud = {"layout": {"findings": []}, "runtime": {"findings": problems["runtime"]}}, {"findings": [], "errors": problems["errors"], "failed_requests": sorted(set(problems["failed_requests"]))}
    for sid in ids:
        start, r = page.hosts[sid][0], kept[sid]
        for f in r["layout"]:
            rep["layout"]["findings"].append({**f, "time": round(f["time"] + start, 4), "times": [round(t + start, 4) for t in f["times"]]})
        for f in r["audit"]:
            aud["findings"].append({**f, "time": round(f["time"] + start, 4)})
    rep["layout"]["findings"] = across(rep["layout"]["findings"], stage)
    did = {"per_scene": count, "scenes": len(ids), "measured": len(todo), "reused": len(ids) - len(todo), "browsers": lanes, "samples": samples, "seconds": round(time.time() - t0, 2)}
    trace({k: v for k, v in did.items() if k != "per_scene"})
    return rep, aud, did
