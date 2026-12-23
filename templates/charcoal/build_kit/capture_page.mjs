// A real page captured as a still. Run from the selected editor root.
//   node templates/charcoal/build_kit/capture_page.mjs <url> <out.png> [--w 1440] [--h 900] [--dsf 3] [--full] [--light] [--wait 1500] [--scroll 0] [--clip x,y,w,h]
// dsf 3 at width 1440 gives 4320 px: enough for a full-frame still in the 4K final. Public pages only.
import puppeteer from "puppeteer-core";
import { existsSync } from "node:fs";
const a = process.argv.slice(2), opt = (k, d) => { const i = a.indexOf("--" + k); return i < 0 ? d : a[i + 1]; };
const [url, out] = a; if (!url || !out) { console.error("usage: capture_page.mjs <url> <out.png> [...]"); process.exit(1); }
const CHROME = [
  process.env.CHROME, process.env.CHROME_PATH, process.env.CHROME_BIN,
  process.env.PUPPETEER_EXECUTABLE_PATH, process.env.HYPERFRAMES_BROWSER_PATH,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
  "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
].find(file => file && existsSync(file));
if (!CHROME) throw Error("Set CHROME_PATH to your Chrome or Edge executable.");
const b = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--hide-scrollbars"] });
const p = await b.newPage();
await p.setViewport({ width: +opt("w", 1440), height: +opt("h", 900), deviceScaleFactor: +opt("dsf", 3) });
await p.emulateMediaFeatures([{ name: "prefers-color-scheme", value: a.includes("--light") ? "light" : "dark" }]);
// Some pages never stop loading (a video wall, live counters): waiting for silence cost a full minute each time.
// So: the page itself, up to 12 s more for the network to go quiet, then the fonts and every picture in view.
await p.goto(url, { waitUntil: "load", timeout: 60000 }).catch((e) => console.error("goto:", e.message));
await p.waitForNetworkIdle({ concurrency: 2, idleTime: 500, timeout: 12000 }).catch(() => {});
await p.waitForFunction(() => document.fonts.status === "loaded" && [...document.images].every((i) => {
  const r = i.getBoundingClientRect(); return i.complete || r.bottom < 0 || r.top > innerHeight || !r.width; }), { timeout: 10000 })
  .catch(() => console.error("still loading: look at the picture, or give it longer with --wait"));
await new Promise((r) => setTimeout(r, +opt("wait", 1500)));
if (+opt("scroll", 0)) { await p.evaluate((y) => window.scrollTo(0, y), +opt("scroll", 0)); await new Promise((r) => setTimeout(r, 600)); }
const clip = opt("clip", ""); const c = clip ? clip.split(",").map(Number) : null;
await p.screenshot({ path: out, fullPage: a.includes("--full"), ...(c ? { clip: { x: c[0], y: c[1], width: c[2], height: c[3] } } : {}) });
console.log("ok", out, await p.title()); await b.close();
