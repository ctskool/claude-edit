// The charcoal kit: everything a section needs to put scenes on the cut's timeline in the template's look.
// A section file imports from here and calls scene() and face(); tools/build.mjs then writes index.html.
// Run builds from the project folder (work/<id>/full), so "assets/..." and "../docs/..." resolve.
// This file is copied into each project by templates/charcoal/build_kit/new_project.py. The look in it is the
// template's: change it for one video only when Chase asks, and say so in RUN.md. A helper only this video needs
// goes in tools/local.mjs, never here: a change made here that the next video would want is made in the kit as well.
import fs from "node:fs";
import crypto from "node:crypto";

// tools/video.json is this video's own settings, written by new_project.py:
// { id, end0, fps, series: { label, count }, docs_site, face: { crop, radius } }
export const CFG = JSON.parse(fs.readFileSync(new URL("./video.json", import.meta.url), "utf8"));

// Retime: when the cut changes after the sections were written (a note restores or removes footage), the
// section files keep the times they were written with and tools/retime.json lists what moved:
// [[atSecond, addedSeconds], ...] on the ORIGINAL timeline, in whole frames. mapT() turns an original time into
// today's time; cue() answers in original time, so everything inside a section stays consistent.
export const RETIME = JSON.parse(fs.readFileSync(new URL("./retime.json", import.meta.url), "utf8"));
// A removal takes the stretch [at + add, at] out: a time inside it lands on the cut, and a start on the join itself
// (at() rounds down, so it can sit a hair before `at`) moves with the words after it.
export const mapT = (t) => t + RETIME.reduce((a, [at, add]) => a + (add < 0 ? (t > at - 0.002 ? add : Math.min(0, at + add - t)) : t > at + 1e-6 ? add : 0), 0);
const unmapT = (t) => { let o = t; for (const [at, add] of RETIME) if (o > at + add - 1e-6) o -= add; else if (o > at) o = at; return o; };
export const END0 = CFG.end0; // length of the cut the sections were written against
export const END = mapT(END0); // length of the cut today
export const W = JSON.parse(fs.readFileSync("assets/words.json", "utf8")); // [word, start, end, index]
export const norm = (s) => s.toLowerCase().replace(/[^a-z0-9$%.]/g, "").replace(/\.$/, "");
export const cues = [];
export function cue(phrase, after = 0) {
  const toks = phrase.split(/\s+/).map(norm);
  for (let i = 0; i < W.length; i++) {
    const at = unmapT(W[i][1]);
    if (at < after) continue;
    if (toks.every((t, j) => W[i + j] && norm(W[i + j][0]) === t)) { cues.push([phrase, at]); return at; }
  }
  throw new Error("cue not found: " + phrase);
}
// ---- where a scene starts ([Chase] 2026-11-13, 1113-nod: "frames 10565 to 10570 are showing the desktop background and
// not the correct camera": a scene that started on his first word, 6 frames after the join where his screen changed) ----
// JOINS: every join of the cut the sections are written against (tools/cut0.json), in seconds of that cut.
// at("spoken phrase", after): the second a scene starts for a sentence: ON the join when the cut has one within 0.35 s
// of the sentence's first word (his screen and camera change on the join, not on the word), else 0.05 s before the word.
// A join's time is rounded down, so the frame the join lands on already belongs to the new scene.
// joinNear(t): the join nearest second t, for a shot whose first word cue() cannot match.
const CUT0 = fs.existsSync(new URL("./cut0.json", import.meta.url)) ? JSON.parse(fs.readFileSync(new URL("./cut0.json", import.meta.url), "utf8")) : { keeps: [], fps: 60 };
export const JOINS = CUT0.keeps.slice(0, -1).reduce((a, [s, e]) => { a.push((a.length ? a[a.length - 1] : 0) + (e - s) / CUT0.fps); return a; }, []);
// The joins his listen added or moved, on the same clock (a retime row sits half a frame before the footage it moves):
// a scene lands on them the way it lands on the draft's own joins, instead of a few frames late.
for (const [at] of RETIME) { const j = at + 0.5 / CFG.fps; if (!JOINS.some((x) => Math.abs(x - j) < 1 / CFG.fps)) JOINS.push(j); }
JOINS.sort((a, b) => a - b);
const onJoin = (j) => Math.floor(j * 1000 + 1e-6) / 1000;
export const at = (phrase, after = 0) => {
  const t = cue(phrase, after) - 0.05, j = JOINS.filter((x) => Math.abs(x - t) <= 0.35).sort((p, q) => Math.abs(p - t) - Math.abs(q - t))[0];
  return j === undefined ? Math.round(t * 1000) / 1000 : onJoin(j);
};
export const joinNear = (t) => onJoin(JOINS.slice().sort((p, q) => Math.abs(p - t) - Math.abs(q - t))[0]);
export const r = (n) => Math.round(n * 10) / 10;
export const r3 = (n) => Math.round(n * 1000) / 1000;
// When something in a scene changes in ONE frame, its time is onFrame(T, a, t): a = the scene's start, t = the second in the cut.
// swap() below does it for whatever appears or goes (a held picture over his recording, a cover). The renderer's first frame of a scene is the next whole
// one after its start; counted from anywhere else the switch comes a frame early or late and the picture under it flashes.
export const onFrame = (T, a, t) => Math.max(0, r3(T(a) + (Math.round(mapT(t) * 30) - Math.ceil(mapT(a) * 30 - 1e-4)) / 30 - 0.005));

// ---------- shared look ----------
export const FONTS = `
    @font-face { font-family: "Geist Mono"; font-weight: 400; src: url("assets/fonts/geist-mono-latin-400-normal.woff2") format("woff2"); }
    @font-face { font-family: "Geist Mono"; font-weight: 500; src: url("assets/fonts/geist-mono-latin-500-normal.woff2") format("woff2"); }
    @font-face { font-family: "Geist Mono"; font-weight: 600; src: url("assets/fonts/geist-mono-latin-600-normal.woff2") format("woff2"); }
    @font-face { font-family: "Hanken Grotesk"; font-weight: 600; src: url("assets/fonts/hanken-grotesk-latin-600-normal.woff2") format("woff2"); }`;
