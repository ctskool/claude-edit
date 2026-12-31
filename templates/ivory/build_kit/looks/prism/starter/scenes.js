// The transcript study is a starting point for timing in edit.json.
// Each scene uses the 1080 x 1920 artboard centered at 540,960. All timing is
// absolute. Local video is a sequence of real frames, so reverse seeks work.
const shots = D.content;
function sourceFor(row, t) {
  const key = row.media;
  if (D.clips[key]) return film(key, (row.trim || 0) + Math.max(0, t - row.frame / 30));
  if (D.images[key]) return pic(key);
  throw Error('Missing image or clip for frame '+row.frame+' in edit.json');
}
// Terminal question and answer. The marker and the new row advance on
// exactly the same frame even inside a multi-sample camera movement.
function resultClock(row,t){
  const frame=Math.floor(30*t+.000001);
  const visible=row.results.filter(v=>v.frame<=frame).length;
  const elapsed=visible?frame-row.results[visible-1].frame:0;
  const spinning=visible>0&&(visible<row.results.length||elapsed<14);
  return {visible,active:spinning?visible-1:-1};
}
function resultHeader(row,id){
  // Print the letters into coarse type, then light their vertical edges.
  // Use the user's own short title as the silhouette, including punctuation.
  return fixed('status-type-'+id,660,209,()=>{
    const label=row.title.trim();
    const size=16;
    const w=Math.ceil(measure(label,size,800,MONO,-.7)+5);
    const pixels=fixed('status-pixels-'+id,w,24,()=>{
      text(label,2,16,size,WH,800,'left',MONO,-.7);
      const im=c.getImageData(0,0,w,24),a=im.data;
      for(let k=3;k<a.length;k+=4)a[k]=a[k]>=91?255:0;
      c.putImageData(im,0,0);
    });
    const gain=Math.min(9.1,627/w);
    const d=Math.round(gain*w),h=Math.round(24*gain);
    c.imageSmoothingEnabled=false;
    const a=Math.round(118-11*gain);
    for(let y=16;y>=0;y-=2){
      c.drawImage(pixels,Math.round(.31*y)+2,a+y,d,h);
    }
    c.globalCompositeOperation='source-in';
    box(0,0,660,209,0,fade(0,28,23,197,'#641612','#270505','#0e0402'));
    c.globalCompositeOperation='source-over';
    c.drawImage(pixels,2,a,d,h);
    c.globalCompositeOperation='source-atop';
    const cap=buffer(w,24,()=>{
      c.drawImage(pixels,0,0);
      c.globalCompositeOperation='source-in';
      box(0,0,w,24,0,fade(0,4,1,19,'#ff4735','#ee2523','#ce1718'));
    });
    c.drawImage(cap,2,a,d,h);
  });
}
function resultBadge(row,id){
  return fixed('status-logo-'+id,244,232,()=>{
    if(row.icon){
      const img=pic(row.icon);
      put(img,122,116,Math.min(210/img.width,208/img.height));
      return;
    }
    // A prompt with a blinking insertion point cut out of its red shell.
    const pattern=[
      '001111111111111100','011111111111111110','111111111111111111',
      '111111111111111111','110001111111111111','111000111111111111',
      '111100011111111111','111110001111111111','111100011111111111',
      '111000111111111111','110001110000000111','111111110000000111',
      '111111111111111111','011111111111111110','001111111111111100'
    ];
    for(let j=0;j<30;j++){
      for(let i=0;i<36;i++){
        if(pattern[j>>1][i>>1]!=='1')continue;
        const x=14+6*i,y=28+6*j;
        const n=rand(1639+59*j+i);
        box(x,y,5.83,5.63,0,n<.2?'#861214':n<.68?'#cd1d1d':'#ff4436');
        if(n>.66)box(x+1.1,y+2.2,4,1.3,0,'#ff7766');
      }
    }
  });
}
function resultShot(row,id,t,u){
  // Freeze the terminal state across the shutter. A transition samples
  // its incoming and outgoing plates at the requested boundary instants.
  const now=Math.abs(t-motion.time)<.018?motion.time:t;
  const {visible,active}=resultClock(row,now);
  const panel=buffer(944,790,()=>{
    mac(944,790,row.body,{bar:60});
    put(resultBadge(row,id),152,198);
    put(resultHeader(row,id),600,183,.974);
    for(let j=0;j<visible;j++){
      const y=364+76*j;
      if(j===active)spinMark(58,y-16,21,now-row.results[j].frame/30,RED);
      else dot(58,y-15,10,'#e52526');
      setType(row.results[j].text,99,y,52,800,WH,600,'left',-.76,MONO);
    }
    consoleFoot(944,790,now,'');
  },'terminal-output-'+id);
  const drift=smooth(norm(u,0,1));
  const pose=rig(-3+6*drift,1+6*drift,-12+12*drift,
    .986+.026*drift,1.7-2.9*drift,-2.29+3.34*drift,.29-.58*drift);
  floorShade(541,1361,403,29,.667);
  solid([[panel,plane3(944,790,pose),1,-.9+2.86*norm(u,.06,.875),.134]]);
}

function panelShot(row, id, t, u) {
  const speech = row.kind === 'speech';
  const script = speech ? D.words.slice(row.first,row.last+1).map(w=>w.text).join(' ') : row.body;
  const light = row.kind==='note';
  const heading = speech ? 'Voice cut' : row.title;
  const ink = light ? '#151515' : '#fafafa';
  const face = light ? SANS : MONO;
  const preferred = speech ? 52 : 55;
  let sz=preferred, lines;
  for(;sz>=32;sz-=2){
    lines = fitLines(script,829,sz,light?700:500,face);
    if(lines.length*sz*1.4<641)break;
  }
  const height = Math.min(880,201+Math.ceil(lines.length*sz*1.4));
  const panel = buffer(944,height,()=>{
    mac(944,height,heading,{light,paper:light,lights:!light,bar:63});
    const entered = t-row.frame/30;
    const pos = Math.round(eased(u,-.021,.748,smooth)*script.length);
    let i=0;
    for(const [j,line] of lines.entries()){
      const focused = j===row.focus;
      const base = 128+sz*.684+j*sz*1.4;
      if(focused && light)marker(44,base-sz*.866,Math.min(864,21+measure(line,sz,700,face)),sz*1.06,
                                 eased(u,.218,.652),'#ffda63');
      const s = speech || light ? line : line.slice(0,Math.max(0,pos-i));
      text(s,54,base,sz,!light&&focused?RED:ink,light?700:500,'left',face,0,836);
      if(!speech&&!light&&pos>=i&&pos<=i+line.length&&Math.floor(entered*3.3)%2===0){
        box(58+measure(s,sz,500,face),base-sz*.83,sz*.465,sz,0,WH);
      }
      i+=line.length+1;
    }
  },'words-'+id);
  const q=eased(u,0,.966,smooth);
  const view=rig(0,8,0,.968+.036*q,1.1-2.2*q,(id%2===0?-1:1)*(8-14*q),-2+2.7*q);
  floorShade(541,982+height*.517,403,31,.75);
  solid([[panel,plane3(944,height,view),1,-.75+2.6*norm(u,0,.64),.37]]);
}
function screenShot(row,id,t,u){
  const src=sourceFor(row,t);
  const W=986, H=row.kind==='laptop'?587:860;
  const panel=buffer(W,H,()=>{
    const r=row.crop || [0,0,src.width,src.height];
    const [x,y,w,h]=r;
    if(!(w>0&&h>0&&x>=0&&y>=0&&x+w<=src.width&&y+h<=src.height))throw Error('Source crop out of bounds at '+row.frame);
    const zoom=1+((row.zoom||1)-1)*smooth(u);
    const s=Math.min(W/w,H/h)*zoom;
    const dx=(W-w*s)/2,dy=(H-h*s)/2;
    cut(0,0,W,H,21,()=>{
      box(0,0,W,H,21,'#161619');
      c.drawImage(src,x,y,w,h,dx,dy,w*s,h*s);
      // Absolute source pixels. Tag a specific phrase on a real capture.
      if(row.mark){
        const [mx,my,mw,mh]=row.mark;
        marker(dx+(mx-x)*s,dy+(my-y)*s,mw*s,mh*s,eased(u,.228,.576));
      }
    });
    box(1,1,W-2,H-2,21,null,'#b9b9bc74',2);
  },'proof-'+id);
  if(row.kind==='laptop'){
    room(540,1226,.84);
    const p=norm(u,-.031,.31);
    machineRig(panel,540,1141+151*(1-cubic(p)),.916,12+94*bump(p),
      16-27*smooth(u),-23,0,'demo-'+id,-.48+2.11*norm(u,.16,.55),1,cubic(p),row.finish||'alloy');
  }else{
    const pose=rig(0,0,0,.993,2.4-3.6*u,-6+11*smooth(u),-.99+1.56*u);
    solid([[panel,plane3(W,H,pose),1,-1+2.53*norm(u,0,.431),.36]]);
  }
}
// A square transparent mark leaves the tile, turns, and returns to its seat.
// The title is fully visible on the chosen word even across a half-frame seek.
function badgeTiming(row,id,t){
  const start=row.frame/30,end=shots[id+1]?shots[id+1].frame/30:D.end;
  const mode=id?row.transition:null;
  const edge=mode==='scatter'?row.folds===false?.704:1.09:.353;
  const wait=mode==='scatter'||mode==='push'?Math.min(.481*(end-start),row.seconds||edge):0;
  const span=end-start-wait;
  const intro=start+wait;
  const center=Number.isInteger(row.landFrame)?row.landFrame/30:intro+.382*span;
  const rise=norm(t,intro+.072*(center-intro),center);
  const fall=norm(t,center+(end-center)*.421,center+(end-center)*.963);
  const show=norm(t,center-Math.min(.296,.63*(center-intro)),center);
  const phase=norm(t,intro,end);
  const drift=smooth(norm(t,center-.449*(center-intro),center+.567*(end-center)));
  return {lift:smooth(rise)*(1-smooth(fall)),show,center,drift,phase,rise,fall};
}
function badgeLighting(contours){
  // Use the color at the actual silhouette, including the walls of any holes.
  let count=0,y=0;
  for(const ring of contours)for(const p of ring){
    const [r,g,b]=p[4];y+=.213*r+.715*g+.072*b;count++;
  }
  if(!count)throw Error('No visible symbol to light');
  y/=count;
  return {charcoal:y>.613,bounce:1-smooth(norm(y,.19,.521))};
}
function badgeShot(row,id,t,u){
  const {lift,phase,center,show,drift}=badgeTiming(row,id,t);
  const key='badge-'+id+'-'+row.icon+'-'+(row.accent||'original');
  const body=fixed(key,568,568,()=>paintIcon(row.icon,284,284,548,548,row.accent||null));
  const {charcoal,bounce}=badgeLighting(traceBadge(body));
  const base=fixed(charcoal?'badge-slate':'badge-tile',576,576,()=>{
    const enamel=charcoal?['#505058','#313137','#19191e']:['#fff','#fafaff','#dedfe9'];
    box(2,2,572,572,127,fade(0,0,211,576,...enamel),charcoal?'#6c6d78':'#d2d2db',4);
  });
  const cast=fixed(key+'-shadow',488,488,()=>{
    c.filter='blur(14px)';paintIcon(row.icon,244,244,343,343,'#201c37');
  });
  // Keep the printed symbol registered to the tile for the entire orbit.
  // Useful for short names where reading the mark is the point of the shot.
  if(row.treatment==='tile'){
    const open=smooth(phase),turn=smooth(norm(phase,.32,.977));
    const pic=fixed(key+'-flat',576,576,()=>{
      put(base,288,288);
      put(body,288,288,.745);
    });
    const x=540-28*Math.sin(TAU*phase),y=912-79*lift-23*Math.sin(phase*PI)+12*turn;
    const swing=Math.sin(PI*drift);
    const size=303+65*lift+32*swing;
    const pose=rig(0,0,0,size,-11+9*drift-3*turn,-21+55*drift-49*turn,
      -4-9*Math.sin(PI*phase)+12*open-8*turn);
    room(540,1225,.523);
    floorShade(x,1104,213+34*lift,41,.731-.283*lift);
    const edge=roundedEdge(.987,.987,.218,-.003,-.127,pose,
      (l,e)=>charcoal?[.099+.173*l+e,.107+.178*l+e,.129+.214*l+e]:
        [.371+.413*l+e,.337+.428*l+e,.441+.464*l+e],1.61);
    solid([edge,[pic,plane3(1,1,pose),1,-.84+2.32*phase,.463,1]],x,y);
    badgeTitle(row,show,t,center);
    return;
  }
  const fold=1-(1-lift)**1.72,arc=Math.sin(PI*fold);
  const pitch=-11+6*drift,yaw=21-37*smooth(phase),bank=-7+11*smooth(phase);
  const size=306+29*lift+21*Math.sin(phase*PI);
  const x=540-19*Math.sin(TAU*phase),y=891-22*lift+12*Math.cos(PI*phase);
  const plate=rig(0,.464*size*fold,-38*fold,size*(1-.117*fold),
       lerp(pitch,77,fold),yaw*(1-fold),bank*(1-fold));
  const depth=.016+.157*lift,span=size*(.73+.524*lift);
  const clearance=1.66*arc-.31*arc*arc;
  const pose=rig(0,-size*(.172*lift+.05*arc),.5*span*depth+.433*size*clearance,
        span*(1-.087*arc),lerp(pitch,14-29*smooth(phase),lift),
        lerp(yaw,-51+89*drift,lift),lerp(bank,-11+19*drift,lift)+10*arc);
  const faces=[];
  room(540,1231,.53);
  if(bounce*lift>.001){
    const cx=x-42+69*drift,cy=y-91*lift;
    alpha(bounce*smooth(norm(lift,.058,.634)),()=>{
      box(cx-567,cy-567,1134,1134,0,glow(cx,cy,562,'#a2a5af','#676c78','#36363d7e','#24242800'));
    });
  }
  floorShade(x,1105+21*Math.sin(PI*phase),219+52*lift,39,.737-.223*lift);
  faces.push([base,plane3(1,1,plate),1-.495*fold,-.91+2.72*phase,.417,1-.207*lift]);
  faces.push(roundedEdge(.987,.987,.218,-.003,-.131,plate,
      (light,edge)=>charcoal?[.11+.133*light+edge,.11+.133*light+edge,.124+.155*light+edge]:
        [.355+.476*light+edge,.318+.466*light+edge,.421+.463*light+edge],1.55));
  faces.push([cast,plane3(1,1,(a,b)=>plate(a+.073*fold,b+.04*fold,.005)),1,-1,0,.468-.23*lift]);
  raisedBadge(faces,body,pose,{depth,bevel:.001+.019*lift,light:-.91+2.42*drift,gloss:1.17});
  solid(faces,x,y);
  badgeTitle(row,show,t,center);
}
function badgeTitle(row,show,t,center){
  if(show>0)group(540,row.sub?1231:1253,.863+.137*bump(show),0,()=>{
    centered(row.title,0,33*(1-cubic(show)),103,WH,700,912,-2.29);
    const after=smooth(norm(t,center,center+.22));
    if(row.sub&&after>0)alpha(after,()=>centered(row.sub,0,79+19*(1-after),58,'#c0c1c6',500,918,-.573));
  },smooth(show));
}
function tileShot(row,id,t,u) {
  const {count,cols,title,unit}=row;
  const rows=Math.ceil(count/cols);
  const w=Math.min(149,849/cols,582/rows), x=540-(cols-1)*w/2,y=1086-(rows-1)*w/2;
  const time=eased(u,.013,.793,smooth);
  const wave=row.fold!==false;
  const queue=wave?tileWave(cols,rows,count,w,time,x,y).items:cellQueue(cols,rows,count,w,time,x,y,.74);
  const clock=norm(motion.time,row.frame/30,shots[id+1]?shots[id+1].frame/30:D.end);
  const value=wave?tileWave(cols,rows,count,w,eased(clock,.013,.793,smooth),x,y).parked:
                 cellQueue(cols,rows,count,w,eased(clock,.013,.793,smooth),x,y,.74)
                       .filter(e=>e.phase>=.255).length;
  const name=value===1 && row.one?row.one:unit;
  centered(title,540,628,48,'#cacaca',400,957);
  centered(String(value)+(name?' '+name:''),540,722,95,WH,700,959);
  cut(-20,744,1120,680,0,()=>{for(const z of queue)flipCell(z.x,z.y,z.w,z.angle??z.a,RED,w>36?String(z.j+1):'',z.glint,z.tilt,z.op)});
}
// Lift the exact pixels from a screenshot or movie. Work in source
// coordinates until the insert separates, so a crop cannot break the seam.
function cropMovement(row,id,u){
  // A marked detail may come forward on a spoken word and return to
  // exactly the same pixels on a still or on a running screen recording.
  const cue=landingCue(row,id);
  if(cue===null&&!row.rejoin){
    const fly=norm(u,.243,.642);
    return {pick:norm(u,.127,.324),settle:smooth(fly),sway:Math.sin(fly*PI),
      dolly:smooth(norm(u,.269,.971)),dim:smooth(norm(u,.237,.559)),home:0};
  }
  const duration=((shots[id+1]?.frame??Math.round(30*D.end))-row.frame)/30;
  const land=cue??.491;
  const start=land-Math.min(.481/duration,land*.843);
  const pre=Math.max(0,start-Math.min(.087,.167/duration));
  const reach=norm(u,start,land);
  const drop=row.rejoin?norm(u,.974-Math.min(.448/duration,.239),.974):0;
  const home=smooth(drop),away=1-home;
  const pick=norm(u,pre,start+.22*(land-start));
  const settle=smooth(reach)*away;
  const sway=Math.sin(PI*reach)-.513*Math.sin(PI*drop);
  const dim=smooth(norm(reach,0,.863))*smooth(norm(away,.059,1));
  const dolly=smooth(norm(u,start,1))*.258+.742*settle;
  return {pick,settle,sway,dolly,dim,home};
}
function extractShot(row,id,t,u){
  const src=sourceFor(row,t),[x,y,w,h]=row.crop||[0,0,src.width,src.height];
  const [l,top,pw,ph]=row.mark;
  if (x<0||y<0||x+w>src.width||y+h>src.height||l<x||top<y||l+pw>x+w||top+ph>y+h)
    throw Error("The source rectangle is outside the visible crop at "+row.frame);
  const ratio=Math.min(951/w,813/h);
  const W=Math.max(1,Math.round(w*ratio)),H=Math.max(1,Math.round(h*ratio));
  const sx=(l-x+pw/2)*W/w-W/2,sy=(top-y+ph/2)*H/h-H/2;
  const dir=sx<0?-1:1;
  const {pick,settle,sway,dolly,dim,home}=cropMovement(row,id,u);
  const tilt=8*dir-12*dir*smooth(u);
  const back=rig(-47*dir*dolly,32*dolly,-342*dolly,1+.08*dolly,3.1-6*dolly,tilt,-1.16+2.12*u);
  const panel=buffer(W,H,()=>{
    const radius=Math.min(W/2,H/2,17);
    cut(0,0,W,H,radius,()=>{
      box(0,0,W,H,radius,'#17171a');
      c.drawImage(src,x,y,w,h,0,0,W,H);
      if(dim)alpha(.59*dim,()=>box(0,0,W,H,0,'#0b0b0e'));
    });
    box(1,1,W-2,H-2,radius,null,'#96969c6b',2);
  },'source-'+id);
  const plate=plane3(W,H,back);
  if(dim){
    const b=buffer(1080,1920,()=>solid([[panel,plate,1,-.8+2.3*u,.24]]),'blurred-bg-'+id);
    put(b,540,960,1,0,1,5.1*dim);
  }else solid([[panel,plate,1,-.8+2.3*u,.24]]);
  if(!pick||home>=1)return;
  // Keep one sample of perspective through the contact moment.
  const scale=Math.min(914/pw,616/ph)*(row.zoom||1);
  const tw=pw*scale,th=ph*scale;
  const dw=Math.max(2,Math.round(1.25*tw)),dh=Math.max(2,Math.round(1.25*th));
  const matte=Math.min(15,dw*.08,dh*.12)*settle;
  const face=buffer(dw,dh,()=>{
    cut(0,0,dw,dh,matte,()=>{
      box(0,0,dw,dh,0,'#16161a');
      c.drawImage(src,l,top,pw,ph,0,0,dw,dh);
      if(pick<1)alpha(.34*(1-settle),()=>box(0,0,dw*cubic(pick),dh,0,'#3c94ff'));
    });
    if(dh>5&&dw>5)box(1.25,1.25,dw-2.5,dh-2.5,matte,null,fade(0,0,dw,dh,'#d9eaff','#8898ad','#626979'),2.5);
  },'insert-'+id);
  const z=233*settle+123*sway;
  const pose=rig(-18*dir*Math.sin(PI*dolly),-68*sway+10*Math.sin(u*6.13),z,
            (1-z/eye)*(.973+.028*dolly),-11*sway+1.7*dolly,dir*(17*sway+2.7-5.5*dolly),-4.8*dir*sway-1.6+2.6*dolly);
  const fn=(a,b,z=0)=>rmix(back(sx+a*W/w/scale,sy+b*H/h/scale,1+z),pose(a,b,z),settle);
  const v=plane3(tw,th,fn);
  const [bx,by]=project3(fn(0,0,0));
  if(settle>0)group(540+bx+8*dir,960+by+18+32*sway,1,0,()=>{
    shadow(()=>box(-tw*.46,-th*.46,.92*tw,.92*th,matte,'#0007'),36+43*sway,18,'#000e');
  },settle);
  const faces=[];
  if(settle>.016)faces.push(roundedEdge(tw,th,matte*.8,-.3,-10.5*settle-.6,fn,null,1.04));
  faces.push([face,v,1,-1.13+2.84*norm(u,.331,.968),.69*settle,cubic(pick)*(1-smooth(norm(home,.907,1)))]);
  solid(faces);
}

function comparisonShot(row,id,t,u){
  const {count,cols,before,after}=row;
  const rows=Math.ceil(count/cols);
  const hold=norm(u,.281,.495),separate=smooth(hold);
  const clock=norm(motion.time,row.frame/30,shots[id+1]?shots[id+1].frame/30:D.end);
  const phase=smooth(norm(clock,.488,.899));
  const n=Math.round(lerp(before,after,phase));
  const initial=norm(u,.026,.285);
  const step=Math.min(102,404/cols,525/rows)*(1.1-.1*separate);
  const offset=step*(rows-1)/2,base=1083;
  const title=motion.full?606:589;
  grid(t,.82*cubic(initial));
  centered(row.title,540,title,63,WH,700,933);
  for(let side=0;side<2;side++){
    if(side===1&&hold<.411)continue;
    const cx=540+(side===0?-239:239)*separate;
    const slide=side===0?cubic(initial):smooth(norm(hold,.617,.983));
    const label=(side===1?row.right:row.left)||(side?'After':'Before');
    const value=side?n:before;
    const countLabel=value+(row.unit?' '+row.unit:'');
    group(cx,title+64+12*(1-slide),.79+.21*slide,0,()=>{
      centered(label,0,0,40,'#bdbec4',400,421);
      centered(countLabel,0,84,75,WH,700,424);
    },slide);
    for(let j=0;j<count;j++){
      const delay=(j%cols/cols*.37+Math.floor(j/cols)/rows*.63);
      const q=side?norm(hold,.426+.279*delay,.715+.281*delay):norm(initial,.55*delay,.431+.557*delay);
      if(q===0)continue;
      const x=cx+step*(j%cols-(cols-1)/2);
      const y=base-offset+step*Math.floor(j/cols);
      const dx=(side?-46:315)*(1-cubic(q));
      const dy=side?0:95*(1-cubic(q));
      const changed=side&&j>=Math.min(before,after)&&j<Math.max(before,after);
      const order=after>before?j-before:before-j-1;
      const turn=changed?sat(.5+phase*Math.abs(after-before)-(order+.5)):0;
      const angle=103*(1-smooth(q))+180*smooth(turn);
      const gloss=Math.max(0,1-Math.abs(u-(side?.74:.128)-.188*delay)*16);
      flipCell(x+dx,y+dy,step*.924,angle,j<value?RED:'white',step>35?String(j+1):'',
               .6*gloss,8*Math.sin(PI*q),cubic(q));
    }
  }
}

