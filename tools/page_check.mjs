// Contains short excerpts of HyperFrames 0.9.13 (Apache-2.0), changed in memory.
// `hyperframes check` for one whole page (Sky, Blueprint) on several browsers: node --import file:///.../tools/page_check.mjs
// hyperframes.mjs check. Started by tools/page_check.py, which runs the ordinary command whenever this one leaves with code 86.
//
// The check itself is HyperFrames' own: same page, same sample times, same page code, same judging of the samples, same report.
// Changed in memory only, and only when every file below is byte for byte the 0.9.13 this was written against:
//   1. The graphics card question. HyperFrames asks a throwaway browser which card it has and takes 15 s of silence for "no card";
//      silence means a busy machine. Here silence keeps the card and the real page is asked instead. "No card" still counts.
//   2. The craft samples (8 a second), the overlap samples and the close look at lines that leave too soon are dealt out over
//      several browsers, each with the whole page open, instead of one after another on the first.
// What makes the dealt-out samples the ones a single browser would have taken is checked while it runs:
//   - every browser must have opened the page as the first did: the same things logged while it opened (a file that did not load, an error),
//     the same pictures, fonts and videos in place. One that did not is left out before it takes any sample, and this says so. That goes for
//     HyperFrames' own helper too: without it HyperFrames takes its nine layout samples on the first browser alone;
//   - every browser must have the same elements in the same order, and none may appear later (text blocks are matched by them);
//   - each stretch of samples ends on the first sample of the next, so neighbours measure one same moment and must agree on it;
//   - nothing may be logged by the page while it is sampled (which browser says it first would change the report).
// Any of these missing: code 86, no report, and the ordinary check runs from the start.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {execFile} from 'node:child_process';
import * as modules from 'node:module';
import {createHash} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';

export const UNSPLIT=86;
export const pins={
 'chunk-C5VZTKW2.js':'6950718197701b0fa0381526fadf99f60ecb565919cf3c70e9f99b54ff9af27c',
 'chunk-YMP5FTA3.js':'3d7682c41582f2bdeb3df5aebecc01fc30468880fa97e87325da9bd00cf77319',
 'chunk-AB6DKVKC.js':'9615a92d1e9db5c8b7337f668c24b04eb2de36781cb41bf9215f57d37f6a2feb',
 'chunk-WCNUB6WU.js':'a761cb78f0f2df41fe6e395b8b84d21e65d6aaf573e27c9037721aec3ac28a9e',
 'chunk-5Z7YSZRF.js':'35d37ef4ccdfa5ec9e4dfddaf527f12843feb0673f5fd032a0efe5287c659b31',
 'commands/layout-audit.browser.js':'954fad4d7beac74da80b21e5592687ed6100388162a3fe3a5a3a13fe511bd80a',
 'commands/motion-signature.browser.js':'6cbb08b4851eb763d06736120d2509564174eda9edd9d6f8c7c19cfaf7069750',
 'commands/motion-sample.browser.js':'e4987d9447beae92f1a41b12a95ee56b6bf9f0d98a4ee620fb6fc0bfdd6d7b57',
};
// After every check HyperFrames leaves a second process waiting with a browser for the next one, and that process does the next
// check itself: without these changes, and as nobody's child on the slow cores (tools/qos_watch.py cannot reach it). Not here.
const ALONE='export const warmCheckEligible=()=>false,runWarmCheck=async()=>false,startNextWarmCheck=()=>{},warmCheckOutcome=()=>({served:false});';
const started=Date.now();
export const trace=message=>{if(process.env.CLAUDE_EDIT_CHECK_TRACE==='1')console.error('[page check '+((Date.now()-started)/1000).toFixed(1)+'s] '+message)};

function replace(source,target,change){
 if(!source.includes(target)||source.indexOf(target)!==source.lastIndexOf(target))throw Error('changed check implementation: '+target.slice(0,60));
 return source.replace(target,()=>change);
}

export function leave(reason){
 console.error('[page check] one browser at a time after all: '+reason);
 process.exit(UNSPLIT);
}

