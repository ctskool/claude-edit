// Builds the HyperFrames project for the whole video from tools/sections/*.mjs:
// one file per scene in compositions/, and index.html (stage, ASCII ground, face window, voice, scene hosts).
// Usage (from the project folder):  node tools/build.mjs            every section; also writes tools/sections.json
//                                   node tools/build.mjs --sections=02,03   only those, with tools/selection.json for checks
//                                   node tools/build.mjs --range=128.717,184.833   one chapter of the video
//                                   node tools/build.mjs --partial     a pilot: the sections written so far, from 0
// A section file may `export const title = "Rule 2: make it prove its work"`. The full build writes
// tools/sections.json (file, title, start, end, in the times the sections were written with), which becomes the
// YouTube chapter list, and tools/slices.json: one render slice per scene, which render_slices.py renders and joins.
// A render keeps every frame of the face clip it covers on disk, and HyperFrames caps that at 2 GB, so the video is
// never rendered as one page. --range must start and end on scene boundaries.
import fs from "node:fs";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { scenes, faces, cues, END, r3, mapT, CFG, clips, footage, put } from "./kit.mjs";

const tool = (name) => fileURLToPath(new URL("./" + name, import.meta.url));
// A clip that starts more than half a frame before its first picture gets that picture on frame 2: a card then opens on
// one empty frame. Such a start moves to just before the picture it shows.
// A start that rounding pushed just past its own frame (51.667 for frame 1550) moves back to it, or the scene runs a frame ahead of his voice.
const onFrame = (t) => { const up = Math.ceil(t * 30 - 0.03) / 30; return up - t > 0.0155 || t > up + 1e-6 ? Math.round((up - 0.004) * 1000) / 1000 : t; };

const scopes = process.argv.filter((a) => a === "--sections" || a.startsWith("--sections="));
const want = scopes[0]?.slice("--sections=".length);
if (scopes.length && (scopes.length !== 1 || !want || want.split(",").some((s) => !s.trim()))) {
  throw new Error("use one --sections=NN[,NN] with the chapters to build");
}
const range = (process.argv.find((a) => a.startsWith("--range=")) || "").split("=")[1];
// --reel=id,id,...  those scenes back to back in one page, each on whole frames, WITHOUT the face window and the voice:
// one HyperFrames call renders every designed slice, and render_slices.py cuts the result into slices and lays the
// face window over each with ffmpeg (as it does for footage slices). Only for slices whose window does not move.
const reel = (process.argv.find((a) => a.startsWith("--reel=")) || "").split("=")[1];
// --move-reel=id,id,...  [2026-11-29, only render_slices.py with RENDER_SLICES_MOVE_REEL on passes it] those
// scenes back to back in one page as --reel does, but WITH the face window drawn by the browser, exactly as --range draws
// it: the window's places and glides on the whole video's clock, and one <video> per run of scenes that follow each other
// in the video, each showing the face frames of its own stretch. For the slices whose window moves (pg.moves): one
// HyperFrames call for all of them instead of one each.
const moveReel = (process.argv.find((a) => a.startsWith("--move-reel=")) || "").split("=")[1];
const list = reel || moveReel;   // the scenes of a reel of either kind
if (want && (range || list || process.argv.includes("--partial"))) throw new Error("build --sections separately from a pilot, range or reel");
const noVoice = !!list || process.argv.includes("--no-voice");   // slice renders never use the page's audio
// --range takes the times the sections were written with (as in tools/sections.json) and maps them to today's cut.
const [A0, B0] = range ? range.split(",").map(Number).map(mapT) : [0, END];
// A chapter's window is snapped to whole frames, so chapters join with no drift against the voice track.
const FPS = CFG.fps || 30;
// A scene that starts at t is first seen on frame ceil(t * FPS); every window (a slice, a chapter) is cut by that rule.
const TOTAL = Math.round(END * FPS), snapF = (x) => Math.min(Math.ceil(x * FPS - 1e-4), TOTAL);
const A = snapF(A0) / FPS, B = snapF(B0) / FPS;
const dir = new URL("./sections/", import.meta.url);
let files = fs.readdirSync(dir).filter((f) => f.endsWith(".mjs")).sort();
const selection = new URL("./selection.json", import.meta.url);
if (want) {
  // Invalidate a previous selection before attempting this build. Never overwrite the full slice map.
  fs.writeFileSync(selection, "{}");
  const chosen = new Set();
  for (const token of want.split(",")) {
    // A missing chapter 1 must never be satisfied by a finished chapter 10.
    const matches = files.filter((f) => /^\d+$/.test(token) ? f.split("-")[0] === token : f.startsWith(token));
    if (!matches.length) throw new Error("no section matching " + token);
    if (matches.length !== 1 || chosen.has(matches[0])) throw new Error("ambiguous or repeated section " + token);
    chosen.add(matches[0]);
  }
  files = files.filter((f) => chosen.has(f));
}
// Pages are replaced one by one (put) and old ones go when the new set is complete, so nothing reading this folder finds
// it empty. A build that fails still leaves no pages behind: they could pass a check as if they were this build.
const sweep = (keep) => { for (const f of fs.readdirSync("compositions")) if (f.endsWith(".html") && !keep.has(f)) fs.rmSync(`compositions/${f}`, { force: true }); };
process.on("exit", (code) => { if (code) sweep(new Set()); });
const sections = [];
for (const f of files) {
  const n0 = scenes.length;
  const mod = await import(new URL(f, dir));
  const mine = scenes.slice(n0), stem = f.replace(/\.mjs$/, "");
  if (want) {
    if (!mine.length) throw new Error("no scenes in " + f);
    mine.sort((a, b) => a.start - b.start);
    for (let i = 0; i < mine.length; i++) {
      if (snapF(mine[i].end) <= snapF(mine[i].start) || mine[i].start < 0 || mine[i].end > END + 0.002)
        throw new Error("scene outside the timeline or too short: " + mine[i].id);
      if (i && (mine[i].start > mine[i - 1].end + 0.002 || snapF(mine[i].start) !== snapF(mine[i - 1].end)))
        throw new Error("gap inside " + f + " before " + mine[i].id);
    }
  }
  if (mine.length) sections.push({ file: stem, title: mod.title || stem, start: Math.min(...mine.map((s) => s.start0)), end: Math.max(...mine.map((s) => s.end0)) });
}