export const COMMON = `
.wrap{position:absolute}
.k{font:500 30px/1 "Geist Mono",monospace;color:#aaa69d}
.k b{font-weight:500;color:#ff7a50}
.h{font:600 100px/1 "Hanken Grotesk",sans-serif;letter-spacing:-0.035em;color:#ebe8e0;margin-left:-4px}
.h em{font-style:normal;color:#ff7a50}
.h span{display:inline-block;white-space:pre}
.cur{display:inline-block;width:.13em;height:.74em;margin-left:.08em;background:#ff6a3d;vertical-align:-.04em}
.s{margin-top:22px;font:400 32px/1.3 "Geist Mono",monospace;color:#aaa69d}
.m{font:500 32px/1 "Geist Mono",monospace;color:#ebe8e0}
.mut{color:#aaa69d}
.o{color:#ff7a50}
.row{position:relative;display:flex;align-items:center;height:62px;font:500 32px/1 "Geist Mono",monospace;color:#ebe8e0;white-space:nowrap}
.br{position:relative;width:86px;height:62px;flex:none}
.br::before{content:"";position:absolute;left:9px;top:0;bottom:0;width:2px;background:#66635d}
.br::after{content:"";position:absolute;left:9px;top:30px;width:48px;height:2px;background:#66635d}
.row.last .br::before{bottom:30px}
.n{width:66px;color:#aaa69d;flex:none}
.sel{position:relative;width:1060px;height:96px}
.sel .mk{position:absolute;left:0;top:0;width:200px;height:96px;background:#ff6a3d}
.sel .op{position:absolute;top:0;width:200px;height:96px;display:flex;align-items:center;justify-content:center;box-shadow:inset 0 0 0 1.5px #423f3b;font:500 32px/1 "Geist Mono",monospace;color:#aaa69d}
.src{font:400 24px/1 "Geist Mono",monospace;color:#aaa69d}
.tb{position:absolute;left:0;border-top:1px dashed #423f3b}
.tr{display:flex;align-items:center;height:92px;border-bottom:1px dashed #423f3b;font:500 34px/1 "Geist Mono",monospace;color:#ebe8e0;white-space:nowrap}
.tr span:nth-child(1){flex:1}
.chip{display:inline-block;background:#ff6a3d;color:#0d0d0c;font:600 26px/1 "Geist Mono",monospace;padding:10px 16px}
.big{font:600 150px/0.9 "Hanken Grotesk",sans-serif;letter-spacing:-0.045em;color:#ebe8e0}
.trk{height:44px;box-shadow:inset 0 0 0 1px #423f3b}
.bar{height:100%;background:#ff6a3d}
`;
// Prefix every rule with the scene's wrapper so scenes cannot restyle each other.
export const scope = (css, id) => css.split("}").map((rule) => {
  const [sel, body] = rule.split("{");
  if (!body) return "";
  return sel.split(",").map((s) => `#${id}-wrap ${s.trim()}`.replace(`#${id}-wrap .wrap`, `#${id}-wrap`)).join(",") + "{" + body + "}";
}).join("\n    ");

export const chars = (text, cls = "c") => [...text].map((ch) => `<span class="${cls}">${ch === " " ? " " : ch}</span>`).join("");
// A row of options with one orange marker that moves between them (move "#<id>-mk" to x = selX(i)).
// Five options fit the default 1060 wrap. The default names are the Fable video's effort levels; pass your own.
export const SEL = ["low", "medium", "high", "xhigh", "max"];
export const selX = (i) => i * 215;
export const selector = (id, names = SEL) => `<div class="sel" id="${id}"><div class="mk" id="${id}-mk"></div>${names.map((n, i) => `<div class="op" id="${id}-o${i}" style="left:${selX(i)}px">${n}</div>`).join("")}</div>`;
export const OUT = "blur(10px)";

// Every file a build makes goes through here: untouched when it would be the same, else replaced in one step. A check or
// a render reading the project while someone builds never meets half a page, and a build that changes nothing is silent.
export function put(file, text) {
  if (fs.existsSync(file) && fs.readFileSync(file, "utf8") === text) return;
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, text);
  for (let i = 0; ; i++) {
    try { fs.renameSync(tmp, file); return; } catch (e) {   // Windows: a reader has the old file open for a moment
      if (i > 40 || !["EPERM", "EACCES", "EBUSY"].includes(e.code)) { fs.rmSync(tmp, { force: true }); throw e; }
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 25);
    }
  }
}

export const scenes = [];
export function scene(id, start, end, { css = "", html, tl, wrap = "left:96px;top:0;width:1060px;height:1080px", exit: doExit = true }) {
  const T = (g) => r3(mapT(g) - mapT(start)); // a second of the video (original time) -> this scene's clock today
  T.start = start;                            // for swap()
  const body = typeof html === "function" ? html(T) : html;
  const code = tl(T);
  const exit = doExit && end < END0 - 0.001 ? `\n    tl.fromTo("#${id}-wrap", { opacity: 1, filter: "blur(0px)" }, { opacity: 0, filter: "${OUT}", duration: 0.22, ease: "power2.in", immediateRender: false }, ${r3(mapT(end) - mapT(start) - 0.26)});` : "";
  put(`compositions/${id}.html`, `<!-- Generated by tools/build.mjs. Edit the generator and re-run it. -->
<template>
  <style>${FONTS}
    #root { position: absolute; inset: 0; }
    ${scope(COMMON + css, id)}
  </style>
  <div id="root" data-composition-id="${id}" data-width="1920" data-height="1080">
    <div id="${id}-wrap" class="wrap" style="${wrap}">
${body}
    </div>
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
${code}${exit}
    window.__timelines = window.__timelines || {};
    window.__timelines["${id}"] = tl;
  </script>
</template>
`);
  scenes.push({ id, start: mapT(start), end: mapT(end), start0: start, end0: end });
}
// Small helpers that return timeline lines.
export const blurIn = (sel, at, d = 0.26) => `    tl.fromTo("${sel}", { opacity: 0, filter: "blur(10px)" }, { opacity: 1, filter: "blur(0px)", duration: ${d}, ease: "power3.out" }, ${r3(at)});`;
export const show = (sel, at, d = 0.12) => `    tl.fromTo("${sel}", { opacity: 0 }, { opacity: 1, duration: ${d}, ease: "none" }, ${r3(at)});`;
export const slideIn = (sel, at) => `    tl.fromTo("${sel}", { opacity: 0, x: -14 }, { opacity: 1, x: 0, duration: 0.24, ease: "power3.out" }, ${r3(at)});`;
export const type = (sel, at, per = 0.04) => `    tl.fromTo("${sel}", { opacity: 0 }, { opacity: 1, duration: 0.01, ease: "none", stagger: ${per} }, ${r3(at)});`;
export const blink = (sel, on, off) => `    tl.fromTo("${sel}", { opacity: 0 }, { opacity: 1, duration: 0.01, ease: "none" }, ${r3(on)});\n    tl.fromTo("${sel}", { opacity: 1 }, { opacity: 0, duration: 0.01, ease: "none", immediateRender: false }, ${r3(off)});`;

