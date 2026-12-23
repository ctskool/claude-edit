// Contains short excerpts of HyperFrames 0.9.13 (Apache-2.0), changed in memory.
// One lane of the split layout gate. Measures groups of scenes on small pages with HyperFrames' own check code
// (its runtime listeners, seeks, layout audit, overlap audit, report shaping) and the kit's layout_audit.mjs code.
//   node layout_shards.mjs PROJECT_COPY        jobs arrive as JSON lines on stdin, one answer file per job
// JOB: {shard, index:<html file of the page>, out, scenes:[{id, base:[s], overlap:[s], hold?:s, probe?:[s]}]}
//   base: the gate's samples. overlap: moments between them for the dense pass (text on text). hold: a find of the dense pass
//   counts when it stays that long; a shorter one only counts at the gate's own samples.
// layout_shards.py starts it and reads the answers. It ends when its stdin does, so it cannot outlive its parent.
//
// HyperFrames stays untouched on disk. The changes below live in this process's memory only, and only when every file
// involved has the hash it was written for. Any other version: exit 3, and layout_gate.py uses the ordinary command.
import fs from 'node:fs';
import path from 'node:path';
import * as modules from 'node:module';
import {createHash} from 'node:crypto';
import {createInterface} from 'node:readline';
import {fileURLToPath,pathToFileURL} from 'node:url';

export const pins={
 'dist/chunk-N2SXD5EG.js':'f523acc251a1c27907b0be28a69da14d69b8e6e44a0f35948ffd9d1bc4017348',
 'dist/chunk-C5VZTKW2.js':'6950718197701b0fa0381526fadf99f60ecb565919cf3c70e9f99b54ff9af27c',
 'dist/chunk-YMP5FTA3.js':'3d7682c41582f2bdeb3df5aebecc01fc30468880fa97e87325da9bd00cf77319',
 'dist/chunk-5Z7YSZRF.js':'35d37ef4ccdfa5ec9e4dfddaf527f12843feb0673f5fd032a0efe5287c659b31',
 'dist/chunk-TQBQYO4L.js':'2a69f25b06f09399169d4dff46247f0871954f92007cff83741a279f2f23e92b',
 'dist/chunk-WCNUB6WU.js':'a761cb78f0f2df41fe6e395b8b84d21e65d6aaf573e27c9037721aec3ac28a9e',
 'dist/commands/layout-audit.browser.js':'954fad4d7beac74da80b21e5592687ed6100388162a3fe3a5a3a13fe511bd80a',
 'dist/commands/motion-signature.browser.js':'6cbb08b4851eb763d06736120d2509564174eda9edd9d6f8c7c19cfaf7069750',
 'dist/commands/motion-sample.browser.js':'e4987d9447beae92f1a41b12a95ee56b6bf9f0d98a4ee620fb6fc0bfdd6d7b57',
};
const root=fs.realpathSync.native(fileURLToPath(new URL('../../../node_modules/hyperframes/',import.meta.url)));   // Node loads by the real path, also through a linked node_modules

function replace(source,target,change){
 if(!source.includes(target)||source.indexOf(target)!==source.lastIndexOf(target))throw Error('changed check implementation: '+target.slice(0,60));
 return source.replace(target,()=>change);
}

// The assembled page asks "is this selector unique?" and "whose element is it?" of the whole document. On a page with
// a handful of scenes the answer would depend on which scenes happen to share the page. Ask it of the scene on screen
// plus the stage around it: the answer a page with this scene alone would give, whatever else is on the page.
const scoped=`
  function editCount(selector, element) {
    const file = "[data-composition-file]", host = element.closest(file);
    return Array.from(document.querySelectorAll(selector)).filter((match) => {
      const other = match.closest(file);
      return !other || other === host;
    }).length;
  }
`;
function browserScript(source){
 let out=replace(source,'  function selectorFor(element) {',scoped+'  function selectorFor(element) {');
 out=replace(out,'if (document.querySelectorAll(attrSelector).length === 1) return attrSelector;','if (editCount(attrSelector, element) === 1) return attrSelector;');
 return replace(out,'if (document.querySelectorAll(preferred).length === 1) return preferred;','if (editCount(preferred, element) === 1) return preferred;');
}
const changes={
 // One project copy serves every page: the page to bundle is handed over instead of read from index.html.
 'dist/chunk-N2SXD5EG.js':s=>replace(s,'  const entryHtml = readTextFile(indexPath);\n  const mountedShell','  const entryHtml = globalThis.__gate?.page ?? readTextFile(indexPath);\n  const mountedShell'),
 'dist/chunk-C5VZTKW2.js':s=>s+`
export {DEFAULT_CHECK_OPTIONS as gateDefaults, shapeLayoutFindings as gateShape, detectRotationPivotDrift as gateDrift, detectOffPivotRotation as gatePivot};
`,
 'dist/chunk-YMP5FTA3.js':s=>{
  let out=replace(s,'    const driver = createPageDriver(page, clock, sampleLog);','    const driver = createPageDriver(page, clock, sampleLog);\n    driver.gatePage = page;\n    driver.gateClock = clock;');
  out=replace(out,'        wireRuntimeListeners(page2, drafts, clock);','        globalThis.__gate.wire(page2);\n        wireRuntimeListeners(page2, drafts, clock);');
  out=replace(out,'loadBrowserScript("layout-audit.browser.js")','globalThis.__gate.script(loadBrowserScript("layout-audit.browser.js"))');
  return replace(out,'      element = document.querySelector(request.selector);',`      const file = "[data-composition-file]";
      const showing = (host) => {
        const start = Number(host.getAttribute("data-start")), length = Number(host.getAttribute("data-duration"));
        return request.time >= start && request.time < start + length;
      };
      element = Array.from(document.querySelectorAll(request.selector)).find((match) => {
        const host = match.closest(file);
        return !host || showing(host);
      }) ?? null;`);
 },
};

