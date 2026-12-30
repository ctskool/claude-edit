"""Prism for Claude Edit V3. Keep this file with this particular recording."""
from pathlib import Path
import sys

OUT = Path(__file__).resolve().parent
HOME = OUT.parents[1]
ROOT = HOME.parents[1]
sys.path.insert(0, str(ROOT/"templates/ivory/build_kit/looks/prism"))
import prism

NAME = HOME.name
END = round(prism.read(HOME/"metadata.json")["duration"] * 30) / 30
WORDS = HOME/"words.json"
VOICE = HOME/"assets/voice.m4a"
FACE = HOME/"assets/face_half.mp4"
# A previous production may already have saved the exact 1080 by 800 plate.
# camera.ensure still compares its common field to every source face frame.
if (HOME/"assets/prism-wide.mp4").is_file():
    WIDE = HOME/"assets/prism-wide.mp4"
    if WIDE.with_suffix(".json").is_file():
        region = prism.read(WIDE.with_suffix(".json")).get("crop")
        WIDE_CHECK = prism.camera_region(region)
SOUND_V3 = True
SOUNDS = []

# Keep the caption clock, screen handoffs and review beats in one editable document.
plan = prism.read(OUT/"edit.json")
prism.validate_recipe(plan, prism.read(WORDS), END)
CAPTION_OFFSETS = prism.caption_offsets(plan)
CAPTION_MODE = plan.get("captionMode", "phrase")
HANDLES = plan.get("handles", True)
STOPS = plan.get("stops")
ACCENTS = plan.get("accents", [])
BREAKS = plan.get("breaks", [])
FULL = plan.get("full", [])
IMAGES = plan.get("images", {})
CLIPS = plan.get("clips", {})
CONTENT = plan["scenes"]
BEATS = [s["frame"] / 30 for s in CONTENT]
SOURCES = ["scenes.js"]

if __name__ == "__main__":
    prism.main(sys.modules[__name__], sys.argv[1:])