const ids = scenes.map((s) => s.id);
const dup = ids.filter((x, i) => ids.indexOf(x) !== i);
if (dup.length) throw new Error("duplicate scene ids: " + dup.join(", "));
scenes.sort((a, b) => a.start - b.start);
for (let i = 1; i < scenes.length; i++) if (scenes[i].start < scenes[i - 1].end - 0.001) throw new Error(`scenes overlap: ${scenes[i - 1].id} ends ${scenes[i - 1].end}, ${scenes[i].id} starts ${scenes[i].start}`);

const all = scenes.slice();
const inRange = scenes.filter((s) => s.start >= A0 - 0.002 && s.end <= B0 + 0.002);
if (range) {
  const cut = scenes.filter((s) => s.start < B0 - 0.002 && s.end > A0 + 0.002 && !inRange.includes(s));
  if (cut.length) throw new Error("--range cuts through scenes: " + cut.map((s) => s.id).join(", "));
}
let SEG = null, RUNS = null, shown = inRange;
if (list) {
  shown = list.split(",").map((id) => { const s = all.find((x) => x.id === id); if (!s) throw new Error((reel ? "--reel" : "--move-reel") + ": no scene " + id); return s; });
  // SEG: [first frame in the reel, first frame in the video, frames] per scene
  let R = 0; SEG = shown.map((s) => { const a = snapF(s.start), n = snapF(s.end) - a, g = [R, a, n]; R += n; return g; });
  // RUNS (--move-reel): scenes that follow each other in the video share one face <video> ([reel frame, video frame, frames])
  if (moveReel) {
    RUNS = [];
    for (const g of SEG) { const p = RUNS[RUNS.length - 1]; if (p && p[1] + p[2] === g[1]) p[2] += g[2]; else RUNS.push([...g]); }
  }
}
sweep(new Set(shown.map((s) => s.id + ".html")));
const LEN = list ? Math.floor((SEG.reduce((a, g) => a + g[2], 0) / FPS) * 10000 + 1e-6) / 10000 : Math.floor((B - A) * 10000 + 1e-6) / 10000; // truncated, so it never rounds up to an extra frame
// a reel scene starts on its first frame (never a hair after it) and ends inside its last one
const hostAt = (s, i) => list ? Math.floor((SEG[i][0] / FPS) * 1e5) / 1e5 : r3(Math.max(0, s.start - A));
const hostDur = (s, i) => r3(list ? Math.min(s.end - s.start, Math.floor((SEG[i][2] / FPS) * 1000) / 1000) : s.end - s.start);