// url -> changed source, or null when this is not the HyperFrames these changes were written for.
export function qualified(folder){
 if(JSON.parse(fs.readFileSync(path.join(folder,'package.json'),'utf8')).version!=='0.9.13')return null;
 const out=new Map();
 for(const [name,sha] of Object.entries(pins)){
  const bytes=fs.readFileSync(path.join(folder,name));
  if(createHash('sha256').update(bytes).digest('hex')!==sha)return null;
  if(changes[name])out.set(pathToFileURL(path.join(folder,name)).href,changes[name](bytes.toString('utf8')));
 }
 return out;
}

const r3=t=>Math.round(t*1000)/1000;
const overlaps=new Set(['content_overlap','visibility_escapes_segment']);
const keyOf=i=>i.code+' '+i.selector;

// What the dense pass adds to the gate's own samples: every sighting of an overlap that stays `hold` seconds, and one
// sighting (which fails nothing) of a shorter one the gate's samples missed altogether.
export function staying(looks,hold){
 const order=[...looks].sort((a,b)=>a.time-b.time),out=[];
 for(const key of new Set(order.flatMap(l=>[...l.found.keys()]))){
  const runs=[];let run=null;
  for(const l of order){
   if(!l.found.has(key)){run=null;continue}
   if(!run)runs.push(run=[]);
   run.push(l);
  }
  const long=runs.filter(r=>r.at(-1).time-r[0].time>=hold-1e-6).flat().filter(l=>!l.own);
  if(long.length)out.push(...long.map(l=>l.found.get(key)));
  else if(!runs.flat().some(l=>l.own))out.push(runs[0][0].found.get(key));
 }
 return out;
}