// Start from the source row, trace the selected file through the air,
// then use the receiving terminal's own transform for the last frame.
// A copied label passes the open right side of the receiving prompt.
// Both ends use its live local coordinates, including the receiver's recoil.
function carryLabel(source,dest,progress,width){
  const center=-316+width*.5;
  const a=source(center,64,3),b=dest(center,64,3);
  const u=progress,up=smooth(norm(u,0.122,.544)),seat=smooth(norm(u,.699,.995));
  const reach=up*(1-seat),drop=0.335*smooth(norm(u,0,0.385))+0.665*smooth(norm(u,.351,.772));
  const arc=Math.sin(PI*u),twist=Math.sin(TAU*u);
  const offset=180*arc*arc,k=1-offset/eye;
  const carry=rig(lerp(lerp(a[0],b[0],drop),305*k,reach),lerp(a[1],b[1],drop)*k,offset,
    .967+.042*arc,-13*arc+9*twist,31*arc-16*twist,-4.87*twist+.92*arc);
  return (x,y,z=0)=>rmix(rmix(source(x+center,y+64,3+z),carry(x,y,z),smooth(norm(u,0,.25))),
                             dest(x+center,y+64,3+z),smooth(norm(u,.812,1)));
}
function handoffShot(row,id,t,u){
  const count=row.receivers.length,wide=count===1;
  const clear=!!(wide&&row.context&&!row.pieces&&!row.hinge);
  // Match two short month/day labels within a month. Do not guess a year
  // or change other kinds of context, which stay in the ordinary slot.
  const stamp=/^([A-Za-z]{3}) ([1-9]|[12][0-9]|3[01])$/;
  const from=stamp.exec(shots[id-1]?.sub||''),to=stamp.exec(row.context||'');
  const days=clear&&from&&to&&from[1]===to[1]?+from[2]-Number(to[2]):0;
  const rewind=days>0&&days<=24;
  const reverse=rewind?norm(u,.068,.139):1;
  const jog=rewind?Math.sin(reverse*PI):0;
  const [iw,ih]=[800,299],fileWidth=clear?306:456,fileHeight=81;
  const enter=smooth(norm(u,.008,row.context?.099:.166)),lift=smooth(norm(u,row.context?.198:.148,row.context?.36:.319));
  const liftIn=Math.sin(PI*lift);
  const done=rewind?norm(u,.811,.917):norm(u,.735,.912);
  const topY=938-220*lift+67*(1-enter)-14*liftIn;
  const accent=clear?Math.sin(PI*norm(u,.053,.349)):0;
  const scale=1.117-.195*lift+.062*accent+.028*jog;
  const source=rig(0,topY-960,0,scale,-16*(1-enter)+3.7*liftIn-8*accent+4.2*jog,8*(1-enter)-2.6*liftIn+10*accent-16*jog,1.41*(1-lift)-.49-2*accent);
  const panel=buffer(iw,ih,()=>{
    if(clear){
      // Give the jump back in time its own bright calendar sheet.
      // The chosen file leaves a recess in the paper, then stays on
      // the receiving prompt. Keep its center attached to the live pose.
      box(1,1,798,297,22,fade(0,0,0,296,'#fdfdfd','#f8f7f5','#dededf'),'#b7b5b4',2.5);
      cut(1,1,798,297,22,()=>{
        box(0,0,800,41,0,fade(0,0,0,41,'#fe4a3a','#bc251e'));
        segment(4,43,796,43,'#c4babc',2.2);
        for(let j=0;j<8;j++){
          const x=64+j*96;
          dot(x,21,10.5,'#681407');
          box(x-4,-3,8,26,4,fade(x-4,0,x+4,0,'#919098','#f0f0f1','#9998a1'));
        }
        const tip=rewind?Math.sin(PI*reverse):0;
        // Fold the recess shut behind the lifted tag. The date slides into
        // the freed space while the tag lands on the receiving prompt.
        const shut=rewind?smooth(norm(u,.411,.554)):0;
        setType(row.title,35,136,91,730,'#19181a',700,'left',-1.67);
        segment(28,159,772,159,'#c6c7c8',2);
        group(39+169*shut,214,1+.1*shut,0,()=>{
          for(let k=0;k<2;k++){
            const x=18+17*k-(rewind?16:9)*Math.sin(PI*norm(u,.042+.031*k,.264+.029*k));
            shape('M'+x+' -15 l-19 15 19 15 z','#ba2d27');
          }
        });
        const select=smooth(norm(u,.141,.283)),away=smooth(norm(u,.398,.444));
        if(shut<1)alpha(1-smooth(norm(shut,0,.864)),()=>box(84+169*shut,173,fileWidth*(1-shut),fileHeight,6,'#dadadd'));
        if(away<1){
          alpha(1-away,()=>{
            if(select>0)box(84,173,fileWidth*select,fileHeight,5,'#204b7a');
            const appear=smooth(norm(reverse,.525,.956));
            if(appear>0)alpha(appear,()=>mono(row.file,107,234-32*(1-appear),53,select>.34?WH:'#252529',700,fileWidth-43));
            if(appear<1){
              cut(85,175,304,76,4,()=>{
                for(let j=0;j<4;j++)box(92+77*j-69*smooth(reverse),206,57,15,3,'#aaaaae');
              });
            }
          });
        }
        if(!rewind)setType(row.context,771,233,58,215,'#a51e18',700,'right');
        else{
          // Reverse the calendar while the card moves toward the viewer.
          const frame=smooth(reverse)*days,shown=Math.floor(frame);
          const residual=frame-shown;
          const meter=1-smooth(norm(reverse,.581,.922));
          if(meter>0)alpha(meter,()=>group(445+17*(1-tip),211,1,0,()=>{
            for(let j=0;j<2;j++){
              const a=j*22;
              shape('M'+a+' -18 l-21 18 21 18 z','#cf3223');
            }
          }));
          group(642-218*shut,214,1+.136*shut,0,()=>{
          c.translate(-642,-214);
          setType(to[1],521,235,64,123,'#a51e18',700,'left');
          cut(644,165,146,107,0,()=>{
            const paintDay=(index,y)=>setType(String(Number(from[2])-index),762,y,77,115,'#a51e18',700,'right');
            paintDay(shown,239+105*residual);
            if(shown<days&&residual>0)paintDay(shown+1,134+105*residual);
          });
          });
        }
      });
      return;
    }
    mac(iw,ih,'project',{bar:49,bg:'#17181b',r:19});
    if(row.context){
      const pulse=smooth(norm(u,.037,.211));
      setType(row.title,38,136,91,725,WH,700,'left',-1.39);
      if(pulse)segment(38,151,38+Math.min(701,measure(row.title,91,700,SANS,-1.39))*pulse,151,'#4f94ff',6);
    }
    else mono(row.title,39,127,63,WH,600,723);
    box(4,166,792,95,1,'#292a2f');
    mono('›',28,234,55,'#c8cad1',500);
    const select=smooth(norm(u,.279,.397));
    if(select)box(84,173,fileWidth*select,fileHeight,4,'#204b7a');
    mono(row.file,107,234,53,WH,700,fileWidth-43);
    if(row.context)setType(row.context,771,233,58,215,'#d3d6db',600,'right');
  },'transfer-source');
  const shade=fixed('handoff-shade',iw+129,ih+129,()=>state(()=>{
    c.filter='blur(18px)';box(64,64,iw,ih,19,'#000b');
  }));
  const panes=[],sheets=[];
  // Bind the pointer to the same local point throughout the transfer.
  // A date change signals a different example. Avoid selecting the prior row.
  let grip=rewind?source(-39,86,3):null;
  for(let i=0;i<count;i++){
    const dir=wide?0:2*i-1;
    const arrive=rewind?norm(u,.278,.411):norm(u,.158+.052*i,.337+.043*i),e=smooth(arrive);
    if(arrive<=0)continue;
    const travel=wide?norm(u,clear?.397:.439,.729):norm(u,.406+i*.203,.621+i*.207);
    const pace=smooth(travel),arc=Math.sin(PI*travel),trip=Math.sin(PI*arrive);
    const tap=ringDown(u-(wide?.723:.616+i*.207),16,32);
    const k=wide?.998:.611;
    const x=dir*(268*e+15*trip-4*tap);
    const y=topY+(wide?439:443)*e+68*trip+12*tap+(wide?0:dir*17*done)+(rewind?253*(1-e):0);
    const dest=rig(x,y-960,41*(1-e)+23*tap,.16*(1-e)+k*e+.033*trip,6*trip-3*tap,dir*(-6*trip+1.6*tap),
                   dir*(2.2*trip+.4)-.41*tap);
    const progress=norm(u,wide?.727:.63+.204*i,wide?.821:.721+.211*i);
    const screen=buffer(iw,ih,()=>{
      mac(iw,ih,'review',{bar:49,bg:'#17181b',r:19});
      mono(row.receivers[i],39,127,63,WH,600,clear?468:726);
      box(4,166,792,95,1,'#292a2f');
      mono('›',28,234,55,'#c8cad1',500);
      if(travel<.999)state(()=>{
        c.setLineDash([15,9]);c.lineDashOffset=-60*t;
        box(84,173,fileWidth,fileHeight,4,null,'#868995',2.16);
      });
      if(progress>0)check(726,212,30,cubic(progress),'#69e49c',10);
      else if(travel>0&&(!clear||travel>.847))spinMark(726,212,24,t);
    },'transfer-window-'+i);
    panes.push([shade,plane3(iw+129,ih+129,(a,b)=>dest(a+12,b+18+21*trip,-26)),1,-2,0,e],
               [screen,plane3(iw,ih,dest),.82+.18*e,-.61+2.43*arrive,.226,cubic(arrive)]);
    if(!travel)continue;
    const begin=source(-88,64,3),end=dest(-88,64,3);
    const side=wide?1:dir;
    const [px,py]=pathPoint(begin,end,[begin[0]+side*(wide?211:68),begin[1]+19],[end[0]+side*(wide?121:2),end[1]-84],pace);
    const mid=rig(px,py,159*arc,lerp(scale,k,pace)+.147*arc,-18*arc,29*side*arc,-6*side*Math.sin(TAU*travel));
    const fly=clear?carryLabel(source,dest,travel,fileWidth):(a,b,d=0)=>rmix(rmix(source(a-88,b+64,d+3),mid(a,b,d),smooth(norm(travel,0,.201))),
                                dest(a-88,b+64,d+3),smooth(norm(travel,.727,1)));
    if(rewind)grip=fly(124,22,0);
    const tile=buffer(fileWidth,fileHeight,()=>{
      alpha(1-smooth(norm(travel,.684,.921)),()=>box(0,0,fileWidth,fileHeight,4,'#204b7a'));
      mono(row.file,23,61,53,WH,700,fileWidth-43);
    },'transfer-slip-'+i);
    if((row.pieces||row.hinge)&&travel<1){
      const [nx,ny]=row.pieces||[4,3];
      // Use one copy of the same texture. Each tile has a unique start and
      // destination, following both moving slots even as they sway.
      const split=paperTransfer(id+'-'+i,tile,
           (a,b,z=0)=>source(a-88,b+64,z+3), (a,b,z=0)=>dest(a-88,b+64,z+3),travel,
           {nx,ny,seed:47+13*id+51*i,lift:row.hinge?86:133,drift:row.hinge?(wide?127:28):(wide?141:53),axis:side,hinge:!!row.hinge});
      sheets.push(...split.faces);
      continue;
    }
    const sh=fixed('handoff-slip-shadow-'+fileWidth,fileWidth+78,150,()=>state(()=>{
      c.filter='blur(10px)';box(38,35,fileWidth,81,7,'#000c');
    }));
    sheets.push([sh,plane3(fileWidth+78,150,(a,b)=>fly(a+9*arc,b+32*arc,-11-41*arc)),1,-2,0,arc],
                [tile,plane3(fileWidth,fileHeight,fly),1,-.47+2.37*travel,.276*arc,1]);
  }
  solid([[shade,plane3(iw+129,ih+129,(a,b)=>source(a+18,b+31,-39)),1,-2,0,cubic(enter)],
         [panel,plane3(iw,ih,source),1,-.7+2.4*lift,.234,cubic(enter)]]);
  if(panes.length)solid(panes);
  if(sheets.length)solid(sheets);
  if(grip&&u>.151&&u<.904){
    const [x,y]=project3(grip);
    const aim=smooth(norm(u,.092,.152)),drop=smooth(norm(u,.814,.918));
    const tap=u<.45?norm(u,.152,.245):norm(u,.729,.803);
    const alphaIn=smooth(norm(u,.089,.131))*(1-smooth(norm(u,.842,.904)));
    alpha(alphaIn,()=>cursor(540+x+172*(1-aim)+197*drop,960+y+116*(1-aim)+54*drop,
       1.066-.137*Math.sin(PI*tap),tap,-2+4*aim,3.8));
  }
  if(row.result&&done>0)group(540,1395-24*cubic(done),1,0,()=>{
    centered(row.result,0,13,62,'#f1f4f7',600,901);
  },cubic(done));
}

// One measured unit per chip. The curve and the displayed value use the
// same count. Sample the digits at frame center to avoid a blurred number.
function swarmShot(row,id,t,u){
  const {count,cols,title,unit}=row,rows=Math.ceil(count/cols);
  const a=row.frame/30,b=shots[id+1]?shots[id+1].frame/30:D.end,d=b-a;
  const turn=smooth(norm(u,.731,.913));
  const n=countVolume(t,a+.113*d,a+.697*d,a+.742*d,a+.937*d,
             {cols,rows,count,seed:877+id,label:row.chip||'1',firstLabel:row.firstChip,pair:row.pair===true,
              gate:row.pair?[540,960,a]:null});
  const enter=cubic(norm(u,0,.13));
  group(540,660-70*(1-enter)+155*turn,.978,0,()=>{
    shadow(()=>box(-455,-81,910,162,18,'#17181c','#33343c',2),18,16,'#000c');
    centered(title,0,23,68,WH,700,823);
  },enter);
  group(540,1267-175*turn+65*(1-enter),1,0,()=>{
    shadow(()=>box(-420,-97,840,202,18,'#151619','#404144',2),18,16,'#000a');
    const suffix=n===1&&row.one?row.one:unit;
    centered(n.toLocaleString('en-US')+(suffix?' '+suffix:''),0,row.result?7:31,91,WH,700,755,-1.8);
    if(row.result&&turn)alpha(turn,()=>centered(row.result,0,72,47,'#bec4d1',500,755));
  },enter);
}

// Pin a verified text excerpt or capture to a named item using the same
// corners as streamTo(). The target, source and header share one camera.
// Interpolate the hue chosen for the source into the gold of a pinned result.
function pinPalette(accent){
  const shades=[[.38,.031],[.729,.013],[1,0],[1,.252]];
  const rgb=[1,3,5].map(i=>parseInt(accent.slice(i,i+2),16));
  return shades.map(([gain,white])=>'#'+rgb.map(c=>Math.round(lerp(c*gain,255,white)).toString(16).padStart(2,'0')).join(''));
}
function pinShot(row,id,t,u){
  const a=row.frame/30,end=shots[id+1]?shots[id+1].frame/30:D.end;
  const enter=cubic(norm(u,0,.147)),lift=smooth(norm(u,.082,.276));
  const read=norm(u,.276,.683),p=smooth(read);
  const settle=ringDown(u-.685,4.7,13);
  const upper=767-58*(1-lift)+5*settle;
  const y=upper-139;
  const title=buffer(934,139,()=>{
    box(1,1,932,137,21,fade(7,0,3,138,'#252933','#171b22'),'#9ca5b0',3);
    text(row.title,37,88,65,WH,700,'left',SANS,-1.5,724);
    star(853,70,42,'#20252b','#7f8a99');
  },'pin-heading-'+id);
  const back=u=>state(()=>{
    if(!row.media){
      mac(912,477,row.title,{bar:48});
      const lines=fitLines(row.body,809,55,400,SANS);
      if(lines.length>5)throw Error('Use a shorter pin excerpt at '+row.frame);
      for(let i=0;i<lines.length;i++)text(lines[i],47,143+i*68,55,'#e2e5e9',400,'left',SANS,-.67,810);
      return;
    }
    const src=sourceFor(row,a+(end-a)*u);
    const [x,y,w,h]=row.crop||[0,0,src.width,src.height];
    if(x+w>src.width||y+h>src.height)throw Error('Pin source bounds at '+row.frame);
    const k=Math.min(908/w,473/h);
    box(0,0,912,477,20,'#131419','#454852',2);
    cut(1,1,910,475,20,()=>c.drawImage(src,x,y,w,h,456-.5*w*k,238-.5*h*k,w*k,h*k));
  });
  const art=phase=>{
    group(540,1120,1,0,()=>{
      c.translate(-456,-239);back(phase);
    });
  };
  if(read>0){
    group(540,1163,1,0,()=>{
      const mark=smooth(norm(read,.373,.964));
      if(!mark)return;
      shadow(()=>box(-433,-132,866,264,21,'#17191c','#393b42',2.7),33,17,'#000c');
      centered(row.result,0,24,72,WH,700,776,-1.7);
    },smooth(norm(read,.426,.992)));
  }
  if(u<.276)art(u);
  put(title,540,upper+106*(1-enter),1,0,enter);
  const fold=norm(u,.118,.379);
  if(fold>0&&row.sub){
    const cap=fixed('pin-hinge-'+id,908,111,()=>{
      centered(row.sub,454,79,64,'#dce0e5',500,867,-1.7);
    });
    plane(cap,540,y-22,.991,-90*(1-smooth(fold)),0,0,smooth(fold));
  }
  if(u>=.276&&read<1)streamTo('pin-'+id,u,.276,.683,()=>art(.276),
     {origin:[84,881,912,477],goal:[926,767],starRadius:42,n:76244,
      launchInk:row.accent?pinPalette(row.accent):['#531313','#a62824','#ec3c34','#fb6451'],
      ...(row.accent?{cornerWind:true,pigmentEdge:.031,
              seeds:[[.939,.321,-.037],[.657,.52,.044],[.204,.317,.169]]}:{})});
  if(read>.481){
    const w=smooth(norm(read,.481,.872));
    group(926,upper,1+.092*settle,-18*(1-w),()=>{
      cut(51-w*104,-52,w*104,104,0,()=>star(0,0,42,'#ffcd4a','#ffeca2'));
    },w);
  }
}

// A document seats behind the lip of a moving folder. A lock is opt-in
// so a successful copy never implies encryption by itself.
function saveShot(row,id,t,u){
  const a=row.frame/30,stop=shots[id+1]?shots[id+1].frame/30:D.end;
  const laptop=norm(u,.18,.529),pickup=smooth(norm(u,.315,.578));
  const fall=norm(u,.358,.698),seat=smooth(fall);
  const pop=ringDown((u-.696)*(stop-a),4.96,12.92);
  const click=!!row.lock,lock=click?norm(u,.552,.789):0;
  const seal=smooth(norm(u,.704,.846));
  const ink=click?seal:seat;
  const after=smooth(norm(u,.516,.984));
  const label=row.file,ext=label.includes('.')?'.'+label.split('.').at(-1):'';
  const info=fixed('save-paper-'+id,413,521,()=>{
    shape('M31 3 H292 L410 120 V486 Q410 518 378 518 H31 Q3 518 3 490 V31 Q3 3 31 3Z',
       fade(0,0,395,496,'#fff','#eceef3','#d3d6e1'),'#dedee5',4);
    shape('M292 3 V94 Q292 120 320 120 H410 Z','#b9bbca');
    for(let i=0;i<4;i++)box(39,57+i*32,[191,218,169,237][i],11,4,'#acadbd');
    box(29,233,355,123,15,'#18181c');
    mono(ext||label,206,320,ext?86:63,WH,700,323,'center');
    const sz=Math.min(48,48*357/measure(label,48,700));
    centered(label,206,444,sz,'#101014',700,361);
  });
  const bg=buffer(936,540,()=>{
    box(0,0,936,540,0,fade(0,114,916,517,'#081626','#273b65','#171a37'));
    for(let j=0;j<19;j++){
      oval(466+56*Math.sin(7*u-j*.27),438-j*21,583-j*8,119+13*j,null,
        j%3?'#7cacf730':'#bfbefe26',j%3?3:6,-32+12*after);
    }
    const name=row.result||label;
    if(ink>0)alpha(ink,()=>centered(name,468,86+31*(1-ink),56,WH,700,845,-1));
  },'save-desktop-'+id);
  room(540,1258,.83*cubic(laptop));
  const title=norm(u,0,.127),tuck=smooth(norm(u,.148,.303));
  if(tuck<1)group(540,720+27*(1-cubic(title)),.89+.11*bump(title),-.63,()=>{
    centered(row.title,0,0,67,WH,700,888,-1.3);
  },cubic(title)*(1-tuck));
  const enter=smooth(norm(u,0,.218)),s=.631+.341*enter-.406*seat;
  const x=540+726*(1-enter)-133*Math.sin(PI*fall);
  const y=1072-211*smooth(norm(u,.207,.463))+194*seat;
  const angle=12-21*enter+13*seat;
  const transform=rig(x-540,y-960,0,s,8*enter-11*seat,-23+29*seat,angle);
  let machine;
  if(laptop>0){
    const rate=cubic(laptop);
    machine=machineRig(bg,540,1218+337*(1-rate)+13*pop,.877+.079*after,8+101*bump(laptop)-7*pop,
       -26+33*rate-18*after,-22+4.21*after,-1.71+2.41*after,'save-'+id,-1+2.91*laptop,rate,null,row.finish||'graphite');
  }
  if(machine&&pickup>.001){
    const at=(u,v)=>rmix(rmix(machine.face[0],machine.face[1],u),rmix(machine.face[2],machine.face[3],u),v);
    const [cx,cy]=at(.502-(click?.066*seat:0),.658);
    const nx=cx-21*pop,ny=cy+143*(1-pickup)+4*pop;
    const scale=(.783+.031*after+.07*pop)*pickup;
    const sheets=[];
    if(fall>=.243){
      sheets.push({src:info,tx:2,ty:-15,z:2,w:199,h:251,roll:4.1,
         incoming:plane3(413,521,transform),seat:smooth(norm(fall,.255,.945))});
    }
    floorShade(nx+18,ny+129*scale,243*pickup,32,.82*pickup);
    paperFolder(nx,ny,scale,{open:.96-.91*smooth(norm(u,.609,.764))+.35*pop,
      rx:-11+6.81*pop,ry:-8+18*after,rz:-4.53+3.17*seat+6.92*pop,
      papers:sheets,lit:click?0:smooth(norm(u,.711,.861)),sweep:-1+2.98*norm(u,.511,.863)});
    if(lock>0){
      const k=smooth(lock),arc=Math.sin(PI*lock);
      const [lx,ly]=pathPoint([1254,1316],[nx+132,ny+37],[913,713],[986,1161],k);
      const l=.824+.314*arc-.113*seal;
      floorShade(lx+17,ly+121*l,135*l,31,.76*k);
      padlock(lx,ly,l,seal,66-71*k-36*arc,-28-52*arc+14*k,-21+23*k-13*arc);
    }
  }
  if(fall<.243){
    const shadow=fixed('save-shadow',507,615,()=>state(()=>{
      c.filter='blur(15px)';box(53,53,401,508,17,'#000a');
    }));
    solid([[shadow,plane3(507,615,(u,v)=>transform(u+17,v+24,-53)),1,-2,0,.777*(1-smooth(norm(fall,0,.243)))],
           [info,plane3(413,521,transform),1,-1+2.78*norm(u,0,.433),.64]]);
  }
}
// A cursor drags the evidence away and exposes the result behind it.
function revealShot(row,id,t,u){
  const src=sourceFor(row,t);
  const [x,y,w,h]=row.crop||[0,0,src.width,src.height];
  if(x+w>src.width||y+h>src.height)throw Error('Reveal source bounds at '+row.frame);
  const lean=-1.12+1.36*smooth(u),distance=norm(u,.316,.611);
  const pull=smooth(distance),wave=Math.sin(PI*distance);
  const lines=fitLines(row.body,790,55,500,MONO);
  if(lines.length>6)throw Error('Use at most six lines of results in the reveal at '+row.frame);
  const back=buffer(904,712,()=>{
    mac(904,712,row.title,{bar:62});
    for(let [i,s] of lines.entries()){
      const q=smooth(norm(u,.328+i*.019,.466+i*.022));
      if(!q)continue;
      const yy=161+i*74;
      const focus=row.focus===i;
      if(focus)marker(38,yy-53,Math.min(829,measure(s,55,600,MONO)+19),68,eased(u,.535,.721),'#184583');
      alpha(q,()=>mono(s,51,yy+13*(1-q),55,focus?WH:'#dcdce0',focus?600:500,791));
    }
    const confirm=eased(u,.579,.736);
    if(confirm&&row.result){
      segment(39,586,865,586,'#34343a',2);
      check(82,646,27,confirm,'#78e2a8',9);
      alpha(confirm,()=>text(row.result,146,665,57,WH,700,'left',SANS,-.83,699));
    }
  },'hidden-'+id);
  const pose=rig(0,0,0,.979+.059*smooth(u),-1.51,4.69-8.13*smooth(u),lean);
  solid([[back,plane3(904,712,pose),1,-.31+1.953*norm(u,.531,.967),.23]]);
  if(distance>=1)return;
  const W=972,H=802;
  const top=buffer(W,H,()=>{
    mac(W,H,row.sub||'',{bar:61,light:true});
    const k=Math.min((W-12)/w,(H-73)/h);
    cut(5,63,W-10,H-68,16,()=>{
      c.drawImage(src,x,y,w,h,(W-w*k)/2,(H+60-h*k)/2,w*k,h*k);
    });
  },'reveal-'+id);
  const f=rig(1216*pull-6*wave,-1+61*wave-84*pull,32+109*wave,.984,
        1.91*wave,-11.42*wave,lean+7.1*wave);
  const shadow=fixed('reveal-shadow',1094,934,()=>state(()=>{
    c.filter='blur(22px)';box(62,68,W,H,27,'#000b');
  }));
  solid([[shadow,plane3(1094,934,(a,b)=>f(a+15,b+20+37*wave,-28)),1],
         [top,plane3(W,H,f),1,-.86+2.36*pull,.32],
         roundedEdge(W-5,H-5,20,-.36,-14.2,f,null,2.31)]);
  const [a,b]=project3(f(211,-365,3));
  const p=smooth(norm(u,.024,.253)),q=norm(u,.276,.382);
  const pt=pathPoint([1189,1154],[540+a,960+b],[903,1023],[701,703],p);
  cursor(...pt,1.18-.221*Math.sin(PI*q),q,-5+17*wave);
}
// A focus cue changes the motion of the folded sleeve, never the speed of
// a video in one of its inserts. Match the velocity on both sides of the cue.
function guideClock(row,t,start,end){
  if(!row.focusCenter&&!Number.isInteger(row.landFrame))return t;
  // Labeled proof faces have an earlier bank. Bring all three around
  // together on a workflow cue, or finish the center pull on an offer.
  const target=row.focusCenter?.804:row.labels?row.description?.594:.671:.692;
  const at=Number.isInteger(row.landFrame)?row.landFrame/30:lerp(start,end,row.focusCenter?.777:target);
  const u=norm(t,start,end),land=norm(at,start,end);
  const before=target/land,after=(1-target)/(1-land);
  const k=Math.min(before,after),duration=end-start;
  const blend=(p,x,y,a,b)=>{
    const v=1-p;
    return lerp(x,y,smooth(p))+p*v*(a*v-b*p);
  };
  const q=t<at?blend(u/land,0,target,land*before,land*k):
      blend((u-land)/(1-land),target,1,(1-land)*k,(1-land)*after);
  return start+duration*q;
}
function guidePlayback(row,index,t,end){
  const start=row.frame/30,phase=index===2?.617:.536;
  if(!row.focusCenter&&!Number.isInteger(row.landFrame))return Math.max(0,t-lerp(start,end,phase));
  let lo=start,hi=end;
  const take=lerp(start,end,phase);
  for(let n=0;n<21;n++){
    const mid=(lo+hi)/2;
    if(guideClock(row,mid,start,end)<take)lo=mid;
    else hi=mid;
  }
  return Math.max(0,t-(lo+hi)/2);
}
function guideArrow(words,stop,cue){
  const last=words[words.length-1];
  const lead=cue??words[Math.max(0,words.length-2)].start;
  // A spoken direction can follow the link. Leave enough time to read it.
  if(/^below\b/i.test(last.text)&&last.start>lead&&stop-last.start>=.36)return last.start;
  return lead;
}
function liveSlip(row,id,index,t,phase){
  if(!row.reveals)return null;
  const key=row.reveals[index];
  const stop=shots[id+1]?shots[id+1].frame/30:D.end;
  const localTime=guidePlayback(row,index,t,stop);
  const source=D.clips[key]?film(key,localTime):pic(key);
  const rise=cubic(norm(phase,index===2?.613:.534,1));
  const scale=Math.min(388/source.width,585/source.height)*(.98+.14*rise);
  return buffer(414,624,()=>{
    box(1,1,412,622,21,fade(0,0,414,623,'#17171d','#060609','#0c0d10'));
    if(row.labels){
      const w=source.width,h=source.height;
      cut(11,95,392,509,14,()=>{
        put(source,207+12*(1-rise),347-14*rise,Math.max(398/w,509/h)*(1+.084*rise));
      });
      setType(row.labels[index],207,69,51,358,WH,700,'center',-1.16);
      segment(12,93,401,93,'#428fee',3);
    }else cut(1,1,412,622,21,()=>put(source,207,318-13*rise,scale));
    box(2,2,410,620,21,null,fade(0,0,414,624,'#99bcfb','#6a7287','#282828'),4);
  },'teaser-'+id+'-'+index);
}

// All samples leave the seam captions and the camera pinned to the center frame.
// Override with a scene's exposure pair. Never sample across a simple cut.
// Reusable multi-source shots. Keep source data in the recipe, including
// all measurements and copy. A media key can point at a plate or a local clip.
function plateSource(key,s){
  return D.clips[key]?film(key,Math.max(0,s)):pic(key);
}
function fitPlate(key,s,x,y,w,h,r=0,mode='cover'){
  const src=plateSource(key,s);
  const z=(mode==='cover'?Math.max:Math.min)(w/src.width,h/src.height);
  cut(x,y,w,h,r,()=>put(src,x+w/2,y+h/2,z));
}
function setType(str,x,y,size,max,col=WH,w=700,align='left',track=-.81,face=SANS){
  const n=Math.max(1,measure(str,size,w,face,track));
  const fs=Math.min(size,size*max/n);
  return text(str,x,y,fs,col,w,align,face,track,max);
}
function nfmt(v){return Math.round(v).toLocaleString('en-US')}
function logoKey(key,size=238,tone=null){
  const theme=tone||({instagram:'#cd257a',youtube:'#ed302b',tiktok:'#141417',x:'#171718',claude:'#de7952'}[key]||'#292d32');
  return fixed('logo-key-'+key+'-'+size+'-'+theme,size,size,()=>{
    const d=size;
    const color=theme==='#cd257a'?fade(.25*d,d,.74*d,0,'#ffb74c','#fb3653','#d82084','#833aca'):
        fade(0,0,d,.87*d,theme,theme,'#141415');
    box(.014*d,.014*d,.972*d,.97*d,.224*d,color,'#ffffff6a',.012*d);
    paintIcon(key,.5*d,.492*d,.664*d,.664*d,WH);
    box(d*.021,d*.021,d*.958,d*.958,d*.212,fade(0,0,.381*d,d,'#ffffff25','#ffffff03','#00000029'));
  });
}
// Texture, extruded side, a moving black contact and optional falloff.
// Local origin is the centre. Rotation order matches rig().
function heldPlate(key,face,x,y,scale,rx=0,ry=0,rz=0,sweep=-2,opacity=1,depth=16,r=21,lift=0,shadowHeight=null){
  if(scale<=.001||opacity<=.001)return;
  const w=face.width,h=face.height;
  const mesh=rig(x-540,y-960,0,scale,rx,ry,rz);
  // One immutable shadow per design. When animating the crop height,
  // stretch its quad instead of retaining one texture for every subframe.
  const sh=shadowHeight??h;
  const shade=fixed('cast-desk-'+key+'-'+w+'-'+sh+'-'+r,w+116,sh+116,()=>{
    state(()=>{
      c.filter='blur(18px)';
      box(58,58,w,sh,r,'#000c');
    });
  });
  const plates=[
    [shade,plane3(w+116,h+116,(a,b)=>mesh(a+5+22*lift,b+13+53*lift,-26-56*lift)),1,-2,0,opacity*(.79-.27*lift)],
    [face,plane3(w,h,mesh),1,sweep,.227,opacity]];
  if(opacity>.992&&depth>0)plates.push(roundedEdge(w-5,h-5,Math.max(3,r-2),-.2,-depth,mesh,null,1.74));
  solid(plates);
}
function totalShot(row,id,t,u){
  const items=row.items,N=items.length,span=868/N;
  const n=items.reduce((a,v)=>a+v[1],0);
  const late=!!row.promise,tease=!!row.covers;
  const start=tease?.231:late?.365:.126,end=tease?.484:late?.702:.627;
  const range=norm(u,start,end),snap=tease?0:ringDown(u-end,9.5,20.7);
  const result=smooth(norm(u,tease?.382:late?.44:.304,tease?.436:late?.622:.646));
  const camera=1+.077*(1-smooth(norm(u,.18,.704)))+.014*snap;
  const numeric=norm(motion.time,row.frame/30,shots[id+1]?shots[id+1].frame/30:D.end);
  // Lanes settle separately. The displayed total is always the exact
  // sum of the visible integer counters, even during the deceleration.
  const values=items.map((r,j)=>{
    const lane=j/(N-1)-.5,delta=tease?.042*lane:0;
    const v=norm(numeric,start+.6*delta,end+delta);
    return Math.round(r[1]*(tease?smooth(v):.457*v+.543*smooth(v)));
  });
  const sum=values.reduce((a,b)=>a+b,0);
  grid(t,.351*result);
  group(540,954,camera,0,()=>{
    const worth=norm(u,tease?.377:late?.366:.224,tease?.422:late?.462:.429);
    if(row.promise&&u<.413){
      const pass=smooth(tease?norm(u,.269,.334):norm(u,.301,.369));
      group(0,-282-107*pass,1+.059*pass,-1.34*pass,()=>{
        setType(row.promise,0,0,102,888,WH,700,'center',-2.31);
      },1-pass);
    }
    const bob=17*Math.sin(PI*range)-5*snap;
    if(worth>0)group(0,-259-25*(1-cubic(worth)),1+.073*(1-smooth(worth)),-2.3*(1-smooth(worth)),()=>{
      const read=nfmt(sum);
      const fs=Math.min(194,900/Math.max(1,measure(nfmt(n),194,700,SANS,-4.41))*194);
      setType(read,0,49+bob,fs,994,WH,700,'center',-4.41);
      if(result>0)group(0,tease?152+bob+7*(1-result):135+47*(1-result),1,0,()=>{
        setType(row.title,0,0,67,879,'#ededee',400,'center',-1.33);
      },result);
    },smooth(norm(worth,.02,.599)));
    if(row.sub&&result>0)group(0,386,1,0,()=>{
      segment(-301,-17,-117,-17,'#555557',2);
      segment(117,-17,301,-17,'#555557',2);
      setType(row.sub,0,0,46,213,'#a6a6a9',500,'center');
    },result);
    if(tease)return previewTotal(row,id,t,u,items,span,values);
    for(let i=0;i<N;i++){
      const key=items[i][0];
      const delay=.127*i/N,go=norm(u,-.091+delay,.386+delay);
      const phase=smooth(go),arc=Math.sin(PI*go);
      const snap=ringDown(u-.386-delay,8,27.81);
      const dx=(i-.5*(N-1))*span;
      const ix=dx*(.282+.718*phase)+.32*dx*arc+49*arc;
      const iy=-148+242*phase+63*snap+339*(1-go)-(late?114:226)*arc;
      const size=.764+.183*arc+.499*(1-phase)-.075*snap;
      const yaw=(i%2?1:-1)*(211*(1-phase)+4.7+9.3*arc)+5.9*snap;
      const pitch=-14+9.11*phase+19.14*arc;
      const roll=(i%2?-1:1)*(21-21*phase+11.2*arc+5.1*snap);
      const value=norm(u,(late?.374:.314)+delay,(late?.477:.461)+delay);
      floorShade(ix,223,133-29*arc,16+8*arc,.84-.31*arc);
      if(value>0)group(dx,293+34*(1-smooth(value)),1,0,()=>{
        setType(nfmt(values[i]),0,0,57,span-23,'#d6d6da',500,'center');
      },smooth(value));
      const tile=logoKey(key);
      const pose=rig(ix,iy,0,size,pitch,yaw,roll);
      const back=(a,b)=>pose(-a,b,-36);
      const face=Math.cos(rad(yaw))>=0;
      solid([[tile,plane3(238,238,face?pose:back),1,-1.55+3.68*go,.34],
        roundedEdge(231,231,49,-1,-35,pose,null,2.413)],0,0);
    }
  });
}

