"""What Chase clicks in the player, written down so the session hears it at once [Chase, 2026-11-30: "If I hit approve, should there be
some sort of response from Claude right away that it's good to go? ... I end up hitting both of them each and every time"].

A page cannot wake a Claude session. So every click that moves a short forward (and every final that lands or stops) is one line in
work/<id>/beat/approvals/events.jsonl, and Claude keeps `wait` running in the background while he is in the player: the line ends
the wait, a running turn can collect its result. Use --since CURSOR --picture HASH from status before handoff so a fast click is never lost. He never repeats a click
in chat.

  python tools/beat_review/clicks.py wait <project>            blocks until the next click or final event, prints it, exits 0
  python tools/beat_review/clicks.py wait <project> --final    the same, but keeps waiting through clicks until a final is done or stopped
  python tools/beat_review/clicks.py last <project>            the newest event, for a resumed session

Run `wait` with the Bash tool's run_in_background right after every handoff to the player, and again after answering each event.

Events (what Claude does next is in NEXT):
  picture_ok      a hand-built look (sky, blueprint) with no cues yet: he approved the picture. Add SOUNDS, `short.py player`, hand off.
  approved        he approved; the final started (or, for a kit short, waits for sound.json: section 9).
  sound_ok        his "Sound is good" click: the final started.
  no_sound        a look short approved with no cues on purpose ("Final without sound"): the final started.
  longform_ok     a long-form player approval. Check whether it was a pilot or the full review.
  final_done      the final is delivered (file). Send him the phone copy.
  final_error     the final stopped (why).
"""
import argparse, json, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "beat_render"), str(HERE.parent)]
import store  # noqa: E402
from edit_files import exclusive
from edit_evidence import latest

NEXT = {
    "picture_ok": "He approved the silent look. Add SOUNDS to short.py, run its sound command or rebuild the player, then hand off "
                  "for the sound listen. His next click is the final; do not ask in chat whether the sound is good.",
    "approved": "He approved. If the final started, tell him now and wait with --final. If it waits for sound (a kit short), write "
                "sound.json (section 9) and hand off: his 'Sound is good' click starts the final.",
    "sound_ok": "He clicked 'Sound is good': the final started. Tell him now and wait with --final.",
    "no_sound": "He approved the look short without sound cues: the final started. Tell him now and wait with --final.",
    "longform_ok": "He approved a long-form review. Check project status --verify and scope. A pilot goes to "
                   "the rest of the build. Only the approved full picture goes to the 4K final in CARD.md.",
    "final_done": "The final finished. Verify the file and prepare the local phone copy. Ask before any external send.",
    "final_error": "The final stopped. Read why, fix it, and tell him.",
}
FINAL = ("final_done", "final_error")


def path_of(root):
    folder = Path(root) / "approvals"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "events.jsonl"


def log(root, event, picture_sha=None, **fields):
    """Append one event. Never raises: a click must not fail because its log line could not be written."""
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, "picture": (picture_sha or "")[:16], **fields}
    try:
        path = path_of(root)
        with exclusive(path.parent / ".events.lock"), open(path, "a", encoding="utf8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return row


def read(root):
    p = Path(root) / "approvals/events.jsonl"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf8").splitlines():
        try:
            row = json.loads(line)
            if isinstance(row, dict) and "event" in row:
                out.append(row)
        except ValueError:
            continue
    return out


def wait(root, final=False, poll=1.0, timeout=8 * 3600, start=None, picture=None):
    """The first event written after this call (by line count), or, with final, the first final_done / final_error. None on timeout."""
    seen = len(read(root)) if start is None else start
    if seen < 0:
        raise ValueError("negative event cursor")
    end = time.monotonic() + timeout
    while True:
        # A replacement picture has its own listener. Do not keep waiting on
        # the old revision until an unrelated eight-hour timeout.
        if picture and not latest(Path(root).parent).get("file_sha256", "").startswith(picture):
            raise ValueError("the picture changed during the wait, check project status")
        rows = read(root)
        if len(rows) < seen:
            raise ValueError("event log was replaced or truncated, check project status")
        for i, row in enumerate(rows[seen:], seen + 1):
            if picture and row.get("picture") != picture[:16]:
                continue
            if not final or row["event"] in FINAL:
                return {**row, "cursor": i}
        seen = len(rows)
        left = end - time.monotonic()
        if left <= 0:
            return None
        time.sleep(min(poll, left))


def say(row):
    extra = ", ".join(f"{k}: {v}" for k, v in row.items() if k not in ("t", "event", "picture"))
    return f"{row['t']} {row['event']} (picture {row['picture']}){' Â· ' + extra if extra else ''}\nNEXT: {NEXT.get(row['event'], '')}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["wait", "last"])
    ap.add_argument("project")
    ap.add_argument("--final", action="store_true", help="wait for the final to be done or stopped")
    ap.add_argument("--timeout", type=float, default=8 * 3600)
    ap.add_argument("--since", type=int, help="cursor captured before sharing the link, including zero")
    ap.add_argument("--picture", help="expected picture hash or its first 16 hex digits")
    a = ap.parse_args(argv)
    project = Path(a.project).resolve()
    if project.parent.name != "v2" or not project.is_dir():
        ap.error("expected an existing work/<id>/v2/<style> project")
    root = project.parents[1] / "beat"
    if a.picture and not re.fullmatch(r"[a-f0-9]{16}(?:[a-f0-9]{48})?", a.picture):
        ap.error("expected a picture ID from project status")
    if a.picture and not latest(root.parent).get("file_sha256", "").startswith(a.picture):
        ap.error("the expected picture changed, check project status")
    if a.command == "last":
        rows = [r for r in read(root) if not a.picture or r.get("picture") == a.picture[:16]]
        print(say(rows[-1]) if rows else "no clicks yet")
        return 0
    try:
        row = wait(root, final=a.final, timeout=a.timeout, start=a.since, picture=a.picture)
    except ValueError as e:
        ap.error(str(e))
    if a.picture and not latest(root.parent).get("file_sha256", "").startswith(a.picture):
        ap.error("the picture changed during the wait, check project status")
    if row is None:
        print("no click before the timeout: still waiting on him")
        return 1
    print(say(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