// swap(T, sel, on, off): there from second `on` of the cut to second `off`, switched on the film's own whole frames (onFrame).
// Without `off` it stays. An `on` at or before the scene's start: there from the first frame.
export const swap = (T, sel, on, off) => {
  const t = onFrame(T, T.start, on), z = off === undefined ? Infinity : onFrame(T, T.start, off);
  if (!(z > t)) throw new Error(`swap ${sel}: on at ${on}, off at ${off}: give two seconds of the cut, at least a frame apart, inside the scene`);
  const cut = (v, w, s, more = "") => `    tl.fromTo("${sel}", { opacity: ${v} }, { opacity: ${w}, duration: 0.001, ease: "none"${more} }, ${s});`;
  return [cut(t ? 0 : 1, 1, t), ...(z < Infinity ? [cut(1, 0, z, ", immediateRender: false")] : [])].join("\n");
};

// The real docs page in a card, with an excerpt lifted out of it and highlights swept over measured sentences.
export function docs(id, pullId, { cardX = 475, cardY = 70, cardW = 640, cardH = 820, headY = 250, exY = 316, withHeading, Z = 2.3, tag, site }) {
  const d = JSON.parse(fs.readFileSync(`../docs/${pullId}.json`, "utf8"));
  withHeading = withHeading ?? !!d.withHeading; // pulls.json can say the excerpt keeps its heading
  site = site ?? CFG.docs_site ?? new URL(d.url).host;
  const sp = cardW / d.clip.width;
  const reg = { x: d.block.x - 20, y: (withHeading ? d.heading.y - 18 : d.block.y - 14) };
  reg.w = d.block.w + 40;
  reg.h = d.block.y + d.block.h + 13 - reg.y;
  const EX = { w: reg.w * Z, h: reg.h * Z, y: exY };
  EX.x = cardX + cardW / 2 - EX.w / 2;
  const scroll = -((withHeading ? d.heading.y : d.block.y) * sp - headY);
  const from = { x: cardX + reg.x * sp - EX.x, y: cardY + reg.y * sp + scroll - EX.y, scale: sp / Z };
  // The lifted excerpt is shown at Z times page size, so it uses its own 5x capture of just that region when there is one
  // (assets/docs/<id>-ex.png, written by capture_docs.mjs); otherwise the 3x page image.
  const exFile = `assets/docs/${pullId}-ex.json`;
  const X = fs.existsSync(exFile) ? JSON.parse(fs.readFileSync(exFile, "utf8")).ex : null;
  const covers = X && X.x <= reg.x + 1e-6 && X.y <= reg.y + 1e-6 && X.x + X.w >= reg.x + reg.w - 1e-6 && X.y + X.h >= reg.y + reg.h - 1e-6;
  const eimg = covers
    ? `left:${r((X.x - reg.x) * Z)}px;top:${r((X.y - reg.y) * Z)}px;width:${r(X.w * Z)}px;height:${r(X.h * Z)}px;background:url("assets/docs/${pullId}-ex.png") 0 0/100% 100% no-repeat`
    : `left:${r(-reg.x * Z)}px;top:${r(-reg.y * Z)}px;width:${r(d.clip.width * Z)}px;height:${r(d.clip.height * Z)}px;background:url("assets/docs/${pullId}.png") 0 0/100% 100% no-repeat`;
  const marks = [], ids = [];
  d.sentences.forEach((s, si) => s.lines.forEach((l, li) => {
    ids.push({ id: `${id}-hl-${si}-${li}`, si, li, w: l.w });
    marks.push(`<i class="hl" id="${id}-hl-${si}-${li}" style="left:${r((l.x - reg.x - 2) * Z)}px;top:${r((l.y - reg.y - 1.5) * Z)}px;width:${r((l.w + 4) * Z)}px;height:${r((l.h + 3) * Z)}px"></i>`);
  }));
  const css = `
.page{position:absolute;left:${cardX - 96}px;top:${cardY}px;width:${cardW}px;height:${cardH}px;overflow:hidden;background:#fcfbf8;box-shadow:0 0 0 1px #423f3b}
.pimg{position:absolute;left:0;top:${r(scroll)}px;width:${cardW}px;height:${r(d.clip.height * sp)}px}
.pimg img{display:block;width:100%;height:100%}
.dim{position:absolute;inset:0;background:#1a1917}
.ex{position:absolute;left:${r(EX.x - 96)}px;top:${EX.y}px;width:${r(EX.w)}px;height:${r(EX.h)}px}
.exc{position:absolute;inset:0;overflow:hidden;background:#fcfbf8;box-shadow:0 0 0 3px #ff6a3d,0 40px 80px -30px rgba(0,0,0,.7)}
.eimg{position:absolute;${eimg}}
.hl{position:absolute;display:block;background:rgba(255,106,61,.5);mix-blend-mode:multiply}
.tag{position:absolute;left:0;top:-58px;height:46px;padding-right:18px;display:flex;align-items:center;gap:34px;background:#1a1917;font:500 28px/1 "Geist Mono",monospace;color:#aaa69d;white-space:nowrap}
.tag b{font-weight:500;color:#ff7a50}
.tag i{display:block;width:12px;height:12px;background:#aaa69d;margin-right:-20px}`;
  const html = `      <div class="page" id="${id}-page"><div class="pimg" data-layout-allow-overflow><img src="assets/docs/${pullId}.png" alt="" /></div><div class="dim" id="${id}-dim"></div></div>
      <div class="ex" id="${id}-ex" data-layout-allow-overflow>
        <div class="tag" id="${id}-tag"><i></i><b>${site}</b><span>${tag}</span></div>
        <div class="exc"><div class="eimg"></div>${marks.join("")}</div>
      </div>`;
  // arrive at local t0, lift at t0 + 0.55; highlights at the given local times (one per sentence).
  const tl = (t0, hlTimes) => {
    const lines = [
      `    tl.fromTo("#${id}-page", { opacity: 0, y: 36, filter: "blur(12px)" }, { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.42, ease: "expo.out" }, ${r3(t0)});`,
      `    tl.fromTo("#${id}-dim", { opacity: 0 }, { opacity: 0.6, duration: 0.35, ease: "power2.out" }, ${r3(t0 + 0.5)});`,
      `    tl.fromTo("#${id}-ex", { opacity: 0 }, { opacity: 1, duration: 0.1, ease: "none" }, ${r3(t0 + 0.5)});`,
      `    tl.fromTo("#${id}-ex", { x: ${r(from.x)}, y: ${r(from.y)}, scale: ${r3(from.scale)}, transformOrigin: "0 0" }, { x: 0, y: 0, scale: 1, duration: 0.6, ease: "expo.out" }, ${r3(t0 + 0.5)});`,
      `    tl.fromTo("#${id}-tag", { opacity: 0 }, { opacity: 1, duration: 0.2, ease: "none" }, ${r3(t0 + 1.0)});`,
    ];
    d.sentences.forEach((s, si) => {
      let t = hlTimes[si];
      ids.filter((x) => x.si === si).forEach((x) => {
        const dur = Math.max(0.16, x.w / 620);
        lines.push(`    tl.fromTo("#${x.id}", { scaleX: 0, transformOrigin: "0 50%" }, { scaleX: 1, duration: ${r3(dur)}, ease: "${x.li === 0 ? "power2.in" : "power2.out"}" }, ${r3(t)});`);
        t += dur;
      });
    });
    return lines.join("\n");
  };
  return { css, html, tl, EX };
}
export const WIDE = "left:96px;top:0;width:1728px;height:1080px"; // when the face is in the corner
export const RIGHT = "left:752px;top:0;width:1072px;height:1080px"; // when the face is large on the left


