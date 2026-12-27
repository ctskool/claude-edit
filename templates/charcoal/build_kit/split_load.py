#!/usr/bin/env python3
"""How even is a split between writers? Expected minutes to each first hand-in, before anybody starts. Changes nothing.

  python -B templates/charcoal/build_kit/split_load.py work/<id>                                      a split for eight from full/tools/segments.json
  python -B templates/charcoal/build_kit/split_load.py work/<id> A=00-hook B=01-tour@0:55.8,02-map@1:33   the line for writers.py, with each section's start
  --writers 7            another number (default: as many as the split names, else 8)
  --together 3:35-4:21   one writer keeps this whole, such as the read for his own product. Repeat it for every stretch.

After the first build the starts are read from the sections and can be left out. A writer
more than a quarter above the mean is named, with seams on section or segment starts that even it out. What he compares belongs
to one writer: groups are read from the segment names ("Game A", "Game B") and from --together. Every seam through one is
shown, and a second split without such seams, so both prices are on the table. It warns, the lead decides.

The estimate: 19 minutes, 0.015 for each word he says there, 7.5 for each of facts.json's "reveals". Read from 36 first
hand-ins of one video. On a run or a stretch left out of the fit it was 3.5 to 4 minutes off on average, 11 at worst
(guessing all alike: 5.4 and 14), once the run's own mean is known, and that went from 21 to 33 minutes. So it finds the
heavy chapter, not the minute. It does not know the material still to be made: count that yourself.
"""
import argparse
import json
from pathlib import Path
import re
import sys

KIT = Path(__file__).resolve().parent
sys.path[:0] = [str(KIT), str(KIT.parents[2] / "tools")]
import writers

START, WORD, REVEAL = 19.0, .015, 7.5
OVER = 1.25
SPARE = 2.0           # minutes the slowest writer may lose for seams that cut less
MEMBER = re.compile(r"(\w{3,}) ([A-Z]|\d+|one|two|three|four|five|six|seven|eight)$", re.I)
SENTENCE = re.compile(r"^\[\s*([\d.]+)\]\s*(?:\|\|\s*)?(.*)$", re.M)