async function lane(project){
 const patched=qualified(root);
 if(!patched||!modules.registerHooks){console.error('[shards] not the pinned HyperFrames');process.exit(3)}
 modules.registerHooks({load(url,context,next){
  if(!patched.has(url))return next(url,context);
  return {format:'module',source:patched.get(url),shortCircuit:true};
 }});
 // Standard output carries only this protocol; whatever HyperFrames prints goes to standard error.
 const say=line=>fs.writeSync(1,'@'+JSON.stringify(line)+'\n');
 console.log=console.info=console.debug=console.error;
 const gate=globalThis.__gate={page:undefined,script:browserScript,wire(){}};
 const {audit}=await import('./layout_audit.mjs');
 const {hf}=await import('../../../tools/beat_render/hf.mjs');
 const {measureRows}=await import('../../../tools/beat_render/measure.mjs');
 const {runBrowserCheck}=await hf('checkBrowser');
 const {seekCompositionTimeline,AUDIT_SEEK_OPTIONS,prelaunchCompositionBrowser}=await hf('captureCompositionFrame');
 // HyperFrames' own early launch: the browser starts while the page is still being put together. It is used only when it
 // was started the way the page needs it, else HyperFrames closes it and launches another.
 let early=prelaunchCompositionBrowser(fs.readFileSync(path.join(project,'index.html'),'utf8'));
 early.launched.catch(()=>{});
 const check=await import(pathToFileURL(path.join(root,'dist/chunk-C5VZTKW2.js')));
 const {gateDefaults,gateShape,gateDrift,gatePivot}=check;
 say({ready:true});

 async function one(job){
  const started=performance.now(),scenes={},errors=[],failed=new Set(),asked=new Set();
  let samples=0,measured=0,marks={};
  gate.page=fs.readFileSync(job.index,'utf8');
  const browser=early??prelaunchCompositionBrowser(gate.page);early=null;
  gate.wire=page=>{
   // Every file a page asked for, also the ones no page names in full: part of what its findings are bound to.
   page.on('request',r=>{
    const url=r.url();if(!/^https?:/.test(url)||/favicon/.test(url))return;
    const u=new URL(url),name=decodeURIComponent(u.pathname).slice(1);
    if(!/^(127\.0\.0\.1|localhost|\[::1\])$/.test(u.hostname))asked.add(url);
    else if(name)asked.add(name);
   });
   page.on('pageerror',e=>errors.push(e.message));
   page.on('response',r=>{if(r.status()>=400&&!/favicon/.test(r.url()))failed.add(`${r.status()} ${new URL(r.url()).pathname}`)});
  };
  // Every option as `hyperframes check --json --no-contrast --range --max-issues 5000` parses it. One --at keeps it to one browser.
  const options={...gateDefaults,contrast:false,range:[0,1],at:[0],maxIssues:5000,browserGpuMode:undefined};
  async function grid(driver){
   marks.open=performance.now()-started;
   await driver.initialize(false);
   const page=driver.gatePage,clock=driver.gateClock,canvas=await driver.getCanvas();
   for(const scene of job.scenes){
    const t0=performance.now();
    const seek=async time=>{clock.at(time);await seekCompositionTimeline(page,time,AUDIT_SEEK_OPTIONS)};
    const issues=[],turns=[],dials=[],looks=[];
    const look=(time,list,own)=>looks.push({time,own,found:new Map(list.filter(i=>overlaps.has(i.code)).map(i=>[keyOf(i),i]))});
    for(const time of scene.base){
     await seek(time);
     const now=await driver.collectLayout(time,options.tolerance,options.layout);
     issues.push(...now);if(scene.hold)look(time,now,true);
     turns.push(...await driver.collectRotationSample(time));
     dials.push(await driver.collectOffPivotRotationSample(time));
     samples++;
     say({shard:job.shard,at:time});
    }
    const t1=performance.now();
    // The dense pass for text on text. `probe` marks samples whose finding is looked at again half a second later.
    const base=new Set(scene.base),times=scene.overlap.filter(t=>!base.has(t)),again=new Set(scene.probe||[]),held=new Set();
    for(let i=0;i<times.length;i+=8){
     const group=times.slice(i,i+8),found=await driver.collectOverlapGrid(group);
     if(found.length!==group.length)throw Error('Incomplete overlap samples');
     for(const [k,list] of found.entries()){
      if(scene.hold)look(group[k],list,false);else issues.push(...list);
      if(!again.has(group[k]))continue;
      const open=new Set(list.map(keyOf).filter(key=>!held.has(key)));
      if(!open.size)continue;
      const later=r3(group[k]+.5);
      await driver.seekGeometry(later);
      const next=await driver.collectOverlap(later);
      issues.push(...next);
      for(const key of next.map(keyOf))if(open.has(key))held.add(key);
     }
    }
    if(scene.hold)issues.push(...staying(looks,scene.hold));
    const t2=performance.now();
    const rows=await measureRows(page,scene.base,{},async(time,opts,go,read)=>{await go(time);return [time,await read('audit',opts)]},{audit});
    if(rows.length!==scene.base.length)throw Error('Incomplete layout audit');
    measured+=rows.length;
    const all=[...issues,...gateDrift(turns,canvas),...gatePivot(dials)];
    const shaped=gateShape(all,options,scene.base);
    if(shaped.truncated)throw Error('Too many findings');
    scenes[scene.id]={
     layout:shaped.findings.map(f=>({code:f.code,selector:f.selector,text:f.text,time:f.time,times:f.times,sourceFile:f.sourceFile,containerSelector:f.containerSelector,overflow:f.overflow})),
     audit:rows.flatMap(([time,r])=>r.findings.map(f=>({time,...f}))),
     samples:scene.base.length,overlaps:times.length,
     ms:[t1-t0,t2-t1,performance.now()-t2].map(Math.round),
    };
   }
   marks.grid=performance.now()-started;
   return {timings:{},layoutIssues:[]};
  }
  const result=await runBrowserCheck({dir:project,name:'layout'},options,{kind:'none'},grid,undefined,browser).finally(()=>browser.discard());
  const runtime=result.runtimeFindings.filter(f=>f.severity==='error'||f.code==='http_error'||f.code==='request_failed').map(f=>({code:f.code,severity:f.severity,message:f.message}));
  const answer={scenes,errors,failed_requests:[...failed],runtime,asked:[...asked].sort(),ready:!result.renderReadyTimedOut,samples,measured,ms:Math.round(performance.now()-started),open_ms:Math.round(marks.open),grid_ms:Math.round(marks.grid)};
  fs.writeFileSync(job.out+'.tmp',JSON.stringify(answer));
  fs.renameSync(job.out+'.tmp',job.out);
 }

 for await(const line of createInterface({input:process.stdin})){
  if(!line.trim())continue;
  const job=JSON.parse(line);
  try{await one(job);say({shard:job.shard,done:true})}
  catch(error){say({shard:job.shard,failed:String(error?.stack||error).slice(0,1500)})}
 }
 await early?.discard();
 process.exit(0);
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url))await lane(path.resolve(process.argv[2]));