// ---- dealing out -------------------------------------------------------------------------------------------------------------
// `team` is {main, helpers:[promise of a ready driver or null], tick}. Every job is done once; a job whose browser died is done again.
export async function deal(team,jobs,run){
 const results=Array(jobs.length),left=jobs.map((_,i)=>i),counts=[];
 let open=jobs.length,finish;
 const all=new Promise(resolve=>{finish=resolve});
 if(!open)return results;
 const work=async(driver,name)=>{
  let done=0;
  while(left.length){
   const i=left.shift();
   try{results[i]=await run(driver,jobs[i],i)}
   catch(error){
    if(driver===team.main)throw error;
    left.push(i);trace(name+' stopped: '+error.message);
    if(idle)void first();   // it had run out of jobs: it takes this one
    return;
   }
   done++;team.tick();
   if(--open===0)finish();
  }
  counts.push(name+' '+done);
 };
 let idle=false,failed;
 const broken=new Promise((_,reject)=>{failed=reject});
 const first=()=>{idle=false;return work(team.main,'first').then(()=>{idle=true;if(left.length)return first()}).catch(failed)};
 for(const [i,helper] of team.helpers().entries())void helper.then(driver=>driver&&open>0&&work(driver,'helper '+(i+1)));
 void first();
 await Promise.race([all,broken]);
 trace(jobs.length+' jobs: '+counts.join(', '));
 return results;
}

const STRETCH=16;
const seen=frame=>JSON.stringify([frame.time,frame.parts,frame.held,frame.painted,frame.coveredBy??null]);
export async function craft(team,times,sample,report){
 const jobs=[];
 for(let i=0;i<times.length;i+=STRETCH)jobs.push(times.slice(i,i+STRETCH+1));
 let finished=0;
 const stretches=await deal(team,jobs,async(driver,mine)=>{
  const frames=[];
  for(const [i,time] of mine.entries()){
   frames.push(...await sample(driver,time));team.tick();
   if(i<STRETCH)report(++finished);
  }
  return frames;
 });
 return join(stretches);
}
export function join(stretches){
 const frames=[];
 for(const [i,stretch] of stretches.entries()){
  let own=stretch;
  if(i){
   const before=stretches[i-1].at(-1),first=stretch[0];
   if(seen(before)!==seen(first))leave('two browsers saw '+first.time+' s differently');
   // The still-picture mark only ever says "same as the sample before". The browser that saw both sides of the join decides.
   const mark=before.signature;
   if(mark!==first.signature){
    const other=first.signature;
    own=stretch.map(frame=>frame.signature===other?{...frame,signature:mark}:frame);
    stretches[i]=own;
   }
  }
  frames.push(...(i<stretches.length-1?own.slice(0,-1):own));
 }
 return frames;
}

// ---- the changes, as text ----------------------------------------------------------------------------------------------------
const here=JSON.stringify(import.meta.url);

function gpu(source){
 let out=replace(source,'var GPU_PROBE_TIMEOUT_MS = 15e3;','var GPU_PROBE_TIMEOUT_MS = 6e3;');
 return replace(out,`    logResolvedBrowserGpuMode("software", label + formatProbeFailure(err));
    const aborted = err instanceof Error && err.name === "AbortError";`,`    const aborted = err instanceof Error && err.name === "AbortError";
    if (!aborted && String(err?.message).startsWith("GPU probe page did not answer")) {
      console.error("[page check] the graphics card question got no answer in 6 s (busy machine): using the card, the page itself will say");
      return { mode: "hardware" };
    }
    logResolvedBrowserGpuMode("software", label + formatProbeFailure(err));`);
}