function previewTotal(row,id,t,u,items,positions,values){
  const stills=row.covers,n=stills.length;
  const k=norm(u,.006,.212),f=smooth(k);
  const from=stills.map((key,j)=>({
    key,j,side:j-(n-1)*.5,landing:-1
  }));
  for(let i=0;i<items.length;i++)from[Math.round(i*(n-1)/(items.length-1))].landing=i;
  const faces=[];
  for(const q of from){
    const {j,key,side,landing}=q,chosen=landing>=0;
    const lane=chosen?landing:j%items.length;
    const sign=j%2?1:-1;
    const delay=.024*lane;
    const turn=norm(u,.213+delay,.432+delay),p=smooth(turn);
    const veil=smooth(norm(u,.197+delay,.327+delay));
    if(!chosen&&veil>=1)continue;
    const overshoot=ringDown(u-.432-delay,14.78,34.49);
    const swell=Math.sin(PI*p),press=Math.sin(PI*f);
    const holder=positions*(lane-(items.length-1)*.5);
    const start=side*(617/n+276*f/n);
    const x=lerp(start,holder,p)+37*swell*side+12*overshoot;
    const y=lerp(18+14*side*side-37*press,84,p)+23*swell+19*overshoot;
    const z=lerp(136-118*Math.abs(side),0,p)-(chosen?0:472*veil);
    const a=chosen?p:veil;
    const spin=sign*(184.7*p-6*overshoot)+side*(-14+6*f)*(1-p);
    const pitch=6*(1-p)+11*press*(1-p)-7.89*p-12*overshoot;
    const tilt=side*(14-7*f)*(1-p)+5.7*overshoot+12.11*sign*swell;
    const pose=rig(x,y,z,1,pitch,spin,tilt);
    const camera=rot3([0,0,1],pitch,spin,tilt);
    const front=camera[2]*(eye-z)-camera[0]*x-camera[1]*y>0;
    const size=chosen?1:1-.586*veil;
    const width=(191-17*press-6.437*p)*size;
    const height=lerp(335-28*press,184.563,smooth(norm(p,.353,.697)))*size;
    const d=lerp(11,29,p)*size;
    const radius=lerp(13,36,p);
    const frame=front?pose:((x,y)=>pose(-x,y,-d));
    if(chosen&&turn>0){
      floorShade(x,206,127,19,.644*p);
      const show=smooth(norm(turn,.746,.936));
      if(show>0)group(holder,288+24*(1-show),1,0,()=>{
        setType(nfmt(values[landing]),0,0,57,positions-23,'#d6d6da',500,'center');
      },show);
    }
    const src=front||!chosen?reelCard(key,Math.max(0,t-row.frame/30)+(row.trim||0),id+'-preview-'+j,null,norm(u,0,.393)):logoKey(items[landing][0]);
    const opacity=chosen?1:1-smooth(norm(veil,.277,.912));
    const gleam=norm(u,.522+.039*lane,.665+.039*lane);
    const light=chosen&&turn>=1&&gleam>0?-1.61+3.45*gleam:-1.71+3.6*turn;
    if(opacity>.005)faces.push([src,plane3(width,height,frame),1,light,.194+.121*Math.sin(PI*gleam),opacity]);
    if(opacity>.991)faces.push(roundedEdge(width-4,height-4,radius,-.4,-d+.5,pose,null,2.6));
  }
  if(faces.length)solid(faces,0,0);
}

// A contact sheet built from actual sources. The selected cell is cut out
// only once. Its projected corners become the first pose of the lifted card.
function chartPose(u){
  const roll=smooth(norm(u,.607,.707));
  const tip=smooth(norm(u,.683,.755))*(1-smooth(norm(u,.821,.944)));
  const angle=68*(1-roll)-16.21*tip;
  const rise=ringDown(u-.849,21.5,42);
  const mesh=rig(21*(1-roll)-12*tip,-35+197*roll+5*rise+9*tip,0,1+.01*rise-.076*tip,-angle+rise,-24.161*tip+1.9*rise,-7.87*tip+.68*rise);
  const fill=cubic(norm(u,.724,.793));
  const step=cubic(norm(u,.689,.734));
  return {mesh,roll,tip,fill,step};
}
function scanShot(row,id,t,u){
  const entry=smooth(norm(u,.008,row.matches?.14:.197)),read=row.matches?norm(u,.481,.561):norm(u,.388,.694);
  const raise=smooth(read),arc=Math.sin(PI*read);
  const columns=row.cols||3,rows=Math.ceil(row.items.length/columns);
  const W=1038,H=923;
  const rx=-11*(1-entry)-3.11*raise,ry=13*(1-entry)-4.55*raise,rz=1.12*(1-entry)-1.88*raise;
  const d=Math.min((W-49)/columns,1.795*(H-152)/rows);
  const h=d/1.79,w=d-13;
  const count=row.matches?norm(u,.161,.342):norm(u,.106,.422),line=(H-164)*count+118;
  // Pause on all matching posts before singling out the one with data.
  const pick=row.matches?smooth(norm(u,.365,.435))*(1-smooth(norm(u,.483,.526))):0;
  const pos=i=>[W/2+d*((i%columns)-(columns-1)/2),134+h*(Math.floor(i/columns)+.5)];
  const layer=buffer(W,H,()=>{
    mac(W,H,'',{bar:113,bg:'#131418',lights:false,r:25});
    if(row.icon)paintIcon(row.icon,73,57,77,77,WH);
    setType(row.title,row.icon?136:42,77,59,429,WH,700);
    const groupKey=row.matches;
    if(groupKey&&count>0){
      const n=groupKey.indices.filter(i=>pos(i)[1]<line).length;
      const score=n+' of '+row.items.length;
      const width=measure(score,70,700,SANS,-1.53);
      setType(groupKey.topic,W-65-width,75,53,Math.max(87,508-width),'#c0c6d0',500,'right');
      setType(score,W-30,82,70,328,n===groupKey.indices.length?WH:'#dedee4',700,'right',-1.53);
    }else if(row.sub)setType(row.sub,W-33,77,54,426,'#dedee4',400,'right');
    for(let i=0;i<row.items.length;i++){
      const [x,y]=pos(i);
      const enter=norm(u,.023+.102*i/row.items.length,.126+.102*i/row.items.length);
      if(enter<=0)continue;
      const active=i===row.chosen;
      const sc=.913+.087*bump(enter);
      group(x,y+99*(1-cubic(enter)),sc,0,()=>{
        box(-w/2,-(h-11)/2,w,h-11,16,'#08090c');
        if(!(active&&read>0))fitPlate(row.items[i],0,-w/2,-(h-11)/2,w,h-11,16);
        if(count>0&&line>y){
          if(active||groupKey&&groupKey.indices.includes(i)){
            if(!active||!read){
              if(!active&&pick)alpha(.576*pick,()=>box(-w/2,-(h-11)/2,w,h-11,16,'#07090e'));
              box(-w/2,-(h-11)/2,w,h-11,16,null,active?'#408eff':'#75b9ff',7);
              if(active&&pick)alpha(pick,()=>{
                box(-w/2+1,-(h-11)/2+1,w-2,h-13,15,null,'#d0e5ff',9);
                const at=smooth(norm(u,.381,.466));
                cut(-w/2,-(h-11)/2,w,h-11,16,()=>group(-w*.71+1.49*w*at,0,1,-22,()=>{
                  box(-58,-151,116,302,0,fade(-58,0,58,0,'#fff0','#fff5','#fff0'));
                }));
              });
            }
          }else box(-w/2,-(h-11)/2,w,h-11,16,groupKey?'#030405a6':'#06080a4f');
        }
      },smooth(enter));
    }
    if(count>0&&count<1)group(W/2,line,1,0,()=>{
      box(-W/2,-88,W,94,0,fade(0,-88,0,6,'#3e80e700','#3682ef62'));
      segment(-W/2,0,W/2,0,'#80bfff',4);
    },Math.sin(PI*count)**.416);
  },'scan-'+id);
  const slide=row.matches?smooth(norm(u,.152,.518)):0;
  const pose=rig(10*(1-entry)-6.3*slide,93*(1-entry)+31*raise-5.7*slide,-36*raise,
      .962-.054*raise+.014*slide+.015*pick,rx+1.07*slide,ry-2.77*slide,rz+.541*slide);
  const skin=plane3(W,H,pose);
  solid([[layer,skin,1,-1+2.4*entry,.15],
    roundedEdge(W-5,H-5,23,-1,-21,pose,null,1.56)]);
  if(!read)return;
  box(-20,-10,1120,1940,0,'rgba(10,10,11,'+((.823+(row.comparison?.165*smooth(norm(u,.566,.669)):0))*smooth(norm(read,0,.632)))+')');
  const x0=pos(row.chosen),at=pose(x0[0]-W/2,x0[1]-H/2,0);
  const compare=row.comparison?smooth(norm(u,row.matches?.578:.556,.668)):0;
  const rebound=row.matches?ringDown(u-.56,32.5,64.7):0;
  const end=rig(-250*compare+13*rebound,-123-157*compare+17*rebound,0,1-.544*compare+.012*rebound,
      6.4*rebound,-2.4*(1-raise)-5.73*rebound,-1.24*arc-.27*raise+1.8*rebound);
  const panel=buffer(875,487,()=>{
    fitPlate(row.items[row.chosen],u,0,0,875,487,28);
    if(raise<1)alpha(1-raise,()=>box(3,3,869,481,28,null,'#a6cafe',6));
  },'pickup-'+id);
  const focus=norm(u,.471,.728),info=norm(u,.604,.746);
  if(row.comparison&&focus>0){
    const [base,sample,multiple]=row.comparison;
    const face=chartPose(u);
    // Freeze all digits to one instant in the camera exposure.
    const clock=norm(motion.time,row.frame/30,shots[id+1]?shots[id+1].frame/30:D.end);
    const readout=chartPose(clock).fill;
    const value=readout===1?multiple:Math.round(multiple*readout*10)/10;
    const {mesh,roll,tip,fill,step}=face;
    const render=v=>v.toLocaleString('en-US',{maximumFractionDigits:2})+'×';
    const size=.996+.081*Math.sin(PI*norm(u,.716,.873))+.041*ringDown(u-.846,15.4,46);
    const badge=norm(u,.739,.787),lift=cubic(badge);
    const disclose=smooth(norm(u,.622,.707));
    if(roll>0)group(755+56*(1-roll),645-18*tip,size,0,()=>{
      if(badge>0)group(0,38+15*(1-lift),.872+.128*lift,0,()=>setType(render(value),0,0,187,517,WH,700,'center',-3),smooth(badge));
      setType(row.amount,0,134-92*(1-smooth(norm(u,.685,.737))),71,463,'#d4d4d4',500,'center');
    },disclose);
    if(roll>.003){
      const table=buffer(928,492,()=>{
        box(2,2,924,488,6,fade(0,0,100,492,'#fdfdfd','#eeeeee'),'#c8c8c8',1.5);
        alpha(smooth(norm(u,.666,.696)),()=>setType(row.label,464,78,66,824,'#121214',700,'center'));
        segment(74,110,854,110,'#d4d5d9',2);
        for(let i=0;i<2;i++){
          const y=194+167*i;
          setType(i?base:sample,74,y,67,544,i?'#35363a':'#ba3225',i?600:700);
          const v=i?'1×':render(value);
          if(i?step>0:fill>0)setType(v,854,y,67,219,'#101117',700,'right');
          const w=780*(i?step/multiple:fill);
          box(74,y+30,780,51,2,'#dfe1e5');
          if(w>0)state(()=>{
            c.shadowColor='#161a21ad';c.shadowBlur=13*tip;c.shadowOffsetY=8*tip;
            box(74,y+31,w,49,1,i?'#103050':'#7d1104');
          });
        }
      },'ratio-'+id);
      const layers=[[table,plane3(928,492,mesh),1,-1+2.43*fill,.083,roll]];
      if(roll>.992)layers.push(roundedEdge(925,489,5,-.2,-6,mesh,null,1.14));
      for(let i=0;i<2;i++){
        const w=780*(i?step/multiple:fill),h=51;
        if(w<.02)continue;
        const y=194+167*i;
        const top=fixed('evidence-'+i,848,h,()=>{
          box(0,0,848,h,1,i?fade(0,0,0,h,'#55afe1','#338dca'):fade(0,0,0,h,'#ff6450','#e84631'));
        });
        const d=2+84*tip;
        const slab=(a,b,z=0)=>mesh(74-464+w/2+a,y+55.5-246+b,z);
        const face=(a,b)=>slab(a,b,d);
        const tint=(l,e)=>i?[.19*l+e,.419*l+e,.765*l+e]:[.859*l+e,.181*l+e,.111*l+e];
        layers.push([top,plane3(w,h,face),1,-2,0,roll]);
        if(w>3&&roll>.999)layers.push(roundedEdge(w-1,h-1,1.42,d-.1,.22,slab,tint,.51));
      }
      solid(layers);
    }
  }else if(focus>0){
    const lift=smooth(focus);
    const label=buffer(876,263,()=>{
      box(1,1,874,261,24,fade(0,0,0,262,'#2a303a','#15171c'),'#696e7b',3);
      setType(row.label,38,83,62,531,WH,700);
      setType(row.amount,832,83,49,246,'#e3e5ea',400,'right');
      segment(39,119,839,119,'#565861',2);
      if(info>0)group(42,208+51*(1-cubic(info)),1,0,()=>{
        setType(row.result,0,0,83,787,WH,700);
        segment(0,21,771*eased(info,.14,1),21,'#438dff',4);
      },smooth(info));
    },'reading-'+id);
    heldPlate('scan-result',label,540,898+317*lift+7*arc,1,-59*(1-lift),-2*arc,1.1*arc,-.787+3*info,lift,16,22,arc);
  }
  floorShade(540-250*compare,1175-365*compare,(401-205*compare)*raise,37*raise,.73*raise);
  const poseLift=(a,b,z=0)=>{
    const start=pose(x0[0]-W/2+a*w/875,x0[1]-H/2+b*(h-11)/487,z*.287);
    const mid=end(a,b,z);
    const dest=rmix(start,mid,raise);
    return radd(dest,[-.159*at[0]*arc,(.162*b-51)*arc,arc*(116+.306*a-.175*b)]);
  };
  solid([[panel,plane3(875,487,poseLift),1,-.87+2.56*read,.24],
    roundedEdge(870,482,26,-1,-18,poseLift,null,1.8)]);
}

