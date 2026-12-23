// Contains short excerpts of HyperFrames 0.9.13 (Apache-2.0), changed in memory.
// One warm browser of the still taker (stills.py -> stills_server.mjs -> this, one process per browser).
// Every picture is made by HyperFrames' own `snapshot` code: its bundler, page opening, exact seek, video-frame
// injection and screenshot. Six small in-memory patches, pinned to a hash of the whole package, only let it
//   1. take a page with fewer scene hosts, 2. borrow a browser that is already open, 3. keep decoded clip frames,
//   4. keep what it read about each clip, 5. look for self-closed media tags in the smaller page,
//   6. write its lossless PNG with the faster setting.
// Nothing under node_modules or in the project is written. A page is opened fresh for every job, so an edited scene,
// picture or clip is always read again; whatever changed while the job ran is reported and the job is done over.
import fs from 'node:fs';
import path from 'node:path';
import * as modules from 'node:module';
import {createHash,randomUUID} from 'node:crypto';
import {pathToFileURL,fileURLToPath} from 'node:url';

const root=fs.realpathSync.native(fileURLToPath(new URL('../../../node_modules/hyperframes/',import.meta.url)));   // Node loads by the real path, also through a linked node_modules
const dist=path.join(root,'dist');
// sha256 over "name sha256\n" of every .js file in dist, sorted by name.
export const PIN='45e5cbc85fb153a255db28db082a5a11b1fa3974acb67861f60ceaa1b47abff5';
const sha=x=>createHash('sha256').update(x).digest('hex');
export const fingerprint=()=>sha(fs.readdirSync(dist).filter(n=>n.endsWith('.js')).sort().map(n=>n+' '+sha(fs.readFileSync(path.join(dist,n)))+'\n').join(''));

function swap(source,from,to){
 if(source.split(from).length!==2)throw Error('changed snapshot implementation');
 return source.replace(from,()=>to);
}
const only=prefix=>{
 const files=fs.readdirSync(dist).filter(n=>n.startsWith(prefix+'-')&&n.endsWith('.js'));
 if(files.length!==1)throw Error('changed package layout: '+prefix);
 return files[0];
};
const edits=()=>new Map([
 [only('snapshot'),s=>{
  s=swap(s,'const html = await bundleWithLocalizedFonts(projectDir);','const html = opts.edit?.html ?? await bundleWithLocalizedFonts(projectDir);');
  // its check for self-closed media tags runs a whole lint: give it the page without the hosts, which hold no media
  s=swap(s,'selfClosedMediaWarning(readFileSync(entry, "utf8"))','selfClosedMediaWarning(opts.edit?.entry ?? readFileSync(entry, "utf8"))');
  s=swap(s,'browserGpuMode: opts.browserGpuMode,\n      beforeNavigate','browserGpuMode: opts.browserGpuMode,\n      prelaunched: opts.edit?.browser,\n      beforeNavigate');
  s=swap(s,'const heldProbes = /* @__PURE__ */ new Map();','const heldProbes = opts.edit?.held ?? /* @__PURE__ */ new Map();');
  s=swap(s,'function probeHeldVideo(path, cache, ffprobe = findFFprobe()) {','function probeHeldVideo(path, cache, ffprobe = findFFprobe()) {\n  if (cache.edit && !cache.get(path)) cache.set(path, cache.edit(path, () => probeHeldVideo(path, new Map(), ffprobe)));');
  s=swap(s,'const frameBank = createFrameBank({','const frameBank = opts.edit ? opts.edit.bank(createFrameBank, shouldUseVp9AlphaDecoder) : createFrameBank({');
  s=swap(s,'page.screenshot({ type: "png", omitBackground: true })','page.screenshot({ type: "png", omitBackground: true, optimizeForSpeed: true })');
  return s+'\nexport {createFrameBank as editFrameBank, extractVideoFrameToBuffer as editOneFrame};\n';
 }],
 ['chunk-N2SXD5EG.js',s=>swap(s,'const entryHtml = readTextFile(indexPath);','const entryHtml = options?.editEntry ?? readTextFile(indexPath);')],
]);