function sampling(source){
 let out=replace(source,`    for (const [index, time] of craftTimes.entries()) {
      progress(\`craft frame at \${time}s\`);`,`    if (driver.editTeam) collected.craftFrames.push(...await editCraft(driver.editTeam, craftTimes, async (one, time) => {
      await one.seekGeometry(time, { draws: true });
      return collectCraftFrame(one, time);
    }, (done) => report("craft", done, craftTimes.length)));
    else for (const [index, time] of craftTimes.entries()) {
      progress(\`craft frame at \${time}s\`);`);
 out=replace(out,'  const gridIssues = await collectOverlapGridInBatches(driver, gridTimes, progress, report);',`
  const editBatches = [];
  for (let from = 0; from < gridTimes.length; from += OVERLAP_BATCH) editBatches.push(gridTimes.slice(from, from + OVERLAP_BATCH));
  let editDone = 0;
  const gridIssues = driver.editTeam ? (await editDeal(driver.editTeam, editBatches, async (one, times) => {
    const found = await one.collectOverlapGrid(times);
    report("overlap", ++editDone, editBatches.length);
    return found;
  })).flat() : await collectOverlapGridInBatches(driver, gridTimes, progress, report);`);
 out=replace(out,`  const candidates = lineCandidates(frames, duration, canvas);
  for (const [index, candidate] of candidates.entries()) {
    const window2 = probe && index < T.maxRefinedLines ? await refineWindow(candidate, probe, canvas) : candidate.window;`,`  const candidates = lineCandidates(frames, duration, canvas);
  const editWindows = probe?.editTeam ? await editDeal(probe.editTeam, candidates.slice(0, T.maxRefinedLines), (one, candidate) => refineWindow(candidate, async (time) => {
    await one.seekGeometry(time, { draws: true });
    return one.collectCraftFrame(time);
  }, canvas)) : null;
  for (const [index, candidate] of candidates.entries()) {
    const window2 = editWindows ? editWindows[index] ?? candidate.window : probe && index < T.maxRefinedLines ? await refineWindow(candidate, probe, canvas) : candidate.window;`);
 out=replace(out,`    async (time) => {
      await analysing.seekGeometry(time, { draws: true });
      if (!analysing.collectCraftFrame) throw new Error("craft sampling unavailable");
      return analysing.collectCraftFrame(time);
    }`,`    Object.assign(async (time) => {
      await analysing.seekGeometry(time, { draws: true });
      if (!analysing.collectCraftFrame) throw new Error("craft sampling unavailable");
      return analysing.collectCraftFrame(time);
    }, { editTeam: driver.editTeam })`);
 for(const [at,name] of [['    const lint = buildLintSection(lintResult);','lint'],['    if (compositionCannotLoad(lintResult)) {','media looked at']])out=replace(out,at,`    editTrace("${name}");\n`+at);
 // HyperFrames asks ffprobe for the colours of every picture, one after another, also of those written into the page as data: (375 in one
 // short, 0.1 to 0.5 s each). On Windows it asks about `<project>\\data:image\\...`, a name no file can have, so the answer is always "no
 // such file" and the picture is passed over. The same ones are passed over here without starting ffprobe.
 out=replace(out,'  for (const { src } of [...media.videos, ...media.images]) {\n    try {\n      assets.push({',`  for (const { src } of [...media.videos, ...media.images]) {
    if (process.platform === "win32" && /^data:/i.test(src) && editNoFile(mediaPath(src, project.dir))) continue;
    try {
      assets.push({`);
 for(const [at,name] of [['    const report = await runCheckPipeline(project, options);','history: capture begun'],['    const capture = await capturing;','report ready'],['    if (!capture) return report;','history: project hashed'],['  if (!saved) throw new Error("no history record was written");','history: check filed'],
  ['      const snapshotFiles = options.snapshots','browser part done'],['      outcome = {\n        kind: "report",','sound looked at'],['    if (outcome.kind === "failed") throw outcome.error;\n    return outcome.report;','all closed'],['  let hdr;\n  try {\n    const promotion','media: listing']])out=replace(out,at,`    editTrace("${name}");\n`+at);
 out=replace(out,'        reported.done();\n      }\n    }\n  });',`        reported.done();
        editDone();
      }
    }
  });`);
 // A run that ran out of time or lost its first browser has no report worth keeping.
 out=replace(out,'        const found = deadline.partialResult();',`        editLeave(normalizeErrorMessage(error));
        const found = deadline.partialResult();`);
 return `import {craft as editCraft,deal as editDeal,leave as editLeave,trace as editTrace,noFile as editNoFile,done as editDone} from ${here};\n`+out;
}
// A drive path with a second colon before its last folder: Windows refuses such a name.
export const noFile=file=>/^[a-z]:[\\/][^:]*:[^\\/]*[\\/]/i.test(file)&&!fs.existsSync(file);