// ---------- the face window ----------
// face(t, place, dur): from second t the window moves to "right" (large, right side), "left" (large, left side)
// or "corner" (small, bottom right), taking dur seconds. "off" fades it out; any place after that fades it back in.
// Content must stay clear of it: with "right" use the default wrap (x 96 to 1156), with "left" use RIGHT
// (x 752 to 1824), with "corner" use WIDE but keep out of x > 1500 below y = 500.
export const faces = [];
// The window may go "off" only where a scene starts. Where it must leave earlier, say why: face(t, "off", 0, { why: "..." })
// (episode_list.py stops the build's review on a change without a reason).
export function face(t, place, dur = 0.65, { why } = {}) { faces.push({ t: mapT(t), place, dur, ...(why ? { why } : {}) }); }

// ---------- reusable pieces (each returns { css, html } or timeline lines) ----------
// A chapter's title scene: "// rule NN of 10" (label and count from video.json `series`), a typed two-line title,
// and a sub line that lands on a spoken phrase.
export function ruleTitle(id, n, start, end, line1, line2, sub, subAt) {
  scene(id, start, end, {
    css: `.box{position:absolute;left:0;top:156px;width:1120px;height:700px;display:flex;flex-direction:column;justify-content:center}
.h{margin-top:30px;font-size:${Math.max(line1.length, line2.length) > 12 ? 128 : 164}px;line-height:.98;letter-spacing:-0.04em}
.s{margin-top:40px;font-size:34px}`,
    html: `      <div class="box"><p class="k" id="${id}-k">// <b>${CFG.series.label} ${String(n).padStart(2, "0")}</b> of ${CFG.series.count}</p>
      <h1 class="h">${chars(line1)}<br />${chars(line2)}<span class="cur" id="${id}-cur"></span></h1>
      <p class="s" id="${id}-s">${sub}</p></div>`,
    tl: (T) => {
      const done = 0.4 + (line1.length + line2.length) * 0.045;
      return [show(`#${id}-k`, 0.2, 0.2), type(`#${id}-wrap .h .c`, 0.4, 0.045), blink(`#${id}-cur`, done + 0.05, Math.min(end - start - 0.4, done + 0.9)), blurIn(`#${id}-s`, Math.max(done + 0.1, T(subAt)))].join("\n");
    },
  });
}
// A dark card holding prompt text in mono, like a file. Give `text` with real line breaks (keep lines under
// `cols` characters) and wrap the words to highlight in <mark id="...">. Returns css + html; reveal paragraphs
// with wipe() and highlight with sweep().
export function promptCard(id, { file, right = "", text, x = 0, y, w = 1060, size = 26 }) {
  const css = `
.pc{position:absolute;left:${x}px;top:${y}px;width:${w}px;background:#0d0d0c;box-shadow:0 0 0 1px #423f3b;overflow:hidden}
.pcb{display:flex;align-items:center;justify-content:space-between;height:56px;padding:0 30px;border-bottom:1px dashed #423f3b;font:500 24px/1 "Geist Mono",monospace;color:#aaa69d}
.pcb b{font-weight:500;color:#ebe8e0}
.pct{padding:26px 30px 30px;font:400 ${size}px/${Math.round(size * 1.54)}px "Geist Mono",monospace;color:#dcd8ce;white-space:pre}
.pct .p{display:block}
.pct .gap{display:block;height:${Math.round(size * 0.77)}px}
.pct .t{color:#ff7a50;font-weight:500}
.pct mark{color:#dcd8ce;background:linear-gradient(#ff6a3d,#ff6a3d) no-repeat 0 50%/0% 88%}`;
  const html = `      <div class="pc" id="${id}"><div class="pcb"><b>${file}</b><span>${right}</span></div><div class="pct">${text}</div></div>`;
  return { css, html };
}
// Reveal a block top-down in n line steps (a paste landing line by line).
export const wipe = (sel, at, n) => `    tl.fromTo("${sel}", { clipPath: "inset(0% 0% 100% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: ${r3(Math.max(0.08, n * 0.085))}, ease: "steps(${n})" }, ${r3(at)});`;
// Sweep the orange band across a <mark> (works across line breaks) and turn its text dark.
export const sweep = (sel, at, d = 0.5) => `    tl.fromTo("${sel}", { backgroundSize: "0% 88%", color: "#dcd8ce" }, { backgroundSize: "100% 88%", color: "#0d0d0c", duration: ${d}, ease: "power2.inOut" }, ${r3(at)});`;
// Grow a bar from the left.
export const grow = (sel, at, d = 0.8) => `    tl.fromTo("${sel}", { scaleX: 0, transformOrigin: "0 50%" }, { scaleX: 1, duration: ${d}, ease: "power3.out" }, ${r3(at)});`;
// Pop a chip or pill in.
export const pop = (sel, at) => `    tl.fromTo("${sel}", { opacity: 0, scale: 1.2 }, { opacity: 1, scale: 1, duration: 0.35, ease: "expo.out" }, ${r3(at)});`;
// Count a number up in an element (integers).
export const count = (sel, at, to, d = 0.9) => `    { const o = { v: 0 }, el = document.querySelector("${sel}"); tl.fromTo(o, { v: 0 }, { v: ${to}, duration: ${d}, ease: "power2.out", onUpdate: () => { el.textContent = Math.round(o.v); } }, ${r3(at)}); }`;