def clock(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def seconds(text):
    m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", text.strip())
    if not m:
        raise ValueError(f"expected a time such as 1:33 or 93, got {text!r}")
    return int(m[1] or 0) * 60 + float(m[2])


def read(path, fallback=None):
    return json.loads(path.read_text(encoding="utf8")) if path.is_file() else fallback


def planned(home, specs):
    """{writer: [(start, stem)]} in the order of the video."""
    known = {}
    for path in [*home.glob("full-*/tools/selection.json"), home / "full/tools/sections.json"]:
        known.update({s["file"]: s["start"] for s in (read(path, {}) or {}).get("sections", [])})
    given = {}
    for stem, t in re.findall(r"([\w-]+)@([\d:.]+)", " ".join(specs)):
        given[stem] = seconds(t)
    out = {}
    for key, stems in writers.split([re.sub(r"@[\d:.]+", "", s) for s in specs]).items():
        for stem in stems:
            if stem not in given and stem not in known and int(stem.partition("-")[0]):
                raise ValueError(f"when does {stem} start? Write {stem}@m:ss")
        out[key] = [(given.get(stem, known.get(stem, 0.0)), stem) for stem in stems]
    rows = [t for parts in out.values() for t, _ in parts]
    if rows != sorted(set(rows)):
        raise ValueError("give the writers and their sections in the order of the video, each with its own start")
    return out


class Video:
    def __init__(self, home, together=()):
        words = read(home / "raw/cut_words.json") or read(home / "full/assets/words.json")
        if not words:
            raise ValueError("no words of the cut yet (raw/cut_words.json)")
        self.said, self.end = [w[1] for w in words], words[-1][2]
        self.segments = [(float(t), name) for t, name in read(home / "full/tools/segments.json", [])]
        self.named = bool(self.segments)
        if not self.named:
            text = home / "raw/edit.txt"
            self.segments = [(float(t), s[:40]) for t, s in SENTENCE.findall(text.read_text(encoding="utf8"))] if text.is_file() else []
        from final_set import reveals_of
        self.reveals, self.lost = reveals_of(home, words, self.end + 1)
        self.groups = []                                      # [name, start, end, starts of its members]
        members = {}
        for t, name in self.segments if self.named else []:
            m = MEMBER.match(name)
            if m:
                members.setdefault(m[1].lower(), []).append((t, name))
        for rows in members.values():
            if len(rows) > 1:                                 # the last one lasts as long as a segment still names it
                last, label = rows[-1][0], rows[-1][1].split()[-1]
                stop = min((r[0][0] for r in members.values() if r[0][0] > last), default=self.end)
                after = [k for k, (t, n) in enumerate(self.segments) if last <= t < stop and re.search(rf"\b{label}\b", n)][-1] + 1
                end = self.segments[after][0] if after < len(self.segments) else self.end
                self.groups.append((", ".join(n for _, n in rows), rows[0][0], end, [t for t, _ in rows]))
        for a, b in together:
            self.groups.append((f"{clock(a)} to {clock(b)}, kept together by you", a, b, []))

    def load(self, a, b):
        """(minutes, words, reveals) of the stretch from a to b. A word on the seam belongs to what it opens."""
        words = sum(a - .3 <= t < b - .3 for t in self.said)
        reveals = sum(a - .3 <= t < b - .3 for t, _ in self.reveals)
        return START + WORD * words + REVEAL * reveals, words, reveals

    def cut(self, seam):
        """[(name, at a member's start)] of the groups this seam goes through. A segment and a section on one join lie up to 2 s apart."""
        return [(name, any(abs(seam - t) < 2 for t in starts)) for name, a, b, starts in self.groups if a + 2 < seam < b - 2]

    def spread(self, n, sections=(), whole=False):
        """The most even split into n: its starts, or None. The opening's writer gets the shortest stretch."""
        seams = sorted({round(t, 3) for t in [*(t for t, _ in self.segments if all(abs(t - s) >= 2 for s in sections)), *sections] if t > .5})
        edges = [0.0, *(t for t in seams if not (whole and self.cut(t))), self.end + 1]
        size = len(edges)
        if size <= n:
            return None
        price = {(i, j): self.load(edges[i], edges[j]) for i in range(size) for j in range(i + 1, size)}
        cost = {}
        for i, t in enumerate(edges[1:-1], 1):
            cost[i] = (sum(1 if member else 2 for _, member in self.cut(t)), int(bool(sections) and t not in {round(s, 3) for s in sections}))

        def best(first, cap):
            """Without a cap the lowest maximum, with one the fewest cut groups under it."""
            rows = {first: (0,) * 3 if cap else 0.0}
            back = []
            for left in range(n - 1, 0, -1):
                new, came = {}, {}
                for i, so in rows.items():
                    for j in ([size - 1] if left == 1 else range(i + 1, size - left + 1)):
                        minutes, words, _ = price[i, j]
                        if words < price[0, first][1] or (cap and minutes > cap):
                            continue
                        extra = cost.get(j, (0, 0))
                        now = (so[0] + extra[0], so[1] + extra[1], so[2] + minutes ** 2) if cap else max(so, minutes)
                        if j not in new or now < new[j]:
                            new[j], came[j] = now, i
                rows = new
                back.append(came)
            if size - 1 not in rows:
                return None
            path, j = [], size - 1
            for came in reversed(back):
                path.append(j)
                j = came[j]
            return rows[size - 1], [0, first, *reversed(path)][:-1]

        if n < 2:
            return [0.0]
        found = [(max(r[0], price[0, k][0]), k) for k in range(1, size - n + 1) if (r := best(k, None))]
        if not found:
            return None
        cap = min(found)[0] + SPARE
        options = []
        for _, k in found:
            r = best(k, cap) if price[0, k][0] <= cap else None
            if r:
                extra = cost[k]
                options.append(((r[0][0] + extra[0], r[0][1] + extra[1], r[0][2] + price[0, k][0] ** 2), r[1]))
        return [edges[i] for i in min(options)[1]]


def table(video, starts, names=None):
    """Prints the split, returns the minutes per writer."""
    ends = [*starts[1:], video.end + 1]
    loads = [video.load(a, b) for a, b in zip(starts, ends)]
    mean = sum(m for m, *_ in loads) / len(loads)
    title = lambda t: min(video.segments, key=lambda s: abs(s[0] - t))[1]
    for k, (a, b, (minutes, words, reveals)) in enumerate(zip(starts, ends, loads)):
        key, what = names[k] if names else ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[k % 26], f'from "{title(a)}"')
        print(f"  {key}  {clock(a):>5} to {clock(min(b, video.end)):>5}  {words:5} words{f', {reveals} reveal' + 's' * (reveals > 1) if reveals else '':11}  "
              f"{minutes:3.0f} min{'  HEAVY' if minutes > OVER * mean else ''}  {what}")
    print(f"  mean {mean:.0f}, last first hand-in {max(m for m, *_ in loads):.0f} min")
    for k, seam in enumerate(starts[1:]):
        for name, member in video.cut(seam):
            left, right = (names[k][0], names[k + 1][0]) if names else ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[k % 26], "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[(k + 1) % 26])
            print(f"  COMPARED: the seam {left}|{right} at {clock(seam)} goes through {name}{'' if member else ', inside one of them'}")
    return [m for m, *_ in loads], mean


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("home", type=Path)
    ap.add_argument("split", nargs="*")
    ap.add_argument("--writers", type=int)
    ap.add_argument("--together", action="append", default=[], metavar="FROM-TO")
    args = ap.parse_args(argv)
    try:
        pairs = []
        for text in args.together:
            a, _, b = text.partition("-")
            pairs.append((seconds(a), seconds(b)))
            if pairs[-1][0] >= pairs[-1][1]:
                raise ValueError(f"--together wants FROM-TO, got {text!r}")
        video = Video(args.home.resolve(), pairs)
        plan = planned(args.home.resolve(), args.split) if args.split else {}
        n = args.writers or len(plan) or 8
        if n < 1:
            raise ValueError("at least one writer")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Cannot read the split. {error}", file=sys.stderr)
        return 2
    print("Expected minutes to each first hand-in, to compare the writers: 4 off on average, 11 at worst, and a busy PC adds to all")
    if not video.reveals:
        print("  facts.json names no \"reveals\". If he gives something away, write it there first: it counts for 7.5 minutes")
    for row in video.lost:
        print(f"  a reveal was not counted: {row}")
    heavy, now = not plan, None
    if plan:
        names = [(key, ",".join(stem for _, stem in rows)) for key, rows in plan.items()]
        now, mean = table(video, [rows[0][0] for rows in plan.values()], names)
        heavy = max(now) > OVER * mean
        print(f"UNEVEN: the slowest writer is {max(now) / mean - 1:.0%} above the mean." if heavy else "Even enough: nobody is more than a quarter above the mean.")
    if heavy or args.writers:
        sections = [t for rows in plan.values() for t, _ in rows]
        even, whole = video.spread(n, sections), video.spread(n, sections, whole=True) if video.groups else None
        if not even:
            print(f"No split into {n}: too few segment starts.")
            return 0
        print(f"\nMost even for {n}, seams on {'segment' if video.named else 'sentence'} starts:")
        table(video, even)
        if whole and whole != even:
            print("\nThe same with everything he compares left with one writer:")
            table(video, whole)
        elif video.groups and not whole:
            print(f"\nWith everything he compares left with one writer there is no split into {n}.")
        print("\nYours to decide: what he compares is better with one writer, and names do not show all of it. Material still to be made is not in these minutes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