// The first browser keeps HyperFrames' own helper for the nine layout samples. The extra ones open at the same moment, join when they are ready
// and are only used for the dealt-out samples.
function browsers(extra){return source=>{
 let out=replace(source,'  const helperOpen = helperSession?.opened;',`  const helperOpen = helperSession?.opened;
  const editExtra = helperSession ? Array.from({ length: ${extra} }, () => startHelperSession(html, server.url, options, deadline)) : [];`);
 for(const [at,name] of [['  deadline?.enter("copies");','page bundled'],['  deadline?.enter("launch");','video copies looked up'],['    const page = session.page;\n    await waitForPreferredSeekTarget(page);','first browser ready']])
  out=replace(out,at,at+` editTrace("${name}");`);
 // What the first browser logged while it opened lies between these two; before it stand HyperFrames' own notes about video copies, after it its own findings.
 out=replace(out,'  deadline?.enter("launch");','  deadline?.enter("launch"); const editFrom = drafts.length;');
 out=replace(out,'    const rootAnchor = await resolveRootAnchor(page);','    const editTo = drafts.length;\n    const rootAnchor = await resolveRootAnchor(page);');
 out=replace(out,'    const result = await runGrid(',`    if (editExtra.length) driver.editTeam = editTeamOf(driver, page, drafts, [helperOpen, ...editExtra.map((one) => one.opened)], () => deadline?.enter("analysis"), drafts.slice(editFrom, editTo));
    else editAlone();
    const result = await runGrid(`);
 out=replace(out,'    helperSession?.stop();\n    const helper = await helperOpen?.catch(() => void 0);',`    editTrace("samples judged");
    await driver.editTeam?.settled();
    for (const one of editExtra) one.stop();
    helperSession?.stop();
    const helper = await helperOpen?.catch(() => void 0);`);
 out=replace(out,'  } finally {\n    helperSession?.stop();\n    await helperOpen?.catch(() => void 0);\n    await closeCheckResources([chromeBrowser, helperSession?.browser()], server, failure);',`  } finally {
    for (const one of editExtra) one.stop();
    helperSession?.stop();
    await helperOpen?.catch(() => void 0);
    await Promise.all(editExtra.map((one) => one.opened.catch(() => void 0)));
    await editEnd([chromeBrowser, helperSession?.browser(), ...editExtra.map((one) => one.browser())]);
    editOver();
    // Its little server waits for the last connection, and an ended browser can hold one for a minute while Windows clears it away.
    await Promise.race([server.close(), new Promise((resolve) => setTimeout(resolve, 500))]);`);
 out=replace(out,'  await waitForPreferredSeekTarget(session.page);\n  return {\n    driver:',`  await waitForPreferredSeekTarget(session.page);
  const editMet = await editMeet(session.page, sampleLog.drafts, owner.signal);
  return {
    page: session.page,
    met: editMet,
    driver:`);
 return `import {team as editTeamOf,alone as editAlone,meet as editMeet,end as editEnd,over as editOver,trace as editTrace} from ${here};\n`+out;
}}

function settling(source){
 let out=source;
 for(const [at,name] of [['    const page = await chromeBrowser.newPage();','browser open'],['    await options.onLoaded?.(page);','page sent'],['  await page.waitForFunction(shaderTransitionsReadyInBrowser, {','runtime ready'],
  ['  await waitForLateSubresources(page, options.lateSubresourceTimeoutMs ?? CAPTURE_SETTLE_MS);','shaders ready'],['  const { resolveConfig, waitForImagesReady } = await import("./src-DA2HOM3K.js");','late files in'],['  return runtimeReady;\n}','pictures ready']])
  out=replace(out,at,`editTrace("  ${name}");\n`+at);
 return `import {trace as editTrace} from ${here};\n`+out;
}

