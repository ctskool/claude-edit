"""Restrict invalidation to referenced stills and video only on provably simple Charcoal pages.

Arbitrary HTML, dynamic assets and custom timelines remain supported. They keep the
whole artwork fingerprint. This never narrows the review or approval fingerprint.
"""
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from edit_evidence import digest, object_at, sha

KIT = Path(__file__).resolve().parents[1] / "templates/charcoal/build_kit"
# The kit files before 2026-12-23. Projects made with them keep their slices.
SHIPPED = {"build.mjs": "20311be24cde6adf3bb88c82364cb969d252d0902d8dcfdb84195576e719f030",
           "kit.mjs": "fc46748017c569feeed24508e690f2dbba782e2a53cc79e43729e18ead2cab54"}
# The runtime shipped with the pinned HyperFrames version.
GSAP = "92bb9a96476f983d212a2bc4f54c889039c1696dd4461d40a736860938570fbb"
LOCAL = re.compile(r"full/assets/(?:stills|media)/.+\.(?:png|jpe?g|webp|avif|mp4|webm|mov)", re.I)
URL = re.compile(r"""url\(\s*(?:"([^"]+)"|'([^']+)'|([^)\s]+))\s*\)""", re.I)
TAGS = set("template style div span b i em strong br p h1 h2 h3 h4 section mark img video source "
           "label small svg path line rect circle g script".split())
ATTRS = set("id class alt style muted playsinline width height role aria-hidden src poster "
            "data-composition-id data-width data-height data-start data-duration data-media-start "
            "data-track-index data-layout-ignore data-layout-allow-overflow data-vd data-vf data-vs "
            "viewbox d fill stroke stroke-width stroke-dasharray xmlns x y x1 y1 x2 y2 cx cy r".split())
# A small grammar for literal GSAP motion only. No expressions, callbacks, computed
# properties, DOM operations, resource-bearing attributes or CSS substitutions.
NUMBER = r"-?(?:\d+(?:\.\d+)?|\.\d+)"
PROPERTY = (r"opacity|x|y|xPercent|yPercent|scale[XY]?|rotation|duration|delay|ease|stagger|"
            r"immediateRender|filter|clipPath|transformOrigin|color|backgroundColor|backgroundSize")
FIELD = rf'(?:"(?:{PROPERTY})"|(?:{PROPERTY}))\s*:\s*(?:{NUMBER}|true|false|"[a-zA-Z0-9 .,%#()_-]+")'
OBJECT = rf"\{{\s*{FIELD}(?:\s*,\s*{FIELD})*\s*\}}"
MOTION = re.compile(rf'tl\.(?:fromTo|to|set)\("[#.\w :>+~-]+",\s*(?:{OBJECT},\s*){{1,2}}{NUMBER}\);')


class Page(HTMLParser):
    def __init__(self, scene, clip_paths):
        super().__init__()
        self.scene, self.clip_paths = scene, clip_paths
        self.refs = set()
        self.context = None
        self.scripts = 0

    def asset(self, text):
        link = urlsplit(text.strip())
        path = unquote(link.path).removeprefix("./")
        if (link.scheme or link.netloc or not path.startswith("assets/") or "\\" in path
                or any(part in ("", ".", "..") for part in path.split("/"))):
            raise ValueError("unrecognized asset path")
        if path not in self.clip_paths:
            self.refs.add("full/" + path)

    def css(self, value):
        # CSS escapes, custom properties and indirect image functions are deliberately out of scope.
        if re.search(r"\\|/\*|@import|(?:var|image|image-set|paint|cross-fade|attr)\s*\(", value, re.I):
            raise ValueError("indirect style")
        for match in URL.finditer(value):
            self.asset(next(v for v in match.groups() if v))
        if re.search(r"url\s*\(", URL.sub("", value), re.I):
            raise ValueError("unrecognized style URL")

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS or (tag in ("script", "style") and attrs):
            raise ValueError("custom element")
        if tag in ("script", "style"):
            self.context = tag
        for key, value in attrs:
            if key not in ATTRS:
                raise ValueError("custom attribute")
            if key in ("src", "poster"):
                self.asset(value or "")
            elif key in ("style", "fill", "stroke"):
                self.css(value or "")

    def handle_endtag(self, tag):
        if tag == self.context:
            self.context = None

    def handle_data(self, data):
        if self.context == "style":
            self.css(data)
        if self.context == "script":
            self.scripts += 1
            lines = [line.strip() for line in data.splitlines() if line.strip()]
            if (len(lines) < 3 or lines[0] != "const tl = gsap.timeline({ paused: true });"
                    or lines[-2:] != ["window.__timelines = window.__timelines || {};",
                                      f'window.__timelines["{self.scene}"] = tl;']
                    or any(not MOTION.fullmatch(line) or re.search(r"(url|var|image)\s*\(", line, re.I)
                           for line in lines[1:-2])):
                raise ValueError("custom timeline")