// Fit the local video to a portrait during the reveal, then match its
// center crop and the title to the two slots on the same moving row.
function rowSeat(timed,i){return timed?.410+.020*i:.356+.025*i}
function tileLanding(timed,i){return rowSeat(timed,i)+(timed?.005:.003)}
function measureCard(row,i,u,H,W,scale,center,clock){
  const n=row.items.length,step=960/n,side=i-(n-1)/2;
  const hold=row.checkAfter?norm(u,.002+.01*i,.071+.011*i):norm(u,.024+.012*i,.116+.013*i);
  const wake=smooth(hold),bob=Math.sin(PI*hold);
  const landing=tileLanding(!!row.checkAfter,i);
  const v=norm(u,row.checkAfter?.251+.029*i:.153+.030*i,landing),k=smooth(v),arc=Math.sin(PI*k);
  const front=1-k,size=H-44;
  const startX=540+step*side;
  const x0=540+(24+size*.5-W*.5)*scale;
  const x=lerp(startX,x0,k)+arc*(row.checkAfter?11*side:28*side+4)+bob*19;
  const y=lerp((row.checkAfter?846:948)+137*(1-wake)-36*bob+9*side*side,center,k)+arc*(19*side+17);
  const width=lerp(164,size*scale,k), height=lerp(300,size*scale,k);
  const intro=39*(1-wake);
  const twist=-6.9*side*front+(i%2?1:-1)*(intro+arc*52);
  const pitch=11*(1-wake)-14*arc,roll=side*4.29*front+5.26*arc;
  const spin=rig(x-540,y-960,bob*65+51*arc,1,pitch,twist,roll);
  const label=1-smooth(norm(v,0,.54));
  const corners=width*.08+5.7;
  const skin=buffer(208,376,()=>{
    const ratio=width/208;
    const h=height/ratio;
    const cutout=buffer(208,Math.round(h),()=>{
      const edge=lerp(13,13/ratio,k);
      fitPlate(row.badges[i],clock,0,0,208,h,edge);
      box(2*front,2*front,208-4*front,h-4*front,edge,null,k>.954?'#e2e3e663':'#c8ccd1',lerp(3,2/ratio,k));
    },'ranking-inner-'+i);
    c.drawImage(cutout,0,0,208,376);
  },'ranking-live-'+i);
  const opacity=smooth(norm(hold,.004,.42));
  if(opacity>0){
    floorShade(x,1299,82,12,.51*opacity*front);
    const tiles=[[skin,plane3(width,height,spin),1,-.97+2.91*hold,.19*front,opacity]];
    if(opacity>.99&&front>.012)tiles.push(roundedEdge(width-4,height-4,corners,-.7,-11*front-1.16,spin,null,1.63));
    solid(tiles);
    if(label>0)group(x,y+height/2+(row.checkAfter?57:64)-18*(1-label),1,roll,()=>{
      setType(row.items[i][0],0,0,49,step-12,WH,700,'center',-1.243);
    },opacity*label*(row.checkAfter?smooth(norm(hold,.431,.911)):1));
  }
}
function rankBridge(playlist,i){
  const row=playlist[i],next=playlist[i+1];
  if(!row||!next||row.kind!=='rank'||!row.badges||row.items.length<4||next.kind!=='spread')return false;
  const j=row.chosen??0;
  const expanded=f=>D.full.some(([a,b])=>f>=a&&f<b);
  if(expanded(next.frame-1)!==expanded(next.frame))return false;
  return (!next.transition||next.transition==='cut')&&row.items[j][0]===next.label&&row.badges[j]===next.media
    &&!row.items.some((v,k)=>v[1]>row.items[j][1]||k<j&&v[1]===row.items[j][1])
    &&Math.abs((next.trim||0)-1.756)<.042;
}
// A check interval and the time of an actual reading are separate facts.
// The two shutters meet on one hinge and the lower flap shows the new digit.
function trialClock(row,id,u){
  const inTime=norm(u,.011,.082),outTime=norm(u,.249,.349);
  if(inTime<=0||outTime>=1)return;
  const up=cubic(inTime),fold=smooth(outTime),show=smooth(norm(inTime,0,.7))*(1-fold);
  const pulse=ringDown(u-.095,11.41,20.58);
  const digits=String(row.checkAfter).padStart(2,'0');
  const cx=540+7*pulse,cy=1272+103*(1-up)+73*fold-3*pulse;
  const pose=rig(cx-540,cy-960,0,.994+.016*pulse,-38*(1-up)+64*fold+2*pulse,12*(1-up),-.29-1.7*(1-up)+1.1*fold);
  const plate=buffer(915,216,()=>{
    box(3,3,909,210,31,fade(0,0,9,216,'#33363b','#131417','#202226'),'#60656b',3);
    for(const sign of [-1,1]){
      const x=457+428*sign;
      for(const y of [30,186]){
        dot(x,y,9,'#0a0b0d','#6d7278',2);
        segment(x-4,y-2,x+4,y+2,'#55595d',3);
      }
    }
    setType('Wait at least',41,129,56,309,WH,500);
    setType(row.checkAfter===1?'hour':'hours',674,133,68,196,WH,700);
    box(371,16,286,184,18,'#050607','#47494d',2);
  },'check-period-'+id);
  const mats=[[plate,plane3(915,216,pose),1,-1.2+2.93*inTime,.271,show]];
  if(show>.981)mats.push(roundedEdge(909,211,30,-1,-25,pose,null,1.65));
  for(let i=0;i<2;i++){
    const center=-12+138*i;
    const mark=norm(u,.013+.004*i,.063+.004*i);
    const last=Number(digits[i]);
    const span=i?4:2,idx=Math.min(span-1,Math.floor(mark*span)),turn=smooth(mark*span-idx);
    const digit=d=>fixed('flip-hour-'+d,132,166,()=>{
      box(1,1,130,164,11,fade(0,0,0,166,'#484b53','#1f2227','#26292e'),'#4c515b',2);
      mono(String(d),66,130,132,WH,600,112,'center');
      box(1,81,130,5,0,'#06070a');
    });
    const prev=Math.round(last*idx/span),next=Math.round(last*(idx+1)/span);
    const half=(key,sign)=>fixed('clock-half-'+key+'-'+sign,132,83,()=>{
      c.drawImage(digit(key),0,sign>0?83:0,132,83,0,0,132,83);
    });
    const side=turn<.5?-1:1,arc=Math.sin(PI*turn);
    for(const sign of [-1,1]){
      const slot=(x,y)=>pose(x+center,y+sign*41.5,2);
      const face=half(sign<0?next:prev,sign);
      mats.push([face,plane3(132,83,slot),1-.216*arc,-2,0,show]);
    }
    const flap=(x,y)=>{
      const h=41.5+side*y;
      return pose(x+center,-h*Math.cos(PI*turn),3+h*arc);
    };
    mats.push([half(turn<.5?prev:next,side),plane3(132,83,flap),1-.348*arc,-1+2.76*turn,.318*arc,show]);
  }
  solid(mats);
}
// Rank two to five measurements. The row itself carries its original
// thumbnail, title, counter and bar through the sort. Values never reset.
// A static order and a common zero let the eye compare the lengths after
// the camera comes level. The highlighted bar belongs to the chosen label.
function barClock(row,i,t){
  const start=row.frame/30,stop=shots[i+1]?shots[i+1].frame/30:D.end;
  const fx=i?row.transition:'cut';
  const wait=fx==='push'||fx==='scatter'?Math.min(.481*(stop-start),row.seconds||
      (fx==='push'?.353:row.folds===false?.704:1.09)):0;
  const begin=start+wait;
  const cue=Number.isInteger(row.landFrame)?row.landFrame/30:lerp(begin,stop,.444);
  const end=Math.min(cue+(stop-cue)*.478,stop-19/30);
  const build=norm(t,begin,cue),hold=norm(t,cue,end);
  return {build,hold,incline:smooth(norm(build,.324,.804))*(1-smooth(norm(hold,.406,1)))};
}
function barPose(row,i,t,full){
  const {build,hold,incline}=barClock(row,i,t);
  const arr=row.items,n=arr.length;
  const foot=row.sub?91:0,head=131;
  const H=Math.min(810,head+foot+Math.min(623,Math.max(432,176*n))+35);
  const W=974,left=448,bottom=H-26-foot;
  const step=(bottom-head)/n;
  const thick=Math.min(step*(n>5?.69:.752),109);
  const textWidth=row.values===false?0:Math.min(223,Math.max(145,22+35*Math.max(...arr.map(a=>String(a[1]).length))));
  const extent=W-left-(textWidth?44:30)-textWidth;
  const limit=row.limit??Math.max(1,...arr.map(a=>a[1]));
  const going=smooth(norm(build,.021,.239));
  const angle=incline;
  const drift=Math.sin(PI*norm(build+hold,0,1.86));
  const turn=(1-going),wide=(H-628)/200;
  const cx=540-55*angle+13*drift+19*turn,cy=(full?1152:944)+31*turn-14*drift;
  const place=rig(0,0,0,(.993-.019*wide)*(1-.031*angle-.147*turn),
        -36*turn+12*angle-2*drift,-(36+2*drift)*angle+11*turn,-2.39*angle+2*turn);
  const face=(x,y,z=0)=>place(x-W/2,y-H/2,z);
  const bars=arr.map(([label,value],j)=>{
    const seq=1-j/(n-1);
    const edge=.251+.422*seq;
    const a=norm(build,edge,edge+.327);
    const y=head+(j+.5)*step;
    return {label,value,y,w:extent*value/limit*cubic(a),z:angle*smooth(a)*(52-6*wide),
      red:j===(row.chosen??0),weight:smooth(norm(a,.681,1))};
  });
  return {bars,W,H,left,head,bottom,face,cx,cy,thick,step,textWidth,extent,incline,build,hold};
}
function barsShot(row,id,t,u){
  const q=barPose(row,id,t,motion.full);
  const {bars,W,H,left,head,bottom,face,cx,cy,thick,step,textWidth,extent,incline,build}=q;
  const ink='#242425';
  const plate=buffer(W,H,()=>{
    box(1,1,W-2,H-2,5,fade(0,0,0,H,'#f4f4f4','#fcfcfc','#f3f3f3'),'#e1e1e1',2);
    setType(row.title,W/2,91,73,W-59,ink,700,'center',-1.4);
    segment(37,head-11,W-37,head-11,'#dddddf',2);
    for(let k=0;k<6;k++){
      const x=left+k*extent/5;
      segment(x,head,x,bottom,k?'#e1e1e2':'#c5c5ca',k?1.5:2.5);
    }
    for(const {label,y,value,red,weight} of bars){
      const size=Math.min(62,step*.646);
      const col=red?'#ce2619':ink;
      const w=red?700:500;
      const fs=Math.min(size,351*size/Math.max(1,measure(label,size,w,SANS,-1.1)));
      text(label,left-70,y+fs*.355,fs,col,w,'right',SANS,-1.1,352);
      if(textWidth&&weight>.001)alpha(weight,()=>{
        const s=Math.min(step*.687,71);
        const num=String(value);
        const k=Math.min(s,(textWidth-8)*s/Math.max(1,measure(num,s,700,SANS,-1.1)));
        text(num,W-24,y+.355*k+7*(1-weight),k,ink,700,'right',SANS,-1.1,textWidth-5);
      });
    }
    if(row.sub){
      segment(37,bottom+14,W-37,bottom+14,'#dcdcdf',2);
      setType(row.sub,W/2,H-38,47,W-69,'#4a4a4d',500,'center',-.6);
    }
  },'bars-chart-'+id);
  const panels=[[plate,plane3(W,H,(x,y)=>face(x+W/2,y+H/2)),1,lerp(-1,2,build),.08]];
  for(const {w,y,z,red} of bars){
    if(w<.25)continue;
    const tone=red?'red':'blue';
    const paint=fixed('bars-'+tone,512,146,()=>{
      box(0,0,512,146,0,fade(0,0,0,146,red?'#fd4b3b':'#4aa5e5',red?'#e62b20':'#318bc9'));
      box(0,0,512,3,0,'#ffffff40');
    });
    const side=fixed('bars-side-'+tone,109,150,()=>{
      box(0,0,109,150,0,fade(0,0,75,150,red?'#df3320':'#2082c8',red?'#731008':'#13446a'));
    });
    const depth=1+z,x=left+w*.5,b=thick*.5,r=left+w;
    if(z>.015){
      const shade=fixed('bars-shadow',486,144,()=>state(()=>{
        c.filter='blur(9px)';box(23,22,444,104,0,'#0b0e21ce');
      }));
      panels.push([shade,plane3(1.094*w,1.337*thick,(a,h)=>face(x+a+.153*z,y+h+.162*z,.18)),1,-2,0,.965*incline]);
      panels.push([side,[face(left,y+b,depth),face(r,y+b,depth),face(left,y+b),face(r,y+b)],.93],
        [side,[face(r,y-b,depth),face(r,y-b),face(r,y+b,depth),face(r,y+b)],.87]);
    }
    panels.push([paint,plane3(w,thick,(u,v)=>face(x+u,y+v,depth)),1,-1+3*build,.147]);
  }
  solid(panels,cx,cy);
}
function rankShot(row,id,t,u,cutout=false){
  const rack=!!row.badges&&row.items.length>=4;
  const timed=rack&&!!row.checkAfter;
  const n=row.items.length,lo=row.frame/30,hi=shots[id+1]?shots[id+1].frame/30:D.end;
  const stop=row.chosen??0;
  const max=row.limit||Math.max(1,...row.items.map(item=>item[1]));
  const order=Array.from({length:n},(_,i)=>i).sort((i,j)=>row.items[j][1]-row.items[i][1]||i-j);
  const live=norm(motion.time,lo,hi);
  const mark=timed?landingCue(row,id):null;
  // In a two-row comparison land the selection on the verb, after
  // both figures and the ratio are visible. Keep their clocks independent.
  const approval=n===2?landingCue(row,id):null;
  const badgeAt=n===3&&!rack?landingCue(row,id):null;
  const pickEnd=approval??.806;
  const pickStart=approval===null?.66:approval-Math.min(.115,.263/(hi-lo));
  const follow=mark===null?.737:Math.max(.715,mark-.0735);
  const rest=mark===null?.839:Math.max(follow+.034,mark-.008);
  const end=timed?norm(u,follow,rest):rack?norm(u,.725,.832):norm(u,pickStart,pickEnd),lift=smooth(end),bumpAt=ringDown(u-(timed?rest:rack?.832:pickEnd),9.76,27.313);
  const px=norm(u,row.transition==='push'?-.183:-.069,row.transition==='push'?.057:.133),cam=1-(1-px)**3;
  // At the review cue, let the figures fill the taller rows. The same
  // chart and play clocks continue through both halves of the comparison.
  const wide=timed&&motion.full;
  const y0=(wide?746:667)+(5-n)*29,space=wide?187:n===2?243:n===3?197:143;
  const front=norm(u,.641,badgeAt===null?.934:.874),f=smooth(front);
  // When there is an explicit selection beat on the first of two results,
  // let the comparison arrive before the new entry, then reveal their ratio.
  const logging=n===2&&stop===0&&row.result&&approval!==null&&approval>.63;
  const entry=logging?Math.min(.407,approval-.311):0;
  const result=logging?norm(u,approval-.125,approval+.007):norm(u,n===2?.311:.757,n===2?.438:.944);
  const W=965,H=wide?168:n<=3?172:128;
  // A score breakdown belongs with the top-ranked topic. File the
  // runners-up under its row as the speaker narrows the focus.
  const caseFile=!!row.parts&&n===3&&stop===0&&badgeAt!==null;
  const stack=caseFile?smooth(norm(u,.791,.922)):0;
  const tip=Math.sin(PI*stack);
  const settle=caseFile?ringDown((u-.922)*(hi-lo),5.1,13.5):0;
  grid(t,.183+.531*cam);
  const moves=[];
  const head=buffer(987,137,()=>{
    mac(987,137,'',{lights:false,bg:'#17181f',bar:15,r:22});
    setType(row.title,36,92,71,row.sub?(timed?460:562):911,WH,700,'left',-1.36);
    if(row.sub)alpha(timed?smooth(norm(u,.299,.45)):1,()=>setType(row.sub,944,92,53,timed?435:326,'#c3c4ca',400,'right'));
  },'rank-head-'+id);
  heldPlate('rank-head',head,540,(wide?650:574)+(5-n)*19+98*(1-cam),.977,-22*(1-cam),9*(1-cam),-1*(1-cam),-1+2.6*px,cam,23,22,.317);
  if(timed)trialClock(row,id,u);
  const data=[];
  for(let i=0;i<n;i++){
    const place=order.indexOf(i),chosen=i===stop;
    const [name,value]=row.items[i];
    const v=logging&&chosen?norm(u,entry-.182,entry):timed?norm(u,.322+.020*i,rowSeat(true,i)):rack?norm(u,.246+.029*i,rowSeat(false,i)):norm(u,(row.transition==='push'?-.151:-.071)+.129*i/n,(row.transition==='push'?.057:.149)+.147*i/n);
    if(!rack&&!v)continue;
    const walk=timed?0:rack?norm(u,.548+.012*place,.731+.008*place):norm(u,.312+.016*place,.651+.013*place);
    const curve=Math.sin(PI*walk),q=smooth(walk),k=cubic(v);
    const a=timed?.494+.017*i:rack?.343+.022*i:n===2?.064+.023*i:.121+.064*i/n,b=timed?.594+.011*i:rack?.511+.009*i:n===2?.253+.017*i:.44+.04*i/n;
    const reveal=logging&&chosen?norm(u,entry-.038,entry+.146):norm(u,a,b);
    const count=norm(live,a,b),reading=Math.round(value*(n===2?1:smooth(count)));
    const press=chosen?Math.sin(PI*end)*(timed?.193:1):0;
    const grasp=chosen&&timed?smooth(norm(u,.882,.992)):0;
    const rankedY=logging&&i===1?smooth(norm(u,entry-.245,entry-.109)):lerp(i,place,q);
    const leap=(i-place)*curve;
    const selected=chosen?lift:0;
    const scale=.958-.082*(1-k)+.064*selected+.024*press+(rack?.008:.013)*leap;
    const rise=y0+space*rankedY+H/2+(rack?21:88)*(1-k)-22*press+4*bumpAt;
    const px=540+(1-k)*(rack?163:i%2?341:-349)+(rack?23:61)*leap;
    const clock=1.116+.64*reveal;
    // Hand the crop to the row only after that row has reached the
    // exact same camera pose. At the switch there is no empty frame.
    const placeThumb=rack&&u<tileLanding(timed,i);
    if(placeThumb)moves.push(()=>measureCard(row,i,u,H,W,.958,y0+space*i+H/2,clock));
    if(!v)continue;
    const strip=buffer(W,H,()=>{
      box(2,2,W-4,H-4,22,fade(0,0,0,H,'#292d35','#171b22'),'#454751',2.67);
      if(selected)alpha(selected,()=>box(2,2,W-4,H-4,22,timed?'#1b437cd4':null,'#c9d5e9',4));
      const size=H-44;
      if(row.badges){
        if(!placeThumb&&!(chosen&&cutout)){
          const thumb=row.badges[i];
          if(!rack&&['instagram','tiktok','youtube','claude','x'].includes(thumb)&&!D.clips[thumb]){
            put(logoKey(thumb,238),24+size/2,22+size/2,size/238);
          }else fitPlate(thumb,clock,24,22,size,size,13);
          box(24,22,size,size,13,null,'#e2e3e663',2);
          if(grasp>0)alpha(grasp,()=>box(21,19,size+6,size+6,14,null,'#9dc0ff',4));
        }
      }else{
        const bright=caseFile?u>.746:selected>.31;
        const knock=caseFile&&chosen?Math.sin(PI*norm(u,.728,.791)):0;
        tokenTile(H*.5,H*.5,size*(1+.126*knock),chosen&&bright?RED:'off','');
        const enter=badgeAt==null?1:smooth(norm(u,badgeAt-.006+.004*place,badgeAt+.034+.004*place));
        if(enter<1)alpha(1-enter,()=>segment(H*.5-18,H*.5,H*.5+18,H*.5,'#8b8b8e',5.3));
        if(enter>0)group(H*.5,H*.5+11*(1-enter),.783+.217*enter,0,()=>{
          setType(String(place+1),0,22,64,size*.872,'#ededf3',700,'center');
        },enter);
      }
      const tx=H+12,top=wide?H*.576:H*.531;
      const seat=timed?smooth(norm(u,rowSeat(true,i)-.011,rowSeat(true,i)+.037)):1;
      c.save();c.globalAlpha*=seat;
      const score=nfmt(reading)+(row.unit||'');
      const label=wide?69:n===2?74:n===3?61:53;
      const margin=wide?363:n<=3?261:242;
      const strike=mark;
      const confirmed=strike===null?1:smooth(norm(u,strike,Math.min(1,strike+.031)));
      const done=selected*Number(timed)*confirmed;
      setType(name,tx,top,label,W-tx-margin-91*done,WH,700,'left',-1.32);
      if(done>0)check(W-margin-38,top-(wide?24:18),wide?32:24,done,'#90ffad',wide?10:8);
      if(!timed||count>0)setType(score,W-31,top+(wide?4:0),wide?79+12*done:label,margin-44,selected>.631&&!wide?'#cddfff':WH,wide&&chosen&&selected>.4?700:600,'right',-1.111);
      const track=W-tx-31,y=H-36;
      box(tx,y,track,13,6,'#424750');
      if(reveal>0){
        const w=track*value/max*smooth(reveal);
        const ink=selected>.047&&(!logging||u>=approval-.002)?'#5d9cff':'#d6d8df';
        box(tx,y,w,13,6,ink);
        if(reveal<1)dot(tx+w,y+6,9,WH);
      }
      c.restore();
    },'rank-row-'+id+'-'+i);
    const shake=timed?0:ringDown(u-.65-.013*place,14,34);
    data.push({i,layer:leap+selected,strip,px,rise,scale,rx:19*(1-k)-10*press+3*shake,
      ry:(i%2?-49:39)*(1-k)+3*leap+7*press,rz:-1.084*press+2*shake+1.218*leap,
      gloss:-1+2.89*(chosen?(approval===null?norm(u,.568,.869):norm(u,pickStart-.077,pickEnd+.084)):reveal),op:smooth(v)*(1-(chosen?0:.173*lift)),
      height:.115+.633*selected+.18*curve});
  }
  if(caseFile&&u>.773){
    for(const row of data){
      const i=row.i;
      if(i===0){
        row.rise+=148*stack-36*tip+8*settle;
        row.rx-=11*tip+2.24*settle;
        row.ry+=9*tip-3*stack;
        row.rz+=1.9*tip-1.37*stack-.55*settle;
        row.scale+=.011*tip;
        row.gloss=-1.86+4.42*stack;
        row.height+=.33*tip;
      }else{
        const a=smooth(norm(u,.766+.015*i,.913+.011*i)),fold=Math.sin(PI*a);
        row.layer=-i;
        row.scale-=a*(.071+.024*i);
        row.px+=a*(i===1?-7:12)+fold*(i===1?67:-28);
        row.rise=lerp(row.rise,957-10*i,a)+29*fold;
        row.rx+=13.32*fold;
        row.ry-=7.13*fold;
        row.rz+=a*(i===1?3.2:-6)+2.17*fold;
        row.op*=1-smooth(norm(a,.085,.421));
        row.height*=1-a;
      }
    }
  }
  data.sort((a,b)=>a.layer-b.layer||a.i-b.i);
  for(const r of data)heldPlate('rank-row',r.strip,r.px,r.rise,r.scale,r.rx,r.ry,r.rz,r.gloss,r.op,14,22,r.height);
  for(const fn of moves)fn();
  if(timed&&u>.489&&!cutout){
    const arrive=cubic(norm(u,.49,.583));
    const track=smooth(norm(u,.531,.725));
    // Select the metric, then pick up the matched clip by its thumbnail.
    const grip=smooth(norm(u,mark===null?.841:Math.min(.897,rest-.029),.983));
    const x=lerp(1043,678,arrive)-81*Math.sin(PI*track)-(wide?518:539)*grip;
    const y=lerp(1368,y0+H/2+22+(stop*space)*track,arrive)+64*Math.sin(PI*grip)-9*grip;
    const tap=u<.965?norm(u,follow-.023,follow+.034):norm(u,.977,1.025);
    alpha(arrive,()=>cursor(x,y,1.17-.161*Math.sin(PI*tap),tap,-4+9*track-6*grip));
  }
  if(row.parts&&u>.439){
    const add=norm(u,.439,.623),reveal=smooth(add);
    const panel=buffer(983,99,()=>{
      box(1,2,981,95,14,fade(0,2,0,97,'#202327','#15181b'),'#373a41',2);
      const cells=row.parts,N=cells.length;
      for(let i=0;i<N;i++){
        const [label,points]=cells[i],op=smooth(norm(u,.441+.086*i/N,.526+.106*i/N));
        if(!op)continue;
        const cell=954/N,cx=14+cell*(i+.5);
        const phrase=label+' '+points;
        group(cx,65+39*(1-op),1,0,()=>{
          setType(phrase,0,0,51,cell-64,'#eeeeef',600,'center',-.84);
          if(i<N-1)setType('+',cell*.49+4,-1,56,47,'#8b8d94',400,'center');
        },op);
      }
    },'points-'+id);
    const join=caseFile?smooth(norm(u,.838,.951)):0,swing=Math.sin(PI*join);
    heldPlate('points',panel,540-11*swing,1374+51*(1-reveal)-246*join+6*settle,.96+.014*join,-72*(1-reveal)-10*swing,6*swing,.32-1.03*join,join?-1.7+3.5*join:-1+add*2.42,reveal,11,14,.416);
  }
  if(row.result&&result>0)group(540,1393+35*(1-cubic(result)),1,0,()=>{
    setType(row.result,0,n===2?-58:0,n===2?103:75,914,WH,700,'center',-1.2);
  },cubic(result));
  const next=shots[id+1];
  const switchesExample=next?.kind==='handoff'&&!!next.context&&next.context!==row.sub;
  if(!row.result&&n<=3&&front>0&&!switchesExample){
    const a=data.find(v=>v.i===stop);
    const pulse=badgeAt===null?result:norm(u,.876,.986);
    if(a)cursor(1231-(badgeAt===null?401:455)*f,a.rise-56*(1-f)+55,1.242-.2*Math.sin(PI*pulse),pulse,-5);
  }
}

// Pull the selected idea out of the stack and hinge the page open.
// An illustrated outline can open underneath the chosen line. Carry the
// selected card in display coordinates through the change in viewport.
function draftPickup(row,id,u,y,view){
  if(row.examples?.length!==2)return null;
  const stop=shots[id+1]?.frame??Math.round(D.end*30);
  const frame=D.full.find(([a,b])=>a>row.frame&&a<stop&&b>=stop)?.[0];
  if(frame==null)return null;
  const point=(frame-row.frame)/(stop-row.frame);
  if(point<.383||point>.495)return null;
  const prepare=smooth(norm(u,point-.104,point-.009));
  const hide=smooth(norm(u,point-.112,point-.025));
  const dock=view.focus+(709-view.y)/view.scale;
  return {center:lerp(y,dock,prepare),scale:lerp(1,.962/view.scale,prepare),prepare,hide};
}
function draftShot(row,id,t,u){
  const n=row.items.length,seat=row.chosen;
  const pick=norm(u,.326,.415),done=smooth(pick),growth=norm(u,.482,.573);
  const fold=norm(u,.502,.648),fan=smooth(fold);
  const unfold=smooth(growth),flip=Math.sin(PI*growth);
  const hit=ringDown(u-.585,17.67,37);
  const place=(i)=>765+204*i;
  const detail=draftPickup(row,id,u,place(seat),motion.viewport);
  const wide=!!detail,hide=detail?.hide||0;
  const back=buffer(984,816,()=>{
    mac(984,816,row.title,{bar:89,bg:'#17181b',r:21});
    for(let i=0;i<n;i++){
      const top=137+207*i;
      box(27,top,930,171,20,'#0b0c0ea0');
    }
  },'draft-panel-'+id);
  heldPlate('draft-panel',back,540,954,.978,-2*unfold,-9*smooth(norm(u,0,.351)),1.23,2.7*u-.411,(1-hide)*(1-smooth(norm(growth,.147,.731))),28);
  const center=detail?.center??lerp(place(seat),617,unfold);
  if(fold>.016){
    const two=!!(row.examples?.length===2);
    const W=wide?958:two?949:903,H=wide?877:two?652:573;
    const result=buffer(W,H,()=>{
      mac(W,H,row.result,{bar:wide?105:90,bg:'#111318'});
      const lines=row.body.split('\n');
      if(row.examples){
        const step=(wide?750:two?539:462)/lines.length;
        for(let j=0;j<lines.length;j++){
          const slot=norm(u,.502+.09*j,.657+.079*j);
          if(!slot)continue;
          const k=cubic(slot),p=row.examples[j];
          const src=plateSource(p.media,(p.trim||0)+Math.max(0,t-row.frame/30-(.502+.09*j)*((shots[id+1]?shots[id+1].frame/30:D.end)-row.frame/30)));
          const [x,y,w,h]=p.crop||[0,0,1,1];
          const imageH=wide?276:Math.min(step-29,248),imageW=wide?427:two?402:Math.min(357,1.721*imageH);
          const base=(wide?107:95)+step*(j+.5);
          group(42,base+45*(1-k),1,-2.18*(1-k),()=>{
            cut(0,-imageH/2,imageW,imageH,15,()=>{
              const tw=w*src.width,th=h*src.height;
              const s=Math.max(imageW/tw,imageH/th)*(1+.052*(1-k));
              c.drawImage(src,x*src.width,y*src.height,tw,th,(imageW-tw*s)/2,-th*s/2,tw*s,th*s);
            });
            const sx=imageW+(wide?34:41),ex=(wide?884:two?880:835)-sx,size=wide?71:two?67:60;
            const words=fitLines(lines[j],ex,size,600,'Figtree Text');
            for(let m=0;m<Math.min(2,words.length);m++)setType(m===1?words.slice(1).join(' '):words[0],sx,(wide?25:22)+(m-.5*(Math.min(2,words.length)-1))*(wide?81:two?74:64),size,ex,WH,600);
          },smooth(slot));
          if(j>0)segment(39,base-step/2,W-42,base-step/2,'#ffffff33',1.93);
        }
        return;
      }
      for(let i=0;i<lines.length;i++){
        const a=norm(u,.559+.083*i,.689+.075*i);
        if(!a)continue;
        group(63,204+i*121+41*(1-cubic(a)),1,0,()=>{
          mono(String(i+1).padStart(2,'0'),-15,0,44,'#7c7e88');
          const w=setType(lines[i],87,0,65,698,WH,500);
          if(i===lines.length-1)segment(87,23,87+w*smooth(a),23,'#559dff',4);
        },smooth(a));
      }
    },'draft-page-'+id);
    const shift=smooth(norm(u,.619,.956));
    const mount=rig(-17*shift,center+98-960,-75*flip+28*shift,1,-89*(1-fan)+4*hit-2.56*shift,3*flip+3.79*shift,-.24*fan+.8*shift);
    const pose=(a,b,z=0)=>mount(a,b+Math.floor(H*.5),z);
    solid([[result,plane3(W,H,pose),1,-1+2.8*fold,.33,fan],
      roundedEdge(W-5,H-5,19,-1,-13,pose,null,1.72)]);
  }
  let anchor;
  const draw=i=>{
    const a=norm(u,.004+.122*i/n,.11+.115*i/n);
    if(a===0)return;
    const chosen=i===seat,live=chosen?done:0;
    const dest=chosen?unfold:0;
    const enter=cubic(a);
    const plate=buffer(936,174,()=>{
      box(2,2,932,170,20,fade(0,0,0,174,'#292e37','#191d25'),live>.467?'#e1e9ff':'#727782',3);
      tokenTile(79,87,106,RED);
      setType(String(i+1),79,109,65,63,WH,700,'center');
      const lines=fitLines(row.items[i],742,56,500);
      for(let j=0;j<lines.length;j++)
        setType(lines[j],163,106+(j-.5*(lines.length-1))*61,56,739,WH,500);
      if(live>0&&!row.examples)segment(162,119+(lines.length-1)*31,162+646*live,119+(lines.length-1)*31,'#4494ff',4.2);
    },'draft-row-'+id+'-'+i);
    const fall=chosen?0:Math.max(hide,smooth(norm(u,.451,.516)));
    const px=540+821*(1-enter)+71*Math.sin(PI*a);
    const y=(chosen?center:place(i))+48*(1-enter)-24*Math.sin(PI*pick)*live*(1-(detail?.prepare||0));
    const size=(.942+.116*live)*(chosen&&wide?detail.scale:1);
    const angles=[-21*(1-enter)+(chosen?4.71*flip+3.66*hit:0),
                  41*(1-enter)-5.33*(1-dest),1.21-2.04*live+(chosen?2.53*flip:0)];
    heldPlate('draft-row',plate,px,y,size,...angles,
      chosen?-.94+2.89*pick:3,smooth(a)*(1-smooth(norm(fall,.022,.673))),16,22,live);
    if(chosen)anchor=project3(rig(px-540,y-960,0,size,...angles)(354,42,0));
  };
  for(let i=0;i<n;i++)if(i!==seat)draw(i);
  draw(seat);
  if(anchor&&u>.216&&growth<.902&&hide<1){
    // Approach the actual selected panel. Depress the surface and issue the
    // click on the same sample, after the pointer has reached its destination.
    const move=smooth(norm(u,.216,.326)),tap=norm(u,.326,.389);
    const away=smooth(norm(u,.458,.55));
    const dx=249*(1-move)+270*away,dy=155*(1-move)+53*away;
    const show=(1-hide)*(1-smooth(norm(u,.501,.55)));
    alpha(show,()=>cursor(540+anchor[0]+dx,960+anchor[1]+dy,1.14-.164*Math.sin(PI*tap),tap,-7));
  }
}

