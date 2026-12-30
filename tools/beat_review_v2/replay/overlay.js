 // The program is the actual master. These temporary handles are a separate, switchable plane.
 function frameBox(b){
  const g=stage;
  return rc(g.x+g.w*b[0],g.y+g.h*b[1],g.w*b[2],g.h*b[3])
 }
 // The selection boxes and cursors are choreography, separate from the film.
 function showHandle(){return sceneAt().cut||sceneAt().cards||bi%4!==3}
 function extraHandle(){return bi%3!==0||sceneAt().cut}
 function regionOf(n,secondaryRegion=false){
   const s=scenes[n];
   if(horizontal){
    if(secondaryRegion)return frameBox([.16,.185,.32,.15]);
    return frameBox(n%2?[.125,.16,.75,.645]:[.102,.128,.796,.741])
   }
   if(secondaryRegion)return frameBox(n%2?[.185,.19,.36,.091]:[.464,.195,.334,.102]);
   if(s.cards)return frameBox([.064,.222,.872,.191]);
   if(s.cut)return frameBox([.15,.144,.7,.187]);
   if(bigArt())return frameBox([.107,.181,.786,.232]);
   if(/command|hand.?off|send to/i.test(s.name))return frameBox([.058,.343,.883,.112]);
   if(/score|outlier/i.test(s.name))return frameBox([.552,.18,.291,.128]);
   if(/clock|after a day/i.test(s.name))return frameBox([.19,.078,.62,.129]);
   const width=.69+.111*rnd(n+24);
   return frameBox([.5-width/2,.143,width,.188])
 }
 function captionRect(){
   const n=(captionAt(cap)?.text||'Captions').replace(/[,.!?]+$/,'').length;
   const w=cl(n*(horizontal?.013:.0292)+.059,.15,.91);
   return frameBox([.5-w*.5,horizontal?.81:bigArt()?.763:.487,w,.053]);
 }
 function versionCard(j){
   const p=ease(phase(beat,.33,.70)),a=phase(beat,.37,.84);
   const z=mix(j===2?1.33:.82,1,p);
   const cx=.5+(j-2)*.17477*p,cy=.314-4*a*(1-a)*Math.abs(j-2)*.0078;
   const w=.15972*z,h=.18359*z;
   return frameBox([cx-w*.5,cy-h*.5,w,h])
 }
 function focusTime(){
  if(building){
   const s=localSegment();
   const v=cl((at*A.fps-s.start)/(s.end-s.start));
   return {v,a:gate(v,-.025,.994,.14,.23)*glow*(1-glide(at,A.fillEnd/60-.03,A.fillEnd/60+.08)),B:gate(v,.13,1,.16,.21)}
  }
  const q=guideTimes[bi],l=sceneAt().cut?1.16:.83;
  let pt=phase(beat,q-.26,q-.26+l);
  if(sceneAt().cut)pt=phase(beat,1.15,2.41);
  return {v:pt,a:gate(pt,0,1,.13,.29),B:0}
 }
 function vectorBox(b,id,value,entra,options={}){
   if(value<=.01)return;
   let {x,y,w,h,r,cy,cx}=b;const k=roles[id],mag=cl(stage.w/556,.76,1.33),size=5.4*mag;
   const ghost=options.ghost;
   fade(value,()=>{
    const shift=1-glide(entra,0,.47);
    const calc=ghost?-1:1;
    x-=calc*w*.055*shift;y+=calc*h*.06*shift;
    w*=1+.073*shift;h*=1-.028*shift;
    r=x+w;cy=y+h/2;cx=x+w/2;
    if(options.guidelines)fade(.8*(1-glide(entra,.44,.9)),()=>{
     let x0=cl(x+entra*w,x,r),y0=y+h;
     line(stage.x,y0,stage.r,y0,'#f81f9e',1.05);
     line(cx,stage.y,cx,stage.y+stage.h*(horizontal||bigArt()?.88:.53),'#ff2fa4',1.05);
     enter(()=>{C.setLineDash([4,4]);line(x,stage.y,x,y0+16,'#eef6febc',1.1);line(r,stage.y,r,y0+16,'#eef6febc',1.1)});
     dot(cx,y0,3.2,'#f42b9a')
    });
    stroke(x,y,w,h,'#080c1460',0,2.7);stroke(x,y,w,h,k,0,1.6);
    if(!ghost){
     fill(x,y,w,h,k+'12');
     if(h>26){
      line(cx,y-14,cx,y,k,1.55);dot(cx,y-17,3.6,ink,k,1.4)
     }
     if(options.center) {
      line(cx-6,cy,cx+6,cy,'#101319ca',2);
      line(cx,cy-6,cx,cy+6,'#101319ca',2);
      dot(cx,cy,3.1,bg,k,1.5)
     }
    }
    let vertices=[[x,y],[r,y],[r,y+h],[x,y+h]];
    if(w>79&&!ghost)vertices.push([cx,y+h],[cx,y],[r,cy],[x,cy]);
    for(let [a,b] of vertices){
     fill(a-size/2-1,b-size/2-1,size+2,size+2,'#141524',.85);
     fill(a-size/2,b-size/2,size,size,'#fbfbff',.4);
     stroke(a-size/2,b-size/2,size,size,k,.4,1.3)
    }
    if(!ghost&&options.caption){
     const title=options.caption,sz=11.5*mag;
     const cw=measure(title,sz,700,true)+16;
     const xx=cl(x,stage.x+4,stage.r-cw-5),yy=y>stage.y+46?y-26*mag:y+h+6;
     fill(xx,yy,cw,20*mag,'#11131de0',3);
     mono(title,xx+8,yy+10.25*mag,sz,k,700)
    }
   })
 }
 function previewFX(){
  const q=stage;
  if(reduced)return;
  crop(q,()=>{
   const action=focusTime(),b=regionOf(bi);
   if(building&&returning<.01){
    const mag=cl(q.w/555,.72,1.27),off=12*mag;
    const txtLeft='SCENE  '+pad(bi+1)+' / '+pad(nScenes);
    const cw=measure(txtLeft,12*mag,700,true)+20*mag;
    fade(glow,()=>{
     fill(q.x+off,q.y+off,cw,23*mag,'#14161fdb',4);
     mono(txtLeft,q.x+off+10*mag,q.y+off+11.6*mag,12*mag,ink,700);
     const text='12 agents building',aw=measure(text,12.1*mag,600)+34*mag;
     fill(q.r-off-aw,q.y+off,aw,23*mag,'#10131ddd',4);
     dot(q.r-off-aw+11*mag,q.y+off+11.5*mag,3.2*mag,lime);
     txt(text,q.r-off-9*mag,q.y+off+11.85*mag,12.1*mag,ink,600,'right');
     const tag='F '+String(f).padStart(4,'0')+' / '+P.frames;
     const fw=measure(tag,11.6*mag,500,true)+15*mag;
     fill(q.r-off-fw,q.b-off-23*mag,fw,23*mag,'#14161fdc',3);
     mono(tag,q.r-off-7.5*mag,q.b-off-11.5*mag,11.6*mag,ink,500,'right')
    });
    if(sceneAt().cards&&action.a>.25){
     for(let j=0;j<5;j++){
      const tile=versionCard(j);
      const easeIn=gate(action.v,.08+.063*j,.94,.18,.19);
      vectorBox(tile,[0,2,9,10,6][j],easeIn,action.v,{ghost:true})
     }
    }else{
     vectorBox(b,rolePlan[bi],action.a,action.v,{guidelines:true,center:true,caption:scenes[bi].verb.toUpperCase()+'  / '+pad(bi+1)});
     if(extraHandle())vectorBox(regionOf(bi,true),bi%2?9:1,action.B*.96,action.v,{ghost:true});
    }
    if(captionAt(cap)&&!horizontal&&!bigArt()){
     vectorBox(captionRect(),7,gate(action.v,.16,.89,.13,.22),action.v,{ghost:true})
    }
   }else if(played&&run||played&&!run&&!done){
    if(showHandle())vectorBox(b,rolePlan[bi],action.a*.9,action.v,{guidelines:sceneAt().cut||bi%4===1,ghost:false});
    if(sceneAt().cut&&captionAt(cap)){
     let tint=gate(beat,2.0,2.86,.1,.22);
     vectorBox(captionRect(),7,tint,phase(beat,2.0,2.86),{ghost:true})
    }
    if(sceneAt().cards){
     for(let j=0;j<5;j++) {
      const time=beat-(.6+j*.135);
      vectorBox(versionCard(j),[0,2,9,10,6][j],gate(time,0,.78,.1,.3)*.9,phase(time,0,.78),{ghost:true})
     }
    }
   }
   if(building&&returning>0){
     let a=Math.sin(Math.PI*returning);
     fade(a*.48,()=>box(q,'#0a0f18'));
     fade(a,()=>{
      let cx=q.cx,cy=q.cy;
      fill(cx-94,cy-24,188,48,'#101218e3',6);
      for(let i=0;i<2;i++){let u=cx-64+i*10;poly([u-9,cy,u+1,cy-7,u+1,cy+7],lime)}
      mono(code(head),cx+16,cy+.4,17,ink,700,'center')
     })
   }
  })
 }
