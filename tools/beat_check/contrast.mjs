// A fast, advisory check for very low contrast on flat plates in a built portrait kit.
//   node tools/beat_check/contrast.mjs work/<id>/v2/editorial [--frames 982,1490] [--json]
// The project is read-only. No frames are rendered to disk. An uncertain backing is never scored.
import fs from 'node:fs';
import path from 'node:path';
import {parseArgs} from 'node:util';
import {fileURLToPath} from 'node:url';
import puppeteer from 'puppeteer-core';

const MIN_RATIO = 2; // Catch severe collisions without dictating the palette.
const USAGE = 'node tools/beat_check/contrast.mjs <project> [--frames 982,1490] [--json]';

function frameList(lock, requested) {
  const {fps, total_frames: total, beats} = lock;
  if (!(fps > 0) || !Number.isInteger(fps) || !Number.isSafeInteger(total) || total < 1 || !Array.isArray(beats) || !beats.length)
    throw Error('Need a complete beats.lock.json');
  const frames = new Set();
  let end = 0;
  for (const {start_frame: a, end_frame: b} of beats) {
    if (a !== end || !Number.isInteger(b) || b <= a || b > total) throw Error('Broken beat ranges');
    end = b;
    for (const fraction of [0.65, 0.83]) frames.add(a + Math.floor((b - a) * fraction));
  }
  if (end !== total) throw Error('Beat ranges do not cover the picture');
  if (requested !== undefined) {
    if (!/^\d+(,\d+)*$/.test(requested)) throw Error('Expected comma-separated frame numbers');
    frames.clear();
    for (const f of requested.split(',').map(Number)) {
      if (f >= total) throw Error(`Frame ${f} lies beyond this cut`);
      frames.add(f);
    }
  }
  return [...frames].sort((a,b) => a-b);
}

function browserPath() {
  const env = process.env;
  const candidates = [env.CHROME_PATH, env.CHROME_BIN, env.PUPPETEER_EXECUTABLE_PATH, env.HYPERFRAMES_BROWSER_PATH,
    ...[env.ProgramFiles, env['ProgramFiles(x86)'], env.LOCALAPPDATA].filter(Boolean).flatMap(dir =>
      ['Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'].map(file => path.join(dir,file))),
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
  const chrome = candidates.find(file => file && fs.existsSync(file));
  if (!chrome) throw Error('Set CHROME_PATH to an installed Chrome or Edge');
  return chrome;
}

// Serve only project files through interception, without a listening port, DNS or media decoding.
async function loadProject(page, base) {
  const origin = 'https://kit.invalid';
  const csp = "sandbox allow-scripts allow-same-origin; default-src 'none'; base-uri 'none'; form-action 'none'; script-src 'self' 'unsafe-inline'; " +
              "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:";
  const types = {'.html':'text/html; charset=utf-8', '.js':'text/javascript', '.css':'text/css',
                 '.woff':'font/woff', '.woff2':'font/woff2', '.ttf':'font/ttf', '.otf':'font/otf',
                 '.svg':'image/svg+xml', '.png':'image/png', '.jpeg':'image/jpeg', '.jpg':'image/jpeg',
                 '.webp':'image/webp', '.avif':'image/avif', '.gif':'image/gif'};
  const errors = [];
  await page.setOfflineMode(true);
  await page.setRequestInterception(true);
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', async req => {
    try {
      const url = new URL(req.url());
      const name = decodeURIComponent(url.pathname.slice(1));
      if (req.method() !== 'GET' || url.origin !== origin || /[\\:]/.test(name)) return await req.abort();
      const file = path.resolve(base, name);
      const type = types[path.extname(file).toLowerCase()];
      if (!type || !file.startsWith(base + path.sep) || fs.realpathSync(file) !== file) return await req.abort();
      await req.respond({contentType:type, headers:{'Content-Security-Policy':csp}, body:fs.readFileSync(file)});
    } catch {
      if (['script','stylesheet','font'].includes(req.resourceType())) errors.push('Missing local ' + req.resourceType());
      if (!req.isInterceptResolutionHandled()) await req.abort().catch(() => {});
    }
  });
  await page.setViewport({width:1080, height:1920});
  await page.goto(origin + '/index.html', {waitUntil:'domcontentloaded', timeout:12000});
  await page.addStyleTag({content:'* { pointer-events: auto !important; }'});
  return errors;
}

