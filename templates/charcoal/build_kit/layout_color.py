"""Local batch of color tags for layout_fast.mjs. False delegates to HyperFrames.

None means a successful read with no tags. The caller keeps the original
asset order and uses the ordinary grading and HDR decision functions.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import struct
import sys

# PyAV is installed alongside faster-whisper. Keep this process optional.
import av

SPACES = {0: "gbr", 1: "bt709", 2: "", 4: "fcc", 5: "bt470bg", 6: "smpte170m", 7: "smpte240m", 8: "ycgco",
          9: "bt2020nc", 10: "bt2020c", 11: "smpte2085", 12: "chroma-derived-nc", 13: "chroma-derived-c", 14: "ictcp"}
PRIMARIES = {1: "bt709", 2: "", 4: "bt470m", 5: "bt470bg", 6: "smpte170m", 7: "smpte240m", 8: "film",
             9: "bt2020", 10: "smpte428", 11: "smpte431", 12: "smpte432", 22: "jedec-p22"}
TRANSFER = {1: "bt709", 2: "", 4: "gamma22", 5: "gamma28", 6: "smpte170m", 7: "smpte240m", 8: "linear", 9: "log",
            10: "log_sqrt", 11: "iec61966-2-4", 12: "bt1361e", 13: "iec61966-2-1", 14: "bt2020-10",
            15: "bt2020-12", 16: "smpte2084", 17: "smpte428", 18: "arib-std-b67"}


def ordinary_png(stream):
    """HyperFrames has special handling for PNG cICP chunks. Leave those files to it."""
    if stream.read(8) != b"\x89PNG\r\n\x1a\n":
        return False
    while True:
        length, tag = struct.unpack(">I4s", stream.read(8))
        if tag == b"cICP":
            return False
        if tag == b"IEND":
            return length == 0
        stream.seek(length + 4, 1)


def color(source):
    try:
        if source.startswith(("data:image/png;base64,", "data:image/webp;base64,")):
            raw = base64.b64decode(source.split(",", 1)[1], validate=True)
            if source.startswith("data:image/png") and not ordinary_png(io.BytesIO(raw)):
                return False
            handle = io.BytesIO(raw)
        else:
            path = Path(source)
            if path.suffix.lower() not in (".mp4", ".m4v", ".png", ".webp", ".jpg", ".jpeg"):
                return False
            if path.suffix.lower() == ".png":
                with path.open("rb") as stream:
                    if not ordinary_png(stream):
                        return False
            handle = str(path)
        with av.open(handle, options={"protocol_whitelist": "file"}) as video:
            if len(video.streams.video) != 1:
                return False
            codec = video.streams.video[0].codec_context
            if codec.name not in ("png", "webp", "mjpeg", "h264", "hevc"):
                return False
            tags = dict(colorSpace=SPACES[codec.colorspace], colorTransfer=TRANSFER[codec.color_trc],
                        colorPrimaries=PRIMARIES[codec.color_primaries])
            return tags if any(tags.values()) else None
    except Exception:
        return False


if __name__ == "__main__":
    entries = json.load(sys.stdin.buffer)
    with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
        json.dump(list(pool.map(color, entries)), sys.stdout)
