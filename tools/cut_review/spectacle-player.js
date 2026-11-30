/* The beats player's opening show (about 7.8 s), played the first time a project's picture opens.

   It runs inside the player itself, in the player's own layout, fonts and colours, so nothing ever switches:
   the page clears to its own background, and the work happens in the player's own columns —
     video column   the monitor: his raw camera while the take is read, the cut being pulled, then the finished short
     beat column    edit_plan.py, the agent code
     right rail     the execution log
     bottom dock    grows into a multi-track timeline: captions, beats, cuts, pauses, camera, voice
   Agent chips do the take's real edit there (words onto captions, retakes and pauses marked then yanked out, clips
   rippled and stapled, beats painted). Then the dock folds back down, its beats track becoming the player's strip,
   and the real page is revealed piece by piece: each beat row and strip cell appears as its agent delivers it, then
   the rail, the video and the rest. The last thing on screen is the page itself, not a picture of it.

   Spectacle.grab / grabRender      camera frames and frames of the finished short, in the background
   Spectacle.build({...})           the model (words, keeps, drops, peaks, beats, targets: () => the page's layout)
   Spectacle.play(model)            plays it; mount / seek(t) / unmount draw single frames (capture_spectacle.py)
   The picture is a pure function of t. */
(function () {
'use strict';
const DUR = 7.8;
const cl = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), seg = (t, a, b) => cl((t - a) / (b - a)), lerp = (a, b, x) => a + (b - a) * x;
const eo3 = x => 1 - Math.pow(1 - x, 3), ei3 = x => x * x * x, eio = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
const fmt = t => { t = Math.max(0, t); const m = Math.floor(t / 60); return m + ':' + (t - m * 60).toFixed(1).padStart(4, '0'); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const once = (el, ev, ms = 8000) => new Promise(r => { let done = false; const f = () => { if (done) return; done = true; el.removeEventListener(ev, f); r(); }; el.addEventListener(ev, f); setTimeout(f, ms); });
function rnd(seed) { let s = (seed >>> 0) || 1; return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return ((s >>> 0) % 1000003) / 1000003; }; }
const rgb = s => { s = String(s); const h = /^#([0-9a-f]{6})$/i.exec(s); if (h) return [0, 2, 4].map(i => parseInt(h[1].slice(i, i + 2), 16)); return (s.match(/\d+(\.\d+)?/g) || [0, 0, 0]).slice(0, 3).map(Number); };
const css = (a, al = 1) => `rgba(${a[0]},${a[1]},${a[2]},${al})`;
const mixc = (a, b, p) => [lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)].map(Math.round);
const CHIP = {cyan: '#2fc6d4', red: '#ff4d5e', amber: '#f2a93b', purple: '#9b7bff', green: '#35c47a', yellow: '#f5c518', pink: '#ff5cc8'};
const BEAT = ['#2fc6d4', '#ff5cc8', '#4fcf86', '#f2a93b', '#8f7dff', '#ff7f50', '#4aa8ff', '#d4d82f', '#2fd6a6', '#ff6b8f'];

/* ---- timing (seconds) ---- */
const EXPAND = [.15, .75], SCAN = [.45, 2.0], PULL0 = 2.05, RIP0 = 3.0, BEAT0 = 3.75, PLAY = [3.9, 6.15], COLLAPSE = [5.7, 6.6];
const CELLS = [6.5, 6.75], REVEAL = {head: [4.0, 4.2], rail: [6.55, 7.0], stage: [6.8, 7.2], dock: [6.75, 7.15], col: [6.95, 7.45], pill: [6.9, 7.3]};

/* ---- camera frames and frames of the finished short, grabbed coarse-to-fine so the show can start early ---- */
const thumbs = {list: [], step: 1, n: 0, done: false, started: false}, rthumbs = {list: [], step: 1, n: 0, done: false, started: false, exact: null, vt: 0};
const coarse = n => { const o = [], seen = new Set(); for (let st = 1 << Math.ceil(Math.log2(n)); st >= 1; st >>= 1) for (let i = 0; i < n; i += st) if (!seen.has(i)) { seen.add(i); o.push(i); } return o; };
async function grab(vtOf, dur) {
  if (thumbs.started) return; thumbs.started = true;
  const v = document.createElement('video'); v.muted = true; v.preload = 'auto'; v.playsInline = true;
  const n = Math.max(12, Math.min(110, Math.ceil(dur / 1.8))); thumbs.n = n; thumbs.step = dur / n;
  for (const i of coarse(n)) {
    const ts = (i + .5) * thumbs.step; let m;
    for (let k = 0; ; k++) { m = vtOf(ts); if (m && m.ready) break; if (k > 600) { thumbs.done = true; return; } await sleep(500); }
    try {
      if (v.dataset.src !== m.src) { v.src = m.src; v.dataset.src = m.src; await once(v, 'loadeddata'); }
      v.currentTime = Math.max(0, Math.min(m.t, (v.duration || 1e9) - .05)); await once(v, 'seeked', 3000);
      const c = document.createElement('canvas'); c.width = 384; c.height = 216; c.getContext('2d').drawImage(v, 0, 0, 384, 216); thumbs.list[i] = c;
    } catch (e) {}
  }
  v.removeAttribute('src'); v.load(); thumbs.done = true;
}
async function grabRender(src, dur, vt) {
  if (rthumbs.started || !src || !dur) return; rthumbs.started = true; rthumbs.vt = vt || 0;
  const v = document.createElement('video'); v.muted = true; v.preload = 'auto'; v.playsInline = true; v.src = src; await once(v, 'loadeddata');
  const wide = v.videoWidth > v.videoHeight, RW = wide ? 640 : 360, RH = wide ? 360 : 640;   // a long-form render is 16:9
  const shot = async t => { v.currentTime = Math.max(0, Math.min(t, dur - .03)); await once(v, 'seeked', 3000); const c = document.createElement('canvas'); c.width = RW; c.height = RH; c.getContext('2d').drawImage(v, 0, 0, RW, RH); return c; };
  try { rthumbs.exact = await shot(rthumbs.vt); } catch (e) {}                 // the very frame the player shows when the show ends
  const n = Math.max(8, Math.min(48, Math.ceil(dur / 2.2))); rthumbs.n = n; rthumbs.step = dur / n;
  for (const i of coarse(n)) { try { rthumbs.list[i] = await shot((i + .5) * rthumbs.step); } catch (e) {} }
  v.removeAttribute('src'); v.load(); rthumbs.done = true;
}
const near = (T, t) => { if (!T.n) return null; const i = cl(Math.round(t / T.step - .5), 0, T.n - 1); for (let d = 0; d < T.n; d++) for (const j of [i - d, i + d]) if (T.list[j]) return T.list[j]; return null; };
const thumbAt = ts => near(thumbs, ts), rthumbAt = c => near(rthumbs, c);
async function whenThumbs(ms, enough) {
  const t0 = Date.now(), have = () => thumbs.list.filter(Boolean).length;
  while (!thumbs.done && !(enough && have() >= enough) && Date.now() - t0 < ms) await sleep(150);
  while (!enough && rthumbs.started && !rthumbs.done && Date.now() - t0 < ms) await sleep(150);
}

/* ---- the model: this take's edit ---- */
function why(r) { const l = (r || '').toLowerCase(); return /rule 4|retake|\btake\b/.test(l) ? 'retake' : /false start/.test(l) ? 'false start' : /filler|\bum\b|\buh\b/.test(l) ? 'filler' : /repeat/.test(l) ? 'repeat' : 'drop'; }
function quote(r, ws) { let q = ((r || '').match(/'([^']{3,})'/) || [])[1] || ws.slice(0, 5).map(w => w.t).join(' '); q = q.replace(/[,.;:]+$/, ''); return q.length > 26 ? q.slice(0, 25).trim() + '…' : q; }
function build(o) {
  const fps = o.fps, D = o.frames / fps, keeps = o.keeps.map(k => [k[0] / fps, k[1] / fps]);
  const inK = t => keeps.findIndex(k => k[0] <= t && t < k[1]);
  const words = o.words.map((w, i) => ({i, t: w[0], s: w[1], e: w[2], k: inK((w[1] + w[2]) / 2)})); words.forEach(w => { w.kept = w.k >= 0; });
  const R = (o.drops && o.drops.reasons) || {}, drops = [];
  for (const [a, b] of (o.drops && o.drops.words) || []) {
    if (!words[a] || !words[b]) continue; const ws = words.slice(a, b + 1);
    if (ws.some(w => !w.kept)) drops.push({a, b, s: words[a].s, e: words[b].e, why: why(R[`${a}-${b}`]), q: quote(R[`${a}-${b}`], ws)});
  }
  const kStart = []; let acc = 0; keeps.forEach(([a, b]) => { kStart.push(acc); acc += b - a; }); const cutDur = acc;
  const tScan = ts => SCAN[0] + (SCAN[1] - SCAN[0]) * ts / D;
  const rem = []; let x = 0; for (const [a, b] of keeps) { if (a - x > .05) rem.push([x, a]); x = b; } if (D - x > .05) rem.push([x, D]);
  const removed = rem.map(([s, e], i) => { const d = drops.find(d => d.s < e && d.e > s), ws = words.filter(w => !w.kept && w.s < e && w.e > s);
    return {i, s, e, kind: d ? 'drop' : ws.length ? 'trim' : 'pause', d, mark: tScan(s) + .1, grab: PULL0 + i * Math.min(.06, .6 / Math.max(1, rem.length))}; });
  const caps = []; let cur = null;
  words.forEach(w => { const brk = !cur || cur.kept !== w.kept || cur.k !== w.k || cur.ws.length >= 5 || w.s - cur.e > .6;
    if (brk) { cur = {kept: w.kept, k: w.k, ws: [], s: w.s, e: w.e}; caps.push(cur); } cur.ws.push(w); cur.e = w.e; if (/[.?!]$/.test(w.t)) cur = null; });
  caps.forEach(c => { c.text = c.ws.map(w => w.t).join(' '); c.r = c.kept ? null : removed.find(r => r.s <= c.s + .01 && c.e <= r.e + .01) || null; c.land = tScan(c.s) + .45; });
  const beats = (o.beats || []).map((b, i) => ({id: b.id || 'b' + String(i + 1).padStart(2, '0'), c0: b.start, c1: Math.min(b.end, cutDur), script: b.script || ''}));
  const st = Math.min(.07, 1.4 / Math.max(1, beats.length));
  beats.forEach((b, i) => { b.i = i; b.col = BEAT[i % BEAT.length]; b.t = BEAT0 + i * st; b.land = b.t + .3; b.row = b.land + .3; b.q = b.script.split(/\s+/).slice(0, 4).join(' ').replace(/[,.]$/, ''); });
  const rs = Math.min(.04, .9 / Math.max(1, keeps.length));   // a long-form has many more clips: the ripple keeps its length
  const c2s = c => { for (let k = keeps.length - 1; k >= 0; k--) if (c >= kStart[k]) return keeps[k][0] + (c - kStart[k]); return 0; };
  caps.forEach(c => { if (!c.kept) return; const cc = kStart[c.k] + (c.s - keeps[c.k][0]); c.cc = cc; c.beat = beats.find(b => cc >= b.c0 && cc < b.c1) || beats[beats.length - 1]; c.sync = PLAY[0] + cc / cutDur * (PLAY[1] - PLAY[0]) + .4; });
  return {id: o.id || '', fps, D, keeps, kStart, cutDur, words, drops, removed, caps, beats, c2s, tScan, peaks: o.peaks || new Uint8Array(0),
    clock: o.clock || Date.now(), targets: o.targets, dur: DUR, ripT: k => [RIP0 + k * rs, RIP0 + k * rs + .5]};
}

/* ---- the page's own layout, measured when the show mounts ---- */
let M = null, L = null;
const TRH = {hdr: 22, ruler: 20, cap: 24, beat: 26, cut: 20, pause: 16, v1: 150, a1: 64, gap: 6};
function measure() {
  const T = M.targets(); const W = innerWidth, H = innerHeight;
  const bg = rgb(T.colors.bg), text = rgb(T.colors.text), light = (bg[0] + bg[1] + bg[2]) / 3 > 128;
  const need = TRH.hdr + TRH.ruler + TRH.cap + TRH.beat + TRH.cut + TRH.pause + TRH.v1 + TRH.a1 + 6 * TRH.gap + 18;
  const Lx = {W, H, T, bg, text, light, line: rgb(T.colors.line), dim: rgb(T.colors.dim || (light ? 'rgb(110,122,134)' : 'rgb(140,150,160)')),
    sans: T.fonts?.sans || 'system-ui, sans-serif', mono: T.fonts?.mono || 'ui-monospace, Consolas, monospace',
    top: T.header ? T.header.y + T.header.h : 0, expTop: Math.round(Math.max(H * .45, H - need)), pageTop: T.dock.y,
    TX0: T.tl.x, TW: T.tl.w};
  Lx.syn = light ? {com: '#8a97a3', str: '#24883a', kw: '#7b46d3', num: '#c0621a', fn: '#137aa6', txt: css(text)} : {com: '#4f6170', str: '#9be38f', kw: '#c49bff', num: '#ffb46b', fn: '#6fd3ff', txt: css(text)};
  return Lx;
}
const dockTop = t => lerp(lerp(L.pageTop, L.expTop, eio(seg(t, EXPAND[0], EXPAND[1]))), L.pageTop, eio(seg(t, COLLAPSE[0], COLLAPSE[1])));
function tracks(top) {
  const r = {hdr: top + 4}; let y = top + TRH.hdr + TRH.ruler + 6; r.ruler = top + TRH.hdr + 16;
  for (const k of ['cap', 'beat', 'cut', 'pause', 'v1', 'a1']) { r[k] = {y, h: TRH[k]}; y += TRH[k] + TRH.gap; }
  return r;
}
const mapS = ts => L.TX0 + ts / M.D * L.TW, mapC = c => L.TX0 + c / M.cutDur * L.TW;
function keepX(k, t) { const [a, b] = M.keeps[k], [r0, r1] = M.ripT(k), p = eio(seg(t, r0, r1)); return [lerp(mapS(a), mapC(M.kStart[k]), p), lerp(mapS(b), mapC(M.kStart[k] + b - a), p)]; }
function xAt(ts, t) { const k = M.keeps.findIndex(kk => kk[0] <= ts && ts <= kk[1]); if (k < 0) return mapS(ts); const [x0, x1] = keepX(k, t), [a, b] = M.keeps[k]; return lerp(x0, x1, (ts - a) / (b - a)); }
function pullXf(r, t, TR) {
  const g = r.grab + .32, lift = eo3(seg(t, g, g + .1)), q = ei3(seg(t, g + .1, g + .7)), x0 = mapS(r.s), x1 = mapS(r.e), cx = (x0 + x1) / 2;
  return {cx, cy: TR.cut.y, dx: ((r.i % 2 ? -1 : 1) * 90 + (cx < L.W / 2 ? 120 : -120)) * q, dy: -12 * lift - (L.H * .75) * q, rot: (r.i % 2 ? -1 : 1) * .3 * q, sc: 1 - .45 * q, a: 1 - seg(t, g + .45, g + .7), on: t >= g, x0, x1};
}
const xfPt = (f, x, y) => { const c = Math.cos(f.rot), s = Math.sin(f.rot), X = (x - f.cx) * f.sc, Y = (y - f.cy) * f.sc; return [f.cx + f.dx + X * c - Y * s, f.cy + f.dy + X * s + Y * c]; };

/* ---- the code in the beat column, the log in the rail ---- */
function codeLines() {
  const A = [], add = (s, id) => A.push({s, id}), np = M.removed.filter(r => r.kind !== 'drop').length;
  add('from claude_edit import session, cut, beats'); add('');
  add(`take  = session("${M.id}")      # ${fmt(M.D)} · ${M.words.length} words`, 'take'); add('words = take.transcript()', 'words'); add('');
  add('# retakes and false starts'); M.drops.slice(0, 6).forEach((d, i) => add(`cut.drop(words[${d.a}:${d.b + 1}], "${d.why}")`, 'drop' + i));
  if (M.drops.length > 6) add(`# … ${M.drops.length - 6} more`);
  add(`cut.close_pauses(min=0.3)         # ${np} pauses`, 'pause'); add('');
  add('for clip in cut.removed():', 'pull'); add('    clip.lift().pull()', 'pull2');
  add(`cut.ripple()                      # ${M.keeps.length} clips`, 'ripple'); add(`cut.join_all()                    # ${M.keeps.length - 1} joins`, 'join'); add('');
  add(`parts = beats.load("beats.json")  # ${M.beats.length} beats`, 'split'); add('for b in parts:', 'plan'); add('    review.add_row(b)', 'plan2');
  return A;
}
function codeActive(id) {
  const d = /^drop(\d+)$/.exec(id || '');
  if (d) { const r = M.removed.find(r => r.d === M.drops[+d[1]]); return r ? [r.mark - .4, r.mark + .2] : null; }
  return {take: [.3, .6], words: [.45, SCAN[1]], pause: [.7, SCAN[1]], pull: [PULL0 - .1, RIP0], pull2: [PULL0, RIP0 + .1], ripple: [RIP0 - .05, RIP0 + .8], join: [RIP0 + .2, RIP0 + 1.0], split: [BEAT0 - .1, BEAT0 + .4], plan: [BEAT0 + .2, 6], plan2: [BEAT0 + .3, 6]}[id] || null;
}
const CLH = 21, codeTop = () => L.T.col.y + 44, codeY = id => codeTop() + Math.max(0, L.code.findIndex(l => l.id === id)) * CLH + 8;
const codeEnd = id => { const l = L.code.find(l => l.id === id); return L.T.col.x + 64 + Math.min(L.T.col.w - 120, (l ? l.s.replace(/\s+#.*$/, '').length : 20) * 8.2); };
function hl(s) { const out = [], re = /(#.*$)|("[^"]*")|(\b(?:from|import|for|in)\b)|(\b\d+(?:\.\d+)?\b)|(\b[a-z_]+(?=\())|([^#"\w]+|\w+)/g; let m;
  while ((m = re.exec(s))) out.push([m[0], m[1] ? L.syn.com : m[2] ? L.syn.str : m[3] ? L.syn.kw : m[4] ? L.syn.num : m[5] ? L.syn.fn : L.syn.txt]); return out; }
function logLines() {
  const A = [], add = (t, s, col) => A.push({t, s, col: col || css(L.dim)});
  add(.35, `session ${M.id} · ${fmt(M.D)} · ${M.words.length} words`, css(L.text)); add(.5, 'transcript loaded · reading', CHIP.cyan);
  M.removed.forEach(r => add(r.mark, r.kind === 'drop' ? `drop ${r.d.why} −${(r.e - r.s).toFixed(1)}s "${r.d.q}"` : `${r.kind} −${(r.e - r.s).toFixed(1)}s @ ${fmt(r.s)}`, r.kind === 'drop' ? CHIP.red : CHIP.amber));
  M.removed.forEach(r => add(r.grab + .35, `pull cut_${String(r.i + 1).padStart(2, '0')} ${(r.e - r.s).toFixed(1)}s`));
  add(RIP0, `ripple ${M.keeps.length} clips → ${fmt(M.cutDur)}`, CHIP.cyan);
  for (let k = 1; k < M.keeps.length; k++) add(M.ripT(k)[1], `join c${String(k).padStart(2, '0')}|c${String(k + 1).padStart(2, '0')} @ ${fmt(M.kStart[k])}`);
  add(BEAT0 - .05, `load ${M.beats.length} beats`, css(L.text));
  M.beats.forEach(b => add(b.land, `${b.id} ${fmt(b.c0)}–${fmt(b.c1)} "${b.q}"`, b.col));
  add(COLLAPSE[0], 'beats ready for review', CHIP.green);
  return A.sort((a, b) => a.t - b.t);
}

/* ---- the agents ---- */
function agents() {
  const A = [], g = rnd(11), V = L.T.video, monSub = () => [V.x + V.w / 2 + (g() - .5) * V.w * .6, V.y + V.h * .82];
  const trk = t => tracks(dockTop(t)), pick = (a, n) => a.length <= n ? a : a.filter((_, i) => i % Math.ceil(a.length / n) === 0);   // a long-form has ~10x the words
  pick(M.caps, 130).forEach(c => A.push({t0: c.land - .45, t1: c.land, hold: .1, from: monSub(), to: t => [xAt((c.s + c.e) / 2, t), trk(t).cap.y + TRH.cap / 2], label: c.ws.slice(0, 2).map(w => w.t).join(' ').slice(0, 14), col: c.kept ? CHIP.purple : '#d0506a', small: 1, arc: (g() - .5) * 120}));
  M.removed.forEach(r => {
    const id = r.kind === 'drop' ? 'drop' + M.drops.indexOf(r.d) : 'pause', lab = r.kind === 'drop' ? `drop("${r.d.why}")` : `${r.kind} −${(r.e - r.s).toFixed(1)}s`;
    A.push({t0: r.mark - .4, t1: r.mark, hold: r.grab + .3 - r.mark, fade: r.grab + .8, from: [codeEnd(id), codeY(id)], label: lab, col: r.kind === 'drop' ? CHIP.red : CHIP.amber, drop: true,
      to: t => { const TR = trk(t), y = r.kind === 'drop' ? TR.cut.y + TRH.cut / 2 : TR.pause.y + TRH.pause / 2, f = pullXf(r, t, TR); return f.on ? xfPt(f, (f.x0 + f.x1) / 2, y) : [(f.x0 + f.x1) / 2, y]; }});
    const wide = (r.e - r.s) / M.D * L.TW > 44 && M.removed.length <= 30;
    (wide ? [0, 1] : [.5]).forEach((u, j) => A.push({t0: r.grab, t1: r.grab + .32, hold: .55, fade: r.grab + .9, from: [codeEnd('pull2'), codeY('pull2')], arc: (j ? 1 : -1) * 80, col: j ? CHIP.pink : CHIP.yellow,
      label: j ? `pull(${(r.e - r.s).toFixed(1)}s)` : `lift(cut_${String(r.i + 1).padStart(2, '0')})`, to: t => { const TR = trk(t), f = pullXf(r, t, TR); return xfPt(f, lerp(f.x0 + 6, f.x1 - 6, u), TR.cut.y - 4); }}));
  });
  for (let k = 1; k < M.keeps.length; k++) { const t1 = M.ripT(k)[1];
    A.push({t0: t1 - .4, t1, hold: .45, from: [codeEnd('join'), codeY('join')], to: t => [keepX(k, t)[0], trk(t).v1.y - 2], label: `join(c${String(k).padStart(2, '0')},c${String(k + 1).padStart(2, '0')})`, col: CHIP.cyan, drop: true, arc: 50}); }
  M.beats.forEach(b => {
    const bx = mapC((b.c0 + b.c1) / 2), row = L.T.rows[b.id];
    A.push({t0: b.t, t1: b.land, hold: .25, from: [codeEnd('split'), codeY('split')], to: t => [bx, trk(t).beat.y + TRH.beat / 2], label: `${b.id} · ${(b.c1 - b.c0).toFixed(1)}s`, col: b.col, drop: true, arc: -70 + (b.i % 7) * 22});
    if (row) A.push({t0: b.land, t1: b.row, hold: .2, from: t => [bx, trk(t).beat.y], to: () => [row.x + 34, row.y + row.h / 2], label: `add_row(${b.id})`, col: b.col, arc: 90 - (b.i % 5) * 40});
  });
  pick(M.caps.filter(c => c.kept && c.beat && c.sync <= COLLAPSE[0]), 110).forEach(c => { A.push({t0: c.sync - .45, t1: c.sync, hold: .08, fade: Math.min(c.sync + .08, COLLAPSE[0]), from: monSub(), to: () => [mapC(c.cc + (c.e - c.s) / 2), tracks(L.expTop).cap.y + TRH.cap / 2], label: c.ws[0].t.slice(0, 12), col: c.beat.col, small: 1, arc: (g() - .5) * 140}); });
  A.forEach((a, i) => { a.id = i; a.arc = a.arc || 0; }); return A;
}

/* ---- drawing ---- */
let cv = null, ctx = null, raf = 0, CW = 0, CH = 0;
const widths = new Map();
function mount(model) {
  M = model; if (cv) unmount();
  cv = document.createElement('canvas'); cv.id = 'spectacle';
  Object.assign(cv.style, {position: 'fixed', inset: '0', width: '100vw', height: '100vh', zIndex: 9999, pointerEvents: 'none'});
  document.body.appendChild(cv); ctx = cv.getContext('2d'); resize();
  L = measure(); L.code = codeLines(); L.log = logLines(); L.agents = agents();
  addEventListener('resize', resize);
}
function unmount() { cancelAnimationFrame(raf); removeEventListener('resize', resize); if (cv) cv.remove(); cv = ctx = null; }
function resize() { const d = Math.min(2, devicePixelRatio || 1); CW = innerWidth; CH = innerHeight; cv.width = Math.round(CW * d); cv.height = Math.round(CH * d); }
function rr(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
function tileImg(img, x, y, w, h) {
  if (!img) { ctx.fillStyle = css(L.text, .08); ctx.fillRect(x, y, w, h); return; }
  const ia = img.width / img.height, ta = w / h; let sw = img.width, sh = img.height; if (ta < ia) sw = sh * ta; else sh = sw / ta;
  ctx.drawImage(img, (img.width - sw) / 2, (img.height - sh) / 2, sw, sh, x, y, w, h);
}
function pk(t0, t1) { const p = M.peaks; let i = Math.max(0, Math.floor(t0 * 100)), j = Math.min(p.length, Math.max(i + 1, Math.ceil(t1 * 100))), m = 0; for (; i < j; i++) if (p[i] > m) m = p[i]; return m / 255; }

function frame(t) {
  const d = Math.min(2, devicePixelRatio || 1), T = L.T; ctx.setTransform(d, 0, 0, d, 0, 0); ctx.clearRect(0, 0, CW, CH);
  const a0 = seg(t, 0, .3), dT = dockTop(t);
  // the page clears to its own background (the header stays the real one, untouched)
  ctx.globalAlpha = a0; ctx.fillStyle = css(L.bg); ctx.fillRect(0, L.top, CW, CH - L.top);
  ctx.strokeStyle = css(L.line); ctx.lineWidth = 1; ctx.beginPath();
  ctx.moveTo(T.stage.x + T.stage.w + .5, L.top); ctx.lineTo(T.stage.x + T.stage.w + .5, dT);
  ctx.moveTo(T.rail.x + .5, L.top); ctx.lineTo(T.rail.x + .5, dT); ctx.moveTo(0, dT + .5); ctx.lineTo(CW, dT + .5); ctx.stroke();
  ctx.globalAlpha = 1;
  ctx.save(); ctx.beginPath(); ctx.rect(0, L.top, CW, dT - L.top); ctx.clip();
  monitor(t); code(t); log(t);
  ctx.restore();
  dock(t, dT);
  holes(t, dT);
  agentsLayer(t);
  pill(t);
}

function monitor(t) {
  const V = L.T.video, a = seg(t, .15, .45); if (a <= 0) return;
  let ts = cl((t - SCAN[0]) / (SCAN[1] - SCAN[0]), 0, 1) * M.D, tag = null;
  if (t >= PULL0 && t < BEAT0) { const r = [...M.removed].reverse().find(r => t >= r.grab) || M.removed[0]; if (r) { ts = (r.s + r.e) / 2 + (t - r.grab); tag = r; } }
  ctx.save(); ctx.globalAlpha = a; ctx.fillStyle = '#000'; ctx.fillRect(V.x, V.y, V.w, V.h);
  tileImg(thumbAt(ts), V.x, V.y, V.w, V.h);
  if (tag) { ctx.fillStyle = `rgba(255,60,80,${.25 + .08 * Math.sin(t * 20)})`; ctx.fillRect(V.x, V.y, V.w, V.h);
    ctx.font = `800 13px ${L.mono}`; const s = `✕ ${tag.kind === 'drop' ? tag.d.why.toUpperCase() : tag.kind.toUpperCase()}  −${(tag.e - tag.s).toFixed(1)}s`, w = ctx.measureText(s).width + 16;
    ctx.fillStyle = CHIP.red; rr(V.x + 12, V.y + 12, w, 24, 4); ctx.fill(); ctx.fillStyle = '#1a0306'; ctx.textBaseline = 'middle'; ctx.fillText(s, V.x + 20, V.y + 25); }
  // the finished short takes over once the beats are on, and ends on the frame the player shows
  const rf = seg(t, PLAY[0] - .25, PLAY[0] + .1);
  if (rf > 0 && rthumbs.n) { ctx.globalAlpha = a * rf; tileImg(rthumbAt(M.cutDur * seg(t, PLAY[0], PLAY[1])), V.x, V.y, V.w, V.h);
    const ef = seg(t, REVEAL.stage[0] - .25, REVEAL.stage[0] + .1); /* the player's own frame arrives with the page: a long-form opens on a fade from black */ if (ef > 0 && rthumbs.exact) { ctx.globalAlpha = a * ef; tileImg(rthumbs.exact, V.x, V.y, V.w, V.h); } }
  else { const cap = M.caps.find(c => c.s <= ts && ts < c.e + .3);
    if (cap && !tag) { ctx.font = `700 15px ${L.sans}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; const w = Math.min(V.w - 20, ctx.measureText(cap.text).width + 20);
      ctx.fillStyle = 'rgba(0,0,0,.6)'; rr(V.x + V.w / 2 - w / 2, V.y + V.h * .82 - 14, w, 28, 5); ctx.fill(); ctx.fillStyle = cap.kept ? '#fff' : '#ff9aa6'; ctx.fillText(cap.text, V.x + V.w / 2, V.y + V.h * .82, V.w - 30); ctx.textAlign = 'left'; } }
  ctx.restore();
}

function code(t) {
  const C = L.T.col, a = seg(t, .2, .45) * (1 - seg(t, BEAT0 + .05, BEAT0 + .35)); if (a <= 0) return;
  ctx.save(); ctx.globalAlpha = a; ctx.font = `600 12px ${L.mono}`; ctx.fillStyle = css(L.dim); ctx.textBaseline = 'middle';
  ctx.fillText('EDIT_PLAN.PY', C.x + 16, C.y + 20); ctx.fillText(`agents · ${M.id}`, C.x + 130, C.y + 20);
  ctx.font = `500 14px ${L.mono}`;
  L.code.forEach((l, i) => {
    const y = codeTop() + i * CLH + 8, act = codeActive(l.id), on = act && t >= act[0] && t < act[1], typed = Math.floor((t - .2 - i * .02) * 110);
    if (on) { const f = seg(t, act[0], act[0] + .1) * (1 - seg(t, act[1] - .1, act[1])); ctx.fillStyle = `rgba(47,198,212,${.14 * f})`; ctx.fillRect(C.x + 4, y - 10, C.w - 8, 20); ctx.fillStyle = `rgba(47,198,212,${.9 * f})`; ctx.fillRect(C.x + 4, y - 10, 3, 20); }
    ctx.fillStyle = css(L.dim, on ? 1 : .6); ctx.textAlign = 'right'; ctx.fillText(String(i + 1), C.x + 46, y); ctx.textAlign = 'left';
    let x = C.x + 60, left = Math.max(0, typed);
    for (const [s, col] of hl(l.s)) { if (left <= 0) break; const part = s.slice(0, left); left -= s.length; ctx.fillStyle = col; ctx.fillText(part, x, y); x += ctx.measureText(part).width; }
  });
  ctx.restore();
}

function log(t) {
  const R = L.T.rail, a = seg(t, .25, .5) * (1 - seg(t, REVEAL.rail[0] - .25, REVEAL.rail[0] + .1)); if (a <= 0) return;
  const lh = 19, top = R.y + 44, cap = Math.max(4, Math.floor((dockTop(t) - top - 10) / lh)), base = new Date(M.clock);
  let shown = 0; for (const l of L.log) if (t >= l.t) shown++;
  let off = 0; if (shown > cap) { const l = L.log[shown - 1]; off = shown - cap - 1 + eo3(seg(t, l.t, l.t + .12)); }
  ctx.save(); ctx.globalAlpha = a; ctx.font = `600 12px ${L.mono}`; ctx.fillStyle = css(L.dim); ctx.textBaseline = 'middle'; ctx.fillText('EXECUTION LOG', R.x + 16, R.y + 20);
  ctx.beginPath(); ctx.rect(R.x, R.y + 32, R.w, dockTop(t) - R.y - 32); ctx.clip(); ctx.font = `500 12.5px ${L.mono}`;
  L.log.forEach((l, i) => {
    if (t < l.t) return; const y = top + (i - off) * lh + 8; if (y < R.y + 30) return;
    const ts = new Date(base.getTime() + l.t * 1000), st = `${String(ts.getMinutes()).padStart(2, '0')}:${String(ts.getSeconds()).padStart(2, '0')}.${String(Math.floor(ts.getMilliseconds() / 10)).padStart(2, '0')}`;
    ctx.globalAlpha = a * cl((y - R.y - 34) / 20); ctx.fillStyle = css(L.dim, .7); ctx.fillText(st, R.x + 16, y);
    ctx.fillStyle = l.col; ctx.fillText(l.s.slice(0, Math.floor((t - l.t) * 180)), R.x + 84, y, R.w - 100);
  });
  ctx.restore();
}

// one stretch of the take on the camera and voice tracks between x0 and x1, showing session time a..b
function clipBody(TR, x0, x1, a, b, tint, accent) {
  const v = TR.v1, au = TR.a1, w = x1 - x0; if (w < .5) return;
  ctx.save(); ctx.beginPath(); ctx.rect(x0, v.y, w, v.h); ctx.clip();
  const tw = v.h * 16 / 9, n = Math.max(1, Math.ceil(w / tw));
  for (let i = 0; i < n; i++) tileImg(thumbAt(a + (i + .5) / n * (b - a)), x0 + i * w / n, v.y, w / n + .5, v.h);
  if (tint) { ctx.fillStyle = tint; ctx.fillRect(x0, v.y, w, v.h); } ctx.restore();
  ctx.fillStyle = accent || CHIP.cyan; ctx.fillRect(x0, v.y, w, 3);
  ctx.fillStyle = tint ? 'rgba(255,77,94,.16)' : css(L.light ? [53, 196, 122] : [20, 60, 40], L.light ? .12 : .9); ctx.fillRect(x0, au.y, w, au.h);
  ctx.fillStyle = tint ? '#d0506a' : CHIP.green; const mid = au.y + au.h / 2;
  for (let x = x0; x < x1; x += 3) { const ta = a + (x - x0) / w * (b - a), tb = a + (x + 3 - x0) / w * (b - a), h = Math.max(1, pk(ta, tb) * (au.h - 8)); ctx.fillRect(x, mid - h / 2, Math.min(2, x1 - x), h); }
  ctx.strokeStyle = css(L.line); ctx.lineWidth = 1; ctx.strokeRect(x0 + .5, v.y + .5, w - 1, v.h - 1);
}
function capBlock(TR, c, x0, x1, col) {
  const y = TR.cap.y + 2, h = TRH.cap - 4, w = Math.max(2, x1 - x0 - 2);
  ctx.fillStyle = col; rr(x0 + 1, y, w, h, 3); ctx.fill();
  if (w > 30) { ctx.save(); ctx.beginPath(); ctx.rect(x0 + 1, y, w, h); ctx.clip(); ctx.fillStyle = 'rgba(10,8,20,.85)'; ctx.font = `600 11px ${L.sans}`; ctx.textBaseline = 'middle'; ctx.fillText(c.text, x0 + 5, y + h / 2); ctx.restore(); }
}
function dock(t, dT) {
  const TR = tracks(dT), fold = seg(t, COLLAPSE[0], COLLAPSE[0] + .4), rest = 1 - fold, a = seg(t, EXPAND[0], EXPAND[0] + .3);
  if (a <= 0) return;
  ctx.save(); ctx.beginPath(); ctx.rect(0, dT + 1, CW, CH - dT); ctx.clip();
  if (rest > 0) {
    ctx.globalAlpha = a * rest;
    // labels, ruler, track bands
    ctx.font = `600 12px ${L.mono}`; ctx.fillStyle = css(L.dim); ctx.textBaseline = 'middle';
    ctx.fillText(`TIMELINE · ${M.id}`, L.TX0, TR.hdr + 8); ctx.textAlign = 'right';
    ctx.fillText(t < RIP0 + .4 ? `RAW ${fmt(M.D)} · ${M.removed.length} cuts` : `CUT ${fmt(M.cutDur)} · ${M.keeps.length} clips · ${M.keeps.length - 1} joins`, L.TX0 + L.TW, TR.hdr + 8); ctx.textAlign = 'left';
    const rp = seg(t, RIP0 + .1, RIP0 + .6); ctx.font = `500 11px ${L.mono}`;
    [[M.D, mapS, 1 - rp], [M.cutDur, mapC, rp]].forEach(([dur, map, al]) => { if (al <= 0) return; ctx.globalAlpha = a * rest * al; const st = dur > 150 ? 15 : dur > 60 ? 10 : 5;
      for (let s = 0; s <= dur; s += st) { const x = map(s); ctx.fillRect(x, TR.ruler - 4, 1, 8); if ((s / st) % 2 === 0) ctx.fillText(fmt(s).replace(/\.\d$/, ''), x + 4, TR.ruler - 10); } });
    ctx.globalAlpha = a * rest;
    for (const k of ['cap', 'beat', 'cut', 'pause', 'v1', 'a1']) { ctx.fillStyle = css(L.text, .035); ctx.fillRect(L.TX0, TR[k].y, L.TW, TR[k].h); }
    ctx.font = `700 10px ${L.mono}`; ctx.fillStyle = css(L.dim, .8);
    [['cap', 'CAPTIONS'], ['beat', 'BEATS'], ['cut', 'CUTS'], ['pause', 'PAUSES'], ['v1', 'CAMERA'], ['a1', 'VOICE']].forEach(([k, n]) => ctx.fillText(n, L.TX0 + 4, TR[k].y - 1 + (k === 'v1' || k === 'a1' ? 10 : TRH[k] / 2)));
    if (t > SCAN[0] && t < PULL0 + .2) { const x = mapS(M.D * seg(t, SCAN[0], SCAN[1])), f = 1 - seg(t, SCAN[1], PULL0 + .2); ctx.fillStyle = `rgba(245,197,24,${.10 * f})`; ctx.fillRect(L.TX0, TR.cap.y, x - L.TX0, TR.a1.y + TR.a1.h - TR.cap.y); ctx.fillStyle = `rgba(245,197,24,${.9 * f})`; ctx.fillRect(x - 1, TR.cap.y, 2, TR.a1.y + TR.a1.h - TR.cap.y); }
    M.keeps.forEach(([s, e], k) => { const [x0, x1] = keepX(k, t); clipBody(TR, x0, x1, s, e); });
    M.caps.forEach(c => { if (!c.kept || t < c.land) return; ctx.globalAlpha = a * rest * seg(t, c.land, c.land + .1); capBlock(TR, c, xAt(c.s, t), xAt(c.e, t), c.sync && t > c.sync ? c.beat.col : CHIP.purple); });
    ctx.globalAlpha = a * rest;
    for (let k = 1; k < M.keeps.length; k++) { const t1 = M.ripT(k)[1]; if (t < t1) continue; const x = keepX(k, t)[0], e = Math.exp(-(t - t1) * 6);
      ctx.fillStyle = css(L.light ? [20, 30, 40] : [255, 255, 255], .45 + .5 * e); ctx.fillRect(x - 1, TR.v1.y - 6, 2, TR.v1.h + TR.a1.h + 12); ctx.fillStyle = CHIP.cyan; ctx.fillRect(x - 5, TR.v1.y - 6, 10, 3);
      if (e > .02) { ctx.strokeStyle = `rgba(47,198,212,${e})`; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, TR.v1.y + TR.v1.h / 2, 10 + 80 * (1 - e), 0, 7); ctx.stroke(); } }
    if (t > PLAY[0] - .2) { const x = mapC(M.cutDur * seg(t, PLAY[0], PLAY[1])); ctx.globalAlpha = a * rest * seg(t, PLAY[0] - .2, PLAY[0]); ctx.fillStyle = CHIP.yellow; ctx.fillRect(x - 1, TR.ruler - 6, 2, TR.a1.y + TR.a1.h - TR.ruler + 6); }
    ctx.globalAlpha = 1;
  }
  ctx.restore();
  // the cuts: marked in place, then yanked up and out of the dock (not clipped, they fly over the columns)
  M.removed.forEach(r => {
    const f = pullXf(r, t, TR); if (f.a <= 0 || rest <= 0) return; const mk = seg(t, r.mark, r.mark + .2);
    ctx.save(); ctx.globalAlpha = a * f.a * rest;
    if (!f.on) { ctx.beginPath(); ctx.rect(0, dT + 1, CW, CH - dT); ctx.clip(); }
    else { ctx.translate(f.cx + f.dx, f.cy + f.dy); ctx.rotate(f.rot); ctx.scale(f.sc, f.sc); ctx.translate(-f.cx, -f.cy); }
    const col = r.kind === 'drop' ? CHIP.red : CHIP.amber;
    clipBody(TR, f.x0, f.x1, r.s, r.e, mk > 0 ? `rgba(${r.kind === 'drop' ? '255,60,80' : '242,169,59'},${.4 * mk})` : null, mk > 0 ? col : null);
    if (mk > 0) { const tr = r.kind === 'drop' ? TR.cut : TR.pause, w = (f.x1 - f.x0) * eo3(mk); ctx.fillStyle = col; rr(f.x0, tr.y + 2, Math.max(2, w), tr.h - 4, 3); ctx.fill();
      if (w > 60 && r.kind === 'drop') { ctx.fillStyle = '#1a0306'; ctx.font = `800 10.5px ${L.mono}`; ctx.textBaseline = 'middle'; ctx.fillText(`✕ ${r.d.why.toUpperCase()} ${(r.e - r.s).toFixed(1)}s`, f.x0 + 5, tr.y + tr.h / 2); } }
    M.caps.forEach(c => { if (c.r === r && t >= c.land) capBlock(TR, c, mapS(c.s), mapS(c.e), '#d0506a'); });
    ctx.restore();
  });
  // the beats track folds into the player's own strip: same places, the strip's own colours
  M.beats.forEach(b => {
    if (t < b.land) return; const cell = L.T.cells[b.id]; const q = eio(seg(t, COLLAPSE[0], COLLAPSE[1])), gone = 1 - seg(t, CELLS[0], CELLS[1]); if (gone <= 0) return;
    const E = tracks(L.expTop).beat, x0 = mapC(b.c0), x1 = mapC(b.c1), y = lerp(E.y + 2, cell ? cell.y : E.y, q), h = lerp(TRH.beat - 4, cell ? cell.h : TRH.beat, q), p = eo3(seg(t, b.land, b.land + .25));
    const col = cell && q > 0 ? css(mixc(rgb(b.col), rgb(cell.bg), q)) : b.col;
    ctx.save(); ctx.globalAlpha = gone * a; ctx.fillStyle = col; rr(lerp(x0 + 1, cell ? cell.x : x0, q), y, Math.max(2, lerp((x1 - x0 - 2) * p, cell ? cell.w : x1 - x0, q)), h, lerp(3, 0, q)); ctx.fill();
    if (p > .8 && q < .5) { ctx.globalAlpha = gone * a * (1 - q * 2); ctx.fillStyle = '#071014'; ctx.font = `800 10.5px ${L.mono}`; ctx.textBaseline = 'middle'; ctx.fillText(`${b.id.toUpperCase()} ${b.q}`.slice(0, Math.max(0, Math.floor((x1 - x0 - 8) / 7))), x0 + 5, y + h / 2); }
    const e = Math.exp(-(t - b.land) * 7); if (e > .02 && q === 0) { ctx.globalAlpha = .6 * e; ctx.fillStyle = '#fff'; rr(x0 + 1, y, x1 - x0 - 2, h, 3); ctx.fill(); }
    ctx.restore();
  });
}

/* the page shows through: each row and cell as its agent delivers it, then each region */
function holes(t, dT) {
  const T = L.T; ctx.save(); ctx.globalCompositeOperation = 'destination-out';
  const cut = (r, a, below) => { if (!r || a <= 0) return; const y1 = below ? Math.min(r.y + r.h, below) : r.y + r.h; if (y1 <= r.y) return; ctx.globalAlpha = a; ctx.fillRect(r.x, r.y, r.w, y1 - r.y); };
  cut({x: T.col.x + 1, y: T.col.y, w: T.col.w - 2, h: T.list.y - T.col.y}, seg(t, REVEAL.head[0], REVEAL.head[1]), dT);
  M.beats.forEach(b => cut(T.rows[b.id], seg(t, b.row, b.row + .18), dT));
  M.beats.forEach(b => cut(T.cells[b.id], seg(t, CELLS[0], CELLS[1])));
  cut(T.rail, seg(t, REVEAL.rail[0], REVEAL.rail[1]), dT);
  cut(T.stage, seg(t, REVEAL.stage[0], REVEAL.stage[1]), dT);
  cut({x: 0, y: L.pageTop, w: CW, h: CH - L.pageTop}, t > COLLAPSE[1] ? seg(t, REVEAL.dock[0], REVEAL.dock[1]) : 0);
  cut({x: 0, y: L.top, w: CW, h: CH - L.top}, seg(t, REVEAL.col[0], REVEAL.col[1]));
  ctx.restore();
}

function bez(p0, p1, p2, p3, s) { const m = 1 - s; return [m * m * m * p0[0] + 3 * m * m * s * p1[0] + 3 * m * s * s * p2[0] + s * s * s * p3[0], m * m * m * p0[1] + 3 * m * m * s * p1[1] + 3 * m * s * s * p2[1] + s * s * s * p3[1]]; }
function agentsLayer(t) {
  ctx.save(); ctx.lineCap = 'round';
  const live = L.agents.filter(a => t >= a.t0 && t < (a.fade || a.t1 + a.hold) + .6);
  for (const a of live) {
    const P0 = typeof a.from === 'function' ? a.from(t) : a.from, P3 = a.to(t), dy = P3[1] - P0[1];
    a._p = [P0, [P0[0] + (P3[0] - P0[0]) * .25 + a.arc, P0[1] + (a.small ? 24 : 0)], [P3[0] - a.arc * .4, P3[1] - dy * .55], P3];
    const p = eio(seg(t, a.t0, a.t1)), end = a.fade || a.t1 + a.hold, fa = 1 - seg(t, end, end + .55); if (fa <= 0) continue;
    ctx.strokeStyle = a.col; ctx.globalAlpha = (a.small ? .5 : .9) * fa; ctx.lineWidth = a.small ? 1.2 : 1.8; ctx.shadowColor = a.col; ctx.shadowBlur = L.light ? 0 : 8;
    ctx.beginPath(); for (let i = 0; i <= 24 * p; i++) { const q = bez(...a._p, i / 24); i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); } const tip = bez(...a._p, p); ctx.lineTo(tip[0], tip[1]); ctx.stroke();
    ctx.shadowBlur = 0;
    if (p >= 1 && !a.small) { const u = ((t - a.t1) * 1.6 + a.id * .13) % 1, q = bez(...a._p, u); ctx.fillStyle = L.light ? a.col : '#fff'; ctx.beginPath(); ctx.arc(q[0], q[1], 2.6, 0, 7); ctx.fill(); }
    if (a.drop && t >= a.t1) { const e = Math.exp(-(t - a.t1) * 6); ctx.globalAlpha = e; ctx.strokeStyle = a.col; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(P3[0], P3[1], 5 + 34 * (1 - e), 0, 7); ctx.stroke(); }
  }
  for (const a of live) {
    if (!a._p) continue; const p = eio(seg(t, a.t0, a.t1)), end = a.fade || a.t1 + a.hold, fa = seg(t, a.t0, a.t0 + .05) * (1 - seg(t, end, end + .2)); if (fa <= 0) continue;
    let [x, y] = bez(...a._p, p); if (p >= 1) { x += Math.sin(t * 9 + a.id) * 1.2; y += Math.cos(t * 7 + a.id) * 1.2 - 13; } else y -= 13 * p;
    const fs = a.small ? 10 : 11.5, h = a.small ? 16 : 20; ctx.font = `700 ${fs}px ${L.mono}`;
    let w = widths.get(a.label + fs); if (w == null) { w = ctx.measureText(a.label).width; widths.set(a.label + fs, w); }
    ctx.globalAlpha = fa; ctx.fillStyle = a.col; ctx.shadowColor = L.light ? 'rgba(0,0,0,.18)' : a.col; ctx.shadowBlur = L.light ? 4 : 12; ctx.shadowOffsetY = L.light ? 1 : 0;
    rr(x - w / 2 - 7, y - h / 2, w + 14, h, 5); ctx.fill(); ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;
    ctx.fillStyle = '#0b1116'; ctx.textBaseline = 'middle'; ctx.textAlign = 'center'; ctx.fillText(a.label, x, y + .5); ctx.textAlign = 'left';
  }
  ctx.restore();
}

// a small status pill in the real header while the agents work
function pill(t) {
  const H = L.T.header; if (!H) return; const a = seg(t, .2, .45) * (1 - seg(t, REVEAL.pill[0], REVEAL.pill[1])); if (a <= 0) return;
  const n = L.agents.filter(g => t >= g.t0 && t < g.t1).length, done = t > COLLAPSE[0], s = done ? 'BEATS READY' : 'AGENTS RUNNING', x = CW / 2 - 90, y = H.y + H.h / 2;
  ctx.save(); ctx.globalAlpha = a; ctx.font = `700 12px ${L.mono}`; const w = ctx.measureText(s).width + 64;
  ctx.fillStyle = css(L.text, .06); rr(x, y - 12, w, 24, 12); ctx.fill(); ctx.strokeStyle = css(L.line); ctx.lineWidth = 1; ctx.stroke();
  ctx.fillStyle = done ? CHIP.green : (Math.floor(t * 2.5) % 2 ? CHIP.green : css(L.dim)); ctx.beginPath(); ctx.arc(x + 14, y, 4.5, 0, 7); ctx.fill();
  ctx.fillStyle = css(L.text); ctx.textBaseline = 'middle'; ctx.fillText(s, x + 26, y);
  if (!done) { ctx.fillStyle = CHIP.cyan; ctx.textAlign = 'right'; ctx.fillText(String(n).padStart(2, '0'), x + w - 10, y); ctx.textAlign = 'left'; }
  ctx.restore();
}

/* ---- play / capture ---- */
function seek(t) { if (cv) frame(Math.max(0, Math.min(DUR, t))); }
// Resolves true when the show played to its end, false when the page was hidden part way (a background tab, a hidden pane):
// nobody saw it, so it stops there and the caller plays it again from the start when the page is on screen.
function play(model) {
  mount(model);
  return new Promise(res => { const t0 = performance.now();
    const hide = () => { if (document.visibilityState !== 'visible') { document.removeEventListener('visibilitychange', hide); unmount(); res(false); } };
    document.addEventListener('visibilitychange', hide);
    const tick = () => { const t = (performance.now() - t0) / 1000; if (t >= DUR) { document.removeEventListener('visibilitychange', hide); unmount(); res(true); return; } frame(t); raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick); hide(); });
}
window.Spectacle = {DUR, grab, grabRender, whenThumbs, build, play, mount, seek, unmount, thumbs, rthumbs};
})();