// ---------- his own footage inside the video (first used on 1110-slop) ----------
// clipTag(id, {src, crop, w, h, start, end}): a piece of this cut's own footage inside a scene, on exactly the scene's frames.
// src "screen" = raw/cut.mp4 (his screen), "cam" = raw/cam_cut.mp4 (his camera). crop = [x, y, w, h] in the 3840x2160 source.
// w x h = its size on the 1920 stage; tools/make_clips.py cuts the file from tools/clips.json (render_slices.py runs it,
// at twice the size for a 4K render). `footage`: the scene this clip is the whole picture of (fullFace, screenFull): its
// slice is built by ffmpeg straight from the cut, so the clip file is only made when asked for (make_clips.py --all).
// Animate a wrapper around it, never the video itself.
export const clips = [];
// Prepared writer copies share the project's assets. Keep generated previews local to each writer.
const clipDir = fs.existsSync(".writer.json") ? "writer-clips" : "assets/clips";
export function clipTag(id, { src = "screen", crop = [0, 0, 3840, 2160], w, h, start, end, style = "", footage: whole }) {
  const file = `${clipDir}/${id}.mp4`;
  clips.push({ id, src, crop, w, h, start: r3(mapT(start)), end: r3(mapT(end)), file, ...(whole ? { footage: whole } : {}) });
  return `<video id="${id}" class="clip" src="${file}" data-start="0" data-duration="${r3(mapT(end) - mapT(start))}" data-media-start="0" data-track-index="0" muted playsinline style="position:absolute;left:0;top:0;width:${w}px;height:${h}px;${style}"></video>`;
}
// A real screen in a dark card: a thin top bar naming the real site, and the footage (a clip or a still) under it.
export const SCREEN_CSS = `
.sc{position:absolute;background:#0d0d0c;box-shadow:0 0 0 1px #423f3b,0 40px 80px -30px rgba(0,0,0,.7);overflow:hidden}
.scb{position:absolute;left:0;top:0;right:0;height:44px;display:flex;align-items:center;gap:14px;padding:0 20px;border-bottom:1px dashed #423f3b;font:500 24px/1 "Geist Mono",monospace;color:#aaa69d;white-space:nowrap}
.scb i{display:block;width:10px;height:10px;background:#66635d}
.scb b{font-weight:500;color:#ebe8e0}
.scv{position:absolute;left:0;top:44px;overflow:hidden}
.scz{position:absolute;left:0;top:0}
.scz img{display:block;width:100%;height:100%}`;
// screenCard(id, start, end, opts) -> { css, html, tl(T) } for a scene: a real screen (clip of the cut, or a still) in a card.
//   src: "screen" (clip of raw/cut.mp4 on this scene's seconds) or an image path; crop: source box for a clip;
//   x, y: card position inside the wrap; w, h: the footage's size on stage (the card adds a 44 px bar on top);
//   bar: the bar's text (name the real site); push: [originX%, originY%, endScale] a move over the scene, only with a reason he could name (default: still);
//   enter: false when the previous scene showed the same card (a cut, no entrance).
export const CROP = { chrome: [0, 180, 3800, 1900], pane: [0, 304, 3840, 1740] };
export function screenCard(id, start, end, { src = "screen", crop = CROP.chrome, x = 0, y = 40, w = 1400, h = 700, bar = "", push = [50, 50, 1], enter = true }) {
  const media = src === "screen" ? clipTag(`${id}-v`, { src: "screen", crop, w, h, start, end }) : `<img src="${src}" alt="" style="display:block;width:${w}px;height:${h}px" />`;
  const html = `      <div class="sc" id="${id}-card" style="left:${x}px;top:${y}px;width:${w}px;height:${h + 44}px"><div class="scb"><i></i>${bar}</div><div class="scv" style="width:${w}px;height:${h}px"><div class="scz" id="${id}-z" style="width:${w}px;height:${h}px">${media}</div></div></div>`;
  const tl = (T) => [
    enter ? `    tl.fromTo("#${id}-card", { opacity: 0, y: 36, filter: "blur(12px)" }, { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.42, ease: "expo.out" }, 0.04);` : "",
    push[2] === 1 ? "" : `    tl.fromTo("#${id}-z", { scale: 1, transformOrigin: "${push[0]}% ${push[1]}%" }, { scale: ${push[2]}, duration: ${r3(mapT(end) - mapT(start))}, ease: "none" }, 0);`,
  ].filter(Boolean).join("\n");
  return { css: SCREEN_CSS, html, tl };
}
// ---------- a whole page, the part boxed, then in to it ([Chase] 2026-11-27) ----------
// Show the entire screen, "and then we zoom into the ... section so they understand where it is in context of the
// greater web page ... so they're not just like, 'Wait, where did he find that?'"
// locate(id, start, end, opts): a cut to the whole page, an orange box (and a short label) on the part, a hold, ONE eased
// move in, then nothing moves until `end`. It writes the scene and sets his window. Leave it out when the scene before
// already showed this page.
//   image: a page capture (capture_page.mjs, PNG or JPEG). It must stay sharp in the 4K final, so it is never shown larger
//          than one stage pixel per two of its own: too thin a capture stops the build and says how dense it has to be.
//   src:   instead of image, a still frame of his own recording. It cannot be made denser, so it may go to its own size at
//          1080p (twice as large as above, softer in 4K). From his 3840 px takes that is 2 times closer, and that is enough.
//   box:   [x, y, w, h] of the part, in pixels of that file. label: two or three words, or leave it out.
//   hold:  seconds on the whole page (default 1.8; or pass `at`, the second he names the part: the move starts there).
//   face:  his window. Left out, it stays where it is, or takes the first corner clear of the part in both views.
//   sides: false when the page is narrower than the frame and its left and right edges are not plain background (they are
//          carried on to the frame's edge, as a browser window does); it then stands on near-black.
export const WINDOW = { stag: [1400, 372, 472, 590], pipT: [1512, 48, 360, 450], pip: [1512, 582, 360, 450], pipL: [48, 582, 360, 450], inset: [1424, 500, 400, 500], cell: [1428, 411, 444, 555], mid: [1428, 305, 444, 555], right: [1344, 206, 480, 600], corner: [1566, 538, 258, 322], cornerUp: [1566, 488, 258, 322], left: [96, 206, 480, 600] };
export function imageSize(file) {
  const b = fs.readFileSync(file);
  if (b.length > 24 && b.readUInt32BE(0) === 0x89504e47) return [b.readUInt32BE(16), b.readUInt32BE(20)];
  if (b.length > 4 && b.readUInt16BE(0) === 0xffd8) for (let i = 2; i + 9 < b.length;) {
    if (b[i] !== 0xff) { i++; continue; }
    const m = b[i + 1];
    if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return [b.readUInt16BE(i + 7), b.readUInt16BE(i + 5)];
    i += m === 0xff ? 1 : m === 1 || (m >= 0xd0 && m <= 0xd8) ? 2 : 2 + b.readUInt16BE(i + 2);
  }
  throw new Error("not a PNG or JPEG: " + file);
}
// The two views of a page: whole { X, Y, s } and close { X, Y, s }, with the part clear of his window in both. Stage pixels.
// near: how many times larger a small part must get to count as a close-up. REAL: what every part needs, or nothing seems to move.
const REAL = 1.249;
export function locateViews({ size: [w, h], box: [bx, by, bw, bh], places, cap = 0.5, near = 2.199 }) {
  const PAD = 14, GAP = 28, SAFE = 48, limit = (v, lo, hi) => Math.max(lo, Math.min(hi, v)), half = (v) => Math.round(v * 2) / 2;
  // PAD of air round the part, less where the part sits at the frame's edge: the box always stays in the picture
  const edge = (v) => {
    const x = Math.max(8, v.X + bx * v.s - PAD), y = Math.max(8, v.Y + by * v.s - PAD);
    return [x, y, Math.min(1912, v.X + (bx + bw) * v.s + PAD) - x, Math.min(1072, v.Y + (by + bh) * v.s + PAD) - y];
  };
  const inside = (v) => v.X + bx * v.s >= 0 && v.X + (bx + bw) * v.s <= 1920 && v.Y + by * v.s >= 0 && v.Y + (by + bh) * v.s <= 1080;
  const clear = ([x, y, a, b], win) => !win || x + a + GAP <= win[0] || x >= win[0] + win[2] + GAP || y + b + GAP <= win[1] || y >= win[1] + win[3] + GAP;
  // whole: the page fills the frame's width, or its height when it is a tall page. A page taller than TALL times its width
  // would be a thread: it is shown TALL times as high as wide, from its top when the part is in that, else around the part.
  // A page a little short of the frame (up to a tenth) fills it and loses that much of one side, never the part's.
  const TALL = 2.2, fill0 = 1080 / h, wide = 1920 / w;
  const s0 = Math.min(cap, fill0 > wide && fill0 < wide * 1.1 ? fill0 : Math.min(wide, 1080 / Math.min(h, w * TALL)));
  const whole = { s: s0, X: w * s0 <= 1920.5 ? half((1920 - w * s0) / 2) : (bx + bw) * s0 + SAFE <= 1920 ? 0 : half(1920 - w * s0), Y: 0 };
  if (h * s0 > 1081 && (by + bh) * s0 > 1080 - SAFE) whole.Y = half(limit(540 - (by + bh / 2) * s0, 1080 - h * s0, 0));
  let far = 0;
  for (const place of places) {
    const win = WINDOW[place];
    if (!clear(edge(whole), win)) continue;
    // the frame's free rectangles beside, above and below his window
    const rects = (win ? [[SAFE, SAFE, win[0] - GAP, 1080 - SAFE], [win[0] + win[2] + GAP, SAFE, 1920 - SAFE, 1080 - SAFE], [SAFE, SAFE, 1920 - SAFE, win[1] - GAP], [SAFE, win[1] + win[3] + GAP, 1920 - SAFE, 1080 - SAFE]] : [[SAFE, SAFE, 1920 - SAFE, 1080 - SAFE]])
      .filter(([a, b, c, d]) => c - a > 300 && d - b > 200);
    let best = null;
    for (const [a, b, c, d] of rects) {
      const fit = Math.min((c - a - 2 * PAD) * 0.94 / bw, (d - b - 2 * PAD) * 0.94 / bh);
      const want = Math.min(fit, s0 * 3.6), s = Math.min(want, cap);   // a small part keeps some of the page around it
      // The page never leaves the frame: no gap over its top, and none beside or under it where it is large enough to fill.
      let X = (a + c) / 2 - (bx + bw / 2) * s, Y = Math.min(0, (b + d) / 2 - (by + bh / 2) * s);
      if (w * s >= 1920) X = limit(X, 1920 - w * s, 0);
      if (h * s >= 1080) Y = Math.max(Y, 1080 - h * s);
      const close = { s, X: half(X), Y: half(Y) }, e = edge(close);
      if (!inside(close) || !clear(e, win)) continue;
      const fill = Math.max(bw * s / (c - a), bh * s / (d - b));
      if (!best || s > best.close.s + 1e-6) best = { close, fill };
    }
    if (!best) continue;
    // close means close: visibly larger than on the whole page, and then either most of the free room one way, or `near` times larger
    const zoom = best.close.s / s0;
    if (zoom < REAL || (best.fill < 0.579 && zoom < near)) { far = Math.max(far, zoom); continue; }
    return { place, whole, close: best.close, ring: edge(whole), ringClose: edge(best.close), win };
  }
  return { far };
}
export function locate(id, start, end, { image, src, box, label = "", hold = 1.8, at: when, move = 0.9, face: place, sides = true, bg = "#0d0d0c" }) {
  const file = image || src, stop = (why) => { throw new Error(`locate ${id}: ${why}`); };
  if (!file || (image && src)) stop("give image (a page capture) or src (a frame of his recording)");
  if (!fs.existsSync(file)) stop("no file " + file);
  const size = imageSize(file), [w, h] = size;
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite) || box[2] < 8 || box[3] < 8) stop("box is [x, y, w, h] in pixels of " + file);
  if (box[0] < 0 || box[1] < 0 || box[0] + box[2] > w || box[1] + box[3] > h) stop(`the box ${box.join(", ")} is outside ${file} (${w} x ${h})`);
  if (label.length > 28) stop("a label is two or three words");
  if (place && place !== "off" && !WINDOW[place]) stop("no window place " + place);
  const D = mapT(end) - mapT(start), go = r3(when === undefined ? hold : mapT(when) - mapT(start));
  if (go < 1) stop(`the whole page is up for ${go} s: give the eye at least 1 s before the move`);
  if (D < go + move + 0.8) stop(`${r3(D)} s is too short for ${go} s of the page, a ${move} s move and a look at the part: at least ${r3(go + move + 0.8)} s`);
  const last = faces.length ? faces[faces.length - 1].place : "off";
  const places = place ? [place] : [...new Set([last === "off" ? "pip" : last, "pip", "pipL", "pipT"])];
  const views = (over, times = 1) => locateViews({ size, box, places, near: image ? 2.199 : 1.75, ...over, cap: (image ? 0.5 : 1) * times });
  const v = views();
  if (!v.place) {
    // Would more pixels do it? The same page at k times the density is the same picture with k times the room to go in.
    let k = 0;
    if (v.far) for (let i = 11; i <= 120 && !k; i++) if (views({}, i / 10 * (image ? 0.99 : 1)).place) k = i / 10;
    // a larger box only helps where the picture can still come closer at all
    const around = v.far >= REAL ? ", or box more of what is around the part" : "", W = Math.ceil(w * k), most = Math.max(w, h) * k > 16384;
    if (k && src) stop(`in a frame ${w} px wide the part gets only ${v.far.toFixed(1)} times larger than on the whole picture before it blurs. Take the frame from ${W <= 3840 ? `the 4K recording (3840 px wide; it needs ${W})` : `a wider recording (it needs ${W} px)`}${around}`);
    if (k && most) stop(`the part is too small for a sharp close-up in 4K: the capture would have to be ${W} px wide, more than a browser can save. Capture a smaller piece of the page with --clip${around}`);
    if (k) stop(`${file} is ${w} px wide, too thin for a sharp close-up of this part in 4K. Capture it ${k} times as dense (a --dsf 3 capture needs --dsf ${Math.ceil(3 * k)})${around}`);
    if (!views({ places: ["off"] }, 12).place) stop("the part is most of the picture already, so a close-up would look the same. Box a smaller part, or show the page without locate()");
    const others = [...Object.keys(WINDOW), "off"].filter((p) => views({ places: [p] }).place);
    stop(`his window (${places.join(", ")}) would cover the part or leave no room to come closer. ${others.length ? "Clear places: " + others.join(", ") : "Box a smaller part"}`);
  }
  face(start, v.place, 0);
  const { whole: A, close: B, ring: P, ringClose: Q } = v, LINE = 6, wideL = Math.ceil(4000 / A.s / 2);
  // One curve for the page and the box, so the box never slides off the part. It is even to the eye: a zoom of k times
  // spends equal time on each doubling, eased in and out.
  const k = r3(Math.max(1.0001, B.s / A.s));
  const ease = `(p) => (Math.pow(${k}, p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2) - 1) / ${r3(k - 1) || 0.0001}`;
  const go1 = (sel, from, to) => `    tl.fromTo("#${id}-${sel}", { ${from}, transformOrigin: "0 0", force3D: false }, { ${to}, duration: ${move}, ease: zoom, immediateRender: true }, ${go});`;
  const n = (x) => Math.round(x * 1e5) / 1e5;
  const bar = (sel, [x, y, a, b], [x2, y2, a2, b2], flat) => go1(sel, `x: ${n(x)}, y: ${n(y)}, ${flat ? "scaleX" : "scaleY"}: ${n((flat ? a : b) / 100)}`, `x: ${n(x2)}, y: ${n(y2)}, ${flat ? "scaleX" : "scaleY"}: ${n((flat ? a2 : b2) / 100)}`);
  const side = ([x, y, a, b]) => ({ t: [x - LINE, y - LINE, a + 2 * LINE, LINE], b: [x - LINE, y + b, a + 2 * LINE, LINE], l: [x - LINE, y, LINE, b], r: [x + a, y, LINE, b] });
  const s1 = side(P), s2 = side(Q);
  // the label stands on the box, or under it when there is no room, inside the frame and off his window
  const LH = 56, lw = Math.round(label.length * 20.4 + 40), over = P[1] - LINE - LH >= 8;
  const ly = over ? P[1] - LINE - LH : P[1] + P[3] + LINE, hit = v.win && ly + LH > v.win[1] - 12 && ly < v.win[1] + v.win[3] + 12;
  let lx = Math.max(8, Math.min(P[0] - LINE, 1912 - lw));
  if (hit && lx + lw > v.win[0] - 12 && lx < v.win[0] + v.win[2] + 12) lx = Math.max(8, Math.min(P[0] + P[2] + LINE - lw, v.win[0] - 12 - lw));
  const css = `.lbg{position:absolute;left:0;top:0;width:1920px;height:1080px;background:${bg};overflow:hidden}
.lz{position:absolute;left:0;top:0;width:${w}px;height:${h}px}
.lz img{position:absolute;left:0;top:0;width:${w}px;height:${h}px;display:block}
.lx{position:absolute;left:${-wideL}px;top:0;width:${w + 2 * wideL}px;height:${h + wideL}px;box-sizing:border-box;border-style:solid;border-color:transparent;border-width:0 ${wideL}px ${wideL}px ${wideL}px;border-image:url("${file}") 0 2 2 2 stretch}
.ld{position:absolute;left:${n((P[0] - A.X) / A.s)}px;top:${n((P[1] - A.Y) / A.s)}px;width:${n(P[2] / A.s)}px;height:${n(P[3] / A.s)}px;box-shadow:0 0 0 ${2 * wideL + Math.max(w, h)}px rgba(13,13,12,.36)}
.lr{position:absolute;left:0;top:0;background:#ff6a3d}
.lt{position:absolute;left:${r(lx)}px;top:${r(ly)}px;width:${lw}px;height:${LH}px;background:#ff6a3d;color:#0d0d0c;font:600 34px/${LH}px "Geist Mono",monospace;text-align:center;white-space:nowrap}`;
  const html = `      <div class="lbg"><div class="lz" id="${id}-z" data-layout-allow-overflow>${sides ? `<div class="lx" data-layout-ignore></div>` : ""}<img src="${file}" alt="" /><div class="ld" id="${id}-d" data-layout-ignore></div></div></div>
      <div id="${id}-box" data-layout-ignore>${["t", "b", "l", "r"].map((e) => `<i class="lr" id="${id}-${e}" style="width:${"tb".includes(e) ? 100 : LINE}px;height:${"tb".includes(e) ? LINE : 100}px"></i>`).join("")}</div>${label ? `
      <div class="lt" id="${id}-label" data-layout-allow-overlap>${label}</div>` : ""}`;
  scene(id, start, end, { wrap: FULLW, exit: false, css, html, tl: () => [
    `    const zoom = ${ease};`,
    go1("z", `x: ${A.X}, y: ${A.Y}, scale: ${n(A.s)}`, `x: ${B.X}, y: ${B.Y}, scale: ${n(B.s)}`),
    ...["t", "b", "l", "r"].map((e) => bar(e, s1[e], s2[e], "tb".includes(e))),
    show(`#${id}-box`, 0.3, 0.14), show(`#${id}-d`, 0.3, 0.3),
    ...(label ? [show(`#${id}-label`, 0.42, 0.14), `    tl.fromTo("#${id}-label", { opacity: 1 }, { opacity: 0, duration: 0.16, ease: "none", immediateRender: false }, ${go});`] : []),
    `    tl.fromTo("#${id}-d", { opacity: 1 }, { opacity: 0, duration: ${r3(move * 0.6)}, ease: "power1.inOut", immediateRender: false }, ${r3(go + move * 0.4)});`,
  ].join("\n") });
  return { place: v.place, whole: A, close: B };
}
// The whole stage is his camera: use with face(start, "off") and bring the window back after.
// footage[id]: scenes that are only his footage (plus, for a screen, the face window). build.mjs passes this to
// tools/slices.json so render_slices.py can build such a slice with ffmpeg on the GPU instead of the browser.
export const footage = {};
export function fullFace(id, start, end) {
  footage[id] = { src: "cam", crop: [0, 0, 3840, 2160], h: 1080 };
  scene(id, start, end, { wrap: "left:0;top:0;width:1920px;height:1080px", css: "", html: "      " + clipTag(`${id}-v`, { src: "cam", crop: [0, 0, 3840, 2160], w: 1920, h: 1080, start, end, footage: id }), tl: () => "", exit: false });
}

