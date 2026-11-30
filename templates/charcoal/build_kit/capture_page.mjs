// A real page captured as a still. Run from the repo root (set CHROME to use another Chrome than the Windows default below):
//   node templates/charcoal/build_kit/capture_page.mjs <url> <out.png> [--w 1440] [--h 900] [--dsf 3] [--full] [--light] [--wait 1500] [--scroll 0] [--clip x,y,w,h]
// dsf 3 at width 1440 gives 4320 px: enough for a full-frame still in the 4K final. Public pages only.
import puppeteer from "puppeteer-core";
const a = process.argv.slice(2), opt = (k, d) => { const i = a.indexOf("--" + k); return i < 0 ? d : a[i + 1]; };
const [url, out] = a; if (!url || !out) { console.error("usage: capture_page.mjs <url> <out.png> [...]"); process.exit(1); }
const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const b = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--hide-scrollbars"] });
const p = await b.newPage();
await p.setViewport({ width: +opt("w", 1440), height: +opt("h", 900), deviceScaleFactor: +opt("dsf", 3) });
await p.emulateMediaFeatures([{ name: "prefers-color-scheme", value: a.includes("--light") ? "light" : "dark" }]);
await p.goto(url, { waitUntil: "networkidle2", timeout: 60000 }).catch((e) => console.error("goto:", e.message));
await new Promise((r) => setTimeout(r, +opt("wait", 1500)));
if (+opt("scroll", 0)) { await p.evaluate((y) => window.scrollTo(0, y), +opt("scroll", 0)); await new Promise((r) => setTimeout(r, 600)); }
const clip = opt("clip", ""); const c = clip ? clip.split(",").map(Number) : null;
await p.screenshot({ path: out, fullPage: a.includes("--full"), ...(c ? { clip: { x: c[0], y: c[1], width: c[2], height: c[3] } } : {}) });
console.log("ok", out, await p.title()); await b.close();
