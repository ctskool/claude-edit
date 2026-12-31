// Shared dimensional props and motion primitives.
function star(x,y,r,fill,stroke=null){
  c.beginPath();for(let i=0;i<10;i++){
    const a=i*PI/5-PI/2,b=i%2?.49*r:r;
    c.lineTo(x+b*Math.cos(a),y+b*Math.sin(a));
  } c.closePath();paint(fill,stroke,1.2);
}
// A directional particle handoff. The leading edge removes successive strips
// of the outgoing object and the trailing edge assembles the next one.
const trails=[
  '#fe3b2e','#8d201e','#fb261d','#400e13','#ff9271','#e7e7e5','#b5b6ba','#6e6e73','#44454b','#343438','#1f1e22','#100f12'
];
function dust(t,a,b,from,to,{colors=trails,flip=1,x=540,y=1010,w=958,h=820,density=12960}={}){
  if(t<a){from();return}
  if(t>=b){to();return}
  const p=norm(t,a,b);
  const erase=norm(p,0,.48),grow=norm(p,.51,1), amp=Math.sin(PI*p);
  const edge=(q,k)=>x+flip*(w*(.77-q*1.55)+w*.13*Math.sin(k*5+q*3)+Math.sin(q*PI)*(Math.sin(k*137+q*8)*17+Math.cos(k*91-q*12)*10+Math.sin(k*72)*12));
  function wipe(draw,q,old){
    if(q<=0){if(old)draw();return}
    if(q>=1){if(!old)draw();return}
    // Use edge pixels from the actual outgoing or incoming surface, even on photographs.
    const surface=buffer(1080,1920,draw,old?'loose-a':'loose-b');
    const sign=flip*(old?1:-1);
    const amount=Math.sin(PI*q);
    state(()=>{
      const remote=x+(old?-1:1)*flip*2000;
      c.beginPath();c.moveTo(remote,-10);
      for(let v=-10;v<=1960;v+=5)c.lineTo(edge(q,(v-y)/h),v);
      c.lineTo(remote,1960);c.closePath();c.clip();c.drawImage(surface,0,0);
    });
    if(amount<.012)return;
    const count=3800;
    for(let i=0;i<count;i++){
      const r=rand(2771+i*23),v=rand(2772+i*23),u=rand(2773+i*23);
      const sy=y+(v-.5)*h*1.103;
      const sx=edge(q,(sy-y)/h)-sign*(1+u*53);
      if(sx<0||sx>=1077||sy<0||sy>=1915)continue;
      const travel=amount*(164+117*rand(2774+i*23))*r*r;
      const a=(6.3*q+7.73*v+3.6*u);
      const px=sx+sign*travel,py=sy+travel*.61*Math.cos(a);
      const rw=2.1+10.5*(1-r),rh=1.5+4.6*u;
      const tx=rw*(1-r*.68)+r*r*16*amount;
      c.drawImage(surface,sx,sy,rw,rh,px,py,tx,rh*(1-.77*r));
    }
  }
  wipe(from,erase,true);wipe(to,grow,false);
  if(amp<.01)return;
  const parts=Array.from({length:colors.length},()=>[]);
  for(let i=0;i<density;i++){
    let u=rand(i*17)-.5, v=rand(i*17+1)-.5, tier=rand(i*17+2);
    let moment=sat((.62-u+Math.sin(v*5+u*2)*.16)/1.22);
    const lo=moment*.4,hi=.59+moment*.4;
    if(p<lo||p>hi)continue;
    const k=norm(p,lo,hi), swell=Math.sin(PI*k);
    let phi=-k*6.2+tier*.49+.194*Math.sin(15*v+9*u+3*k), cp=Math.cos(phi),sp=Math.sin(phi);
    const a1=u*cp-v*sp,b1=v*cp+u*sp;
    const tx1=.6*(1-swell)*u+.4*u+swell*(.59*a1+.12*Math.sin(v*7+k*12));
    const ty1=.6*(1-swell)*v+.4*v+swell*(.78*b1+.14*Math.sin(u*6-k*5));
    let xx=x+flip*w*(tx1+(.51-k)*.16*swell);
    let yy=y+h*ty1+Math.sin(PI*3*k)*swell*55;
    const halo=(rand(7+i*29)-.5)*(.33+.79*tier)*Math.sin(PI*k)**.445;
    xx+=80*halo*flip;yy+=63*halo*Math.sin(v*6+u*5-9*k);
    let ang=phi-1+Math.atan2(v,u)+.47*Math.sin(v*6+u*2);
    const l=(4+34*tier**3)*swell+1;
    let id=Math.floor(rand(i*17+3)*colors.length);
    parts[id].push([xx,yy,xx+flip*Math.cos(ang)*l,yy+Math.sin(ang)*l]);
  }
  const layer=buffer(1080,1920,()=>{
    parts.forEach((list,i)=>{
      c.beginPath();
      for(let j=0;j<list.length;j++){
        const [x,y,u,v]=list[j];c.moveTo(x,y);c.lineTo(u,v);
      }
      c.lineWidth=(i%3===0?2.4:i%3===1?1.7:1.1);
      c.lineCap='round';c.strokeStyle=colors[i];c.globalAlpha=i>=5&&i<=6?.62:.86;c.stroke();
    });
  },'dust');
  const blur=amp*8;
  put(layer,540,960,1,0,.68,blur);
  put(layer,540,960,1,0,.95);
}
function whip(t,a,b,first,second,dir=1){
  if(t<a){first();return}
  if(t>=b){second();return}
  const k=both(norm(t,a,b)), blur=Math.sin(k*PI)*8.9;
  const A=buffer(1080,1920,first,'whip1'), B=buffer(1080,1920,second,'whip2');
  put(A,540,960-k*967*dir,1-.15*k,-4*k,1-norm(k,.42,.86),blur);
  put(B,540,960+(1-k)*967*dir,.86+.14*k,3*(1-k),norm(k,.06,.42),blur*.76);
}
// A folding carton with hinged side panels and three real, two-sided motion samples.
// Each sample shares its exact resting position with the cover art before lift-off.
function fanInsert(vert,i,q,showBack,carryFan){
  if(typeof carryFan!=='boolean'&&(!Number.isFinite(carryFan)||carryFan<0||carryFan>1))
    throw new RangeError('Use a boolean or progress between 0 and 1 for carryFan');
  const sweep=typeof carryFan==='number'? .761+.239*sat(carryFan):q;
  if(carryFan&&i<2&&showBack&&sweep>.761){
    // Roll the two proof cards in turn. Their centers continue along
    // different paths after the prompt becomes readable.
    const right=i===1,dir=right?1:-1;
    const phase=norm(sweep,right?.839:.766,right?.998:.947);
    const pick=smooth(phase),arc=Math.sin(PI*pick);
    const over=Math.sin(PI*norm(sweep,right?.861:.796,right?1:.969));
    const hold=smooth(norm(sweep,.914,1));
    const center=rscale(radd(vert[0],vert[3]),.5);
    const strength=typeof carryFan==='number'?.658:1;
    const turn=dir*((right?13:21)*arc-7*pick+11*hold)*strength;
    const lift=dir*(right?-52:-73)*arc+36*hold;
    const drift=dir*(right?-59:-32)*arc-dir*33*hold;
    const depth=(right?86:105)*arc-126*hold;
    return vert.map(v=>{
      const arm=rot3(rsub(v,center),(-11*arc+7*hold)*strength,turn,dir*(6.7*over-5*pick+8*hold)*strength);
      return radd(radd(center,arm),rscale([drift,lift,depth],strength));
    });
  }
  return vert;
}