// ---------- a still layout with his footage in it: the fast route for a designed scene ([Chase] 2026-11-13) ----------
// "in those scenarios where it's just a still, we totally should be using this faster GPU". A scene in which nothing
// moves except his footage inside one rounded rectangle (1113-nod: the Nod app in a card on n8n's page) is built by
// ffmpeg on the GPU, not by the browser: 65 s against 403 s on that video. Two calls beside the scene() itself:
//   const page = cardPage(css, html)     the scene's page WITHOUT his footage, written once to cards/<hash>.html. Give it
//                                        the same css and html the scene has (unscoped), with the card's box left empty.
//   cardFootage(id, a, { crop, page, x, y, w, h, r, from })   marks scene `id` as footage in that card: crop = the box
//                                        of the recording, x/y/w/h/r = the card on the 1920x1080 stage and its corner
//                                        radius, from = the second of the cut its footage starts at (default: a).
// The scene must still exist (scene(), with clipTag(..., { footage: id }) in the card) for stills, the storyboard and
// `hyperframes check`. Rules: no timeline lines in that scene, the face window must not move during it, and w:h must
// equal the crop's. Anything that animates stays a normal scene and goes through the browser.
// Face place "stag" (1400, 372, 472 x 590) is the large raised window that overlaps such a card's right edge.
export function cardPage(css, html) {
  const doc = `<!doctype html><meta charset="utf8"><base href="../"><style>*{margin:0;padding:0;box-sizing:border-box}html,body{width:1920px;height:1080px;overflow:hidden}${FONTS}${css}</style>${html}`;
  const file = `cards/${crypto.createHash("sha1").update(doc).digest("hex").slice(0, 10)}.html`;
  fs.mkdirSync("cards", { recursive: true });
  put(file, doc);
  return file;
}
export function cardFootage(id, a, { src = "screen", crop, page, x, y, w, h, r = 0, from = a }) {
  footage[id] = { src, crop, h: 1080, card: { html: page, x, y, w, h, r }, ...(from !== a ? { t0: r3(mapT(from)) } : {}) };
}