def artwork(hashes):
    return {p: h for p, h in hashes.items() if p.startswith("full/assets/")
            and p not in ("full/assets/face.mp4", "full/assets/voice.m4a", "full/assets/words.json")}


def pilot_artwork(home):
    """A full review can replace the player marker. Old pilot receipts still describe its inputs.

    These are candidate artwork lists only. Never take a cache key, path, approval or
    media identity for the current build from a past render.
    """
    for path in sorted((home / "out").glob("*-render.json")):
        try:
            if path.resolve() != path or not path.is_file():
                continue
            record = object_at(path)
            if record.get("schema") != 3 or record.get("scope") != "pilot":
                continue
            entries = record.get("media")
            if isinstance(entries, dict) and all(isinstance(v, dict) and isinstance(v.get("sha256"), str)
                                                 for v in entries.values()):
                yield artwork({k: v["sha256"] for k, v in entries.items()})
        except (OSError, ValueError):
            continue


class Artwork:
    def __init__(self, home, hashes, stage, previous=None):
        self.pages = home / "full/compositions"
        self.files = artwork(hashes)
        self.whole = digest(self.files) if self.files else None
        self.standard = (self.files.get("full/assets/vendor/gsap.min.js") == GSAP
                         and all((KIT / "tools" / name).is_file() and stage.get(name) in (sha(KIT / "tools" / name), SHIPPED[name])
                                 for name in ("build.mjs", "kit.mjs")))
        self.previous = {}
        if self.standard:
            for files in (artwork(previous or {}), *pilot_artwork(home)):
                if files and files != self.files:
                    self.previous[digest(files)] = files

    @staticmethod
    def project(files, refs):
        return {path: value for path, value in files.items() if path in refs or not LOCAL.fullmatch(path)}

    def key(self, scene, clips):
        """Return the art key and any equivalent pre-upgrade whole-folder keys."""
        if not self.standard or not re.fullmatch(r"[\w-][\w.-]*", scene):
            return self.whole, ()
        path = self.pages / (scene + ".html")
        try:
            if path.resolve() != path:
                return self.whole, ()
            html = path.read_text(encoding="utf8")
            clip_paths = {c.get("file") for c in clips}
            if any(c.get("file") != f"assets/clips/{c['id']}.mp4" for c in clips):
                return self.whole, ()
            page = Page(scene, clip_paths)
            page.feed(html)
            page.close()
            if (page.scripts != 1 or page.context or not page.refs <= self.files.keys()
                    or any(p.lower().endswith((".svg", ".css", ".js", ".html")) for p in page.refs)):
                return self.whole, ()
        except (ValueError, OSError, AssertionError):
            return self.whole, ()
        selected = self.project(self.files, page.refs)
        legacy = [self.whole]
        legacy.extend(key for key, files in self.previous.items() if self.project(files, page.refs) == selected)
        return digest(["scene-art-v1", html, selected]), legacy
