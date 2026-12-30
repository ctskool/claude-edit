 // Cubic controls, selected colors, and measured stereo levels.
 const controls={};
 function motionPanel(q) {
  controls.meter=null;
  const s=sceneAt();
  barTitle(q,'Inspector','sliders',blank?'':s.verb);
  const left=q.x+13,right=q.r-13,w=right-left;
  const tight=q.h<510;
  let y=q.y+48;
  const t=building?at*1.3:clockT;
  const h=cl(q.h*.235,82,188);
  const regionCurve=rc(left,y,w,h);
  controls.curve=regionCurve;
  box(regionCurve,'#131418',4);rim(regionCurve,'#393b43',4);
  const px=left+11,py=y+13,pw=w-22,ph=h-25;
  const b=(bi+(building?Math.floor(at*2.7):0))%4;
  const curveParams=[[.16,.82,.29,.99],[.37,.03,.58,.99],[.22,1.05,.45,1.12],[.25,1.29,.54,.87]];
  const m=curveParams[b];
  const wobble=blank?0:.073*Math.sin(t*4.23);
  const xy1=[px+pw*(m[0]+wobble*.72),py+ph*(1-m[1]+wobble*.5)];
  const xy2=[px+pw*(m[2]+.072*Math.sin(t*3.5+2)),py+ph*(1-m[3]-.029*Math.sin(t*4.86))];
  xy1[1]=cl(xy1[1],y+6,y+h-5);xy2[1]=cl(xy2[1],y+6,y+h-5);
  controls.pt1=xy1;controls.pt2=xy2;
  const blend=building?glide(at,.13,.5):blank?0:1;
  const current=building?(at*2.1)%1:frac;
  crop(regionCurve,()=>{
   for(let j=0;j<=8;j++)line(px+pw*j/8,py,px+pw*j/8,py+ph,j%2?'#282a30':'#303238',.9);
   for(let j=0;j<=4;j++)line(px,py+j*ph/4,px+pw,py+j*ph/4,'#2e3036',.9);
   if(blank)return;
   clip(left,y,w*blend,h,0,()=>{
    enter(()=>{C.setLineDash([3,4]);line(px,py+ph,px+pw,py,'#535661',1)});
    const p0=[px,py+ph],p3=[px+pw,py];let pts=[];
    let spring=b===3;
    for(let i=0;i<=80;i++){
     let a=i/80,d=1-a,xx=d**3*px+3*d*d*a*xy1[0]+3*d*a*a*xy2[0]+a**3*p3[0];
     let yy=d**3*p0[1]+3*d*d*a*xy1[1]+3*d*a*a*xy2[1]+a**3*p3[1];
     if(spring){xx=px+a*pw;yy=py+ph*(.116+.88*Math.exp(-5.8*a)*Math.cos(a*8.75))}
     pts.push(xx,yy)
    }
    poly([...pts,px+pw,py+ph,px,py+ph],grad(px,py,px,py+ph,['#d4fa4022','#d4fa4000']));
    if(!spring){
     for(const [a,e] of [[p0,xy1],[p3,xy2]]){
      line(a[0],a[1],e[0],e[1],'#f6fdacc5',1.1);dot(e[0],e[1],3.6,'#22252a','#e9fb94',1.6)
     }
    }
    draw(pts,lime,2.6);
    fill(px-3,pts[1]-3,6,6,lime,1.3);fill(px+pw-3,pts.at(-1)-3,6,6,lime,1.3);
    let j=cl(Math.round(current*80)*2,0,160);
    line(pts[j],py,pts[j],py+ph,'#dffe8088',1.15);
    dot(pts[j],pts[j+1],4.4,lime,'#141514',1.2);
    mono(modes[b].toUpperCase(),right-11,y+h-14,10.5,'#c7d08b',700,'right')
   })
  },4);
  y+=h+8;
  const optionW=(w-9)/4;
  for(let j=0;j<4;j++){
   const xx=left+j*(optionW+3),on=!blank&&b===j;
   fill(xx,y,optionW,21,on?lime:'#303238',3);
   txt(modes[j],xx+optionW*.5,y+10.5,11.5,on?'#171c0a':'#c2c4cc',on?700:500,'center')
  }
  y+=33;
  if(!tight){
   txt('Transform',left,y+7,13.4,ink,600);
   icon('diamond',right-7,y+7,15,sub);
   y+=28
  }
  const rowH=cl((q.h-320)/10+4,19,31);
  controls.slider=[];
  for(let j=0;j<4;j++){
   let yy=y+rowH*(j+.5),p=cl(.45+.3*Math.sin(t*(building?4.5:2.23)+j*5+bi*.37)*(.4+Math.abs(Math.cos(t*.9))),.16,.85);
   if(j===1)p=cl(.40+.22*Math.sin(t*2.7+bi)+.12*Math.sin(t*1.2),.1,.92);
   if(j===3)p=.87+.13*Math.cos(t*3.9+1);
   if(blank)p=[.5,.5,.5,1][j];
   const prop=[Math.round(P.width*.5+(p-.5)*P.width*.96)+' px',Math.round(blank?100:84+p*43)+'%',((p-.5)*16).toFixed(1)+'°',Math.round(100*p)+'%'][j];
   const x0=left+cl(w*.252,62,84),x1=right-76,xx=mix(x0,x1,p);
   txt(names[j],left,yy,12.7,sub,500);
   if(x1>x0+10){
    fill(x0,yy-1.6,x1-x0,3.2,'#51535c',1.6);
    fill(x0,yy-1.6,xx-x0,3.2,j===0&&!blank?'#c2d882':'#b9bcc5',1.6);
    dot(xx,yy,4.7,ink,'#1d1f24',1.25)
   }
   controls.slider.push([xx,yy]);
   mono(prop,right-20,yy,11.9,soft,500,'right');
   diamond(right-5,yy,4.2,blank?'#292a31':Math.abs((t*2)%4-j)<.82?lime:'#888c97',blank?'#787c87':null)
  }
  y+=rowH*4+10;line(q.x,y,q.r,y,edge);
  y+=11;
  if(!tight){
    icon('drop',left+7,y+6,13.6,sub);txt('Colors',left+22,y+7,13.2,ink,600);
    mono(P.style.toUpperCase(),right,y+7,11.3,sub,500,'right');
    y+=25
  }
  const chip=cl((w-25)/6,17,tight?23:29),step=(w-chip)/5;
  controls.chips=[];
  for(let j=0;j<6;j++){
   let xx=left+step*j;
   const on=!blank&&j===(bi+Math.floor(building?at*7:clockT*1.6))%6;
   fill(xx,y,chip,chip,palette[j],4);
   stroke(xx,y,chip,chip,'#ffffff32',4);
   if(on){stroke(xx-2.5,y-2.5,chip+5,chip+5,ink,5,1.2);icon('check',xx+chip/2,y+chip/2,chip*.54,j===5?ink:bg,2.6)}
   controls.chips.push([xx+chip*.5,y+chip*.5])
  }
  y+=chip+14;
  if(q.b-y>=28){line(q.x,y,q.r,y,edge);y+=17}
  const rem=q.b-y;
  if(rem<15)return;
  mono('MIXER',left,y,11.1,sub,700);
  mono(muted?'MUTED':'48 kHz',right,y,11.4,muted?lime:sub,500,'right');
  y+=12;
  const remain=q.b-y-8;
  if(remain<12)return;
  const mCount=remain>91?4:remain>55?3:2;
  const labels=mCount===4?['Voice','SFX','Bus A','Master']:mCount===3?['Voice','SFX','Master']:['Voice','Master'];
  for(let i=0;i<mCount;i++){
   const yy=y+(i+.5)*remain/mCount;
   txt(labels[i],left,yy,11.9,soft);
   const m=labels[i]==='SFX'?roles[3]:labels[i]==='Voice'?roles[11]:labels[i]==='Bus A'?roles[1]:lime;
   const power=muted?0:(i===0?lev[1]:i===mCount-1?lev[0]:lev[1]*(.6+.3*Math.sin((at+i)*13)))*.01;
   const st=left+57,width=w-113,n=Math.floor(width/4.5);
   if(n>4)for(let p=0;p<n;p++)fill(st+p*width/n,yy-3.2,width/n-1.1,6.4,p<n*power?(p>n*.88?'#ffb466':m):'#3d4046',.7);
   mono(power<.004?'–∞':((power-1)*42).toFixed(1),right,yy,11.4,sub,500,'right');
   controls.meter=[st+width*power,yy]
  }
 }