// Everything has been read out of the pages by now. HyperFrames says goodbye to each browser, gives it a few seconds, and if the machine is
// too busy for that has PowerShell search every process of the machine, once per browser, and waits: minutes on a busy machine. Here they are
// ended and their profile folders removed. tools/page_check.py holds the whole tree in a job, so nothing can outlive it either way.
export async function end(browsers){
 trace('pages read');
 const children=browsers.map(browser=>browser?.process?.()).filter(Boolean),alive=children.filter(c=>c.exitCode===null&&c.signalCode===null);
 const gone=Promise.all(alive.map(child=>new Promise(resolve=>child.once('exit',resolve))));
 if(alive.length){
  // Each with everything it started, in one go. Without taskkill (not Windows) the browser's own process has to do.
  if(process.platform==='win32')await new Promise(resolve=>execFile('taskkill',['/F','/T',...alive.flatMap(c=>['/PID',String(c.pid)])],{windowsHide:true,timeout:10000},resolve));
  for(const child of alive)if(child.exitCode===null&&child.signalCode===null)child.kill('SIGKILL');
  await Promise.race([gone,new Promise(resolve=>setTimeout(resolve,5000).unref())]);
 }
 trace('browsers ended');
 for(const child of children){
  const folder=child.spawnargs.find(arg=>arg.startsWith('--user-data-dir='))?.slice(16);
  if(folder&&/^puppeteer_dev_chrome_profile-/.test(path.basename(folder)))left.push(folder);
 }
 await clear(1);
}
// Their profiles are a few MB each. On a busy machine Windows holds them for a minute after the browser is gone: what is still held when the
// report is out is written down beside them, and the next check takes it away.
const left=[],NOTE='page-check-left-';
const clear=async tries=>{for(let i=0;left.length&&i<tries;i++){
 if(i)await new Promise(resolve=>setTimeout(resolve,300));
 const gone=await Promise.all(left.map(folder=>fs.promises.rm(folder,{recursive:true,force:true}).then(()=>true,()=>false)));
 left.splice(0,left.length,...left.filter((_,k)=>!gone[k]));
}
 trace('profiles left '+left.length)};
// The report is written: nothing after this belongs to the check.
export const done=async()=>{if(!ended)return;await clear(3);
 if(left.length)try{fs.writeFileSync(path.join(os.tmpdir(),NOTE+process.pid+'.json'),JSON.stringify(left))}catch(error){trace(error.message)}
process.stdout.write('',()=>process.exit(process.exitCode??0))};
export async function sweep(folder=os.tmpdir()){
 for(const name of await fs.promises.readdir(folder).catch(()=>[]))if(name.startsWith(NOTE)&&name.endsWith('.json'))try{
  const note=path.join(folder,name),mine=JSON.parse(await fs.promises.readFile(note,'utf8')).filter(p=>path.dirname(p)===path.resolve(folder)&&/^puppeteer_dev_chrome_profile-/.test(path.basename(p)));
  const gone=await Promise.all(mine.map(p=>fs.promises.rm(p,{recursive:true,force:true}).then(()=>true,()=>false)));
  if(gone.every(Boolean))await fs.promises.rm(note,{force:true});
 }catch(error){trace(name+': '+error.message)}
}
let ended=false;
export const over=()=>{ended=true};

// Text blocks get their number from their place in the page, not from the order they were first seen in: the same in every browser.
export function numbered(script){
 return replace(script,'  let craftNextKey = 0;',`  let craftNextKey = 0;
  for (const element of document.body.querySelectorAll("*")) craftKeys.set(element, ++craftNextKey);
  const craftKnown = craftNextKey;
  window.__editCraftLate = () => craftNextKey > craftKnown;`);
}
function scripts(source){
 return `import {numbered as editNumbered} from ${here};\n`+replace(source,'if (existsSync2(candidate)) return readFileSync(candidate, "utf-8");',
  'if (existsSync2(candidate)) { const text = readFileSync(candidate, "utf-8"); return name === "layout-audit.browser.js" ? editNumbered(text) : text; }');
}

