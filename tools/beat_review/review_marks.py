"""Read-only timeline highlights for the exact movie in the V2 review player.

python -B tools/beat_review/review_marks.py work/<id>/v2/editorial --mark 90 120 "New close-up"
Ranges use zero-based frames with an exclusive end. Writing a sheet replaces that
picture's previous highlights. It never creates feedback, rounds or approvals.
"""
import argparse
import json
import math
import re
from pathlib import Path

MAX_BYTES = 256 * 1024
MAX_MARKS = 200


def path_for(root, digest):
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Expected the full SHA-256 of the review picture.")
    path = Path(root) / f"review-marks-{digest}.json"
    if path.resolve() != path.absolute():
        raise ValueError("Expected a local review store without links.")
    return path


def sheet_for(digest, frames, fps, marks, focus=None):
    if (type(frames) is not int or frames < 1 or type(fps) not in (int, float)
            or not math.isfinite(fps) or fps <= 0):
        raise ValueError("The timeline needs a frame count and a positive frame rate.")
    if not isinstance(marks, list) or len(marks) > MAX_MARKS:
        raise ValueError(f"Expected a list of at most {MAX_MARKS} ranges.")
    rows = []
    for mark in marks:
        if not isinstance(mark, (tuple, list)) or len(mark) != 3:
            raise ValueError("Each range needs a start, end and label.")
        start, end, label = mark
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= frames:
            raise ValueError(f"Expected 0 <= start < end <= {frames} in whole frames.")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 100 or not label.isprintable():
            raise ValueError("Use a short, single-line label of 1 to 100 printable characters.")
        rows.append([start, end, label.strip()])
    rows.sort()
    if any(a[1] > b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("Highlight ranges cannot overlap.")
    if focus is not None and (type(focus) is not int or not any(a <= focus < b for a, b, _ in rows)):
        raise ValueError("The focus frame must fall inside a highlight.")
    return {"picture_sha": digest, "frames": frames, "fps": fps, "marks": rows, "focus": focus}


def read(root, picture, frames, fps):
    """Optional sidecar. A missing or damaged file must never interrupt review."""
    if not picture:
        return None
    try:
        digest = picture["file_sha256"]
        path = path_for(root, digest)
        if not path.is_file():
            return None
        with path.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None
        sheet = json.loads(data)
        if (sheet["picture_sha"] != digest or sheet["frames"] != frames or sheet["fps"] != fps
                or not sheet["marks"]):
            return None
        return sheet_for(digest, frames, fps, sheet["marks"], sheet.get("focus"))
    except (KeyError, OSError, OverflowError, RecursionError, RuntimeError, TypeError, ValueError):
        return None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path, help="work/<id>/v2/<style>")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mark", action="append", nargs=3, metavar=("START", "END", "LABEL"),
                      help="repeat for each frame range, end exclusive")
    mode.add_argument("--changed-beats", action="store_true", help="mark whole beats changed since the previous round")
    mode.add_argument("--clear", action="store_true", help="remove highlights for this picture only")
    cli.add_argument("--focus", type=int, help="add a shortcut to the change containing this frame")
    cli.add_argument("--picture", help="require the current picture to match this full SHA-256")
    args = cli.parse_args()
    import review
    from edit_files import write_json

    project = args.project.resolve()
    try:
        state = review.state(project)
        digest = (state.get("picture") or {}).get("file_sha256")
        if not digest or (args.picture and args.picture != digest):
            raise ValueError("No matching current picture. Check the player and try again.")
        root = review.root_of(project, create=False)
        path = path_for(root, digest)
        if args.changed_beats:
            marks = [[b["start_frame"], b["end_frame"], f"Revised {b['id']}"] for b in state["beats"] if b["changed"]]
            if not marks:
                raise ValueError("No changed beats found. Supply --mark for a specific revision.")
        else:
            marks = [[int(a), int(b), label] for a, b, label in args.mark or []]
        sheet = sheet_for(digest, state["frames"], state["fps"], marks, args.focus)
        if (review.picture(project) or {}).get("file_sha256") != digest:
            raise ValueError("The picture changed. Check the new cut before adding highlights.")
        write_json(path, sheet)
        print(f"{len(marks)} highlights on {digest[:12]} ({path})")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