// ---- files: what a path held when we read it. ctime moves on every write, so a copy that keeps size and date still counts as new.
const idOf=file=>{try{const s=fs.statSync(file,{bigint:true});return `${s.ino}:${s.size}:${s.mtimeNs}:${s.ctimeNs}`}catch{return null}};
class ByFile{                                       // Map keyed by path (or path\0rest) that forgets a file once it changed
 constructor(max=4000){this.map=new Map();this.max=max}
 get(key){const e=this.map.get(key);if(!e)return undefined;if(e.id===idOf(String(key).split('\0')[0]))return e.value;this.map.delete(key);return undefined}
 has(key){return this.get(key)!==undefined}
 set(key,value){if(this.map.size>=this.max)this.map.clear();this.map.set(key,{id:idOf(String(key).split('\0')[0]),value});return this}
}

let snap,cap,bundle,run,ffprobe,ffmpeg,launch;
// Failed reads are never kept: the next still asks again.
const kept=(max,bad)=>{const m=new ByFile(max),put=m.set.bind(m);m.set=(k,v)=>{put(k,v);const drop=()=>{if(m.map.get(k)?.value===v)m.map.delete(k)};Promise.resolve(v?.data??v).then(x=>{if(bad(x))drop()},drop);return m};return m};
const streams=kept(4000,x=>!x),landings=kept(20000,x=>x===null),held=kept(4000,x=>!(x?.width>0)),packets=kept(200,x=>!x),plans=kept(20000,x=>x===undefined);
held.edit=(file,make)=>fact(file,'size',v=>v?.width>0,make);
const cacheDir=process.env.CLAUDE_EDIT_STILLS_CACHE;
const tools=()=>[PIN,ffmpeg,idOf(ffmpeg),ffprobe,idOf(ffprobe)];
function write(at,data){const tmp=at+'.'+randomUUID()+'.tmp';try{fs.writeFileSync(tmp,data);fs.renameSync(tmp,at)}catch{fs.rmSync(tmp,{force:true})}}
// Small facts about a clip, shared by all browsers. Named by what the file holds; kept only when good and the file stayed as it was.
async function fact(file,what,good,make){
 const id=idOf(file);
 if(!cacheDir||!id)return make();
 const at=path.join(cacheDir,sha(JSON.stringify([...tools(),file,id,what])).slice(0,40)+'.json');
 try{const v=JSON.parse(fs.readFileSync(at,'utf8'));if(good(v)){fs.utimes(at,new Date(),new Date(),()=>{});return v}}catch{}
 const v=await make();
 if(good(v)&&idOf(file)===id)write(at,JSON.stringify(v));
 return v;
}

// HyperFrames finds the source frame from the list of every packet up to that moment: 3 to 17 s for a long face track.
// It only uses the packets around the moment: the frame, the one before, the last three keyframes and, when those do not
// land, the last packet 5 s back with its keyframe. So give it that part of the same ffprobe list, and the whole list
// whenever the part could be short of any of those.
const WINDOW=40,KEYS=5;
async function windowed(file,time){
 const from=Math.max(0,Math.floor(time-WINDOW));
 if(from<=0)return null;
 const {stdout}=await run(ffprobe,['-v','error','-select_streams','v:0','-read_intervals',`${from}%${Math.ceil(time)+2}`,
  '-show_entries','packet=pts,dts,flags:stream=time_base,start_pts:format=start_time','-of','json','--',file],{timeoutMs:30000,maxBufferBytes:32*1024*1024});
 const data=JSON.parse(stdout),s=data.streams?.[0],[a,b]=String(s?.time_base).split('/').map(Number),tb=a/b;
 if(!(tb>0)||!Array.isArray(data.packets)||typeof s.start_pts!=='number')return null;
 const at=p=>(p.pts-s.start_pts)*tb;
 if(!data.packets.every(p=>typeof p.pts==='number'))return null;
 const keys=data.packets.filter(p=>String(p.flags).includes('K')&&at(p)<=time).map(at);
 const past=data.packets.some(p=>at(p)>time),low=Math.min(...data.packets.map(at));
 // the keyframe before the fallback point (5 s back) has to be in the part as well
 if(keys.length<KEYS||!past||!(low<time-8)||!keys.some(k=>k<=time-6))return null;
 return data;
}
export async function plan(file,time,hold){
 const key=`${file}\0${time}\0${hold}`;
 const known=plans.get(key);
 if(known)return known;
 const p=fact(file,['seek',time,hold],v=>Number.isFinite(v?.seek)&&Number.isFinite(v?.select),async()=>{
  const part=await windowed(file,time).catch(()=>null);
  const cache={streams,landings,packets:part?{get:()=>({end:Infinity,data:Promise.resolve(part)})}:packets};
  return snap.probeContainingSourceFrameSeek(file,time,hold,{cache,horizon:time});
 });
 plans.set(key,p);
 return p;
}
export const planWhole=(file,time,hold,cache,horizon=time)=>snap.probeContainingSourceFrameSeek(file,time,hold,{cache,horizon}); // tests

