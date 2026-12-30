// Laptop in millimetre-like scene units. The display is mounted to the rear hinge.
// Camera elevation, yaw, lid angle, keyboard and contact shadows share one transform.
function machineDeck(finish='alloy'){
  if(finish==='graphite')return fixed('graphite-deck',1230,759,()=>{
    box(0,1,1230,757,23,fade(11,22,871,752,'#36373c','#46464b','#303034','#292a2c'),'#696b72',4.5);
    box(73,43,1084,414,20,'#171719','#494b4f',2.5);
    const rows=['1234567890-=⌫','QWERTYUIOP[]\\','ASDFGHJKL;\'↵','⇧ZXCVBNM,./⇧','⌃⌥⌘ ⌘⌥←↓→'];
    for(let j=0;j<5;j++){
      const cols=rows[j],width=1061,unit=width/13,startX=84;
      let x=startX;
      for(let i=0;i<cols.length;i++){
        const q=cols[i],len=q===' ' ? 5 : q==='↵'?2:q==='⇧'?1.5:1;
        const w=unit*len-6,y=56+j*79.16;
        box(x,y,w,73,9,'#101013','#393a3f',1);
        box(x+1,y+1,w-2,68,8,fade(x,y,x,y+68,'#303034','#222226'),'#111114',1);
        segment(x+7,y+3,x+w-7,y+3,'#454547',1.28);
        if(q!==' ')text(q,x+w*.5,y+41,20,'#838489',400,'center','Segoe UI Symbol, sans-serif');
        x+=len*unit;
      }
    }
    box(357,481,516,236,15,fade(465,488,699,671,'#353539','#303034'),'#1c1d1f',2.5);
    segment(379,719,854,719,'#46474c',2);
    // Narrow stereo perforations remain visible grazing the deck.
    for(const a of [22,1173])for(let i=0;i<6;i++)for(let j=0;j<53;j++)dot(a+i*6,75+j*6.8,1.74,'#1a1a1c');
  });
  return fixed('machine-keys',1230,759,()=>{
    box(1,1,1228,756,16,fade(4,3,913,752,'#94959c','#999a9f','#85868b'),'#bdbfc4',2.51);
    box(103,60,1024,388,15,'#212126','#afafb6',3.3);
    box(106,60,1018,384,14,'#141417','#636369',2.2);
    // A slight lip at the bottom keeps the light from filling the well.
    segment(128,445,1102,445,'#b1b1b9',2.1);
    for(const [x,y,w,h] of alloyKeys){
      box(x-1,y,w+2,h+3,7,'#0f0f13');
      box(x+1,y+1,w-2,h-2,6,'#38383d');
    }
    box(383,480,464,247,12,fade(379,471,809,716,'#797a81','#888990'),'#6c6d74',2.3);
    segment(403,729,826,729,'#afb0b8',2);
    for(const a of [39,1155])for(let i=0;i<7;i++)for(let j=0;j<56;j++)dot(a+6*i,66+6.74*j,1.96,'#77777e');
  });
}
// Physical keycaps on the silver models. All rows use the same deck units.
// Keep the corner transitions short so the silhouette survives a very small insert.
const alloyKeys=(()=>{
  // Six lines of uniform, unmarked keys. The key bed and sidewalls
  // read the same footprints, even under a near-horizontal camera.
  const pitch=1009/16;
  return Array.from({length:96},(_,i)=>[
     113.5+(i%16)*pitch,60+63*Math.floor(i/16),pitch-4,58
  ]);
})();
function raisedKeys(plane,sweep){
  const point=(x,y,h)=>plane((x-615)*925/1230,3-h,76.5+(y-379.5)*563/759);
  const data=new Float32Array(alloyKeys.length*8*48*3);
  let offset=0;
  for(const [x,y,w,h] of alloyKeys){
    const glint=Math.pow(Math.E,-((x/1230+.26*y/759-sweep)**2)*144);
    const half=(x+w*.5);
    const tint=(v,g=0)=>[v+.06*g,v+.06*g,v*1.077+.011+.066*g];
    const corner=(i,d,z,l)=>{
      const r=5.4-d*.52;
      const u=i===1||i===2||i===3||i===4;
      const v=i>=3&&i<=6;
      const off=i===0||i===1||i===4||i===5;
      const a=d+(off?r:0),b=d+(off?0:r);
      return [point(u?x+w-a:x+a,v?y+h-b:y+b,z),tint(l,glint)];
    };
    const center=[point(half,y+.49*h,6.19),tint(.229,glint)];
    const write=([p,rgb])=>{
      data.set([p[0],p[1],p[2],0,0,rgb[0],rgb[1],rgb[2]],offset);
      offset+=8;
    };
    const quad=(a,b,c,d)=>{write(a);write(b);write(c);write(c);write(b);write(d)};
    for(let j=0;j<8;j++){
      const k=(j+1)%8,edge=[.452,.35,.215,.188,.137,.182,.322,.391][j];
      const a=corner(j,0,.1,.072),b=corner(k,0,.1,.072);
      const c=corner(j,.62,4.56,edge*.604),d=corner(k,.62,4.56,edge*.604);
      const e=corner(j,2.3,6.21,edge),f=corner(k,2.3,6.21,edge);
      quad(a,b,c,d);quad(c,d,e,f);
      quad(corner(j,2.3,6.21,j>=3&&j<=6?.185:.261),corner(k,2.3,6.21,k>=3&&k<=6?.185:.261),center,center);
    }
  }
  return [null,[],1,0,0,1,data];
}
function machineScreen(source,id='main',finish='alloy'){
  return buffer(1028,629,()=>{
    if(finish==='graphite')box(1,1,1026,627,22,fade(0,0,1028,32,'#373738','#88888a','#333336','#45454a'),'#777981',1.8);
    else box(1,1,1026,627,22,fade(0,0,1028,32,'#87888f','#b3b4b7','#86878c','#909196'),'#aaabae',1.41);
    box(4,4,1020,620,21,'#0b0b0c');
    cut(22,23,984,573,9,()=>{
      box(22,23,984,573,1,'#0a0a0a');
      if(source)c.drawImage(source,22,23,984,573);
      box(22,23,984,573,0,fade(96,36,761,611,'#ffffff00','#ffffff0b','#ffffff00','#ffffff14'));
    });
    dot(514,13,3.2,'#28292d');
  },'live-display-'+id);
}
// Use the same projected corners for framing, contacts and moving type.
// Bounds include the back of the lid and the front lip below the keys.
function machineHull(x,y,size,degrees,yaw,tilt,roll,dark=false){
  const lid=rad(degrees);
  const sz=size*.986;
  const model=rig(0,86,0,sz,tilt,yaw,roll);
  const hinge=(u,v,offset=0)=>model(u,-v*Math.sin(lid)-offset*Math.cos(lid),v*Math.cos(lid)-offset*Math.sin(lid)-205);
  const face=plane3(918,553,(u,v)=>hinge(u,276.5-v));
  const back=plane3(918,553,(u,v)=>hinge(u,276.5-v,12));
  const deck=plane3(925,563,(u,v)=>model(u,3,v+76.5));
  const base=plane3(925,563,(u,v)=>model(u,dark?20:31,v+76.5));
  const projected=v=>{const [a,b]=project3(v);return [x+a,y+b-86]};
  const all=[...face,...back,...deck,...base].map(projected);
  const ys=all.map(v=>v[1]),xs=all.map(v=>v[0]);
  const bounds={top:Math.min(...ys),bottom:Math.max(...ys),left:Math.min(...xs),right:Math.max(...xs)};
  return {face,back,deck,base,hinge,projected,bounds};
}
function machineRig(screen,x=540,y=1138,size=1,degrees=107,yaw=0,tilt=-21,roll=0,id='main',flash=-1,op=1,contact=null,finish='alloy'){
  if(op<.001)return;
  const dark=finish==='graphite';
  const material=fixed(finish+'-spine',1004,42,()=>{
    if(dark){
      box(0,0,1004,42,6,fade(0,0,0,41,'#414141','#222223','#1e1e1f','#36363a'));
      segment(3,3,1001,3,'#64656d',1.74);
      box(297,-5,410,13,6,'#151515');
      return;
    }
    box(0,0,1004,42,6,fade(0,0,0,41,'#b2b2b7','#777880','#66676e','#5c5c61'));
    box(354,0,296,16,6,'#393a3b');
  });
  const shell=fixed(finish+'-cover',966,589,()=>{
    if(dark){
      box(2,2,962,585,23,fade(15,17,932,587,'#303034','#444446','#2b2b2f'),'#737478',3);
      return;
    }
    box(2,2,962,585,23,fade(15,17,932,587,'#95969c','#999aa1','#89898e','#909197'),'#b6b7b9',2.69);
    box(453,263,62,62,13,'#595d61');
  });
  const {face,back,deck,base,hinge,projected,bounds}=machineHull(x,y,size,degrees,yaw,tilt,roll,dark);
  let frames=[
    [machineDeck(finish),deck,1,flash,.32],[material,[deck[2],deck[3],base[2],base[3]]],
    [material,[deck[0],deck[2],base[0],base[2]],.87],[material,[deck[1],deck[3],base[1],base[3]],.89],
    [machineScreen(screen,id,finish),face,1,flash,.164],[shell,back,1,flash,.69],
    [material,[face[0],face[1],back[0],back[1]],1],
    [material,[face[0],face[2],back[0],back[2]],.81],
    [material,[face[1],face[3],back[1],back[3]],.99],
  ];
  if(!dark&&degrees>8)frames.push(raisedKeys(rig(0,86,0,size*.986,tilt,yaw,roll),flash));
  // The slate casts a soft moving penumbra before the weight settles.
  const shade=base.map(project3);
  alpha(op,()=>{
    group(x,y-86,1,0,()=>{
      state(()=>{
        const k=contact===null?1:contact;
        c.filter='blur('+Math.max(3,(contact===null?17:5+47*(1-k))*size)+'px)';
        c.globalAlpha*=.45+.55*k;
        c.beginPath();for(let idx of [0,1,3,2])c.lineTo(shade[idx][0]+(contact===null?11:10+35*(1-k)),shade[idx][1]+(contact===null?18:7+65*(1-k)));
        c.closePath();paint(dark?'#000000d9':'#000000a1');
      });
      if(contact===null)floorShade(44*size,133*size,566*size,127*size,.78);
      else{
        const k=contact;
        const front=rmix(shade[2],shade[3],.5);
        const angle=Math.atan2(shade[3][1]-shade[2][1],shade[3][0]-shade[2][0])*180/PI;
        group(front[0]+41*size,front[1]+27-25*k,size,angle,()=>{
          floorShade(25,-68,646,157,.235+.287*k);
          floorShade(-29,3,526,(dark?17:21)+49*(1-k),(dark?.93:.626)*k);
        });
      }
    });
    solid(frames,x,y-86);
  });
  return {face:face.map(projected),deck:deck.map(projected),hinge,bounds};
}
