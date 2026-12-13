/* Screenshots the v2 page in each skin. Reads only (GET), never saves a note or starts a render.
 * Pass the complete URL printed by this project's v2 server.
 * Run: node tools/beat_review_v2/shoot_skins.mjs <url> [skin ...]   (no names = base + every skins/*.css)
 * Writes reports/player-skins/<skin>.png at 1600x900. */
import puppeteer from 'puppeteer-core';
import { existsSync, mkdirSync, readdirSync, rmSync, mkdtempSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const base = new URL(process.argv[2]);
if (base.protocol !== 'http:' || !['127.0.0.1', 'localhost'].includes(base.hostname)
  || !/^\/review\/[^/]+\/[a-f0-9]{24}\/$/.test(base.pathname)) {
  throw new Error('Use the full local URL printed by tools/beat_review_v2/server.py.');
}
base.search = '?noshow';
const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, '..', '..', 'reports', 'player-skins');
mkdirSync(out, { recursive: true });
const names = process.argv.slice(3).length ? process.argv.slice(3)
  : ['base', ...readdirSync(join(here, 'skins')).filter(f => f.endsWith('.css')).map(f => f.slice(0, -4)).sort()];
const chrome = [process.env.CHROME_PATH, process.env.HYPERFRAMES_BROWSER_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge']
  .find(p => p && existsSync(p));
if (!chrome) throw Error('No Chrome/Edge found; set CHROME_PATH to the browser executable.');
const profile = mkdtempSync(join(tmpdir(), 'skin-shots-'));
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, userDataDir: profile,
  args: ['--no-first-run', '--autoplay-policy=no-user-gesture-required'] });
try {
  for (const name of names) {
    const page = await browser.newPage();
    await page.setViewport({ width: 1600, height: 900 });
    // Forget the saved position and theme, so every skin is shot at the same frame in its own colours.
    await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch {} });
    await page.setRequestInterception(true);
    page.on('request', r => ['GET', 'HEAD'].includes(r.method()) ? r.continue() : r.abort());
    if (!/^[a-z0-9-]+$/.test(name)) throw new Error('Invalid skin name.');
    const url = new URL(base);
    if (name !== 'base') url.searchParams.set('skin', name);
    await page.goto(url.href, { waitUntil: 'networkidle2' });
    await page.waitForSelector('.beat');
    await new Promise(r => setTimeout(r, 800));
    // Same moment in every shot: beat 17, picture on screen, the selected row showing its actions.
    for (let i = 0; i < 16; i++) { await page.keyboard.press('ArrowDown'); await new Promise(r => setTimeout(r, 120)); }
    await new Promise(r => setTimeout(r, 1500));
    await page.screenshot({ path: join(out, name + '.png') });
    console.log('shot', name);
    await page.close();
  }
} finally {
  await browser.close();
  rmSync(profile, { recursive: true, force: true });
}