const flying=new Map();
const frameFile=(file,f,alpha)=>path.join(cacheDir,sha(JSON.stringify([...tools(),file,idOf(file),f.seek,f.select,f.displayedPixels,alpha])).slice(0,40)+'.png');
const readPng=file=>{try{const b=fs.readFileSync(file);if(b.length>8&&b.subarray(-8,-4).toString('latin1')==='IEND'){fs.utimes(file,new Date(),new Date(),()=>{});return b}}catch{}return null};
export async function decode(file,frames,alphaOf){
 const alpha=await alphaOf(file),out=[],todo=[];
 for(const [i,f] of frames.entries()){
  const at=cacheDir&&frameFile(file,f,alpha),wait=at&&flying.get(at);
  if(wait)out[i]=wait.then(b=>b??readPng(at));
  else{const b=at&&readPng(at);if(b)out[i]=b;else todo.push([i,f,at])}
 }
 if(todo.length){
  const pass=snap.decodeFramesInOnePass(file,todo.map(([,f])=>f),alpha);
  for(const [n,[i,,at]] of todo.entries()){
   out[i]=pass.then(all=>{
    // named by what the file held when we asked; not kept if it changed while ffmpeg read it
    if(at&&at===frameFile(file,todo[n][1],alpha))write(at,all[n]);
    return all[n];
   });
   if(at){const mine=out[i].catch(()=>null);flying.set(at,mine);mine.finally(()=>{if(flying.get(at)===mine)flying.delete(at)})}
  }
 }
 const done=await Promise.all(out);
 if(done.some(b=>!b))throw Error('missing decoded frame');
 return done;
}

// A frame HyperFrames decodes by itself (the start of a clip, or a clip whose size on screen changes between two stills).
// Its own function, asked once per file, moment and size; an error or an empty answer goes back to HyperFrames, which asks again and warns.
async function single(file,want,alphaOf){
 const alpha=await alphaOf(file),id=idOf(file);
 const name=()=>path.join(cacheDir,sha(JSON.stringify([...tools(),file,idOf(file),'one',want.time.toFixed(6),want.holdLastFrame,want.displayedPixels,alpha])).slice(0,40)+'.png');
 const at=cacheDir&&id&&name();
 if(!at)return undefined;
 const had=readPng(at);if(had)return had;
 let mine=flying.get(at);
 if(!mine){
  mine=snap.editOneFrame(file,want.time,alpha,want.holdLastFrame,want.displayedPixels).then(b=>{if(b&&name()===at)write(at,b);return b||undefined},()=>undefined);
  flying.set(at,mine);mine.finally(()=>{if(flying.get(at)===mine)flying.delete(at)});
 }
 return mine;
}

