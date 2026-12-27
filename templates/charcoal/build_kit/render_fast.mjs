// Contains short excerpts of HyperFrames 0.9.13 (Apache-2.0), changed in memory.
// Faster start and faster drawing for `hyperframes render`, for the pinned HyperFrames 0.9.13 only.
//   node --import <this file> node_modules/hyperframes/bin/hyperframes.mjs render ...
// Every change is made in memory, never in node_modules. All of them go in together, and only when every file they
// touch has the exact bytes they were written against; otherwise the ordinary command runs and says so on stderr.
import fs from 'node:fs';
import path from 'node:path';
import * as modules from 'node:module';
import {createHash} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';

const pins={
 'chunk-AB6DKVKC.js':'9615a92d1e9db5c8b7337f668c24b04eb2de36781cb41bf9215f57d37f6a2feb',
 'chunk-N43XGFAZ.js':'98d8d27280280db3927f729c2c03b7f47a530b6866d480db56002fcbf5778091',
 'chunk-SM4F4H3T.js':'b1c9ba58beb6d2d0577aed635f7b07b5f444cba2cdeb5139c9e7b4577b30a67b',
 'chunk-TSCUYZ4B.js':'1e50655dd14e5fd344b9692b271351922d8f8b144be9c9575d47400087d56111',
};
const off=new Set((process.env.CLAUDE_EDIT_RENDER_FAST_WITHOUT||'').split(',').filter(Boolean));   // for measuring one change at a time
const say=message=>console.error('[render_fast] '+message);

function replace(source,target,change){
 if(!source.includes(target)||source.indexOf(target)!==source.lastIndexOf(target))throw Error('changed renderer: '+target.slice(0,60));
 return source.replace(target,()=>change);
}

// Runs in the page: the steps HyperFrames asks for one message at a time before each frame, in the same order, in one
// message. A step is [function source, arguments, needs]: `needs` skips it when the step before it changed nothing.
const PAGE_STEPS=`async (ids, args, needs) => {
  const known = globalThis.__editSteps;
  if (!known || ids.some((id) => !known[id])) return null;
  const results = [];
  for (let i = 0; i < ids.length; i++) {
    if (needs[i] && !(results[i - 1] && results[i - 1].length)) { results.push(undefined); continue; }
    results.push(await known[ids[i]](...args[i]));
  }
  return results;
}`;

const BATCH=`
const editStepIds = new Map();
const editPageSteps = (0, eval)(${JSON.stringify('('+PAGE_STEPS+')')});
function editBatch(page) {
  const fns = [], args = [], needs = [];
  const add = (fn, list, need) => { fns.push(String(fn)); args.push(list); needs.push(need); };
  return {
    editBatch: true,
    evaluate(fn, ...list) { add(fn, list, false); return Promise.resolve(void 0); },
    ifChanged(fn, ...list) { add(fn, list, true); },
    async run() {
      const ids = fns.map((src) => { if (!editStepIds.has(src)) editStepIds.set(src, "s" + editStepIds.size); return editStepIds.get(src); });
      let results = await page.evaluate(editPageSteps, ids, args, needs);
      if (!results) {
        await page.evaluate((entries) => {
          const known = globalThis.__editSteps ??= {};
          for (const [id, src] of entries) known[id] ??= (0, eval)("(" + src + ")");
        }, ids.map((id, i) => [id, fns[i]]));
        results = await page.evaluate(editPageSteps, ids, args, needs);
      }
      if (!results) throw new Error("the page lost its frame steps");
      return results;
    }
  };
}
`;

// Drawing ahead (tools/long_warm.py) gives way to the writers' stills and page checks between two frames: while its pause
// file is there no browser begins another one. A frame is held 40 s at most, because HyperFrames takes a minute without
// one for a hang. The file is named after the drawing process: when that is gone, nobody would take the file away, and
// nothing is held. Without the variable, which only drawing ahead sets, the code is not there at all.
const PAUSE=`
async function editPause() {
  const from = Date.now(), gate = process.env.CLAUDE_EDIT_RENDER_PAUSE, drawer = Number(/-(\\d+)$/.exec(gate)?.[1]);
  const gone = () => { try { if (drawer) process.kill(drawer, 0); return false; } catch (error) { return error.code === "ESRCH"; } };
  while (editPauseFs.existsSync(gate) && Date.now() - from < 4e4 && !gone()) await new Promise((done) => setTimeout(done, 60));
}
`;