// The ASCII ground: a strip of characters, wider than the frame so it can drift for the whole video.
const DRIFT = Math.round((END / 30) * 200);
const COLS = Math.ceil((1920 + DRIFT + 60) / 13.2), ROWS = 9, SEED = 3;
function hash(i, j, s) { let h = (i * 374761393 + j * 668265263 + s * 1442695041) | 0; h = ((h ^ (h >>> 13)) * 1274126177) | 0; return ((h ^ (h >>> 16)) >>> 0) / 4294967295; }
let ground = "";
for (let j = 0; j < ROWS; j++) {
  let line = "";
  for (let i = 0; i < COLS; i++) {
    const u = i / 146, v = j / ROWS;
    const y0 = 0.36 + Math.sin(u * 5 + SEED) * 0.24 + Math.sin(u * 13 + SEED * 2) * 0.11 + Math.sin(u * 31 + SEED) * 0.05;
    const n = hash(i, j, SEED), dd = v - y0;
    line += dd > 0 && n > 0.1 ? (dd < 0.07 ? (n > 0.55 ? "." : ":") : dd < 0.2 ? "-" : dd < 0.36 ? "=" : dd < 0.56 ? "+" : "#") : " ";
  }
  ground += line + "\n";
}

// Face window: 480 x 600, a 4:5 crop of the camera file (video.json face.crop); corner radius from video.json face.radius.
// video.json face.ring (optional): the window's box-shadow, for a video with its own look (a pink edge on 1113-nod).
const PLACE = { stag: "{ x: 1400, y: 372, scale: 0.9833 }", pipT: "{ x: 1512, y: 48, scale: 0.75 }", pip: "{ x: 1512, y: 582, scale: 0.75 }", pipL: "{ x: 48, y: 582, scale: 0.75 }", inset: "{ x: 1424, y: 500, scale: 0.8333 }", cell: "{ x: 1428, y: 411, scale: 0.925 }", mid: "{ x: 1428, y: 305, scale: 0.925 }", right: "{ x: 1344, y: 206, scale: 1 }", corner: "{ x: 1566, y: 538, scale: 0.5375 }", cornerUp: "{ x: 1566, y: 488, scale: 0.5375 }", left: "{ x: 96, y: 206, scale: 1 }" };
faces.sort((a, b) => a.t - b.t);
if (!faces.length) faces.push({ t: 0, place: "right", dur: 0 });
// [2026-11-29, measured on a copy of 1128-design-god: 63 moving-window slices became 18 and the
// first 1080p render went from 1802 s to 1177 s] Two things made a scene count as a moving-window slice (rendered alone,
// the slow route) when its window never moves. (1) A hard cut written a hair before the next scene's start
// (face(nextStart - 0.01, place, 0)) sat inside the scene before it, and could show the window in its new place on that
// scene's last frame. It now belongs to the scene it was written for and happens on that scene's first frame.
// (2) An entry that names the place the window is already in.
{
  const STARTS = all.map((s) => s.start);
  for (const f of faces) if (!f.dur) { const st = STARTS.find((x) => x > f.t && x - f.t <= 0.015); if (st !== undefined) f.t = st; }
  faces.sort((a, b) => a.t - b.t);
  for (let i = faces.length - 1; i > 0; i--) if (faces[i].place === faces[i - 1].place) faces.splice(i, 1);
}
const moves = [];
let cur = faces[0].place === "off" ? "right" : faces[0].place, visible = faces[0].place !== "off";
for (const f of faces.slice(1)) {
  // dur 0 = a hard cut: the window is placed, shown or hidden on that frame.
  const cut = !f.dur;
  if (f.place === "off") { if (visible) moves.push(cut ? `      tl.set("#facewin", { opacity: 0 }, ${r3(f.t)});` : `      tl.fromTo("#facewin", { opacity: 1 }, { opacity: 0, duration: 0.25, ease: "power2.in", immediateRender: false }, ${r3(f.t)});`); visible = false; continue; }
  if (!visible) {
    moves.push(`      tl.set("#facewin", ${PLACE[f.place]}, ${r3(f.t)});`, cut ? `      tl.set("#facewin", { opacity: 1 }, ${r3(f.t)});` : `      tl.fromTo("#facewin", { opacity: 0 }, { opacity: 1, duration: 0.3, ease: "power2.out", immediateRender: false }, ${r3(f.t)});`);
    visible = true; cur = f.place; continue;
  }
  if (f.place !== cur) moves.push(cut ? `      tl.set("#facewin", ${PLACE[f.place]}, ${r3(f.t)});` : `      tl.fromTo("#facewin", ${PLACE[cur]}, { ...${PLACE[f.place]}, duration: ${f.dur}, ease: "power3.inOut", immediateRender: false }, ${r3(f.t)});`);
  cur = f.place;
}
const first = faces[0].place === "off" ? "right" : faces[0].place;
if (!range && !want && !list) {
  // The whole video must be covered with no gaps before chapters are cut from it.
  if (Math.abs(scenes[0].start) > 0.002 || snapF(scenes[0].start) !== 0) throw new Error(`the first scene starts at ${scenes[0].start}, not 0`);
  for (let i = 1; i < scenes.length; i++) if (scenes[i].start > scenes[i - 1].end + 0.002 || snapF(scenes[i].start) !== snapF(scenes[i - 1].end)) throw new Error(`gap between ${scenes[i - 1].id} (ends ${scenes[i - 1].end}) and ${scenes[i].id} (starts ${scenes[i].start})`);
  // --partial: a pilot, where only the first sections exist yet. Everything else is still checked.
  if (!process.argv.includes("--partial") && (Math.abs(scenes[scenes.length - 1].end - END) > 0.002 || snapF(scenes[scenes.length - 1].end) !== TOTAL)) throw new Error(`the last scene ends at ${scenes[scenes.length - 1].end}, the cut is ${END} (pass --partial for a pilot of the first sections)`);
  sections.sort((a, b) => a.start - b.start);
  put(tool("sections.json"), JSON.stringify({ sections }, null, 1));
}
if (!want) put(tool("clips.json"), JSON.stringify(clips, null, 1)); // tools/make_clips.py cuts these
let selected;
if (!range && !list) {
  // tools/slices.json: one render slice per scene. `key` changes only when that scene's picture changes: its own page,
  // where the face window is during it, its length, the media revision (video.json media_rev: bump it after a re-cut),
  // or this file. A timing change earlier in the video leaves a later slice's key alone, so its render is re-used.
  // STAGE_REV: bump when this file changes what every frame looks like (the face window, the ground, the stage). The
  // places a slice uses are in its key by value, so adding or moving a place only re-renders the slices that use it.
  const STAGE_REV = 1;
  const sorted = faces.slice().sort((a, b) => a.t - b.t);
  const slices = all.map((s) => {
    const before = sorted.filter((f) => f.t <= s.start + 0.001).pop();
    const during = sorted.filter((f) => f.t > s.start + 0.001 && f.t < s.end - 0.001).map((f) => [r3(f.t - s.start), f.place, f.dur]);
    const frames = snapF(s.end) - snapF(s.start);
    // A clip's crop and source moment are not in the scene's page (the page only names the clip file), so they go in the
    // key by value: a changed crop on a screen shot, or a b-roll moved to another moment, renders again. [1116-plugins:
    // three crops were changed and every slice was re-used.] A scene with no clip keeps the key it had.
    const own = clips.filter((c) => c.id.startsWith(s.id + "-")).map((c) => [c.src, c.crop, Math.abs(c.start - s.start) > 0.01 ? c.start : 0]);
    const key = crypto.createHash("sha1").update(JSON.stringify([fs.readFileSync(`compositions/${s.id}.html`, "utf8"), before ? [before.place, PLACE[before.place]] : null, during.map((d) => [...d, PLACE[d[1]]]), frames, CFG.media_rev || 0, STAGE_REV, ...(CFG.face?.ring ? [CFG.face.ring] : []), ...(own.length ? [own] : [])])).digest("hex").slice(0, 16);
    // ff: this slice is plain footage and the face window does not change during it, so ffmpeg can build it.
    // t0 = the scene's start on today's cut (where its footage starts), unless the scene shows footage from another
    // moment (footage[id].t0, set by cardFootage's `from`); win = where the window sits, or null when it is off.
    // footage[id].card: his footage sits in a rounded rectangle on a still page, not full frame (render_slices.py card route).
    const place = before ? before.place : "off";
    const win = place === "off" ? null : Function("return " + PLACE[place])();
    const ff = footage[s.id] && !during.length ? { ...footage[s.id], t0: onFrame(footage[s.id].t0 ?? r3(s.start)), place, win } : null;
    // pg (designed slices): where the window sits for the whole slice, and `moves` when it moves, fades or is still
    // arriving during it. A slice with moves: false can be rendered without the window (--reel) and get it from ffmpeg.
    const arriving = before && before.dur && before.t + Math.max(before.dur, 0.3) > s.start + 0.001;
    // pkey: the scene's browser picture alone (no face window, no media_rev unless it shows clips of the cut). render_slices.py
    // keeps each reel's browser render and finds a scene in it by pkey, so after a re-cut (media_rev raised) or a moved
    // window only the ffmpeg window composite runs again for a scene whose page did not change [Chase, 2026-11-20].
    const pkey = crypto.createHash("sha1").update(JSON.stringify(["page", fs.readFileSync(`compositions/${s.id}.html`, "utf8"), frames, STAGE_REV, ...(own.length ? [own, CFG.media_rev || 0] : [])])).digest("hex").slice(0, 16);
    const pg = ff ? null : { place, win, moves: during.length > 0 || !!arriving, pkey };
    const moved = ff && ff.t0 !== (footage[s.id].t0 ?? r3(s.start));   // a moved start is a new picture, so a new key
    return { id: s.id, start: s.start0, end: s.end0, frame0: snapF(s.start), frames, key: moved ? crypto.createHash("sha1").update(key + "/t0/" + ff.t0).digest("hex").slice(0, 16) : key, ...(ff ? { ff } : { pg }) };
  });
  if (want) selected = { fps: FPS, sections, slices, clips, ...(faces.some((f) => f.why) ? { faces } : {}) };
  else put(tool("slices.json"), JSON.stringify(slices, null, 1));
}
if (!range && !want && !list) put("faces.json", JSON.stringify(faces.map((f) => ({ t: f.t, place: f.place, ...(f.why ? { why: f.why } : {}) })), null, 1)); // for the review player's layout lane

