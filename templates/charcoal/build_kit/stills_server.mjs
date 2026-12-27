// The still taker's background server: hands jobs to warm browsers (stills_engine.mjs) and goes away when idle.
// Started by stills.py on demand, one per editor folder and version; nobody needs to start or stop it.
//   node stills_server.mjs STATE.json      (writes {port,token,pid} there once it listens)
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {fork} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {fileURLToPath} from 'node:url';

const HOST=/<div id="([\w.-]+)" class="scene" data-composition-id="\1" data-composition-src="compositions\/\1\.html" [^>]*><\/div>/g;
const num=(name,normal)=>{const v=Number(process.env[name]);return Number.isFinite(v)&&v>0?v:normal};
const IDLE=num('CLAUDE_EDIT_STILLS_IDLE_S',600)*1e3,SPARE=num('CLAUDE_EDIT_STILLS_SPARE_S',300)*1e3;
const MAX=Math.max(1,process.env.CLAUDE_EDIT_STILLS_BROWSERS?Math.min(num('CLAUDE_EDIT_STILLS_BROWSERS',6),Math.floor(os.availableParallelism()/2)||1):Math.min(6,Math.floor(os.availableParallelism()/4)||1));
const ROOM=1.5*1024**3,CACHE_MAX=num('CLAUDE_EDIT_STILLS_STORE_GB',8)*1024**3;
const engine=fileURLToPath(new URL('./stills_engine.mjs',import.meta.url));

const idOf=file=>{try{const s=fs.statSync(file,{bigint:true});return `${s.ino}:${s.size}:${s.mtimeNs}:${s.ctimeNs}`}catch{return null}};
const files=new Map();
function read(file,make){                              // parsed text, for as long as the file is the same file
 const id=idOf(file),e=files.get(file);
 if(e&&e.id===id&&id)return e.value;
 const value=make(fs.readFileSync(file,'utf8'));
 if(files.size>6000)files.clear();
 files.set(file,{id,value});
 return value;
}

