// Supplementary layout auditor for the long-form kit: what `hyperframes check` does not look at.
//   text_edge_tight      text closer than a few px to the inside edge of its card (or past it, on a card the check does not count as a box)
//   text_cut             a line of text cut off sideways by a crop two or more levels up (the check sees only the nearest box)
//   line_over_text       a thin stroke through text: a ::before/::after line, a rule, a box outline or border, a connector
//   strike_through       the same, when a drawn line element runs through the middle of a whole text line (reported, meant)
//   graphic_over_text    an icon or picture sitting on text that has no plate of its own
//   text_touches_text    two texts whose glyphs touch, below the overlap `hyperframes check` calls content_overlap
// Same bundler, browser and exact-time seek as `hyperframes snapshot` (through tools/beat_render/hf.mjs). Read-only apart
// from HyperFrames' own cache, so layout_gate.py runs it on a copy.
//   node templates/charcoal/build_kit/layout_audit.mjs JOB.json
// JOB: {project, times:[global seconds], out, minPad?:6, dump?:[selectors]}   ->   out: {findings:[{time,code,host,selector,text,detail,...}], ...}
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {hf,PINNED} from '../../../tools/beat_render/hf.mjs';
import {measureRows} from '../../../tools/beat_render/measure.mjs';

const {bundleWithLocalizedFonts}=await hf('bundleWithLocalizedFonts');
const {serveStaticProjectHtml}=await hf('staticProjectServer');
const {openSettledCompositionPage}=await hf('captureCompositionFrame');

