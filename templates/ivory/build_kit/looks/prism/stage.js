// 1080 x 1920 design coordinates. Each frame is a pure function of its seek time.
const canvas=document.getElementById('stage');
let c=canvas.getContext('2d',{alpha:true,willReadFrequently:false});
const BG='#101010', WH='#fafafa', GR='#96969b', RED='#ff4136', MONO='JetBrains Mono', SANS='Figtree';
const PI=Math.PI, TAU=2*PI, rad=a=>a*PI/180, sat=x=>Math.min(1,Math.max(0,x));
const norm=(v,a,b)=>sat((v-a)/(b-a)), lerp=(a,b,p)=>a+(b-a)*p;
const cubic=p=>1-(1-p)**3, qout=p=>1-(1-p)**4, smooth=p=>p*p*(3-2*p);
const both=p=>p<.5?4*p*p*p:1-(-2*p+2)**3/2;
const eased=(t,a,b,f=cubic)=>f(norm(t,a,b));
const bump=p=>1+2.4*(p-1)**3+1.4*(p-1)**2;
const between=(t,a,b)=>t>=a&&t<b;
const rand=n=>{let v=Math.imul((n+3)^0x789ab2,0x45d9f3b);v=Math.imul(v^(v>>>16),0x45d9f3b);return ((v^(v>>>16))>>>0)/4294967296;};
const at=i=>D.words[i].cue??D.words[i].start, W=i=>D.words[i].text;
const cache=new Map(), scratch=new Map(), pics=new Map(), paths=new Map();
const motion={cap:null,full:false,claims:[],metrics:[]};
function state(fn){c.save();try{fn()}finally{c.restore()}}
function group(x,y,scale,angle,fn,opacity=1,sy=scale){
  if(!Number.isFinite(x+y+scale+angle+opacity+sy))throw Error('Invalid transform or opacity. Supply finite coordinates and a single alpha value.');
  if(opacity<=0||Math.abs(scale)<.00001||Math.abs(sy)<.00001)return;
  state(()=>{c.globalAlpha*=sat(opacity);c.translate(x,y);c.rotate(rad(angle));c.scale(scale,sy);fn()});
}
function alpha(v,fn){if(v>0)state(()=>{c.globalAlpha*=sat(v);fn()})}
function buffer(w,h,fn,key=null){
  let o=key===null?null:scratch.get(key);
  if(!o||o.width!==w||o.height!==h){
    o=document.createElement('canvas');o.width=w;o.height=h;
    if(key!==null)scratch.set(key,o);
  }
  let old=c;c=o.getContext('2d');
  c.save();c.clearRect(0,0,w,h);
  try{fn()}finally{c.restore();c=old}
  return o;
}
// Fixed textures are immutable. Only these may be reused across exposures.
// Dynamic paint buffers can keep the same canvas identity while their pixels change.
const lockedArt=new WeakSet();
function fixed(key,w,h,fn){
  if(!cache.has(key)){
    const tex=buffer(w,h,fn);
    lockedArt.add(tex);cache.set(key,tex);
  }
  return cache.get(key);
}
function fade(x,y,u,v,...stops){
  const g=c.createLinearGradient(x,y,u,v);
  stops.forEach((s,i)=>Array.isArray(s)?g.addColorStop(...s):g.addColorStop(i/(stops.length-1),s));return g;
}
function glow(x,y,r,...stops){
  const g=c.createRadialGradient(x,y,0,x,y,r);
  stops.forEach((s,i)=>Array.isArray(s)?g.addColorStop(...s):g.addColorStop(i/(stops.length-1),s));return g;
}
function paint(fill,stroke,lineWidth=1,path=null){
  if(fill){c.fillStyle=fill;path?c.fill(path):c.fill()}
  if(stroke){c.lineWidth=lineWidth;c.strokeStyle=stroke;path?c.stroke(path):c.stroke()}
}
function box(x,y,w,h,r,fill,stroke,width=1){
  if(w<=0||h<=0)return;
  if(!stroke&&!r){c.fillStyle=fill;c.fillRect(x,y,w,h);return}
  c.beginPath();c.roundRect(x,y,w,h,r);paint(fill,stroke,width);
}
function cut(x,y,w,h,r,draw){state(()=>{c.beginPath();c.roundRect(x,y,w,h,r);c.clip();draw()})}
function oval(x,y,rx,ry,fill,line,width=1,rot=0){
  if(rx<=0||ry<=0)return;
  c.beginPath();c.ellipse(x,y,rx,ry,rad(rot),0,TAU);paint(fill,line,width);
}
function dot(x,y,r,color,line,w=1){oval(x,y,r,r,color,line,w)}
function segment(x1,y1,x2,y2,ink,w=1){
  c.beginPath();c.moveTo(x1,y1);c.lineTo(x2,y2);paint(null,ink,w);
}
function shape(s,f,l,w=1){
  let p=paths.get(s);
  if(!p){p=new Path2D(s);if(paths.size<1400)paths.set(s,p)}
  paint(f,l,w,p);
}
function style(size,weight=700,family=SANS,spacing=0){
  if(!Number.isFinite(size)||size<0||!Number.isFinite(spacing))throw Error('Invalid font size or tracking. Check the text arguments.');
  c.font=weight+' '+size+'px "'+family+'"';c.letterSpacing=spacing+'px';
}
function measure(s,size=44,weight=700,family=SANS,spacing=0){
  style(size,weight,family,spacing);return c.measureText(String(s)).width;
}
function text(s,x,y,size=44,color=WH,weight=700,align='left',family=SANS,spacing=0,max=0){
  if(s===undefined||s===null||s==='')return 0;
  style(size,weight,family,spacing);c.textAlign=align;c.textBaseline='alphabetic';c.fillStyle=color;
  const width=c.measureText(String(s)).width;
  if(max&&width>max){
    if(max/width<.86)motion.metrics.push([String(s),Math.round(width),max]);
    c.fillText(String(s),x,y,max);
  }else c.fillText(String(s),x,y);
  return Math.min(width,max||1e5);
}
function centered(s,x,y,size=44,color=WH,w=700,max=0,spacing=0){
  return text(s,x,y,size,color,w,'center',SANS,spacing,max);
}
function mono(s,x,y,size=40,color=WH,w=500,max=0,align='left'){
  return text(s,x,y,size,color,w,align,MONO,0,max);
}
function fitLines(s,width,size=34,weight=400,family=SANS){
  const out=[];
  for(const part of s.split('\n')){
    let line='';
    for(const word of part.split(' ')){
      const trial=line?line+' '+word:word;
      if(line&&measure(trial,size,weight,family)>width){out.push(line);line=word}
      else line=trial;
    }
    out.push(line);
  }
  return out;
}
function shadow(draw,blur=32,y=18,ink='rgba(0,0,0,.6)',x=0){
  state(()=>{c.shadowColor=ink;c.shadowBlur=blur;c.shadowOffsetY=y;c.shadowOffsetX=x;draw()})
}
function pic(key){const p=pics.get(key);if(!p)throw Error('Unknown image '+key);return p}
function film(key,seconds){
  const [fps,n]=D.clips[key];
  return pic(key+'/'+Math.min(n-1,Math.max(0,Math.floor(seconds*fps+.0001))));
}
function put(source,x=540,y=960,scale=1,angle=0,opacity=1,blur=0,sy=scale){
  if(opacity<=0)return;
  group(x,y,scale,angle,()=>{
    if(blur>.25)c.filter='blur('+Math.min(28,blur).toFixed(1)+'px)';
    c.drawImage(source,-source.width/2,-source.height/2);
  },opacity,sy);
}
// Project a textured panel about either local axis. Adjacent strips overlap by
// a subpixel, avoiding the seam between antialiased polygons on tilted panels.
function plane(src,x,y,s=1,rx=0,ry=0,rz=0,opacity=1,depth=1550){
  if(opacity<=0||s<.001)return;
  const w=src.width,h=src.height,horizontal=Math.abs(rx)>Math.abs(ry);
  const a=rad(horizontal?rx:ry),sn=Math.sin(a),cs=Math.cos(a);
  if(Math.abs(a)<.009){put(src,x,y,s,rz,opacity);return}
  group(x,y,s,rz,()=>{
    const length=horizontal?h:w, n=Math.ceil(length/5);
    function project(u){const d=depth/(depth-u*sn);return [u*cs*d,d]}
    for(let i=0;i<n;i++){
      let from=length*i/n,to=length*(i+1)/n;
      const [p,z]=project(from-length/2),[q,z2]=project(to-length/2);
      let d=(z+z2)/2;
      if(q-p<.02)continue;
      if(horizontal)c.drawImage(src,0,from,w,to-from,-w*d/2,p,w*d,q-p+.7);
      else c.drawImage(src,from,0,to-from,h,p,-h*d/2,q-p+.7,h*d);
    }
  },opacity);
}
function grid(t,opacity=1){
  const g=fixed('g',1080,1920,()=>{
    for(let x=30;x<1080;x+=60)segment(x,0,x,1920,'#ffffff08',1.1);
    for(let y=20;y<1920;y+=60)segment(0,y,1080,y,'#ffffff08',1.1);
  });
  alpha(opacity,()=>c.drawImage(g,0,0));
}
function room(x=540,y=1140,intensity=1){
  group(x,y,1,0,()=>{
    c.scale(1,.55);box(-820,-820,1640,1640,0,glow(0,0,820,'#555558','#303033','#10101000'));
  },intensity);
}
function selection(x,y,w,h,age){
  if(D.captionMode==='phone')return;
  const k=eased(age,.054,.111,bump), f=eased(age,.127,.23,smooth);
  if(k<=0)return;
  if(f>0)alpha(f,()=>box(x,y,w,h,0,'rgba(37,125,244,.152)'));
  const across=eased(age,.112,.167,cubic),down=eased(age,.145,.199,smooth);
  if(across>0){
    const a=(1-across)*.5*w,b=(1-down)*.5*h;
    for(const yy of [y,y+h])segment(x+a,yy,x+w-a,yy,'#287ef7',3);
    if(down>0)for(const xx of [x,x+w])segment(xx,y+b,xx,y+h-b,'#287ef7',3);
  }
  if(D.handles===false)return;
  const size=(D.captionMode==='phrase'||D.captionMode==='reserve')?k*(1-smooth(norm(age,.210,.338))):k;
  if(size<.014)return;
  dot(x-2,y-2,size*9.4,'#287ef7','#fff',3*size);
  dot(x+w+2,y+h+2,size*9.4,'#287ef7','#fff',3*size);
}
function prepareCaps(){
  // A manual break is authoritative. Otherwise split at word boundaries by
  // rendered width. A long name is scaled uniformly with both rows.
  for(const ph of captionRows()){
    const words=[];
    for(let i=ph.start;i<=ph.end;i++)words.push(measure(W(i),74,700,SANS,-1.05));
    if(ph.wrap===-1&&words.reduce((a,b)=>a+b,0)+(words.length-1)*23>811){
      let best=Infinity;
      for(let i=1;i<words.length;i++){
        const a=words.slice(0,i).reduce((a,b)=>a+b+23,0),b=words.slice(i).reduce((a,b)=>a+b+23,0);
        let score=Math.max(a,b)+.06*Math.abs(a-b);
        if(score<best){best=score;ph.wrap=ph.start+i}
      }
    }
  }
}
// A phrase entering on a layout cut must not flash at the outgoing
// position for one 60 Hz exposure. Match the 30 fps cut, including
// editorial offsets. Each other word keeps its own recorded time.
const layoutCuts=new Set(D.full.flat());
function captionRows(){
  return D.captionMode==='reel'&&D.reelPhrases?.length?D.reelPhrases:D.phrases;
}
function phraseOnset(row){
  const cue=at(row.start)-.027;
  if(D.captionMode==='kinetic')return cue;
  const start=cue+(row.offset||0)/30;
  const cut=Math.ceil(start*30-1e-7);
  return layoutCuts.has(cut)?cut/30:start;
}
function caption(t){
  const rows=captionRows();
  let ph=rows[0];
  for(const row of rows){
    if(phraseOnset(row)>t)break;
    ph=row;
  }
  let last=ph.start;
  while(last<ph.end&&at(last+1)-.027<=t)last++;
  // In the phrase variant all words arrive as a unit. Keep a fixed slot for
  // every glyph run. The spoken word changes weight without shifting its neighbors.
  const reel=D.captionMode==='reel', reserve=D.captionMode==='reserve';
  const held=D.captionMode!=='kinetic',showWhole=held&&!reel&&!reserve;
  const visible=held&&!reel?ph.end:last;
  const lines=[[]];
  // A full-height proof can split its own two actions around a single
  // line of speech. Leave the type where the presenter just was until
  // the next camera move. A custom baseline is in 1080 x 1920 pixels.
  const lane=motion.full&&typeof captionBaseline==='function'?captionBaseline(t):null;
  if(lane!=null&&(!Number.isFinite(lane)||lane<106||lane>1750))throw Error('Caption outside safe area');
  const directive=motion.pointBelow!=null&&!motion.full&&ph.end===D.words.length-1;
  // Keep the closing pointer on its final mark while the bottom line
  // types in. Still withhold the second row until its spoken entrance.
  const reserveTail=directive&&reel&&ph.wrap>=0&&last>=ph.wrap;
  const fixedEnd=reserve||reserveTail;
  for(let i=ph.start;i<=(reserveTail?ph.end:visible);i++){
    if(lane==null&&(motion.full||directive)&&i===ph.wrap)lines.push([]);
    const picked=i===ph.select;
    const active=i===last||(picked&&i<=last);
    const w=measure(W(i),74,held||active?700:400,SANS,-1.05);
    const correction=held&&!active?(w-measure(W(i),74,400,SANS,-1.05))*.5:0;
    lines[lines.length-1].push({i,w,active,picked,correction});
  }
  const tall=directive&&(reel?ph.wrap>=0:lines.length===2);
  if(tall)box(0,894,1080,94,0,fade(0,899,0,938,'#10101000',BG));
  motion.cap={start:ph.start,last,lines:[]};
  lines.forEach((line,r)=>{
    let width=0;
    for(let j=0;j<line.length;j++){
      const word=line[j];
      if(j>0)width+=word.picked||line[j-1].picked?28:18.4;
      word.x=width;width+=word.w;
    }
    // A longer spoken clause may use the outer 19px on either side.
    // First fit the ordinary 910px measure and preserve the 65px gutter.
    const showArrow=directive&&r===(tall?1:0);
    const maxWidth=showArrow?864:949;
    // Without a selection box the phone version can spend the spare
    // line height on larger type. Preserve the same margins and wraps.
    const phone=D.captionMode==='phone';
    const scale=Math.min(phone?1.112:1,Math.min(maxWidth,Math.max(910,.889*width))/width);
    const cx=540-(tall&&showArrow?36:0),left=cx-width*scale/2,right=cx+width*scale/2;
    const baseline=lane!=null?Math.round(lane):motion.full?384+r*82:tall?981+87*r:1066;
    const row={baseline,left,right,scale,text:line.filter(w=>!fixedEnd||w.i<=last).map(w=>W(w.i)).join(' ')};
    // Prove there is a dark, clean reading field behind each line, including during handoffs.
    if(window.prismAudit&&motion.full){
      const L=Math.max(0,Math.floor(left-19)),R=Math.min(1080,Math.ceil(right+19));
      const p=c.getImageData(L,baseline-(phone?59:51),R-L,phone?80:69).data;
      let occupied=0,max=0;
      for(let i=0;i<p.length;i+=12){
        const level=Math.max(p[i],p[i+1],p[i+2]);max=Math.max(max,level);
        if(level>72)occupied++;
      }
      row.obscured=Math.round(occupied*3000/(p.length/4))/1000;
      row.peak=max;
    }
    motion.cap.lines.push(row);
    const next=ph.end+1<D.words.length?at(ph.end+1)-.027:D.end+10;
    const breath=!held&&next-D.words[ph.end].end>.105?norm(t,next-.081,next-.038):0;
    row.breath=breath;
    if(breath>=1)return;
    group(cx,baseline,scale,0,()=>{
      c.globalAlpha*=1-breath;
      if(showArrow){
        // Keep the sentence fixed. The pointer enters in the right gutter.
        const step=norm(t,motion.pointBelow,motion.pointBelow+.167);
        const ease=cubic(step),ink='#fff';
        if(step>0)group(width/2+(tall?68:55),-25-36*(1-ease)+6.1*ringDown(t-motion.pointBelow-.142,5.2,16.2),(.82+.24*ease)*(motion.arrowScale||1),0,()=>{
          c.beginPath();c.moveTo(0,-34);c.lineTo(0,31);c.moveTo(-24,9);c.lineTo(0,32);c.lineTo(24,9);
          c.lineJoin='round';c.lineCap='round';paint(null,ink,8);
        },ease);
      }
      for(const a of line){
        const age=a.i===0?.21:Math.max(0,t-at(a.i)+.027);
        if(fixedEnd&&a.i>last)continue;
        const p=showWhole?1:eased(age,0,.059), x=a.x-width/2;
        if(a.picked)selection(x-10,-65,a.w+20,82,age);
        state(()=>{
          if(p<.965){c.filter='blur('+(4.02*(1-p)).toFixed(2)+'px)';c.globalAlpha*=.61+.39*p}
          const secondary=reel&&motion.full?'#858585':held&&!reel?(directive?'#dddddf':a.i<last?(motion.full?'#bdbdc0':'#c9c9cc'):(motion.full?'#c8c8cb':'#d6d6d9')):
                               motion.full?'#a4a4a7':'#afafb1';
          text(W(a.i),x+a.correction,3*(1-p),74,a.active?'#fdfdfd':secondary,a.active?700:400,'left',SANS,-1.05);
        });
      }
    });
  });
}
function draw(time){
  // Quantize to the 60 Hz motion clock so seeks from the 30 fps editor are exact.
  const t=Math.min(D.end-1/60,Math.max(0,Math.round(time*60)/60));
  c.setTransform(1,0,0,1,0,0);c.globalAlpha=1;c.filter='none';
  c.lineJoin='round';c.lineCap='round';c.imageSmoothingEnabled=true;c.imageSmoothingQuality='high';
  motion.metrics=[];motion.claims=[];motion.time=t;motion.pointBelow=null;motion.arrowScale=1;
  const frame=Math.floor(t*30+.0001);
  motion.full=D.full.some(([a,b])=>frame>=a&&frame<b);
  c.clearRect(0,0,1080,1920);
  const full=motion.full, height=full?1920:1120;
  box(0,0,1080,height,0,BG);
  // The camera is a single unbroken muted video under the stage. The opaque
  // motion layer masks it on FULL frames. Art is designed about 540,960.
  const artHeight=full?1920:978;
  // Exposure windows are local to an edit. The actor, speech cues and split
  // decision stay pinned to the center frame, even at a hard cut.
  const [samples,degrees]=typeof shutter==='function'?shutter(t)||[1,0]:[1,0];
  if(!(Number.isInteger(samples)&&samples>0&&samples<=23&&samples%2&&degrees>=0&&degrees<=360))
    throw Error('Use an odd sample count from 1–23 and an exposure of 0–360 degrees');
  motion.samples=samples;
  const art=at=>{
    const view=typeof framing==='function'?framing(at,full)||{}:{};
    const {scale=full?1:.965,y=full?960:500,x=540,focus=960}=view;
    motion.viewport={x,y,focus,scale};
    cut(0,0,1080,artHeight,0,()=>{
      group(x,y,scale,0,()=>{c.translate(-540,-focus);scene(at)});
    });
  };
  if(samples===1)art(t);
  else{
    for(let i=0;i<samples;i++){
      // Integrate in opposite pairs and draw the center last. Use opaque
      // samples so occlusion and shadows are resolved before averaging.
      const j=i===samples-1?0:(samples>>1)-(i>>1);
      const dt=degrees/360/30*j/samples*(i%2?-1:1);
      const at=Math.max(0,Math.min(t+dt,D.end-.00001));
      const plate=buffer(1080,artHeight,()=>{
        c.lineJoin='round';c.lineCap='round';c.imageSmoothingQuality='high';
        box(0,0,1080,artHeight,0,BG);
        art(at);
      },'exposure-'+artHeight);
      alpha(1/(i+1),()=>c.drawImage(plate,0,0));
    }
  }
  state(()=>caption(t));
  if(typeof foreground==='function')cut(0,0,1080,height,0,()=>foreground(t));
  return motion;
}
async function start(){
  await Promise.all(D.fonts.map(f=>document.fonts.load(f)));
  await document.fonts.ready;
  for(const f of D.fonts)if(!document.fonts.check(f))throw Error('Missing font '+f);
  const entries=Object.entries(D.images);
  // Keep demo JPEGs in the browser's finite image cache. Eagerly decoding an
  // entire call takes hundreds of MB per worker and can exhaust the GPU process.
  for(let i=0;i<entries.length;i+=7)await Promise.all(entries.slice(i,i+7).map(([key,url])=>new Promise((resolve,reject)=>{
    const p=new Image();p.decoding='sync';
    p.onload=()=>{pics.set(key,p);resolve()};
    p.onerror=()=>reject(new Error('Failed to load '+url));
    p.src=url;
  })));
  prepareCaps();
  const clock={_t:0,get seconds(){return this._t},set seconds(t){this._t=t;draw(t)}};
  const tl=gsap.timeline({paused:true});
  tl.to(clock,{seconds:D.end,duration:D.end,ease:'none'},0);
  window.prism={draw,motion,canvas,phrases:captionRows(),full:D.full,words:D.words};
  draw(0);window.__timelines=window.__timelines||{};window.__timelines.prism=tl;
}