// ---- which scenes a still needs on its page ----
// The kit gives every scene its own ids, scoped styles and the same fonts, so a scene draws the same without the others.
// Anything a scene could share with another through the document is looked for here, and those scenes come along.
const OWN_ROOT=/#root \{ position: absolute; inset: 0; \}/g;  // the builder writes this into every scene
function traits(text){
 const all=(re,k=1)=>[...text.matchAll(re)].map(m=>m[k]);
 const faces=all(/@font-face\s*\{([^}]*)\}/g).map(b=>{
  const get=n=>(new RegExp('(?:^|;|\\s)'+n+'\\s*:\\s*([^;]+)').exec(b)?.[1]||'').trim();
  return {key:[get('font-family').replace(/["']/g,''),get('font-weight'),get('font-style'),get('unicode-range')].join('|'),src:get('src'),family:get('font-family').replace(/["']/g,'')};
 });
 const videos=all(/<video\b([^>]*)>/g).map(a=>{
  const get=n=>new RegExp('\\s'+n+'="([^"]*)"').exec(a)?.[1];
  const px=n=>Number(new RegExp('(?:^|[;\\s"])'+n+':\\s*([\\d.]+)px').exec(get('style')||'')?.[1])||0;
  return {src:get('src'),start:Number(get('data-start'))||0,length:Number(get('data-duration'))||Infinity,media:Number(get('data-playback-start')??get('data-media-start'))||0,rate:Number(get('data-playback-rate'))||1,
   pixels:Math.ceil(Math.max(px('width'),px('height')))||1920};
 });
 return {text,faces,videos,
  ids:new Set(all(/\sid=["']([^"']+)["']/g).filter(i=>i!=='root')),
  named:new Set([...all(/@(?:-webkit-)?keyframes\s+([\w-]+)/g),...all(/@property\s+(--[\w-]+)/g),...all(/@layer\s+([\w.-]+)/g),...all(/@counter-style\s+([\w-]+)/g)]),
  // reaches outside its own box: always on the page. HyperFrames does not scope a bare * rule, an @import or gsap itself.
  open:/(?:^|[{},;>\/])\s*\*\s*[,{]|@import\b|\bgsap\.(?:defaults|config|ticker|globalTimeline|register\w+|updateRoot|exportRoot|killTweensOf)\b|\bCustom(?:Ease|Bounce|Wiggle)\b|\.prototype\b|\b(?:Math|Date|performance)\.\w+\s*=[^=]|\bwindow\[/m.test(text)
   ||/#(?:root|stage|facewin|face|ground|ground-clip|voice)(?![\w-])/.test(text.replace(OWN_ROOT,''))||/document\.(?:body|head|documentElement|styleSheets|write)|:root|<link\b|<script[^>]+\bsrc=|globalThis|(?:local|session)Storage|data-composition-src=|(?:^|[\s,;}>])(?:html|body)\s*[,{]|window\.(?!__timelines\b|gsap\b|inner(?:Width|Height)\b|devicePixelRatio\b)\w+/m.test(text)};
}
// ---- the film's clock ----
// A scene is written to start at any second (908.103) but its first picture in the film is its first whole frame (908.133), and
// the render counts the scene's own time from there (build.mjs snapF, hostAt and hostDur of a reel). The page of the whole video
// has the written starts, so a still of it stood up to a frame ahead inside the scene. Stills get the film's starts here.
const FPS=30,down=(x,n)=>Math.floor(x*n)/n;
export const firstFrame=t=>Math.ceil(t*FPS-1e-4);
function cuts(dir,chapter){                              // {scene: its row}: the frames build.mjs gave to render_slices.py
 try{return read(path.join(dir,'tools',chapter?'selection.json':'slices.json'),t=>{const d=JSON.parse(t);return new Map((Array.isArray(d)?d:d.slices).map(r=>[r.id,r]))})}
 catch{return new Map()}
}
export function filmed(hosts,rows){
 const fits=(a,t)=>a/FPS-t>-1e-3&&a/FPS-t<1/FPS+1e-3;      // that first frame belongs to that second
 return hosts.map((h,i)=>{
  const r=rows.get(h.id),end=h.start+h.length,next=hosts[i+1];
  const given=r&&Number.isInteger(r.frame0)&&r.frames>0&&fits(r.frame0,h.start)&&fits(r.frame0+r.frames,end);
  const first=given?r.frame0:firstFrame(h.start);
  const past=given?first+r.frames:next&&Math.abs(next.start-end)<.003?firstFrame(next.start):firstFrame(end-1e-3);
  const n=Math.max(1,past-first);
  return {id:h.id,start:down(first/FPS,1e5),length:Math.min(h.length,down(n/FPS+1e-9,1e3)),first,frames:n,moves:!!r?.pg?.moves};
 });
}
export function project(dir){
 const p=written(dir);
 return p.hosts?{...p,hosts:filmed(p.hosts,cuts(dir,p.chapter))}:p;
}
function written(dir){
 const index=path.join(dir,'index.html');
 return read(index,page=>{
  const hosts=[...page.matchAll(HOST)].map(m=>({id:m[1],start:Number(/data-start="([\d.]+)"/.exec(m[0])?.[1]),length:Number(/data-duration="([\d.]+)"/.exec(m[0])?.[1])}));
  const known=hosts.length>0&&hosts.length===page.split('data-composition-src=').length-1&&new Set(hosts.map(h=>h.id)).size===hosts.length
   &&hosts.every(h=>Number.isFinite(h.start)&&h.length>0);
  const root=traits(page.replace(HOST,''));
  return {hosts:known?hosts:null,root,chapter:page.slice(0,128).includes('<!-- Charcoal chapter selection -->')};
 });
}
const EDGE=.1;
export function sceneSet(dir,p,times){
 if(!p.hosts)return null;
 const of=new Map(p.hosts.map(h=>[h.id,read(path.join(dir,'compositions',h.id+'.html'),traits)]));
 const near=p.hosts.filter(h=>times.some(t=>t>=h.start-EDGE&&t<=h.start+h.length+EDGE)).map(h=>h.id);
 if(!near.length)return null;                           // between scenes: the page as it is
 const shared=new Map(),faceOwners=new Map(),faceSrc=new Map();
 const own=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v)};
 for(const [id,t] of of){
  for(const i of t.ids)own(shared,'#'+i,id);
  for(const n of t.named)own(shared,'@'+n,id);
  for(const f of t.faces){own(faceOwners,f.key,id);own(faceSrc,f.key+' '+f.src,f.key)}
 }
 const sources=new Map();for(const [k,[key]] of faceSrc)sources.set(key,(sources.get(key)||0)+1);
 const keep=new Set([...near,...[...of].filter(([,t])=>t.open).map(([id])=>id)]);
 for(let size=0;size!==keep.size;){
  size=keep.size;
  for(const id of keep){                               // grows while it is walked
   const t=of.get(id);
   for(const [k,who] of shared){
    if(who.length<2&&who[0]===id)continue;
    if(k[0]==='#'?t.ids.has(k.slice(1)):t.text.includes(k.slice(1)))for(const w of who)keep.add(w);
   }
  }
  const have=new Set(p.root.faces.map(f=>f.key));
  for(const id of keep)for(const f of of.get(id).faces)have.add(f.key);
  const words=[p.root,...[...keep].map(id=>of.get(id))];
  for(const [key,who] of faceOwners){
   const family=key.split('|')[0];
   if(sources.get(key)>1)for(const w of who)keep.add(w); // the same face from two files: the page's order decides
   else if(!have.has(key)&&words.some(t=>t.text.includes(family)))keep.add(who[0]);
  }
 }
 return p.hosts.filter(h=>keep.has(h.id)).map(h=>h.id);
}
export function clipsFor(dir,p,mount,times){                  // what the clips will be asked for, so their decode starts early
 const out=[];
 const add=(v,base,length)=>{
  if(!v.src||/^[a-z]+:/i.test(v.src))return;
  const ts=times.filter(t=>t>=base+v.start&&t<base+v.start+Math.min(v.length,length)).map(t=>(t-base-v.start)*v.rate+v.media);
  if(ts.length)out.push({src:v.src,times:ts,pixels:v.pixels});
 };
 if(p.hosts&&mount)for(const h of p.hosts)if(mount.includes(h.id))for(const v of read(path.join(dir,'compositions',h.id+'.html'),traits).videos)add(v,h.start,h.length);
 return out;
}

// ---- jobs ----
const workers=new Set(),lines=[];                       // lines: one queue per request, served in turn
let gpu=process.env.CLAUDE_EDIT_STILLS_GPU,last=Date.now(),open=0,stopping=false;
const waiting=()=>lines.reduce((n,l)=>n+l.units.length,0);
function hire(){
 const w={busy:null,ready:false,idle:Date.now(),
  proc:fork(engine,[],{env:{...process.env,CLAUDE_EDIT_STILLS_CHECKED:checked,...gpu?{CLAUDE_EDIT_STILLS_GPU:gpu}:{}},stdio:['ignore','ignore','inherit','ipc'],windowsHide:true,serialization:'advanced'})};
 workers.add(w);
 w.proc.on('message',m=>{
  if(m.ready){w.ready=true;checked=m.pin;setTimeout(()=>{checked=''},30e3).unref();w.idle=Date.now();if(m.gpu==='hardware'||m.gpu==='software')gpu=m.gpu;return pump()}
  if(m.fatal){fatal=m.fatal;return}
  const u=w.busy;if(!u||m.id!==u.id)return;
  clearTimeout(u.timer);w.busy=null;w.idle=Date.now();
  finish(u,m);pump();
 });
 const gone=()=>{
  if(!workers.delete(w))return;
  const u=w.busy;w.busy=null;
  if(u){clearTimeout(u.timer);finish(u,{error:'browser process ended'})}
  if(!w.ready)failures++;
  pump();
 };
 w.proc.on('exit',gone);w.proc.on('error',gone);
}
let failures=0,fatal='',checked='';           // checked: the package was hashed a moment ago, so the next browsers need not
function pump(){
 if(stopping)return;
 if(fatal||failures>=3){for(const l of lines.splice(0))for(const u of l.units.splice(0))u.done({error:fatal||'no browser could be started'});return}
 while(waiting()){
  const w=[...workers].find(w=>w.ready&&!w.busy);
  if(!w)break;
  const line=lines.shift(),u=line.units.shift();
  if(line.units.length)lines.push(line);
  give(w,u);
 }
 // Settle the graphics question with the first browser, then open as many as the waiting jobs can use.
 const starting=[...workers].filter(w=>!w.ready).length;
 let want=Math.min(waiting()-starting,MAX-workers.size);
 if(!gpu)want=Math.min(want,1-workers.size);
 for(;want>0;want--){if(workers.size&&os.freemem()<ROOM)break;hire()}
}
// Once somebody has looked, more looks follow: open a few more browsers while nobody waits, so the next batch finds them ready.
function spares(){
 if(open||stopping||fatal||failures||!gpu)return;
 for(let n=Math.min(4,MAX)-workers.size;n>0&&os.freemem()>2*ROOM;n--)hire();
}
function give(w,u){
 try{
  const p=project(u.dir),index=idOf(path.join(u.dir,'index.html'));
  const mount=u.whole?null:sceneSet(u.dir,p,u.times);
  w.busy=u;u.id=randomUUID();u.mounted=mount?mount.length:p.hosts?.length??0;u.isolated=!!mount&&mount.length<p.hosts.length;
  u.out=path.join(u.folder,'.part-'+u.id.slice(0,8));
  u.timer=setTimeout(()=>w.proc.kill(),(u.isolated?45e3:150e3)+u.times.length*6e3);
  w.proc.send({id:u.id,project:u.dir,index,mount:u.isolated?mount:null,clock:p.hosts,times:u.times,out:u.out,clips:clipsFor(u.dir,p,mount,u.times)},()=>{});
 }catch(e){w.busy=null;setImmediate(()=>finish(u,{error:String(e?.message||e)}))}
}
function finish(u,m){
 const again=(delay=0)=>{const line={units:[u]};setTimeout(()=>{if(u.gone())return;lines.unshift(line);pump()},delay)};
 const clean=()=>{try{fs.rmSync(u.out,{recursive:true,force:true})}catch{}};
 if(u.gone())return clean();
 if(m.changed){clean();if(++u.redone<=8)return again(250*u.redone);return u.done({error:'files kept changing: '+m.changed})}
 if(m.error){clean();if(++u.failed<2)return again();return u.done({error:m.error.split('\n')[0]})}
 // A script error on a page with fewer scenes may come from the missing ones: look at the whole page.
 if(u.isolated&&m.errors.length&&!u.whole){clean();u.whole=true;return again()}
 u.done(m);
}
function request(body,send,gone){
 const dir=path.resolve(body.project),p=project(dir);
 const scene=t=>p.hosts?.findLast(h=>t>=h.start-1e-6)?.id??'';
 const stills=[...body.stills].sort((a,b)=>a.time-b.time);
 // As many pages as there are browsers to open them, whole scenes where they fit.
 const free=Math.max(1,Math.min(MAX,MAX-[...workers].filter(w=>w.busy).length));
 const size=p.hosts?Math.min(8,Math.max(2,Math.ceil(stills.length/free))):Math.max(4,Math.ceil(stills.length/Math.min(free,3)));
 const groups=[];
 for(const s of stills){
  const g=groups.at(-1),id=scene(s.time);
  const fits=g&&(g.length<size||g.length<size+2&&g.at(-1).scene===id);
  if(fits)g.push({...s,scene:id});else groups.push([{...s,scene:id}]);
 }
 const line={units:[]};let left=groups.length;
 for(const g of groups){
  line.units.push({dir,folder:body.out,times:g.map(s=>s.time),whole:!!body.whole,redone:0,failed:0,gone,done:m=>{
   const u=line.all.find(x=>x.group===g).unit;
   if(m.ok)for(const [i,s] of g.entries())send({name:s.name,file:m.files[i]});
   else send({failed:g.map(s=>s.name),why:m.error});
   send({page:{scenes:u.mounted,whole:u.whole,ms:m.ms,redone:u.redone},warnings:m.warnings||[],unread:m.unread||0,errors:m.errors||[],missing:m.failed||[]});
   if(!--left)send(null);
  }});
 }
 line.all=groups.map((group,i)=>({group,unit:line.units[i]}));
 if(!groups.length)return send(null);
 lines.push(line);pump();
}

const token=randomUUID();
const server=http.createServer((req,res)=>{
 if(req.headers['x-stills']!==token){res.writeHead(403);return res.end()}
 if(!req.headers['x-look'])last=Date.now();           // tools/browser_budget.py only looks how busy this is
 const json=x=>{res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(x))};
 if(req.url==='/status')return json({pid:process.pid,browsers:workers.size,ready:[...workers].filter(w=>w.ready).length,busy:[...workers].filter(w=>w.busy).length,waiting:waiting(),fatal,workers:[...workers].map(w=>w.proc.pid)});
 if(req.url==='/warm'){if(!workers.size&&!fatal)hire();return json({ok:!fatal})}
 if(req.url==='/stop'){json({ok:true});return stop()}
 if(req.url!=='/shoot'||req.method!=='POST'){res.writeHead(404);return res.end()}
 const parts=[];
 req.on('data',b=>parts.push(b));
 req.on('end',()=>{
  open++;let ended=false;
  res.writeHead(200,{'Content-Type':'application/x-ndjson'});
  const gone=()=>ended||res.destroyed;
  const send=m=>{if(gone())return;last=Date.now();if(m===null){res.end(JSON.stringify({done:true})+'\n')}else res.write(JSON.stringify(m)+'\n')};
  res.on('close',()=>{ended=true;open--;last=Date.now();for(const l of lines)l.units=l.units.filter(u=>!u.gone());for(let i=lines.length;i--;)if(!lines[i].units.length)lines.splice(i,1);spares()});
  try{request(JSON.parse(Buffer.concat(parts).toString('utf8')),send,gone)}
  catch(e){send({fatal:String(e?.message||e)});send(null)}
 });
});

const state=process.argv[1]&&path.resolve(process.argv[1]).toLowerCase()===fileURLToPath(import.meta.url).toLowerCase()?process.argv[2]:null,cache=process.env.CLAUDE_EDIT_STILLS_CACHE;
function trim(){                                       // decoded clip frames, oldest use first out
 if(!cache)return;
 try{
  const all=fs.readdirSync(cache).flatMap(n=>{try{const s=fs.statSync(path.join(cache,n));return [{n,size:s.size,at:s.mtimeMs}]}catch{return []}}).sort((a,b)=>b.at-a.at);
  let sum=0;for(const f of all){sum+=f.size;if(sum>CACHE_MAX||Date.now()-f.at>3*864e5||f.n.endsWith('.tmp')&&Date.now()-f.at>6e4)fs.rmSync(path.join(cache,f.n),{force:true})}
 }catch{}
}
function stop(){
 if(stopping)return;stopping=true;
 try{if(JSON.parse(fs.readFileSync(state,'utf8')).pid===process.pid)fs.rmSync(state,{force:true})}catch{}
 server.close();
 for(const w of workers)try{w.proc.send({quit:true},()=>{})}catch{}
 setTimeout(()=>{for(const w of workers)w.proc.kill();process.exit(0)},5000);
 const t=setInterval(()=>{if(!workers.size){clearInterval(t);process.exit(0)}},50);
}
if(state){
 setInterval(()=>{
  if(!open&&Date.now()-last>IDLE)return stop();
  if(!open&&(fatal||failures>=3))return stop();         // the next call starts over
  // A newer server took the name (or the folder was cleaned): finish what is open, then go.
  try{if(!open&&JSON.parse(fs.readFileSync(state,'utf8')).pid!==process.pid)return stop()}catch{if(!open)return stop()}
  const spare=[...workers].filter(w=>w.ready&&!w.busy&&Date.now()-w.idle>SPARE);
  for(const w of spare)if(workers.size>1){workers.delete(w);w.proc.send({quit:true},()=>{});setTimeout(()=>w.proc.kill(),6000).unref()}
 },2000);
 setInterval(trim,300e3);trim();
 for(const s of ['SIGINT','SIGTERM'])process.on(s,stop);
 server.listen(0,'127.0.0.1',()=>{
  const tmp=state+'.'+process.pid;
  fs.writeFileSync(tmp,JSON.stringify({port:server.address().port,token,pid:process.pid}));
  for(let i=0;;i++)try{fs.renameSync(tmp,state);break}catch(e){if(i>50)throw e;Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,20)}  // Windows: somebody is reading the old one
  hire();
 });
}