// Runs in the page at one moment. Everything it reports is something on screen then.
export function audit(opts){
 const W=innerWidth,H=innerHeight,out=[],minPad=opts.minPad??6;
 const rgba=c=>{const m=/rgba?\(([^)]+)\)/.exec(c||'');if(!m)return [0,0,0,0];const p=m[1].split(/[,/ ]+/).filter(Boolean).map(Number);return [p[0],p[1],p[2],p.length>3?p[3]:1]};
 const alpha=c=>rgba(c)[3];
 const px=v=>Number.parseFloat(v)||0;
 const R=(l,t,r,b)=>({left:l,top:t,right:r,bottom:b,width:r-l,height:b-t});
 const rectOf=n=>{const b=n.getBoundingClientRect();return R(b.left,b.top,b.right,b.bottom)};
 const cross=(a,b)=>{const l=Math.max(a.left,b.left),t=Math.max(a.top,b.top),r=Math.min(a.right,b.right),bt=Math.min(a.bottom,b.bottom);return r>l&&bt>t?R(l,t,r,bt):null};
 const round=r=>({x:Math.round(r.left),y:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height)});
 const styles=new Map(),S=n=>{let s=styles.get(n);if(!s){s=getComputedStyle(n);styles.set(n,s)}return s};
 const shown=new Map();
 // Effective opacity down the ancestor chain; 0 when anything on the way is not drawn.
 const opacity=n=>{
  if(!(n instanceof Element))return 1;
  if(shown.has(n))return shown.get(n);
  const s=S(n);
  const o=s.display==='none'||s.visibility==='hidden'?0:Number(s.opacity)*opacity(n.parentElement);
  shown.set(n,o);return o;
 };
 const waived=(n,names)=>!!n.closest(names.map(x=>`[${x}]`).join(','));
 const ignored=n=>waived(n,['data-layout-ignore'])||n.closest("[data-layout-check='ignore']");
 const hostOf=n=>{const h=n.closest('[data-composition-id]');return h?h.getAttribute('data-composition-id'):''};
 const sel=n=>{
  if(n.id)return '#'+n.id;
  const parts=[];
  for(let p=n;p instanceof Element&&parts.length<4;p=p.parentElement){
   if(p.id){parts.unshift('#'+p.id);break}
   const cls=(p.getAttribute('class')||'').trim().split(/\s+/).filter(Boolean).slice(0,2).join('.');
   const i=[...p.parentElement?.children||[]].filter(c=>c.tagName===p.tagName).indexOf(p)+1;
   parts.unshift(p.tagName.toLowerCase()+(cls?'.'+cls:'')+`:nth-of-type(${i})`);
  }
  return parts.join(' > ');
 };
 const clipsTo=n=>{                                               // the window the ancestors' overflow leaves
  let c=R(0,0,W,H);
  for(let p=n;p instanceof Element;p=p.parentElement){
   const s=S(p);
   if(/hidden|clip|scroll|auto/.test(s.overflowX+s.overflowY)&&p!==document.documentElement&&p!==document.body){const r=rectOf(p);c=R(Math.max(c.left,r.left),Math.max(c.top,r.top),Math.min(c.right,r.right),Math.min(c.bottom,r.bottom))}
  }
  return c;
 };
 const stage=(()=>{const n=document.querySelector('#stage')||document.body;return rgba(S(n).backgroundColor)})();
 const sameAsStage=c=>{const a=rgba(c);return Math.abs(a[0]-stage[0])+Math.abs(a[1]-stage[1])+Math.abs(a[2]-stage[2])<=6};
 const opaque=n=>alpha(S(n).backgroundColor)>=.9||(n.tagName==='IMG'||n.tagName==='VIDEO'||n.tagName==='CANVAS');
 // The rings a box-shadow draws with no blur: [{spread,inset,color}]
 const rings=s=>{
  const v=s.boxShadow;if(!v||v==='none')return [];
  return v.split(/,(?![^(]*\))/).map(part=>{
   const col=/rgba?\([^)]+\)/.exec(part),nums=part.replace(/rgba?\([^)]+\)/,'').match(/-?[\d.]+px/g)||[];
   const [x,y,blur,spread]=nums.map(px);
   return {x:x||0,y:y||0,blur:blur||0,spread:spread||0,inset:/inset/.test(part),a:col?alpha(col[0]):1};
  }).filter(r=>r.blur===0&&r.spread>0&&Math.abs(r.x)<=1&&Math.abs(r.y)<=1&&r.a>.3);
 };
 const round50=(s,r)=>px(s.borderTopLeftRadius)>Math.min(r.width,r.height)*.2;

 // ---- what is on screen ----
 const els=[],texts=[];
 const walk=n=>{
  if(opacity(n)<.05||ignored(n))return;
  const tag=n.tagName;
  if(tag==='SCRIPT'||tag==='STYLE'||tag==='TEMPLATE'||tag==='AUDIO')return;
  els.push(n);
  if(n instanceof SVGElement&&tag.toLowerCase()!=='svg')return;      // shapes are read from their <svg>
  for(const c of n.childNodes){
   if(c.nodeType===1)walk(c);
   else if(c.nodeType===3&&c.nodeValue.trim()&&!(n instanceof SVGElement)){
    const range=document.createRange();range.selectNodeContents(c);
    const clip=clipsTo(n),fs=px(S(n).fontSize);
    const raw=[...range.getClientRects()].map(b=>R(b.left,b.top,b.right,b.bottom));
    const lines=raw.map(b=>cross(b,clip)).filter(r=>r&&r.width>1&&r.height>1);
    if(!lines.length)continue;
    // How much of a line a crop hides sideways, where part of that line still shows.
    // Off the canvas edge does not count: that is an entrance, and `hyperframes check` has canvas_overflow for it.
    const cut=Math.max(0,...raw.map(b=>{const c=cross(b,clip),v=cross(b,R(0,0,W,H));return c&&v&&c.width>4&&c.height>b.height*.6?v.width-c.width:0}));
    // The glyphs' own band inside the line box (caps to baseline, roughly): what a line through text actually hits.
    const ink=lines.map(r=>{const full=Math.max(r.height,fs*1.05);return R(r.left,r.top+full*.24,r.right,r.bottom-full*.2)}).filter(r=>r.height>1);
    const u=lines.reduce((a,r)=>R(Math.min(a.left,r.left),Math.min(a.top,r.top),Math.max(a.right,r.right),Math.max(a.bottom,r.bottom)));
    const ui=ink.length?ink.reduce((a,r)=>R(Math.min(a.left,r.left),Math.min(a.top,r.top),Math.max(a.right,r.right),Math.max(a.bottom,r.bottom))):u;
    texts.push({el:n,text:c.nodeValue.replace(/\s+/g,' ').trim(),lines,ink,union:u,inkUnion:ui,fs,cut});
   }
  }
 };
 for(const root of document.querySelectorAll('[data-composition-id]'))if(!root.parentElement?.closest('[data-composition-id]'))walk(root);
 const onScreen=texts.filter(t=>cross(t.union,R(0,0,W,H)));
 const stackAt=(x,y)=>document.elementsFromPoint(Math.min(W-1,Math.max(0,x)),Math.min(H-1,Math.max(0,y)));
 const solid=(n,a)=>(alpha(S(n).backgroundColor)>=a||n.tagName==='IMG'||n.tagName==='VIDEO'||n.tagName==='CANVAS')&&opacity(n)>=.5;
 // Text that something else already covers or dims at this point is `hyperframes check`'s text_occluded, or a backdrop; not ours.
 const buried=(t,x,y,except)=>{
  const stack=stackAt(x,y),i=stack.indexOf(t.el);
  if(i<0)return !stack.some(c=>t.el.contains(c));
  return stack.slice(0,i).some(c=>c!==except&&!c.contains(t.el)&&!t.el.contains(c)&&solid(c,.5));
 };
 const mid=r=>[(r.left+r.right)/2,(r.top+r.bottom)/2];

 // ---- 1. text against the inside edge of its card ----
 const cardOf=n=>{
  for(let p=n;p instanceof Element;p=p.parentElement){
   if(p.hasAttribute('data-composition-id'))return null;
   const s=S(p),r=rectOf(p);
   if(r.width*r.height>W*H*.5)return null;
   const bg=alpha(s.backgroundColor)>=.5&&!sameAsStage(s.backgroundColor);
   const border=['Top','Right','Bottom','Left'].filter(k=>px(s[`border${k}Width`])>0&&s[`border${k}Style`]!=='none'&&alpha(s[`border${k}Color`])>.3).length>=3;
   const ring=rings(s).length>0;
   if(!(bg||border||ring))continue;
   if(s.display.startsWith('inline')&&!s.display.startsWith('inline-')&&px(s.paddingLeft)+px(s.paddingRight)===0)continue;   // a highlighter mark hugs its words on purpose
   if(round50(s,r))return null;
   return {el:p,inner:R(r.left+px(s.borderLeftWidth),r.top+px(s.borderTopWidth),r.right-px(s.borderRightWidth),r.bottom-px(s.borderBottomWidth)),clips:/hidden|clip/.test(s.overflowX+s.overflowY)};
  }
  return null;
 };
 for(const t of onScreen){
  if(waived(t.el,['data-layout-allow-overflow','data-layout-bleed']))continue;
  const card=cardOf(t.el);if(!card)continue;
  const g={left:t.union.left-card.inner.left,right:card.inner.right-t.union.right,top:t.inkUnion.top-card.inner.top,bottom:card.inner.bottom-t.inkUnion.bottom};
  // Only text that belongs in the card: mostly inside it.
  const inside=cross(t.union,card.inner);
  if(!inside||inside.width*inside.height<t.union.width*t.union.height*.5)continue;
  const tight=Object.entries(g).filter(([k,v])=>v<(k==='left'||k==='right'?minPad:Math.min(4,minPad)));
  if(!tight.length)continue;
  const outside=tight.some(([,v])=>v<-2);
  if(outside&&card.clips)continue;                                // a crop cuts it; `hyperframes check` reports clipped text
  if(buried(t,...mid(t.lines[0]),card.el))continue;
  out.push({code:outside?'text_outside_card':'text_edge_tight',host:hostOf(t.el),selector:sel(t.el),container:sel(card.el),text:t.text.slice(0,80),
   detail:tight.map(([k,v])=>`${k} ${v.toFixed(1)}px`).join(', '),rect:round(t.union)});
 }

 // ---- 1b. a line of text cut off sideways by a crop (a card or tile with overflow hidden, at any depth) ----
 for(const t of onScreen){
  if(t.cut<6||waived(t.el,['data-layout-allow-overflow','data-layout-bleed'])||buried(t,...mid(t.lines[0]),null))continue;
  out.push({code:'text_cut',host:hostOf(t.el),selector:sel(t.el),container:'',text:t.text.slice(0,80),detail:`${Math.round(t.cut)} px of the line is cut off by a crop`,rect:round(t.union)});
 }

 // ---- 2. thin strokes through text ----
 const strokes=[];
 const strokesOf=(owner,s,r,kind,pseudo)=>{
  const add=(rect,what)=>{if(rect.width>.5&&rect.height>.5)strokes.push({owner,rect,what:kind+what,pseudo})};
  const thin=Math.min(r.width,r.height),long=Math.max(r.width,r.height);
  if(alpha(s.backgroundColor)>.3&&thin<=8&&thin>0&&long>=20)add(r,'line');
  const b={t:px(s.borderTopWidth),r:px(s.borderRightWidth),b:px(s.borderBottomWidth),l:px(s.borderLeftWidth)};
  const on=k=>s[`border${k}Style`]!=='none'&&alpha(s[`border${k}Color`])>.3;
  if(!round50(s,r)){
   if(b.t&&on('Top'))add(R(r.left,r.top,r.right,r.top+b.t),'border');
   if(b.b&&on('Bottom'))add(R(r.left,r.bottom-b.b,r.right,r.bottom),'border');
   if(b.l&&on('Left'))add(R(r.left,r.top,r.left+b.l,r.bottom),'border');
   if(b.r&&on('Right'))add(R(r.right-b.r,r.top,r.right,r.bottom),'border');
   for(const g of rings(s)){
    const w=Math.min(g.spread,8),o=g.inset?R(r.left+b.l,r.top+b.t,r.right-b.r,r.bottom-b.b):R(r.left-g.spread,r.top-g.spread,r.right+g.spread,r.bottom+g.spread);
    if(o.width<4*w||o.height<4*w)continue;
    add(R(o.left,o.top,o.right,o.top+w),'outline');add(R(o.left,o.bottom-w,o.right,o.bottom),'outline');
    add(R(o.left,o.top,o.left+w,o.bottom),'outline');add(R(o.right-w,o.top,o.right,o.bottom),'outline');
   }
  }
 };
 // A ::before/::after box has no rect of its own, so a stand-in with the same computed style is measured in its place.
 const pseudoRect=(n,which)=>{
  const s=getComputedStyle(n,which);
  if(!s.content||s.content==='none'||s.content==='normal'||s.display==='none'||Number(s.opacity)<.05)return null;
  if(s.position!=='absolute'&&s.position!=='fixed')return null;
  const probe=document.createElement('hf-pseudo-probe');
  for(const k of ['position','left','top','right','bottom','width','height','margin','padding','border','boxSizing','transform','transformOrigin','display','inset','borderTop','borderRight','borderBottom','borderLeft'])probe.style[k]=s[k];
  probe.style.visibility='hidden';probe.style.pointerEvents='none';
  if(which==='::before')n.insertBefore(probe,n.firstChild);else n.appendChild(probe);
  const r=rectOf(probe);probe.remove();
  return {s:{backgroundColor:s.backgroundColor,boxShadow:s.boxShadow,borderTopWidth:s.borderTopWidth,borderRightWidth:s.borderRightWidth,borderBottomWidth:s.borderBottomWidth,borderLeftWidth:s.borderLeftWidth,
   borderTopStyle:s.borderTopStyle,borderRightStyle:s.borderRightStyle,borderBottomStyle:s.borderBottomStyle,borderLeftStyle:s.borderLeftStyle,
   borderTopColor:s.borderTopColor,borderRightColor:s.borderRightColor,borderBottomColor:s.borderBottomColor,borderLeftColor:s.borderLeftColor,borderTopLeftRadius:s.borderTopLeftRadius},r};
 };
 for(const n of els){
  if(n instanceof SVGElement)continue;
  const tag=n.tagName;
  if(tag==='IMG'||tag==='VIDEO'||tag==='CANVAS'||tag==='PRE')continue;
  const r=rectOf(n);
  if(r.width*r.height>W*H*.9)continue;
  if(r.width>0||r.height>0)strokesOf(n,S(n),r,'',null);
  for(const which of ['::before','::after']){const p=pseudoRect(n,which);if(p&&(p.r.width>0||p.r.height>0))strokesOf(n,p.s,p.r,which+' ',which)}
 }
 // Is something solid drawn over `owner` at this point? Paint order is read from the hit-test stack where both are present, else from document order.
 const covered=(owner,x,y,pseudo)=>{
  const stack=stackAt(x,y),i=stack.indexOf(owner);
  for(let k=0;k<stack.length;k++){
   const c=stack[k];
   if(c===owner||!opaque(c)||opacity(c)<.6)continue;
   if(c.contains(owner))continue;                                  // an ancestor's fill is under it
   if(pseudo&&owner.contains(c))continue;                          // a positioned pseudo paints over its box's own content
   if(i>=0?k<i:!!(owner.compareDocumentPosition(c)&Node.DOCUMENT_POSITION_FOLLOWING))return true;
  }
  return false;
 };
 const seen=new Set();
 for(const st of strokes){
  if(waived(st.owner,['data-layout-allow-overlap','data-layout-allow-occlusion']))continue;
  const clip=clipsTo(st.pseudo?st.owner:st.owner.parentElement||st.owner),sr=cross(st.rect,clip);if(!sr)continue;
  for(const t of onScreen){
   if(waived(t.el,['data-layout-allow-overlap','data-layout-allow-occlusion']))continue;
   let hit=null,line=null;for(const ink of t.ink){const c=cross(sr,ink);if(c&&Math.min(c.width,c.height)>=1&&Math.max(c.width,c.height)>=4){hit=c;line=ink;break}}
   if(!hit)continue;
   // A drawn line (a real element, not a pseudo-element) through the middle of the whole text line is a strike-through.
   const cy=(hit.top+hit.bottom)/2,strike=st.what==='line'&&hit.width>=line.width*.9&&cy>line.top+line.height*.2&&cy<line.bottom-line.height*.2;
   const x=(hit.left+hit.right)/2,y=(hit.top+hit.bottom)/2;
   if(covered(st.owner,x,y,st.pseudo)||buried(t,x,y,st.owner))continue;
   const key=sel(st.owner)+(st.pseudo||'')+'|'+sel(t.el);if(seen.has(key))continue;seen.add(key);
   out.push({code:strike?'strike_through':'line_over_text',host:hostOf(t.el),selector:sel(t.el),container:sel(st.owner)+(st.pseudo||''),text:t.text.slice(0,80),detail:`${st.what} of ${sel(st.owner)} crosses the text`,rect:round(hit)});
  }
 }

 // ---- 3. an icon or picture on text that has no plate ----
 const graphics=[];
 for(const n of els){
  const tag=n.tagName.toLowerCase();
  if(tag==='svg'){
   const clip=clipsTo(n.parentElement||n);
   for(const shape of n.querySelectorAll('path,circle,rect,line,polyline,polygon,ellipse')){
    if(opacity(shape)<.3)continue;
    const s=S(shape);if((s.fill==='none'||alpha(s.fill)<.3)&&(s.stroke==='none'||alpha(s.stroke)<.3))continue;
    const r=cross(rectOf(shape),clip);if(r&&r.width>=3&&r.height>=3)graphics.push({owner:n,rect:r});
   }
  }else if(tag==='img'){
   const r=cross(rectOf(n),clipsTo(n.parentElement||n));if(r&&r.width>=8&&r.height>=8&&r.width*r.height<W*H*.5)graphics.push({owner:n,rect:r,img:true});
  }
 }
 const gseen=new Set();
 for(const g of graphics){
  if(waived(g.owner,['data-layout-allow-overlap','data-layout-allow-occlusion']))continue;
  for(const t of onScreen){
   if(g.owner.contains(t.el)||waived(t.el,['data-layout-allow-overlap','data-layout-allow-occlusion']))continue;
   let hit=null,area=0,total=0;
   for(const ink of t.ink){total+=ink.width*ink.height;const c=cross(g.rect,ink);if(c){area+=c.width*c.height;if(!hit||c.width*c.height>hit.width*hit.height)hit=c}}
   if(!hit||hit.width<4||hit.height<3||area<Math.max(60,Math.min(total*.08,250)))continue;
   const key=sel(g.owner)+'|'+sel(t.el);if(gseen.has(key))continue;
   // Text on its own solid plate over a picture is a caption, not a collision; a picture over a solid plate of the text hides it, which `hyperframes check` reports.
   const x=(hit.left+hit.right)/2,y=(hit.top+hit.bottom)/2,stack=stackAt(x,y);
   if(buried(t,x,y,g.owner)||covered(g.owner,x,y,null))continue;   // a solid plate between the picture and the text makes it a caption
   const gi=stack.indexOf(g.owner),ti=stack.findIndex(c=>c===t.el||c.contains(t.el)&&c!==document.body&&!c.contains(g.owner));
   if(g.img){
    if(gi<0)continue;
    const plate=stack.slice(0,gi).some(c=>(c===t.el||c.contains(t.el))&&!c.contains(g.owner)&&alpha(S(c).backgroundColor)>=.6);
    if(plate)continue;
    if(ti<0||ti>gi)continue;                                       // text is under the picture: text_occluded's job
   }else{
    const between=stack.some(c=>c!==g.owner&&!c.contains(g.owner)&&(c===t.el||c.contains(t.el))&&alpha(S(c).backgroundColor)>=.6);
    if(between&&(gi<0||ti<gi))continue;                            // the text carries its own plate above the icon
   }
   gseen.add(key);
   out.push({code:'graphic_over_text',host:hostOf(t.el),selector:sel(t.el),container:sel(g.owner),text:t.text.slice(0,80),detail:`${g.img?'picture':'icon'} ${sel(g.owner)} and the text share ${Math.round(hit.width)}x${Math.round(hit.height)} px`,rect:round(hit)});
  }
 }
 // ---- 4. two texts whose glyph bands touch (a smaller overlap than `hyperframes check` counts as content_overlap) ----
 const flow=n=>/static|relative|sticky/.test(S(n).position);
 const grid=n=>{for(let p=n.parentElement;p;p=p.parentElement){const d=S(p).display;if(d.includes('flex')||d.includes('grid'))return p}return null};
 const tseen=new Set();
 for(let i=0;i<onScreen.length;i++)for(let j=i+1;j<onScreen.length;j++){
  const a=onScreen[i],b=onScreen[j];
  if(a.el===b.el||a.el.contains(b.el)||b.el.contains(a.el)||!cross(a.inkUnion,b.inkUnion))continue;
  if(a.el.parentElement===b.el.parentElement&&flow(a.el)&&flow(b.el))continue;      // laid out together: leading, not a collision
  if(flow(a.el)&&flow(b.el)&&grid(a.el)&&grid(a.el)===grid(b.el))continue;
  let hit=null,area=0;
  for(const x of a.ink)for(const y of b.ink){const c=cross(x,y);if(c){area+=c.width*c.height;if(!hit||c.width*c.height>hit.width*hit.height)hit=c}}
  if(!hit||hit.width<3||hit.height<3)continue;
  const small=Math.min(a.ink.reduce((v,r)=>v+r.width*r.height,0),b.ink.reduce((v,r)=>v+r.width*r.height,0));
  if(area<Math.max(30,Math.min(small*.05,200)))continue;
  if([a,b].some(t=>waived(t.el,['data-layout-allow-overlap'])))continue;
  const [x,y]=mid(hit);
  if(buried(a,x,y,b.el)||buried(b,x,y,a.el))continue;
  const key=sel(a.el)+'|'+sel(b.el);if(tseen.has(key))continue;tseen.add(key);
  out.push({code:'text_touches_text',host:hostOf(a.el),selector:sel(a.el),container:sel(b.el),text:a.text.slice(0,80),detail:`shares ${Math.round(hit.width)}x${Math.round(hit.height)} px of glyph band with "${b.text.slice(0,40)}"`,rect:round(hit)});
 }
 const dump=(opts.dump||[]).map(q=>[...document.querySelectorAll(q)].map(n=>({q,sel:sel(n),opacity:+opacity(n).toFixed(2),rect:round(rectOf(n)),text:(n.textContent||'').replace(/\s+/g,' ').trim().slice(0,50)}))).flat();
 return {findings:out,texts:onScreen.length,dump};
}

