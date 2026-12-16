"""Optional Short authoring API. Compiles in memory, against the project's own clock and plan."""

import json
import math
import subprocess
from pathlib import Path


def word(phrase, offset=0, **where):
    return dict(word=phrase, offset=offset, **where)


class Registration:
    """Map measured source pixels to the exact CSS cover or contain placement."""

    def __init__(self, source, viewport, fit, align=(0.5, 0.5)):
        w, h = source
        x, y, width, height = viewport
        if (
            not all(map(math.isfinite, (*source, *viewport, *align)))
            or min(w, h, width, height) <= 0
            or len(align) != 2
            or not all(0 <= t <= 1 for t in align)
            or fit not in ("cover", "contain")
        ):
            raise ValueError("invalid plate geometry")
        self.scale = (max if fit == "cover" else min)(width / w, height / h)
        self.left = x + (width - w * self.scale) * align[0]
        self.top = y + (height - h * self.scale) * align[1]
        self.image = self.box((0, 0, w, h))

    def point(self, xy):
        a, b = xy
        return [round(self.left + a * self.scale, 7), round(self.top + b * self.scale, 7)]

    def box(self, rect):
        a, b, c, d = rect
        return [*self.point((a, b)), round(c * self.scale, 7), round(d * self.scale, 7)]


class Layer(dict):
    """An arbitrary DOM island. Times are local frames, word() cues, or plan event references."""

    def __init__(self, key, box=None, **options):
        super().__init__(key=key, box=box, ops=[], **options)

    def _add(self, at, **op):
        self["ops"].append(dict(at=at, **op))
        return self

    def set(self, at, **values):
        return self._add(at, values=values)

    def move(self, at, frames, start, end, ease):
        return self._add(at, **{"frames": frames, "from": start, "to": end, "ease": ease})

    def _sample(self, at, frames, fn, key):
        if type(frames) is not int or frames <= 0 or not callable(fn):
            raise ValueError("expected a motion function and a positive duration in frames")
        return self._add(at, frames=frames, **{key: [fn(i / frames) for i in range(frames + 1)]})

    def track(self, at, frames, sample):
        """Sample a deterministic function of progress into consecutive, seekable property changes."""
        return self._sample(at, frames, sample, "states")

    def follow(self, at, frames, path):
        if callable(path):
            return self._sample(at, frames, path, "samples")
        return self._add(at, frames=frames, path=path)

    def watch(self, at, hold, **options):
        return self._add(at, hold=hold, **options)

    def bind(self, event, expect, hold, lead=0, **options):
        return self.watch(
            {"event": event, "offset": -lead}, hold, event=event, expect=expect, lead=lead, **options
        )

    def copy(self, at, hold=30, **options):
        return self.watch(at, hold, copy=self["label"], **options)


def compile_layers(scenes, words):
    data = json.dumps({"scenes": scenes, "words": words}, allow_nan=False).encode()
    proc = subprocess.run(
        ["node", str(Path(__file__).with_name("compile.mjs"))],
        input=data,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if proc.returncode:
        raise ValueError(proc.stderr.decode("utf8", errors="replace").strip())
    return json.loads(proc.stdout)


def overlay(engine, name, words, start, end, *layers, raw=""):
    """Return a fragment for Sky's SCENES/STAGE + JS or a Blueprint region + BP_KEYED."""
    if engine not in ("sky", "blueprint"):
        raise ValueError("expected sky or blueprint")
    (result,) = compile_layers(
        [{"engine": engine, "id": name, "layers": layers, "start": start, "end": end, "raw": raw}], words
    )
    return result["html"], result["js"]


class Board:
    def __init__(self, plan):
        self.beats = {b["id"]: b for b in plan["beats"]}
        self.scenes = []
        self.exceptions = {}

    def intentional_join(self, frame, reason):
        if type(frame) is not int or not isinstance(reason, str) or not reason.strip():
            raise ValueError("identify the camera frame and explain the exception")
        self.exceptions[frame] = reason

    def scene(self, beat, *layers, name=None, style="", raw=""):
        if beat not in self.beats or self.beats[beat]["layout"] == "full-face":
            raise ValueError(f"{beat}: expected a planned graphic or split beat")
        b = self.beats[beat]
        self.scenes.append(
            {
                "id": name or "sc-" + beat,
                "start": b["start"],
                "end": b["end"],
                "beat": beat,
                "full": b["layout"] == "full-graphic",
                "style": style,
                "raw": raw,
                "layers": layers,
                "events": [b["anchor"], *b["sub_anchors"], *b["actions"]],
            }
        )


def assemble(draw, plan, words, owners, own, timeline, home):
    """Return source fragments. Never edit a plan, manual block, or generated project file."""
    board = Board(plan)
    draw(board)
    from .joins import check

    check(home, plan, {s["beat"] for s in board.scenes}, board.exceptions)
    slot = "// @BLOCKS"
    if timeline.count(slot) != 1:
        raise ValueError("keep one // @BLOCKS insertion point for authored scenes")
    ids = {row[0] for row in owners.WINDOWS}
    windows, binds, copies, html, blocks = [], {}, [], [], []
    for scene in compile_layers(board.scenes, words):
        name, window = scene["id"], scene["window"]
        if window[0] in ids or set(scene["binds"]) & (owners.EVENT_BINDS.keys() | binds.keys()):
            raise ValueError(f"{name}: duplicate owner or event, keep only one source")
        ids.add(window[0])
        windows.append(window)
        binds.update(scene["binds"])
        copies.extend(scene["copies"])
        html.append(own(name, scene["html"]))
        blocks.extend([f'own("scene.{name}");', scene["js"]])
    owners.WINDOWS = sorted([*owners.WINDOWS, *windows], key=lambda row: row[1])
    owners.EVENT_BINDS.update(binds)
    owners.COPY_BINDS.extend(copies)
    return "\n".join(html), timeline.replace(slot, "\n".join(blocks))