// Keep the pictured take and its waveform on the same time base. The
// marked edit is an illustration. It never cuts or replaces the voice.
// Reframe a real caption in the finished clip. Keep the video clock and
// return to the same 347 by 612 opening before the camera picks it up.
function captionDetail(row,t,until,add){
  const raw=row.captionY;
  const s=Number.isFinite(raw)?smooth(norm(t,until-1.104,until-.827))*
    (1-smooth(norm(t,until-.272,until-.098)))*smooth(norm(add,.965,1)):0;
  const w=347+534*s,h=612-81*s;
  return {s,x:962-665*add-258.5*s,y:4+40.5*s,w,h};
}
function drawCaptionDetail(row,t,until,add,clock,frame,handles){
  const {s,x,y,w,h}=captionDetail(row,t,until,add);
  const src=plateSource(row.output,clock);
  const fit=Math.max(w/src.width,h/src.height);
  const top=Math.min(y,Math.max(y+h-fit*src.height,y+h*lerp(row.captionY,.618,s)-row.captionY*src.height*fit));
  if(frame)cut(x,y,w,h,12,()=>put(src,x+w/2,top+fit*src.height/2,fit));
  box(x,y,w,h,12,null,'#d9dae1',3);
  if(handles>0)alpha(handles,()=>{
    const base=top+fit*src.height*row.captionY;
    const y1=Math.max(y+9,base-41-35*s),y2=Math.min(y+h-9,base+41+35*s);
    for(const x0 of [x-7,x+w+7]){
      segment(x0,y1,x0,y2,'#4e9aff',6);
      dot(x0,y1,9,'#4e9aff');dot(x0,y2,9,'#4e9aff');
    }
  });
}
function moveCaptionWindow(body,window,a,b,d=0){
  // The monitor's local origin is the center of the 958×617 frame.
  // Keep the 81px tail folded behind the media until the card is upright.
  const {w,h,x,y}=window;
  return body(x+w*.5-479+a*w/350,y+h*.5-308.5+(b+40.5)*h/612,d);
}
// The red indicator, waveform and playhead arm on the very same
// source frame. The camera and audio have continued during the lead-in.
function recordingActive(row,t){
  return !!row.output||!Number.isInteger(row.landFrame)||t*30+1e-7>=row.landFrame;
}
function capturePointer(row,t,stop){
  const begin=row.frame/30,at=row.landFrame/30;
  const pass=norm(t,at,Math.max(at+.00001,stop));
  // Roll from the left edge without showing pre-roll before the take.
  // Return to the normal source time at the cut to the edit.
  const elapsed=((row.trim||0)+(stop-begin))*pass;
  return 22+14*smooth(norm(pass,0,.127))+898*norm(elapsed,0,6);
}
function timelineShot(row,id,t,u){
  const recordOn=recordingActive(row,motion.time);
  const start=row.frame/30,delay=Math.max(0,t-start);
  const edit=!!row.output;
  const next=shots[id+1],bridge=edit&&matchFan(id+1,-1)&&t>next.frame/30-.466;
  const drawn=bridge?(row.captionY!=null?smooth(norm(t,next.frame/30-.319,next.frame/30-.133)):
               smooth(norm(t,next.frame/30-.431,next.frame/30-.046))):0;
  const seconds=delay+(row.trim||0);
  const lead=edit&&row.command&&D.full.find(([a,b])=>row.frame>=a&&row.frame<b&&b<(next?.frame??D.end*30));
  const span=lead?(lead[1]-row.frame)/30:0;
  const order=!!(lead&&motion.full&&delay<span);
  const elapsed=norm(delay,0,Math.max(.001,span));
  const stop=(next?.frame/30||D.end)-start;
  const beat=lead?(delay<span?2.30*elapsed:2.30+2.967*norm(delay,span,stop)):delay;
  const slice=edit?norm(beat,lead?2.182:1.654,3.284):0;
  const input=edit?norm(beat,0,1.082):0;
  const pass=edit?norm(beat,row.captionY!=null?3.336:3.215,3.885):0;
  const sync=edit?norm(beat,4.033,4.781):0;
  const lift=smooth(input),close=smooth(norm(slice,.483,.882));
  const level=smooth(norm(slice,.027,.594)),add=smooth(pass),cap=smooth(sync);
  const punch=Math.sin(PI*norm(slice,.031,.983));
  const detach=norm(slice,.347,.906);
  const go=edit?1:norm(u,.001,.236),shutter=smooth(go);
  const down=edit||row.monitor&&!motion.full?0:smooth(norm(u,.737,1));
  const wide=motion.full&&(!edit||order);
  // On a partial recording, reveal the project on the same monitor
  // before the lower camera comes back. The waveform never stops.
  const fullRun=!edit&&wide&&row.monitor&&D.full.find(([a,b])=>row.frame>=a&&row.frame<b&&b<(next?.frame??D.end*30));
  const preview=fullRun?smooth(norm(t,fullRun[1]/30-.443,fullRun[1]/30-.029)):0;
  const monitor=row.monitor&&!wide;
  const height=order?Math.round(838-188*lift):wide?Math.round(838-172*preview):617;
  const layout=order?1.072-.138*lift:(.898+.102*bump(go))*(1+(wide?.064+.008*down:.076*down)-.154*lift);
  const top=order?1105-157*lift:(wide?1079-53*preview:927)+113*(1-shutter)-46*lift+(wide?26:52)*down;
  const plate=buffer(958,height,()=>{
    box(1,1,956,height-2,26,'#101015','#7a7b84',3);
    const sc=1-.123*add;
    const dock=smooth(norm(delay,.071,.712));
    cut(12,11,934,height-24,20,()=>{
      if(order){
        fitPlate(row.media,seconds,0,0,958,height-1,0);
        if(lift>.21&&shots[id-1]?.title)group(32,33,1,0,()=>{
          box(0,0,416,64,12,'#101115d6');
          setType(shots[id-1].title,18,46,44,381,WH,500);
        },smooth(norm(lift,.211,.791)));
      }else if(edit){
        const d=dock;
        const x=10+(monitor?73:126)*d,y=10+(monitor?88:103)*d;
        const width=938-(monitor?147:240)*d,height=598-(monitor?196:214)*d;
        const frame=137*smooth(norm(delay,.49,1.49));
        const player=buffer(958,617,()=>{
          // The editor monitor can show a real scene from the project.
          // The host below never freezes or appears in both halves here.
          const point=delay-(lead?span:.691);
          // Skip across the removed section. Never run a demonstration backwards.
          const play=Math.max(0,point+.201*close);
          if(monitor)fitPlate(row.monitor,play,x,y,width,height,21);
          else fitPlate(row.media,(row.trim||0)+Math.min(.18,delay),x,y,width,height,21);
          const freeze=monitor?1-smooth(norm(point,lead?-.089:-.639,lead?.222:-.212)):smooth(norm(delay,.21,.591));
          if(freeze)group(479,296,1,0,()=>{
            dot(0,0,67,'#000a','#ededed',2.12);
            shape('M-13 -25 L-13 25 L28 0 Z',WH);
          },freeze);
          if(monitor&&d>0){
            const run=norm(point,0,3.177);
            group(153,552,1,0,()=>{
              for(let j=0;j<12;j++){
                const i=plateSource(row.monitor,j*.235);
                const z=Math.max(63/i.width,64/i.height);
                const x=58*j;
                cut(x+1,-32,55,65,3,()=>put(i,x+28,0,z));
              }
              const track=696*norm(play,0,3.428);
              box(-4,-37,702,74,6,null,'#323336',5);
              segment(track,-42,track,39,'#f5f5fa',4);
              if(!run)shape("M-59 -17 L-59 17 L-29 0 Z",WH);
              else for(let col of [-61,-46])box(col,-17,7,34,2,WH);
            },d);
          }else if(d>0)group(156,559,1,0,()=>{
            mono('00:00',-23,0,39,'#c8c8ce');
            box(133,-23,419,8,4,'#46474c');
            box(133,-23,frame+1,8,4,'#428bff');
            dot(133+frame,-19,12,WH);
            mono('00:06',566,0,39,'#c8c8ce');
          },d);
        },'clip-preview-'+id);
        put(player,479-26*add,308,sc);
      }else if(monitor){
        fitPlate(row.monitor,0,10,10,938,598,20);
        group(479,296,1,0,()=>{
          dot(0,0,67,'#000a','#ededed',2.12);
          shape('M-13 -25 L-13 25 L28 0 Z',WH);
        });
      }else{
        if(preview<1)fitPlate(row.media,seconds,-1-377*preview,0,960,height-1,0);
        if(preview){
          const edge=958*(1-preview);
          state(()=>{
            c.filter='blur(11px)';
            box(edge-14,4,27,height-10,7,'#000a');
          });
          cut(edge,8,947,Math.max(21,height-14),18,()=>{
            fitPlate(row.monitor,0,edge,10,938,height-19,20);
            group(edge+479,height/2,1,0,()=>{
              dot(0,0,67,'#000a','#ededed',2.12);
              shape('M-13 -25 L-13 25 L28 0 Z',WH);
            });
            segment(edge+3,51,edge+3,height-57,'#d7e6ef',4.5);
          });
        }
      }
      if(add>0){
        // Move the filmed person from the recording plate to the example
        // edit. Enter with a full height view so the original layout survives.
        const x=962-665*add;
        box(0,0,958,617,0,'rgba(8,8,10,'+(.684*add)+')');
        if(row.captionY!=null){
          if(!bridge)drawCaptionDetail(row,t,start+stop,add,Math.max(.02,delay-2.971),true,cap);
        }
        else{
          if(!bridge)fitPlate(row.output,Math.max(.02,delay-2.971),x,4,347,612,12);
          box(x,4,347,612,12,null,'#d9dae1',3);
        }
      }
      if(recordOn&&!monitor&&(!edit||input<.68))alpha((1-smooth(norm(input,.062,.68)))*(1-smooth(norm(preview,.127,.876))),()=>{
        shadow(()=>box(33,34,255,71,16,'#09090adb'),12,9);
        dot(69,68,15+1.88*Math.cos(t*6),'#ed3d36');
        mono('REC',101,87,47,'#fff',700);
      });
      if((monitor||preview>.658)&&!edit){
        group(32+958*(wide?1-preview:0),34,1,0,()=>{
          box(0,0,356,81,16,'#101115e5');
          check(36,39,21,1,'#74efa8',7);
          setType('Preview',92,58,54,228,WH,600);
        },monitor?1:smooth(norm(preview,.668,.941)));
      }
      if(lift&&!order&&(1-add)>0)alpha(lift*(1-add),()=>{
        box(29,21,302,75,13,'#09090ad4');
        setType(row.title,55,75,52,250,WH,600);
      });
      if(cap>0&&row.captionY==null)alpha(cap*(1-drawn),()=>{
        for(const x of [290,651]){
          segment(x,244,x,398,'#4e9aff',6);dot(x,244,9,'#4e9aff');dot(x,398,9,'#4e9aff');
        }
      });
    });
  },'monitor-'+id);
  const body=order?rig(0,top-960,0,layout,-6*(1-lift)+1.41*lift,-3.23+4.977*lift,-.677+.82*lift):rig(0,top-960,0,layout,19*(1-shutter)-6*down+2*lift,5.13*(1-shutter)-1.23-2*down+3*lift,-1.71*(1-shutter)-.677+.82*lift);
  if(drawn<1)alpha(1-drawn,()=>solid([[plate,plane3(958,height,body),1,-1.6+3.168*go,.293],roundedEdge(953,height-5,24,-.7,-31,body,null,2.716)]));
  if((!edit||order)&&shutter>0)group(540,568-131*lift,1,0,()=>{
    setType(order?(shots[id-1]?.title||row.title):row.title,0,0,74,844,WH,700,'center');
  },shutter*(1-smooth(norm(lift,0,.74))));
  const paintSamples=(a,b,ink,mid=103)=>{
    const wave=row.wave;
    for(let j=0;j<113;j++){
      const x=31+j*8.11;
      if(x<a+4||x>b-5)continue;
      const n=Math.min(wave.length-1,Math.floor(wave.length*j/113));
      const height=7+wave[n]*117;
      box(x,mid-height/2,4.94,height,2.17,ink);
    }
  };
  const strip=buffer(962,188,()=>{
    box(1,1,960,186,19,'#15151a','#55575f',3);
    if(!recordOn)return;
    const h=132,y=36;
    const A=349,B=539;
    // Show recorded samples only up to the live playhead. Opening
    // the edit exposes the rest of the take under that same playhead.
    const prev=shots[id-1];
    const rolling=!edit&&Number.isInteger(row.landFrame);
    const seek=rolling?capturePointer(row,motion.time,start+stop):36+898*norm(seconds,0,6);
    const inherited=edit&&prev?.kind==='timeline'&&prev.media===row.media&&Number.isInteger(prev.landFrame);
    const right=rolling?seek:inherited?lerp(seek,940,smooth(norm(delay,0,.296))):940;
    cut(22,y,Math.max(5,right-22),h,11,()=>{
      const wave=row.wave;
      const slide=196*close;
      const remove=norm(slice,.344,.372);
      const path=(a,b,tx,ty,opacity=1)=>group(tx,ty,1,0,()=>{
        box(a+3,y,b-a-6,h,7,fade(0,y,0,y+h,'#1c5798','#143567'));
        paintSamples(a,b,'#a2d1fb');
      },opacity);
      path(19,A,slide*.5,0);
      path(B,943,-slide*.5,0);
      if(!edit||remove<1)path(A,B,0,0,1-remove);
      // After the mistake leaves, join both waveform segments at one
      // edit point. Keep the original amplitude samples on each side.
      if(close>.953){
        const x=(A+B)/2;
        box(x-7,y,14,h,0,fade(0,y,0,y+h,'#1c5798','#143567'));
        const pulse=Math.sin(PI*norm(slice,.718,.979));
        segment(x,y,x,y+h,pulse>.11?'#81f4bf':'#95bceb',2.62+pulse*3);
      }
      if(level&&level<1)alpha(Math.sin(level*PI),()=>{
        box(A,y,B-A,h,0,remove<1?'#ff44448e':'#2f1b25','#ff6864',5);
        for(let x of [A,B])segment(x,y,x,y+h,'#ffb9b7',6.5);
        if(remove<1)alpha(1-remove,()=>{
          box(A+12,y+23,B-A-24,86,9,'#9f131e');
          setType('Cut',(A+B)/2,y+88,68,158,WH,700,'center',-1.27);
        });
      });
    });
    const point=349+95*close;
    // Keep tracking the playhead when the monitored clip starts mid-take.
    const localSeek=118+791*norm(delay,0,Math.max(.15,stop));
    const glide=row.captionY!=null?smooth(norm(slice,.771,.992)):0;
    const pointer=lerp(lerp(Math.min(seek-98*close,923),localSeek,glide),point,(edit?1:0)*smooth(norm(delay,.396,1.448))*(1-smooth(norm(slice,.847,1))));
    segment(pointer,21,pointer,174,'#ff5048',5);
    group(pointer,16,1,0,()=>shape('M-12 -4 H12 V14 L0 24 L-12 14Z','#ff5048'));
  },'wave-'+id);
  const carryWave=wide&&next?.command?20*down:0;
  const pos=order?1655-285*lift:(wide?1601-126*preview:1322)-106*lift+(wide?34:73)*down-19*punch+carryWave;
  const arm=layout*.973+.121*punch;
  heldPlate('wave',strip,540,pos,arm,13*(1-shutter)-4*punch,-2.2+1.7*lift+4*punch,-.277+.941*punch,-1+.7*go+1.52*slice,shutter*(1-drawn),16,21);
  if(order){
    // One continuous take and waveform while the command prints below.
    // Drop the recorded filename into the open terminal after the prompt.
    const cue=norm(elapsed,.083,.362),tilt=smooth(cue);
    const hit=norm(elapsed,.546,.797),land=smooth(hit),kick=ringDown(elapsed-.801,13.2,26.1);
    const seal=norm(elapsed,.774,.921);
    const face=buffer(935,252,()=>{
      mac(935,252,'',{bar:63,bg:'#18191d',r:18});
      if(elapsed<.53)alpha(1-smooth(norm(elapsed,.412,.53)),()=>{
        setType(row.title,468,47,46,534,WH,500,'center');
      });
      mono('›',44,219,62,WH,700);
      const ink=type(row.command,elapsed,.186,.543);
      const n=mono(ink,103,219,66,'#f7f7fa',700,699);
      if(elapsed<.643)box(111+n,169,29,58,1,'#c6c7ce');
      if(seal>0)check(862,194,26,cubic(seal),'#90efae',9);
      if(elapsed>.548)alpha(smooth(norm(elapsed,.548,.696)),()=>{
        box(102,76,527,65,12,null,'#646778',2);
      });
    },'edit-console-'+id);
    const y=pos+239+4*kick;
    heldPlate('edit-console',face,540,y,.934+.045*tilt,-64*(1-tilt)+1.81*kick,-8*(1-tilt),-.141-.641*(1-tilt),-1.41+cue*2.25,tilt,15,17,.512);
    if(hit>0){
      const tag=buffer(523,64,()=>{
        box(1,1,521,62,11,fade(0,0,0,64,'#294b77','#193450'),'#6297da',2.8);
        mono(row.file,261,49,49,WH,500,475,'center');
      },'edit-source-'+id);
      const arc=Math.sin(PI*hit);
      const xx=lerp(694,440.05,land)+81*arc,yy=lerp(pos+2,y-16.96,land)-62*arc+3*kick;
      heldPlate('edit-source',tag,xx,yy,lerp(.501,.979,bump(hit)),4*arc,-39*arc,12*arc-.141,-1+3.3*hit,
                smooth(norm(hit,.011,.21)),9,12,arc);
    }
  }
  if(detach>0&&detach<1){
    const slip=buffer(190,132,()=>{
      box(1,1,188,130,8,fade(0,0,0,132,'#d34248','#881822'),'#faadab',4.218);
      c.translate(-349,-37);
      paintSamples(349,539,'#fff2f2');
      box(361,60,166,86,9,'#a21121');
      setType('Cut',444,125,68,158,WH,700,'center',-1.27);
    },'cut-wave');
    const arc=Math.sin(PI*detach);
    const fly=smooth(norm(detach,.309,1));
    const x=540-37*arm+118*arc+287*fly;
    const y=pos+9-258*arc-503*fly;
    const zoom=arm+.579*arc-.436*fly;
    const tilt=-3.114+57*fly;
    const spin=2+66*fly-11*arc;
    const show=smooth(norm(detach,0,.051))*(1-smooth(norm(detach,.596,.943)));
    heldPlate('lifted',slip,x,y,zoom,tilt,spin,.4-16*arc,2.58*detach-.95,show,15,7,arc);
  }
  if(edit&&!order){
    const steps=row.steps;
    for(let i=0;i<3;i++){
      const k=[slice,pass,sync][i];
      const focus=i===0?1-add:i===1?add*(1-cap):cap;
      const x=186+328*i;
      group(x,1381,1,0,()=>{
        const tip=i?.237:.769;
        if(k>tip)check(-117,-16,19,cubic(norm(k,tip,.926)),'#74e1ab',7);
        setType(steps[i],32*lift,0,46,258,focus>.433||k>.9?WH:'#82828b',500,'center');
      },lift*(1-(bridge&&row.captionY!=null?smooth(norm(t,next.frame/30-.169,next.frame/30-.041)):drawn)));
    }
  }
  if(bridge)carriedFrame(t,row,next,body,true);
}

// When a timeline hands its finished edit to a full-screen comparison,
// both cameras meet at the same point in the frame. A new shot can opt
// in by naming the same source on the adjacent timeline or publishing shot.
function matchFan(id,side){
  const shot=shots[id],other=shots[id+side];
  if(!shot||shot.kind!=='fan'||!other)return false;
  // Test the actual cut and every frame used for the pickup. An editor
  // can begin full height, then use the split long before this transfer.
  const start=side<0?shot.frame:other.frame-1;
  if(!D.full.some(([a,b])=>start>=a&&start<b))return false;
  if(side<0?D.full.some(([a,b])=>a<shot.frame&&b>shot.frame-14):
             D.full.some(([a,b])=>other.frame>=a&&other.frame<b))return false;
  const hero=shot.lead??Math.floor((shot.items.length-1)/2);
  const [key,label]=shot.items[hero];
  if(side<0){
    if(other.kind!=='timeline'||other.output!==key)return false;
    return Math.abs((other.frame-shot.frame)/30+2.971+(shot.trim||0))<.043;
  }
  if(other.kind!=='publish'||other.media!==key||other.label!==label)return false;
  return Math.abs((other.frame-shot.frame)/30+(shot.trim||0)-(other.trim||0))<.043;
}
// Carry the actual closeup across the cut. The outgoing split and
// incoming full-height camera agree on a 537 × 324 area, clear of both
// sets of captions. The feed keeps playing as we pull back to the cover.
function bridgeView(row,clock,amount,labels=0){
  // Sample the same rectangular crop curve used by the timeline. Its
  // release runs between 272 ms and 98 ms before the requested end.
  const at=1-(.098+.174*amount);
  const rect=captionDetail(row,at,1,1);
  const plate=buffer(Math.round(rect.w),Math.round(rect.h),()=>{
    c.translate(-rect.x,-rect.y);
    drawCaptionDetail(row,at,1,1,clock,true,labels);
  },'handoff-window');
  return [plate,rect];
}
function bridgeStart(row,t,hold,clock,body,v){
  const {x,y,focus,scale}=motion.viewport;
  const arrive=norm(t,hold-.236,hold),u=smooth(arrive);
  const {x:ax,y:ay,w,h}=captionDetail(row,0,0.6,1);
  const lift=rig((540-x)/scale,focus-960+(754-y)/scale,0,.61/scale,0,0,0);
  const wave=Math.sin(PI*u);
  const face=(a,b,z=0)=>radd(rmix(body(ax+w/2-479+a,ay+h/2-308.5+b,z),lift(a,b,z),u),
                      [26*wave,-26*wave,(81+.124*a-.071*b)*wave]);
  const item=plane3(w,h,face);
  const [sheet]=bridgeView(row,clock,1);
  solid([[sheet,item,1,-1.31+2.71*u,.192*wave]]);
  const show=1-smooth(norm(v,.139,.554));
  if(show>0){
    const marks=buffer(958,617,()=>drawCaptionDetail(row,0,.6,1,clock,false,1),'handoff-rim');
    solid([[marks,plane3(958,617,(a,b)=>face(a-(ax+w/2-479),b-(ay+h/2-308.5),.21)),1,-1.04,0,show]]);
  }
  return item;
}
function bridgeFinish(row,clock,elapsed,center,pose,src){
  const p=norm(elapsed,.008,.279);
  const u=smooth(p),v=smooth(norm(p,.531,1));
  const [detail]=bridgeView(row,clock,1-smooth(norm(p,.016,.628)));
  const h=612+81*v,arc=Math.sin(PI*u);
  const move=(a,b,d=0)=>{
    const start=[.61*881*a/350,754-center+.61*531*b/612,d*.61];
    const dest=pose(a,b-40.5*(1-v),d);
    return radd(rmix(start,dest,u),[-24*arc,27*arc,(47+.18*a-.097*b)*arc]);
  };
  const art=buffer(350,Math.round(h),()=>{
    c.drawImage(detail,0,0,350,612);
    if(p>.517)alpha(smooth(norm(p,.517,.828)),()=>c.drawImage(src,0,0));
  },'handoff-reframe');
  return [art,plane3(350,h,move),1,-.76+2.97*u,.283*arc,1];
}
function carriedFrame(t,row,after,body,art){
  const hero=after.lead??Math.floor((after.items.length-1)/2);
  const hold=after.frame/30;
  const v=norm(t,hold-.466,hold);
  if(!v)return;
  const punch=Number.isFinite(row.captionY);
  if(punch)return bridgeStart(row,t,hold,(after.trim||0)+t-hold,body,v);
  const fly=smooth(v),arc=Math.sin(PI*fly);
  const title=after.items[hero][1];
  const clock=(after.trim||0)+(t-hold);
  const window=captionDetail(row,t,hold,1);
  const sheet=reelCard(row.output,clock,'carry',title,fly);
  const {x,y,scale,focus}=motion.viewport;
  const dest=rig((540-x)/scale,focus-960+(742-y)/scale,0,.612/scale,0,0,0);
  const corner=(a,b,d=0)=>{
    const source=moveCaptionWindow(body,window,a,b,d);
    const r=rmix(source,dest(a,b,d),fly);
    return radd(r,[72*arc,-29*arc,(105+.267*a-.173*b)*arc]);
  };
  const crop=smooth(norm(v,.07,.648));
  const tail=81*(1-crop);
  const src=tail>.02?buffer(350,Math.round(693-tail),()=>c.drawImage(sheet,0,0),'carry-caption'):sheet;
  const pose=(a,b,d)=>corner(a,b-tail*.5,d);
  const item=plane3(350,693-tail,pose);
  if(art)solid([[src,item,1,-1.67+fly*3.645,.392],
    roundedEdge(346,689-tail,19,-.71,-14,pose,null,1.33)]);
  return item;
}
function reelCard(key,seconds,stamp,caption=null,gloss=0,captionAlpha=1){
  const w=350,h=612,tail=caption?81:0;
  return buffer(w,h+tail,()=>{
    box(1,1,w-2,h+tail-2,26,fade(0,0,w,h,'#72757c','#28282b','#111215','#35373b'),'#888f9a',1.861);
    fitPlate(key,seconds,8,8,334,594,20);
    if(tail&&captionAlpha>0)alpha(captionAlpha,()=>setType(caption,175,h+62,69,319,WH,700,'center',-.94));
    if(gloss>0&&gloss<1)cut(3,3,w-6,h+tail-6,24,()=>{
      group(-168+738*gloss,306,1,-19,()=>box(-83,-498,166,996,0,
        fade(-83,0,83,0,'#fff0','#ffffff49','#ffffff09','#fff0')));
    });
  },'clip-'+stamp);
}
// The first edit opens, then physically separates from its alternative cuts.
// Use a common media clock even while cards are hidden inside the stack.
function landingCue(row,id){
  if(!Number.isInteger(row.landFrame))return null;
  const finish=shots[id+1]?.frame??Math.round(30*D.end);
  return (row.landFrame-row.frame)/(finish-row.frame);
}
// Carry the whole deck through the full-to-split cut. The same vertices
// project to the same screen pixels even as the art camera changes.
function relayDeck(id){
  const previous=shots[id],after=shots[id+1];
  return previous?.items?.length===5&&(previous.lead??2)===2&&
    Number.isInteger(previous.landFrame)&&Number.isInteger(after?.landFrame)&&
    (after.frame-previous.frame)>=90&&((shots[id+2]?.frame??30*D.end)-after.frame)>=96&&
    matchFan(id,1);
}
function relayBridge(pose,i,factor,view){
  if(factor<=0)return pose;
  const side=i-2,layer=Math.abs(side);
  const base=rig(side*192,layer*2,-48*layer,.503,2.7*layer,side*7.4,side*2.87);
  return (a,b,d=0)=>{
    const [x,y,z]=base(a,b,d);
    const g=1-z/eye;
    const screen=[(x+g*(540-view.x))/view.scale,
      (y+g*(765-view.y+(view.focus-960)*view.scale))/view.scale,z];
    return factor>=1?screen:rmix(pose(a,b,d),screen,factor);
  };
}
function fanShot(row,id,t,u){
  const n=row.items.length,split=n>3,cols=split?3:n;
  const full=motion.full,z=full?1:.71,center=full?1169:945;
  const beat=landingCue(row,id),sync=beat!==null;
  const dur=((shots[id+1]?.frame??Math.round(30*D.end))-row.frame)/30;
  const sweep=sync?Math.min(.409/dur,.417*beat):.194;
  const step=sync?Math.min(.074/dur,.0127):.046;
  const v=sync?norm(u,beat-1.33*sweep,beat+.012):norm(u,.194,.387),prepare=smooth(v);
  const incoming=matchFan(id,-1),outgoing=matchFan(id,1);
  const intro=norm(u,0,incoming?(sync?.065:.12):.181),ready=smooth(intro);
  const carry=outgoing&&relayDeck(id);
  const transfer=outgoing?norm(u,carry?.919:sync?.941:.874,1):0,exit=smooth(transfer);
  const raise=incoming?smooth(norm(intro,sync?.536:.598,.969)):1;
  const f=sync?norm(u,beat-sweep,beat+.058):norm(u,.234,.593),unfold=smooth(f);
  const title=sync?norm(u,beat-.106,beat-.027):norm(u,.24,.388);
  const clock=(row.trim||0)+Math.max(0,t-row.frame/30);
  const hero=row.lead??Math.floor((n-1)/2);
  room(540,center+439*z,.67*raise*(1-exit));
  grid(t,(.123+.455*unfold)*raise*(1-exit));
  group(540,center,z,0,()=>{
    if(title<1)group(0,-496-38*(1-ready)-49*smooth(title),1,0,()=>{
      setType(row.title,0,0,82,934,WH,700,'center',-2.091);
    },(1-smooth(title))*raise);
    const picked=smooth(sync?norm(u,beat-.022,beat+.036):norm(u,.359,.499))*(1-smooth(norm(transfer,0,.452)));
    if(picked>0)group(0,-538+42*(1-picked),1,0,()=>{
      setType(row.result,0,0,70,889,WH,700,'center',-1.49);
    },picked);
    const faces=[];
    for(let i=0;i<n;i++){
      const main=i===hero;
      const at=main?0:i<hero?hero-i:i;
      // Keep a single cover through the spoken setup. Follow the stagger
      // through the count word without changing any source video clock.
      const order=at*(1+.121*Math.sin(4.1*at));
      const finishAt=sync?beat-.009+step*order:.41+.046*at+(at===n-1?.107:at===2?.022:at===1?.003:0);
      const takeoff=sync?beat-sweep+step*.769*order:main?.207:.189+.046*at;
      const phase=norm(u,takeoff,finishAt);
      if(!main&&!phase)continue;
      const settle=ringDown(u-finishAt,12.87+at*.76,33.7-at*2.27);
      const arc=Math.sin(PI*phase),p=smooth(phase);
      // A separate release, roll and recovery for each physical copy.
      // The short rear toss is faster than the outside sheet rounding it.
      const twistTrail=sync?ringDown(u-finishAt,6.27+at*.81,12.75+2.31*Math.cos(i*2.28)):0;
      const overtake=sync?Math.sin(PI*norm(phase,.12+.055*i,.954)):0;
      const passBack=sync?Math.sin(PI*norm(u,finishAt,.946)):0;
      const sweepDown=passBack*Math.sin(6.8*(u-finishAt)+1.867*at);
      const preHint=sync&&main?smooth(norm(u,beat-.245,beat-.167))*(1-smooth(norm(u,beat-.162,beat-.086))):0;
      const low=i>=cols,side=low?i-cols-(n-cols-1)/2:i-(cols-1)/2;
      const scroll=main?1:phase;
      const direction=side?Math.sign(side):(i%2?-1:1);
      const x=(sync?329:337)*side*p+(main?(sync?26:64):81)*arc*direction-117*(1-ready)+13*settle;
      const y=87+(split?(low?303:-278):-77)*p+139*(1-ready)-36*arc+9*settle;
      const frontPage=main?(sync?.204:.187)*smooth(norm(intro,.322,.926))*(sync?1-prepare:1-smooth(norm(u,.173,.311))):0;
      const lean=sync?Math.sin(PI*norm(u,.085,beat-.03)):0;
      const scale=1.117+.173*ready-.32*prepare-.199*p-.057*arc+.017*settle+frontPage+.013*lean+.061*preHint;
      const yaw=main?27*(1-ready)-9*Math.sin(PI*v)+6*arc-8.57*lean:
        direction*((42+7*(i%2))*(1-.59*p-.41*smooth(norm(phase,.283,.812)))+6*arc);
      const from=incoming&&main?smooth(intro):1;
      const finish=main?exit:smooth(norm(transfer,.14-.02*at,1-.037*at));
      const run=from*(carry?1:1-finish);
      const when=(carry?.391:1)*Math.sin(PI*finish);
      const zed=main?31*(1-p):-23-232*(1-p)*(1+at*.118);
      // Glide across the lower row after the last turnover. The lead
      // is tangent to the incoming and outgoing paths at each join.
      const follow=smooth(norm(u,sync?beat:.403,.776)),rollOff=smooth(norm(u,.779,sync?.932:.873));
      const drift=follow*(1-rollOff);
      const drive=Math.sin(PI*norm(u,sync?beat+.049:.536,sync?.931:.877));
      const pass=Math.sin(PI*norm(u,.472+.062*at,.733+.033*at));
      const coast=Math.sin(TAU*norm(u,.509,.89));
      const centerX=(x-(sync?18:27)*drive+13*drift+19*coast+12*twistTrail*direction-9*side*passBack)*run+(main?-83:61*direction)*when;
      const centerY=(756-14*(1-from)-center)*(1-run)+(y-18*drive+17*drift+8*pass*direction-14*coast+(low?-9:-8)*passBack-(low?16:3)*sweepDown+(low?39:-51)*overtake+9*twistTrail+4*sweepDown)*run+99*when;
      const tz=(zed+33*pass+35*drive-18*drift-79*side*drive+14*coast+119*sweepDown+52*twistTrail+overtake*(main?-36:(i%2?-52:141)))*run+(main?88:-173)*when-(main?0:48*finish);
      const over=Math.sin(PI*norm(phase,.283+.018*at,.979))**2;
      const peel=main?0:direction*(i%2?-31:26)*over+direction*(4+1.47*at)*settle;
      const twist=(yaw+peel-side*5.17*p-9.82*drive+2.73*drift+6.54*pass*direction+3.59*coast+8.4*direction*twistTrail+4.12*sweepDown+overtake*(at%2?11:-11))*run+when*(main?-15:53*direction);
      const track=rig(centerX,centerY,tz,
        (.554+.058*(1-from))*(1-run)+scale*run,(9*(1-ready)+(main?9:-19)*arc+4*settle+4.83*coast-2.5*drive+8*twistTrail-4.34*sweepDown+overtake*(i%2?-16:13))*run+11*when,
        twist,(-4.111*(1-intro)-(main?8:13+2*(at%2))*arc*direction-2.95*settle-.726*side*p+3.126*direction*twistTrail+1.722*sweepDown)*run+4.86*direction*when);
      const pose=carry?relayBridge(track,i,finish,{x:540,y:center,scale:z,focus:960}):track;
      const front=Math.cos(rad(twist))>0;
      const src=reelCard(row.items[i][0],clock,id+'-'+i,row.items[i][1],norm(u,.402+.082*at,.621+.061*at),
        incoming&&shots[id-1].captionY!=null?smooth(norm(t-row.frame/30,.204,.308)):1);
      if(incoming&&main&&shots[id-1].captionY!=null&&t-row.frame/30<.279){
        faces.push(bridgeFinish(shots[id-1],clock,t-row.frame/30,center,pose,src));
        continue;
      }
      const back=fixed('fan-back',350,693,()=>{
        box(2,2,346,689,25,fade(0,0,0,693,'#4d515a','#101117','#282930'),'#9196a1',3);
        for(let j=0;j<14;j++)for(const x of [34,315])box(x-10,j*46+27,20,31,4,'#0a0b0f');
        shape('M127 254 L127 418 L249 336 Z','#55565f');
      });
      const show=main?1:smooth(norm(phase,.015,.13))*(carry?1:1-smooth(norm(finish,.659,.963)));
      const rect=front?pose:((a,b)=>pose(-a,b,-18));
      const base=y+304*scale;
      floorShade(x+31*arc,base+27,113*scale,22*scale,.539*show*run*(carry?1-finish:1));
      faces.push([front?src:back,plane3(350,693,rect),1,-1.33+3.54*scroll+.3*pass,.067+.068*pass,show]);
      if(show>.995)faces.push(roundedEdge(345,688,22,-.43,-17.87,pose,null,1.21));
    }
    solid(faces,0,0);
  });
}

