 // The fixed shelves are always present. The contents populate on the first keypress.
 function mediaGrid(q){
   const pad=12,cols=4,g=4,w=(q.w-2*pad-g*(cols-1))/cols;
   const y=q.y+70,h=Math.min(w*.78,Math.max(19,(q.h-223-3*g)/4));
   const cells=Array.from({length:16},(_,j)=>rc(q.x+pad+(j%cols)*(w+g),y+Math.floor(j/cols)*(h+g),w,h));
   return {cells,y,h,w,bottom:cells[15].b}
 }
 function fileBin(q) {
   barTitle(q,'Media','media','16 ASSETS');
   const g=mediaGrid(q),{cells,bottom}=g;let y=g.y;
   const x=q.x+12,r=q.r-12,w=q.w-24,s=sceneAt();
   icon('folder',x+7,y-17,15,accent);fit(P.title,x+23,y-17,13,ink,600,w-43);chevron(r-6,y-18,'down',sub,3.2);
   const current=blank?-1:building?A.segments.indexOf(localSegment()):Math.round(bi*14/Math.max(1,nScenes-1));
   for(let j=0;j<16;j++){
    const a=cells[j];let show=blank||building&&at<.22+j*.053;
    const on=current===j;
    if(j!==15)shot(j,a.x,a.y,a.w,a.h,4,show?'full':'scene');
    else cam(clockT,a.x,a.y,a.w,a.h,4);
    fill(a.x,a.b-16,a.w,16,grad(0,a.b-16,0,a.b,['#0b0c0d00','#0b0c0dbc']),3);
    if(a.h>30)mono(pad(j+1),a.x+4,a.b-7,10.1,'#fbfbff',600);
    if(on){rim(a,'#040509',4,3.8);rim(a,lime,4,2.3);dot(a.r-7,a.y+7,3.4,lime,'#141510',1.2)}
    else rim(a,'#ffffff16',4,1);
   }
   y=bottom+20;
   if(q.h<446){
    for(let i=0;i<3&&y+10<q.b;i++,y+=23){
      icon(['film','layers','audio'][i],x+8,y,15,[roles[9],roles[1],roles[3]][i]);
      txt(['Camera A','Visual beats','Sound cues'][i],x+24,y,13.1,soft);
      mono([clock(P.recorded),pad(nScenes),pad(P.cues.length)][i],r,y,12,sub,500,'right')
    }
    return
   }
   const extra=q.h>555;
   const rows=[
    ['camera','Camera A',clock(P.recorded),8],['layers','Scenes',pad(nScenes),9],['captions',P.exactCaptions?'Captions':'Speech groups',String(P.captions.length),7],['audio','Sound cues',pad(P.cues.length),3]
   ];
   if(extra)rows.push(['folder',P.style,'01',1]);
   const height=cl((q.b-y-151)/rows.length,19,28);
   for(let [i,[k,v,n,role]] of rows.entries()){
    if(!blank&&(building?Math.floor(at*3)%rows.length===i:Math.floor(beat*1.2)%rows.length===i))fill(q.x+5,y-height/2,q.w-10,height-1,'#34353a',3);
    chevron(x+5,y,'right',lo,3);icon(k,x+24,y,14,roles[role]);txt(v,x+39,y,13,soft);mono(n,r,y,11.8,sub,500,'right');
    y+=height
   }
   y+=1;line(q.x,y,q.r,y,edge);y+=21;
   const h=q.b-y-13;
   if(h<50)return;
   mono('MASTER',x,y,11.8,sub,700);mono(P.width+' × '+P.height,r,y,11.2,lo,500,'right');
   y+=18;
   const valid=!blank&&s.cards&&q.b-y>83;
   if(valid){
    const arr=[0,1,2,3,4];
    const card=(w-16)/5;
    for(let [i,a] of arr.entries()) {
      const height=Math.min(card*1.68,q.b-y-21),k=x+i*(card+4);
      const step=ease(phase(frac,.04*i,.26+.04*i));
      fade(step,()=>{const yy=y+(1-step)*26;shot(a*3,k,yy,card,height,3,'full');mono('0'+(i+1),k+card/2,yy+height+12,11.3,sub,500,'center')})
    }
   }else{
    const rowHeight=cl((q.b-y)*.42,34,76),ww=Math.min(rowHeight*1.42,w*.38);
    cam(blank?1:Math.floor(clockT),x,y,ww,rowHeight,4);
    const left=x+ww+10;
    fit(P.sourceName,left,y+rowHeight*.33,13.1,ink,550,r-left-2);
    let z=keeps[indexOf(cuts,clockT)];
    mono(blank?'00:00:00:00':code(clockT),left,y+rowHeight*.7,12,sub,500,'left',r-left-4);
    y+=rowHeight+10;
    let hh=q.b-y-13;
    if(hh>17){
     fill(x,y,w,hh,deep,4);
     const y1=y+hh/2;
     lineWave(P.peaks,x+3,y1,w-6,hh-7,'#737782',2.1);
     for(let i=0;i<keeps.length;i++){
      const cut=keeps[i];const start=x+3+(w-6)*cut.s/end,len=(w-6)*(cut.e-cut.s)/end;
      if(blank||progress(0)+.025<i/keeps.length)continue;
      fill(start,y+2,len,hh-4,'#50e6b53d',1);
      lineWave(P.peaks,start,y1,len,hh-6,roles[9],1.3,cut.s/end,cut.e/end)
     }
     if(!blank){let k=x+3+(w-6)*clockT/end;line(k,y,k,y+hh,ink,1.6)}
    }
   }
 }
 function layerPane(q) {
  if(!q)return;
  const s=sceneAt(),rows=currentLayers();
  const smallL=q.h<410;
  let rowCount=smallL?cl(Math.floor((q.h-42)/25),6,9):cl(Math.floor((q.h*.54-35)/27),7,10);
  let h=smallL?q.h:cl(q.h*.545,268,408);
  const upper=rc(q.x,q.y,q.w,h);
  barTitle(upper,'Layers','layers',blank?'00':'B'+pad(bi+1));
  const lh=(upper.h-42)/rowCount;
  let focus=s.cut&&beat<3?cl(Math.floor(beat*1.1),0,2):Math.floor(frac*rowCount+bi*.33)%rowCount;
  if(building)focus=Math.floor(at*8)%rowCount;
  for(let i=0;i<rowCount;i++){
   const yy=q.y+38+(i+.5)*lh;
   const [name,id,img]=rows[i],col=roles[id];
   const a=blank?0:glide(at,.12+.043*i,.26+.043*i);
   const value=building?a:blank?0:1;
   if(i<rowCount-1)line(q.x+8,yy+lh/2,q.r-8,yy+lh/2,'#ffffff0b');
   if(!value)continue;
   fade(value,()=>{
    if(i===focus){fill(q.x+5,yy-lh/2,q.w-10,lh-1,'#34373d',4);fill(q.x+5,yy-lh/2+2,2.7,lh-4,col,1)}
    icon('eye',q.x+20,yy,14,i===focus?ink:'#898c94');
    let off=q.x+39+(1-value)*55;
    fill(off,yy-6,3,13,col,1.5);icon(img,off+21,yy,15,col,1.9);
    fit(name,off+38,yy,13.4,i===focus?ink:soft,i===focus?600:500,q.r-off-72);
    if(i===focus||i<3)diamond(q.r-20,yy,i===focus?5:4,i===focus?lime:'#787c85');
    else if(i===6||i===7)icon('lock',q.r-20,yy,12,lo);
    else line(q.r-24,yy,q.r-16,yy,'#585b64',1.4)
   })
  }
  if(blank&&q.h>250){
   icon('layers',q.cx,upper.cy+1,26,'#4d505b',1.3);txt('No layers',q.cx,upper.cy+31,12.5,'#858994',500,'center')
  }
  if(smallL)return;
  const feed=rc(q.x,upper.b+gap,q.w,q.b-upper.b-gap);
  barTitle(feed,'Agent activity','log',blank?'IDLE':done?'DONE':run?'LIVE':'HOLD');
  const entries=Math.floor((feed.h-46)/21.5);
  const eventTime=building?sw*end:head;
  const n=indexOf(eventT,eventTime);
  let base=feed.y+52,hh=(feed.h-46)/entries;
  if(blank){
   mono('›',q.x+14,base,15,lime,700);
   mono('/claude-edit',q.x+31,base,13.5,soft,500);
   if(reduced||Math.sin(atmos*5)>-.3)fill(q.x+132,base-6,7,13,lime);
   return
  }
  clip(q.x+8,feed.y+37,q.w-16,feed.h-40,0,()=>{
   let scroll=n<entries?0:mix(1,0,glide(eventTime-events[n].t,0,building?.27:.105));
   for(let j=Math.max(0,n-entries);j<=n;j++){
    const row=events[j],col=roles[row.role];
    const y=base+(j-Math.max(0,n-entries+1)+scroll)*hh;
    let tag=agents[row.role].name;
    fade(.54+.46*cl(1-(n-j)/(entries+1)),()=>{
     const x=q.x+13;
     dot(x+3,y,2.7,col);
     mono(tag.toLowerCase(),x+14,y,12.2,col,700);
     fit(row.text,x+85,y,12.2,j===n?ink:soft,500,q.w-107,true)
    })
   }
  })
 }
 const codeCell={};
 function syntaxPanel(q) {
  const scene=sceneAt();
  barTitle(q,'Code','code',blank?'JS':scene.module);
  let x=q.x+11,y=q.y+35,z=q.r-9;
  const fs=cl((q.w-30)/29,12.4,15);
  let row=cl(fs*1.42,17.5,21.3);
  const w=measure('M',fs,500,true);
  const n=Math.floor((q.h-62)/row),rowBase=y+14;
  const origin=x+4.35*w;
  codeCell.x=origin;codeCell.w=w;codeCell.height=row;
  codeCell.y=rowBase;
  if(blank){
    mono('1',x+w*2.5,rowBase,fs-1,lo,500,'right');
    if(reduced||Math.cos(atmos*5)>-.27)fill(origin,rowBase-8,1.8,17,soft);
    line(origin-9,y,origin-9,q.b-25,'#ffffff08');
    mono('UTF-8',z,q.b-14,10.6,lo,500,'right');return
  }
  let position;
  if(building) position=scene.first+Math.max(1,scene.syntax.length-2)*focusTime().v;
  else {
   const nlines=scene.syntax.length-2;
   position=scene.first+(nlines+1)*frac;
  }
  const cur=cl(Math.floor(position),0,sourceLines.length-1);
  const first=cl(position-(building?n-3:Math.floor(n*.62)),0,Math.max(0,sourceLines.length-n));
  const firstIndex=Math.floor(first);
  const leftLine=firstIndex,written=cl(Math.floor((12+(position-cur)*54)),1,74);
  const viewWidth=q.w-22, maxCol=Math.floor((z-origin-4)/w);
  const mainY=rowBase+(cur-first)*row;
  codeCell.y=mainY;codeCell.cur=cur;
  clip(q.x+3,y,q.w-6,q.h-61,0,()=>{
   if(at>.056||!building)fill(q.x+2,mainY-row*.49,q.w-5,row,'#313641');
   line(origin-10,y,origin-10,q.b-25,'#373940');
   for(let i=leftLine;i<=leftLine+n+1&&i<sourceLines.length;i++){
    if(building&&i>cur)break;
    let yy=rowBase+(i-first)*row;
    if(yy<q.y+30||yy>q.b-20)continue;
    mono(i+1,x+2.65*w,yy,fs-1,i===cur?lime:lo,500,'right');
    let ch=0,limit=i===cur?Math.min(written,maxCol):maxCol;
    let tokens=sourceLines[i];
    for(let j=0;j<tokens.length&&ch<limit;j++){
     const [piece,color]=tokens[j],text=piece.substring(0,limit-ch);
     if(text.trim().length)mono(text,origin+w*ch,yy,fs,color,500);
     else if(j===0&&text.length>=2){for(let k=0;k<text.length;k+=2)line(origin+k*w,yy-row*.5,origin+k*w,yy+row*.5,'#393a4088')}
     ch+=text.length
    }
    if(i===cur){
     const pos=origin+ch*w;
     fill(pos,yy-7.5,1.8,15.5,lime);codeCell.tip=pos;
     if(ch>=limit&&ch===maxCol)mono('…',z-1,yy,fs,sub,700,'right')
    }
   }
   fill(q.r-5,y+3,2.8,q.h-73,'#131418',1);fill(q.r-6,y+4+(q.h-94)*(cur/sourceLines.length),4,24,'#575c65',1)
  });
  fill(q.x+1,q.b-25,q.w-2,24,'#23252a');
  const info='Ln '+(cur+1)+'   Col '+(Math.max(0,Math.floor(((codeCell.tip||origin)-origin)/w))+1);
  mono(info,q.x+11,q.b-12,11,sub,500);
  if(q.w>214)mono('JavaScript',z,q.b-12,11,'#e9cf75',500,'right')
 }