const page = `<!doctype html>${selected ? "\n<!-- Charcoal chapter selection -->" : ""}
<!-- Generated by tools/build.mjs. Edit tools/sections/*.mjs or tools/kit.mjs and re-run it. -->
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="assets/vendor/gsap.min.js"></script>
    <style>
      @font-face { font-family: "Geist Mono"; font-weight: 500; src: url("assets/fonts/geist-mono-latin-500-normal.woff2") format("woff2"); }
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #1a1917; }
      #root { position: relative; width: 1920px; height: 1080px; overflow: hidden; }
      #stage { position: absolute; inset: 0; z-index: 0; background: #1a1917; }
      #ground-clip { position: absolute; left: 0; top: 884px; width: 1920px; height: 216px; overflow: hidden; z-index: 1; }
      #ground { position: absolute; left: 0; top: 0; white-space: pre; font: 500 22px/24px "Geist Mono", monospace; color: #77736a; }
      #facewin { position: absolute; left: 0; top: 0; z-index: 3; width: 480px; height: 600px; overflow: hidden; border-radius: ${CFG.face?.radius ?? 0}px; background: #111; box-shadow: ${CFG.face?.ring || "0 0 0 4px #1a1917, 0 0 0 5px #423f3b, 0 30px 60px -20px rgba(0,0,0,.8)"}; }
      #face { position: absolute; left: 0; top: 0; width: 100%; height: 100%; object-fit: cover; }${moveReel ? `
      #facewin > video { position: absolute; left: 0; top: 0; width: 100%; height: 100%; object-fit: cover; }` : ""}
      .scene { z-index: 2; }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="${LEN}" data-width="1920" data-height="1080">
      <div id="stage"></div>
      <div id="ground-clip" data-layout-ignore><pre id="ground">${ground}</pre></div>