// Preserve the five media clocks and anchor the first cover at the
// preceding shot's exit. Keep all covers equal until results are known.
// Bank and crop them into a named queue beside the shared caption.
// Time the visible counter to a spoken destination. The first lift is
// always the first item on the left. Every following cover owns one tick.
function receiptClock(row,id,u,count){
  const beat=landingCue(row,id);
  if(beat===null)return null;
  // Reserve the first count for the spoken action. The final count
  // still belongs to the named destination.
  const span=.114,step=span/(count-1),start=beat-span;
  const seen=Math.min(count,Math.max(0,Math.floor((u-start)/step+1e-7)+1));
  const first=norm(u,start-.043,start);
  const tick=i=>{
    const at=i===count-1?beat:start+i*step;
    const pulse=smooth(norm(u,at-.038,at))*(1-smooth(norm(u,at,at+.049)));
    return {at,pulse,glint:norm(u,at-.041,at+.055)};
  };
  return {beat,seen,tick,first,mark:norm(u,beat-.014,beat+.013)};
}
function batchCards(row,prev,id,u,play,x,y,clock=null){
  const count=prev.items.length,view=motion.viewport;
  const carry=relayDeck(id-1);
  const lead=prev.lead??Math.floor((count-1)/2);
  const all=[],dock=smooth(norm(u,0,.174)),launch=norm(u,.024,.266);
  const step=Math.min(299,1021/count),span=Math.min(.719,(step-19)/350);
  const shotLen=((shots[id+1]?.frame??D.end*30)-row.frame)/30;
  const frontTime=Math.max(0,Math.min(play,(row.trim||0)+shotLen*.541));
  for(let i=0;i<count;i++){
    const [key,name]=prev.items[i],primary=lead===i;
    const index=i<lead?lead-1-i:i-lead-1;
    const side=i-(count-1)*.5,dir=i<lead?-1:1;
    // Let each outer label clear the card in front before the spoken agent lands.
    const leadTime=.029+.049*index+(dir===1?.021:0);
    const duration=.206+.018*(i%2)+.019*index;
    const phase=primary?norm(u,0,.238):norm(u,leadTime,leadTime+duration);
    if(!carry&&!phase&&!primary)continue;
    const come=smooth(phase),throwing=Math.sin(PI*phase);
    const bounce=ringDown(u-(primary?.231:leadTime+duration-.006),23+i,56-1.17*i);
    const receipt=clock?.tick(i),pulse=receipt?.pulse||0;
    // The last stamp has a short hold of its own. The following fold
    // compresses slightly so it cannot overtake the caption window.
    const stagger=(clock?.0091:.019)*i+(clock?Math.max(0,clock.beat-.474)+.032:0);
    const endpoint=clock?.548:.619;
    const flip=norm(u,.474+stagger,endpoint+stagger);
    const roll=smooth(flip),arc=Math.sin(PI*roll);
    const impact=ringDown(u-endpoint-stagger,17.51+1.86*i,43.17+.47*i);
    const settle=norm(u,.61,.814);
    const unit=lerp(primary?.554/view.scale:span*.693,span,come);
    const opening=primary?lerp(view.focus+(756-view.y)/view.scale,1021,dock):1021;
    const px=lerp(540+side*step*come+dir*(21*throwing+5.6*bounce),235,roll)-31*arc+6*impact;
    const py=-41*pulse+lerp(opening+(primary?-81:dir*(42+25*i))*throwing+8*bounce,
                   1059+Math.min(171,668/count)*side,roll)+17*arc*side+13*impact;
    const coast=clock?Math.sin(PI*norm(u,.062,.568))*(1-roll):0;
    const bank=coast*(1-.56*pulse);
    const z=86*pulse-11*side*side*coast+(primary?21*throwing-55*arc:-238*(1-come)+31*throwing+arc*(41-34*i));
    const rx=11*pulse-(primary?8:23+i*2)*throwing+4*bounce+arc*13*dir+4*impact;
    const ry=-5*side*bank+(primary?0:-(54+11*index)*dir*(1-come))+dir*14*throwing+6*bounce-39*arc+5*impact;
    const rz=-(3+i*1.79)*dir*throwing-1.66*bounce+dir*6*arc-.96*impact;
    const shown=primary||carry?1:smooth(norm(phase,.058,.236));
    // The same printed cover remains visible during the bank. Crop the
    // playing frame toward a square first, then unfold the label beside it.
    const back=roll>.5;
    const scale=lerp(unit,1,roll);
    const slide=carry?smooth(norm(u,.003+.009*Math.max(0,index),.212+.012*index+(dir>0?.019:0))):1;
    // Let the inner covers clear the outer faces in screen space. Delay
    // the back two by a few frames and let their light travel to rest.
    const coastOn=carry?Math.sin(PI*norm(u,.01+.013*index,.242+.027*index)):0;
    const yieldBack=coastOn*(primary?0:side);
    const lift=carry&&u<.35?Math.sin(PI*norm(u,0,.35)):0;
    const route=carry?1-smooth(norm(u,.19,.365)):0;
    const travelX=lerp(px-540,step*side,route);
    const travelY=lerp(py-960,61+coastOn*((i%2?19:-26)+side*13),route);
    const track=rig(travelX+yieldBack*6,travelY-33*lift,z+lift*31,lerp(scale,span,route),
      rx*(1-.72*route)-3.7*coastOn,ry*(1-.64*route)*slide+4.1*yieldBack,rz*(1-.52*route)-1.8*yieldBack);
    const pose=carry?relayBridge(track,i,1-slide,view):track;
    const tall=Math.min(138,555/count);
    const h=lerp(693,Math.max(98,tall),smooth(norm(flip,.014,.942)));
    const edge=plane3(350,h,pose);
    const glint=carry&&u<.367?norm(u,.032+i*.027,.217+i*.029):receipt?receipt.glint:norm(u,.177+i*.038,.337+i*.039);
    const face=flip<=0?reelCard(key,frontTime,id+'-queue-'+i,name,glint):buffer(350,Math.round(h),()=>{
      const H=Math.round(h),seal=smooth(norm(flip,.401,.941));
      const border=lerp(26,18,roll);
      const tx=lerp(175,119,seal);
      const ty=lerp(H-24,H*.65,seal);
      const left=8+4*roll,top=8+4*roll;
      const tile=lerp(334,87,seal),slot=lerp(H-99,H-24,seal);
      box(1,1,348,H-2,border,fade(0,0,350,H,'#4b505c','#23262e','#111215','#232831'),'#686e79',2.2);
      fitPlate(key,frontTime,left,top,tile,Math.max(12,slot),border*.7);
      const fold=smooth(norm(flip,.357,.653));
      const alphaName=1-smooth(norm(flip,.193,.401))+smooth(norm(flip,.762,.952));
      if(alphaName>0)alpha(alphaName,()=>{
        setType(name,tx,ty,lerp(57,51,fold),lerp(311,214,fold),WH,back?600:700,back?'left':'center',-.94);
      });
      const lit=Math.sin(PI*norm(u,.633+i*.019,.728+.019*i));
      if(lit>0)alpha(lit,()=>box(4,3,342,H-7,17,null,'#8eb4df',3.6));
    },'queue-receipt-'+i);
    const header=edge;
    all.push([face,header,1,-1.247+3.211*(back?settle:glint),back?.086:.154,shown]);
    if(receipt){
      const on=Number(i<clock.displayed)*(1-smooth(norm(flip,.206,.539)));
      if(on>0){
        const seal=buffer(130,130,()=>{
          dot(65,65,58,'#136641','#a4ffc8',6);
          check(65,64,28,1,'#f4fffa',13);
        },'upload-received-'+i);
        const extent=116*(.78+.22*on+.105*Math.sin(PI*norm(u,receipt.at,receipt.at+.036)));
        const raised=(a,b)=>pose(87+a,88-h/2+b,5);
        all.push([seal,plane3(extent,extent,raised),1,-1,.079,on*shown]);
      }
    }
    if(shown>.988)all.push(roundedEdge(345,h-4,Math.min(21,tall*.181),-.41,-7.63,pose,null,1.66));
  }
  if(all.length)solid(all);
}
// A win is the same plate the camera followed in the sort. Expand its
// square crop to the original reel and keep its playback clock running.
// Expand the exact winning center crop into a live portrait. Its title
// comes from the row. The media clock is shared through the handoff.
function phoneCover(row,play,height,header,key,v=1,dim=0){
  const W=350,tail=height+header;
  const amount=smooth(norm(v,.082,.742));
  const edge=.12+7.88*amount;
  const radius=lerp(51,34,amount);
  return buffer(W,Math.max(1,Math.round(tail)),()=>{
    box(.5,.5,W-1,tail-1,radius,fade(3,0,W,tail,'#dde0e7','#5b606e','#d4d7df','#6c7481'),'#eceef3',1);
    cut(edge,edge,350-2*edge,tail-2*edge,radius-edge,()=>{
      box(0,0,350,tail,0,'#f9f8f5');
      fitPlate(row.media,play,edge,edge+header,350-2*edge,height-edge*2,Math.max(0,(1-amount)*45));
      if(dim>0)alpha(dim,()=>box(0,header,350,height,2,'#07080c'));
      if(header>8){
        alpha(smooth(norm(header,13,74)),()=>{
          box(138,14,74,10,6,'#15151a');
          setType(row.label,175,header-9,46,235,'#141518',700,'center',-.94);
          segment(45,header-42,32,header-30,'#242528',4);
          segment(32,header-30,45,header-18,'#242528',4);
          for(let i=0;i<3;i++)dot(299+i*9,header-29,2.58,'#36393e');
        });
      }
      if(amount>0)alpha(amount,()=>box(132,tail-22,86,5,3,'#fffc'));
    });
  },key);
}
function awardFrame(row,id,t,u,play,body){
  const prior=shots[id-1];
  const a=norm(u,0,.242),v=smooth(a),pop=Math.sin(PI*v),linger=1-smooth(norm(a,.131,.71));
  const size=.958+.064;
  const large=motion.full&&prior.checkAfter;
  const badge=large?124:84;
  const x0=540+(24+badge/2-482.5)*size;
  const y0=(large?746:667)+(5-prior.items.length)*29+badge/2+22+(prior.checkAfter?(large?187:143)*prior.chosen:0);
  const from=badge*size;
  if(linger>0)alpha(linger,()=>rankShot(prior,id-1,row.frame/30-1/30,1,true));
  const timed=prior.checkAfter&&row.outcome;
  const s=timed?(large?1.425:1.146):1.014;
  const w=lerp(from,350*s,v);
  const h=lerp(from,612*s,v);
  const label=81*s*smooth(norm(v,.285,.735));
  const x=lerp(x0,timed?514:540,v)+79*pop,y=lerp(y0,timed?(large?1090:904):1016,v)+(timed?21:72)*pop-label*.11*(1-v);
  const pose=rig(x-540,y-960,99*pop,1,-9*pop,27*pop,4.6*pop);
  const skin=v>=.998?body:buffer(350,693,()=>{
    const px=350/w,H=h*px,T=label*px;
    const slide=timed?phoneCover(row,play,H,T,'badge-phone',v):buffer(350,Math.max(1,Math.round(H+T)),()=>{
      const r=lerp(49,26,v),edge=Math.max(.5,v*8);
      box(1,1,348,H+T-2,r,fade(0,0,350,693,'#72757c','#28282b','#111215','#35373b'),'#adb2ba',2);
      fitPlate(row.media,play,edge,edge,350-2*edge,H-edge*2,r-4);
      if(T>43)setType(row.label,175,H+53,51,311,WH,700,'center',-.94);
    },'badge-to-feed');
    c.drawImage(slide,0,0,350,693);
  },'feed-strip');
  const points=plane3(w,h+label,pose);
  solid([[skin,points,1,2.891*a-1,.186],
    roundedEdge(w-5,h+label-5,lerp(11,timed?39:23,v),-.2,-7-18*v,pose,null,1.92)]);
  if(timed){
    const shift=smooth(norm(a,.348,.876));
    const tap=norm(a,0,.112);
    const dx=lerp(x+(large?160:139)-x0+132*v,846,shift),dy=lerp(y+13+201*v,large?1438:1196,shift);
    cursor(dx,dy,1.17-.161*Math.sin(PI*(23/48+25/48*tap)),23/48+25/48*tap,-1-3*shift);
  }
}
// Show a caption and a keyword routing rule without simulating delivery.
function publishShot(row,id,t,u){
  const match=matchFan(id-1,1),prev=shots[id-1];
  const clock=match?receiptClock(row,id,u,prev.items.length):null;
  if(clock){
    // All shutter samples must use the same number of visible stamps.
    const center=Math.abs(t-motion.time)<.017?motion.time:t;
    const cue=norm(center,row.frame/30,shots[id+1]?shots[id+1].frame/30:D.end);
    clock.displayed=receiptClock(row,id,cue,prev.items.length).seen;
  }
  const open=norm(u,0,match?.242:.279),move=smooth(open);
  const arrive=clock?norm(u,.621,.669):match?norm(u,.561,.653):norm(u,.126,.42);
  const s=clock?norm(u,.696,.738):match?norm(u,.639,.697):norm(u,.385,.579);
  const drop=clock?norm(u,.74,.814):match?norm(u,.668,.798):norm(u,.564,.818);
  const focus=norm(u,match?.852:.742,match?.933:.897);
  const done=ringDown(u-(match?.814:.821),9.6,35);
  const start=row.frame/30,play=(row.trim||0)+t-start;
  const plate=match?null:reelCard(row.media,play,id+'-post',row.label||null,norm(u,.134,.482));
  const dock=match?smooth(norm(u,0,.163)):1;
  const view=motion.viewport;
  const join=Math.sin(PI*open);
  const x=540-311*move;
  const heading=buffer(943,141,()=>{
    box(2,2,939,137,19,fade(0,0,0,141,'#28282c','#16161a'),'#4a4e56',3);
    paintIcon(row.icon,91,71,87,87,WH);
    setType(row.title,167,94,74,clock?457:match?504:726,WH,700);
    if(match&&u>.096){
      const count=prev.items.length;
      // Keep every subframe on the same printed count. The card lift is continuous.
      const center=Math.abs(t-motion.time)<.017?motion.time:t;
      const cue=norm(center,row.frame/30,shots[id+1]?shots[id+1].frame/30:D.end);
      const seen=clock?clock.displayed:Math.min(count,1+Math.max(0,Math.floor((cue-.174)/.047)+1));
      const k=clock?smooth(norm(u,.209,.31)):smooth(norm(u,.119,.231));
      if(k)group(897+19*(1-k),92-4*ringDown(u-(clock?.beat??.323),15,38),1,0,()=>{
        const f=seen===count;
        setType(clock?seen+'/'+count:seen+' / '+count,0,clock?5:0,clock?82:60,clock?196:172,f?'#a3f3c5':clock?'#f7f7fc':'#c0c0c8',clock?700:600,'right');
        if(f)check(clock?-189:-158,-19,clock?31:24,cubic(clock?clock.mark:norm(u,.334,.383)),'#77edaa',clock?10:8);
      },k);
    }
  },'post-head-'+id);
  if(open>0)heldPlate('post-head',heading,540,605-192*(1-move),1,-64*(1-move),-4*join,.31,3,move);
  const y=lerp(view.focus+(756-view.y)/view.scale,998+65*move,dock);
  const magnify=lerp(.554/view.scale,.918+(row.label?.064:.237)*move+.092*join,dock);
  if(match)batchCards(row,prev,id,u,play,x,y,clock);
  else heldPlate('posted',plate,x,y,magnify,-7*join,28*join+6*move,-2.1*join-2.7*move,-1+2.62*open,1,22,25,join);
  if(arrive<=0)return;
  let latch=null;
  const title=buffer(565,402,()=>{
    mac(565,402,'Caption',{bar:71,bg:'#16161d',r:18});
    const lines=fitLines(row.body,492,53,500);
    let letters=Math.ceil(cubic(norm(u,clock?.62:match?.558:.269,clock?.674:match?.669:.616))*lines.join('').length);
    for(let i=0;i<lines.length;i++){
      const y=(match&&lines.length===2?174:146)+i*(match&&lines.length===2?79:62);
      const line=lines[i].slice(0,Math.max(0,letters));
      const read=line.indexOf(row.trigger);
      if(read!==-1&&s>0){
        const x=36+measure(line.slice(0,read),53,500,SANS,-.616);
        const w=measure(row.trigger,53,500,SANS,-.616);
        box(x-3,y-44,(w+9)*smooth(s),57,2,'#144683');
        if(match&&w<302&&arrive>=1)latch=[742-282.5+x+w*.5,922-201+y-18,w];
      }
      setType(line,36,y,53,508,WH,500,'left',-.616);
      letters-=lines[i].length;
    }
  },'rule-body-'+id);
  heldPlate('rule-head',title,742+692*(1-cubic(arrive)),922,1,8*(1-arrive),-23*(1-cubic(arrive)),.291,2.263*arrive-1,smooth(arrive));
  if(!drop)return;
  const direct=!!(match&&latch&&row.body.trimEnd().endsWith(row.trigger)&&latch[1]<=998);
  const copy=direct?norm(u,clock?.744:.701,clock?.829:.863):norm(u,clock?.744:.714,clock?.857:.900);
  const k=smooth(drop);
  const tray=buffer(565,239,()=>{
    if(direct){
      // Keep the left side free until the copied word is below the header.
      box(1,1,563,237,19,fade(0,0,0,232,'#25262f','#14151a'),'#41424b',3);
      segment(22,86,543,86,'#43444d',2);
      const appear=smooth(norm(copy,clock?.592:.713,clock?.756:.871));
      if(appear>0)alpha(appear,()=>{
        setType(row.result,538,65,53,312,WH,600,'right');
      });
    }else mac(565,239,row.result,{bar:67,bg:'#14151a'});
    const q=direct?smooth(norm(copy,.939,1)):latch?smooth(norm(copy,.836,.983)):smooth(norm(drop,.231,.747));
    if(q>0)group(31,175+(direct?0:46*(1-cubic(q))),1,0,()=>{
      if(direct){
        box(-8,-58,240,73,8,fade(-8,-54,9,15,'#2464b8','#0d3b77'),'#78aef1',2.6);
        setType(row.trigger,112,-1,57,224,WH,600,'center');
      }else setType(row.trigger,0,0,57,224,'#83baff',700);
      if(focus>0){
        segment(245,-17,245+60*smooth(focus),-17,WH,4);
        if(focus>.67)group(305,-17,1,0,()=>shape('M0 0 L-21 -13 L-21 13 Z',WH));
      }
      if(focus>0)alpha(cubic(focus),()=>setType(row.file,334,22*(1-cubic(focus)),55,181,WH,700));
    },q);
  },'rule-result-'+id);
  const flap=rig(match?190:202,match?189:186,-19,match?1.067:1,-92*(1-k)+7*done,2.3*(1-k),-.51);
  const pose=(a,b,d=0)=>flap(a,b+119,d);
  solid([[tray,plane3(565,239,pose),1,-1+2.68*drop,.24,k],
         roundedEdge(560,234,17,-1,-14,pose,null,1.2)]);
  // Repeat the highlighted word on a separate printed tab. The highlight
  // stays readable in the caption while the tab travels to the rule.
  // A keyword at the end of the last line has a clear route down.
  // Lift a second printing from its exact center. Preserve its face through
  // the whole arc. The destination uses this same 240 by 73 label.
  if(direct&&copy>0&&copy<1){
    const [sx,sy,length]=latch,arc=Math.sin(PI*copy);
    const [dx,dy]=project3(pose(-139.5,34,1.2));
    const vx=smooth(norm(copy,.244,.948)),vy=smooth(norm(copy,.007,.799));
    const x=lerp(sx,540+dx,vx)+29*Math.sin(PI*norm(copy,0,.69))-17*Math.sin(PI*vx);
    const y=lerp(sy,960+dy,vy)+29*arc*(1-vy);
    const size=lerp(Math.min(1.101,(length+9)/240),1.059,vy)+.087*arc;
    const tilt=11*arc-6*Math.sin(TAU*copy)+7*done*vy;
    const yaw=-22*arc+3*Math.sin(TAU*copy)+2.3*(1-k)*vy;
    const roll=.291*(1-vy)-.51*vy-8.5*Math.sin(TAU*copy)*arc;
    const label=buffer(240,73,()=>{
      box(1,1,238,71,8,fade(0,0,17,73,'#2464b8','#0d3b77'),'#78aef1',2.6);
      setType(row.trigger,120,57,57,224,WH,600,'center');
    },'trigger-direct-'+id);
    heldPlate('captured',label,x,y,size,tilt,yaw,roll,-1.137+copy*2.79,
      smooth(norm(copy,0,.069))*(1-smooth(norm(copy,.967,1))),6,8,.071+.684*arc);
  }else if(latch&&copy>0&&copy<1){
    const [sx,sy,length]=latch,v=smooth(copy),arc=Math.sin(PI*copy);
    const w0=Math.min(302,length+16),w1=Math.min(224,measure(row.trigger,57,700,SANS,-.81));
    const pts=pose(-282.5+31+w1*.5,175-20-119.5,2);
    const [dx,dy]=project3(pts);
    // Fold the copy on the original baseline. The narrow edge can
    // travel down the outside margin without crossing the caption.
    const peel=smooth(norm(copy,.009,.207));
    const out=smooth(norm(copy,.171,.364)),across=smooth(norm(copy,.673,.887));
    const unfold=smooth(norm(copy,.833,.992)),flat=peel*(1-unfold);
    const slide=smooth(norm(copy,.372,.662)),rail=1050;
    const x=lerp(lerp(sx,rail,out),540+dx,across);
    const y=lerp(sy,960+dy,slide)-2.5*arc;
    const skin=buffer(304,73,()=>{
      box(1,1,302,71,8,fade(0,0,16,72,'#2464b8','#0d3b77'),'#78aef1',2.6);
      setType(row.trigger,152,54,58,283,WH,600,'center');
    },'trigger-tab-'+id);
    const w=(lerp(w0,w1+16,v)+14*arc)/304;
    heldPlate('trigger',skin,x,y,w,2.4*arc,(Math.atan2(eye,x-540)*180/PI-3.349)*flat,-1.1*arc,-1+2.63*copy,
      smooth(norm(copy,0,.09))*(1-smooth(norm(copy,.894,1))),7,8,arc);
  }
}
// A feed opens out into a moving graph. All points live in one seeded
// coordinate system. No destination is implied beyond the three named marks.
// Nodes describe circulation, not counts of people, posts, likes or views.
let routeCache;
function routeMotifs(){
  if(routeCache)return routeCache;
  return routeCache=Array.from({length:21},(_,i)=>{
  const s=i*1001+1972,az=i*2.399963;
  const x=(i%2?-1:1)*Math.cos(az)*619+(rand(s)-.51)*391;
  const y=Math.sin(az)*639+(rand(s+1)-.45)*304;
  const z=i%6===0?264+rand(s+2)*833:1119+rand(s+2)*1256;
  const nodes=Array.from({length:9+Math.floor(5*rand(s+4))},(_,j)=>{
    const pin=s+23*j,a=TAU*rand(pin+5),d=j===0?0:96+rand(pin+33)*273;
    return {x:x+Math.cos(a)*d,y:y+Math.sin(a)*d,z:z+d*(rand(pin+2)-.51)*1.22,
            kind:Math.floor(rand(pin+3)*5),r:(j?11:31)+rand(pin+4)*9,
            prev:j>2&&rand(pin+7)<.443?Math.floor(rand(pin+6)*j):0};
  });
  return {x,y,z,nodes,red:rand(s+9)>.71};
}).sort((a,b)=>b.z-a.z);
}
function routeGem(i){
  return fixed('route-badge-'+i,100,100,()=>{
    const ink='#142024',paint=['#00e66e','#ff725f','#fbd648','#3de6d2','#68b4ff'][i];
    dot(50,50,46,ink,'#111',3);dot(50,50,44,paint);
    if(!i){
      shape('M21 33H79V68H21Z M23 34L50 54L78 34',null,ink,6.5);
    }else if(i===1){
      shape('M38 25L77 50L38 74Z',ink);
    }else if(i===2){
      shape('M25 30H75V63H52L38 75V63H25Z',ink);
      for(let i=0;i<3;i++)dot(37+13*i,47,4,paint);
    }else if(i===3){
      shape('M20 46L80 22L62 78L48 56L20 46Z M48 56L70 33',ink);
      segment(43,53,70,32,paint,4);
    }else{
      segment(28,50,65,28,ink,6);segment(28,50,65,72,ink,6);
      for(const [a,b] of [[28,50],[65,28],[65,72]])dot(a,b,10,ink);
    }
  });
}
function connectionField(u,sourceX,sourceY,compact){
  if(u<=.363)return;
  const start=norm(u,.363,.527),swell=smooth(start),phase=norm(u,.363,1);
  const zoom=smooth(norm(phase,.023,.555))*.851+.149*phase;
  const sweep=Math.sin(PI*zoom),roll=-.177+.296*zoom;
  const eye=751*zoom,pan=(1-zoom)*-363+81*sweep,rise=162*(1-zoom)-104*sweep;
  const ox=compact?612:548,oy=compact?935:941;
  const C=Math.cos(roll),S=Math.sin(roll);
  const intensity=swell*(compact?.371-.345*smooth(norm(phase,.249,.663)):.628-.42*smooth(norm(phase,.328,.788)));
  function project(o){
    const z=o.z-eye, x=o.x-pan, y=o.y-rise;
    const k=827/Math.max(90,z);
    return [ox+k*(C*x-S*y),oy+k*(S*x+C*y),k,smooth(norm(z,123,348))*(1-.671*smooth(norm(z,662,2060)))];
  }
  alpha(intensity,()=>{
    for(const row of routeMotifs()){
      const points=row.nodes.map(project);
      const [x0,y0,k0,d0]=points[0];
      if(d0<=.002||Math.abs(x0-540)>1571||Math.abs(y0-960)>1746)continue;
      const parent=c.globalAlpha;
      c.beginPath();
      for(const [j,q] of row.nodes.entries()){
        if(j===0)continue;
        const [a,b]=points[q.prev], [x,y,k,d]=points[j];if(d===0)continue;
        c.moveTo(a,b);c.lineTo(x,y);
      }
      c.lineWidth=Math.min(3.72,Math.max(1.22,k0*1.51));
      c.strokeStyle=row.red?'#e8745a':'#d9dde3';
      c.globalAlpha=parent*d0*.617;c.stroke();
      for(const [j,o] of row.nodes.entries()){
        const [x,y,k,d]=points[j],r=k*o.r;
        if(!d||x<-r||y<236-r||x>1080+r||y>1638+r)continue;
        c.globalAlpha=parent*d;
        c.drawImage(routeGem(o.kind),x-r,y-r,2*r,2*r);
      }
      c.globalAlpha=parent;
    }
    // Let a few close nodes sweep past the outer edges of the phone.
    // Keep them out of the destination names, then clear the background.
    if(compact&&phase<.61){
      for(let i=0;i<5;i++){
        const f=norm(phase,.005+.045*i,.304+.058*i);
        if(!f||f===1)continue;
        const left=i%3===0;
        const v=f*f,k=.49+v*2.84;
        const thumb=routeGem([1,3,2,0,1][i]);
        const x=left?181-441*v:786+573*v;
        const y=636+i*148+(i%2?1:-1)*209*v;
        put(thumb,x,y,68*k/thumb.width,33*f,Math.sin(PI*f)*.752,2+18*v);
      }
    }
    if(compact)for(let i=0;i<3;i++){
      const y=690+267*i;
      box(671,y-91,427,182,2,fade(671,y-91,671,y+91,'#10101000','#101010d5','#101010e4','#101010c4','#10101000'));
    }
    else box(0,1347,1080,155,1,fade(0,1347,0,1502,'#10101000','#101010d4','#101010dd','#10101000'));
  });
  for(let i=0;i<3;i++){
    const stage=compact?norm(u,.421+.094*i,.645+.1*i):norm(u,.363+[0,.116,.193][i],.653+[0,.138,.233][i]);
    if(!stage)continue;
    const x=compact?626:540+312*(i-1),y=compact?694+267*i:1275;
    const sx=sourceX,sy=sourceY,mx=lerp(sx,x,.627)+(compact?-19:(i-1)*115),my=(sy+y)*.5+(compact?(i-1)*154:-12);
    const path=(a,b,d,t)=>a*(1-t)*(1-t)+2*b*t*(1-t)+d*t*t;
    const ex=v=>path(sx,mx,x,v),ey=v=>path(sy,my,y,v);
    const progress=smooth(norm(stage,.113,.846));
    const strength=smooth(norm(stage,.055,.375))*(1-.395*smooth(norm(stage,.78,1)));
    const pulse=smooth(norm(phase,.82,1));
    alpha(strength,()=>{
      const stroke=(a,v,color,width)=>{
        c.beginPath();c.moveTo(ex(a),ey(a));
        for(let j=1;j<=20;j++){const u=lerp(a,v,j/20);c.lineTo(ex(u),ey(u))}
        c.lineWidth=width;c.strokeStyle=color;c.stroke();
      };
      stroke(0,progress,'#321912',16);stroke(0,progress,'#ff634e',7.4);
      const p=progress===1?pulse:progress;
      if(p>0&&p<1){
        stroke(Math.max(p-.29,0),p,'#ffcdc0',5);
        dot(ex(p),ey(p),8.5,'#ffe7cd');
      }
      const land=norm(stage,.773,1);
      if(land>0&&land<1)alpha(1-land,()=>dot(x,y,85+41*land,null,'#fe9a77',6*(1-land)));
    });
  }
}

