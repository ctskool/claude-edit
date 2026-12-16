"""Check declared visibility, layout and arrivals at the actual frame rate, including intermediate frames."""

import argparse
import base64
import json
import re
import sys
from pathlib import Path

MARK = b"// ce-watch:"
TAG = re.compile(rb"// ce-watch:([^\r\n]*)")


def enabled(paths):
    return any(p.is_file() and MARK in p.read_bytes() for p in paths)


def records(blob, beats=()):
    for encoded in TAG.findall(blob):
        row = json.loads(base64.b64decode(encoded.strip(), validate=True))
        for p in row["probes"]:
            if not beats or p.get("beat") in beats:
                yield dict(p, fps=row["fps"], origin=row["origin"], labels=row.get("labels", []))


MEASURE = r"""({probes, name}) => {
  const tl = window.__timelines[name], table = new Map(), issues = new Map();
  const state = new Map();
  for (const p of probes) {
    for (let f = p.start - (p.change ? 1 : 0); f < p.start + p.hold; f++) {
      if (!table.has(f)) table.set(f, []);
      table.get(f).push(p);
    }
  }
  const node = sel => {
    const matches = document.querySelectorAll(sel);
    if (matches.length !== 1) throw Error(sel + ": expected one target, found " + matches.length);
    return matches[0];
  };
  function measure(e) {
    const r = e.getBoundingClientRect();
    let alpha = 1, clipped = false;
    for (let el = e; el; el=el.parentElement) {
      const c = getComputedStyle(el), b = el.getBoundingClientRect();
      alpha *= Number(c.opacity);
      if (c.visibility !== "visible" || c.display==="none") alpha=0;
      if (el!==e && ((c.overflowX!=="visible" && (r.left < b.left-1 || r.right > b.right+1)) ||
                     (c.overflowY!=="visible" && (r.top < b.top-1 || r.bottom > b.bottom+1)))) clipped=true;
    }
    return {r,clipped,alpha,visible:alpha>.01 && r.width>0 && r.height>0};
  }
  let readings=0;
  for (const [frame, rows] of [...table].sort(([a],[b])=>a-b)) {
    tl.seek(Math.max(0,frame/rows[0].fps-rows[0].origin),false);
    for (const p of rows) {
      const el = node(p.target), {r,visible,alpha,clipped} = measure(el);
      const signature = JSON.stringify([visible,alpha,r.x,r.y,r.width,r.height,el.textContent,el.style.cssText]);
      if (frame < p.start) { state.set(p,signature); continue; }
      readings++;
      const flag = reason => {
        const key = [p.target,p.start,reason].join("/");
        // Only declared geometric exceptions may pass as advisories. Never waive a lost reveal.
        const critical = ["not visible","label mismatch","no change at cue"].includes(reason);
        if (!issues.has(key)) issues.set(key,{target:p.target,first:frame,reason,why:critical ? null : p.why});
        issues.get(key).last=frame;
      };
      if (p.change && frame===p.start && state.get(p)===signature) flag("no change at cue");
      if (!visible) { flag("not visible"); continue; }
      if (p.label!=null && el.textContent.trim()!==String(p.label).trim()) flag("label mismatch");
      if (clipped) flag("ancestor clips layer");
      if (p.label!=null) {
        const range=document.createRange();
        range.selectNodeContents(el);
        const bounds = range.getBoundingClientRect();
        for (const label of p.labels) {
          if (label===p.target) continue;
          const sibling = node(label);
          if (!measure(sibling).visible) continue;
          const text=document.createRange();
          text.selectNodeContents(sibling);
          const b=text.getBoundingClientRect();
          if (Math.min(bounds.right,b.right)>Math.max(bounds.left,b.left)+1 &&
              Math.min(bounds.bottom,b.bottom)>Math.max(bounds.top,b.top)+1) flag("text overlaps "+label);
        }
        for (const b of range.getClientRects()) {
          if (b.left<r.left-1 || b.top<r.top-1 || b.right>r.right+1 || b.bottom>r.bottom+1)
            flag("text extends outside layer");
        }
      }
      const [x,y,w,h] = p.safe || [0,0,innerWidth,innerHeight];
      if (r.left<x-1 || r.top<y-1 || r.right>x+w+1 || r.bottom>y+h+1) flag("outside safe area");
      if (el.scrollWidth>el.clientWidth+1 || el.scrollHeight>el.clientHeight+1) flag("content overflows layer");
      for (const other of p.avoid) {
        const {r:b,visible:up}=measure(node(other));
        if (up && Math.min(r.right,b.right)>Math.max(r.left,b.left)+1 &&
            Math.min(r.bottom,b.bottom)>Math.max(r.top,b.top)+1) flag("overlaps "+other);
      }
    }
  }
  return {readings,issues:[...issues.values()]};
}"""


def measure(project, paths, beats=()):
    from playwright.sync_api import sync_playwright

    report = {"readings": 0, "issues": [], "pages": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--disable-gpu"])
        for path in paths:
            blob = path.read_bytes()
            probes = list(records(blob, beats))
            if not probes:
                continue
            chapter = path.parent.name == "compositions"
            width, height = (1920, 1080) if chapter else (1080, 1920)
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda err, errors=errors: errors.append(str(err)))
            page.route(re.compile("^https?://"), lambda route: route.abort())
            # Sky and Blueprint write into the registry provided by the HyperFrames host.
            page.add_init_script("window.__timelines = {};")
            page.goto(path.as_uri(), wait_until="domcontentloaded")
            if not chapter:
                # The look host supplies the composition size. Sky's children are all absolute.
                page.evaluate("""() => {
                  const root = document.querySelector('#root[data-composition-id="sky"]');
                  if (root && !root.offsetHeight) root.style.height = root.dataset.height+'px';
                }""")
            if chapter:
                body = blob.decode("utf8").split("<template>", 1)[1].rsplit("</template>", 1)[0]
                page.set_content(
                    f'<base href="{project.as_uri()}/"><style>body{{margin:0}}</style>'
                    '<script src="assets/vendor/gsap.min.js"></script>' + body,
                    wait_until="domcontentloaded",
                )
            page.wait_for_function("() => Object.keys(window.__timelines || {}).length > 0", timeout=10000)
            page.evaluate("document.fonts.ready")
            name = (
                path.stem
                if chapter
                else page.locator("[data-composition-id]").first.get_attribute("data-composition-id")
            )
            data = page.evaluate(MEASURE, {"probes": probes, "name": name})
            failed = page.evaluate(
                "Array.from(document.fonts).filter(f=>f.status==='error').map(f=>f.family)"
            )
            page.close()
            if failed or errors:
                raise ValueError(f"{path.name}: incomplete font or timeline measurement {failed} {errors}")
            report["readings"] += data["readings"]
            report["issues"].extend(data["issues"])
            report["pages"].append(path.name)
        browser.close()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--beats")
    parser.add_argument("--scenes")
    args = parser.parse_args(argv)
    project = args.project.resolve(strict=True)
    paths = [project / "index.html"]
    if args.scenes:
        names = args.scenes.split(",")
        if not all(re.fullmatch(r"[\w-][\w.-]*", s) for s in names):
            raise ValueError("expected local scene IDs")
        paths = [project / "compositions" / (s + ".html") for s in names]
    report = measure(project, paths, args.beats.split(",") if args.beats else ())
    print(json.dumps(report, indent=2))
    return int(any(not i.get("why") for i in report["issues"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - an incomplete browser check must exit 4, never a layout verdict
        print(f"Incomplete motion measurement: {exc}", file=sys.stderr)
        sys.exit(4)