// ---- the browsers of one run ---------------------------------------------------------------------------------------------------
function elements(){
 const rows=[],at=new Map();
 for(const e of document.body.querySelectorAll('*')){at.set(e,rows.length);rows.push([e.tagName,e.id,at.get(e.parentElement)??-1])}
 return JSON.stringify(rows);
}
function drawnBy(){
 const gl=document.createElement('canvas').getContext('webgl'),x=gl?.getExtension('WEBGL_debug_renderer_info');
 const card=x?String(gl.getParameter(x.UNMASKED_RENDERER_WEBGL)):'no WebGL';
 gl?.getExtension('WEBGL_lose_context')?.loseContext();
 return card;
}
// What a page has in place once it is open. null: not there (yet), which is no fault as long as the first browser does not have it either.
function look(){
 const rows={'its start':window.__renderReady?'done':null},name=src=>String(src).startsWith('data:')?'data:':String(src).split('/').pop().slice(0,80);
 [...document.images].forEach((e,i)=>{rows['picture '+(i+1)+' '+name(e.currentSrc||e.src)]=!e.complete?null:e.naturalWidth?e.naturalWidth+'x'+e.naturalHeight:'empty'});
 [...document.fonts].forEach((f,i)=>{rows['font '+(i+1)+' '+f.family+' '+f.weight]=f.status==='loaded'||f.status==='error'?f.status:null});
 [...document.querySelectorAll('video,audio')].forEach((e,i)=>{rows['media '+(i+1)+' '+name(e.currentSrc||e.src)]=e.error?'error '+e.error.code:null});
 return rows;
}
// An aborted picture is one the page itself let go of: HyperFrames only counts it if the picture is missing in the end, and look() sees that.
// The motion blur line comes from a question only the first browser is asked.
const heard=log=>new Map(log.filter(d=>!d.abortedImage&&!(d.code==='console_warning'&&d.message.startsWith('[motion-blur] off:')))
 .map(d=>[JSON.stringify([d.code,d.message,d.url??'']).replace(/0x[0-9a-f]{6,}/gi,'0x'),d.message]));
export function unlike(first,state,log){
 const mine=heard(log),all=heard(first.log),missing=[];
 for(const [key,message] of mine)if(!all.has(key))return {what:'only it logged: '+message};
 for(const [name,value] of Object.entries(first.state)){
  const own=state[name]??null;
  if(own===value||value===null&&!/^(empty|error)/.test(own??''))continue;
  const what=name+' is '+(own??'not there')+', in the first browser '+(value??'not');
  if(own!==null)return {what};
  missing.push(what);
 }
 for(const [key,message] of heard(first.opening))if(!mine.has(key))missing.push('only the first browser logged: '+message);
 return missing.length?{what:missing[0],wait:true}:null;
}
// Every helper is compared with the first browser as soon as both are open, before anything is asked of it. What is only late gets 5 s.
// One that differs has not opened as far as HyperFrames and team() can see. Otherwise: how much it had logged by then.
let tell;
const told=new Promise(resolve=>{tell=resolve});
export const alone=()=>tell(null);
export async function meet(page,log,signal,patience=5000){
 const stopped=new Promise((_,reject)=>{
  const stop=()=>reject(signal.reason??Error('stopped'));
  if(signal?.aborted)stop();else signal?.addEventListener('abort',stop,{once:true});
 });
 stopped.catch(()=>{});
 const first=await Promise.race([told,stopped]);
 if(!first)return 0;
 for(const until=Date.now()+patience;;){
  const state=await page.evaluate(look),mark=log.length,found=unlike(first,state,log);
  if(!found)return mark;
  if(!found.wait||Date.now()>=until){
   console.error('[page check] a browser was left out, it did not open the page as the first did: '+found.what.slice(0,200));
   throw Error('left out');
  }
  await Promise.race([new Promise(resolve=>setTimeout(resolve,250)),stopped]);
 }
}
export function team(main,page,drafts,openings,tick,opening=drafts.slice()){
 const members=[],mark=drafts.length,first=page.evaluate(elements);
 first.catch(()=>{});
 page.evaluate(look).then(state=>tell({state,opening,log:drafts}),()=>tell(null));
 const join=async(opening,i)=>{
  let session,same;
  try{
   session=await opening;
   if(!await session.page.evaluate(()=>typeof window.__editCraftLate==='function'))await session.driver.initialize(false);
   same=await first===await session.page.evaluate(elements);
   if(i===1)trace('drawn by '+await session.page.evaluate(drawnBy));
  }catch(error){trace('helper '+(i+1)+' did not open: '+error.message);return null}
  if(!same)leave('the page is not built the same in every browser');
  members.push({page:session.page,log:session.sampleLog.drafts,mark:session.met??0});
  said();   // also what it logged between being compared and now
  trace('helper '+(i+1)+' is in');
  return session.driver;
 };
 // The first opening is HyperFrames' own helper: it is asked once the nine layout samples it shares are done, which is before anything is dealt out.
 const early=openings.slice(1).map((opening,i)=>join(opening,i+1));
 let all,opened=false;
 openings[0].then(()=>{opened=true},()=>{});
 const helpers=()=>all??=[join(openings[0],0),...early];
 const said=()=>{for(const one of [{log:drafts,mark},...members])if(one.log.length>one.mark)leave('the page logged something while it was sampled: '+String(one.log[one.mark].message).slice(0,160))};
 return {main,tick(){said();tick()},helpers,async settled(){
  if(opened)await helpers()[0];   // its layout samples are in the report: it is looked at even if nothing was left to deal out
  members.push({page});
  if((await Promise.all(members.map(({page})=>page.evaluate(()=>window.__editCraftLate()).catch(()=>false)))).some(Boolean))leave('the page adds elements while it plays');
  members.pop();said();
 }};
}