// Three paths leave the same feed item. The phone, the labels and the
// links share these coordinates even during a long shutter exposure.
function feedLayout(u){
  const release=norm(u,.388,.634),pan=smooth(release);
  const traverse=norm(u,.452,.738);
  const away=smooth(traverse),bow=Math.sin(PI*release);
  const track=smooth(norm(u,.744,1)),ease=ringDown(u-.733,6.137,14.6);
  const turn=Math.sin(PI*traverse);
  const px=514-275*pan-78*bow+13*track+5*ease;
  const py=886+224*away+20*bow+10*track+4*ease;
  const scale=1.146-.397*pan-.062*turn+.024*track;
  const phone=[px,py,scale,6*bow-2*turn,-18*bow-2.7*pan+1.52*ease,-6*bow+1.4*turn-.87*pan];
  const routes=[];
  for(let i=0;i<3;i++){
    const open=norm(u,[.427,.496,.572][i],[.568,.646,.733][i]);
    const arrive=smooth(open),arc=Math.sin(PI*open);
    const after=ringDown(u-[.568,.646,.733][i],5.362+.821*i,17.3-.514*i);
    const hx=[352,795,755][i]+[421,55,93][i]*(1-away)+[38,27,2][i]*turn;
    const hy=[590,780,1173][i]+[32,165,47][i]*(1-away)+[-18,104,9][i]*turn;
    const x=hx+[-12,13,17][i]*track+8*after;
    const y=hy+[7,-32,-20][i]*track-6*after;
    const r=.862-.135*away+.037*turn+.038*track;
    const origin=[px+62,py-153*scale];
    const target=[x,y];
    const mid=[(origin[0]+x)*.5+[73,45,72][i],(origin[1]+y)*.5+[-77,-111,89][i]];
    const at=p=>origin.map((a,j)=>a*(1-p)**2+mid[j]*(2*p*(1-p))+target[j]*p*p);
    const [dx,dy]=at(arrive);
    const z=(-136*(1-arrive)+127*arc)*(i===1?.93:1)-25*after;
    const sign=i===1?-1:1;
    const rx=25*arc*sign-3.67*turn+3.15*after;
    const ry=sign*(82*(1-arrive)+4*arrive+9*after-4*track);
    const rz=sign*(17.2*arc+5.7*turn-1.23*arrive-3*after);
    const s=lerp(.217,r,arrive)+.153*arc+.022*after;
    const pose=rig((dx-540)*(1-z/eye),(dy-960)*(1-z/eye),z,s*(1-z/eye),rx,ry,rz);
    const name=[x,y+119*r+87+134*(1-arrive)];
    routes.push({pose,name,origin,target,open,arrive,arc,at,r,after});
  }
  return {phone,routes,pan,away,turn,track};
}

// Z runs away from the lens. Resolve the nearest delivery points last,
// with the label plane kept in focus. The small audience nodes are
// abstract marks, separate from the three real destinations.
// Resolve the icons in the same depth plane as their branches. Blend two
// neighboring focus samples so a fast camera pass cannot pop between them.
function routeLens(kind,step){
  const img=routeGem(kind);
  return fixed('network-focus-'+kind+'-'+step,144,144,()=>state(()=>{
    if(step)c.filter='blur('+(step*3.14)+'px)';
    c.drawImage(img,24,24,96,96);
  }));
}
function networkMark(kind,x,y,r,defocus,opacity){
  if(r<1||opacity<.004)return;
  const a=Math.min(5.999,6*defocus);
  const f=Math.floor(a),blend=a-f;
  const b=r*1.5;
  const last=c.globalAlpha;
  if(blend<.985){
    c.globalAlpha=opacity*(1-blend);
    c.drawImage(routeLens(kind,f),x-b,y-b,2*b,2*b);
  }
  if(blend>.015){
    c.globalAlpha=opacity*blend;
    c.drawImage(routeLens(kind,f+1),x-b,y-b,2*b,2*b);
  }
  c.globalAlpha=last;
}
function deliveryMap(u,layout){
  const {away,turn,pan,track,routes}=layout;
  const light=smooth(norm(u,.429,.604))*(.835-.518*smooth(norm(u,.682,.83)));
  if(light<.001)return;
  const roll=-.18+.22*away+.062*track;
  const ca=Math.cos(roll),sa=Math.sin(roll);
  const eyeZ=742-953*away-134*track;
  const ax=363-224*away-125*turn,ay=-69+135*away;
  const sweep=173*(1-away)-241*turn;
  function project(o){
    const depth=o.z-eyeZ;
    const k=1217/Math.max(101,depth);
    const x=o.x-ax,y=o.y-ay;
    const gain=smooth(norm(depth,151,466))*(1-.55*smooth(norm(depth,963,2380)));
    const focus=714+933*away+129*track;
    const blur=smooth(norm(Math.abs(Math.log(Math.max(81,depth)/focus)),.062,.745));
    return [521+sweep+k*(ca*x-sa*y),1036-72*turn+k*(sa*x+ca*y),k,gain,blur];
  }
  alpha(light,()=>{
    for(const row of routeMotifs()){
      const verts=row.nodes.map(project),[a,b,k0,g]=verts[0];
      if(!g||Math.abs(a-540)>1635||Math.abs(b-960)>1702)continue;
      const parent=c.globalAlpha;
      c.beginPath();
      for(const [j,vertex] of row.nodes.entries()){
        if(j===0)continue;
        const [x,y,k,gain]=verts[j];
        if(!gain)continue;
        const prev=verts[vertex.prev];
        if(!prev[3])continue;
        c.moveTo(prev[0],prev[1]);c.lineTo(x,y);
      }
      c.lineWidth=Math.min(4.53,Math.max(1.32,k0*1.77));
      c.strokeStyle=row.red?'#ff7859':'#d0dae3';
      c.globalAlpha=parent*g*(.753-.445*verts[0][4]);c.stroke();
      for(const [j,o] of row.nodes.entries()){
        const [x,y,k,gain,blur]=verts[j],r=k*o.r;
        if(!gain||x<-r||y<397-r||x>1080+r||y>1571+r)continue;
        networkMark(o.kind,x,y,r,blur,parent*gain);
      }
      c.globalAlpha=parent;
    }
  });
  for(let i=0;i<3;i++){
    const {open,arc,target,at,r,after}=routes[i];
    if(open<=0)continue;
    const run=smooth(norm(open,.061,.873));
    const pulse=smooth(norm(u,.764+.044*i,.931+.014*i));
    const stroke=(start,end,tint,thickness)=>{
      c.beginPath();c.moveTo(...at(start));
      for(let j=1;j<=24;j++)c.lineTo(...at(lerp(start,end,j/24)));
      c.lineWidth=thickness;c.strokeStyle=tint;c.stroke();
    };
    const hot=norm(u,.644+.049*i,.83+.061*i);
    const glow=1-.323*hot;
    alpha(smooth(norm(open,.131,.493))*glow,()=>{
      stroke(0,run,'#3d170f',23);
      stroke(0,run,'#ff5b46',12.6);
      const p=run<1?run:pulse;
      if(p>0&&p<1){
        stroke(Math.max(0,p-.23),p,'#ffd2c2',7);
        dot(...at(p),10,'#ffefe2');
      }
      const stop=norm(open,.7,1);
      if(stop>0&&stop<1)alpha(1-stop,()=>dot(...target,r*(105+68*stop),null,'#ff8355',8));
    });
  }
}

function sendToFeed(row,id,u,body){
  const state=feedLayout(u);
  const {routes,pan,turn,track,away}=state;
  const [x,y,s,rx,ry,rz]=state.phone;
  deliveryMap(u,state);
  for(let i=0;i<3;i++){
    const {pose,name,open,arc,arrive,r}=routes[i];
    if(!open)continue;
    const tile=logoKey(row.icons[i]);
    const front=plane3(238,238,pose);
    solid([[tile,front,1,-1.87+4.086*open,.192,smooth(norm(open,.012,.151))],
      roundedEdge(232,232,49,-1,-27,pose,null,1.5)]);
    const label=smooth(norm(open,.693,.945));
    if(label>0)group(name[0],name[1],1,0,()=>{
      const wide=i===0?356:298;
      const shadow=c.createRadialGradient(0,0,32,0,0,wide*.71);
      shadow.addColorStop(0,'#090a0b');shadow.addColorStop(.59,'#090a0bde');shadow.addColorStop(1,'#090a0b00');
      group(0,-25,1,0,()=>{c.scale(1,.369);box(-wide,-wide,wide*2,wide*2,0,shadow)});
      c.shadowColor='#070707';c.shadowBlur=4;c.shadowOffsetY=4;
      setType(row.names[i],0,0,64,wide-11,WH,700,'center',-1.3);
    },label);
  }
  heldPlate('main-post',body,x,y,s,rx,ry,rz,-1+pan*3,.999,25,37,.85*turn);
  const confirmed=1-smooth(norm(u,.434,.511));
  if(confirmed>0){
    const receipt=buffer(422,113,()=>{
      box(2,3,418,108,23,fade(0,0,0,113,'#308e67','#136541'),'#91dbb6',2);
      check(44,59,17,1,'#d4ffdf',7);
      setType(row.outcome,233,76,52,308,WH,700,'center');
    },'sent-'+id);
    heldPlate('feed-action',receipt,x,1366+16*turn,1-.331*pan,0,ry*.21,rz*.2,1.77,.997*confirmed,14,22,.23);
  }
  // A handful of points cross in front of the virtual camera. They
  // disappear by the time the three names are ready for a clean read.
  if(u<.758){
    for(let j=0;j<7;j++){
      const p=norm(u,.418+.0291*j,.559+.031*j);
      if(!p||p>=1)continue;
      const g=1-(1-p)**2.13;
      const lane=j%3,dir=lane===0?-1:1;
      const sx=dir===1?1192:-92;
      const end=lane===0?55:lane===1?865:617;
      const sy=[878,613,1304,1154,750,1417,957][j];
      const ty=[684,837,1167,1407,646,1372,686][j];
      const v=1.997-1.697*g;
      const obj=routeGem((j*3+1)%5);
      const force=Math.sin(PI*p)**1.33;
      put(obj,lerp(sx,end,g)+37*dir*Math.sin(PI*g),lerp(sy,ty,g),v,43*dir*(1-g),force*(.839-.51*g),2.57+(1-g)*21);
    }
  }
}

// Keep a continuous source when the same clip is opened for the post
// split. Ease a short trim difference into the middle of the phone shot.
// Respect intentional source cuts and the real clock at either endpoint.
function spreadTime(row,next,t){
  const start=row.frame/30,origin=row.trim||0;
  const ordinary=origin+t-start;
  if(next?.kind!=='write'||next.media!==row.media||!Number.isInteger(next.landFrame)||
      next.trim==null||row.trim==null)return ordinary;
  const span=(next.frame-row.frame)/30;
  const delta=next.trim-origin-span;
  if(!(span>0)||Math.abs(delta)>.20*span)return ordinary;
  return ordinary+delta*smooth(norm(t-start,0,span));
}
function spreadShot(row,id,t,u){
  const bridge=rankBridge(shots,id-1);
  const intro=norm(u,0,bridge?.242:.268),first=smooth(intro);
  const play=spreadTime(row,shots[id+1],t);
  const phone=bridge&&row.outcome&&shots[id-1].checkAfter;
  const body=phone?phoneCover(row,play,612,81,id+'-phone',1,motion.full?0:.276*smooth(norm(u,.386,.5))):reelCard(row.media,play,id+'-feed',row.label||null,norm(u,.172,.541));
  if(bridge&&row.outcome&&shots[id-1].checkAfter){
    // Carry the winner all the way out of the table. While it keeps
    // playing, a positive result releases the three distribution marks.
    const confirm=smooth(norm(u,.314,.364));
    const open=norm(u,.367,.613),slide=smooth(open),arc=Math.sin(PI*open);
    const large=motion.full,buttonY=large?1682:1366;
    const x=514-239*slide,y=(large?1090:904)-18*smooth(norm(u,.262,.376))-4*arc,scale=(large?1.425:1.146)-0.041*arc;
    const tap=norm(u,.292,.355),press=Math.sin(PI*tap);
    const touch=norm(u,.242,.313),off=norm(u,.337,.439);
    const show=smooth(norm(u,.108,.235));
    const seat=ringDown(u-.599,9.37,27.6);
    const px=x+7*seat,py=y+4*seat;
    room(540,buttonY+23,.667*show);
    // On the return to the presenter the same feed item becomes the
    // origin of the three routes. Leave a full-height spread in its
    // column layout when a story explicitly keeps the tall composition.
    if(row.network&&!large&&u>.404){
      sendToFeed(row,id,u,body);
      if(off<1)alpha(1-off,()=>cursor(646+383*smooth(off),buttonY-4+73*smooth(off),1.151,tap,0));
      return;
    }
    if(row.network&&large)alpha(.431,()=>connectionField(u,px+116,py+21,true));
    if(show>0){
      const face=buffer(422,113,()=>{
        box(2,3,418,108,23,fade(0,0,0,113,'#489dff','#146ceb'),'#8cbdff',2);
        if(confirm>0)alpha(confirm,()=>box(2,3,418,108,23,fade(0,0,0,113,'#308e67','#136541'),'#91dbb6',2));
        cut(7,7,408,97,19,()=>{
          const s=99*confirm;
          if(confirm<1){
            setType(row.title,181,75-s,57,288,WH,700,'center');
            group(361,56-s,1,0,()=>shape('M-11 -19 L9 0 L-11 19',null,WH,8));
          }
          if(confirm>0){
            check(44,158-s,17,confirm,'#d4ffdf',7);
            setType(row.outcome,233,175-s,52,308,WH,700,'center');
          }
        });
      },'commit-'+id);
      heldPlate('feed-action',face,px,buttonY-122*(1-show)+8*arc,(large?1.24:1)-.046*press,-64*(1-show),-6*arc,-.76*slide,2.77*tap-1,.997*show*(1-smooth(norm(u,.399,.451))),14,22,.23);
    }
    if(slide>0){
      for(let i=0;i<3;i++){
        const way=norm(u,.421+.094*i,.645+.1*i);
        if(!way)continue;
        const v=smooth(way),w=Math.sin(PI*way),sign=i===1?-1:1;
        const aim=626,rest=694+267*i;
        const hit=ringDown(way-.906,4.33,15);
        const X=lerp(px+88,aim,v)+43*w+11*hit;
        const Y=lerp(914,rest,v)+sign*45*w-4*hit;
        const tile=logoKey(row.icons[i]);
        const raw=sign*(82*(1-v)+3*v)+11*hit;
        const mount=rig(X-540,Y-960,-82*(1-v)+53*w,.351+.293*v+.128*w,21*w,raw,sign*13*w);
        const front=Math.cos(rad(raw))>=0;
        solid([[tile,plane3(238,238,front?mount:(a,b)=>mount(-a,b,-31)),1,-1+3.61*way,.298,smooth(norm(way,.013,.102))],
               roundedEdge(232,232,49,-1,-30,mount,null,1.35)]);
        const label=norm(way,.629,.917);
        if(label>0)group(735+35*(1-cubic(label)),rest+20,1,0,()=>{
          setType(row.names[i],0,0,57,295,WH,700);
        },smooth(label));
      }
    }
    if(intro<1)awardFrame(row,id,t,u,play,body);
    else heldPlate('main-post',body,px,py,scale,3*arc,-14*arc-5*slide,-4*arc-1.42*slide,-1+open*3,.999,25,37,arc);
    // Two symbols cross the near plane. Keep their arcs beyond the
    // moving labels and the action button. Both leave before the hold.
    if(row.network&&u>.414&&u<.681){
      for(let i=0;i<2;i++){
        const v=norm(u,.414+i*.083,.578+i*.103);
        if(!v||v===1)continue;
        const a=Math.sin(PI*v),z=v*v;
        const icon=routeGem(i?1:3);
        const X=i?647+626*z:198-470*z;
        const Y=i?1289-164*z:701-256*z;
        put(icon,X,Y,(.58+2.4*z),-14+56*v,.592*a*a,3+16*z);
      }
    }
    if(intro>=1&&off<1)alpha(1-off,()=>{
      const ax=646+(1-cubic(touch))*200+383*smooth(off);
      const ay=lerp(large?1438:1196,buttonY-4,cubic(touch))+73*smooth(off);
      cursor(ax,ay,1.151-.17*press,tap,-4);
    });
    return;
  }
  const push=smooth(norm(u,.377,.645));
  const travel=norm(u,.375,.701),arc=Math.sin(PI*travel);
  const x=540+(bridge?0:55)*Math.sin(PI*intro);
  const y=1016-148*push;
  room(540,1304,push);
  if(row.network)alpha(.446,()=>connectionField(u,x,y+178,false));
  if(push<1)group(540,594,1,0,()=>{
    const confirm=row.outcome?smooth(norm(u,bridge?.289:.208,bridge?.349:.275)):0;
    const shift=117*confirm;
    cut(-512,-83,1024,103,1,()=>{
    if(confirm<1)group(0,9-shift,1,0,()=>{
      setType(row.title,0,0,69,830,WH,700,'center');
    });
    if(confirm>0)group(0,122-shift,1,0,()=>{
      const width=Math.min(733,measure(row.outcome,65,700,SANS,-.81));
      check(-width*.5-19,-24,29,confirm,'#73df96',11);
      setType(row.outcome,39,-2,65,733,WH,700,'center');
    });
    });
  },(1-push)*(bridge?smooth(norm(intro,.473,.709)):cubic(intro)));
  floorShade(x,1362-186*push,237,21,.84*first);
  if(bridge&&intro<1)awardFrame(row,id,t,u,play,body);
  else heldPlate('main-post',body,x,y,.693+(row.label?.321:.427)*first-.158*push,12*(1-first)-6*arc,78*(1-first)-8*arc,6*(1-first),2.953*intro-1,1,25,24,arc);
  for(let i=0;i<3;i++){
    const way=norm(u,.363+[0,.116,.193][i],.653+[0,.138,.233][i]);
    if(!way)continue;
    const sign=i===1?-1:1;
    const v=smooth(way),w=Math.sin(PI*way);
    const aim=540+312*(i-1),hit=ringDown(way-.961,6,19);
    const X=lerp(540,aim,v)+(i-1)*193*w;
    const Y=lerp(933,1275,v)+w*(i===1?-183:95)-7*hit;
    floorShade(X,1371,114,18,.66*way);
    const tile=logoKey(row.icons[i]);
    const raw=sign*(284*(1-v)+4*v)+4*hit;
    const mount=rig(X-540,Y-960,0,.188+.513*v+.524*w,38*w,raw,sign*21*w);
    const front=Math.cos(rad(raw))>=0;
    solid([[tile,plane3(238,238,front?mount:(a,b)=>mount(-a,b,-31)),1,-1+3.61*way,.334,smooth(norm(way,.08,.29))],
           roundedEdge(232,232,49,-1,-30,mount,null,1.35)]);
    const label=norm(way,.618,.971);
    if(label>0)group(aim,1434+46*(1-cubic(label)),1,0,()=>{
      setType(row.names[i],0,0,56,286,WH,700,'center');
    },smooth(label));
  }
}

function postAccent(row,id,i,t){
  // Only call out a destination if its full name is spoken after both
  // excerpts have settled. Look it up on the source clock at each sample.
  const stop=shots[id+1]?.frame??Math.round(30*D.end);
  const tokenize=s=>s.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[];
  const name=tokenize(row.items[i][0]);
  if(!name.length||name.join(' ')===tokenize(row.items[1-i][0]).join(' '))return [0,0];
  const after=(row.landFrame??row.frame+.67*(stop-row.frame))/30+.193;
  if(t<after-.118)return [0,0];
  const words=[];
  for(const w of D.words){
    if(w.start<after||w.start>=(stop-2)/30)continue;
    for(const word of tokenize(w.text))words.push([word,w.start]);
  }
  const key=words.find((_,j)=>name.every((word,k)=>words[j+k]?.[0]===word));
  if(!key)return [0,0];
  const dt=t-key[1];
  const peak=smooth(norm(dt,i?-.087:-.043,i?.081:.133))*(1-smooth(norm(dt,i?.228:.605,i?.622:.745)));
  return [peak,norm(dt,i?-.115:-.071,i?.361:.472)];
}
// Two camera-facing halves share the same image until the center seam
// opens. Each can turn on its own vertical axis with no depth crossing.
function postPair(i,u,peak=0,aside=0){
  // A second name in quick succession can overlap the first emphasis.
  // Keep the speaking card in front and taper its retreat until it lands.
  aside*=1-peak;
  const sign=i?1:-1;
  const start=i?.334:.271,stop=i?.537:.462;
  const unlock=smooth(norm(u,.252,.368));
  const t=norm(u,start,stop),spin=.41*smooth(t)+.59*both(t),arc=Math.sin(PI*spin);
  const hit=ringDown(u-stop,15.793,36.937);
  const expand=smooth(norm(spin,.438,.936));
  const recede=norm(u,stop,i?.992:.953);
  const damp=smooth(recede);
  const w=lerp(350*1.47,918*.947,expand),h=lerp(306*1.47,522*.947,expand);
  const d=5+15*unlock;
  const sweep=Math.sin(PI*damp);
  const orbit=Math.sin(TAU*damp);
  // A short truck across the two posts exposes their different edges.
  // As the upper post turns away, the lower one catches the light.
  const x=sign*(79*arc+18*hit+(29-67*damp)*spin)+25*orbit*spin-4*sweep;
  const y=31*(1-unlock)+sign*(153*1.47+67.896*unlock+8*expand+7.1*hit+6*damp+16*sweep)-13*orbit;
  const z=13+(i?-147:-77)*arc+11*hit+52*damp+(.5-sign)*42*sweep-15*orbit;
  const yaw=sign*(180*spin+8*hit-15.61*spin+27.1*damp)+6.711*sweep;
  const pitch=4.7*arc+1.13*hit+sign*(4.113*damp+4.93*sweep);
  const roll=sign*(-5.49*arc+.942*spin-1.36*hit-2.23*damp+.713*orbit);
  const P=rig(x+22*sign*peak+31*sign*aside,y-15*sign*peak+6*sign*aside,z+46*peak-127*aside,
              1,pitch+2.79*peak,yaw+6.8*sign*peak-5.891*sign*aside,roll-1.05*peak);
  return {P,w,h,d,spin,arc,expand,unlock};
}
// Balance these short headlines within their own card. Keep explicit
// breaks and the line count from the measured full-width setting.
function postLines(copy,width,size,weight){
  let answer=fitLines(copy,width,size,weight,SANS);
  if(answer.length<2||copy.includes('\n'))return answer;
  let minimum=0,ceiling=width;
  for(let j=0;j<9;j++){
    const w=(minimum+ceiling)/2;
    const lines=fitLines(copy,w,size,weight,SANS);
    if(lines.length>answer.length)minimum=w;
    else {answer=lines;ceiling=w}
  }
  return answer;
}
// Set the last contact of the two printed faces on a spoken word.
// Monotone cubic segments keep the moving textures on the source clock.
function postClock(u,land){
  if(land===null)return u;
  const xs=[0,.119,land-.162,land-.086,land,1],ys=[0,.119,.252,.347,.537,1];
  const slopes=ys.slice(1).map((y,j)=>(y-ys[j])/(xs[j+1]-xs[j]));
  const slope=i=>i===0?1:i===5?slopes[4]:2*slopes[i-1]*slopes[i]/(slopes[i-1]+slopes[i]);
  const n=xs.findIndex(a=>u<a),i=n<0?4:Math.max(0,n-1);
  const v=norm(u,xs[i],xs[i+1]),span=xs[i+1]-xs[i];
  return lerp(ys[i],ys[i+1],smooth(v))+v*(1-v)*span*((1-v)*slope(i)-v*slope(i+1));
}
function writeShot(row,id,t,u){
  const land=landingCue(row,id);
  u=postClock(u,land);
  const enter=norm(u,0,.184),opening=cubic(enter);
  const base=motion.full?1232:929,scale=motion.full?1:.725;
  const video=u<.492?reelCard(row.media,t-row.frame/30+(row.trim||0),id+'-text'):null;
  const mats=[];
  room(540,1428,.461*(1-smooth(norm(u,.357,.592))));
  group(540,base,scale,0,()=>{
    if(enter>0&&u<.333)group(0,-486+52*(1-enter),1,0,()=>{
      setType(row.title,0,0,82,916,WH,700,'center');
    },(1-smooth(norm(u,land===null?.226:.185,land===null?.321:.254)))*opening);
    if(u<.252){
      const span=norm(u,.098,.252),swing=land===null?0:Math.sin(PI*smooth(span));
      const from=rig(-349*(1-opening)+19*swing,31-17*swing,15.5+61*swing,1.47,11*(1-opening)-4*swing,-54*(1-opening)+12*swing,7*(1-opening)-2.19*swing);
      mats.push([video,plane3(350,612,from),1,-1.184+2.51*enter,.18]);
      mats.push(roundedEdge(346,608,24,-.4,-4,from,null,1.36));
    }else for(let i=0;i<2;i++){
      const [peak,rake]=postAccent(row,id,i,motion.time);
      const [aside]=postAccent(row,id,1-i,motion.time);
      const {P,w,h,d,spin,arc,expand,unlock}=postPair(i,u,peak,aside);
      const front=(x,y)=>P(x,y,d/2),reverse=(x,y)=>P(-x,y,-d/2);
      if(spin<.581){
        const side=buffer(350,306,()=>c.drawImage(video,0,306*i,350,306,0,0,350,306),'post-cut-'+id+'-'+i);
        mats.push([side,plane3(w,h,front),1-.24*arc,1.326+spin,.18]);
      }
      if(spin>.409){
        const [site,copy]=row.items[i];
        const light=norm(u,i?.618:.486,i?.913:.834);
        const photo=buffer(918,522,()=>{
          // Distinguish the destinations on sight. Read each headline
          // before the next line turns dark, with a long final hold.
          const pale=i===1,ink=pale?'#151619':'#f7f7fa';
          const ground=pale?fade(0,12,454,522,'#fafafa','#f0efeb'):fade(0,0,0,498,'#18191b','#0d0e0f');
          box(2,2,914,518,28,ground,pale?'#cdd0d4':'#63666b',3.1);
          const logo=!i&&row.icon,network=pale&&site.toLowerCase()==='linkedin';
          group(82,76,1+.279*peak,-4.08*peak,()=>{
            if(logo)paintIcon(row.icon,0,5,76,76,ink);
            if(network){
              box(-37,-42,80,80,8,'#0769ba');
              setType('in',3,26,78,63,'#ffffff',700,'center');
            }
          });
          if(!logo||site.toLowerCase()!=='x')setType(site,logo||network?151+14*peak:46,103,68,695-14*peak,ink,700);
          const count=fitLines(copy,826,68,600,SANS);
          const size=count.length<=3?68:62;
          const lines=postLines(copy,826,size,size===68?600:500);
          const type=smooth(norm(u,i?.541:.439,i?.746:.646));
          for(let j=0;j<lines.length;j++){
            const on=smooth(norm(type,.681*j/lines.length,.351+.629*j/lines.length));
            const step=lines.length>3?76:83;
            const y=lines.length<=2?248+step*j:210+step*j;
            const weight=size===68?600:500;
            setType(lines[j],46,y,size,827,pale?'#7a7b7d':'#a4a4ab',weight);
            if(on>0&&j<4)cut(42,y-67,841*on,86,2,()=>setType(lines[j],46,y,size,827,ink,weight));
          }
          if(light>0&&light<1)cut(2,2,914,518,28,()=>{
            const at=lerp(i?1440:-450,i?-487:1520,light);
            const reflection=c.createLinearGradient(at-357,171,at+309,313);
            for(const [x,a] of [[0,0],[.27,.071],[.399,.019],[.468,.006],[.55,.081],[.908,.008],[1,0]])reflection.addColorStop(x,'rgba(238,241,255,'+a+')');
            box(0,0,918,522,0,reflection);
          });
          if(aside)box(1,1,916,520,29,'rgba(0,0,0,'+(.34*aside*(1-peak))+')');
          if(rake>0&&rake<1)cut(2,2,914,518,28,()=>{
            const at=-560+2079*rake;
            const sheen=c.createLinearGradient(at-338,172,at+198,322);
            const tint=pale?'68,117,161':'230,244,255';
            for(const [s,a] of [[0,0],[.26,.06],[.42,.143],[.506,.03],[.536,.162],[1,0]])sheen.addColorStop(s,'rgba('+tint+','+a+')');
            box(0,0,918,522,0,sheen);
          });
        },'social-'+id+'-'+i);
        mats.push([photo,plane3(w,h,reverse),.837+.163*expand,1.491-2.51*light,.153*(1-expand)+.15*Math.sin(PI*light),1,null,[1.27,.671,-.213]]);
      }
      mats.push(roundedEdge(w-4,h-4,25,d*.5-.4,-d*.5+.4,P,null,2.076));
    }
    solid(mats,0,0);
  });
}
// Add a description preview only on demos that point to a resource.
// The name is supplied by the editor. No fabricated destination or click.
function guidePreview(t,start,stop,name,paint,cue=null){
  if(!name){paint();return}
  const q=norm(t,start,stop),timed=Number.isFinite(cue);
  // Save room as the cards settle. The description arrives on its own word.
  const arrive=timed?norm(t,cue-.451,cue-.092):norm(q,.198,.371),v=smooth(arrive);
  const shift=timed?smooth(norm(t,Math.max(start,cue-.782),cue-.094)):smooth(norm(q,.142,.339));
  group(540,960-113*shift,1-.226*shift,0,()=>{
    c.translate(-540,-960);
    const previous=motion.guidePreview;
    motion.guidePreview=shift;
    try{paint()}finally{
      if(previous===undefined)delete motion.guidePreview;
      else motion.guidePreview=previous;
    }
  });
  if(!arrive)return;
  const entry=Math.sin(PI*arrive),spring=ringDown(t-(timed?cue-.02:lerp(start,stop,.358)),6.7,15.14);
  const focus=timed?norm(t,cue-.029,cue+.465):norm(q,.342,.671);
  const drop=timed?norm(t,cue-.019,cue+.221):norm(q,.368,.493);
  // The rising type must remain above the two-line prompt at the seam.
  const y=timed?1283+21*(1-v)+6*smooth(drop):1295+164*(1-v)+27*smooth(drop);
  group(540,y+5*spring,.884+.116*v,-1.978*entry,()=>{
    shadow(()=>box(-489,-90,978,180,24,fade(0,-90,0,90,'#fff','#e9ebef'),'#d6d7d9',2.85),19,12,'#000b');
    text(name,-444,-22,51,'#464957',500,'left',SANS,-.83,752);
    const label=text('Check the description',-445,55,73,'#1454b9',700,'left',SANS,-1.64,775);
    if(focus)segment(-444,73,-444+Math.min(label,778)*cubic(focus),73,'#508fed',2.796);
    const drift=Math.sin(PI*(timed?norm(t,cue+.225,cue+.579):norm(q,.584,.864)));
    group(398,-2+5*drift,1,0,()=>{
      dot(0,0,52,'#1454b9');
      // The down arrow stays with the spoken instruction. The link gets
      // its own compact icon, leaving the two caption rows clear.
      group(0,0,1+.11*drift,-43,()=>{
        c.save();
        c.lineCap='round';c.lineWidth=6;c.strokeStyle='#b8d7ff';
        for(const side of [-1,1]){
          c.save();c.scale(side,1);c.beginPath();
          c.moveTo(5,-12);c.lineTo(17,-12);
          c.arc(17,0,12,-PI*.5,PI*.5);c.lineTo(5,12);
          c.stroke();c.restore();
        }
        segment(-12,0,12,0,WH,5.9);
        c.restore();
      });
    });
  },smooth(norm(arrive,0,.863)));
}

