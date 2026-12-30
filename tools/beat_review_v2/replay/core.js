/* Claude Edit · staged replay of one verified local film. */
function createShow(canvas, project, art, makeCanvas){
 'use strict';
 const P=project, B=P.beats, A=P.assembly, end=P.duration, frames=P.frames;
 const rate=P.fps,ratioMedia=P.width/P.height,horizontal=ratioMedia>1,aspect=horizontal?'16:9':'9:16';
 const nScenes=B.length, longTime=end>180, cueTimes=P.cues.map(c=>c.t);
 const captionAt=i=>P.captions[i]||null;
 const UI='DisplayUI', CODE='DeskMono';
 const COL={bg:'#0e0f12',tile:'#1d1e22',deep:'#15161a',high:'#26272c',line:'#34363d',sub:'#a8abb5',lo:'#737883',ink:'#ededef',soft:'#c6c9d0',lime:'#dcfa4c',accent:'#ef9367'};
 const {bg,tile,deep,high,line:edge,sub,lo,ink,soft,lime,accent}=COL;
 const agents=[
  ['Edit','#c0f461','cut'],['Motion','#c098ff','curve'],['Type','#ffe561','text'],['Sound','#69e0fc','audio'],
  ['Layout','#ff9062','layout'],['Code','#87aaff','code'],['Color','#fa7180','drop'],['Captions','#ffcb57','captions'],
  ['Camera','#ff88c7','camera'],['Assets','#76e8c1','media'],['FX','#a1a8ff','spark'],['Mix','#4de799','sliders']
 ].map(([name,color,icon],id)=>({name,color,icon,id}));
 const roles=agents.map(v=>v.color);
 const cl=(n,a=0,b=1)=>Math.min(b,Math.max(a,n)), mix=(a,b,x)=>a+(b-a)*x, phase=(n,a,b)=>cl((n-a)/(b-a)),smooth=x=>x*x*(3-2*x);
 const ease=x=>1-(1-x)**3, glide=(n,a,b)=>smooth(phase(n,a,b)), easeIO=t=>t<.5?4*t*t*t:1-(-2*t+2)**3*.5;
 const gate=(x,a,b,attack=.11,release=.14)=>glide(x,a,a+attack)*(1-glide(x,b-release,b));
 const pad=n=>String(n).padStart(2,'0');
 function code(t,long=true){
  const f=Math.max(0,Math.floor(t*P.displayFPS+.0001)),s=Math.floor(t+.00001);
  return (long?pad(Math.floor(s/3600))+':':'')+pad(Math.floor(s/60)%60)+':'+pad(s%60)+':'+pad(Math.floor(f%P.displayFPS))
 }
 const clock=t=>pad(Math.floor(t/60))+':'+pad(Math.floor(t%60));
 const rnd=n=>{let r=Math.sin(n*78.233+1.7)*43433.731;return r-Math.floor(r)};
 const trunc=(str,n)=>str.length<=n?str:str.slice(0,Math.max(1,n-1))+'…';
 let W,H,px,ratio,co,topY,BH,areaW,areaH,view,stage,tl,track,boxes,panels,section,ruler,sizes,small,thin,stacked,tiny,gap;
 let C=canvas.getContext('2d',{alpha:true}),D=null,S,run,building,blank,done,sw,head,at,clockT,f,bi,here,beat,frac,biNext,cap,word,lev,glow,returning,played,active,sound,atmos,hotId='',focusId='',menu,muted,hit=[],reduced,hoverText='';
 let sx=1,sy=1;
 const tau=2*Math.PI;
 const logo=new Path2D(P.logo);
 const pathCache=new Map(),sizeCache=new Map();
 const rc=(x,y,w,h)=>({x,y,w,h,r:x+w,b:y+h,cx:x+w*.5,cy:y+h*.5});
 const inset=(b,n)=>rc(b.x+n,b.y+n,b.w-n*2,b.h-n*2);
 const enter=fn=>{C.save();fn();C.restore()};
 const fade=(a,fn)=>{if(a<=.001)return;if(a>=.9999)return fn();const old=C.globalAlpha;C.globalAlpha=old*a;fn();C.globalAlpha=old};
 function pathRect(x,y,w,h,r=0){
  C.beginPath();if(r>0)C.roundRect(x,y,w,h,Math.min(w*.49,h*.49,r));else C.rect(x,y,w,h);
 }
 function fill(x,y,w,h,col,r=0){
  if(w<=0||h<=0)return;C.fillStyle=col;
  if(!r){C.fillRect(x,y,w,h);return}
  pathRect(x,y,w,h,r);C.fill()
 }
 function box(b,col,r=0){fill(b.x,b.y,b.w,b.h,col,r)}
 function stroke(x,y,w,h,col,r=0,l=1){
  if(w<=0||h<=0)return;
  pathRect(x,y,w,h,r);C.lineWidth=l;C.strokeStyle=col;C.stroke()
 }
 function rim(b,col,r=0,l=1){stroke(b.x,b.y,b.w,b.h,col,r,l)}
 function clip(x,y,w,h,r,fn){
  if(w<=0||h<=0)return;C.save();pathRect(x,y,w,h,r);C.clip();fn();C.restore()
 }
 function crop(b,fn,r=0){clip(b.x,b.y,b.w,b.h,r,fn)}
 function line(x,y,u,v,col=edge,l=1){C.strokeStyle=col;C.lineWidth=l;C.beginPath();C.moveTo(x,y);C.lineTo(u,v);C.stroke()}
 function draw(pts,col,l=1,solid=false){
  C.beginPath();C.moveTo(pts[0],pts[1]);for(let i=2;i<pts.length;i+=2)C.lineTo(pts[i],pts[i+1]);
  if(solid){C.fillStyle=col;C.fill()}else{C.strokeStyle=col;C.lineWidth=l;C.stroke()}
 }
 const poly=(pts,col)=>draw(pts,col,0,true);
 function dot(x,y,r,col,outline,l=1){
  if(r<=0)return;C.beginPath();C.arc(x,y,r,0,tau);if(col){C.fillStyle=col;C.fill()}if(outline){C.strokeStyle=outline;C.lineWidth=l;C.stroke()}
 }
 function diamond(x,y,r,col,outline){let p=[x,y-r,x+r,y,x,y+r,x-r,y,x,y-r];poly(p,col);if(outline)draw(p,outline,1.1)}
 function grad(x,y,u,v,stops){let g=C.createLinearGradient(x,y,u,v);for(let i=0;i<stops.length;i++)g.addColorStop(i/(stops.length-1),stops[i]);return g}
 const fnames=new Map();
 function face(size,weight=500,mono=false){
  const k=(mono?1000000:0)+1000*weight+size;let family=fnames.get(k);
  if(!family){family=weight+' '+size+'px "'+(mono?CODE:UI)+'", '+(mono?'monospace':'sans-serif');fnames.set(k,family)}
  C.font=family
 }
 function measure(s,z=14,w=500,m=false) {
  if(!s)return 0;const k=s+'|'+z+'|'+w+Number(m);if(sizeCache.has(k))return sizeCache.get(k);
  face(z,w,m);let val=C.measureText(s).width;if(sizeCache.size<16000)sizeCache.set(k,val);return val
 }
 function txt(s,x,y,z=14,col=ink,w=500,align='left',max,m=false){
  if(s===null||s===undefined||s===''||(max!=null&&max<=1))return;
  face(z,w,m);C.textAlign=align;C.textBaseline='middle';C.fillStyle=col;
  if(max)C.fillText(s,x,y+.25,max);else C.fillText(s,x,y+.25)
 }
 const mono=(s,x,y,z=13,c=sub,w=500,a='left',mx)=>txt(s,x,y,z,c,w,a,mx,true);
 function spaced(s,x,y,sz,col,spacing=1.1,wt=700) {
  let w=measure('M',sz,wt,true)+spacing;for(let i=0;i<s.length;i++)mono(s[i],x+i*w,y,sz,col,wt)
 }
 function fit(str,x,y,z,color,wt,max,m=false) {
  if(max<=0)return;if(measure(str,z,wt,m)>max){let n=Math.floor(str.length*max/measure(str,z,wt,m));str=trunc(str,n)}
  txt(str,x,y,z,color,wt,'left',max,m)
 }
 function logoAt(x,y,w,col){C.save();C.translate(x-w/2,y-w/2);C.scale(w/24,w/24);C.fillStyle=col;C.fill(logo);C.restore()}
 function tileImage(im,src,x,y,w,h,r=0,fitX=.5,fitY=.5) {
  if(!im||w<=0||h<=0)return;
  let a=src?src[0]:0,b=src?src[1]:0,iw=src?src[2]:im.width,ih=src?src[3]:im.height;
  let scale=Math.min(iw/w,ih/h),sw=w*scale,sh=h*scale;
  if(r){C.save();pathRect(x,y,w,h,r);C.clip()}
  C.drawImage(im,a+(iw-sw)*fitX,b+(ih-sh)*fitY,sw,sh,x,y,w,h);
  if(r)C.restore()
 }
 function shot(i,x,y,w,h,r=0,kind='scene'){
   const a=horizontal?256:144,b=horizontal?144:256,j=cl(Math.round(i),0,14);
   const pos=j%5*a,top=Math.floor(j/5)*b;
   const all=horizontal||kind==='full';
   const q=all?[pos,top,a,b]:kind==='face'?[pos,top+b*.54,a,b*.46]:[pos,top,a,b*.50];
   tileImage(art.reel,q,x,y,w,h,r,.5,kind==='face'?.28:.48)
 }
 function still(i,x,y,w,h,r=0,full=false){shot(i*14/Math.max(1,nScenes-1),x,y,w,h,r,full?'full':'scene')}
 function cam(t,x,y,w,h,r=0){shot(cl(t/end)*14,x,y,w,h,r,'face')}
 function lineWave(series,x,y,w,h,col,space=2.4,start=0,finish=1) {
  const n=Math.max(1,Math.floor(w/space)),f=series.length;
  C.beginPath();C.strokeStyle=col;C.lineWidth=Math.max(.95,space*.62);
  for(let j=0;j<n;j++){let i=cl(Math.floor(f*(start+(finish-start)*j/n)),0,f-1);
   let amp=Math.min(.98,series[i]||.02)*h*.49+.4,xx=x+w*(j+.5)/n;
   C.moveTo(xx,y-amp);C.lineTo(xx,y+amp)
  }
  C.stroke()
 }
 function align(s=.5){C.lineCap='round';C.lineJoin='round';C.textBaseline='middle';C.imageSmoothingEnabled=true}
 function layer(w,h,fn,zoom=1){
  const old=C,ratio=cl(sx*zoom,1,2.5);
  const can=makeCanvas(Math.ceil(w*ratio),Math.ceil(h*ratio));
  C=can.getContext('2d',{alpha:true});C.scale(can.width/w,can.height/h);align();fn();C=old;
  return can
 }
 function region(id,b,title,role='button',val=null){
  hit.push({...b,id,title,role,val});return hotId===id||focusId===id
 }
 function isInside(p,b){return p&&p.x>=b.x&&p.x<b.r&&p.y>=b.y&&p.y<b.b}
 function hitAt(x,y){for(let i=hit.length-1;i>=0;i--)if(isInside({x,y},hit[i]))return hit[i];return null}
 function layout(w,h){
  ratio=w/h;stacked=horizontal||ratio<1.32;small=ratio<1.53;tiny=ratio<.69;
  if(ratio<1.32){W=cl(1460*Math.sqrt(ratio/1.04),946,1650);H=W/ratio}
  else{H=cl(1080*Math.sqrt(1.777/ratio),925,1280);W=H*ratio}
  px=ratio<.7?1.16:1;
  gap=5;BH=tiny?62:52;topY=BH+2;
  const timelineHeight=stacked?cl(H*.350,420,H*.42):cl((H-topY)*.392,335,493);
  const topH=H-topY-gap*2-timelineHeight, rightH=stacked?topH:H-topY-gap, viewerH=rightH-35;
  const vw=Math.min(viewerH*ratioMedia,W*(horizontal?tiny?.69:stacked?.541:.49:tiny?.64:stacked?.52:.427));
  areaW=W-vw-gap*3-8;areaH=topH;
  view=rc(areaW+gap*2,topY,vw+8,rightH);
  const videoH=vw/ratioMedia;
  stage=rc(view.x+4,view.y+31+(viewerH-videoH)/2,vw,videoH);
  tl=rc(gap,topY+topH+gap,(stacked?W-gap*2:areaW),timelineHeight);
  thin=areaW<1000;
  const upper=rc(gap,topY,areaW,areaH);
  const U=upper.w;
  let media,logs,source,inspect;
  if(U>996){
   let available=U-3*gap;
   let mw=Math.round(available*.213),lw=Math.round(available*.230),iw=Math.round(available*.231);
   media=rc(gap,topY,mw,topH);logs=rc(media.r+gap,topY,lw,topH);
   inspect=rc(upper.r-iw,topY,iw,topH);source=rc(logs.r+gap,topY,inspect.x-logs.r-gap*2,topH)
  }else if(U>716){
   media=rc(gap,topY,Math.floor(U*.287),topH);
   inspect=rc(upper.r-Math.floor(U*.304),topY,Math.floor(U*.304),topH);
   source=rc(media.r+gap,topY,inspect.x-media.r-2*gap,topH*.64);
   logs=rc(source.x,source.b+gap,source.w,topH-source.h-gap)
  }else if(U>487){
   media=rc(gap,topY,(U-gap)*.47,topH*.56);
   logs=rc(gap,media.b+gap,media.w,topH-media.h-gap);
   source=rc(media.r+gap,topY,U-media.w-gap,topH*.47);
   inspect=rc(source.x,source.b+gap,source.w,topH-source.h-gap)
  }else{
   media=rc(gap,topY,U,topH*.315);
   source=rc(gap,media.b+gap,U,topH*.325);
   inspect=rc(gap,source.b+gap,U,upper.b-source.b-gap);logs=null
  }
  const left=tl.w>1080?144:119;
  ruler=rc(tl.x+left,tl.y+50,tl.w-left-12,29);
  track=rc(ruler.x,ruler.b+1,ruler.w,tl.b-ruler.b-9);
  boxes={media,source,inspect,logs,upper};panels=[media,logs,source,inspect].filter(Boolean);
  return {W,H,stage,tl,view,track,ruler,boxes}
 }
 function resize(cssW,cssH,dpr=1){
  const ret=layout(cssW,cssH);
  let density=Math.min(2.5,dpr,Math.sqrt(9600000/(cssW*cssH)));
  const ww=Math.round(cssW*density),hh=Math.round(cssH*density);
  if(canvas.width!==ww||canvas.height!==hh){canvas.width=ww;canvas.height=hh}
  sx=ww/W;sy=hh/H;C.setTransform(sx,0,0,sy,0,0);align();sizeCache.clear();
  dropCache();return ret
 }
 const keeps=[];let cumulative=0;
 for(const [i,[a,b]] of P.keeps.entries()){const s=cumulative;cumulative+=b-a;keeps.push({i,s,e:cumulative,in:a,out:b})}
 const capStarts=P.captions.map(e=>e.start),cuts=keeps.map(e=>e.s),startFrames=B.map(v=>v.frame);
 function indexOf(arr,t){let l=0,r=arr.length;while(l<r){let m=(r+l)>>1;if(arr[m]<=t)l=m+1;else r=m}return Math.max(0,l-1)}
 const segFrames=A.segments.map(v=>v.start);
 function timing(s) {
  S=s;blank=s.mode==='ready';done=s.mode==='complete';building=s.mode==='assembly';run=s.playing;
  hotId=s.hot||'';focusId=s.focus||'';muted=s.muted;menu=s.menu;reduced=!!s.lite;
  at=Math.max(0,s.time||0);
  returning=building?glide(at,(A.fillEnd+3)/A.fps,A.duration-.024):0;
  sw=building?phase(at,.13,A.fillEnd/A.fps):blank?0:1;
  head=building?sw*(1-returning)*end:blank?0:done?end:cl(at,0,end);
  if(building){
   const scaled=at*A.fps;
   const part=A.segments[indexOf(segFrames,scaled)];
   f=cl(Math.floor(part.source+cl(scaled-part.start,0,part.end-part.start-1)*part.step),0,frames-1);
   if(returning>0)f=cl(Math.floor(head*rate),0,frames-1)
  }else f=cl(Math.floor(head*rate+.0001),0,frames-1);
  clockT=f/rate; bi=indexOf(startFrames,f);biNext=Math.min(nScenes-1,bi+1);here=B[bi];
  frac=cl((f-here.frame)/(here.endFrame-here.frame));
  beat=clockT-here.start;
  cap=indexOf(capStarts,f);
  const L=building?A.levels:P.levels;
  lev=blank||done?new Array(18).fill(0):L[cl(Math.floor(at*(building?30:P.levelHz)),0,L.length-1)];
  played=!blank&&!building;glow=building?glide(at,.04,.29)*(1-returning):blank?0:1;
  active=blank||done?0:building?Math.min(12,Math.floor(at*50+1)):12;
  atmos=s.idle||0;hit=[]
 }