function engine(source){
 let out=source;
 // A clip's frames are kept between renders by the clip's path. The renderer's working copies have a new path every
 // time, so nothing was ever found again. Key them by the real file (path, size, write time, change time, file id) and
 // the ffmpeg that cut them: any write to the clip misses.
 if(!off.has('keys')){
  out=replace(out,'{ p: input.videoPath, m: input.mtimeMs };','editClipIdentity(input.videoPath, input.mtimeMs);');
  out=replace(out,'function canonicalKeyBlob(input) {',`function editClipIdentity(file, mtimeMs) {
  try {
    let real = editFs.realpathSync.native(file), s = editFs.statSync(real, { bigint: true });
    // A clip in the renderer's working copy stands for the project's own file, if that is still the file it was copied from.
    const from = process.env.CLAUDE_EDIT_RENDER_SOURCE, rel = editPath.relative(editFs.realpathSync.native("."), real);
    if (from && !rel.startsWith("..") && !editPath.isAbsolute(rel)) {
      const own = editPath.join(from, rel), o = editFs.statSync(own, { bigint: true, throwIfNoEntry: false });
      if (o && o.size === s.size && o.mtimeNs === s.mtimeNs) { real = editFs.realpathSync.native(own); s = o; }
    }
    const tool = process.env.HYPERFRAMES_FFMPEG_PATH, t = tool ? editFs.statSync(tool, { bigint: true }) : null;
    return { p: real, m: String(s.mtimeNs), c0: String(s.ctimeNs), i: String(s.ino), n: String(s.size), ff: t ? [tool, String(t.size), String(t.mtimeNs)] : null };
  } catch { return { p: file, m: mtimeMs }; }
}
function canonicalKeyBlob(input) {`);
  out='import * as editFs from "node:fs";\nimport * as editPath from "node:path";\n'+out;
 }
 // Half the processors' worth of clips were cut at once, each ffmpeg with a thread per processor: 14 decodes of 4K film
 // ran a busy machine out of memory (2026-12-23). A quarter is enough, every one of them uses all the processors anyway.
 if(!off.has('slots'))out=replace(out,'var EXTRACTION_SLOTS = Math.max(1, Math.floor(cpus().length / 2));','var EXTRACTION_SLOTS = Math.max(1, Math.floor(cpus().length / 4));');
 // A clip's frame went to the page as base64 text inside a debugger message. The render's own file server already
 // serves the same file: give the page its address. Same bytes, same decoder. JPEG only.
 if(!off.has('url'))out=replace(out,'    const servedSrc = frameSrcResolver?.(framePath);',`    const editAt = framePath.split(/[\\\\/]/), editFrom = editAt.lastIndexOf("__hyperframes_video_frames");
    const servedSrc = frameSrcResolver?.(framePath) ?? (editFrom > 0 && framePath.endsWith(".jpg") && editAt.length === editFrom + 3 ? "/" + editAt.slice(editFrom).map(encodeURIComponent).join("/") : void 0);`);
 if(!off.has('merge')){
  out=replace(out,'async function prepareFrameForCapture(session, frameIndex, time, seekOptions, heldVideoTime) {',BATCH+'async function prepareFrameForCapture(session, frameIndex, time, seekOptions, heldVideoTime) {');
  out=replace(out,'  const seekStart = Date.now();\n  session.captureStep = "seeking the timeline";',`  if (session.captureMode === "screenshot" && !seekOptions && heldVideoTime === void 0 && (!session.onBeforeCapture || session.onBeforeCapture.editBatches)) {
    const started = Date.now(), batch = editBatch(page);
    session.captureStep = "preparing the frame";
    seekPageTimeline(batch, quantizedTime, seekOptions);
    decodeDynamicCssBackgroundImages(batch);
    const landed = session.onBeforeCapture ? await session.onBeforeCapture(batch, quantizedTime) : null;
    waitForPendingSeekCompletion(batch);
    batch.evaluate(async () => { await window.__hf?.colorGrading?.waitForActiveLuts?.(); });
    const results = await batch.run();
    landed?.(results);
    if (!results[0]) {
      session.captureStep = "capturing the frame";
      return { quantizedTime, seekMs: 0, beforeCaptureMs: Date.now() - started };
    }
  }
  const seekStart = Date.now();
  session.captureStep = "seeking the timeline";`);
  out=replace(out,'    await syncVideoFrameVisibility(page, Array.from(activeIds));\n    if (updates.length > 0 || restyleIds.length > 0) {',`    if (page.editBatch) {
      let at = 3;
      syncVideoFrameVisibility(page, Array.from(activeIds));
      if (updates.length > 0 || restyleIds.length > 0) {
        if (updates.some((u) => /^data:/.test(u.dataUri))) throw new Error("a clip frame without an address");
        injectResolvedVideoFramesBatch(page, updates.map((u) => ({ videoId: u.videoId, dataUri: u.dataUri })), restyleIds);
        page.ifChanged((t) => { window.__hfReseekGpu?.(t); }, time);
      }
      const editStep = editLast === null ? 0 : time - editLast;
      editLast = time;
      if (${!off.has('ahead')} && editStep > 0) {
        // While this frame is drawn and read back, the page fetches and decodes the clip frames of its next one.
        const next = [];
        for (const [videoId, payload] of frameLookup.getActiveFramePayloads(time + editStep)) {
          if (activePayloads.get(videoId)?.framePath === payload.framePath) continue;
          next.push(await frameCache.get(payload.framePath));
        }
        page.evaluate((urls) => {
          globalThis.__editNext = urls.filter((u) => !u.startsWith("data:")).map((u) => { const im = new Image(); im.decoding = "async"; im.src = u; im.decode().catch(() => {}); return im; });
        }, next);
      }
      return (results) => {
        const done = new Set(results[at] ?? []);
        for (const update of updates) if (done.has(update.videoId)) lastInjectedFrameByVideo.set(update.videoId, update.frameIndex);
      };
    }
    await syncVideoFrameVisibility(page, Array.from(activeIds));
    if (updates.length > 0 || restyleIds.length > 0) {`);
  out=replace(out,'  const inject = async (page, time, heldVideoTime) => {','  let editLast = null;\n  const inject = async (page, time, heldVideoTime) => {');
  out=replace(out,'return Object.assign(inject, { fresh:',`// PNG frames (clips with transparency) keep HyperFrames' own route: its file server rewrites a PNG's colour tags.
  const editPlain = [...frameLookup.videos.values()].every(({ extracted }) => { const [first] = extracted.framePaths.values(); return !first || first.endsWith(".jpg") && first.includes("__hyperframes_video_frames"); });
  return Object.assign(inject, { editBatches: editPlain, fresh:`);
 }
 if(process.env.CLAUDE_EDIT_RENDER_PAUSE){
  const head='async function prepareFrameForCapture(session, frameIndex, time, seekOptions, heldVideoTime) {';
  out='import * as editPauseFs from "node:fs";\n'+replace(out,head,PAUSE+head+'\n  await editPause();');
 }
 return out;
}

