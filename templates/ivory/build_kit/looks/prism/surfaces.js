// Broad light app surfaces sit just below pure white. Work on the page
// before the marker, pointer, projection, title and camera are composited.
// Use 'fine' on a cached insert when quiet controls need the extra contrast.
const pageInkCurve=Uint8Array.from({length:256},(_,v)=>
  v<=58?v:Math.round(58+181*((v-58)/197)**1.54));
function lightPage(mode='paper'){
  if(c.canvas===canvas)throw Error('Use lightPage inside a separate page buffer');
  const {width:w,height:h}=c.canvas;
  if(mode==='paper'){
    state(()=>{
      c.resetTransform();c.filter='none';c.shadowColor='transparent';
      c.globalCompositeOperation='source-atop';
      c.globalAlpha=16/255;c.fillStyle='rgb(0,0,0)';
      c.fillRect(0,0,w,h);
    });
    return;
  }
  if(mode!=='fine')throw Error('Choose paper or fine for the page light');
  const frame=c.getImageData(0,0,w,h),a=frame.data;
  for(let i=0;i<a.length;i+=4){
    if(!a[i+3])continue;
    a[i]=pageInkCurve[a[i]];
    a[i+1]=pageInkCurve[a[i+1]];
    a[i+2]=pageInkCurve[a[i+2]];
  }
  c.putImageData(frame,0,0);
}