// ---- the warm browser ----
let warm=null,gpu=process.env.CLAUDE_EDIT_STILLS_GPU||undefined;
const dropBrowser=async()=>{const w=warm;warm=null;if(w)await w.browser.close().catch(()=>{})};
async function lease(wanted,html,watch){
 if(warm&&(warm.key!==wanted||!warm.browser.connected||warm.pages>=200))await dropBrowser();
 if(!warm){
  const got=await cap.prelaunchCompositionBrowser(html,gpu).take(wanted);
  if(!got)return undefined;                          // HyperFrames then opens and closes its own
  warm={...got,key:wanted,pages:0};
 }
 warm.pages++;
 const real=warm.browser,contexts=[];
 const over={
  // A private context per job: nothing the browser cached for an earlier page can be shown.
  newPage:async()=>{
   const context=await real.createBrowserContext();contexts.push(context);
   const page=await context.newPage();
   page.once('error',()=>{page.close().catch(()=>{})});
   watch(page);
   return page;
  },
  close:async()=>{for(const c of contexts.splice(0))await c.close().catch(()=>{})},
 };
 return {softwareWebGpu:warm.softwareWebGpu,browser:new Proxy(real,{get:(t,k)=>k in over?over[k]:typeof t[k]==='function'?t[k].bind(t):t[k]})};
}

// The scene hosts the Charcoal builder writes, as in layout_gate.py.
export const HOST=/<div id="([\w.-]+)" class="scene" data-composition-id="\1" data-composition-src="compositions\/\1\.html" [^>]*><\/div>/g;

export async function shoot(job){
 const t0=performance.now(),project=job.project,seen=new Map(),errors=[],failed=[];
 const note=file=>{if(!seen.has(file))seen.set(file,idOf(file))};
 const index=path.join(project,'index.html');
 note(index);
 if(seen.get(index)!==job.index)return {changed:'index.html'};
 let entry=fs.readFileSync(index,'utf8');
 if(job.mount){const keep=new Set(job.mount);entry=entry.replace(HOST,(m,id)=>keep.has(id)?m:'')}
 // Start on the clips while the page opens. A wrong guess costs nothing but the decode.
 const wants=job.clips||[],alphas=new Map();
 const alphaOf=file=>{if(!alphas.has(file))alphas.set(file,fact(file,'alpha',v=>typeof v==='boolean',()=>engine.extractMediaMetadata(file).then(m=>m.hasAlpha&&m.videoCodec==='vp9')).catch(()=>false));return alphas.get(file)};
 const makeBank=(create,alpha)=>{
  const bank=create({probe:plan,decode:(file,frames)=>{note(file);return decode(file,frames,alpha)}});
  return {stats:bank.stats,plan:(...a)=>bank.plan(...a),take:async(file,want)=>{note(file);return await bank.take(file,want)??single(file,want,alpha)}};
 };
 const ahead=Promise.all(wants.map(async w=>{try{
  const file=path.resolve(project,w.src);if(!fs.existsSync(file))return;
  const bank=makeBank(snap.editFrameBank,alphaOf),asks=w.times.map(time=>({time,displayedPixels:w.pixels,holdLastFrame:false}));
  await bank.plan(file,asks);
  await Promise.all(asks.map(a=>bank.take(file,a)));
 }catch{}}));
 const html=await bundle(project,undefined,{editEntry:entry,onRead:note});
 const tBundle=performance.now()-t0;
 fs.mkdirSync(job.out,{recursive:true});
 const watch=page=>{
  page.on('pageerror',e=>errors.push(String(e?.message||e).slice(0,300)));
  page.on('console',m=>{const s=m.text();if(m.type()==='error'&&s.includes('composition script error'))errors.push(s.slice(0,300))});
  const local=url=>{try{const u=new URL(url);return u.hostname==='127.0.0.1'?path.join(project,decodeURIComponent(u.pathname)):null}catch{return null}};
  page.on('request',r=>{const f=local(r.url());if(f&&f!==path.join(project,path.sep))note(f)});
  page.on('response',r=>{if(r.status()>=400){const f=local(r.url());if(!/favicon/.test(r.url()))failed.push(f?path.relative(project,f):r.url().slice(0,200))}});
 };
 const got=await snap.captureSnapshots(project,{at:job.times,includeEnd:false,outputDir:job.out,record:false,browserGpuMode:gpu,log:()=>{},
  edit:{html,entry,browser:{take:key=>lease(key,html,watch)},held,bank:makeBank}});
 await ahead;
 const changed=[...seen].find(([file,id])=>idOf(file)!==id);
 if(changed)return {changed:path.relative(project,changed[0])};
 const files=got.paths.map(p=>path.resolve(project,p));
 if(files.length!==job.times.length||files.some(f=>!(fs.statSync(f).size>0)))throw Error('incomplete capture');
 return {ok:true,files,warnings:got.warnings,unread:got.unreadVideoFrames,errors:[...new Set(errors)],failed:[...new Set(failed)],
  ms:{bundle:Math.round(tBundle),all:Math.round(performance.now()-t0)}};
}

