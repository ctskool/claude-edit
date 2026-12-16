"""Local, passive contact sheet. No external requests or HTML from the transcript."""

import hashlib
import os
import tempfile
from html import escape
from pathlib import Path

PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src file:">
<title>Recorded evidence</title>
<style>
body{margin:4vw auto;padding:0 4vw;max-width:1600px;font:17px/1.45 "Segoe UI",sans-serif;
     background:#edf3f8;color:#192a3c;font-variant-numeric:tabular-nums}
h1{font-size:clamp(1.8em,4vw,3em);letter-spacing:-.04em;line-height:1.06;margin-bottom:12px}
p{max-width:85ch;margin:8px 0}h2{margin:.2em 0;font-weight:500;font-size:1.55em;line-height:1.2}
section{border-top:2px solid #b9c9d6;margin-top:30px;padding-top:22px}
.frames{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:18px 0}
figure{margin:0}figcaption,small{font-size:15px;color:#495b70}
img{display:block;width:100%;height:auto}a{display:block;color:inherit}
a:focus-visible{outline:4px solid #155b62}figcaption{margin:6px 0}
.em{color:#155b62;font-weight:700}blockquote{font:1.2em/1.4 Georgia,serif;max-width:75ch;margin:10px 0}
@media(max-width:760px){.frames{grid-template-columns:1fr}body{font-size:16px}}
</style>
<h1>Recorded evidence</h1>
<p>Open a frame at full size. Check the original action and the words around it before using a candidate.</p>"""


def timecode(t):
    ms = round(t * 1000)
    m, s = divmod(ms, 60000)
    return f"{m:02d}:{s / 1000:06.3f}"


def sheet(cache, report):
    rows = [
        PAGE,
        f"<p>{escape(report['clock'].capitalize())} clock at {report['fps']:g} ticks per second</p>",
    ]
    if report["unmatched"]:
        rows.append("<p>No match for " + escape(", ".join(report["unmatched"])) + "</p>")
    if not report["results"]:
        rows.append("<p>No candidates. Try another passage or inspect the original recording.</p>")
    for i, item in enumerate(report["results"], 1):
        action, speech = item["action"], item["speech"]
        start = action["cut_frame"] if action["cut_frame"] is not None else action["source_frame"]
        title = speech["text"] if speech else Path(action["path"]).name
        rows.extend(
            [
                "<section>",
                f"<small>{i} &nbsp; {timecode(start / report['fps'])} &nbsp; {escape(item['basis'])}</small>",
                f"<h2>{escape(title)}</h2>",
            ]
        )
        if speech:
            rows.append(f"<blockquote>“{escape(speech['surrounding'])}”</blockquote>")
        elif item["context"].get("words"):
            rows.append(f"<blockquote>“{escape(item['context']['words'])}”</blockquote>")
        rows.append(f'<p class="em">{escape(item["caution"].capitalize())}</p>')
        tie = (item.get("screen") or {}).get("near_tie")
        if tie:
            tick = tie["cut_frame"] if tie["cut_frame"] is not None else tie["source_frame"]
            rows.append(
                f"<p>Another close match is at {timecode(tick / report['fps'])} on this clock. "
                "Try a spoken phrase or use <code>--near</code> with a time in seconds.</p>"
            )
        rows.append('<div class="frames">')
        for key, name in [("before", "Before"), ("at", "Candidate"), ("after", "After")]:
            job = report["jobs"][f"{i}-{key}"]
            if "error" in job:
                rows.append(f"<figure>{name} unavailable. {escape(job['error'])}</figure>")
                continue
            url = escape(Path(job["file"]).resolve().as_uri(), quote=True)
            position = timecode(job["at"]["seek_s"])
            rows.append(
                f'<figure><a href="{url}"><img src="{url}" alt="{name} at {position}" loading="lazy"></a>'
                f"<figcaption>{name} &nbsp; {position} in source</figcaption></figure>"
            )
        rows.append(
            f"</div><small>{escape(Path(action['path']).name)} &nbsp; Take {action['take'] + 1}, "
            f"raw tick {action['source_frame']}, seek {timecode(action['seek_s'])}</small></section>"
        )
    page = ("\n".join(rows) + "\n</html>\n").encode("utf8")
    dest = cache / "sheets" / (hashlib.sha256(page).hexdigest() + ".html")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / dest.name
        stage.write_bytes(page)
        os.replace(stage, dest)
    return str(dest)