${shown.map((s, i) => `      <div id="${s.id}" class="scene" data-composition-id="${s.id}" data-composition-src="compositions/${s.id}.html" data-start="${hostAt(s, i)}" data-duration="${hostDur(s, i)}" data-track-index="1" data-track-kind="graphics" data-width="1920" data-height="1080"></div>`).join("\n")}
${reel ? "" : moveReel ? `
      <div id="facewin">
${RUNS.map((g, k) => `        <video id="face-r${k}" class="clip" src="assets/face.mp4" data-start="${Math.floor((g[0] / FPS) * 1e5) / 1e5}" data-duration="${Math.floor((g[2] / FPS) * 10000 + 1e-6) / 10000}" data-media-start="${r3(g[1] / FPS + 0.004)}" data-track-index="0" muted playsinline></video>`).join("\n")}
      </div>` : `
      <div id="facewin">
        <video id="face" class="clip" src="assets/face.mp4" data-start="0" data-duration="${LEN}" data-media-start="${r3(A + 0.004)}" data-track-index="0" muted playsinline></video>
      </div>`}${noVoice ? "" : `
      <audio id="voice" src="assets/voice.m4a" data-start="0" data-duration="${LEN}" data-media-start="${r3(A)}" data-track-index="2" data-volume="1"></audio>`}
    </div>
    <script>
      // "tl" runs on the whole video's clock. The composition's own timeline ("main") drives it from second
      // ${r3(A)} to ${r3(B)}, so a chapter picks up the face window and the ground exactly where the video has them.
      const tl = gsap.timeline({ paused: true });
