"""Resolve new-project settings exactly once. Never apply today's taste to yesterday's work."""
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
DEFAULTS = json.loads((HERE / "editor_defaults.json").read_text(encoding="utf-8"))
LOOKS = HERE.parent / "templates" / "ivory" / "build_kit" / "looks"
KINDS = ("short", "long")


def looks():
    return ["ivory"] + sorted(p.name for p in LOOKS.iterdir() if p.is_dir() and (p / "LOOK.md").is_file())


def style_for(look):
    return DEFAULTS["engines"].get(look, "editorial")


def frozen_id(name):
    return bool(re.search(r"-final-[a-f0-9]{12,64}$", name, re.I))


def resolve(kind, *, look=None, bottom=None, full_face=None, reference=None):
    cfg = {**DEFAULTS[kind], "version": DEFAULTS["version"], "format": kind}
    if kind == "long":
        if look or bottom or full_face:
            raise ValueError("choose a layout in the long-form storyboard, not a Shorts option")
    else:
        if look and look not in looks():
            raise ValueError("unknown look, choose " + ", ".join(looks()))
        if bottom and bottom not in ("split", "popout"):
            raise ValueError("unknown bottom layout")
        if bottom == "popout" and style_for(look or cfg["look"]) != "editorial":
            raise ValueError("the custom engine does not implement the kit's popout layout")
        if full_face is not None and not full_face.strip():
            raise ValueError("full face needs the request in Chase's words for this edit")
        cfg.update(look=look or cfg["look"], look_source="request" if look else "default",
                   bottom=bottom or cfg["bottom"], bottom_source="request" if bottom else "default",
                   allow_full_face=bool(full_face) or cfg["allow_full_face"],
                   allow_full_face_source=full_face or "template")
    cfg["style"] = style_for(cfg["look"])
    if reference:
        cfg["reference"] = reference
    return cfg


def validate_plan(editor, plan):
    """Expose drift while a first edit is still cheap. Later requested changes may override intake."""
    if editor.get("format") != "short" or editor.get("style") != "editorial":
        return []
    errors = []
    for key in ("look", "bottom", "allow_full_face"):
        # A subsequent explicit request can supersede the first direction without rewriting history.
        source = plan.get(key + "_source")
        if (key == "allow_full_face" and isinstance(source, str) and source.strip()
                and source.strip().casefold() not in {"default", "template", "true", "false", "request"}
                and source != editor.get("allow_full_face_source") and isinstance(plan.get(key), bool)):
            continue
        if (key != "allow_full_face" and key in plan and isinstance(source, str)
                and source.startswith("revision:") and source.removeprefix("revision:").strip()):
            continue
        if plan.get(key) != editor.get(key) or type(plan.get(key)) is not type(editor.get(key)):
            value = "Chase's exact words" if key == "allow_full_face" else "'revision: <request>'"
            errors.append(f"{key} is {plan.get(key)!r}, resolved intake has {editor[key]!r}. "
                          f"For an explicit change, put {value} in {key}_source.")
    return errors
