 // Pointers use the same clock and layout as the film. Seeking is deterministic.
 const point=(x,y)=>[x,y],center=b=>[b.cx,b.cy],within=(b,u,v)=>[b.x+u*b.w,b.y+v*b.h];
 const pos=(a,b,t)=>[mix(a[0],b[0],t),mix(a[1],b[1],t)];
 const radius=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1]);
 function along(a,b,s,bend=0){
  let out=pos(a,b,s);out[1]-=4*bend*s*(1-s);return out
 }
 function repeatAt(t,d,offset=0){
  const n=Math.floor((t+offset)/d);return [n,(t+offset)/d-n]
 }
 function pointerShape(x,y,id,z,down){
   const c=roles[id],zoom=z*(1-.17*down);
   enter(()=>{
    C.translate(x,y);C.scale(zoom,zoom);
    const p=[0,0,5.6,23.2,11.4,15.1,21.6,14.5,0,0];
    C.translate(.45,1.5);draw(p,'#05081099',4.5);C.translate(-.45,-1.5);
    poly(p,c);draw(p,'#12151b',3.7);draw(p,'#fafafa',1.75)
   })
 }
 function impact(x,y,id,p,scale){
   if(p<=.01||p>=.99)return;
   let v=ease(p),w=(5+18*v)*scale;
   fade((1-p)**1.4,()=>{
    dot(x,y,w,roles[id]+'42',roles[id],2*scale);
    dot(x,y,w*.46,'#ffffffdd')
   })
 }
 function dragTrail(a,b,q,bend,id){
  if(q<.05||q>.995)return;
  let c=roles[id];
  const dist=radius(a,b);if(dist<100)return;
  const x=along(a,b,q,bend);
  fade(.65*gate(q,.03,1,.11,.25),()=>enter(()=>{
   C.setLineDash([4,5]);C.lineDashOffset=-at*58;
   C.beginPath();C.moveTo(a[0],a[1]);
   let m=pos(a,b,.5*q);m[1]-=2*bend*q;
   C.quadraticCurveTo(m[0],m[1],x[0],x[1]);
   C.lineWidth=1.65;C.strokeStyle=c;C.stroke();C.setLineDash([]);
   dot(a[0],a[1],4.5,bg,c,1.5)
  }))
 }
 function carried(cursor,id,ref,amount,kind='clip'){
  if(amount<.01)return;
  const [x,y]=cursor,c=roles[id];
  fade(amount*.9,()=>enter(()=>{
    C.translate(x-8,y-8);C.rotate(-.101);C.scale(amount*.35+.65,amount*.35+.65);
    const w=kind==='sound'?115:78,h=kind==='sound'?27:48;
    fill(-w-3,-h+2,w+7,h+5,'#00000050',6);
    fill(-w,-h,w,h,'#1d242c',4);
    if(kind==='sound'){
     lineWave(P.peaks,-w+5,-h*.5,w-10,h-4,c,2,.23,.32)
    }else if(kind==='cam'){
     cam(ref%66,-w+2,-h+2,w-4,h-4,3)
    }else still(ref,-w+2,-h+2,w-4,h-4,3);
    stroke(-w,-h,w,h,c,4,1.7)
  }))
 }
 function actors(){
   if(building&&at<.025)return;
   let actors=[],extra=[],cue=focusTime(),cg=controls.curve,src=boxes.source,bin=boxes.media;
   const layers=boxes.logs||boxes.media,grid=mediaGrid(bin).cells;
   let scale=cl(Math.pow(W/1810,.34),.89,1.11)*(building?1.08:.93);
   const main=regionOf(bi),other=regionOf(bi,true),isOnStage=!!S.guides;
   const stageTarget=(b,d)=>[b.r-b.w*.019*(1-d),b.b-b.h*.025*(1-d)];
   const front=(i,a=0,dy=0)=>{
    const row=laneYs[i],x=row.x+row.w*(building?edgeAt(i):head/end);
    return [cl(x+a,row.x+2,row.r-4),row.cy+dy]
   };
   function put(id,p,opacity=1,press=0,sz=1,z=1){
    if(!p||opacity<.03)return;
    actors.push({x:cl(p[0],7,W-22),y:cl(p[1],BH-15,H-25),id,alpha:opacity,z,sz:scale*sz,p:cl(press)})
   }
   function toKnob(){
    const t=building?at*2.8:head*.86,u=t%2,v=u>1?2-u:u;
    return pos(controls.pt1,controls.pt2,glide(v,.15,.74))
   }
   const meter=controls.meter||within(boxes.inspect,.78,.86);
   const followCode=(t)=>{
    let v=.51+.194*Math.sin(3.51*t)+.14*Math.sin(8.32*t);
    let x=mix(codeCell.x,src.r-22,v);
    return [mix(x,codeCell.tip||src.cx,building?.09:.225),cl(codeCell.y+1,src.y+39,src.b-28)]
   };
   const fromLayer=(r,rx=.77)=>[layers.x+layers.w*rx,layers.y+42+r*cl(layers.h*.48,75,295)];
   const fromScreen=(x,y)=>[stage.x+x*stage.w,stage.y+y*stage.h];
   const captionPos=()=>stageTarget(captionRect(),1);
   const realFocus=showHandle();
   if(building){
    // The assistants arrive from their tools and converge on the advancing edit.
    const t=at,last=A.fillEnd/A.fps,mag=cl(H/1080,.85,1.34),home=phase(t,0,last);
    const pass=indexOf(segFrames,t*A.fps);
    const b=rolePlan[bi],lead=cue.v;
    const spawn=[within(laneYs[0],0,.2),within(cg,.04,.99),fromLayer(.08),within(bin,.4,.88),within(layers,.55,.38),[src.x+64,src.y+48],within(boxes.inspect,.68,.6),front(4,-80),within(bin,.5,.81),center(grid[0]),fromLayer(.28,.35),within(boxes.inspect,.7,.83)];
    const targets=[];
    const cueFx=[];
    const stash=[];
    const steer=(id,p,ring=0)=>{targets[id]=p;cueFx[id]=ring};
    const note=(id,a,b,f,arc,ref,type)=>{
     let h=along(a,b,f,arc);
     if(f>.04&&f<.995)stash[id]={a,b,f,arc,ref,type};
     return h
    };
    let [n0,u0]=repeatAt(t,.278,-.12);
    steer(0,front(0,1+14*Math.sin(u0*Math.PI),-7+6*Math.sin(u0*Math.PI)),phase(u0,.24,.89));
    let [n1,u1]=repeatAt(t,1.13,.26);
    const motion=toKnob(),motionKey=front(3,-8,-3);
    const move=glide(u1,.46,.78)*(1-glide(u1,.83,1));
    steer(1,note(1,motion,motionKey,move,60*mag,null,null),phase(u1,.76,.99));
    let [n2,u2]=repeatAt(t,.83,.055);
    let typeStart=fromLayer(.12+.2*rnd(n2),.45);
    let dest=front(2,-8+Math.sin(14*t)*9,2);
    let typeMix=glide(u2,.07,.43)*(1-glide(u2,.78,1));
    steer(2,along(typeStart,dest,typeMix,56),phase(u2,.42,.69));
    let [n3,u3]=repeatAt(t,1.18,-.07);
    let audstart=within(bin,.42+.38*rnd(n3+7),.922);
    let audend=front(7,5,-8);
    const audmove=glide(u3,.13,.54)*(1-glide(u3,.88,1));
    steer(3,note(3,audstart,audend,audmove,76,0,'sound'),phase(u3,.54,.77));
    let [n4,u4]=repeatAt(t,.69,.2);
    const artStart=fromLayer(.54+.24*rnd(n4+5),.79);
    let link=controls.slider[n4%3]||within(boxes.inspect,.36,.42);
    let endpoint=isOnStage?fromScreen(.16+.07*Math.sin(4*t),.35+.078*Math.sin(6*t)):link;
    let laymove=glide(u4,.17,.47)*(1-glide(u4,.72,1));
    steer(4,note(4,artStart,endpoint,laymove,117,bi,'clip'),phase(u4,.42,.81));
    steer(5,followCode(t*1.45),(t*4.11)%1);
    let [n6,u6]=repeatAt(t,.54,.08);
    let chip=controls.chips[(n6*5+1)%6],slider=controls.slider[(n6+1)%4];
    let color=along(controls.chips[(n6*5+2)%6],chip,glide(u6,.02,.42),28);
    steer(6,along(color,slider,gate(u6,.47,.99,.25,.2),26),phase(u6,.29,.73));
    let [n7,u7]=repeatAt(t,.95,.17);
    let cp=front(4,-4,-7),dest7=isOnStage&&captionAt(cap)?captionPos():fromLayer(.45);
    let mx7=glide(u7,.27,.6)*(1-glide(u7,.76,1));
    steer(7,note(7,cp,dest7,mx7,55,null,null),phase(u7,.58,.82));
    let [n8,u8]=repeatAt(t,1.06,.4);
    let camStart=within(bin,.25,.76),camEnd=front(5,-23,-3);
    let dr8=glide(u8,.24,.66)*(1-glide(u8,.82,1));
    steer(8,note(8,camStart,camEnd,dr8,46,n8*13,'cam'),phase(u8,.66,.89));
    let [n9,u9]=repeatAt(t,1.03,.125);
    let binA=center(grid[((n9+1)*7)%16]),binB=front(1,-5,-8);
    let dr9=glide(u9,.23,.59)*(1-glide(u9,.71,1));
    steer(9,note(9,binA,binB,dr9,90,bi,'clip'),phase(u9,.56,.84));
    let [na,ua]=repeatAt(t,.745,.23);
    const ly=fromLayer(.08+.76*rnd(na),.8),ly0=fromLayer(.08+.76*rnd(na-1),.8);
    let fx=pos(ly0,ly,glide(ua,.01,.3));
    if(isOnStage&&bi%2===0){
     let v=gate(lead,.01,.99,.31,.245);
     fx=along(fx,stageTarget(other,lead),v,80);
     if(v>.81)cueFx[10]=phase(lead,.32,.8)
    }
    steer(10,fx,ua%1);
    let [nb,ub]=repeatAt(t,1.33,.93);
    let meterEnd=front(6,4,-5);
    let point11=pos(meter,within(boxes.inspect,.71,.895),.62);
    steer(11,along(point11,meterEnd,gate(ub,.23,.91,.25,.31),29),phase(ub,.49,.83));
    if(isOnStage&&cue.a>.005){
     let v=gate(lead,.01,.99,.27,.225);
     if(sceneAt().cards){
      [0,2,9,10,6].forEach((id,j)=>{
       let k=gate(lead,.045+.052*j,.99,.23,.25);
       const target=stageTarget(versionCard(j),1);
       steer(id,along(targets[id],target,k,72+12*(2-j)),phase(lead,.255+.052*j,.55+.052*j));
       if(k>.11)stash[id]=null
      })
     }else{
      let anchor=stageTarget(main,lead);
      const curr=targets[b];if(v>.09)stash[b]=null;
      steer(b,note(b,curr,anchor,v,38,null,null),phase(lead,.28,.75));
      if(extraHandle()){
       const id=bi%2?9:1;
       if(id!==b){
        const blend=gate(lead,.1,.97,.245,.22);
        const handle=within(other,.015,.99);
        steer(id,along(targets[id],handle,blend,23),phase(lead,.365,.84));
        if(blend>.15)stash[id]=null
       }
      }
     }
    }
    for(let i=0;i<12;i++){
     let stagger=.026+.013*(i*7%12);
     let arrive=phase(t,stagger,stagger+.20+.052*rnd(i));
     let leave=phase(t,last-.125+.011*(i*5%11),last+.057+.015*(i*5%11));
     if(!arrive||leave>=1)continue;
     let v=ease(arrive),swing=glide(leave,.1,.92);
     let dest=targets[i]||spawn[i];
     let p=along(spawn[i],dest,v,34+35*rnd(i+4));
     if(swing>0)p=along(p,[tl.r-70+i*3,tl.y+20],swing*.25,25);
     let alpha=glide(arrive,0,.5)*(1-smooth(leave));
     const cut=stash[i];
     if(cut&&alpha>.65&&v>.925)extra.push(()=>{
       dragTrail(cut.a,cut.b,cut.f,cut.arc,i);
       if(cut.type)carried(p,i,cut.ref,gate(cut.f,.06,.99,.26,.25),cut.type)
     });
     put(i,p,alpha,cueFx[i],(.68+.32*v)*(1-.38*swing),i===b?5:i===7?3:1)
    }
   }else{
    // During the finished cut the activity moves off the subject and follows the edit.
    const t=head,u=phase(t,0,end),a=gate(t,.10,end-.04,.53,.74);
    const [n,v]=repeatAt(t,2.77,.21);
    const pin=rolePlan[bi];
    const layerPoint=fromLayer(.23+.48*rnd(bi+4),.74);
    const h=gate(beat,-.08,here.end-here.start+.02,.23,.32);
    const id=pin===7?0:pin;
    const targetRow=[0,3,2,7,1,2,1,4,5,1,3,6][id];
    let tool=[front(0,0,-8),toKnob(),layerPoint,meter,layerPoint,followCode(t*.44),controls.chips[bi%6],front(4),front(5),center(grid[(bi*3+2)%16]),controls.slider[1],meter][id];
    let offset=Math.max(0,guideTimes[bi]-.58);
    let from=front(targetRow,10,-4);
    let vv=gate(beat,offset-.2,Math.min(here.end-here.start,guideTimes[bi]+1.65),.45,.43);
    let place=along(from,tool,vv,47);
    let p=phase(beat,guideTimes[bi],guideTimes[bi]+.32);
    if(isOnStage&&realFocus&&cue.a>.01){
     let q=gate(cue.v,0,1,.26,.29);
     place=along(place,stageTarget(main,cue.v),q,43);
     p=phase(cue.v,.28,.7)
    }
    if(sceneAt().cut){
      const fly=gate(beat,.96,2.05,.32,.31);
      place=along(front(0,0,-9),isOnStage?stageTarget(main,1):front(1,0,-5),fly,57);
      p=beat<.96?phase(beat,.21,.58):phase(beat,1.29,1.71)
    }
    if(h>.02)put(id,place,h*a,p,1,5);
    if(id!==5){
      let write=gate(v,.02,.95,.17,.15);
      let codeSpot=followCode(t*.6);
      let aim=pos([src.r-42,Math.min(codeSpot[1]+86,src.b-62)],codeSpot,glide(v,.033,.32));
      put(5,aim,write*a*.93,phase(v,.375,.53),.95,1)
    }
    const [ni,vI]=repeatAt(t,3.73,1.38);
    let assist=[1,6,11,9,4,8][ni%6];
    if(id!==assist){
     let a0=[toKnob(),controls.chips[(bi+4)%6],meter,center(grid[(ni*7)%16]),fromLayer(.18,.79),within(bin,.26,.8)][ni%6];
     let b0=[controls.slider[1],controls.slider[2],front(6,8,0),fromLayer(.53,.54),fromLayer(.77,.52),front(5,-24,3)][ni%6];
     let w=glide(vI,.37,.67);
     put(assist,along(a0,b0,w,37),a*gate(vI,.07,.91,.15,.16),phase(vI,.68,.79),.96,1)
    }
    const [j,k]=repeatAt(t,2.13,.7);
    const camCut=keeps[indexOf(cuts,t)];
    const cueIdx=indexOf(cueTimes,t+.28);
    const soundT=t-(P.cues[cueIdx]?.t??-10);
    const useSound=soundT>-.28&&soundT<=.77;
    let row=useSound?7:t-camCut.s<.96?5:[4,6,1,3][j%4];
    let tech=[0,9,2,10,7,8,11,3][row];
    let cp=front(row,16-15*glide(k,0,.58),-6+4*Math.sin(t*3.4));
    let intensity=useSound?gate(soundT,-.28,.77,.21,.27):gate(k,0,1,.22,.19);
    if(sceneAt().cut&&captionAt(cap)&&beat>=1.79&&beat<=3.07){
     tech=7;let v7=gate(beat,1.79,3.00,.36,.32);
     cp=along(front(4,0,-5),isOnStage?captionPos():front(4,0,-4),v7,58);
     intensity=1;
    }
    if(!actors.some(v=>v.id===tech))put(tech,cp,a*intensity,useSound?phase(soundT,0,.35):phase(k,.3,.47),.95,2);
    if(sceneAt().cards&&S.guides)for(let j=0;j<5;j++){
     let v=beat-.55-j*.135,aa=gate(v,-.095,.79,.17,.18);
     const id=[0,2,9,10,6][j];
     if(aa>.02){
      actors=actors.filter(r=>r.id!==id);
      const p=stageTarget(versionCard(j),1);
      put(id,along([p[0]-22,p[1]-70],p,glide(v,-.06,.22),18),aa,phase(v,.18,.45),.85,4)
     }
    }
   }
   if(extra.length)for(const fn of extra)fn();
   // Every tag prefers the lower right of its pointer. Flip only to avoid a collision or edge.
   actors.sort((a,b)=>b.z-a.z||a.id-b.id);
   const taken=[];
   for(let a of actors){
     const c=agents[a.id],z=a.sz;
     if(!Number.isFinite(a.x+a.y))continue;
     let w=(measure(c.name,14.2,700)+21)*z,h=24*z;
     let best=null,bestScore=1e10;
     const dx=15*z,dy=19*z;
     for(let [idx,[x,y]] of [[a.x+dx,a.y+dy],[a.x-w-5*z,a.y+dy],[a.x+dx,a.y-h-5*z],[a.x-w-6*z,a.y-h-6*z],[a.x+dx,a.y+dy+25*z],[a.x-w-5*z,a.y+dy+24*z]].entries()){
       let score=[0,.8,1.5,1.7,4,4.5][idx];
       const b=rc(x,y,w,h);
       if(x<3||b.r>W-4||y<5||b.b>H-5)score+=1100;
       for(let k of taken)if(b.x<k.r+3&&b.r>k.x-3&&b.y<k.b+3&&b.b>k.y-3)score+=20;
       for(let k of actors)if(k!==a&&k.alpha>.5&&k.x<b.r+3&&k.x+15*k.sz>b.x&&k.y<b.b+3&&k.y+19*k.sz>b.y)score+=6;
       if(b.x<stage.r&&b.r>stage.x&&b.y<stage.y+stage.h*.541&&b.b>stage.y+stage.h*.478)score+=5;
       if(b.r>stage.x+stage.w*.26&&b.x<stage.r-stage.w*.26&&b.y>stage.cy&&b.y<stage.y+stage.h*.84)score+=3;
       if(score<bestScore){bestScore=score;best=b}
       if(score===0)break
     }
     if(bestScore>=1100)best=rc(cl(best.x,3,W-w-3),cl(best.y,4,H-h-5),w,h);
     a.tag=best;taken.push(best)
   }
   for(let a of actors.reverse()){
     if(!a.tag)continue;
     fade(a.alpha,()=>{
      let q=a.tag,z=a.sz,c=agents[a.id],press=Math.sin(cl(a.p*2.3)*Math.PI);
      impact(a.x,a.y,a.id,a.p,z);
      fill(q.x-.85,q.y+.75,q.w+1.7,q.h+2.1,'#00000059',6.1*z);
      box(q,c.color,5.55*z);rim(q,'#16181d9c',5.55*z,1.07*z);
      txt(c.name,q.cx,q.cy,14.2*z,'#161921',700,'center');
      pointerShape(a.x,a.y,a.id,z,press)
     })
   }
 }