${reel ? "" : `      gsap.set("#facewin", { transformOrigin: "0 0", ...${PLACE[first]}${faces[0].place === "off" ? ", opacity: 0" : ""} });
`}      tl.fromTo("#ground", { x: 0 }, { x: -${DRIFT}, duration: ${END}, ease: "none" }, 0);
${reel ? "" : moves.join("\n")}
${list ? `      const main = gsap.timeline({ paused: true });
      // a reel: each scene's frames show the second of the video they belong to (the ground is where the video has it)
      const SEG = ${JSON.stringify(SEG)}, FPS = ${FPS}, clock = { u: 0 };
      const sync = () => { const t = main.time(), f = Math.floor(t * FPS + 1e-4); let g = SEG[0]; for (const x of SEG) if (x[0] <= f) g = x; tl.time(g[1] / FPS + (t - g[0] / FPS), false); };
      main.fromTo(clock, { u: 0 }, { u: 1, duration: ${LEN}, ease: "none", onUpdate: sync }, 0);
      sync();` : `      const clock = { t: ${r3(A)} };
      const main = gsap.timeline({ paused: true });
      main.fromTo(clock, { t: ${r3(A)} }, { t: ${r3(B)}, duration: ${LEN}, ease: "none", onUpdate: () => tl.time(clock.t, false) }, 0);
      tl.time(${r3(A)}, false);`}
      window.__timelines = window.__timelines || {};
      window.__timelines["main"] = main;
      main.seek(0);
    </script>
  </body>
</html>
`;
let footer = "";
if (selected) {
  // Bind only small inputs and the page to this isolated preview. No footage scan or full build.
  const inputs = ["index.html", "assets/words.json", "tools/video.json", "tools/retime.json",
    "tools/build.mjs", "tools/kit.mjs", "tools/local.mjs", "tools/big0.json", "tools/cut0.json", "tools/holds.json",
    ...files.map((f) => "tools/sections/" + f), ...all.map((s) => "compositions/" + s.id + ".html")];
  selected.hashes = Object.fromEntries(inputs.map((p) => [p, p === "index.html" ? crypto.createHash("sha256").update(page).digest("hex") : fs.existsSync(p) ?
    crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex") : null]));
  // Bind the exact preview map, including its clip recipes, to this page. The page hash above
  // is for the HTML up to this footer. Full builds are byte-for-byte unchanged.
  const json = JSON.stringify(selected, null, 1);
  fs.writeFileSync(selection, json);
  footer = "<!-- chapter map " + crypto.createHash("sha256").update(json).digest("hex") + " -->\n";
}
put("index.html", page + footer);
console.log(`${shown.length} scenes from ${files.join(", ")}${range ? ` | chapter ${r3(A)}-${r3(B)} (${LEN} s, ${Math.round((B - A) * FPS)} frames)` : ""}`);
console.log(shown.map((s) => `${s.id} ${r3(s.start)}-${r3(s.end)}`).join(" | "));
if (process.argv.includes("--cues")) console.log(cues.map(([p, t]) => `${r3(t)} ${p}`).join("\n"));