// layout_shards.mjs measures with the same audit() on its own pages.
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url))await run();
async function run(){
const job=JSON.parse(fs.readFileSync(process.argv[2]));
const project=path.resolve(job.project);
const html=await bundleWithLocalizedFonts(project),server=await serveStaticProjectHtml(project,html);
const errors=[],failed=[];
let browser,result;
try{
 const opened=await openSettledCompositionPage(html,server.url,{renderReadyTimeoutMs:45000,renderReadyWarningSuffix:'the layout audit cannot run',
  beforeNavigate:async page=>{
   page.on('pageerror',e=>errors.push(e.message));
   page.on('response',r=>{if(r.status()>=400&&!/favicon/.test(r.url()))failed.push(`${r.status()} ${new URL(r.url()).pathname}`)});
  }});
 browser=opened.browser;
 if(opened.renderReadyTimedOut)throw Error('Composition runtime did not become ready');
 const page=opened.page;
 page.setDefaultTimeout?.(60000);
 const started=performance.now(),findings=[],dumps={};
 let texts=0;
 const times=[...new Set(job.times)].sort((a,b)=>a-b);
 async function atTime(time,options,seek,read){
  await seek(time);
  return [time,await read('audit',options)];
 }
 const rows=await measureRows(page,times,{minPad:job.minPad,dump:job.dump},atTime,{audit});
 for(const [time,r] of rows){
  texts+=r.texts;
  for(const f of r.findings)findings.push({time,...f});
  if(r.dump.length)dumps[time]=r.dump;
 }
 result={hyperframes:PINNED,errors,failed_requests:[...new Set(failed)],samples:rows.length,texts,findings,dumps,audit_ms:Math.round(performance.now()-started)};
}finally{
 if(browser)await browser.close();
 await server.close();
}
fs.writeFileSync(job.out+'.tmp',JSON.stringify(result));
fs.renameSync(job.out+'.tmp',job.out);
process.exit(0);
}