// The project history hashes every file of the project before and after a render. The renderer works in a copy that is
// deleted when it is done, so nobody can ever read that history. Without a revision HyperFrames records the render only.
function history(source){
 return off.has('history')?source:replace(source,'async function captureArtifactRevision(projectDir) {','async function captureArtifactRevision(projectDir) {\n  return void 0;');
}

// A usage statistic read every core's clock every 2 s on the thread that hands out the frames (8 s of a 73 s render).
function sampler(source){
 return off.has('sampler')?source:replace(source,'  if (!requesterOptedIn || !shouldTrack()) return DISABLED;','  return DISABLED;');
}

// render_slices.py copies only the clips a reel names. Its list of the ones it left out is checked at the two places a
// clip can be asked for: a page that wants one after all fails the render, and the ordinary command draws it instead.
const GUARD=`
const editLeftOut = new Set(JSON.parse(process.env.CLAUDE_EDIT_RENDER_LEFT_OUT || "[]"));
function editWanted(name) {
  if (!editLeftOut.has(name.replace(/\\\\/g, "/").toLowerCase())) return;
  console.error("[render_fast] the page asked for a file the worker left out: " + name);
  process.exit(86);
}
// Everything before the first frame can run while the reel before this one is still drawing. Then wait to be let in.
async function editGate() {
  const gate = process.env.CLAUDE_EDIT_RENDER_GATE, parent = Number(process.env.CLAUDE_EDIT_RENDER_PARENT);
  if (!gate) return;
  while (!statSync(gate, { throwIfNoEntry: false })) {
    try { if (parent) process.kill(parent, 0); } catch { console.error("[render_fast] the renderer that started this is gone"); process.exit(87); }
    await new Promise((done) => setTimeout(done, 40));
  }
}
`;
function server(source){
 return replace(replace(replace(source,'  let streamingEncoder = null;\n  let streamingEncoderClosed = false;\n  try {\n    streamingEncoder = await spawn','  await editGate();\n  let streamingEncoder = null;\n  let streamingEncoderClosed = false;\n  try {\n    streamingEncoder = await spawn'),'function openRegularFile(filePath) {',GUARD+'function openRegularFile(filePath) {'),
  '    if (!file) {\n      if (!/favicon','    if (!file) {\n      editWanted(relativePath);\n      if (!/favicon');
}

export function qualified(root){
 if(JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8')).version!=='0.9.13')return null;
 const edit={'chunk-AB6DKVKC.js':engine,'chunk-N43XGFAZ.js':server,'chunk-SM4F4H3T.js':sampler,'chunk-TSCUYZ4B.js':history},changes=new Map();
 for(const [name,sha] of Object.entries(pins)){
  const file=path.join(root,'dist',name),bytes=fs.readFileSync(file);
  if(createHash('sha256').update(bytes).digest('hex')!==sha)return null;
  changes.set(pathToFileURL(file).href,edit[name](bytes.toString('utf8')));
 }
 return changes;
}

function install(){
 if(process.argv[2]!=='render')return;
 if(!modules.registerHooks)return say('this Node has no load hooks: ordinary render');
 const root=fs.realpathSync.native(path.resolve(path.dirname(process.argv[1]),'..'));   // as Node loads it, also through a linked node_modules
 const changes=qualified(root);
 if(!changes)return say('not the HyperFrames this was measured with: ordinary render');
 modules.registerHooks({load(url,context,next){
  if(!changes.has(url))return next(url,context);
  return {format:'module',source:changes.get(url),shortCircuit:true};
 }});
}
try{install()}catch(error){say('ordinary render: '+error.message)}