// Sampling a recorded surface never modifies the underlying source.
function texture(name,img,sx,sy,sw,sh,width,height,r=0,ink=null,light=null){
  return fixed(name,width,height,()=>{
    cut(0,0,width,height,r,()=>{
      if(ink)box(0,0,width,height,0,ink);
      c.imageSmoothingQuality='high';
      c.drawImage(img,sx,sy,sw,sh,0,0,width,height);
    });
    if(light!=null)lightPage(light);
  });
}
function magnifier(source,sx,sy,sw,sh,x,y,r,k=1){
  if(k<=0)return;
  group(x,y,k,0,()=>{
    shadow(()=>dot(0,0,r+4,'#171719'),46,27,'#000b');
    state(()=>{
      c.beginPath();c.arc(0,0,r,0,TAU);c.clip();
      c.drawImage(source,sx,sy,sw,sh,-r,-r,r*2,r*2);
      box(-r,-r,r*2,r*2,0,fade(-r,-r,r,r,'#fff4','#ffffff04','#ffffff00'));
    });
    dot(0,0,r+2,null,fade(-r,-r,r,r,'#fff','#b6b6bc','#fff'),7.4);
    for(let j=0;j<4;j++)group(0,0,1,j*90,()=>segment(0,r-16,0,r+27,WH,7));
  });
}
function marker(x,y,w,h,p=1,tone='#fee674',op=.74){
  alpha(op,()=>{
    box(x,y,w*sat(p),h,0,tone);
  });
}
function onSwitch(x,y,progress,color='#36c465',size=1){
  group(x,y,size,0,()=>{
    box(-58,-32,116,64,32,'#a2a2aa');
    alpha(progress,()=>box(-58,-32,116,64,32,color));
    shadow(()=>dot(-26+52*progress,0,27,'#fff'),5,3,'#0007');
  });
}
function symbolCard(key,size=242,ink=null,bg='#f9f9fa',border='#c7c7cf',sizeRatio=.71){
  return fixed('symbol-'+key+ink+bg+size,size,size,()=>{
    box(2,2,size-4,size-4,.219*size,bg,border,3);
    paintIcon(key,size/2,size/2,size*sizeRatio,size*sizeRatio,ink);
    box(2,2,size-4,size-4,.219*size,fade(0,0,size,size,'#ffffff28','#ffffff00','#0000000b'));
  });
}
function dataWire(t,a,b,x1,y1,x2,y2,accent='#297aff',options={}){
  const {spacing=32,weight=7,flip=false}=options;
  let l=Math.hypot(x2-x1,y2-y1);
  if(l<2)return;
  const p=eased(t,a,b);
  if(p===0)return;
  group(x1,y1,1,Math.atan2(y2-y1,x2-x1)*180/PI,()=>{
    segment(0,0,l*p,0,'#6d6d71',weight);
    segment(0,0,l*p,0,accent+'94',weight);
    for(let j=0;j<=l/spacing;j++){
      const u=(j*spacing+(t-a)*260)%l,v=flip?l-u:u;
      if(v>p*l||v<1)continue;
      const k=Math.min(norm(v,0,12),1-norm(v,l-12,l));
      shadow(()=>dot(v,0,weight*.9*k,WH),18,0,accent);
    }
  });
}
function iconDepth(img,x,y,s=1,depth=27,rx=-6,ry=-28,rz=0,shade='#929292',shine=0){
  // Extruded rounded artwork with light falling off along the cut edge.
  const edge=fixed('edge'+shade+img.width,img.width,img.height,()=>{
    c.drawImage(img,0,0);
    c.globalCompositeOperation='source-in';
    box(0,0,img.width,img.height,0,fade(0,0,0,img.height,'#dbdbdf',shade,shade,'#434348'));
  });
  const ax=rad(ry),ay=rad(rx),n=Math.max(2,Math.ceil(depth*1.06));
  for(let i=n;i>=0;i--){
    const k=i/n,dx=-Math.sin(ax)*k*depth,dy=Math.sin(ay)*k*depth;
    const z=s*(1-.012*k);
    if(i===0)plane(img,x+dx,y+dy,z,rx,ry,rz);
    else put(edge,x+dx,y+dy,z*Math.cos(ax),rz,1,0,z*Math.cos(ay));
  }
  if(shine>0)alpha(shine,()=>dot(x,y,s*img.width*.49,glow(x,y,s*img.width*.49,'#ffffff33','#fff0')));
}
function heroPlate(key,title,body,accent='#2966db'){
  return buffer(414,624,()=>{
    box(1,1,412,622,20,fade(0,0,399,624,'#17171a','#060608','#111113'));
    box(2,2,410,620,20,null,fade(0,0,413,623,'#898992','#505056','#313135'),3);
    centered(title,207,84,39,'#f6f6f8',700,355,-.7);
    group(207,335,1,0,()=>box(-204,-202,408,408,0,glow(0,0,199,accent+'70',accent+'22','#0000')));
    group(207,334,1,0,body);
  },'plate-live-'+key);
}
// Carry objects along a cubic path with accelerated release, drag and a real
// destination. Coordinates are design-space pixels, durations are seconds.
function pathPoint(a,b,c1,c2,u){
  const w=1-u;
  return [0,1].map(i=>w*w*w*a[i]+3*u*w*w*c1[i]+3*u*u*w*c2[i]+u*u*u*b[i]);
}
function stream(t,start,finish,points,dest,colors,n=1450,bend=196){
  if(t<start||t>finish)return;
  const p=norm(t,start,finish),batch=Array.from({length:colors.length},()=>[]);
  for(let i=0;i<n;i++){
    const r=rand(i*5+133),v=rand(i*5+134),s=rand(i*5+135);
    const [x,y,span,thick]=points[i%points.length];
    const X=x+span*(r-.5),Y=y+thick*(v-.5);
    const lo=.29*r+.15*rand(12+i),hi=.64+.34*rand(i+19);
    if(p<lo||p>hi)continue;
    const k=norm(p,lo,hi),u=smooth(k);
    const [dx,dy,dw,dh]=dest;
    const to=[dx+(s-.5)*dw,dy+(rand(i*5+136)-.5)*dh];
    const first=[X-bend*(.55+v*.83),Y+(s-.5)*448];
    const second=[dx-bend*-.65,dy+24+(v-.5)*443];
    const a=pathPoint([X,Y],to,first,second,u),b=pathPoint([X,Y],to,first,second,Math.min(1,u+.012+.019*s));
    batch[Math.floor(rand(i*5+137)*colors.length)].push([a,b]);
  }
  for(let i=0;i<batch.length;i++){
    c.beginPath();
    for(const [a,b] of batch[i]){c.moveTo(...a);c.lineTo(...b)}
    c.lineCap='round';paint(null,colors[i],i%2?2.4:1.8);
  }
}