export function qualified(root,extra){
 if(JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8')).version!=='0.9.13')return null;
 const edit={'chunk-AB6DKVKC.js':gpu,'chunk-C5VZTKW2.js':sampling,'chunk-YMP5FTA3.js':browsers(extra),'chunk-5Z7YSZRF.js':scripts,'chunk-WCNUB6WU.js':settling};
 const changes=new Map();
 root=fs.realpathSync.native(root);   // node loads a linked node_modules under its real path
 for(const [name,sha] of Object.entries(pins)){
  const file=path.join(root,'dist',name),bytes=fs.readFileSync(file);
  if(createHash('sha256').update(bytes).digest('hex')!==sha)return null;
  if(edit[name])changes.set(pathToFileURL(file).href,edit[name](bytes.toString('utf8')));
 }
 changes.set(pathToFileURL(path.join(root,'dist','warmCheckClient.js')).href,ALONE);
 numbered(fs.readFileSync(path.join(root,'dist','commands','layout-audit.browser.js'),'utf8'));
 return changes;
}

// Browsers beside the two HyperFrames opens itself; none on a full machine, where the samples are then taken one after another as before. One takes 400 to 700 MB with a short's page and video in it.
export function extras(cores=os.availableParallelism(),free=Math.min(os.freemem(),process.availableMemory?.()??Infinity)){
 const asked=process.env.CLAUDE_EDIT_CHECK_BROWSERS;
 if(asked)return Math.max(0,Math.min(10,Number(asked)-2||0));
 return Math.max(0,Math.min(4,Math.floor(cores/4)-2,Math.floor(free/1024**3/1.5)-2));
}

function install(){
 if(process.argv[2]!=='check')return;
 const root=fileURLToPath(new URL('../node_modules/hyperframes/',import.meta.url));
 if(path.resolve(process.argv[1])!==path.join(root,'bin','hyperframes.mjs'))return;
 let changes=null;
 try{if(modules.registerHooks)changes=qualified(root,extras())}catch(error){trace(error.message)}
 if(!changes)leave('this is not the HyperFrames 0.9.13 the split was written for');
 const used=new Set();
 modules.registerHooks({load(url,context,next){
  if(!changes.has(url))return next(url,context);
  used.add(url);
  return {format:'module',source:changes.get(url),shortCircuit:true};
 }});
 // Loading them under a name this did not expect would run the ordinary check and call it the split one.
 process.on('exit',code=>{if(code!==UNSPLIT&&used.size!==changes.size)leave('the changed parts were not loaded')});
 void sweep();
 trace((extras()+2)+' browsers');
 process.on('exit',code=>trace('exit '+code));
}
install();