function shutter(t){
  const row=shots.findLast(s=>s.frame<=30*t+.0001);
  const at=t-row.frame/30;
  if(at<=.0001)return [1,0];
  if(row.exposure)return row.exposure;
  // Supplement stock actions without maintaining a fork of this dispatch.
  if(typeof customExposure==='function'){
    const e=customExposure(t,at,shots.indexOf(row),row);
    if(e!=null){
      if(!Array.isArray(e)||e.length!==2||!Number.isInteger(e[0])||e[0]<1||e[0]>23||
         e[0]%2===0||!Number.isFinite(e[1])||e[1]<0||e[1]>360)throw Error('Invalid custom exposure at '+t);
      return e;
    }
  }
  if(row.kind==='prompt'){
    const span=(row.landFrame??row.frame+35)-row.frame;
    if(at<span/30+.25)return at<.103?[3,60]:[7,115];
    return [3,68];
  }
  if(row.transition==='push'&&at<(row.seconds||.353))return [7,132];
  if(row.transition==='scatter'&&at<(row.seconds||1.09))return [1,0];
  if(row.kind==='guide'){
    const i=shots.indexOf(row);
    const end=i+1<shots.length?shots[i+1].frame/30:D.end;
    const phase=norm(guideClock(row,t,row.frame/30,end),row.frame/30,end);
    if(row.focusCenter&&phase>.433&&phase<.819)return [17,103];
    if(at<.604||phase>.443&&phase<.704)return [13,116];
    return [3,72];
  }
  if(row.kind==='bars'){
    const timeline=barClock(row,shots.indexOf(row),t);
    return timeline.hold===1?[1,0]:timeline.build<.256?[9,102]:[5,82];
  }
  if(row.kind==='badge'){
    const b=badgeTiming(row,shots.indexOf(row),t);
    return b.rise>0&&b.rise<1||b.fall>0&&b.fall<1?[7,107]:[3,88];
  }
  if(row.kind==='spread'&&at<3.6)return [11,127];
  if(['total','scan','rank','draft','fan','publish','timeline','spread','write'].includes(row.kind))return [5,81];
  if(row.kind==='save'||row.kind==='reveal')return [11,123];
  if(row.kind==='pin')return [1,0];
  if(row.kind==='laptop'&&at<.638)return [7,126];
  if(row.kind==='count'&&at<1.385||row.kind==='compare'&&at<1.212)return [3,57];
  if(row.kind==='extract'&&(row.rejoin||Number.isInteger(row.landFrame))){
    const id=shots.indexOf(row),stop=(shots[id+1]?.frame??Math.round(30*D.end))/30;
    const sweep=cropMovement(row,id,norm(t,row.frame/30,stop));
    return sweep.settle>.0001&&sweep.settle<.9999?[9,111]:[1,0];
  }
  if(row.kind==='extract'&&at<1.679)return [9,111];
  if(row.kind==='handoff'||row.kind==='swarm')return [11,115];
  return [1,0];
}

// Keep the first row immutable. An edition can override only its opening action.
const firstPromptAction = null;
function promptShot(row,id,now,start){
  const action=(id===0&&firstPromptAction)||row.action||'drag';
  const at=(row.landFrame??row.frame+35)/30;
  // Reach the selected word on animation frame 35. Eight frames later the
  // three actions share exactly the same terminal on the 30 fps edit clock.
  const clock=now<at?35/30*norm(now,start,at):35/30+now-at;
  const key='prompt-'+id+'-',excerpt=row.excerpt.trim(),body=(row.body||excerpt).trim();
  const numWords=body.split(/\s+/).length;
  let point=55,lines;
  while(point>=37){
    lines=fitLines(excerpt,850,point,600,MONO);
    if(lines.length<=3&&lines.every(x=>measure(x,point,600,MONO)<=850))break;
    point-=1;
  }
  if(point<37)throw Error('Shorten the selected opening to three readable lines in prompt '+(id+1));
  const widths=lines.map(x=>Math.min(858,measure(x,point,600,MONO)+9));
  const n=lines.length,pad=(3-n)*35,base=139+pad-(55-point)*.32;
  const fill=(x,top,a,shade)=>{
    for(let j=0;j<n;j++)box(x,top+pad+70*j,widths[j]*norm(a*n,j,j+1),67,0,shade);
  };
  function promptSheet(){
    return fixed(key+'snippet',940,342,()=>{
      mac(940,342,row.file||'Prompt excerpt',{bar:65,bg:'#1e1f24'});
      lines.forEach((line,j)=>mono(line,47,base+70*j,point,'#f4f4f6',600,850));
    });
  }
  // Measure text once per shot, in the same font and ink as the paper.
  // A one-line request folds on a card. A longer brief needs more hinges.
  const rest=body.slice(excerpt.length).trim(),layoutKey=key+'layout';
  if(action==='fold'&&!cache.has(layoutKey)){
    let size=25,remaining=[],bottom=342;
    if(rest){
      do{
        remaining=fitLines(rest,864,size,500,MONO);
        const weight=remaining.reduce((v,line)=>v+(line?1:.5),0);
        bottom=337+size*1.237*weight+25;
        if(bottom<=1296&&remaining.every(line=>measure(line,size,500,MONO)<=864))break;
        size-=.5;
      }while(size>=11);
      if(size<11)throw Error('This prompt needs a taller document. Adapt the fold or select a shorter passage.');
    }
    const segments=bottom>845?8:bottom>512?6:4;
    const sheetHeight=segments*Math.ceil(bottom/segments);
    const paperTop=Math.max(503,886-sheetHeight*.501);
    cache.set(layoutKey,{size,remaining,segments,sheetHeight,paperTop});
  }
  const {size:paperSize,remaining,segments,sheetHeight,paperTop}=cache.get(layoutKey)||{};
  function promptPaper(paint){
    const page=fixed(key+'page',940,sheetHeight,()=>{
      mac(940,sheetHeight,row.file||'Prompt',{bar:60,bg:'#1c1d21'});
      lines.forEach((line,j)=>mono(line,44,base+70*j,point,'#f4f4f6',600,858));
      if(!rest)return;
      segment(36,321,904,321,'#474a50',2);
      let y=337+paperSize;
      for(const line of remaining){
        if(!line){y+=.5*paperSize;continue}
        const title=/^[A-Z][A-Z0-9 ]{2,}($|:)/.test(line);
        if(title)box(27,y-paperSize,886,paperSize*1.21,2,'#d9775726');
        mono(line,38,y,paperSize,title?'#fa9568':'#d0d0d9',title?700:500,865);
        y+=paperSize*1.237;
      }
    });
    return buffer(940,sheetHeight,()=>{
      c.drawImage(page,0,0);
      fill(40,84,paint,'#3487ff64');
    },key+'selection');
  }
  function selectPrompt(t){
    const k=smooth(norm(t,0,.59)),a=smooth(norm(t,.063,.461));
    const doc=promptPaper(a),z=1.027+.014*Math.sin(PI*k)-.025*k;
    const x=540-11*Math.sin(PI*k),y=paperTop+115*(1-k);
    put(doc,x,y+sheetHeight*.5*z,z);
    const j=Math.min(n-1,Math.floor(a*n));
    cursor(x+z*(-430+widths[j]*(a*n-j)),y+z*(135+pad+j*70),1.098-.107*a,a,1.5*a);
  }
  function terminal(t){
    return buffer(944,770,()=>{
      mac(944,770,t>=1.157?(row.sub||row.title):'',{bar:62,bg:'#1e1f24'});
      const color=row.accent||'#df7e55';
      if(row.icon)paintIcon(row.icon,112,161,138,138,color);
      else{
        box(42,90,138,138,29,fade(0,90,0,228,'#4a4c51','#1f2026'),'#696a70',2);
        mono('>_',67,181,72,color,700);
      }
      mono(row.title,213,row.sub?151:181,55,'#f5f5fa',600,677);
      if(row.sub)mono(row.sub,213,209,37,'#bdbdc1',500,677);
      promptLine(944,265,'[Pasted '+numWords+(numWords===1?' word]':' words]'),73,40);
      dot(44,393,11,'#ebecee');
      const echoed=fitLines(excerpt,818,Math.min(point,45),500,MONO);
      const echo=echoed.length<=3?echoed:lines;
      echo.forEach((line,j)=>mono(line,81,410+j*55,Math.min(45,point),'#f4f4f6',500,818));
      if(row.status){
        spinMark(47,585,22,t,color);
        mono(row.status,85,600,40,color,500,811);
      }
      consoleFoot(944,770,t,row.file||'',color);
    },key+'terminal');
  }
  function destination(t,atHit){
    const full=terminal(t),pop=ringDown(t-atHit,4.1,9.6);
    const progress=smooth(norm(t,.497,atHit+.038)),turn=1-progress;
    const blend=eased(t,1.172,1.392,smooth);
    const x=540+37*turn,y=lerp(1093+528*turn+26*pop,959,blend);
    const z=lerp(1.073-.174*turn-.012*pop,1.001,blend);
    const rz=lerp(-.5+turn*5.1+.45*pop,.1,blend);
    const next=buffer(944,770,()=>{
      c.drawImage(full,0,0);
      // Hold the terminal name until the selected text is clear of the header.
      const show=eased(t,1.152,1.176,smooth);
      if(show<1)alpha(1-show,()=>box(3,65,938,185,0,'#1e1f24'));
      if(t<atHit){
        box(2,265,938,468,0,'#1e1f24');
        promptLine(944,265,'',73,40);
        box(79,278,22,47,0,'#fff');
        const hover=eased(t,atHit-.228,atHit-.071,smooth);
        if(hover>0)alpha(hover,()=>box(73,268,759,67,7,'#3581fa36','#3889ff',3));
      }else{
        const k=action==='paste'?eased(t,1.163,1.317,smooth):eased(t,atHit,atHit+.143,smooth);
        if(k<1)box(2,346+373*k,939,375*(1-k),0,'#1e1f24');
        alpha(1-eased(t,atHit+.038,atHit+.326,smooth),()=>box(76,270,717,61,5,'#3781fc77'));

      }
    },key+'hook-terminal');
    if(progress>.001)group(x,y,z,rz,()=>put(next,0,0,1,0,1,5.3*turn),cubic(progress));
    const a=rad(rz);
    return {x:x+(-39*Math.cos(a)+83.5*Math.sin(a))*z,y:y+(-39*Math.sin(a)-83.5*Math.cos(a))*z,w:709*z,h:67*z,rz};
  }
  function foldAction(t){
    if(t>=1.433){put(terminal(t),540,959,1.001,.1);return}
    if(t<.744){selectPrompt(t);return}
    // Collapse the actual document into the paste token. Alternating hinged
    // sections share their projected edges even while the camera is moving.
    const start=norm(t,.744,1.137),fall=norm(t,.744,1.068);
    const up=eased(t,1.143,1.391,smooth),s=1.082-.081*up;
    const x=540,y=1040-81*up,spin=-1.7+1.8*up;
    const landing=[x-38*s,y-83.5*s];
    const u=norm(t,.664,1.041),thud=(1-up)*ringDown(t-1.123,4.61,8.895);
    const panel=terminal(t);
    if(u>0)group(x,y+343*(1-cubic(u))+16*thud,s*(.817+.183*cubic(u)),spin+6*(1-u),()=>{
      put(panel,0,0,1,0,1,5.3*(1-u));
      // Only the empty input is visible while the sheet is still being folded.
      const shown=eased(t,1.152,1.176,smooth),body=eased(t,1.198,1.328,smooth);
      if(shown<1)alpha(1-shown,()=>box(-469,-320,938,186,0,'#1e1f24'));
      if(body<1)alpha(1-body,()=>box(-469,-37,938,320,0,'#1e1f24'));
      if(t<1.127)box(-404,-120,731,72,4,'#27272b');
      if(t>=1.127&&t<1.48)box(-402,-120,712,73,6,'rgba(61,139,255,'+(.52*(1-norm(t,1.127,1.44)))+')');
    },cubic(u));
    if(start>=1)return;
    const doc=promptPaper(1),faces=[];
    // Even strips keep every crease joined. Reduce the rotation on a shorter sheet.
    const span=sheetHeight/segments,fold=smooth(norm(start,.055,.995));
    const angle=Math.acos(60/(sheetHeight*.735))*fold,sy=Math.cos(angle),sz=Math.sin(angle);
    const settle=norm(t,.768,1.085),center=smooth(settle);
    const sc=lerp(1.002,.735,both(start)),pitch=11*Math.sin(PI*fall),scale=1.204;
    const ox=lerp(540,landing[0],center),oy=lerp(paperTop+sheetHeight*.501,landing[1],center);
    const hinge=rig(0,0,0,sc/scale,pitch,13*Math.sin(PI*start),-4.77*Math.sin(PI*start)+spin*fold);
    const mask=1-eased(start,.842,1,smooth);
    for(let j=0;j<segments;j++){
      const paper=fixed(key+'fold-'+j,940,span,()=>{
        c.drawImage(doc,0,span*j,940,span,0,0,940,span);
      });
      const z=j%2;
      const fn=(a,b)=>{
        const v=span*(j-(segments-1)*.5)+b;
        const layer=(span*.5+(z?-b:b))*sz;
        return hinge(a,v*sy,layer);
      };
      const tint=(.29*z+.025)*Math.sin(PI*.796*fold);
      faces.push([paper,plane3(940,span+.35,fn),1-tint,-.429+2.576*start+.084*j,.469,mask]);
    }
    floorShade(landing[0],landing[1]+81,422,49,.63*Math.sin(PI*start));
    solid(faces,ox,oy,scale);
    if(t<.889)alpha(1-smooth(norm(t,.764,.889)),()=>cursor(ox+(-430+widths[n-1])*1.002+179*smooth(fall),oy+(135-sheetHeight*.5+pad+(n-1)*70)*1.002+(sheetHeight*.234)*smooth(fall),.991,1-fall,1.5+6*fall));
  }
  function dragAction(t){
    if(t>=1.433){put(terminal(t),540,959,1.001,.1);return}

    const atHit=1.118,stage=destination(t,atHit);
    const u=norm(t,.283,atHit),p=both(u);
    const climb=Math.sin(PI*u),grab=norm(t,.164,.314),place=smooth(norm(t,.804,atHit));
    const doc=promptSheet(),w=doc.width,h=doc.height,z=1.009-.199*place-.041*climb;
    const a=norm(t,.011,.266);
    const selected=buffer(w,h,()=>{
      c.drawImage(doc,0,0);
      fill(43,86,a,'#3182f84f');
    },key+'hook-select');
    const x=lerp(540,stage.x,p)-14*climb;
    const y=lerp(945,stage.y,p)-258*climb;
    const roll=lerp(-2,stage.rz,p)+2.69*climb;
    const reach=rig(0,0,0,z,-6.7*climb,6.3*climb,roll);
    const fold=1-.761*place;
    const warp=(a,b,c=0)=>{
      const wave=Math.sin(PI*(.36*a/w+b/h+.82));
      return reach(a,b*fold,c+42*wave*climb);
    }
    if(t<atHit){
      const shadowAmount=smooth(norm(t,.263,.588))*(1-place);
      if(shadowAmount>0)floorShade(x+21,y+h*fold*.54+15+54*climb,451*z,74*climb+34,.655*shadowAmount);
      const faces=[];
      const strips=12;
      for(let j=0;j<strips;j++){
        const ly=-h/2+j*h/strips,ry=-h/2+(j+1)*h/strips;
        const patch=buffer(w,58,()=>{
          c.drawImage(selected,0,ly+h/2,w,ry-ly,0,0,w,58);
        },key+'hook-band-'+j);
        faces.push([patch,[warp(-w/2,ly),warp(w/2,ly),warp(-w/2,ry+.4),warp(w/2,ry+.4)],
                    1-.058*climb*(1+Math.sin(PI*2*j/strips)),.49+.33*u,.103,1-.597*place]);
      }
      solid(faces,x,y);
    }
    const snd=eased(t,1.091,1.204,smooth);
    if(snd<1){
      const line=Math.min(n-1,Math.floor(a*n));
      const X=-424+widths[line]*(a*n-line),Y=-36+pad+70*line;
      const local=warp(X,Y,0),s=eye/(eye-local[2]);
      alpha(1-snd,()=>cursor(x+s*local[0]+56*snd,y+s*local[1]+80*snd,1.215-.108*smooth(grab)+.217*place,
             t<atHit?grab:norm(t,atHit,atHit+.16),roll+6*climb));
    }
  }
  function pasteAction(t){
    if(t>=1.433){put(terminal(t),540,959,1.001,.1);return}

    const hit=1.036,stage=destination(t,hit);
    const lift=smooth(norm(t,.253,hit)),drop=ringDown(t-hit,3.67,9.7);
    const doc=promptSheet(),sel=eased(t,.038,.349,smooth);
    const burst=norm(t,.779,hit),fly=both(burst);
    if(burst<1){
      const panel=buffer(940,342,()=>{
        c.drawImage(doc,0,0);
        alpha(sel,()=>fill(44,86,1,'#3182f85b'));
      },key+'hook-key-source');
      const x=lerp(540,stage.x,fly),y=lerp(830-51*lift,stage.y,fly);
      const rz=lerp(1.05,stage.rz,fly)+1.11*Math.sin(PI*burst);
      const heading=rig(0,0,0,1.007-.212*fly,4.57-4.57*fly,-3.89-15.7*Math.sin(PI*burst),rz);
      const tile=plane3(940,342,(a,b)=>heading(a,b*(1-.772*fly)));
      floorShade(x,y+196-156*fly,480,69,.535*(1-fly));
      solid([[panel,tile,1,-.52+burst*.78,.123,1-.79*fly]],x,y);
    }
    const faces=[],exit=eased(t,.919,1.082,smooth);
    const pose=rig(0,0,0,1-.051*exit,18-5.7*lift+6*exit,-2+1.87*lift,1.06-.76*lift);
    const xx=540,yy=(motion.full?1304:1189)+69*lift+(motion.full?138:47)*exit+9*drop;
    for(const [idx,label,x,w]of [[0,row.modifier||'Ctrl',-172,376],[1,'V',243,235]]){
      const push=idx?.781:.441,off=idx?.965:.927;
      const press=norm(t,push,push+.142),released=norm(t,off,off+.1);
      const dep=smooth(press)-cubic(released)+.116*ringDown(t-off-.1,5,16);
      const h=177,red=idx===1;
      const img=fixed(key+'key-'+idx,w,h,()=>{
        const fills=red?['#ff7065','#ed261e','#c40b05']:['#686970','#37373b','#292a2d'];
        box(0,0,w,h,29,fade(0,0,w*.37,182,...fills),red?'#ff9a88':'#9999a1',3.4);
        box(6,5,w-12,h-13,25,null,'#ffffff29',2.7);
        centered(label,w/2,119,86,'#fff',700);
      });
      const loc=(a,b,d)=>pose(a+x,b+29*dep,d+61-50*dep);
      const side=(v,e)=>red?[.89*v+e,.12*v+.7*e,.063*v+.73*e]:[.48*v+e,.5*v+e,.53*v+e];
      faces.push(roundedEdge(w-2,h-2,28,1,-62,loc,side,7));
      faces.push([img,plane3(w,h,(a,b)=>loc(a,b,2)),1,-.54+1.72*press,.14,1]);
      if(1-exit>0)floorShade(xx+x*(1-.051*exit),yy+128,w*.575,52-23*dep,(.6+.32*dep)*(1-exit));
    }
    if(exit<1){
      alpha(1-exit,()=>{solid(faces,xx,yy);centered('+',xx+68,yy+18+17*lift,74,'#ededf3',700)});
    }
  }
  if(action==='fold')foldAction(clock);
  else if(action==='paste')pasteAction(clock);
  else dragAction(clock);
}
function showPlate(i,t) {
  const row=shots[i],start=row.frame/30,stop=i===shots.length-1?D.end:shots[i+1].frame/30;
  const u=norm(t,start,stop);
  switch(row.kind){
    case 'prompt':return promptShot(row,i,t,start);
    case 'terminal':return row.results?resultShot(row,i,t,u):panelShot(row,i,t,u);
    case 'note':case 'speech':return panelShot(row,i,t,u);
    case 'demo':case 'laptop':return screenShot(row,i,t,u);
    case 'extract':return extractShot(row,i,t,u);
    case 'compare':return comparisonShot(row,i,t,u);
    case 'badge':return badgeShot(row,i,t,u);
    case 'count':return tileShot(row,i,t,u);
    case 'handoff':return handoffShot(row,i,t,u);
    case 'swarm':return swarmShot(row,i,t,u);
    case 'pin':return pinShot(row,i,t,u);
    case 'save':return saveShot(row,i,t,u);
    case 'reveal':return revealShot(row,i,t,u);
    case 'total':return totalShot(row,i,t,u);
    case 'scan':return scanShot(row,i,t,u);
    case 'bars':return barsShot(row,i,t,u);
    case 'rank':return rankShot(row,i,t,u);
    case 'draft':return draftShot(row,i,t,u);
    case 'timeline':return timelineShot(row,i,t,u);
    case 'fan':return fanShot(row,i,t,u);
    case 'publish':return publishShot(row,i,t,u);
    case 'spread':return spreadShot(row,i,t,u);
    case 'write':return writeShot(row,i,t,u);
    case 'guide':{
      const shown=guideClock(row,t,start,stop);
      const cue=Number.isInteger(row.descriptionFrame)?row.descriptionFrame/30:null;
      if(row.point)motion.pointBelow=guideArrow(D.words,stop,cue);
      return guidePreview(row.focusCenter&&cue===null?shown:t,start,stop,row.description,()=>bundle(shown,start,stop,{
        focusCenter:row.focusCenter===true,carryFan:row.carryFan===true,
        title:row.title,sub:row.sub,side:row.side,call:row.point||row.description?'':row.call,callAt:.602,
        plates:row.images.map(k=>row.symbols?logoKey(k,384):pic(k)),accent:row.accent||'#185ce7',
        clearSides:true,layered:true,quick:row.quick!==false,compact:row.quick!==false,rush:row.rush===true,offset:.097,liftTitle:row.liftTitle??0,
        pockets:row.pockets===true,tiltCards:!!(row.labels&&row.rush),banks:row.labels&&row.rush?row.description?[[.119,12,-3],[.092,13,5],[.111,5,-3]]:[[.025,12,-3],[-.018,13,5],[-.012,5,-3]]:null,
        live:row.reveals?((index,at,q)=>liveSlip(row,i,index,t,q)):null
      }),cue);
    }
    default:
      if(typeof customShot==='function')return customShot(row,i,t,u,start,stop);
      throw Error('Define customShot in a local SOURCES file for '+row.kind);
  }
}
function scene(t) {
  paintScene(t);
  // The top of a slide can cross the two full-height caption baselines.
  // Reserve the current finish's reading band during the entire handoff.
  if(motion.full)box(-2,-2,1084,586,0,fade(0,488,0,582,BG,BG+'00'));
}
function paintScene(t) {
  const i=shots.findLastIndex(s=>s.frame<=t*30+.0001);
  const row=shots[i], a=row.frame/30, b=i+1===shots.length?D.end:shots[i+1].frame/30;
  if(!i||row.transition==='cut'||!row.transition)return showPlate(i,t);
  const stop=a+Math.min((b-a)*.481,row.seconds||(row.transition==='scatter'?(row.folds===false?.704:1.09):.353));
  if(t>=stop)return showPlate(i,t);
  const from=()=>showPlate(i-1,a-1/30),to=()=>showPlate(i,stop);
  if(row.transition==='scatter'&&row.results&&row.kind==='terminal'&&row.billow){
    return scatterTo('status-'+i,t,a,stop,from,to,{
      n:176735,dust:true,vortices:true,sideflow:true,w:1027,h:896,y:976,feather:.163,
      folds:true,billow:true,register:[221,764,249,231],
      tones:['#0c0b0c','#372f30','#92888b','#e2dbd7','#242528','#434246','#777676','#9d9496',
             '#381315','#973033','#d94138','#f54541']
    });
  }
  if(row.transition==='scatter')return scatterTo('take-'+i,t,a,stop,from,to,
    {n:row.billow?151557:row.folds===false?80431:107995,feather:.162,curl:true,
     churn:true,fine:true,folds:row.folds!==false,billow:row.billow===true});
  if(row.transition==='push')return whip(t,a,stop,from,()=>showPlate(i,t),i%2?1:-1);
  throw Error('Unknown transition for '+i);
}