// ---------- the base of a long-form video ([Chase] 2026-11-11: "a lot of this should just be like my face and then the screen") ----------
// Two base shots with hard cuts, no moves: his camera full frame, and his screen full frame with his face in a corner.
export const FULLW = "left:0;top:0;width:1920px;height:1080px";
export const SCR = [121, 68, 3598, 2024];          // a 16:9 window of the recorded screen: fills the frame, no bands
export const SCR_R = [242, 68, 3598, 2024];        // the same, kept flush to the right edge (the tweak bar lives there; so does a browser's scrollbar: then end it before that)
// screenFull: the screen fills the frame (1920 wide, 4 px bands top and bottom on near-black). crop is static.
export function screenFull(id, start, end, { crop = SCR } = {}) {
  const h = Math.round(1920 * crop[3] / crop[2] / 2) * 2, y = Math.round((1080 - h) / 2);
  footage[id] = { src: "screen", crop, h };
  scene(id, start, end, { wrap: FULLW, exit: false,
    css: `.bg{position:absolute;left:0;top:0;width:1920px;height:1080px;background:#0d0d0c}
.v{position:absolute;left:0;top:${y}px;width:1920px;height:${h}px;overflow:hidden}`,
    html: `      <div class="bg"></div><div class="v">${clipTag(`${id}-v`, { src: "screen", crop, w: 1920, h, start, end, footage: id })}</div>`, tl: () => "" });
}
// shots(prefix, end, [[start, kind, opts], ...]): tiles [first start, end] with base shots and sets the face window for each.
//   "face"   his camera full frame, window off
//   "screen" his screen full frame, window in a corner (opts.face: "pip" bottom right, "pipL" bottom left; opts.crop)
//   "skip"   a graphic scene written by hand covers this stretch (it sets its own face place)
// A long shot is divided into pieces of SLICE seconds at most, on tenths of a second (same footage on both sides, so
// the division cannot be seen): each scene is one render slice, and a short slice is what makes a note cheap.
// Shot scenes are named by their start time in tenths of a second, so adding a shot never renames the ones after it.
const SLICE = 22;
export function shots(prefix, end, list) {
  list.forEach(([start, kind, opts = {}], i) => {
    const stop = i + 1 < list.length ? list[i + 1][0] : end;
    if (kind !== "face" && kind !== "screen") return;
    const n = Math.ceil((stop - start) / SLICE);
    const cuts = [start, ...Array.from({ length: n - 1 }, (_, j) => Math.round((start + ((j + 1) * (stop - start)) / n) * 10) / 10), stop];
    for (let k = 0; k + 1 < cuts.length; k++) {
      const a = cuts[k], b = cuts[k + 1], id = `${prefix}-${Math.round(a * 10)}`;
      if (kind === "face") { face(a, "off", 0); fullFace(id, a, b); }
      else { face(a, opts.face || "pip", 0); screenFull(id, a, b, opts); }
    }
  });
}
