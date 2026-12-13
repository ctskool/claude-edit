"""Mechanical checks for new Shorts. Preserve the author's beat choices and the transcript's IDs."""
import json
import math
from pathlib import Path

import editor_config
from edit_evidence import object_at, read


def word_problems(plan, words):
    """The kit addresses words by array position. A retained take may have gaps in its source IDs."""
    if not isinstance(words, list) or any(not isinstance(row, dict) for row in words):
        return ["words.json must contain an array of word records"]
    positions = {}
    for offset, word in enumerate(words):
        source = word.get("i")
        if type(source) is int:
            positions[source] = None if source in positions else offset
    errors = []

    def check(indices, label, text=None):
        if not isinstance(indices, list) or not indices or any(type(n) is not int for n in indices):
            errors.append(f"{label} needs integer offsets into words.json")
            return
        valid = all(0 <= n < len(words) for n in indices)
        mapped = [positions.get(n) for n in indices]
        hint = ""
        if None not in mapped and indices != mapped:
            hint = f" These source IDs correspond to array offsets {mapped}."
            if valid and isinstance(text, str) and text:
                def line(rows):
                    return " ".join(str(words[i].get("text", "")) for i in rows).casefold()
                if line(mapped) == text.casefold() != line(indices):
                    errors.append(f"{label} matches the wrong words at {indices}.{hint}")
                    return
        if not valid:
            errors.append(f"{label} needs array offsets from 0 to {len(words)-1}, got {indices}.{hint}")

    def reference(event, label, key):
        if not isinstance(event, dict) or event.get("word_i") is None:
            return
        index = event["word_i"]
        check([index], label)
        source = event.get(key)
        if type(index) is not int or not 0 <= index < len(words):
            return
        actual = words[index].get("i")
        if source is not None:
            if type(source) is not int:
                errors.append(f"{label} needs an integer {key} when supplied")
            elif type(actual) is int and source != actual:
                expected = positions.get(source)
                if expected is None:
                    errors.append(f"{label} is {index} (source {actual}), but {key} {source} has no unique retained word")
                else:
                    errors.append(f"{label} is {index}, but {key} {source} belongs to array offset {expected}")
            return
        # Without an explicit source ID, flag this only when the transcript,
        # quoted CTA and exact start all identify a different, retained word.
        if key != "source_id" or not isinstance(event.get("quote"), str):
            return
        offset, start = positions.get(index), plan.get("cta_start")
        if offset is None or offset == index or type(start) not in (int, float):
            return
        first = event["quote"].strip().casefold().split()[:1]

        def text(i):
            return str(words[i].get("text", "")).strip().casefold().split()[:1]

        if (first and first == text(offset) and first != text(index)
                and words[offset].get("start") == start != words[index].get("start")):
            errors.append(f"{label} is {index}, but the quote and start match source ID {index} at array offset {offset}")

    captions = plan.get("captions")
    if not isinstance(captions, dict) or not isinstance(captions.get("chunks"), list):
        errors.append("captions.chunks must be an array")
    else:
        for index, chunk in enumerate(captions["chunks"]):
            if not isinstance(chunk, dict):
                errors.append(f"captions.chunks[{index}] must be a caption")
                continue
            check(chunk.get("words"), f"captions.chunks[{index}].words", chunk.get("text"))
    reference(plan.get("cta_start_source"), "cta_start_source.word_i", "source_id")
    for beat in plan.get("beats", []):
        if not isinstance(beat, dict):
            continue
        if any(not isinstance(beat.get(k, []), list) for k in ("sub_anchors", "actions")):
            errors.append(f"{beat.get('id', 'beat')} needs arrays of sub_anchors and actions")
            continue
        for event in [beat.get("anchor"), *beat.get("sub_anchors", []), *beat.get("actions", [])]:
            if isinstance(event, dict):
                reference(event, f"{event.get('event_id', 'event')}.word_i", "source_word_id")
    return errors


def initial_plan(home):
    """One eligibility check for setup and read-only resume hints."""
    home = Path(home).absolute()
    project = home / "v2/editorial"
    source = project / "plan.json"
    target = home / "beats.json"
    if (home.resolve() != home or source.resolve() != source or target.resolve() != target
            or editor_config.frozen_id(home.name) or (home / "bundle.json").exists()):
        raise ValueError("use the local, unfrozen working project")
    if target.exists() or any((home / p).exists() for p in ("beat/current.json", "beat/last_attempt.json", "beat/approvals")):
        raise ValueError("a beat contract or review already exists. Preserve it and run setup without --from-plan")
    if not source.is_file() or any(p != source for p in project.iterdir()):
        raise ValueError("--from-plan expects only v2/editorial/plan.json before the first setup")
    state = object_at(home / "run.json")
    cfg = state.get("editor")
    if (state.get("id") != home.name or not isinstance(cfg, dict) or cfg.get("version") != 3 or cfg.get("format") != "short"
            or cfg.get("style") != "editorial"):
        raise ValueError("--from-plan is for a new V3 Shorts kit in this project")
    return source, cfg


def first_beats(home, full_face, install_new):
    """Project a new kit's authored plan onto its separate beat contract exactly once."""
    source, cfg = initial_plan(home)
    target = Path(home).absolute() / "beats.json"
    plan = object_at(source)
    errors = editor_config.validate_plan(cfg, plan)
    if not isinstance(plan.get("look"), str) or editor_config.style_for(plan["look"]) != "editorial":
        errors.append("use the chosen look's own builder")
    if full_face and plan.get("allow_full_face") is not True:
        errors.append("a full portrait requires explicit permission for this edit")
    duration = plan.get("duration")
    if (type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0
            or duration != object_at(home / "metadata.json").get("duration")):
        errors.append("plan duration must match metadata.json")
    beats = plan.get("beats")
    if not isinstance(beats, list) or not beats or not all(isinstance(b, dict) and b.get("id") for b in beats):
        errors.append("plan needs beats with IDs")
    elif any(b.get("layout") == "full-face" for b in beats) and not (full_face and plan.get("allow_full_face") is True):
        errors.append("a full-face beat needs the approved option and --full-face")
    else:
        errors.extend(word_problems(plan, read(home / "words.json")))
    if errors:
        raise ValueError("\n".join(errors))
    data = {k: v for k, v in plan.items() if k not in {"captions", "composition_files"}}

    def write(complete):
        complete.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                            encoding="utf8", newline="\n")
        if initial_plan(home) != (source, cfg) or plan != object_at(source):
            raise ValueError("plan changed during setup. Read it before continuing")

    install_new(target, write, required=True)
