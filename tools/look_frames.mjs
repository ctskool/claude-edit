// What a hand-built look's page asks the browser to draw, frame by frame, as one short code per frame. No picture is made.
//   node tools/look_frames.mjs <project> <frames> <assets.json> <out.json>
// Two builds of a page are read the same way. A frame whose code is equal in both asks for the same drawing: the same canvas
// calls with the same state, the same visible page elements, the same picture files (by content). tools/look_partial.py uses it
// to find the frames a note really changed, wherever they are. Anything this cannot see through (WebGL, reading pixels back,
// anything that moves outside the timeline, such as a CSS animation) is reported in `unsure`, and the whole short is then drawn.
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import puppeteer from 'puppeteer-core';

const LANES=n=>n<300?1:4;             // pages reading a part each; the split depends on the length only, so two builds are read alike
const TYPES={'.html':'text/html; charset=utf-8','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png',
 '.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.gif':'image/gif','.avif':'image/avif','.woff2':'font/woff2','.woff':'font/woff','.ttf':'font/ttf','.otf':'font/otf'};

function hook(assets){
 window.__timelines??={};               // the renderer gives every page this before its own scripts run
 const unsure=new Set(),G=globalThis.__look={unsure,inSeek:false,started:false,carried:[],at:-1};
 const doubt=why=>unsure.add(why);
 // ---- a small running hash: numbers by their 64 bits, text by its characters
 const F=new Float64Array(1),U=new Uint32Array(F.buffer),seen=new Map();
 const fresh=()=>({a:0x9e3779b9|0,b:0x7f4a7c15|0});
 const put=(h,x)=>{h.a=Math.imul(h.a^x,0x85ebca6b);h.a=h.a<<13|h.a>>>19;h.b=(Math.imul(h.b^x,0xc2b2ae35)+h.a)|0;h.b^=h.b>>>15};
 const text=(h,s)=>{let k=seen.get(s);if(!k){k=fresh();for(let i=0;i<s.length;i++)put(k,s.charCodeAt(i));put(k,s.length);if(s.length<400&&seen.size<2e5)seen.set(s,k)}put(h,k.a);put(h,k.b)};
 const num=(h,n)=>{F[0]=n===0?0:n;put(h,U[0]);put(h,U[1])};
 const hex=h=>(h.a>>>0).toString(16).padStart(8,'0')+(h.b>>>0).toString(16).padStart(8,'0');
 const own=new WeakMap();                                             // gradients, patterns, paths: the hash of how they were made
 const localName=url=>{try{const u=new URL(url,document.baseURI);return u.origin===location.origin?decodeURIComponent(u.pathname.slice(1)):null}catch{return null}};
 const asset=url=>{const n=localName(url);return n!==null&&assets[n]?'file:'+assets[n]:url};
 function value(h,v){
  if(typeof v==='number'){put(h,1);num(h,v)}
  else if(typeof v==='string'){put(h,2);text(h,v)}
  else if(typeof v==='boolean')put(h,v?3:4);
  else if(v===null||v===undefined)put(h,5);
  else if(own.has(v)){const o=own.get(v);put(h,6);put(h,o.a);put(h,o.b)}
  else if(v instanceof HTMLImageElement){put(h,7);text(h,asset(v.currentSrc||v.src));num(h,v.naturalWidth);if(!v.complete)doubt('a picture was not loaded')}
  else if(v instanceof HTMLCanvasElement){put(h,8);num(h,v.width);num(h,v.height);const c=ctxs.get(v);if(c){put(h,c.hist.a);put(h,c.hist.b)}}
  else if(v instanceof DOMMatrixReadOnly){put(h,9);for(const k of ['m11','m12','m13','m14','m21','m22','m23','m24','m31','m32','m33','m34','m41','m42','m43','m44'])num(h,v[k])}
  else if(Array.isArray(v)||ArrayBuffer.isView(v)){put(h,10);for(const x of v)value(h,x)}
  else if(Object.getPrototypeOf(v)===Object.prototype){put(h,11);for(const k of Object.keys(v).sort()){text(h,k);value(h,v[k])}}
  else doubt('draws from '+(v.constructor?.name||'an unknown source'));
 }
 // ---- canvas: every call is written down with the state it runs under, and nothing is painted
 const ctxs=new Map(),P=CanvasRenderingContext2D.prototype,native={};
 const props=Object.entries(Object.getOwnPropertyDescriptors(P)).filter(([,d])=>d.set);
 for(const [k,d] of Object.entries(Object.getOwnPropertyDescriptors(P)))if(typeof d.value==='function')native[k]=d.value;
 function state(ctx){
  let s=ctx.__s;
  if(!s){s=ctx.__s={canvas:ctx.canvas,hist:fresh(),frame:fresh(),any:false,cover:[],vals:props.map(([,d])=>d.get.call(ctx)),stack:[],clip:null,path:fresh(),dirty:true,tf:null,code:fresh(),solid:true};ctxs.set(ctx.canvas,s)}
  return s;
 }
 const tf=(ctx,s)=>s.tf||(s.tf=native.getTransform.call(ctx));
 function under(ctx,s){                                               // the state every paint depends on, as one hash
  if(s.dirty){const h=fresh();for(const v of s.vals)value(h,v);value(h,native.getLineDash.call(ctx));if(s.clip){put(h,s.clip.a);put(h,s.clip.b)}
   const m=tf(ctx,s);num(h,m.a);num(h,m.b);num(h,m.c);num(h,m.d);num(h,m.e);num(h,m.f);s.code=h;s.dirty=false}
  return s.code;
 }
 props.forEach(([k,d],i)=>Object.defineProperty(P,k,{...d,set(v){const s=state(this);d.set.call(this,v);const now=own.has(v)?v:d.get.call(this);if(s.vals[i]!==now){s.vals[i]=now;s.dirty=true}else if(typeof now==='object')s.dirty=true}}));
 for(const k of ['translate','scale','rotate','transform','setTransform','resetTransform','setLineDash'])P[k]=function(...a){const s=state(this);native[k].apply(this,a);s.tf=null;s.dirty=true};
 P.save=function(){const s=state(this);native.save.call(this);s.stack.push([s.vals.slice(),s.clip])};
 P.restore=function(){const s=state(this);native.restore.call(this);const p=s.stack.pop();if(p){[s.vals,s.clip]=p;s.tf=null;s.dirty=true}};
 const wipe=(s,ctx)=>{s.hist=fresh();s.frame=fresh();s.any=true;s.cover=[[0,s.canvas.height]];s.vals=props.map(([,d])=>d.get.call(ctx));s.stack=[];s.clip=null;s.path=fresh();s.tf=null;s.dirty=true};
 P.reset=function(){const s=state(this);native.reset.call(this);wipe(s,this)};
 P.beginPath=function(){state(this).path=fresh()};
 for(const k of ['closePath','moveTo','lineTo','bezierCurveTo','quadraticCurveTo','arc','arcTo','ellipse','rect','roundRect'])
  P[k]=function(...a){const s=state(this),h=s.path,m=tf(this,s);text(h,k);num(h,m.a);num(h,m.b);num(h,m.c);num(h,m.d);num(h,m.e);num(h,m.f);for(const v of a)value(h,v)};
 P.clip=function(...a){const s=state(this),h=s.clip?{...s.clip}:fresh();const m=tf(this,s);for(const x of [m.a,m.b,m.c,m.d,m.e,m.f])num(h,x);put(h,s.path.a);put(h,s.path.b);for(const v of a)value(h,v);s.clip=h;s.dirty=true};
 const at=k=>props.findIndex(([n])=>n===k),ALPHA=at('globalAlpha'),MODE=at('globalCompositeOperation'),FILTER=at('filter'),FILL=at('fillStyle');
 // The rows of the canvas a call covers from edge to edge with something nothing shows through. Rows covered in a frame cannot
 // hold anything from the frames before it.
 function covers(ctx,s,x,y,w,h){
  if(s.clip||s.vals[ALPHA]!==1||s.vals[MODE]!=='source-over'||(FILTER>=0&&s.vals[FILTER]!=='none'))return;
  const m=tf(ctx,s);if(m.b||m.c||m.a<=0||m.d<=0||!(w>0&&h>0))return;
  if(m.a*x+m.e>0||m.a*(x+w)+m.e<s.canvas.width)return;
  const top=Math.ceil(m.d*y+m.f-1e-6),end=Math.floor(m.d*(y+h)+m.f+1e-6);if(end>top)s.cover.push([top,end]);
 }
 function covered(s,a,b){for(const [x,y] of s.cover.sort((p,q)=>p[0]-q[0])){if(x>a)break;if(y>a)a=y}return a>=b}
 const paints=['fill','stroke','fillRect','strokeRect','clearRect','fillText','strokeText','drawImage','putImageData','drawFocusIfNeeded'];
 for(const k of paints)P[k]=function(...a){
  const s=state(this);
  if(G.started&&!G.inSeek)doubt('draws outside the timeline');
  const u=under(this,s),h=fresh();text(h,k);put(h,u.a);put(h,u.b);
  if(k==='fill'||k==='stroke'){put(h,s.path.a);put(h,s.path.b)}
  for(const v of a)value(h,v);
  if(k==='putImageData')doubt('writes pixels');
  if(k==='clearRect'){const [x,y,w,q]=a,m=tf(this,s);if(!s.clip&&!m.b&&!m.c&&m.a>0&&m.d>0&&m.a*x+m.e<=0&&m.a*(x+w)+m.e>=s.canvas.width)s.cover.push([Math.ceil(m.d*y+m.f-1e-6),Math.floor(m.d*(y+q)+m.f+1e-6)])}
  if(k==='fillRect'&&typeof s.vals[FILL]==='string'&&s.vals[FILL][0]==='#')covers(this,s,...a);
  if(k==='drawImage'&&a[0] instanceof HTMLImageElement&&/\.jpe?g$/i.test(localName(a[0].currentSrc||a[0].src)||'')&&a[0].naturalWidth)
   a.length===3?covers(this,s,a[1],a[2],a[0].naturalWidth,a[0].naturalHeight):covers(this,s,...a.slice(-4));
  if(G.inSeek)s.moved=true;s.any=true;put(s.frame,h.a);put(s.frame,h.b);put(s.hist,h.a);put(s.hist,h.b);
 };
 for(const k of ['getImageData','isPointInPath','isPointInStroke','createImageData','beginLayer','endLayer','drawElementImage','drawElement'])if(native[k])P[k]=function(...a){doubt('uses '+k);return native[k].apply(this,a)};
 for(const k of ['createLinearGradient','createRadialGradient','createConicGradient','createPattern'])P[k]=function(...a){const o=native[k].apply(this,a);if(o){const h=fresh();text(h,k);for(const v of a)value(h,v);own.set(o,h)}return o};
 const step=(C,k)=>{const f=C.prototype[k];C.prototype[k]=function(...a){const h=own.get(this);if(h){text(h,k);for(const v of a)value(h,v)}else doubt('an unknown '+C.name);return f.apply(this,a)}};
 step(CanvasGradient,'addColorStop');step(CanvasPattern,'setTransform');
 const Path=globalThis.Path2D;for(const k of ['addPath','closePath','moveTo','lineTo','bezierCurveTo','quadraticCurveTo','arc','arcTo','ellipse','rect','roundRect'])step(Path,k);
 globalThis.Path2D=new Proxy(Path,{construct(T,a){const o=Reflect.construct(T,a),h=fresh();text(h,'path');for(const v of a)value(h,v);own.set(o,h);return o}});
 const C=HTMLCanvasElement.prototype,get=C.getContext;
 C.getContext=function(kind,...a){if(kind!=='2d'){doubt('uses '+kind);return get.call(this,kind,...a)}const c=get.call(this,kind,...a);if(c)state(c).ctx=c;return c};
 for(const k of ['width','height']){const d=Object.getOwnPropertyDescriptor(C,k);Object.defineProperty(C,k,{...d,set(v){d.set.call(this,v);const s=ctxs.get(this);if(s)wipe(s,s.ctx)}})}
 for(const k of ['toDataURL','toBlob','captureStream','transferControlToOffscreen']){const f=C[k];if(f)C[k]=function(...a){doubt('uses '+k);return f.apply(this,a)}}
 for(const k of ['OffscreenCanvas','createImageBitmap','Worker','Animation'])if(globalThis[k]){const f=globalThis[k];globalThis[k]=new Proxy(f,{construct(T,a){doubt('uses '+k);return Reflect.construct(T,a)},apply(T,t,a){doubt('uses '+k);return Reflect.apply(T,t,a)}})}
 for(const k of ['scrollTop','scrollLeft']){const d=Object.getOwnPropertyDescriptor(Element.prototype,k);Object.defineProperty(Element.prototype,k,{...d,set(v){if(v)doubt('scrolls');d.set.call(this,v)}})}
 for(const k of ['scrollTo','scrollBy','scroll','scrollIntoView','attachShadow','animate']){const f=Element.prototype[k];Element.prototype[k]=function(...a){doubt('uses '+k);return f.apply(this,a)}}
 for(const [o,k] of [[HTMLDialogElement.prototype,'showModal'],[HTMLElement.prototype,'showPopover'],[HTMLElement.prototype,'togglePopover'],[Document.prototype,'startViewTransition']]){const f=o[k];if(f)o[k]=function(...a){doubt('uses '+k);return f.apply(this,a)}}
 // ---- the page itself: everything that shows, as text. An element that shows nothing and moves nothing is left out.
 // Whether it shows is asked anew at every frame and never remembered: a class, a style, a variable or a data attribute anywhere above it can
 // change the answer (the browser's own style objects are live, so asking again is cheap).
 const styles=new WeakMap();let positional=false,forced=false;
 const watcher=new MutationObserver(()=>doubt('the page changes outside the timeline'));   // what a seek changes is taken from it before it can speak
 function look(e){
  let c=styles.get(e);if(!c)styles.set(e,c=getComputedStyle(e));
  if(/[1-9]/.test(c.transitionDuration))doubt('css transitions');
  if(c.display==='none')return {none:true};
  return {free:c.position==='absolute'||c.position==='fixed',clear:c.opacity==='0',hidden:c.visibility!=='visible'};
 }
 const urls=/url\((['"]?)(.*?)\1\)/g;
 const follow=new Set();
 function attributes(e,h){
  for(const a of e.attributes){
   text(h,a.name);let v=a.value;const refs=[];
   if(a.name==='src'||a.name==='href'||a.name==='xlink:href'||a.name==='poster'){if(v[0]==='#')refs.push(v.slice(1));v=asset(v)}
   else if(v.includes('url('))v=v.replace(urls,(m,q,u)=>{if(u[0]==='#')refs.push(u.slice(1));return 'url('+asset(u)+')'});
   text(h,v);for(const id of refs)refers(h,id);
  }
 }
 // A drawing that another element points at (<use>, a gradient, a mask) shows there even when its own place on the page does not.
 function refers(h,id){
  const e=document.getElementById(id);if(!e||follow.has(id))return;
  follow.add(id);
  for(let p=e.parentElement;p;p=p.parentElement)for(const a of p.attributes){text(h,a.name);text(h,a.value)}
  (function all(e){put(h,24);text(h,e.tagName);attributes(e,h);if(/^(canvas|foreignObject)$/i.test(e.tagName))doubt('points at a '+e.tagName.toLowerCase());
   for(let c=e.firstChild;c;c=c.nextSibling)if(c.nodeType===1)all(c);else if(c.nodeType===3&&c.data.trim())text(h,c.data)})(e);
  follow.delete(id);
 }
 function shown(e,h){
  const t=e.tagName;if(t==='SCRIPT'||t==='AUDIO'||t==='TEMPLATE'||t==='NOSCRIPT')return;
  if(!(e instanceof SVGElement)||t==='svg'){
   const k=look(e);if(/(^|[\s;])animation(-name)?:/.test(e.getAttribute('style')||''))doubt('css animations');
   if(k.none||(k.free&&(k.clear||(k.hidden&&!forced&&!e.querySelector('[style*="visibility"],[style*="all:"],[visibility]'))))){if(positional)put(h,99);return}
  }
  put(h,20);text(h,t);attributes(e,h);
  if(t==='INPUT'||t==='TEXTAREA'||t==='SELECT'||t==='OPTION'){put(h,25);text(h,String(e.value));put(h,(e.checked?1:0)|(e.indeterminate?2:0)|(e.selected?4:0));num(h,e.selectedIndex??-1)}   // what a script put in a field is in no attribute
  if(t==='IFRAME'||t==='OBJECT'||t==='EMBED')doubt('a page inside the page');
  if(t==='CANVAS'){
   const s=ctxs.get(e);
   if(s){let r=e.getBoundingClientRect(),a=r.top,b=r.bottom;const zoom=r.height/e.height||1;
    for(let p=e.parentElement;p;p=p.parentElement)if(getComputedStyle(p).overflowY!=='visible'){const q=p.getBoundingClientRect();a=Math.max(a,q.top);b=Math.min(b,q.bottom)}
    a=Math.max(0,a,0);b=Math.min(b,innerHeight);
    if(b>a){const y0=Math.max(0,Math.floor((a-r.top)/zoom)),y1=Math.min(e.height,Math.ceil((b-r.top)/zoom));
     const f=covered(s,y0,y1)?s.frame:s.hist;if(f===s.hist&&s.moved)G.carried.push(G.at);put(h,f.a);put(h,f.b)}
   }
  }
  if(e.shadowRoot)doubt('a shadow root');
  for(let c=e.firstChild;c;c=c.nextSibling)if(c.nodeType===1)shown(c,h);else if(c.nodeType===3&&c.data.trim()){put(h,21);text(h,c.data)}
  put(h,22);
 }
 function sheets(){
  const h=fresh(),out=[];
  const add=s=>{let rules;try{rules=[...s.cssRules]}catch{return doubt('a style sheet that cannot be read')}for(const r of rules){text(h,r.cssText);out.push(r);if(r instanceof CSSImportRule&&r.styleSheet)add(r.styleSheet)}};
  for(const s of document.styleSheets)add(s);for(const s of document.adoptedStyleSheets)add(s);
  return [hex(h),out];
 }
 // The page drew its first picture while loading. One frame is one seek, exactly as the timeline is played for a render.
 G.read=async(from,to,fps)=>{
  const root=document.querySelector('[data-composition-id]'),tl=globalThis.__timelines?.[root?.dataset.compositionId];
  if(!root||!tl)throw Error('no timeline');
  if(Object.keys(globalThis.__timelines).length!==1)doubt('more than one timeline');
  const [css,rules]=sheets();
  const selectors=rules.map(r=>r.cssRules?.length?r.cssText:r.selectorText||'').join('\n'),every=rules.map(r=>r.cssText).join('\n');
  if(/:has/.test(selectors))doubt('a :has rule');
  // Its clock is not the timeline's: what it shows at a frame cannot be read here. Any mention counts, whether it runs or not.
  if(/@(-webkit-)?keyframes/.test(every)||/[\s;{]animation(-name)?:(?!\s*none\s*[;}])/.test(every)||document.querySelector('animate,animateTransform,animateMotion,set'))doubt('css animations');
  if(/transition(-duration)?:(?!\s*(none|all)\s*[;}])[^;}]*([1-9]|var\()/.test(every))doubt('css transitions');
  positional=/:nth|:first|:last|:only|:has|:empty|[+~]/.test(selectors);
  forced=/visibility:(?!\s*(hidden|collapse|inherit|unset)\b)|[\s;{]all:/.test(every);
  const cssFiles=new Set();for(const r of rules)for(const m of r.cssText.matchAll(urls)){const n=localName(m[2]);if(n!==null)cssFiles.add(n)}
  watcher.observe(document.documentElement,{attributes:true,childList:true,characterData:true,subtree:true});
  const audio=[...document.querySelectorAll('audio,video')].map(e=>e.tagName+[...e.attributes].map(a=>a.name+'='+a.value).join(';'));
  G.started=true;const codes=[];tl.pause();
  for(let f=from;f<to;f++){
   G.inSeek=true;G.at=f;
   if(f===from)tl.totalTime((f+1)/fps,false);                         // so that the first frame of a quarter is a move too, and gets drawn
   for(const s of ctxs.values()){s.frame=fresh();s.any=false;s.cover=[]}
   tl.totalTime(f/fps,false);
   G.inSeek=false;
   if(sheets()[0]!==css)doubt('the style sheet changes while it plays');
   const h=fresh();
   for(const e of [document.documentElement,document.body])for(const a of e.attributes){text(h,a.name);text(h,a.value)}
   for(let c=document.body.firstChild;c;c=c.nextSibling)if(c.nodeType===1)shown(c,h);
   codes.push(hex(h));watcher.takeRecords();
   if(f%60===0)await new Promise(r=>setTimeout(r));
  }
  if(document.getAnimations().length)doubt('animations outside the timeline');
  await new Promise(r=>setTimeout(r,60));
  if(sheets()[0]!==css)doubt('the style sheet changes while it plays');
  return {codes,css,cssFiles:[...cssFiles].sort(),media:audio,root:[...root.attributes].filter(a=>a.name.startsWith('data-')).map(a=>a.name+'='+a.value),carried:G.carried,unsure:[...unsure]};
 };
}

function chrome(){
 const base=path.join(os.homedir(),'.cache/hyperframes/chrome/chrome-headless-shell');
 for(const v of fs.readdirSync(base).sort().reverse())for(const d of fs.readdirSync(path.join(base,v)))for(const f of ['chrome-headless-shell.exe','chrome-headless-shell']){const p=path.join(base,v,d,f);if(fs.existsSync(p))return p}
 throw Error('no browser');
}

async function main([project,count,assetFile,out]){
 const began=Date.now(),base=fs.realpathSync(project),total=Number(count),assets=JSON.parse(fs.readFileSync(assetFile,'utf8')),missing=new Set();
 const server=http.createServer((q,r)=>{
  const name=decodeURIComponent(new URL(q.url,'http://x').pathname.slice(1)),file=path.resolve(base,name),type=TYPES[path.extname(file).toLowerCase()];
  if(!type||!file.startsWith(base+path.sep)||!fs.existsSync(file)){if(type)missing.add(name);r.writeHead(404);return r.end()}
  r.writeHead(200,{'content-type':type,'cache-control':'max-age=600'});fs.createReadStream(file).pipe(r);
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const origin='http://127.0.0.1:'+server.address().port;let browser;
 const parent=process.ppid,orphan=setInterval(()=>{try{process.kill(parent,0)}catch{browser?.process()?.kill();process.exit(87)}},2000);
 try{
  browser=await puppeteer.launch({executablePath:chrome(),headless:'shell',args:['--no-sandbox','--disable-gpu','--force-device-scale-factor=1','--disable-background-timer-throttling','--disable-renderer-backgrounding','--mute-audio']});
  const lanes=LANES(total),size=Math.ceil(total/lanes),errors=[];
  const parts=await Promise.all(Array.from({length:lanes},async(_,k)=>{
   const from=k*size,to=Math.min(total,from+size);if(from>=to)return null;
   const context=await browser.createBrowserContext(),page=await context.newPage();
   page.on('pageerror',e=>errors.push(e.message));
   await page.setViewport({width:1080,height:1920});
   await page.evaluateOnNewDocument(hook,assets);
   await page.goto(origin+'/index.html',{waitUntil:'networkidle0',timeout:90000});
   await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode().catch(()=>{})));
    const end=Date.now()+20000;while((!globalThis.__timelines||!Object.keys(globalThis.__timelines).length||globalThis.skyReady===false)&&Date.now()<end)await new Promise(r=>setTimeout(r,50));await new Promise(r=>setTimeout(r,100))});
   return page.evaluate((a,b)=>globalThis.__look.read(a,b,30),from,to);
  }));
  const good=parts.filter(Boolean),one=good[0],unsure=new Set(good.flatMap(p=>p.unsure));
  for(const e of errors)unsure.add('page error: '+e);
  for(const m of missing)if(!/favicon/.test(m))unsure.add('missing file: '+m);
  // A canvas that keeps something from the frames before it: a change could reach further than the reader of one quarter sees.
  const carried=new Set(good.flatMap(p=>p.carried));if(carried.size)unsure.add('a canvas keeps earlier frames ('+carried.size+' frames, first '+Math.min(...carried)+')');
  if(good.some(p=>p.css!==one.css))unsure.add('the pages disagree');
  fs.writeFileSync(out+'.tmp',JSON.stringify({schema:1,frames:good.flatMap(p=>p.codes),css:one.css,cssFiles:one.cssFiles,media:one.media,root:one.root,carried:[...carried],unsure:[...unsure].sort(),seconds:(Date.now()-began)/1000}));fs.renameSync(out+'.tmp',out);  // whoever waits for it need not wait for the browser to close
 }finally{clearInterval(orphan);await browser?.close().catch(()=>{});server.closeAllConnections?.();server.close()}
}
main(process.argv.slice(2)).catch(e=>{console.error('[look_frames] '+(e.stack||e));process.exit(1)});