let engine;
export async function load(){
 if(!modules.registerHooks)throw Error('this Node has no module hooks');
 if(JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8')).version!=='0.9.13'||(process.env.CLAUDE_EDIT_STILLS_CHECKED!==PIN&&fingerprint()!==PIN))throw Error('HyperFrames is not the pinned 0.9.13 build');
 const change=new Map([...edits()].map(([name,fn])=>{const file=path.join(dist,name);return [pathToFileURL(file).href,fn(fs.readFileSync(file,'utf8'))]}));
 modules.registerHooks({load:(url,context,next)=>change.has(url)?{format:'module',source:change.get(url),shortCircuit:true}:next(url,context)});
 const from=name=>import(pathToFileURL(path.join(dist,name)));
 [snap,cap,engine]=await Promise.all([from(only('snapshot')),from('chunk-WCNUB6WU.js'),from('src-DA2HOM3K.js')]);
 ({bundleWithLocalizedFonts:bundle}=await from(only('bundleWithLocalizedFonts')));
 ({runCancellableProcess:run}=await from('chunk-X6JUUQCM.js'));
 launch=await from('chunk-7WSL3PT3.js');
 const tools=await from('chunk-RWQEWEOV.js');
 ffprobe=tools.findFFprobe();ffmpeg=tools.findFFmpeg();
 if(!ffprobe||!ffmpeg)throw Error('ffmpeg or ffprobe is missing');
}

if(process.send){
 // HyperFrames writes progress and size notes to the console; a worker has nobody to read them.
 console.log=console.info=()=>{};
 const say=m=>{if(process.connected)process.send(m)};
 const quit=async()=>{await Promise.race([dropBrowser(),new Promise(r=>setTimeout(r,4000))]);process.exit(0)};
 process.on('disconnect',quit);                      // the server went away
 process.on('message',async m=>{
  if(m.quit)return quit();
  if(m.crash)process.exit(9);                        // tests
  try{say({id:m.id,...await shoot(m)})}catch(e){say({id:m.id,error:String(e?.stack||e).slice(0,1500)});await dropBrowser()}
 });
 try{
  await load();
  // Open the browser now, and settle once whether this machine draws on its graphics card.
  const page='<!doctype html><html><head><meta name="viewport" content="width=1920, height=1080"></head><body><div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="1920" data-height="1080"></div></body></html>';
  const open=async mode=>{
   const early=cap.prelaunchCompositionBrowser(page,mode),got=await early.launched;
   return got&&await early.take(JSON.stringify([{width:1920,height:1080},false,false,mode]));
  };
  // The first browser of a server asks that question. Nearly always the answer is yes, so open for it while asking.
  const guess=gpu??'hardware',mine=open(guess).catch(()=>null);
  const mode=gpu??await (async()=>{
   const {executablePath}=await (await import(pathToFileURL(path.join(dist,'manager-SAXHANEY.js')))).ensureBrowser({});
   return launch.resolveManagedGpuMode(cap.resolveCliChromeGpuMode(),executablePath,{noListen:false});
  })();
  let got=await mine;
  if(mode!==guess){await got?.browser.close().catch(()=>{});got=await open(mode)}
  gpu=mode;
  if(got)warm={...got,key:JSON.stringify([{width:1920,height:1080},false,false,mode]),pages:0};
  say({ready:true,gpu:mode,pin:PIN});
 }catch(e){say({fatal:String(e?.message||e)});setTimeout(()=>process.exit(3),200)}
}