function bundle(t,a,b,{label='CHASE AI',title,sub,cover,plates=[],inserts=null,accent='#185ce7',side='SETUP GUIDE',live=null,call='',callAt=.602,arc=1,clearSides=false,layered=false,quick=false,compact=false,rush=false,offset=0,relief=null,register=null,liftTitle=0,banks=null,sideSize=0,tiltCards=false,pockets=false,focusCenter=false,carryFan=false}) {
  const q=norm(t,a,b),name='sleeve-'+title+'-'+side+'-'+sideSize+'-'+liftTitle+'-'+(pockets?'ink':'paper')+'-'+(rush?'rush':compact?'box':'flat');
  const elapsed=(t-a)*Math.max(1,2.23/(b-a));
  // The faster shot comes in as a flat net, viewed nearly edge-on. Its
  // angular momentum brings the back wing around last. The spine and lids
  // can already carry the weight while the reverse is still catching light.
  const fast=rush&&compact;
  // When the stage rises to clear a caption, use that space to bring the
  // middle example closer instead of letting it crowd the two side titles.
  const view=typeof motion!=='undefined'&&motion.viewport;
  const reach=view?smooth(norm((960-view.y)/view.scale+view.focus-960,463,527)):0;
  const press=compact?(fast?norm(elapsed,-.028,.388):norm(elapsed,.001,.477)):0;
  const land=compact?press:quick?norm(q,.004,.221):norm(q,layered?.031:.005,layered?.282:.213);
  const pivot=compact?smooth(norm(land,.175,.916)):quick?cubic(land):layered?smooth(land):cubic(land);
  const fold=fast?eased(elapsed,.14,.272,smooth):compact?eased(press,.291,.807,smooth):quick?eased(q,.038,.223,smooth):eased(q,layered?.039:.029,layered?.264:.213,smooth);
  // A beat for the fold, a slower orbit around the jacket, then the inserts.
  const orbitTime=q*3.071;
  const n=compact?sat((orbitTime-.287)/2.87):eased(q,.203,1.058,smooth);
  const breath=smooth(norm(q,.354,1.241));
  const flash=q<.705?-.7+2.62*norm(q,fast?.198:compact?.159:.164,fast?.487:compact?.446:.539):1.87-2.48*norm(q,.705,.986);
  const width=512,height=756,d=140,halfw=width/2,halfh=height/2;
  // Hit the back edge first, take the weight on the lower right corner,
  // then oppose the roll as the folded jacket comes to rest.
  const impact=compact?ringDown(elapsed-(fast?.436:.53),3.5,12.48):0;
  const release=smooth(norm(elapsed,fast?.335:.363,fast?.568:.574));
  const turn=fast?cubic(norm(elapsed,.015,.417)):0;
  const fall=fast?smooth(norm(elapsed,.139,.385)):0;
  const spin=compact?(41.24-14.43*Math.max(0,orbitTime-.419)-17.48*smooth(norm(orbitTime,1.351,2.231))
                   -15.98*smooth(norm(orbitTime,2.211,3.219)))*(arc/1.12):0;
  const pan=tiltCards?smooth(norm(q,.591,.969)):0;
  const yaw=fast?spin-7.97*pan+22.8*(1-turn)+4.79*(1-fall)+2.68*impact:compact?spin+8.52*(1-pivot)-20.7*Math.sin(land*PI)+2.8*impact:lerp(28,-29,n)*arc+21*(1-pivot);
  const pitch=fast?(-7.39-.182*Math.abs(spin))*fall-.91*(1-fall)-1.18*impact:compact?(-7.39-.182*Math.abs(spin))+16*(1-pivot)-7.5*Math.sin(PI*land)-1.18*impact:
                    -7.9-(layered?47:33)*(1-pivot)+2*Math.sin(PI*land);
  const roll=fast?-.198*spin-.95*Math.sign(spin)*norm(Math.abs(spin),0,9)-57.84*(1-smooth(norm(elapsed,-.016,.404)))+3.13*impact:compact?-.198*spin-.95*Math.sign(spin)*norm(Math.abs(spin),0,9)-2.77*(1-release)
                    -46.61*(1-pivot)+3.83*impact+4.71*Math.sin(PI*land):
                    (layered?-78:-56)*(1-pivot)+4.4*Math.sin(PI*land);
  const bounce=Math.sin(norm(q,.2,.305)*PI);
  const fanBack=compact&&layered?smooth(norm(q,.419,.647)):0;
  const scale=fast?.337+.665*(1-(1-norm(elapsed,-.005,.375))**1.935)+.012*release-.016*breath-.013*fanBack:compact?.342+.659*smooth(norm(land,.204,.803))+.014*release-.016*breath-.013*fanBack:
      (quick?.576+.424*pivot:layered?.203+.797*pivot:.29+.71*pivot)-.019*bounce-.046*breath;
  const body=rig(fast?-4+6*release:compact?-4+6*release-55*(1-pivot)+14.21*Math.sin(PI*land):lerp(-39,56,n)+25*(1-pivot),
       fast?-56+53*release-31*(1-turn)-7*impact-17*fanBack:compact?-56+53*release-10*(1-pivot)-7*impact-17*fanBack+15.18*Math.sin(PI*land):-17-126*(1-pivot)+11*bounce,0,scale,pitch,yaw,roll);
  // The jacket uses a longer lens than the chrome and text stages.
  const base=(u,v,z)=>{
    const p=body(u,v,z);
    return compact?[p[0],p[1],p[2]*eye/2768]:p;
  };

  const bg=compact?norm(press,.204,.91):norm(q,quick?.005:.08,quick?.176:.22);
  const leftEdge=project3(base(-253,379,65)),rightEdge=project3(base(253,379,65));
  const ground=Math.max(leftEdge[1],rightEdge[1])+960;
  if(!compact){
    room(540,1290,.9*cubic(bg));
    floorShade(517+55*n,1333,441,68,.88*pivot);
    floorShade(611+40*n,1326,323,35,.57*pivot);
  }else{
    // The key stays low at camera left. Catch the long edge as it lands and
    // let the footprint track both front corners through the entire orbit.
    const strength=smooth(norm(land,.56,.984));
    group(462+83*n,ground+28,1,0,()=>{
      box(-909,-791,1818,1582,0,glow(0,0,791,'#3e3f41','#303032','#10101000'));
    },.938*strength,.318);
    const contact=(a,b,falloff)=>{
      const dx=b[0]-a[0],dy=b[1]-a[1],angle=Math.atan2(dy,dx)*180/PI;
      const x=540+.5*(a[0]+b[0]),y=960+.5*(a[1]+b[1]);
      const w=Math.hypot(dx,dy);
      group(x,y,1,angle,()=>{
        floorShade(61,-7,w*.791,61,.386*falloff);
        floorShade(0,0,w*.643,16,.712*falloff);
        const h=3.7*falloff;
        box(-w*.51,-h,w*1.02,h*2,1,fade(-w/2,0,w/2,0,'#0000','#000c','#000e','#000b','#0000'));
      },strength);
    };
    if(strength>0){
      contact(leftEdge,rightEdge,1);
      if(spin>0)contact(project3(base(-253,379,-69)),leftEdge,.761);
      if(spin<0)contact(rightEdge,project3(base(253,379,-69)),.761);
    }
  }
  const dustP=compact?norm(elapsed,.566,1.315):norm(q,.196,.384);
  if(dustP>0&&dustP<1)for(let j=0;j<(compact?112:57);j++){
    const v=rand(j+931),k=sat(dustP*1.346-.346*v);
    const xx=540+(rand(j+872)-.5)*(465+k*470),yy=ground+11+45*rand(j+351)-92*Math.sin(PI*k)*v;
    const glitter=compact?.481+.186*Math.cos(j+39*k):.29;
    if(k>0)alpha(glitter*Math.sin(PI*k)*(1-.651*k),()=>dot(xx,yy,.583+v*1.741,j%3?'#d7d7db':'#fff'));
  }
  const front=fixed(name,768,1134,()=>{
    const w=768,h=1134;
    box(0,0,w,h,1,fade(0,0,w,0,'#070707','#04070c','#040407'));
    group(386,623,fast?.779:compact?.764:1,0,()=>box(-500,-650,1000,1300,0,glow(0,0,493,accent,accent+'75',accent+'10','#0000')),1,1.372);
    group(399,617,fast?.373:compact?.348:.506,0,()=>box(-561,-752,1122,1504,0,glow(0,0,575,'#5ca8ff64',accent+'35','#0000')),.9,1.64);
    if(compact)group(392,694,.353,-1.6,()=>box(-540,-633,1080,1266,0,glow(0,0,541,'#568fff97','#1154ea67','#0f47d100')),.79,1.4);
    if(compact){
      // Matte ink in the spine of the blue glow. Keep the grain fixed to
      // the jacket throughout the orbit, with the highlights passing over it.
      for(let i=0;i<213;i++){
        const x=379+(rand(173+i)-.5)*401,y=89+rand(4349+i)*953;
        const a=14+67*rand(93+i),w=3.5+42*rand(7671+i);
        group(x,y,1,4.32*Math.cos(i*.06+2.7),()=>{
          box(-w,-a,2*w,2*a,1,glow(0,0,a,i%4?'#0107180a':'#367dff0b','#11131800'));
        },.91);
      }
    }
    if(fast){
      // Break up the cobalt printing under the clear coat. This stays
      // attached to the cardboard and is independent of the lamp sweep.
      for(let i=0;i<536;i++){
        const x=379+(rand(6713+i)-.5)*516,y=15+rand(8918+i)*1103;
        const r=24+117*rand(3127+i),bright=i%7===0;
        group(x,y,1,6.51*Math.sin(i*3.27),()=>{
          box(-r,-r,2*r,2*r,0,glow(0,0,r,bright?'#56aaff0d':'#0307160e','#0a0a1600'));
        },.943,2.29);
      }
      group(404,623,1.185,-1,()=>{
        box(-166,-411,332,822,0,glow(0,0,169,'#4485ffe7','#135cf280','#0b1a2d00'));
      },.97,2.701);
      group(376,434,1.81,-3,()=>box(-165,-212,330,424,1,glow(0,0,167,'#146bf74c','#0a53f944','#0e479c00')),1,1.26);
      if(pockets){
        // Dyed stock with a narrow vertical highlight. Keep the print
        // fixed in UV space while the specular travels across the coat.
        box(0,0,768,1134,0,fade(0,20,0,1118,'#05050580','#00032987','#01071596','#01051035'));
        group(396,699,.37,-.43,()=>box(-221,-451,442,902,0,glow(0,0,219,'#4087efda','#184aa031','#0000')),1,3.23);
        group(397,645,.058,.063,()=>box(-91,-393,182,786,0,glow(0,0,91,'#86cfff8c','#73aeff12','#0000')),1,6.57);
        group(406,592,.462,-2,()=>box(-523,-300,1046,600,0,glow(0,0,302,'#4e8cfa84','#104ed630','#0000')),1,1.331);
        for(let j=0;j<2134;j++){
          const x=384+(rand(j*7+84)-.5)*(236+357*rand(j*7+81));
          const y=94+rand(j*7+83)*1017;
          box(x,y,1.2+rand(7*j+80)*3.6,rand(7*j+82)*16+2,.41,j%5?'#0004111d':'#9ad3ff10');
        }
      }
      segment(40,1085,183,1085,'#ececf4',7);
      segment(186,1085,231,1085,'#9096a3',7);
    }
    for(let i=0;i<27;i++) {
      let x=384+(rand(486+i)-.5)*212;let w=1.1+rand(270+i)*17;
      box(x,70,w,1040,0,fade(x,70,x,1110,'#ffffff00','#6eaaff04','#ffffff00'));
    }
    const words=title.split(' '), first=words.length>1?words.shift():sub,second=words.join(' ')||title;
    centered(label,384,layered?(compact?83:66):88,23,WH,700,624,2);
    centered(first,384,layered?(fast?284-liftTitle:compact?223:178):240,66,'#efeffc',400,641,1.8);
    centered(second,384,layered?(fast?366-liftTitle:compact?318:268):328,fast?92:compact?98:102,WH,700,645,fast?-2.31:-3.2);
    centered(side,384,layered?(fast?415+Math.max(0,sideSize-22)*.38-liftTitle:compact?357:319):388,sideSize||(compact?22:25),'#dde7ff',400,680,2);
    if(cover&&plates.length===0)put(cover,384,718,Math.min(618/cover.width,443/cover.height));
    if(!compact)text(sub,38,1024,23,'#b9c8e9',700,'left',SANS,.6,677);
    box(1,1,w-2,h-2,3,null,fade(0,0,w,h,'#dddddf','#ffffff42','#aaaaac'),3);
    segment(12,0,12,h,'#fff2',2);
  });
  const sidePanel=fixed('hinge'+title+(fast?'-print':''),210,1134,()=>{
    box(1,1,208,1132,1,fade(0,0,206,0,...(fast?['#19191c','#292a2d','#27282a','#15161a']:['#242426','#37373b','#343539','#202023'])),'#aaaab2',3);
    if(fast){
      // Longitudinal fibers and the soft reflected light in the spine.
      box(4,5,202,1123,0,fade(0,0,145,1232,'#dae0ec27','#ffffff07','#ffffff21'));
      for(let j=0;j<102;j++){
        const x=6+194*rand(14691+j);
        segment(x,41+j*.193,x,1122,'rgba(199,209,221,'+(.022*rand(1721+j))+')',.8);
      }
    }
    group(fast?114:91,567,1,90,()=>{
      text(label,-508,0,fast?47:31,WH,700,'left',SANS,1.8,254);
      const w=measure(title,42,700,SANS,1.8);
      centered(title,fast?19:3,2,fast?45:42,WH,fast?500:700,438,1.8);
      text(sub,512,0,22,'#b7b7bc',700,'right',SANS,1.8,239);
    });
  });
  const cap=fixed('lid-edge'+(fast?'-'+title:''),700,190,()=>{
    box(1,1,698,188,1,fade(0,0,0,190,'#151516','#7a7a83','#58585b','#414144','#19191b'),'#898991',3);
    if(fast){
      box(2,2,696,186,0,fade(0,0,0,190,'#27272b','#38383b','#2a2b31','#2e2e35'));
      text(label,34,108,42,WH,700,'left',SANS,2.9,271);
      text(side,672,108,31,'#d6d6d9',400,'right',SANS,.4,330);
    }
    box(14,17,671,3,1,'#ffffff25');
    box(18,176,665,3,1,'#060609');
  });
  const faces=[];
  const frontXY=(u,v,z=0)=>base(u,v,d/2+z);
  const flapA=rad(90*fold),sn=Math.sin(flapA),cs=Math.cos(flapA);
  const wrap=fast?.315*eased(elapsed,.11,.235,smooth)+.685*eased(elapsed,.191,.376,smooth):
     compact?eased(press,.358,.944,smooth):fold;
  for(const sign of [-1,1]){
    const angle=compact?(sign<0?flapA:rad(90*wrap)):(sign<0?flapA:rad(90*eased(q,.037,.239,smooth)));
    const hinge=(u,v)=>{
      const z=d/2+sign*u;
      return frontXY(sign*(halfw+Math.cos(angle)*z),v,-Math.sin(angle)*z);
    };
    const lateLid=sideSize&&banks&&clearSides&&!tiltCards;
    const lag=lateLid?(sign<0?.041:.055):0;
    const lidAngle=rad(90*(fast?eased(elapsed-lag,sign<0?.136:.154,sign<0?.284:.313,smooth):compact?eased(press,sign<0?.341:.506,sign<0?.808:.967,smooth):sign<0?eased(q,.065,.222,smooth):eased(q,.021,.171,smooth)));
    const lid=(u,v)=>{
      const z=d/2+sign*v;
      return frontXY(u,sign*(halfh+Math.cos(lidAngle)*z),-Math.sin(lidAngle)*z);
    };
    const silver=fast?Math.sin(PI*norm(q,.171,.538))**1.542:0;
    faces.push([sidePanel,plane3(d,height,hinge),.84+.16*fold+(pockets?.433:.682)*silver,flash+sign*.28,.81]);
    faces.push([cap,plane3(width,d,lid),sign<0?.964:.65,flash,.396]);
    const shadow=fixed('hinge-shadow'+sign,64,756,()=>{
      box(0,0,64,756,0,fade(sign>0?0:64,0,sign>0?64:0,0,'#00000099','#00000042','#00000000'));
    });
    const seam=(u,v)=>radd(hinge(-sign*(d/2-16)+u,v),[0,0,.6]);
    if(fold<1)faces.push([shadow,plane3(32,height,seam),1,-2,0,1-fold]);
  }
  if(wrap<1){
    const rest=(u,v)=>{
      if(compact){
        const theta=rad(90*wrap),dx=width/2+u;
        return frontXY(halfw+d*Math.cos(theta)+dx*Math.cos(theta*2),v,-Math.sin(theta)*d-dx*Math.sin(theta*2));
      }
      const dx=width/2-u;return frontXY(-halfw-cs*d-dx*Math.cos(2*flapA),v,-sn*d-dx*Math.sin(2*flapA));
    };
    const back=fixed('jacket-'+name,768,1134,()=>{
      box(0,0,768,1134,0,fade(0,0,754,1134,...(fast?['#28292d','#434449','#34363c']:['#1d232d','#0b0c12','#101119'])),'#82848e',3);
      if(fast){
        group(365,591,1,90,()=>{
          centered(label,0,0,85,WH,700,691,4);
          centered(side,0,66,38,'#c3c3ce',500,739,2);
        });
        return;
      }
      centered(label,384,457,51,WH,700,600,3);
      centered(side,384,529,34,'#aec9fc',700,655,1.4);
      for(let j=0;j<4;j++)box(133,637+36*j,412+84*Math.sin(3.674*j),9,4,'#525563');
      segment(49,1057,719,1057,'#9299ab',2);
    });
    const tail=plane3(width,height,rest);
    const light=fast?-1.02+3.8*norm(elapsed,.053,.205):compact?-1.02+3.09*norm(press,.244,.768):flash;
    faces.push([back,tail,.92,light,fast?4.935:compact?3.211:.66,1,null,fast?[.217,1,0]:null]);
    if(compact){
      const inner=fixed('jacket-inside',694,1024,()=>{
        box(0,0,694,1024,1,fade(0,3,684,958,'#4b4b50','#76767c','#505055'),'#cccdd1',3);
      });
      // The exposed reverse takes the studio light as the sheet turns.
      const face=plane3(width,height,(u,v)=>{
        const p=rest(u,v),theta=PI*wrap;
        const step=rsub(base(-Math.sin(theta)*.95,0,-Math.cos(theta)*.95),base(0,0,0));
        return radd(p,step);
      });
      faces.push([inner,face,.92,light,1.036]);
    }
  }
  faces.push([front,plane3(width,height,frontXY),1,flash,q<.705?(sideSize?.86:fast?.658:compact?.967:.83):(pockets?.453:.49),compact?eased(land,0,.053):quick?.81+.19*pivot:pivot,null,sideSize?[1.56,.396,-.302]:null]);
  // Optional project inserts receive the actual book transform, so artwork can grow
  // out of the printed area instead of fading between the two positions.
  // Clear the depth buffer behind the insert plane. The cover can never cut
  // through a raised slip. Foreground items still occlude each other in 3D.
  solid(faces);
  faces.length=0;
  if(compact&&layered&&q>(fast?.167:.146)&&q<(fast?.513:.441)){
    const sheen=norm(q,fast?.167:.146,fast?.513:.441),p=1227*sheen-242;
    const film=buffer(768,1134,()=>{
      box(0,0,768,1134,0,fade(p-(fast?198:253),682,p+(fast?197:248),541,'#ffffff00','#ffffff0a',fast?'#ffffff28':'#ffffff44','#ffffff19','#ffffff00'));
      box(0,0,768,1134,0,fade(p+(fast?155:34),682,p+(fast?239:141),660,'#ffffff00','#ffffff2a','#ffffff00'));
    },'moving-laminate');
    faces.push([film,plane3(512,756,(u,v)=>frontXY(u,v,1.071)),1,-2,0,.912*Math.sin(PI*sheen)]);
  }
  if(inserts)inserts({t,q,faces,frontXY,pivot,flash,camera:n});
    // Camera marks for the fan. Each key describes screen-space x, y,
  // height, distance toward the viewer, and local pitch, yaw and bank.
  // The corners stay on one rigid plane for every intermediate pose.
  const paths=[
    [[.486,-158,129,271,136, -1,13,-4],
     [.532,-225,117,394,251, 2,9,0],
     [.564,-239,116,418,342,3,13,-4],
     [.591,-272,103,422,311,2,10,-2],
     [.674,-304,86,399,261,0,-7,1],
     [.783,-349,77,396,181,-1,-16,3],
     [.873,-364,67,429,236,-4,-14,2],
     [.966,-375,61,444,267,-4,-21,4],
     [1.08,-361,59,443,271,-4,-29,7]],
    [[.491,176,103,231,157,0,-12,1],
     [.515,283,77,318,292,3,-22,0],
     [.542,332,81,356,348,4,-25,0],
     [.582,347,86,418,407,5,-31,2],
     [.633,323,94,412,369,2,-20,3],
     [.699,294,99,401,264,0,-6,2],
     [.817,268,104,406,227,-2,-12,3],
     [.911,246,115,402,186,-4,-13,4],
     [1.08,216,148,416,155,-2,-18,5]],
    [[.499,42,105,251,208,-3,20,0],
     [.542,57,137,406,498,-4,8,-1],
     [.572,73,141,512,758,-6,8,0],
     [.6,72,144,529,847,-4,1,-2],
     [.625,55,154,544,779,-1,1,-1],
     [.664,21,161,520,679,-1,-4,0],
     [.726,-25,164,489,546,-2,-9,3],
     [.85,-68,175,477,529,-3,-16,4],
     [1.036,-111,154,477,602,-4,-21,7]]
  ];
  const atMark=(path,now)=>{
    let j=1;
    while(j+1<path.length&&path[j][0]<now)j++;
    const lo=path[j-1],hi=path[j],left=path[Math.max(0,j-2)],right=path[Math.min(path.length-1,j+1)];
    const dt=hi[0]-lo[0],u=norm(now,lo[0],hi[0]);
    return lo.slice(1).map((val,k)=>{
      const i=k+1,s0=(hi[i]-left[i])/(hi[0]-left[0]),s1=(right[i]-lo[i])/(right[0]-lo[0]);
      return lerp(val,hi[i],smooth(u))+dt*u*(1-u)*((1-u)*s0-u*s1);
    });
  };
  const order=[0,1,2],fs=[-1,1,0];
  for(const i of order){
    const src=plates[i];if(!src)continue;
    const dir=fs[i],k=q-(i===1?offset/(b-a):0);
    // Side panels turn independently. Keep the center face visible as it
    // rises out of the jacket. It rotates last, at the top of its arc.
    const skew=Math.min(.016,.36*offset/(b-a));
    const bank=banks?.[i];
    const phase=bank?bank[0]*smooth(norm(q,.32,.412))*(1-smooth(norm(q,.694,.859))):0;
    const delayed=fast?q+phase-.039*(1-smooth(norm(q,.529,.697))):q;
    const travel=compact?(i===2?norm(delayed,.504,.566):i===1?norm(delayed-.76*skew,.486,.552):norm(delayed,.459,.532)):null;
    const r=compact?travel:quick?(i===2?norm(q,.416,.768):norm(k,.35,.623)):
       norm(q,(layered?.437:.446)+[.037,0,.075][i],(layered?.691:.738)+[.05,0,.094][i]);
    const lift=compact?smooth(r):both(r);
    const twist=fast?(i===2?norm(delayed,pockets?.581:.582,pockets?.664:.655):i===1?norm(delayed-.71*skew,.523,.631):norm(delayed,.505,.602)):compact?(i===2?norm(q,.59,.677):i===1?norm(q-.71*skew,.536,.632):norm(q,.49,.587)):
       quick?(i===2?norm(q,.487,.749):norm(k,.427,.652)):
       norm(q,(layered?.481:.51)+[.036,0,.067][i],(layered?.704:.743)+[.034,0,.074][i]);
    const launch=cubic(lift),flare=Math.sin(r*PI);
    const angle=lerp(-14*dir,dir*7,launch)+(i===1?-1:1)*180*both(twist);
    const cx=dir*(compact?139:138),cy=(i===2?(compact?115:85):102)+(pockets?(i===2?12:16):0);
    const plateBank=pockets?2.12:11;

    // One highlight across the sleeve and its three mounted samples.
    // Map the printed UVs into jacket coordinates even on the tilted cards.
    const paperSize=i===2?1.133:1;
    const fullWidth=160*paperSize,fullHeight=(i===2?226:209)*paperSize;
    const mounted=(u,v)=>rot3([u*fullWidth,v*fullHeight,0],0,-dir*13,-dir*plateBank);
    const atUV=(u,v)=>{
      const [x,y]=mounted(u-.5,v-.5);
      return .5+(cx+x)/width+.26*(.5+(cy+y)/height);
    };
    const coat=compact&&lift<.98?[lerp(atUV(1,0)-atUV(0,0),1,lift),
          lerp(atUV(0,1)-atUV(0,0),.26,lift),atUV(0,0)*(1-lift)]:null;
    // A mounted slip casts a contact shadow that follows its departure.
    // The optional die cut stays on the cover as the raised sample leaves it.
    const lastShadow=sideSize&&compact?.965:.719;
    if(compact&&lift<lastShadow){
      const spot=fixed('jacket-shadow',488,678,()=>state(()=>{
        c.filter='blur(13px)';box(40,46,408,586,21,'#000c');
      }));
      const pocket=(u,v)=>{
        const [a,b]=mounted(u,v);
        return frontXY(cx+a+17*lift,cy+b+8+23*lift,1.4+.161*i);
      };
      faces.push([spot,plane3(1.189,1.141,pocket),1,-1,0,pivot*(1-smooth(norm(lift,sideSize?.196:0,lastShadow)))]);
    }
    if(pockets&&compact&&lift>0){
      // The near lip picks up the same soft box as the sleeve. A very shallow
      // blue-black bevel keeps its silhouette visible inside a bright sweep.
      const slot=fixed('sleeve-recess',414,624,()=>{
        box(2,2,410,620,21,fade(0,0,397,617,'#122541','#00020a','#020713','#13223d'),
          fade(0,0,417,580,'#153862','#255b97','#4785cb','#89aadd'),6.1);
        box(9,10,396,601,17,fade(0,12,52,559,'#030509','#050708','#10151f','#151e31'),'#01030a',5);
        box(10,11,394,599,15,fade(0,23,0,134,'#000d','#0002','#0000'));
        box(9,11,396,599,16,null,fade(0,14,41,598,'#0008','#0002','#6a86bc6b'),3);
      });
      const over=(u,v)=>{
        const [a,b]=mounted(u,v);
        return frontXY(cx+a,cy+b,2.81+.4*i);
      };
      faces.push([slot,plane3(.989,.991,over),.973,flash,.22,smooth(norm(lift,0,.14)),null,coat]);
    }
    const mark=compact?atMark(paths[i],delayed):null;
    const fn=(u,v)=>{
      const initial=rot3([u,v,0].map(x=>x*(compact&&i===2?1.133:1)),0,-dir*13,compact?-dir*plateBank:0);
      const start=frontXY(cx+initial[0],cy+initial[1],(i===2?46:18)+initial[2]);
      if(compact){
        // Keep the rotation separate from the path of the hinge. Blending
        // four corners across a half-turn would flatten a card as it spins.
        if(lift<=0)return start;
        const [x,y,h,distance,rx,ry,rz]=mark;
        const delay=1-lift,d0=frontXY(cx,cy,i===2?46:18);
        // Keep the two labels on distinct depth planes as the lens
        // swings around the front insert. Counter-rotate the left cover.
        const rise=tiltCards?Math.sin(PI*norm(delayed,.602,.831))**2:0;
        const z=lerp(d0[2],distance+(i===2?143*rise+34*pan:i===0?81*pan:-113*pan),lift),unit=1-z/eye;
        const [x0,y0]=project3(d0);
        const kick=fast&&i===2?(17-24*reach)*Math.sin(PI*norm(q,.511,.709))+(6-14*reach)*smooth(norm(q,.55,.68)):0;
        const tuck=fast&&clearSides&&i===2?Math.sin(PI*norm(q,.494,.777))**2:0;
        // The optional description sits below the guide. Move the
        // center card clear of it, including its sweep through 90°.
        const preview=fast&&i===2&&typeof motion!=='undefined'&&motion.guidePreview||0;
        const duck=17.6*tuck-preview*(17+21*Math.sin(PI*norm(q,.5,.805))**2);
        // Keep the seconds and capacity text on the right card visible
        // throughout the close-up of the center example.
        const sidePan=(focusCenter&&i===0?-18*Math.sin(PI*norm(q,.69,.919))**2:0)+(focusCenter&&i===1?(88*smooth(norm(q,.671,.802))+35*smooth(norm(q,.818,1))):0)+pan*(i===2?-3:i===0?-26:18)+rise*(i===2?7:i===0?-13:24);
        const center=[lerp(x0,x+sidePan,lift)*unit,lerp(y0,y-(call?56:0)-kick+duck+(pockets&&i===2?11.3+15.9*smooth(norm(q,.532,.586))*(1-smooth(norm(q,.607,.667)))+16.5*smooth(norm(q,.666,.794)):0)+(i===2?rise*(29-19*preview)+23*pan*(1-preview)+(tiltCards?36-14*preview:0)*Math.sin(PI*norm(q,0.523,0.755))**2:9*pan*dir),lift)*unit,z];
        const surge=sideSize&&i===2?.1*Math.sin(PI*norm(delayed,.609,.722))**2:(i===2?.093*rise+.026*pan:0);
        const magnify=fast&&i===2?1+surge+(.056+.048*reach)*Math.sin(PI*norm(q,.511,.711))+(.02+.018*reach)*smooth(norm(q,.55,.68)):1;
        const size=lerp(scale*(i===2?1.133:1),(magnify-.079*preview-(pockets&&i===2?.059+.044*smooth(norm(q,.66,.816)):0))*(h-39*tuck)/(i===2?226:209)*unit,lift);
        const extra=bank?bank[1]*Math.sin(PI*norm(twist,.48,1))+bank[2]*ringDown(delayed-.696,8.23,30.988):0;
        // Let the center card show its thin edge for a couple of frames.
        // Both halves meet at exactly 90 degrees on the turn.
        const rotation=pockets&&i===2?smooth(twist)+.0705*Math.sin(TAU*twist)*Math.sin(PI*twist)**2:smooth(twist);
        const tilt=(i===1?-1:1)*(180*rotation+extra);
        const raw=rot3([u*size,v*size,0],0,-dir*13*delay+tilt,-dir*plateBank*delay);
        const p=rot3(raw,lerp(pitch,rx+dir*pan*3.9,lift),
          lerp(yaw,ry-(i===2?6.83:i===1?16.88:8.18)*pan+(i===0?3.81:-5.17)*rise,lift),
          lerp(roll,rz+(i===2?-.51:3.48)*pan+dir*2.283*rise,lift));
        return radd(center,[p[0],p[1],p[2]*lerp(eye/2768,1,lift)]);
      }
      const theta=angle-(twist>=.5?(i===1?-1:1)*180:0);
      const sway=16*Math.sin((1+i)*.79+q*12.7);
      const orbit=smooth(norm(q,.707,1));
      // Text on the two side panels needs a clear lane even at maximum yaw.
      // Anchor each screen center in projected units, then undo the projection
      // before rotating the corners. Front-to-back parallax is retained.
      const glide=layered?both(norm(q,quick?.654:.694,.939)):0;
      const surge=compact?smooth(norm(q,.52,.608))*(1-smooth(norm(q,.655,.831))):0;
      const parallax=compact?49*Math.sin(q*12.7+i*.58)*orbit:0;
      const depth=(i===2?(compact?368:439)+(quick?(compact?147:244):204)*glide+172*surge:248-96*glide+parallax)+47*flare+dir*(168-286*n);
      const original=dir*270-37+71*n+dir*29*flare+sway+(i===2?31:-18)*(2*orbit-1);
      const turnX=i===2?24-97*orbit:-39*orbit;
      const centerX=compact?(dir*(323+12*glide)+turnX+dir*13*flare+sway*.411)*(1-depth/eye):clearSides?(dir*(334-11*glide)+21*(2*orbit-1)+dir*19*flare+sway*(compact?.866:.53))*(1-depth/eye):original;
      const step=layered?smooth(norm(q,compact?.431:.458,compact?.601:.776)):0;
      const high=98+(i===2?5:0)-20*flare+13*Math.sin(q*12+i)-8*orbit*dir;
      // Stagger in depth. Lift the outside examples to leave a visible pocket
      // for the approaching middle panel and space below it for the CTA.
      const stagger=quick?(i===2?(compact?74:83)-(compact?14:11)*glide+11*Math.sin(q*12)+7*surge:(compact?59:42)+23*dir*(1-1.84*orbit)+18*Math.sin(q*13+i)):
                        i===2?34+26*glide-6*Math.sin(q*16):8+22*dir*(1-1.75*orbit)+12*Math.sin(q*13+i);
      const end=radd([centerX,lerp(high,stagger,step),
                      depth],rot3([u*(i===2?1.694:compact?1.742:1.696),v*(i===2?1.694:1.696),0],1.4,theta+(compact?36-59*n:20-38*n)*launch,dir*(compact?3.9:2.55)-3.1+5.6*n+1.36*Math.sin(12*q+i)));
      return rmix(start,end,lift);
    };
    // Select the material on the visible face by projected winding, so
    // the switch coincides with an actual edge and works off the optical axis.
    let vert=plane3(160,i===2?226:209,fn);
    let showBack=twist>=.5;
    if(compact&&twist>.06){
      const [o,a,b]=vert.map(project3);
      showBack=(a[0]-o[0])*(b[1]-o[1])<(a[1]-o[1])*(b[0]-o[0]);
      if(showBack)vert=[vert[1],vert[0],vert[3],vert[2]];
    }
    if(focusCenter&&i===2&&showBack&&q>.657){
      // Make the prompt legible while both neighboring examples keep moving.
      const pick=norm(q,.657,.804),take=smooth(pick);
      const ease=Math.sin(PI*pick),hold=norm(q,.804,1);
      const d=917+17*Math.sin(PI*hold),unit=1-d/eye;
      const head=rig(unit*(-27+5*hold),unit*(22-28*hold),d,unit*(1-.022*hold),
                     4.2-6.9*hold-11*ease,-4.5+10.7*hold+11*ease,-2.7+3.1*hold);
      const pose=plane3(504,733,head);
      vert=pose.map((v,k)=>rmix(vert[k],v,take));
      for(const item of faces){
        if(!item||item.length<2)continue;
        item[2]=(item[2]??1)*(1-.356*take);
        item[4]=(item[4]??0)*(1-.423*take);
      }
    }
    vert=fanInsert(vert,i,q,showBack,carryFan);
    const pad=live&&showBack?live(i,t,q):null;
    const panel=pad||fixed('sample-'+name+'-'+i,414,624,()=>{
      box(1,1,412,622,21,fade(0,0,380,524,'#141417','#080809','#171719'));
      cut(1,1,412,622,21,()=>put(src,207,310,Math.min(379/src.width,545/src.height)));
      box(2,2,410,620,21,null,fade(0,0,412,619,...(fast?['#4987c9','#9cbee6','#3e73b6']:['#5ca3ff','#bbdcff','#438bea'])),fast?pockets?4.13:5.15:4);
    });
    if(compact&&lift<.978){
      // A shortened virtual image in the polished coating. Keep the actual
      // hinge point of each sample as the contact line on the jacket.
      const bounce=buffer(414,345,()=>{
        c.translate(0,345);c.scale(1,-1);
        c.drawImage(panel,0,279,414,345,0,0,414,345);
        c.globalCompositeOperation='destination-in';
        box(0,0,414,345,0,fade(0,0,0,345,'#fff0','#fff2','#fff8','#fffa'));
      },'jacket-reflection-'+i);
      const bottom=i===2?128.03:104.5;
      const reflected=(u,v)=>{
        const edge=rot3([u,bottom,0],0,-dir*13,-dir*plateBank);
        return frontXY(cx+edge[0]+.053*(v+47),cy+edge[1]+v+46,2.35);
      };
      faces.push([bounce,plane3(160,94,reflected),.903,flash,.237,(fast?.313:.477)*pivot*(1-lift)]);
    }

    // The lit edge is visible even on the single frame when a card is edge on.
    const rim=fixed('steel-card-edge',352,12,()=>{
      box(0,0,352,12,0,fade(0,0,352,0,'#757780','#f3f6ff','#80838b','#b3bdcc','#54585e'));
    });
    const [tl,tr,bl,br]=vert;
    const e1=rsub(tr,tl),e2=rsub(bl,tl);
    const normal=[e1[1]*e2[2]-e1[2]*e2[1],e1[2]*e2[0]-e1[0]*e2[2],e1[0]*e2[1]-e1[1]*e2[0]];
    const sign=normal[2]<0?1:-1;
    const into=rscale(normal,sign*(2.61+(pockets?1.53:3.34)*launch)/Math.max(.001,Math.hypot(...normal)));
    const reverse=vert.map(p=>radd(p,into));
    if(lift>.087&&!layered){
      for(const [u,v] of [[0,1],[1,3],[3,2],[2,0]])faces.push([rim,[vert[u],vert[v],reverse[u],reverse[v]],sideSize?.976:.87,flash,sideSize?1.39:1.02,pivot]);
    }
    if(layered&&lift>.02){
      const face=(u,v,z)=>{
        const a=u/160+.5,b=v/(i===2?226:209)+.5;
        const mid=rmix(rmix(tl,tr,a),rmix(bl,br,a),b);
        return radd(mid,rscale(into,-z/6));
      };
      faces.push(roundedEdge(159,i===2?225:208,7.6,-.13,-5.86,face,null,pockets?.386:.51));
    }
    const impulse=Math.sin(PI*twist)**6;
    if(!layered&&impulse>.04&&lift>.13){
      const pos=project3(rscale(radd(tl,br),.5));
      const trail=buffer(414,624,()=>put(panel,207,312,1,0,.74,7),'lip-trail-'+i);
      put(trail,540+pos[0]-dir*28*impulse,960+pos[1]+21*impulse,.267+lift*.36,dir*3,.136*impulse,14,.611);
    }
    faces.push([panel,vert,1,compact&&launch>.5?-.632+2.53*norm(q,.645+.026*i,.796+.046*i):flash,(fast?.784:compact?1.077:.83)*(1-launch)+(compact?(pockets?.138:.225)*launch:0),quick?.89+.11*pivot:pivot,null,coat]);
    if(lift>.18){
      const bottom=project3(rmix(bl,br,.5));
      floorShade(540+bottom[0],Math.max(ground+3,967+bottom[1]),(compact?119:168)+16*launch,compact?16:26,(compact?.317:.62)*lift);
    }
    if(twist>.5&&twist<.77){
      const k=norm(twist,.5,.77);
      faces[faces.length-1][3]=k*2-.33;faces[faces.length-1][4]=.63;
    }
    if(register)register(i,vert,showBack);
    if(relief&&showBack)relief(i,t,q,vert,faces);
  }
  if(faces.length)solid(faces);
  if(call&&q>callAt){
    const u=norm(q,callAt,callAt+.103);
    group(540,(compact?(layered?1410:1401):1374)+21*(1-cubic(u)),.8+.2*bump(u),0,()=>{
      const w=Math.min(945,measure(call,65,700,SANS,-.6)+97);
      if(compact){
        shadow(()=>centered(call,0,21,65,WH,700,886,-.91),16,7,'#000f');
      }else{
        shadow(()=>box(-w/2,-65,w,106,53,'#f9f9fa'),19,8,'#0006');
        centered(call,0,10,65,'#131315',700,861,-.6);
      }
    },cubic(u));
  }
}
function mac(w,h,name,{light=false,paper=false,bg=null,r=25,bar=56,lights=true}={}){
  const body=bg||(light?'#f2f2f1':'#0c0c0e');
  const consoleDark=body==='#1e1f24',slate=body==='#1f2225';
  box(1,1,w-2,h-2,r,body);
  cut(1,1,w-2,h-2,r,()=>{
    box(0,0,w,bar,0,light?fade(0,0,0,bar,'#c6c6c9','#e1e1e3'):consoleDark?'#303038':slate?fade(0,0,0,bar,'#38383e','#303037','#2e3034'):'#1b1a1f');
    segment(0,bar,w,bar,light?'#b9b9ba':'#08080b',1.1);
    if(lights)['#fb5f55','#f6b628','#26c345'].forEach((col,i)=>dot(bar*.61+i*bar*.57,bar/2,bar*.19,col,null));
    const font=bar*.48,wt=paper?400:700;
    if(paper){
      const x=w/2-measure(name,font,wt)/2-13;
      box(x-23,bar*.225,bar*.4,bar*.55,3,'#e5e5e4','#575859',1.6);
      for(let i=0;i<3;i++)segment(x-18,bar*(.37+.12*i),x-6,bar*(.37+.12*i),'#777779',2);
    }
    centered(name,w/2+(paper?11:0),bar*.684,font,light?'#27282a':'#b1b1b8',wt,w*.64);
  });
  box(1.5,1.5,w-3,h-3,r,null,fade(0,0,0,h,'#ffffff21','#ffffff0c','#ffffff03'),1.63);
}
function spinMark(x,y,r,t,color='#ff4644'){
  group(x,y,1,t*180,()=>{
    const spikes=[4,6,8,10,12,12,12,12,12,12,12,10,8,6][Math.floor(t*11)%14]||10;
    for(let i=0;i<spikes;i++)group(0,0,1,i*360/spikes,()=>box(-2.5,-r,5,r+1,2.5,color));
  });
}
function promptLine(w,y,copy,bar=62,size=41){
  box(1,y,w-2,bar,0,'#343434');
  mono('›',32,y+bar*.73,48,'#a0a0a5',700);
  mono(copy,79,y+bar*.73,size,'#f8f8fa',500,w-104);
}
function consoleFoot(w,h,t,label='? for shortcuts',col='#ff433b'){
  segment(1,h-132,w-1,h-132,'#818187',2);
  mono('❯',32,h-78,40,col,700);
  if(Math.floor(t*2.7)%3!==2)box(84,h-113,22,47,0,'#f7f7f7');
  segment(1,h-51,w-1,h-51,'#737379',2);
  mono(label,33,h-15,25,'#909094',500,w-60);
}
function type(s,t,a,b,caret=false){
  const k=norm(t,a,b), n=Math.floor(k*s.length+.2);
  return s.slice(0,n)+(k<1&&caret?'▌':'');
}
function check(x,y,r,progress=1,color='#64d993',line=6){
  const p=sat(progress);
  if(!p)return;
  c.beginPath();c.moveTo(x-r,y-.05*r);
  c.lineTo(x-r+Math.min(1,p/.32)*r*.71,y+r*(.68*Math.min(1,p/.32)-.05));
  if(p>.32)c.lineTo(x+r*(-.29+1.36*((p-.32)/.68)),y+r*(.63-1.48*((p-.32)/.68)));
  paint(null,color,line);
}
function task(w,h,name,done=0,on=false,size=50){
  shadow(()=>box(2,2,w-4,h-4,12,on?'#242429':'#1b1b20',null),14,13,'#000b',7);
  box(2,2,w-4,h-4,12,null,fade(0,0,0,h,'#ffffff3d','#ffffff05'),1.4);
  if(done>0)check(52,h/2,18,done,'#72d899',6);
  else box(34,h/2-18,36,36,0,on?'#f8f8fa':null,on?'#f8f8fa':'#818087',5);
  mono(name,95,h/2+size*.35,size,on?'#f9f9fa':'#c4c4c8',700,w-120);
}
function note(w,h,name,rows,opts={}){
  const {size=42,step=size*1.34,bar=60}=opts;
  mac(w,h,name,{light:true,paper:true,lights:false,bar,r:20,bg:'#f0f0ef'});
  let y=bar+size*1.75;
  for(const row of rows){
    let [s,bold=false,color='#151515']=Array.isArray(row)?row:[row];
    if(s)mono(s,41,y,size*(bold?1.22:1),color,bold?700:500,w-79);
    y+=bold?step*1.25:step;
  }
}
function cursor(x,y,s=1,tap=0,angle=0,edge=3.7){
  group(x,y,s,angle,()=>{
    if(tap>0&&tap<1)alpha(1-tap,()=>dot(0,0,66*tap,null,'#3186ff',6));
    shadow(()=>shape('M0 0 L6 57 L19 43 L29 65 L41 60 L31 39 L51 38 Z','#121214','#f8f8fa',edge),5,3,'#0007');
  });
}
function paintIcon(key,x,y,w,h=w,ink=null){
  const img=pic(key);
  if(!ink)c.drawImage(img,x-w/2,y-h/2,w,h);
  else{
    const tile=fixed('brand'+key+ink,384,384,()=>{
      c.drawImage(img,0,0,384,384);
      c.globalCompositeOperation='source-in';box(0,0,384,384,0,ink);
    });
    c.drawImage(tile,x-w/2,y-h/2,w,h);
  }
}
function browser(w,h,title,url,render){
  mac(w,h,'',{light:true,bar:53,r:20});
  cut(2,1,w-4,h-3,19,()=>{
    box(118,8,316,54,12,'#f9f9f9');
    dot(146,32,11,'#52555a');text(title,170,40,24,'#17171a',400,'left',SANS,0,235);
    text('×',406,40,24,'#5b5b60',400);
    text('+',458,40,31,'#27272a',400);
    box(0,52,w,56,0,'#fafafa');
    text('‹   ›   ⟳',24,90,31,'#52525b',700);
    box(156,60,w-220,40,21,fade(156,0,w,0,'#ebebee','#f4f4f5'));
    box(174,74,15,13,3,'#424248');box(177,68,9,11,4,null,'#43434b',2);
    text(url,202,88,22,'#2a2a2c',400,'left',SANS,0,w-286);
    for(let n=0;n<3;n++)dot(w-32,73+n*8,2.5,'#414147');
    segment(0,109,w,109,'#c3c3c7');
    cut(0,110,w,h-110,0,()=>{c.translate(0,110);render()});
  });
}
function floorShade(x,y,w,h,amount=1){
  group(x,y,w/300,0,()=>box(-300,-300,600,600,0,glow(0,0,300,'#000e','#0007','#0000')),amount,h/300);
}
function laptop(screen,x,y,s=1,open=1,rz=0,glare=.05){
  // Hinge at the rear of the keyboard. The lid rotates through a right angle.
  const base=fixed('macBase',964,350,()=>{
    box(1,4,962,343,18,fade(0,0,962,0,'#aaa9a8','#515255','#494a4e','#66676b','#494949','#aeaead'));
    box(2,0,960,322,16,fade(0,0,0,322,'#454548','#707174','#646467'));
    box(62,19,840,182,11,'#1b1c20');
    for(let r=0;r<6;r++){
      const row=[15,14,14,13,13,10][r];
      for(let j=0;j<row;j++){
        const w=824/row;
        let xi=70+w*j,ww=w-4;
        if(r===5&&j>=3&&j<7){if(j!==3)continue;ww=w*4-4}
        box(xi,25+r*29,ww,26,4,fade(0,25+r*29,0,50+r*29,'#3d3e43','#303035'),'#4c4d51',.9);
      }
    }
    box(300,209,364,106,9,'#505155','#77787d',2);
    segment(50,323,914,323,'#adaeb4',1);
  });
  const outer=buffer(956,588,()=>{
    box(1,1,954,586,26,fade(0,0,960,0,'#73737b','#27272a','#87898f'));
    box(4,4,948,579,24,'#111115');
    cut(21,22,914,538,10,()=>{
      box(21,22,914,538,0,'#080809');
      if(screen)c.drawImage(screen,21,22,914,538);
      box(21,22,914,538,0,fade(160,25,680,564,'#fff0','rgba(255,255,255,'+glare+')','#fff0'));
    });
    dot(478,12,4,'#3c3e45');
  },'lid');
  group(x,y,s,rz,()=>{
    floorShade(0,231,660,107,.88);
    plane(base,0,126,1,46,0,0,1,1770);
    const p=sat(open), a=p*1.98;
    if(a<1.15){
      const lid=fixed('cover',958,560,()=>{
        box(1,1,956,558,21,fade(12,0,840,620,'#a1a1a5','#89898e','#b2b1b3'),'#c3c3c7',2);
        box(462,260,36,40,6,'#74757b');
      });
      const h=Math.max(4,263*Math.cos(a*1.36));
      put(lid,0,h/2,1,0,1,0,h/560);
    }else{
      const f=Math.max(.004,Math.sin((a-1.15)*1.78));
      put(outer,0,-281*f,1,0,1,0,.96*f);
    }
  });
}
function tokenTile(x,y,s,face=RED,label='',alphaValue=1){
  if(s<=.3||alphaValue<=0)return;
  const key='tile'+face;
  const tile=fixed(key,80,80,()=>{
    if(face==='off'){
      box(1,1,78,78,10,fade(0,0,0,79,'#050505','#090909','#0b0b0b'));
      segment(13,76,67,76,'#191919',2);
      return;
    }
    let cols=face===RED?['#ff7065','#ed261e','#e51008','#c40b05']:face==='white'?['#fff','#f3f3f5','#e2e2e3','#c1c1c3']:face==='ocean'?['#78c9ff','#40b2f8','#2797e9','#1974c9']:[face,face,face,'#121318'];
    box(1,4,78,76,11,'#070708');
    box(2,1,76,75,10,fade(0,1,0,76,...cols),fade(0,1,73,75,'#fff8','#fff2','#70040382'),1.85);
    segment(12,3,66,3,'#ffffff75',1.8);
    if(face===RED){segment(3,12,3,61,'#ff8d87',1.8);box(3,2,74,71,9,glow(54,64,59,'#6c080e48','#ae13120f','#f00c0000'))}
    box(4,5,71,68,9,null,fade(0,5,0,75,'#ffffff22','#ffffff00','#0001','#0002'),1);
  });
  alpha(alphaValue,()=>{
    c.drawImage(tile,x-s/2,y-s/2,s,s);
    if(label&&s>=23)mono(label,x+s*.37,y+s*.33,s*.245,face===RED?'#ff8b83':'#65656c',500,s*.85,'right');
  });
}
function plotRing(x,y,r,p,color='#ee392e',base='#27272a',weight=12){
  dot(x,y,r,null,base,weight);
  if(p>0){c.beginPath();c.arc(x,y,r,-PI/2,TAU*sat(p)-PI/2);paint(null,color,weight)}
}
function tiltIn(t,a,b,src,x,y,s=1,angle=-3){
  let u=norm(t,a,b);
  if(u<=0)return;
  let k=cubic(u);
  plane(src,x+(1-k)*86,y+352*(1-k),s*(.70+.3*bump(u)),60*(1-k),0,angle*(1-k),k);
}