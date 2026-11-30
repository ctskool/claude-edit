"""What Chase clicks in the player, written down so the session hears it at once [Chase, 2026-11-30: "If I hit approve, should there be
some sort of response from Claude right away that it's good to go? ... I end up hitting both of them each and every time"].

A page cannot wake a Claude session. So every click that moves a short forward (and every final that lands or stops) is one line in
work/<id>/beat/approvals/events.jsonl, and Claude keeps `wait` running in the background while he is in the player: the line ends
the wait, the session is woken by its exit, and Claude answers in chat right away and does the next step. He never repeats a click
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
  longform_ok     a long-form video approved in the player: Claude starts render_slices.py --rev final --res 4k.
  final_done      the final is delivered (file). Send him the phone copy.
  final_error     the final stopped (why).
"""
import argparse, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "beat_render"), str(HERE.parent)]
import store  # noqa: E402

NEXT = {
    "picture_ok": "He approved the picture (no sound yet). Tell him so now, add SOUNDS to short.py, run `short.py player`, then hand off "
                  "for the sound listen. His next click is the final; do not ask in chat whether the sound is good.",
    "approved": "He approved. If the final started, tell him now and wait with --final. If it waits for sound (a kit short), write "
                "sound.json (section 9) and hand off: his 'Sound is good' click starts the final.",
    "sound_ok": "He clicked 'Sound is good': the final started. Tell him now and wait with --final.",
    "no_sound": "He approved the look short without sound cues: the final started. Tell him now and wait with --final.",
    "longform_ok": "He approved the long-form video in the player. Tell him now, then start the final "
                   "(render_slices.py work/<id> --rev final --res 4k) and check it as CARD.md says.",
    "final_done": "The final is delivered. Check it and send him the phone copy.",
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
        with open(path_of(root), "a", encoding="utf8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return row


def read(root):
    p = path_of(root)
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def wait(root, final=False, poll=1.0, timeout=8 * 3600, start=None):
    """The first event written after this call (by line count), or, with final, the first final_done / final_error. None on timeout."""
    seen = len(read(root)) if start is None else start
    end = time.time() + timeout
    while time.time() < end:
        rows = read(root)
        for row in rows[seen:]:
            if not final or row["event"] in FINAL:
                return row
        seen = len(rows)
        time.sleep(poll)
    return None


def say(row):
    extra = ", ".join(f"{k}: {v}" for k, v in row.items() if k not in ("t", "event", "picture"))
    return f"{row['t']} {row['event']} (picture {row['picture']}){' · ' + extra if extra else ''}\nNEXT: {NEXT.get(row['event'], '')}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["wait", "last"])
    ap.add_argument("project")
    ap.add_argument("--final", action="store_true", help="wait for the final to be done or stopped")
    ap.add_argument("--timeout", type=float, default=8 * 3600)
    a = ap.parse_args(argv)
    import review
    root = review.root_of(Path(a.project).resolve())
    if a.command == "last":
        rows = read(root)
        print(say(rows[-1]) if rows else "no clicks yet")
        return 0
    row = wait(root, final=a.final, timeout=a.timeout)
    if row is None:
        print("no click before the timeout: still waiting on him")
        return 1
    print(say(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