// Executed in Chromium. A text box may be transparent and its plate an unrelated sibling.
// The hit-test stack includes the caption and HUD layers, even when normally pointer-transparent.
async function measure(frames, fps, total, minRatio) {
  const tl = window.__timelines?.main;
  const root = document.querySelector('[data-composition-id="main"]');
  if (!tl?.seek || !tl.pause || !root || Number(root.dataset.fps) !== fps ||
      Number(root.dataset.width) !== innerWidth || Number(root.dataset.height) !== innerHeight)
    throw Error('Need the built portrait kit timeline and matching frame rate');
  tl.pause();
  await document.fonts.ready;
  const ids = new WeakMap();
  let next = 0;
  function id(n) { if (!ids.has(n)) ids.set(n, ++next); return ids.get(n); }
  const label = n => n.id ? '#' + n.id : n.localName + [...n.classList].map(c => '.' + c).join('');
  const rectKey = r => [r.left,r.top,r.width,r.height].join(',');
  const hex = rgb => '#' + rgb.map(v => v.toString(16).padStart(2,'0')).join('');
  function rgb(value) {
    const match = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(value);
    return match ? match.slice(1).map(Number) : null;
  }
  function luminance(color) {
    const [r,g,b] = color.map(v => v <= 10 ? v / 3294.6 : ((v/255 + .055)/1.055)**2.4);
    return .2126*r + .7152*g + .0722*b;
  }

  function snapshot(f) {
    tl.seek(f / fps, false);
    const states = new Map(), paints = new Map(), rows = new Map();
    function visibility(n) {
      if (!n) return 'solid';
      if (states.has(n)) return states.get(n);
      const s = getComputedStyle(n);
      let state = visibility(n.parentElement);
      if (s.display === 'none' || s.visibility !== 'visible' || Number(s.opacity) === 0) state = 'hidden';
      else if (state !== 'hidden' && (s.opacity !== '1' || s.clipPath !== 'none' || s.maskImage !== 'none' ||
               s.filter !== 'none' || s.backdropFilter !== 'none' || s.mixBlendMode !== 'normal')) state = 'unknown';
      states.set(n, state);
      return state;
    }
    function paint(n) {
      if (paints.has(n)) return paints.get(n);
      const s = getComputedStyle(n);
      // A transparent SVG viewport may surround the text. Painted children such as strokes
      // are separate hit targets and remain uncertain if one crosses a sample point.
      const unknown = visibility(n) !== 'solid' || !(n instanceof HTMLElement || n instanceof SVGSVGElement) ||
        /^(VIDEO|IMG|CANVAS|IFRAME|OBJECT|INPUT|TEXTAREA)$/.test(n.tagName) ||
        s.backgroundImage !== 'none' || s.backgroundClip !== 'border-box' || s.boxShadow !== 'none' ||
        ['::before','::after'].some(p => !['none','normal'].includes(getComputedStyle(n,p).content));
      const result = {unknown, color:rgb(s.backgroundColor), clear:s.backgroundColor === 'rgba(0, 0, 0, 0)',
        text:[...n.childNodes].some(c => c.nodeType === Node.TEXT_NODE && c.nodeValue.trim())};
      paints.set(n, result);
      return result;
    }
    function plateAt(element, x, y) {
      let found = false;
      for (const n of document.elementsFromPoint(x, y)) {
        if (visibility(n) === 'hidden') continue;
        const p = paint(n);
        if (n === element) found = true;
        if (p.unknown || (n !== element && p.text)) return null;
        if (p.clear) continue;
        return found && p.color ? n : null;
      }
      return null;
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    while (walker.nextNode()) {
      const node = walker.currentNode, n = node.parentElement, text = node.nodeValue.trim();
      if (!text || !(n instanceof HTMLElement) || visibility(n) === 'hidden') continue;
      range.selectNodeContents(node);
      const rects = [...range.getClientRects()].filter(r => r.width > 1 && r.height > 1 &&
        r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight);
      if (!rects.length) continue;
      rows.set(id(node), null);
      const s = getComputedStyle(n), color = rgb(s.webkitTextFillColor || s.color);
      if (!color || visibility(n) !== 'solid' || s.textShadow !== 'none' || parseFloat(s.webkitTextStrokeWidth)) continue;
      const plates = new Set(rects.flatMap(r => [.18, .5, .82].map(k => plateAt(n, r.x + r.width*k, r.y + r.height*.5))));
      const [bg] = plates;
      if (!bg || plates.size !== 1) continue;
      const backing = paint(bg).color;
      const a = luminance(color), b = luminance(backing);
      const ratio = (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
      const data = {element:label(n), text, foreground:hex(color), background:hex(backing),
                    plate:label(bg), ratio:Number(ratio.toFixed(2))};
      const key = JSON.stringify([data, id(bg), rects.map(rectKey), rectKey(bg.getBoundingClientRect())]);
      rows.set(id(node), {key, data, low:ratio < minRatio});
    }
    return rows;
  }

  const findings = new Map(), cache = new Map();
  let checked = 0, uncertain = 0;
  for (const f of frames) {
    for (const k of [f-1,f,f+1]) if (k >= 0 && k < total && !cache.has(k)) cache.set(k,snapshot(k));
    for (const [i,row] of cache.get(f)) {
      if (!row || cache.get(f-1)?.get(i)?.key !== row.key || cache.get(f+1)?.get(i)?.key !== row.key) {
        uncertain++;
        continue;
      }
      checked++;
      if (!row.low) continue;
      const labelKey = JSON.stringify([i, row.data]);
      if (!findings.has(labelKey)) findings.set(labelKey,{...row.data,frames:[]});
      findings.get(labelKey).frames.push(f);
    }
    for (const k of cache.keys()) if (k < f) cache.delete(k);
  }
  return {checked, uncertain, findings:[...findings.values()]};
}

async function main() {
  const {positionals, values} = parseArgs({allowPositionals:true,
    options:{json:{type:'boolean'}, frames:{type:'string'}, help:{type:'boolean'}}});
  if (values.help) return console.log(USAGE);
  if (positionals.length !== 1) throw Error(USAGE);
  const base = fs.realpathSync(positionals[0]);
  const lock = JSON.parse(fs.readFileSync(path.join(base,'beats.lock.json'),'utf8').replace(/^\uFEFF/,''));
  const frames = frameList(lock, values.frames);
  const temp = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../work');
  fs.mkdirSync(temp, {recursive:true});
  process.env.TMP = process.env.TEMP = process.env.TMPDIR = temp;
  const browser = await puppeteer.launch({headless:true, executablePath:browserPath(), timeout:15000, protocolTimeout:15000,
    args:['--disable-gpu','--disable-background-networking','--disable-component-update','--mute-audio',
          '--host-resolver-rules=MAP * ~NOTFOUND']});
  try {
    const page = await browser.newPage();
    const errors = await loadProject(page,base);
    const rows = await page.evaluate(measure, frames, lock.fps, lock.total_frames, MIN_RATIO);
    if (errors.length) throw Error('Cannot verify the composition. ' + errors[0]);
    const output = {advisory:true, below_ratio:MIN_RATIO, frames, ...rows};
    if (values.json) return console.log(JSON.stringify(output));
    console.log(`Advisory    ${rows.checked} stable text samples, ${rows.uncertain} uncertain. ${frames.length} sampled frames.`);
    for (const r of rows.findings)
      console.log(`Frames ${r.frames.join(',')}  ${r.element} "${r.text}"  ${r.foreground} on ${r.plate} ${r.background}  ${r.ratio}:1`);
    console.log('Inspect flagged labels and text over footage by eye. Uncertain samples have no verdict.');
  } finally {
    await browser.close();
  }
}

main().catch(e => { console.error('Contrast check unavailable. ' + e.message); process.exitCode = 2; });
