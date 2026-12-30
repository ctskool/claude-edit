 // The tracks share one source time axis. Clip caches are rebuilt only on resize or zoom.
 const trackDefs=[
  ['Scenes','layers',0,1.09],['Graphics','media',4,.92],['Type','text',2,.85],['Motion','curve',1,.84],
  [P.exactCaptions?'Captions':'Speech','captions',7,.78],['Camera','camera',8,.96],['Voice','voice',11,1.12],['Sound FX','audio',3,.84]
 ];
 const trackColors=['#76e895','#ff828e','#ffcf63','#b295ff','#ffab52','#67dccf','#4bdf93','#79adff'];
 let laneCache=null,laneYs=[],showPositions=[],peaksCache=null,bodyCache=null;
 function dropCache(){laneCache=null;peaksCache=null;bodyCache=null;laneYs=[];measureTracks()}
 function measureTracks(){
  const total=trackDefs.reduce((sum,row)=>sum+row[3],0);let y=track.y;
  laneYs=trackDefs.map((v,i)=>{let h=v[3]*track.h/total;let row=rc(track.x,y+.9,track.w,h-1.8);y+=h;return row})
 }
 const tx=v=>track.x+track.w*cl(v/end);
 const cell=(v,o=0)=>tx(v)-track.x+o;
 function block(x,y,w,h,color,text,kind=0,r=3){
  if(w<.6||h<1)return;
  let body=color+['28','40','1c','4a'][kind%4];
  fill(x,y,w,h,body,r);
  if(w>3)stroke(x+.55,y+.55,w-1.1,h-1.1,color+'cb',r,1.08);
  if(w>10&&kind===0)fill(x+1.6,y+2,2,h-4,color,1.1);
  if(text&&w>17){
    const sz=cl(h*.43,10.6,12.7);
    if(measure(text,sz,650)>1.3*(w-7))text='Aa';
    txt(text,x+4,y+h*.5+.3,sz,color,650,'left',w-7)
  }
 }
 function bezier(y,x1,y1,x2,y2,x3,y3,x4,y4,col,lw){
  C.beginPath();C.moveTo(x1,y1);C.bezierCurveTo(x2,y2,x3,y3,x4,y4);C.strokeStyle=col;C.lineWidth=lw;C.stroke()
 }
 function lanePaint(j) {
  const b=laneYs[j],h=b.h,w=b.w,y=0,col=trackColors[j];
  function sceneWidth(s){return Math.max(3,cell(s.end)-cell(s.start)-2)}
  switch(j){
   case 0:
    for(const [i,s] of scenes.entries()){
     const k=cell(s.start),amt=sceneWidth(s),c=i%3===1?'#9cde83':col;
     block(k,y+1,amt,h-2,c,null,i%2===0?0:1);
     const yy=h*.5;
     if(amt>60&&h>27){
      const ww=Math.min(23,amt*.3);
      still(i,k+3,4,ww,h-8,2);mono(pad(i+1),k+ww+7,yy,11.4,'#d2ffda',700,'left',amt-ww-9)
     }else mono(pad(i+1),k+amt/2,yy,11.7,'#c6fbd1',700,'center',Math.max(9,amt-4))
    }
    break;
   case 1:
    for(let [i,s] of scenes.entries()){
      let k=cell(s.start),amt=sceneWidth(s);
      block(k,y+1,amt,h-2,col,'',1);
      clip(k+1.6,y+2,amt-3.3,h-4.1,2,()=>{
       let count=Math.max(1,Math.ceil(amt/45)),ww=amt/count;
       for(let l=0;l<count;l++)still(i,k+l*ww,1.7,ww,h-3.5);
       fill(k,1,amt,h-2,grad(0,.7,0,h,['#3e112318','#150d229c']));
       if(amt>28){fill(k+2,h-14,Math.min(amt-2,55),13,'#432131d9',2);txt(s.short,k+4,h-7.5,10.2,'#ffe9ee',600,'left',amt-6)}
      })
    }
    break;
   case 2:
    for(let [i,s] of scenes.entries()){
     const k=cell(s.start+Math.min(.12,(s.end-s.start)*.08)),amt=sceneWidth(s)-Math.min(6,sceneWidth(s)*.08);
     let H=h-3;
     const short=s.short;
     const label=measure(s.title,12.7,650)<=1.08*(amt-7)?s.title:short;
     if((i===1||i===10||i===14)&&amt>47){
      let split=amt*.42;block(k,1.5,split-1,H,col,'Aa',1);
      block(k+split+1,1.5,amt-split-1,H,col,short,2)
     }else block(k,1.5,amt,H,col,label,i%3===0?1:2)
    }
    break;
   case 3:
    for(let [i,s] of scenes.entries()){
     const k=cell(s.start)+1,amt=sceneWidth(s)-1;
     let c=i%3===1?'#c898ff':i%3===0?'#9d99ff':col;
     block(k,1.2,amt,h-2.4,c,'',2);
     const dx=k+4,dy=h*.72,dw=amt-8,stop=h*.3;
     bezier(0,dx,dy,dx+dw*.35,dy,dx+dw*.32,stop,dx+dw*.66,stop,c,1.2);
     line(dx+dw*.66,stop,dx+dw,stop,c,1.2);
     diamond(dx+1,dy,2.65,c);diamond(dx+dw*.66,stop,2.85,c);diamond(dx+dw,stop,2,c)
    }
    break;
   case 4:
    for(let [i,k] of P.captions.entries()){
     const x0=cell(k.start/rate),width=Math.max(.65,cell(k.end/rate)-x0-1.15);
     const c=i%5===0?'#ffe273':col;
     fill(x0,2,width,h-4,c+(i%3===0?'91':'5e'),2);
     if(width>2.8)stroke(x0+.5,2.5,width-1.1,h-5,c+'be',1.4,.95);
     if(width>9){
       const len=cl(k.text.length/19,.35,.98);
       fill(x0+2,h*.37,width-4,2,c,1);
       fill(x0+2,h*.56,(width-4)*len,2,c,1)
     }
    }
    break;
   case 5:
    for(let [i,k] of keeps.entries()){
      const x0=cell(k.s),width=cell(k.e)-x0-2;
      block(x0,1,width,h-2,col,null,1);
      clip(x0+1,2,width-2,h-4,1.8,()=>{
       let n=Math.max(1,Math.round(width/(h*1.2)));
       for(let a=0;a<n;a++)cam(mix(k.s,k.e,(a+.4)/n),x0+a*width/n,y+1.5,width/n-.35,h-3,1);
       fill(x0,h-8,width,8,'#0b363fad');
       fill(x0+1,h-4,width-1,2,col+'cc');
       fill(x0+2,2,26,13,'#102326c9',2);mono('A'+pad(i+1),x0+5,8.5,9.4,'#cbffff',700)
      })
    }
    for(const [a,b] of P.wide){
      const x=cell(a/rate),ww=cell(b/rate)-x;fill(x,1,ww,h-2,'#131419d9');
      for(let o=4;o<ww;o+=6)line(x+o,5,x+o-4,h-5,'#ffffff35',.8)
    }
    break;
   case 6:
    for(let [i,k] of keeps.entries()){
      const x=cell(k.s),ww=cell(k.e)-x;
      fill(x,1,ww-1,h-2,i%2?'#15362c':'#193e32',2);
      line(x,2,x,h-3,'#5dc999',.85)
    }
    line(1,h*.5,w-1,h*.5,'#437c64',.8);
    lineWave(P.peaks,0,h/2,w,h*.97,col,1.85);
    break;
   case 7:
    for(const [i,cue] of P.cues.entries()){
     const k=cell(cue.t),ww=Math.max(11,Math.min(72,cell(P.cues[i+1]?.t??end)-k-4));
     block(k,1.5,ww,h-3,col,'',0);
     if(h>24&&ww>25)fit(cue.name,k+5,h*.33,10.3,'#c4dbff',550,ww-9);
     lineWave(cue.peaks.map(p=>p/100),k+4,h>24?h*.72:h*.5,ww-6,h>24?h*.43:h*.72,'#86b9ff',1.65)
    }
    break
  }
 }
 function createTracks(){
  laneCache=laneYs.map((v,i)=>layer(v.w,v.h,()=>lanePaint(i),1.12));
 }
 const phaseTab=[0,4,3,5,7,2,1,6];
 function edgeAt(i) {
   if(blank)return 0;if(!building)return 1;
   const j=phaseTab[i],r=phase(at,.115+.043*j,5.49+.022*j);
   let v=r+(Math.sin(22*r+i*1.81)*.008+Math.sin(r*42+i*.5)*.005)*Math.sin(Math.PI*r);
   return cl(v)
 }
 function timeBar(){
  transport();
  const y=ruler.y,t=track;
  fill(tl.x+1,y,tl.w-2,tl.b-y-2,'#191a1e',3);
  fill(ruler.x,y,ruler.w,tl.b-y-5,'#141519',2);
  mono('TRACKS',tl.x+14,y+15,11.1,lo,700);
  if(track.x-tl.x>130)icon('layers',track.x-19,y+15,14,lo);
  if(!laneCache)createTracks();
  const light=done?0:building?0:beat;
  for(let i=0;i<8;i++){
    const b=laneYs[i];
    const [label,k,assigned]=trackDefs[i],col=trackColors[i];
    const w=b.w*edgeAt(i);
    let ring=ifSpot(i);
    if(sceneAt().cut&&!building){
      let d=[0,1,4].indexOf(i);
      if(d>=0)ring=Math.max(ring,gate(beat,d*.96,.97+d*.96,.08,.28))
    }
    fill(b.x,b.y,b.w,b.h,i%2===0?'#1e2025':'#1b1d21',1.4);
    fill(tl.x+6,b.y,track.x-tl.x-8,b.h,i%2?'#202126':'#23242a',2);
    if(ring>.01)fade(ring*.22,()=>fill(tl.x+7,b.y,b.r-tl.x-6,b.h,col,2));
    fill(tl.x+9,b.y+4,2.9,b.h-8,col,1.2);
    icon(k,tl.x+27,b.cy,15.4,col,1.96);
    txt(label,tl.x+42,b.cy,12.8,ring>.2?col:soft,500,'left',track.x-tl.x-68);
    icon(i<6?'eye':muted?'mute':'volume',track.x-17,b.cy,13.6,ring>.2?col:lo);
    if(w>0){
     let can=laneCache[i];
     C.drawImage(can,0,0,Math.max(.01,can.width*w/b.w),can.height,b.x,b.y,w,b.h);
     if(w<b.w-.4){
      const pos=b.x+w,span=Math.min(w,24);
      fill(pos-span,b.y,span,b.h,grad(pos-span,0,pos,0,[col+'00',col+'61']));
      fill(pos-1.2,b.y,2.4,b.h,col,1.4)
     }
    }
    if(ring>0)fade(ring,()=>stroke(b.x,b.y,b.w,b.h,col,2,1.65))
  }
  const unit=[1,2,5,10,15,30,60,120,300,600,1800,3600].find(z=>end/z<=Math.max(16,t.w/13))||3600;
  const major=unit*(t.w>890?5:10);
  for(let i=0;i<Math.ceil(end);i+=unit){
    let x=tx(i),long=i%major===0,show=long;
    if(show){
     mono(clock(i),x+(i===0?3:0),y+11.5,11.4,sub,500,i===0?'left':i>end-major*.55?'right':'center');
     line(x,y+30,x,t.b,'#eeffff14',.9)
    }
    line(x,y+(long?19:24),x,y+28,long?'#828893':'#525662',1)
  }
  if(!blank){
   for(let b of scenes){
    let x=tx(b.start);if(x>t.x+t.w*progress(0))continue;
    poly([x-3.5,y+23,x+3.5,y+23,x,y+27],b===sceneAt()?lime:'#858992')
   }
   if(!building){
    const x=tx(here.start),w=tx(here.end)-x;
    fill(x,t.y,w,t.h,'#fcffe80c');
    rim(rc(x+.65,t.y+.55,w-1.25,laneYs[0].h-1),lime,2.5,1.45);
    const ca=captionAt(cap);if(ca&&f>=ca.start&&f<ca.end){const row=laneYs[4],cx=tx(ca.start/rate);
    stroke(cx,row.y+1,Math.max(2,tx(ca.end/rate)-cx-1),row.h-2,'#fff6bd',2,1.3)}
   }
  }
  const p=tx(head),phCol=blank?'#a3a6af':'#fffdf3';
  fill(p-2.2,y+19,4.5,t.b-y-17,'#06080770',1.3);
  fill(p-.95,y+20,1.9,t.b-y-18,phCol,1);
  poly([p-6.4,y+17,p+6.4,y+17,p+6.4,y+24,p,y+31,p-6.4,y+24],phCol);
  if(building&&returning<.96){
   fill(p-1.1,y+25,2.2,t.b-y-22,lime);
   dot(p,t.b-1,3.1,lime)
  }
  const seekBox=rc(ruler.x,y,ruler.w,t.b-y);
  region('seek',seekBox,'Seek the finished edit','slider',head);
  if(S.hoverSeek!=null&&!S.drag&&!run){
   const x=tx(S.hoverSeek),x0=cl(x-55,t.x,t.r-110);
   line(x,ruler.y+19,x,t.b,'#f8f9ff88');
   fill(x0,y-8,110,24,'#0c0e11',4);mono(code(S.hoverSeek),x0+55,y+4,12.8,ink,500,'center')
  }
 }
 function ifSpot(i){
  if(blank||done||building)return 0;
  const index=[0,3,2,7,1,2,1,4,5,1,3,6][rolePlan[bi]];
  let val=i===index?gate(beat,guideTimes[bi]-.12,guideTimes[bi]+.65,.14,.26)*.85:0;
  if(i===7&&cueIndex[bi]>=0){const a=P.cues[cueIndex[bi]].t;val=Math.max(val,gate(head,a-.1,a+.6,.12,.4)*.88)}
  if(i===4&&captionAt(cap))val=Math.max(val,gate((f-captionAt(cap).start)/rate,0,.16,.04,.1)*.22)
  return val
 }
