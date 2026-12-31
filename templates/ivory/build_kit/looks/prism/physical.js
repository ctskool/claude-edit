// Reusable solids. Distances are pixels at the design plane. Roll is in degrees.
// All trajectories are pure functions of elapsed time, including the aftermath of a hit.
function ringDown(t,hz=4,damping=9){
  return t<=0?0:Math.sin(t*TAU*hz)*Math.exp(-damping*t);
}
function fileLeaves(){
  return [0,1,2].map(i=>fixed('stock-leaf'+i,387,297,()=>{
    box(3,4,381,290,11,fade(3,4,18,287,'#fff','#e7e9ee','#adaeb6'),'#cac8ce',3);
    box(37,37,84,23,2,i===1?'#ff5b24':'#666970');
    for(let j=0;j<6;j++)box(37,81+28*j,163+139*rand(513+j+i*99),9,4,'#797b84');
  }));
}
function paperFolder(x,y,s,{open=.5,rx=-12,ry=-16,rz=0,top=null,back=null,papers=[],lit=0,sweep=-2,alpha:op=1,stageSpace=false}={}){
  if(s<.001||op<.001)return;
  const base=rig(0,0,0,s,rx,ry,rz),faces=[];
  if(!back)back=fixed('manila-rear',460,340,()=>{
    shape('M6 28 Q6 6 27 6 H159 Q174 6 182 18 L198 43 H432 Q454 43 454 66 V310 Q454 334 431 334 H28 Q6 334 6 312Z',
       fade(0,6,0,335,'#ffd066','#efa530','#c98326','#aa5e1b'),'#f9c361',3);
    segment(33,12,151,12,'#fff2bd',3);
    box(198,56,229,16,7,'#aa68215c');
  });
  if(!top)top=fixed('manila-front',460,245,()=>{
    box(4,3,452,238,24,fade(0,3,0,240,'#ffdf86','#ffc655','#f0ad2f','#e5961e'),'#ffdf9b',4);
    box(11,12,438,217,15,fade(10,3,329,235,'#fff3','#fff0','#a069141b'),'#ffd88f80',2);
    box(43,46,167,18,6,'#a0541f66');
    box(43,80,97,13,6,'#e39827');
    segment(27,8,428,8,'#fffbdc',4);
    segment(24,231,436,231,'#90521168',3);
  });
  const pitch=rad(3+42*open),rear=(u,v)=>base(u,v,-14),front=(u,v,z=0)=>base(u,172+(v-122)*Math.cos(pitch)-Math.sin(pitch)*z,17+(122-v)*Math.sin(pitch)+z*Math.cos(pitch));
  const depth=(fn,w,h,src,amount,steps,gloss)=>{
    for(let i=steps;i>=0;i--){
      const k=i/steps;
      const face=plane3(w,h,(u,v)=>fn(u,v,-amount*k));
      faces.push([src,face,i===0?1:.59+.28*k,sweep,i===0?gloss:.2]);
    }
  };
  const hinge=fixed('folder-hinge',461,63,()=>box(0,0,461,63,0,fade(0,0,0,63,'#785639','#352e2c','#131316')));
  faces.push([hinge,[rear(-217,155),rear(217,155),front(-217,111),front(217,111)],.84]);
  depth((u,v,w)=>base(u,v,-14+w),460,340,back,8,3,.38);
  for(let i=0;i<papers.length;i++){
    const {src,tx=0,ty=0,z=2*i,w=380,h=303,roll=0,tip=0,yaw=0,alpha=1}=papers[i];
    const move=(u,v)=>{
      const [a,b,c]=rot3([u,v,0],tip,yaw,roll);
      return base(a+tx,b+ty,z+c);
    };
    const corners=plane3(w,h,move);
    // Move a flying sheet from the stage's camera centre into the moving
    // folder's coordinate system without changing its projected shape.
    const {incoming,seat=1}=papers[i];
    if(incoming&&seat<1){
      for(let j=0;j<4;j++){
        const [a,b,d]=incoming[j],ratio=1-d/eye;
        corners[j]=rmix([a+(540-x)*ratio,b+(960-y)*ratio,d],corners[j],seat);
      }
    }
    faces.push([src,corners,1-.043*(papers.length-i-1),sweep,.39,alpha]);
  }
  depth(front,460,245,top,10,4,.69);
  if(lit>0){
    const mark=buffer(176,172,()=>{
      dot(88,86,77,'#115832');check(86,90,42,cubic(lit),'#91f0b0',16);
    },'folder-check');
    faces.push([mark,plane3(176,172,(u,v)=>front(u,v,4)),1,-2,.6,lit]);
  }
  alpha(op,()=>solid(faces,x,y,1,stageSpace));
  const screen=p=>{const [a,b]=project3(p);return [x+a,y+b]};
  return {front:plane3(452,236,front).map(screen),back:plane3(452,338,rear).map(screen)};
}
// A closed shackle sits in two holes. Its open end turns toward the viewer before it drops.
// A bevel follows four straight sections and four circular corners. "place"
// maps local coordinates into the object's own frame, including scale and roll.
// The shader receives per-vertex light so the highlight travels through a turn.
function roundedEdge(w,h,r,front,back,place,metal=null,bevel=1.2){
  const radius=Math.min(r,w/2,h/2),W=w/2-radius,H=h/2-radius;
  const center=[[W,-H],[W,H],[-W,H],[-W,-H]];
  const half=(front+back)/2,amount=Math.min((front-back)*.429,bevel);
  return surfaceMesh(4*21,7,(u,v)=>{
    const q=4*u,idx=Math.floor(q)%4;
    const turn=Math.min(1,(q-Math.floor(q))*21/10);
    const run=sat(((q-Math.floor(q))*21-10)/11);
    const a=(idx+turn-1)*PI/2,cos=Math.cos(a),sin=Math.sin(a);
    const p=rmix(center[idx],center[(idx+1)%4],run);
    const t=sat((Math.abs(v-.5)-1/14)*7/3)*PI*.5;
    const inset=amount*Math.cos(t),d=1-2*Number(v<.5);
    const x=p[0]+cos*(radius+inset),y=p[1]+sin*(radius+inset);
    const z=half+d*((front-back)/2-amount+amount*Math.sin(t));
    const point=place(x,y,z),other=place(x+cos*Math.cos(t),y+sin*Math.cos(t),z+d*Math.sin(t));
    const delta=rsub(other,point),n=rscale(delta,1/Math.max(.00001,Math.hypot(...delta)));
    const [nx,ny,nz]=n;
    const spec=Math.pow(Math.max(0,-.341*nx-.734*ny+.587*nz),23);
    const stripe=Math.pow(Math.max(0,.857*nx-.045*ny+.513*nz),32);
    const light=.415+.286*(1-.65*ny-.33*nx+.47*nz)+.143*Math.sin(v*12+u*7);
    const edge=.298*spec+.31*stripe;
    const color=metal?metal(light,edge,u,v,n):[.89*light+edge,.915*light+edge,light+edge];
    return [point,color];
  });
}
// Ten machined faces. Each front bevel, shoulder and side wall shares
// the same star's vertices. The narrow studio softbox sweeps across
// facets in camera space. The casting has a solid back on the turn.
function metalStar(cx,cy,r,yaw=0,pitch=0,roll=0,pass=0,seat=1){
  if(r<.05||seat<.001)return;
  const move=rig(0,0,0,r,pitch,yaw,roll);
  const faces=[];
  const unit=v=>rscale(v,1/Math.max(1e-7,Math.hypot(...v)));
  const normal=(p,q,o)=>{
    const [a,b,c]=rsub(q,p),[d,e,f]=rsub(o,p);
    return unit([b*f-c*e,c*d-a*f,a*e-b*d]);
  };
  const light=2.66*pass-1.4;
  const vertex=(j,r,z)=>{
    const a=j*PI/5-PI/2,len=r*(j%2?.465:1);
    return [len*Math.cos(a),len*Math.sin(a),z];
  };
  for(let i=0;i<10;i++){
    const dir=i%2?-1:1;
    const petal=Math.floor((i+1)/2)%5;
    const radial=petal*TAU/5-PI/2,dx=Math.cos(radial),dy=Math.sin(radial);
    const open=1-smooth(norm(seat,[.064,.007,.086,.189,.357][petal],.788+.206*petal/4));
    const local=point=>{
      if(open<.002)return move(...point);
      const [u,v,z]=point,along=u*dx+v*dy,across=v*dx-u*dy;
      const a=rad(84*open),D=along*Math.cos(a)-z*Math.sin(a);
      const height=z*Math.cos(a)+along*Math.sin(a);
      return move(dx*D-dy*across*.991,dy*D+dx*across*.991,height);
    };
    function quad(p0,p1,p2,p3,material,sign=1){
      const a=local(p0),b=local(p1),d=local(p2),e=local(p3);
      const [nx,ny,nz]=rscale(normal(a,b,e),sign);
      const side=material===2;
      const spec=Math.pow(sat(.271*nx-.513*ny+.843*nz),21);
      const reflect=Math.pow(sat(-.428*nx-.156*ny+.89*nz),36);
      const base=side?.572:.78;
      const level=base+(side?.154:.197)*nz-.138*ny-.094*nx;
      const stripe=.149*Math.sin(nx*7.89+ny*3.58+2.78*pass);
      faces.push(surfaceMesh(4,3,(u,v)=>{
        const point=rmix(rmix(a,b,u),rmix(d,e,u),v);
        const x=point[0]/r,y=point[1]/r;
        const dist=x+.31*y-.46*nx+ny*.084-light;
        const hot=Math.exp(-31*dist*dist);
        const peak=hot*(side?.326:.726)+spec*.318+reflect*.411;
        if(material===1){
          const a=.942-.097*ny+.137*Math.sin(5*nx+4*ny);
          return [point,[a+peak,.808*a+.8*peak,.314*a+.934*peak]];
        }
        const k=(level+stripe+.068*x-.06*y)*(side?.844+.154*Math.sin(7.22*v):.97+.047*dir);
        return [point,[.396+.754*k+peak,.05+k*.739+peak*.876,.027+.153*k+.781*peak]];
      }));
    }
    const ll=vertex(i,.913,.103),lr=vertex(i+1,.913,.103);
    const ml=vertex(i,1,.047),mr=vertex(i+1,1,.047);
    const bl=vertex(i,1,-.064),br=vertex(i+1,1,-.064);
    const n=[0,0,.331],m=[0,0,-.102];
    quad(ll,lr,n,n,0);
    quad(ml,mr,ll,lr,1);
    quad(bl,br,ml,mr,2);
    quad(br,bl,m,m,2);
  }
  solid(faces,cx,cy);
}

// Brushed nickel key. The bow, its hole and the grooved blade are closed
// surfaces in the same coordinate system as the latch and its brass body.
// Positive z runs toward the handle. The tip is at the origin.
function keyMesh(faces,map,travel=0){
  const center=map(0,0,0);
  const vectors=[[1,0,0],[0,1,0],[0,0,1]].map(axis=>{
    const p=rsub(map(...axis),center);
    return rscale(p,1/Math.max(.000001,Math.hypot(...p)));
  });
  const albedo=(nx,ny,nz,br,grain)=>{
    const [ax,ay,az]=vectors;
    const g=1/Math.max(.00001,Math.hypot(nx,ny,nz));
    const x=(ax[0]*nx+ay[0]*ny+az[0]*nz)*g;
    const y=(ax[1]*nx+ay[1]*ny+az[1]*nz)*g;
    const z=(ax[2]*nx+ay[2]*ny+az[2]*nz)*g;
    const f=.5+.5*Math.sin(10.5*x-3.33*y+1.86*z+grain+.472*travel);
    const l=Math.pow(sat(-.585*x-.694*y+.438*z),19);
    const r=Math.pow(sat(.624*x-.429*y+.652*z),11);
    const level=br*(.42-.128*y+.171*z+.254*f+.731*l+.616*r);
    const gold=sat(-y*.24-.652*z)*br;
    return [level*.951+.158*gold,level*.98+.062*gold,level*1.05+.018-.095*gold];
  };
  const at=(x,y,z,a,b,c,br=1)=>[map(x,y,z),albedo(a,b,c,br,.0163*z+.081*y+.028*Math.sin(16*y+3*z))];
  const bands=[[0,-4,4],[13,-16,17],[21,-16,17],[29,-16,5],[39,-16,18],[43,-16,17],
               [56,-16,8],[61,-16,8],[68,-16,18],[79,-16,18],[86,-16,11],[95,-16,18],
               [106,-16,18],[113,-16,13],[121,-16,18],[130,-16,18],[133,-23,24],[146,-23,24],
               [151,-17,18],[172,-17,18],[188,-32,32]];
  const flutes=[[0,4.3,.43],[.077,8,1.19],[.19,8,.951],[.258,3.9,.587],[.304,3.9,.657],[.351,8,1.08],
                 [.56,8,.97],[.581,6.1,.49],[.62,6.1,.51],[.65,8,1.117],[.934,8,.98],[1,4.4,1.14]];
  const count=bands.length-1;
  for(const side of [-1,1]){
    faces.push(surfaceMesh(count,flutes.length-1,(u,v)=>{
      const [z,a,b]=bands[Math.round(u*count)], [f,x,br]=flutes[Math.round(v*(flutes.length-1))];
      const y=lerp(a,b,f),notch=v<.04?-1:v>.96?1:.039;
      return at(x*side,y,z,side,notch,.047,br);
    }));
    faces.push(surfaceMesh(count,1,(u,v)=>{
      const i=Math.round(u*count),j=side===1?2:1,[z]=bands[i],Y=bands[i][j];
      const next=bands[Math.min(count,i+1)],prev=bands[Math.max(0,i-1)];
      const slope=(next[j]-prev[j])/(next[0]-prev[0]);
      return at(v?4.4:-4.4,Y,z,0,side,-slope*side,1.031);
    }));
    // The two visible bevels of the handle carry a narrow moving hot line.
    const rim=[[18,6,.672,-1],[20,10,1.281,-.5],[23,11,.856,-.24],[24,10,.956,0],
               [37,10,.931,0],[40,9,.571,-.41],[42,10,1.213,.31],[49,10,.973,.221],[53,6,1.223,.873]];
    faces.push(surfaceMesh(52,rim.length-1,(u,v)=>{
      const a=u*TAU,b=Math.cos(a),c=Math.sin(a),[r,h,br,lean]=rim[Math.round(v*(rim.length-1))];
      return at(side*h,b*r,213+c*r,side,b*lean,c*lean,br);
    }));
  }
  for(const r of [18,53])faces.push(surfaceMesh(52,1,(u,v)=>{
    const y=Math.cos(TAU*u),z=Math.sin(TAU*u),sign=r===18?-1:1;
    return at(v?6:-6,r*y,213+r*z,0,sign*y,sign*z,r===18?.562:.976);
  }));
  faces.push(surfaceMesh(1,1,(u,v)=>at(u?4:-4,v?4:-4,0,0,0,-1,.733)));
}

function padlock(x,y,s,p,angle=0,slant=-8,roll=0,sparks=true,accessory=null){
  if(s<.008)return;
  const k=both(norm(p,.12,.584)),thud=ringDown(p-.584,4.8,16);
  const brass=(front)=>fixed('brass-lock-body-'+front+'-'+!!accessory,358,240,()=>{
    box(2,2,354,236,36,fade(0,3,339,208,'#ffe8ac','#eaa83d','#f2b43c','#d78423'),'#ffe193',4);
    box(7,8,344,225,31,fade(0,8,0,230,'#fff5','#ffffee09','#ffc1560c','#942c0d48'),'#99590955',2);
    for(let j=0;j<245;j++){
      const h=6+rand(j+222)*225;
      segment(35,h,321,h,j%3?'#ffffff09':'#8137000a',1.4);
    }
    if(front&&!accessory)for(let i=0;i<2;i++){
      const tone=i?'#41220f':'#ffe393',offset=i?0:4;
      dot(179,101+offset,31,tone);
      group(0,offset,1,0,()=>shape('M168 116 L156 176 H202 L190 116Z',tone));
    }
    segment(38,6,320,6,'#fff5bc',4);
  });
  const body=rig(0,9*thud,0,s,slant+3*thud,angle,roll+1.4*thud);
  const back=plane3(268,179,(u,v)=>body(u,v,-37));
  const front=plane3(268,179,(u,v)=>body(u,v,44));
  const faces=[[brass(false),back,.82,-.66+norm(p,.31,.924)*2.8,.43],
                [brass(true),front,1,-.66+norm(p,.31,.924)*2.8,.78]];
  // Continuous brass side with a chamfer at each face. The drilled holes and
  // the moving shackle share the same local coordinates and depth test.
  faces.push(roundedEdge(264,175,25,43.74,-36.74,body,(l,e,u,v,n)=>{
    const polish=.046*Math.cos(62*v)+.053*Math.sin(29*u+4*v);
    const intensity=l+polish+.11;
    return [intensity+e*1.25,.627*intensity+e,.124*intensity+e*.83];
  },5.8));
  const roof=fixed('lock-holes',110,110,()=>{
    oval(55,55,48,48,'#66390b','#ffde91',3);
    oval(55,55,40,40,'#21170b','#543209',4);
  });
  for(const dx of [-73,73])faces.push([roof,plane3(53,53,(u,v)=>body(u+dx,-94.3,v))]);
  const swivel=rad(47*(1-k)),snap=7*thud-56*(1-k);
  const stem=(dx,dy,dz=0)=>body(-73+(dx+73)*Math.cos(swivel)-dz*Math.sin(swivel),
                             dy+snap,(dx+73)*Math.sin(swivel)+dz*Math.cos(swivel));
  // Sweep a round chrome tube up the fixed stem, over the arch and down
  // to the free end. Its radius survives both an edge-on yaw and foreshortening.
  const n=30,edges=24;
  const shine=(nx,ny,nz)=>{
    const fx=Math.max(0,nz);
    const image=Math.sin(3.2*nx-2.7*ny+.35)*.107;
    const key=Math.pow(sat(.295*nx-.482*ny+.824*nz),16);
    const soft=Math.pow(sat(-.775*nx+.065*ny+.628*nz),5);
    const edge=Math.pow(1-fx,3);
    const highlight=.498*key+.276*soft+.183*edge;
    const base=.38-.13*ny+.128*nz+image+highlight+.142*Math.cos(7.73*nx+.69*ny+2.183);
    return [base*.968,base*.987+.008,base*1.026+.029];
  };
  const tube=surfaceMesh(n,edges+2,(u,v)=>{
    const a=u*TAU,b=PI*sat((v*(edges+2)-1)/edges);
    const X=-73*Math.cos(b),Y=v<.001?-29:v>.999?-68+34*k:-152-73*Math.sin(b);
    const nx=-Math.cos(b)*Math.cos(a),ny=-Math.sin(b)*Math.cos(a),nz=Math.sin(a);
    const center=stem(X,Y,0),pt=stem(X+18.4*nx,Y+18.4*ny,18.4*nz);
    const normal=rscale(rsub(pt,center),1/Math.max(.0001,s*18.4));
    return [pt,shine(...normal)];
  });
  faces.push(tube);
  // The circular plug is visible until the shackle enters the socket.
  if(k<.86)faces.push(surfaceMesh(n,1,(u,v)=>[
    stem(73+18.4*v*Math.cos(u*TAU),-68+34*k,18.4*v*Math.sin(u*TAU)),
    v?[.72,.73,.78]:[.32,.34,.37]
  ]));
  if(accessory)accessory(faces,body);
  solid(faces,x,y);
  if(sparks&&p>.52&&p<.986){
    const z=norm(p,.52,.986);
    for(let i=0;i<8;i++)group(x+64*s,y-53*s,s,-91+i*26.2,()=>{
      segment(0,-147-64*z,0,-149-118*z,'#ffd678',7-6*z);
    },1-z);
  }
}
// A thin, bevelled cell viewed on its edge as it rounds the turn in the incoming line.
function flipCell(x,y,w,angle,face,label,glint=0,tilt=0,weight=1,foil=false){
  if(weight<.006||w<.55)return;
  const a=rad(angle),edge=Math.sin(a),front=Math.cos(a);
  const profile=foil?1-.885*smooth(norm(Math.abs(edge),.42,.928)):1;
  const sx=Math.max(foil?.011:.022,Math.abs(front)),offset=w*.155*edge*profile;
  group(x,y,1,tilt,()=>{
    if(Math.abs(edge)>.038){
      const isRed=face===RED;
      const s=Math.abs(offset),cx=Math.sign(edge)*w*sx*.445;
      const left=Math.min(cx+offset,cx);
      box(left-w*.05*profile,-w*.465,s+w*.13*profile,w*.925,w*.066*profile,
          fade(left,0,left+s,0,...(isRed?['#76120f','#d32a23','#ee5449']:face==='ocean'?['#0b477a','#1768ab','#6bc5ff']:['#777881','#9999a1','#dfdee3'])));
      box(left+.1,-w*.462,s+w*.12*profile,w*.052,.9,isRed?'#ff968d':'#f6f6fb');
    }
    group(0,0,sx,0,()=>{
      tokenTile(0,0,w,face,label);
      if(glint>.009)alpha(Math.min(.74,glint*.71),()=>box(-w*.464,-w*.455,w*.928,w*.908,.129*w,
        fade(-w*.5,-w*.55,w*.5,w*.58,'#fff','#ffffffc8','#fff1')));
      if(front<0)alpha(face==='white'?sat(Math.abs(edge)*1.27):1,()=>box(-w*.465,-w*.45,w*.93,w*.9,.116*w,'#08080a34'));
    },1,1);
  },weight);
}
// A queue bunches into a ribbon as it approaches the bend. Cells untwist onto their own squares.
function cellQueue(cols,rows,live,step,clock,originX,originY,spread=1,concertina=false){
  const out=[];
  for(let j=0;j<live;j++){
    const x=j%cols,y=Math.floor(j/cols),arrival=(.415*x/(cols-1)+.585*y/(rows-1));
    const phase=clock*1.29-arrival;
    const u=sat(phase/.289),rest=cubic(u),K=1-rest;
    const file=.48+(j*.618033989%1)*.52;
    const swell=Math.sin(PI*norm(phase,-.275,.29));
    const waiting=sat(-phase*4.3);

    const X=originX+x*step,Y=originY+y*step;

    const startX=originX+(cols-1)*step+(1-clock)*step*2.1+step*.051*j;
    const startY=originY-step*(1.195+.173*Math.sin(clock*PI));
    const shift=spread*Math.min(1.231,1+Math.sin(PI*clock)*.22);
    const queueX=startX+waiting*step*3.1;
    const arc=norm(phase,-.081,.286),r=1-smooth(arc);
    let xx=lerp(X,Math.max(X+step*.16,queueX),r*r);
    let yy=lerp(Y,startY,r);
    const twist=concertina?4*Math.sin(PI*arc)+(1-rest)*123+waiting*83:(1-rest)*84+waiting*102;
    xx+=shift*(.45+x/cols)*step*Math.sin(arc*PI*2.0);
    yy-=shift*(y/rows+.48)*step*Math.sin(arc*PI)*.51;
    if(concertina){
      // Fold a travelling lip down onto the seats with a continuous edge.
      const front=norm(phase,-.223,.215),f=1-smooth(front);
      const fold=Math.sin(PI*front);
      xx=lerp(X,originX+(cols-1)*step+step*(.106*j+1.4),f)+fold*step*(1.81-.06*y);
      yy=lerp(Y,originY+step*(1.63-.065*y),f)+fold*step*(1.23*Math.sin(2.34*front+1.1)-.13*y);
    }
    const size=concertina?.836+.096*rest+.049*Math.sin(arc*PI):.873+.058*rest+.201*Math.sin(arc*PI);
    const show=norm(clock,.004,.112)*norm(phase,-.255,-.08);
    if(show>.01)out.push({j,phase,x:xx,y:yy,w:step*size,a:twist,u:rest,tilt:13*swell*file,op:show,glint:Math.max(0,1-Math.abs(phase-.194)*11)});
  }
  return out.reverse();
}
// Particles peel away along the moving source edge, bend around one another,
// then bunch on the receiving surface. Draw short tangents to the trajectory.
function transfer(t,a,b,from,to,palette,n=5200,width=220){
  if(t<a||t>=b)return;
  const p=norm(t,a,b);
  const batch=Array.from({length:palette.length},()=>[]);
  const [ex,ey,ew,eh]=to;
  for(let i=0;i<n;i++){
    const idx=i%from.length,j=idx/Math.max(1,from.length-1);
    const [x,y,w,h]=from[idx];
    const r=rand(751+i*19),v=rand(752+i*19),s=rand(753+i*19),z=rand(754+i*19);
    const a=.22*r+.051*j+.152*v,b=.62+.222*v+.142*s+.014*rand(i*128);
    if(p<=a||p>=b)continue;
    const k=norm(p,a,b);
    const start=[x+(r-.5)*w,y+(v-.5)*h],end=[ex+(z-.5)*ew,ey+(rand(755+i*19)-.5)*eh];
    const mid1=[x+(.784+v*.22)*width*Math.cos(j*3.72)-.83*width,
                y-(.22+v*.78+.38*j)*width+75*Math.sin(r*6.12+j*5.25)];
    const mid2=[ex-width*(1.61+.55*v+.29*s),
                ey+(.4+.3*Math.sin(j*5)+s)*width];
    const pos=f=>{
      const u=smooth(f),jitter=Math.sin(PI*f),a=pathPoint(start,end,mid1,mid2,u);
      const cycle=(s-.5)*TAU*1.62+j*1.71+u*11.2;
      const heat=(.42+z*.47+.115*rand(i*41))*jitter;
      const curl=(i%4===0?-1:1),ramp=Math.sin(f*PI*.981);
      a[0]+=curl*125*Math.cos(11.2*f+z*2.32)*ramp;
      a[1]+=curl*93*Math.sin(10.6*f+z*2.32)*ramp;
      a[0]+=width*.23*heat*Math.sin(cycle+v*4)+jitter*width*.139*Math.sin(r*4+f*15);
      a[1]+=width*.51*heat*Math.cos(cycle)+jitter*(r-.5)*149+heat*57*Math.sin(f*21+s*14);
      return a;
    };
    const x1=pos(k),x2=pos(Math.min(1,k+.0014+v*v*(.0029+.026*rand(411+i*5))*(1-.91*k)));
    batch[Math.floor(rand(756+i*19)*palette.length)].push([x1,x2]);
  }
  state(()=>batch.forEach((seq,index)=>{
    c.lineCap='round';c.beginPath();
    for(let [[x,y],[u,v]] of seq){c.moveTo(x,y);c.lineTo(u,v)}
    c.globalAlpha=.86;
    paint(null,palette[index],1.2+.46*(index%4));
  }));
}

// The departing letters and their replacements supply both ends of the stream.
// Both callbacks paint a fixed state. The jitter, density and arrival order are
// deterministic so this also works in individual frames and in reverse.
// Vertical cross sections of a breaking wave. Each control row is a time,
// the top and bottom, then left/right extents at seven heights. Coordinates
// are fractions of the particle field. Smooth cubic interpolation in both axes
// keeps every strand attached as the fold inverts.
function foldRibbon(t) {
  const poses=[
    [0,.831,1,1.07,1.18, 1.042,1.172, .989,1.138, .951,1.189, .924,1.134, .869,1.106, .833,1.11],
    [.057,.337,1.031,1.04,1.137, 1.013,1.096, .992,1.092, .927,1.079, .833,1.153, .717,1.132, .612,1.036],
    [.112,.019,1.036,.928,1.147, .903,1.094, .911,1.144, .943,1.063, .729,1.041, .549,.993, .202,.908],
    [.174,-.029,1.044,.893,1.051, .689,.993, .617,1.01, .654,.957, .448,.868, .197,.738, .057,.606],
    [.241,.005,1.022,.631,.887, .344,.812, .267,.835, .323,.712, .092,.718, -.059,.75, .076,.834],
    [.302,.036,1.006,.408,.69, .187,.702, .112,.796, .092,.73, .126,.615, .167,.777, .294,.74],
    [.362,.048,.959,.253,.542, .136,.649, .12,.664, .209,.788, .349,.862, .318,.903, .372,.802],
    [.421,.057,.943,.327,.617, .147,.635, .078,.546, .224,.722, .492,.868, .401,.829, .265,.695],
    [.489,.033,.913,.342,.712, .146,.741, .08,.566, .287,.796, .449,.909, .374,.762, .212,.572],
    [.552,.031,.842,.428,.788, .277,.799, .219,.774, .322,.733, .354,.621, .204,.477, .098,.368],
    [.611,.033,.79,.427,.803, .471,.84, .383,.827, .283,.68, .239,.561, .148,.462, .146,.334],
    [.678,.037,.65,.298,.719, .429,.753, .429,.754, .284,.583, .168,.479, .089,.358, .08,.196],
    [.739,.041,.513,.279,.675, .367,.709, .316,.66, .219,.525, .161,.414, .093,.357, .046,.234],
    [.805,.049,.408,.175,.428, .142,.501, .108,.51, .102,.419, .12,.341, .14,.302, .108,.227],
    [.881,.071,.372,.142,.288, .138,.317, .128,.307, .143,.272, .131,.249, .109,.223, .139,.212],
    [.939,.124,.38,.162,.234, .164,.242, .141,.267, .137,.253, .134,.238, .168,.224, .183,.219],
    [1,.161,.359,.182,.21, .178,.213, .177,.226, .174,.224, .177,.219, .192,.215, .201,.212]
  ];
  let i=1;
  while(i<poses.length-1&&poses[i][0]<t)i++;
  const a=poses[i-1],b=poses[i],c=poses[Math.max(0,i-2)],d=poses[Math.min(poses.length-1,i+1)];
  const f=norm(t,a[0],b[0]),dt=b[0]-a[0],k=smooth(f);
  const cur=a.map((v,j)=>lerp(v,b[j],k)+dt*f*(1-f)*((1-f)*(b[j]-c[j])/(b[0]-c[0])-f*(d[j]-v)/(d[0]-a[0])));
  const lane=(s,j)=>{
    const i=Math.min(5,Math.floor(6*s)),r=s*6-i;
    const p=cur[3+2*i+j],q=cur[5+2*i+j],l=i===0?p:cur[1+2*i+j],h=i===5?q:cur[7+2*i+j];
    return lerp(p,q,smooth(r))+.5*r*(1-r)*((q-l)*(1-r)-(h-p)*r);
  };
  const span=512;
  const l=new Float32Array(span),r=new Float32Array(span);
  for(let j=0;j<span;j++){
    l[j]=lane(j/(span-1),0);
    r[j]=lane(j/(span-1),1);
  }
  return [cur[1],cur[2]-cur[1],l,r];
}
// Direction field inside a rolling particle cloud. Center, time and extent
// are in normalized panel coordinates. A studded edge turns sharply while
// the central stream passes through. Precompute the grid once per frame.

// Under the vorticity, the sheet describes a backwards S on its way to the mark.
// Each key is time, top, bottom and seven pairs of left and right rail positions.
// The throwing hand lifts, rolls over the crest, then leads the ink home.
function billowBody(t){
  const knots=[
    [0,85,111,104,121,103,128,102,124,98,128,95,129,93,127,91,122],
    [5,32,108,104,112,107,112,100,115,95,118,85,111,68,100,54,95],
    [10,-3,110, 95,105, 93,106,88,107, 86,104,64,98,47,86,15,65],
    [15,-1,108,73,101, 73,99,73,96, 67,92, 43,87, 14,71, -3,62],
    [21,1,102,50,83, 48,85, 37,85, 19,84, 5,71,-4,62, -8,83],
    [25,2,96,26,77, 18,76, 17,77, 13,69, 5,63, 5,81,13,78],
    [30,4,95, 21,55, 12,65, 1,67, 5,60, 5,76,22,93,29,85],
    [35,4,94, 24,52, 8,59, 4,58, 7,69, 24,86, 35,91,39,78],
    [41,5,93, 26,58, 13,57, 6,59, 18,81, 41,94, 46,85, 28,67],
    [48,6,90, 34,67, 22,79, 12,68, 24,89, 42,91, 36,70,19,54],
    [55,4,84, 46,87, 36,88, 27,92, 37,78, 28,64, 23,48, 11,37],
    [61,4,75, 39,78, 49,84, 48,88, 27,68, 18,49, 10,45, 10,24],
    [67,5,61, 29,68,41,75, 39,81, 21,66, 15,43, 7,32, 3,23],
    [72,5,52, 17,59, 19,61, 24,64, 20,69, 9,43, 4,31, 2,18],
    [78,6,42, 12,42, 8,49, 9,52, 13,54, 9,48, 9,36,7,26],
    [83,8,37, 10,27, 9,33, 8,32, 10,36, 10,35, 11,28, 12,26],
    [89,12,34, 12,27,13,27, 11,28, 12,27, 14,26, 14,24, 15,24],
    [95,15,34, 16,22, 16,23, 16,25, 16,25, 15,25, 17,22, 18,23],
    [100,19,32, 17,20,18,22,18,22,18,22,17,21,18,21,19,21]
  ];
  t*=100;
  let i=1;
  while(i<knots.length-1&&knots[i][0]<t)i++;
  const a=knots[i-1],b=knots[i],u=knots[Math.max(0,i-2)],v=knots[Math.min(knots.length-1,i+1)];
  const s=norm(t,a[0],b[0]),dt=b[0]-a[0];
  const live=a.map((z,j)=>.01*(lerp(z,b[j],smooth(s))+dt*s*(1-s)*((1-s)*(b[j]-u[j])/(b[0]-u[0])-s*(v[j]-z)/(v[0]-a[0]))));
  const rail=(s,j)=>{
    const a=Math.min(5,Math.floor(6*s)),t=s*6-a;
    const p=live[3+2*a+j],q=live[5+2*a+j],u=a===0?p:live[1+2*a+j],v=a===5?q:live[7+2*a+j];
    return lerp(p,q,smooth(t))+.5*t*(1-t)*((q-u)*(1-t)-(v-p)*t);
  };
  const L=new Float32Array(512),R=new Float32Array(512),A=new Float32Array(512);
  // Distribute particles by surface area. A tight curve shouldn't pull an
  // entire row of particles into its narrowest section.
  let mass=0;
  for(let j=0;j<512;j++){
    L[j]=rail(j/511,0);R[j]=rail(j/511,1);
    A[j]=mass+=.036+R[j]-L[j];
  }
  const y=new Float32Array(512);let k=0;
  for(let j=0;j<512;j++){
    const peak=mass*(j+.5)/512;
    while(k<511&&A[k]<peak)k++;
    y[j]=(k+(peak-A[k])/(A[k]-(k?A[k-1]:0))+.5)/512;
  }
  return [live[1],live[2]-live[1],L,R,y];
}
// Swing the leading edge opposite to the trailing edge. Two horizontal
// currents cut across the rotating eddies as the letters change color.
function billowWind(p) {
  const n=47,stride=n+1,flow=new Float32Array(stride*stride);
  const currents=[
    [.11,.69,.195,-.226,.068,.41,.22],
    [.14,.95,.19, .113,.089,.16,.18],
    [.179,.29,.78,-.291,.095,.16,.11],
    [.202,.023,.948,-1.33,.081,.102,.153],
    [.232,.305,.856,.774,.092,.107,.139],
    [.22,.933,.882,1.13,.122,.129,.15],
    [.286,.047,.45,-1.132,.104,.113,.184],
    [.286,.882,.973,1.183,.082,.097,.104],
    [.294,.339,.227,.872,.072,.106,.167],
    [.314,.637,.23,-.157,.112,.355,.149],
    [.347,.127,.623,-1.175,.063,.174,.118],
    [.332,.388,.623,.633,.078,.089,.111],
    [.333,.994,.766,-.977,.079,.187,.181],
    [.387,.562,.31,-.184,.167,.212,.161],
    [.394,.735,.483,1.633,.072,.127,.119],
    [.402,.255,.199,.921,.079,.128,.121],
    [.396,.354,.743,.097,.126,.281,.123],
    [.435,.283,.416,-.384,.086,.124,.088],
    [.438,.143,.283,-.713,.084,.117,.11],
    [.451,.229,.813,-.232,.134,.199,.103],
    [.479,.524,.136,.328,.111,.187,.139],
    [.513,.928,.354,1.307,.088,.142,.199],
    [.52,.283,.648,-.191,.128,.264,.336],
    [.551,.639,.301,-.364,.116,.149,.128],
    [.59,.763,.203,.341,.129,.267,.168],
    [.601,.151,.42,.351,.163,.135,.256],
    [.637,.412,.399,-.113,.149,.352,.119],
    [.662,.214,.126,.537,.199,.154,.122],
    [.796,.703,.099,-.434,.224,.219,.117],
    [.756,.198,.34,-.322,.187,.162,.122]
  ];
  for(let [mid,x0,y0,rad,life,rx,ry] of currents) {
    const dt=(mid-p)/life;
    if(Math.abs(dt)>2.1)continue;
    const gain=rad*Math.exp(-dt*dt);
    const dx=new Float32Array(stride);
    for(let i=0;i<=n;i++)dx[i]=gain*Math.exp(-(((i/n-x0+.109*dt*ry)/rx)**2));
    for(let j=0;j<=n;j++){
      const dy=Math.exp(-(((j/n-y0)/ry)**2));
      for(let i=0;i<=n;i++)flow[j*stride+i]+=dy*dx[i];
    }
  }
  return (u,v)=>{
    const x=sat(u)*n,y=sat(v)*n;
    const i=Math.min(n-1,x|0),j=Math.min(n-1,y|0),id=j*stride+i;
    return lerp(lerp(flow[id],flow[id+1],x-i),lerp(flow[id+stride],flow[id+stride+1],x-i),y-j);
  }
}
function foldWind(p) {
  const n=47,stride=n+1,flow=new Float32Array(stride*stride);
  // Local rolls. Phase / position / angle / lifespan / radius in x and y.
  const currents=[
    [.095,.73,.21,-.207,.198,.43,.34],
    [.134,.96,.17, .115,.15,.22,.26],
    [.211,.38,.72,-.286,.119,.38,.34],
    [.215,.074,.94,-1.34,.088,.091,.15],
    [.22,.26,.81,.882,.115,.16,.23],
    [.222,.932,.921,1.256,.112,.144,.159],
    [.288,.047,.45,-1.18,.104,.113,.204],
    [.286,.851,.961,.77,.082,.097,.176],
    [.337,.146,.23,.721,.151,.344,.239],
    [.332,.604,.36,-.437,.127,.22,.292],
    [.359,.065,.539,-1.103,.081,.144,.201],
    [.384,.319,.759,-.631,.067,.203,.145],
    [.355,.647,.517,1.304,.097,.163,.122],
    [.402,.976,.62,-1.088,.095,.139,.233],
    [.432,.891,.742,-.291,.11,.14,.11],
    [.451,.728,.869,.234,.162,.202,.103],
    [.479,.524,.405,.439,.111,.231,.163],
    [.506,.974,.387,1.55,.097,.119,.248],
    [.52,.283,.648,-.363,.113,.273,.23],
    [.51,.639,.301,-.491,.105,.175,.116],
    [.59,.871,.203,.351,.094,.169,.173],
    [.631,.151,.417,.548,.213,.118,.308],
    [.637,.432,.281,-.26,.124,.242,.124],
    [.696,.097,.163,.855,.15,.129,.188],
    [.671,.587,.093,.227,.103,.243,.089],
    [.774,.236,.34,-.526,.154,.169,.085]
  ];
  for(let [mid,x0,y0,rad,life,rx,ry] of currents) {
    const dt=(mid-p)/life;
    if(Math.abs(dt)>2.1)continue;
    const gain=rad*Math.exp(-dt*dt);
    const dx=new Float32Array(stride);
    for(let i=0;i<=n;i++)dx[i]=gain*Math.exp(-(((i/n-x0+.109*dt*ry)/rx)**2));
    for(let j=0;j<=n;j++){
      const dy=Math.exp(-(((j/n-y0)/ry)**2));
      for(let i=0;i<=n;i++)flow[j*stride+i]+=dy*dx[i];
    }
  }
  return (u,v)=>{
    const x=sat(u)*n,y=sat(v)*n;
    const i=Math.min(n-1,x|0),j=Math.min(n-1,y|0),id=j*stride+i;
    return lerp(lerp(flow[id],flow[id+1],x-i),lerp(flow[id+stride],flow[id+stride+1],x-i),y-j);
  }
}
// A disintegrating surface has two scales. The dark coat disappears under
// the rolling sheet. Bright ink fractures into small chips in its own color
// and each chip glides away from its exact coordinate in the print.
function fracturePlate(key,src,dt,incoming,x,y,w,h,flip,register=null,billow=false,dust=false,vortices=false){
  if(dt<=0){c.drawImage(src,0,0);return}
  if(dt>(incoming?.81:.606))return;
  const name='chipped-'+key+(incoming?'-new':'-old');
  const left=Math.max(0,Math.floor(x-w/2-91)),top=Math.max(0,Math.floor(y-h/2-139));
  const width=Math.min(1080-left,Math.ceil(w+182)),height=Math.min(1920-top,Math.ceil(h+278));
  if(!cache.has(name)){
    const pixels=src.getContext('2d').getImageData(left,top,width,height);
    const rgba=pixels.data,size=width*height;
    const timing=new Uint16Array(size),hatch=new Uint8Array(size);
    const detritus=[];
    for(let j=0;j<height;j++){
      const v=(j+top-y)/h;
      let r=0;
      for(let i=0;i<width;i++){
        const at=j*width+i,off=4*at,a=rgba[off+3];
        if(a<1)continue;
        const u=(i+left-x)/w*flip;
        const grain=rand(17*at+26);
        const luma=Math.max(rgba[off],rgba[off+1],rgba[off+2]);
        const light=sat((luma-59)/60);
        // Slices made along the direction of the paper fibers. A half-tone
        // of much smaller grains remains after the heavier ink has lifted.
        if(!(i%4))r=rand(31*i+9191*Math.floor(j/3));
        const cross=.011*Math.cos(91*v+51*u)+.008*Math.cos(22*v-119*u)+.013*Math.sin(26*v+18*u);
        const cut=.035*(grain-.46)+.021*(r-.5)+cross;
        let time=incoming?.231+.449*u+.291*v:.103-.174*u-.334*v;
        let coat=incoming?.309+.352*u+.174*v:.117-.191*u-.384*v;
        // A receiving object can register ink row by row. The last grains
        // land on the exact strokes, including holes, in the final plate.
        const markX=register?(i+left-register[0])/register[2]:0,markY=register?(j+top-register[1])/register[3]:0;
        const onMark=register&&incoming&&(vortices?Math.hypot(markX,markY)<.477+.113*Math.sin(6*markY+4*markX)+.051*r:
                              Math.abs(markX)<.5&&Math.abs(markY)<.5);
        if(register){
          const red=rgba[off]-rgba[off+1]>46;
          const line=rand(9577*Math.floor(j/8));
          time=incoming?(red?.277+.293*u+.118*v:.319+.175*u+.176*v):.131-.163*u-.217*v+.014*Math.cos(8.31*u-6.11*v)+.011*(line-.5);
          if(onMark){
            time=.136+.041*line+.174*v+.112*(u+.27);
            // The short side of the drive forms first. A ripple passes
            // along its machined lips, revealing the holes in the glyph.
            if(vortices)time+=.037+.044*Math.cos(31*u+15*v+.661*Math.sin(18*v))+
              .066*smooth(norm(u,-.316,-.22))+.031*Math.sin(41*v-7*u)+.056*Math.sin(43*markX-35*markY);
          }
          coat=incoming?.351+.321*u+.103*v:.132-.192*u-.224*v;
          if(dust&&incoming&&v>-.1){
            // Drop the left side below the crest first. Let the text
            // reappear as the heaviest particles pass to the right.
            const ahead=(1-smooth(norm(u,-.413,.148)))*smooth(norm(v,-.099,-.02));
            time+=.109*ahead;
            coat+=.117*ahead;
          }
        }
        if(register&&dust&&vortices&&!incoming){
          // Start the ink lifting at the right edge of each line before
          // the dark window behind it breaks up. See the shape dissolve
          // from the strokes themselves in the first frames of the turn.
          const row=1-smooth(norm(v,-.324,.041));
          const spread=rand(257*Math.floor(j/4)+7*Math.floor(i/7));
          const weight=row*(.501+.499*smooth(norm(u,-.381,.196)));
          time-=weight*(.040+.015*row+.041*grain+.022*spread);
          coat-=.007*spread*weight;
        }
        const base=lerp(coat,time,light);
        const delay=Math.min(incoming?.511:.338,Math.max(.018,base+cut));
        timing[at]=Math.floor(65535*delay);
        hatch[at]=Math.round(245*light);
        if(a<32||luma<48||grain<(vortices&&onMark?.276:.227))continue;
        const k=rand(13+i*7+17293*j),z=rand(997*i+13+277*j);
        const wake=rand(203*at+133);
        const d=rand(i*53+3),f=rand(81*j+37*Math.floor(i/5));
        const dx=(f-.48)*(incoming?9:24)+(k-.5)*17;
        const dy=(d-.5)*(incoming?58:12)+(z-.5)*14;
        // A trail only needs the point, local launch vector and timing.
        detritus.push(i,j,delay-(onMark?.001:.027),dx,dy,k,z,onMark?wake+2:wake);
      }
    }
    cache.set(name,[pixels,timing,hatch,new Float32Array(detritus)]);
  }
  const [pixels,timing,hatch,trails]=cache.get(name);
  const layer=buffer(width,height,()=>{
    const data=c.createImageData(width,height),raw=pixels.data,dst=data.data;
    const packed=new Uint32Array(dst.buffer),ink=new Uint32Array(raw.buffer);
    const beat=dt*65535;
    for(let i=0;i<timing.length;i++){
      if(!timing[i])continue;
      const d=timing[i]-beat;
      if(d>2900){packed[i]=ink[i];continue}
      if(d<-3900)continue;
      const fade=hatch[i]>.5?1550:3480;
      if(d<-fade)continue;
      const b=i*4;
      packed[i]=ink[i];
      dst[b+3]=raw[b+3]*smooth(sat(.5+.5*d/fade));
    }
    // Splats use nearest-neighbor registration at contact. An occasional
    // strip remains vertically coherent after the surrounding line frays.
    for(let i=0;i<trails.length;i+=8){
      const age=dt-trails[i+2];
      if(age<=0||age>.312)continue;
      const k=trails[i+5],z=trails[i+6],r0=trails[i+7],stamp=r0>1,r=stamp?r0-2:r0;
      const a=age/(stamp?.153+.066*r+.039*k:.074+.169*r+.061*k);
      if(a>=1)continue;
      const u=trails[i],v=trails[i+1],origin=u+width*v;
      const rise=smooth(norm(age,.001,.116));
      const speed=a*a,sign=incoming?-1:1;
      const rolling=register&&dust&&vortices&&!incoming;
      const eddy=rolling?Math.sin((v+top-y)*.018+(u+left-x)*.006+age*14):0;
      const lift=rolling?Math.sin(Math.PI*smooth(norm(age,0,.246))):0;
      // Flatten the curl as it lands. Neighboring grains have the same
      // tangential velocity but separate again before the handoff.
      const follow=stamp?(vortices?.51*a+.49*a*a:a*a*(1.54-.54*a)):0;
      const px=stamp?Math.round(u+flip*follow*(82+127*r+75*Math.cos(.029*v+4.2*a)+113*(z-.5))):
                     Math.round(u+trails[i+3]*rise+flip*lift*(47*eddy-76+45*z)+flip*speed*(139*(k-.5)+sign*(incoming?114:93)));
      const py=stamp?Math.round(v+49*a*Math.sin(trails[i+4]*.037+.13*u+5.21*a)+follow*(-84+(k-.45)*139)):
                     Math.round(v+trails[i+4]*rise+lift*(38*eddy-31+57*(k-.5))+(z-.488)*208*speed);
      if(px<2||py<2||px>=width-3||py>=height-5)continue;
      const idx=width*py+px;
      const b=origin*4;
      const opacity=raw[b+3]*sat(age*(stamp?164:rolling?104:76))*(1-(stamp?.418:.884)*smooth(a));
      // Dense dust catches a small dark contact shadow on the lower layer.
      const shadow=4*(idx+width*4+1);
      if(dst[shadow+3]>26&&r>.35){
        dst[shadow]*=.55;dst[shadow+1]*=.558;dst[shadow+2]*=.6;
      }
      packed[idx]=ink[origin];dst[4*idx+3]=opacity;
      if(stamp&&k>.461){packed[idx+1]=ink[origin];dst[4*idx+7]=opacity*.93}
      if(k>.566){packed[idx+width]=ink[origin];dst[4*(idx+width)+3]=opacity*.84}
      if(r>.788&&k>.72){
        packed[idx+1]=ink[origin];dst[4*idx+7]=opacity*.903;
        packed[idx+1+width]=ink[origin];dst[4*(idx+width)+7]=opacity*.79;
      }
    }
    if(incoming&&register&&billow&&dt>.067&&dt<.666){
      // Fragments of the print hang together along the outer edge when
      // they land. Use each letter's pixels for the colored teeth. The
      // white counter and title land on slightly different beats.
      for(let i=7;i<width-8;i++){
        const comb=rand(409*i+99),rib=rand(11965*Math.floor(i/6)+8);
        const ux=(i+left-x)/w;
        const shift=1.19*Math.sin(i*.153+33*dt)+5.2*(comb-.5);
        const amp=(rib-.5)*52+(comb-.5)*39+17*Math.cos(ux*41+22*dt);
        for(let j=55;j<height*.651;j++){
          const offset=j*width+i;
          if(!hatch[offset])continue;
          const b=4*offset;
          const actual=timing[offset]/65535;
          const gap=dt-actual;
          if(gap<-.065||gap>.164)continue;
          const k=smooth(norm(gap,-.065,.061));
          const alpha=(1-smooth(norm(gap,.029,.164)));
          const ix=i+Math.round(shift*k);
          const iy=j+Math.round((amp+(.5-rand(477*offset+31))*18)*k);
          if(iy<0)continue;
          const d=iy*width+ix;
          if(gap>-.044)dst[b+3]*=1-.94*k;
          packed[d]=ink[offset];
          dst[4*d+3]*=alpha;
          if(comb>.481){
            packed[d+width]=ink[offset];
            dst[4*d+3+4*width]*=alpha;
          }
        }
      }
    }
    c.putImageData(data,0,0);
  },'chipped-surface');
  c.drawImage(layer,left,top);
}

function rollCrests(parts,p,x,y,w,h,flip){
  function roll(id,from,to,u0,v0,u1,v1,rx,ry,dir,weight,amount){
    if(p<=from||p>=to)return;
    const life=norm(p,from,to),peak=Math.sin(PI*life);
    const turn=smooth(life),fast=life*.77+.23*turn;
    const u=lerp(u0,u1,fast)+dir*.031*peak;
    const v=lerp(v0,v1,turn)-.037*peak;
    const rate=dir*(2.29+.72*peak);
    const fall=.174+.826*peak;
    const ox=x+flip*(u-.5)*w,oy=y+(v-.5)*h;
    const n=amount||804;
    for(let j=0;j<n;j++){
      const k=38152+id*11120+11*j;
      const r=rand(k),s=rand(k+1),d=rand(k+2),z=rand(k+3);
      const lane=j%11,trail=rand(k+4);
      const a=TAU*r+dir*(6.74*fast+3.2*d)+2.14*Math.sin(lane*4.14-3.2*fast);
      const ca=Math.cos(a),sn=Math.sin(a);
      const wrap=(.5+.5*Math.cos(a+dir*(1.86-2.6*turn)+.094*lane))**.55;
      const crowd=.16+.648*wrap+.302*Math.sin(8.91*r+7.2*fast+lane)+.101*Math.sin(14.3*d+21*fast);
      const on=smooth(norm(life,.175*trail,.175*trail+.162))*(1-smooth(norm(life,.627+.176*z,.929+.07*s)));
      if(trail>crowd*on)continue;
      const swirl=8.4*ca+4.3*sn+lane*.719-4.76*turn;
      const radius=.132+.954*s+.193*(z-.5)+.102*Math.cos(swirl)+.157*Math.sin(1.6*swirl);
      const R=radius*(.75+.25*peak);
      const A=rx*w*R,B=ry*h*R;
      // An open curl, stretched along a diagonal. Each thread has
      // a different center of rotation and shears as it unfurls.
      const shear=(.511+.489*peak)*Math.sin(3.811*lane+5.13*fast+5.511*d);
      const dx=A*(ca+.312*sn+.419*shear+.261*(trail-.48));
      const dy=B*(sn+.274*ca+.178*shear+.286*(d-.34));
      const cx=ox+flip*(dx+dir*dy*.236+41*(z-.5)*peak),cy=oy+dy+.112*dx+51*(d-.5);
      const lx=w*(u1-u0)*.173-rate*sn*A,ly=h*(v1-v0)*.128+rate*ca*B;
      const m=Math.max(1,Math.hypot(lx,ly));
      const len=(5+34*z*z+33*d*d*d)*fall*weight;
      const ax=flip*(lx-.18*ly)*len/m,ay=ly*len/m;
      const roll=dir*(.067+.122*z+.171*Math.cos(4.8*turn+1.5*lane));
      const light=.34*rand(k+5)+.38*z+.09*wrap+.19*rand(k+6)+.036*sn;
      const color=rand(k+7)<.379+.222*Math.sin(3.73*life+3*r)?8:0;
      const ink=light<.208?0:light<.419?1:light<.73?2:3;
      const i=rand(k+8)*.491+.509*z;
      const layer=i<.293?0:i<.536?1:i<.728?2:i<.897?3:4;
      parts[12*layer+color+ink].push(cx-.52*ax,cy-.52*ay,cx+.48*ax,cy+.48*ay,cx+ay*roll,cy-ax*roll);
    }
  }
  roll(1,.073,.363,.349,.958,.026,.596,.162,.218,-1,1.31,1481);
  roll(2,.164,.491,.02,.726,.107,.226,.184,.216,1,1.367,1727);
  roll(3,.227,.487,.947,.899,.991,.566,.178,.184,-1,1.26,1008);
  roll(4,.331,.663,.811,.199,1.088,.374,.178,.194,1,1.14,1025);
  roll(5,.456,.723,.282,.339,.091,.843,.141,.235,-1,1.11,554);
  roll(6,.568,.782,.871,.177,.661,.323,.161,.132,-1,1.179,961);
  roll(7,.388,.668,.126,.841,.554,.656,.251,.108,-1,1.01,1276);
  roll(8,.559,.799,.545,.239,.863,.196,.201,.112,1,1.381,1166);
  roll(9,.629,.937,.376,.596,.214,.224,.211,.129,-1,1.08,824);
}
function scatterTo(key,t,start,end,source,target,{x=540,y=960,w=1032,h=896,n=25800,flip=1,bias=.5,spin=1,tones=null,feather=0,converge=null,mixFlow=false,funnel=false,curl=false,churn=false,fine=false,glyphs=false,folds=false,surge=0,fracture=folds,register=null,billow=false,dust=false,vortices=false,sideflow=false}={}){
  if(folds){glyphs=true;churn=true;fine=true}
  const useFolds=folds&&!converge;
  if(churn)curl=true;
  if(t<=start){source();return}
  if(t>=end){target();return}
  const a=fixed('flow-out-'+key,1080,1920,source),b=fixed('flow-in-'+key,1080,1920,target);
  const fraction=norm(t,start,end),qkey='flow-matter-'+key;
  const p=fraction+(sideflow?-.039*Math.sin(PI*fraction)-.038*Math.sin(PI*norm(fraction,.07,.446))-.066*Math.sin(PI*norm(fraction,.486,.989)):vortices?.013*smooth(norm(fraction,.407,.598))*(1-smooth(norm(fraction,.78,.998)))-.012*Math.sin(PI*norm(fraction,.526,.912))+.018*Math.sin(PI*norm(fraction,0,.133)):0);
  const grain=(u,v)=>.049*Math.sin(v*7.2+u*4.2)+.026*Math.sin(13*v-4*u)+.009*Math.sin(v*127.3+u*71.3);
  const edge=(u,v)=>sat(.5-.788*u+.09*v+grain(u,v));
  if(!cache.has(qkey)){
    const l=Math.max(0,Math.round(x-w/2)),top=Math.max(0,Math.round(y-h/2));
    const nx=Math.min(1080-l,Math.floor(w)),ny=Math.min(1920-top,Math.floor(h));
    function anchors(src,seed){
      const rgba=src.getContext('2d').getImageData(l,top,nx,ny).data;
      const out=[];
      for(let j=1;j<ny-1;j+=3){
        for(let i=1;i<nx-1;i+=3){
          const off=4*(i+j*nx),a=rgba[off+3];
          if(a<40)continue;
          const red=rgba[off],green=rgba[off+1],blue=rgba[off+2];
          const cmax=Math.max(red,green,blue),satpix=cmax-Math.min(red,green,blue);
          const light=.2126*red+.7152*green+.0722*blue;
          if(cmax<19)continue;
          if(rand(off+seed)>.048+.113*sat(light/100)+satpix*.019+.723*sat((light-45)*.014))continue;
          const mode=satpix>39&&red>1.4*green?2:satpix>35&&blue>1.3*green?1:0;
          out.push([i+l,j+top,mode,sat(cmax/242)]);
          // Thin, saturated bars shed more fragments than the broad dark plate.
          if(mode&&cmax>90&&(!churn||seed!==4221))for(let k=0;k<3;k++)out.push([i+l,j+top,mode,sat(cmax/232)]);
        }
      }
      return out.length?out:[[x,y,0,.35]];
    }
    const one=anchors(a,4221),two=anchors(b,1873);
    const stroke=funnel||curl?two.filter(p=>p[2]===2&&p[3]>.371):[];
    const receive=vortices&&register?stroke.filter(([a,b])=>Math.abs(a-register[0])<register[2]*.5&&Math.abs(b-register[1])<register[3]*.5):[];
    const entries=[];
    for(let i=0;i<n;i++){
      const j=557+19*i;
      const [x0,y0,ma,ca]=one[Math.floor(rand(j)*one.length)];
      const goal=receive.length&&rand(j+15)<.086?receive:stroke.length&&rand(j+7)<(churn?.053:curl?.576:.775)?stroke:two;
      const [x1,y1,mb,cb]=goal[Math.floor(rand(j+1)*goal.length)];
      const u=(x0-x)/w*flip,v=(y0-y)/h,U=(x1-x)/w*flip,V=(y1-y)/h;
      const r=rand(j+2),s=rand(j+3),d=rand(j+4),z=rand(j+5);
      const lift=useFolds?smooth(norm(-v,.136,.39))*smooth(norm(-u,.094,.401)):0;
      const first=churn?Math.max(.001,(useFolds&&register?.31:fine?.328:.293)*edge(u,v)-(useFolds&&register?.156:fine?.188:.139)*v-(fine?.009:.016)+.058*(rand(j+9)-.5)-.069*lift):(curl?.355:funnel?.305:.343)*edge(u,v)+.054*(r-.5);
      const last=curl?Math.min(.994,(churn?(fine?.496:.529)+(fine?.401:.336)*edge(U,V)+.162*(rand(j+10)-.391)-(fine?.302:.203)*V:.621+.346*edge(U,V)+.083*(s-.478))):funnel?Math.min(.996,.625+.332*(1-edge(U,V))+.071*(s-.056)):Math.min(.999,.658+.308*(1-edge(U,V))+.082*(s-.41));
      entries.push([x0,y0,x1,y1,ma,ca,mb,cb,first,last,r,s,d,z,u,v,U,V]);
    }
    cache.set(qkey,entries);
  }
  // Mask each whole plate using the same arrival field as its individual pixels.
  function dissolve(src,k,old){
    if(k>=1)return;
    if(k<=0){c.drawImage(src,0,0);return}
    state(()=>{
      const remote=x-flip*2160;
      c.beginPath();c.moveTo(remote,-2);
      for(let py=0;py<1926;py+=4){
        const v=(py-y)/h;
        let u=(.5-k+.09*v)/.788;
        for(let j=0;j<3;j++)u=(.5-k+.09*v+grain(u,v))/.788;
        const ex=x+flip*w*u+13*Math.sin(k*11)*Math.cos(py*.719);
        c.lineTo(ex,py);
      }
      c.lineTo(remote,1924);c.closePath();c.clip();c.drawImage(src,0,0);
    });
  }
  // Sample a continuous opacity field. The incoming edge follows the same
  // stream function as the particles. Fine grain breaks type into filaments.
  const expose=(src,k,old)=>{
    if(!feather||k<=0||k>=1){dissolve(src,k,old);return}
    const name='flow-distance-'+key+(curl&&!old?'-in':''),cols=540,rows=960;
    if(!cache.has(name)){
      const map=new Float32Array(cols*rows);
      for(let j=0;j<rows;j++){
        const v=(2*j+1-y)/h;
        for(let i=0;i<cols;i++){
          const u=(2*i+1-x)/w*flip*((curl&&!old)?-1:1);
          const noise=.081*Math.sin(41*u-133*v)+.061*Math.sin(125*v+52*u)+
             .119*Math.sin(u*12.08-28.53*v+3.4*Math.sin(55*u+19*v))+.638*(rand(85+i+j*cols)-.5);
          const breach=curl&&old?feather*(1.73*(rand(15+i+j*cols)-.5)+.48*Math.sin(153*v+131*u)*Math.sin(79*v-107*u)):0;
          const drift=.5-.788*u+(churn?(old?(fine?-.641:-.441):.426):.09)*v+grain(u,v);
          map[j*cols+i]=(useFolds&&old?drift-.318*Math.max(0,drift-.688)/.54:drift)+feather*noise+breach;
        }
      }
      cache.set(name,map);
    }
    const distance=cache.get(name),span=feather*((curl&&old)?.201+.426*Math.sin(PI*k):.396+.825*Math.sin(PI*k));
    const mask=buffer(cols,rows,()=>{
      const data=c.createImageData(cols,rows);
      for(let i=0;i<distance.length;i++){
        const d=distance[i]-k;
        if(d<=-span)continue;
        data.data[i*4+3]=d>=span?255:255*smooth(.5+.5*d/span);
      }
      c.putImageData(data,0,0);
    },'flow-mask');
    const eroded=buffer(1080,1920,()=>{
      c.drawImage(src,0,0);
      c.globalCompositeOperation='destination-in';
      c.drawImage(mask,0,0,1080,1920);
    },'flow-eroded');
    c.drawImage(eroded,0,0);
  };
  // A piece of text travels as clipped ink, not just as a color sample.
  // Extract only the illuminated strokes. The negative spaces stay clear.
  const phaseInk=(src,incoming)=>{
    const keyInk=qkey+(incoming?'-letter-in':'-letter-out');
    if(!cache.has(keyInk)){
      const cards=[];
      const strokes=buffer(1080,1920,()=>{
        c.drawImage(src,0,0);
        const m=c.getImageData(0,0,1080,1920),rgba=m.data;
        for(let j=0;j<rgba.length;j+=4){
          const light=Math.max(rgba[j],rgba[j+1],rgba[j+2]);
          rgba[j+3]=Math.round(rgba[j+3]*sat((light-58)/63));
        }
        c.putImageData(m,0,0);
        for(let j=9;j<1906;j+=9){
          for(let i=8;i<1069;i+=8){
            const alpha=(x,y)=>rgba[4*(x+1080*y)+3];
            if(alpha(i+1,j+3)+alpha(i+4,j+5)+alpha(i+6,j+1)+alpha(i+6,j+8)<90)continue;
            const a=rand(i+2029*j),r=rand(4131*i+179*j),d=rand(i+333*j+7);
            const u=(i-x)*flip/w*(incoming?-1:1),v=(j-y)/h;
            const z=.5-.788*u+(incoming?.426:-.641)*v+grain(u,v);
            const at=(incoming?.541:useFolds?.349:.337)*(useFolds?sat(incoming?z:z-.318*Math.max(0,z-.688)/.54):z)+(r-.75)*.037+.005;
            const length=useFolds?.121+.112*a+.079*r:.086+.166*a+.081*r;
            cards.push([i,j,r,a,d,at,length]);
          }
        }
      },keyInk);
      cache.set(keyInk,[strokes,cards]);
    }
    const [strokes,cards]=cache.get(keyInk);
    const dt=incoming?1-p:p;
    const sign=incoming?-1:1;
    const path=useFolds&&foldRibbon(p);
    for(const [i,j,r,a,d,at,length] of cards){
      const f=(dt-at)/length;
      if(f<=0||f>=1)continue;
      const go=f**(useFolds?2.63:1.73),angle=(r-.49)*11.8*go;
      let ax=i+4+flip*(sign*(48+52*a)*(useFolds?go:f)+(211*r-257)*go+31*go*Math.sin(angle*1.73+j/190));
      let ay=j+4.5+(72+(a-.5)*259)*go+61*go*Math.cos(4.12*angle+i/211);
      if(useFolds){
        // Carry the actual ink into the approaching fold. A local whirl
        // pulls adjoining letters the same way before they peel apart.
        const [top,high,left,right]=path;
        const pos=sat(((j-y)/h+.5-top)/Math.max(.05,high)+.13*Math.sin(i*.016+j*.012+dt*5.88)+.18*(r-.5));
        const ix=Math.round(pos*511);
        const phase=2.21+6.83*dt+.021*j+.009*i+go*7+(d-.5)*3.41;
        const xh=x+w*flip*(lerp(left[ix],right[ix],.143+.714*a+.136*Math.sin(phase))-.5);
        const yh=y+h*(top+high*pos+.071*Math.cos(phase)-.5);
        const glide=smooth(norm(f,.081+.077*r,.937));
        ax=lerp(lerp(i+4,ax,.51),xh,glide);
        ay=lerp(lerp(j+4.5,ay,.69),yh,glide);
      }
      const size=1-.581*(useFolds?go:f);
      c.save();
      c.translate(ax,ay);c.rotate(angle);c.scale(size+1.37*go*go,size);
      c.globalAlpha*=(useFolds?.851:.967)*sat(f*(useFolds?23:13))*(1-smooth(norm(f,(useFolds?.458:.31)+.16*d,1)));
      c.drawImage(strokes,i,j,8,9,-4,-4.5,8,9);
      c.restore();
    }
  };
  if(fracture){
    fracturePlate(key,a,p,false,x,y,w,h,flip,register,billow,dust,vortices);
    fracturePlate(key,b,1-p,true,x,y,w,h,flip,register,billow,dust,vortices);
  }else{
  expose(a,norm(p,.008,churn?(sideflow?.423:useFolds?.367:fine?.337:.306):curl?.366:funnel?.319:.363),true);
  expose(b,norm(1-p,.004,churn?(fine?.632:.594):curl?.423:funnel?.401:.359),false);
  }
  if(glyphs&&!useFolds){
    if(p<.66)phaseInk(a,false);
    if(p>.381)phaseInk(b,true);
  }
  // The broken-up window rolls off its lower right corner. Push the
  // suspension forward, then compress the sheet against the top left.
  // Columns are phase, horizontal and vertical center, radii and shear.
  const current=churn?[
    [0, .576,.433,.192,.185,-.48],
    [.083,.388,.523,.31,.364,-.71],
    [.166,.179,.327,.326,.359,-.864],
    [.252,-.039,.111,.29,.320,-.335],
    [.347,-.043,.045,.277,.27,.441],
    [.426,.042,.078,.246,.227,.526],
    [.489,.087,.049,.222,.191,-.034],
    [.575,.057,-.097,.235,.171,-.735],
    [.641,-.028,-.211,.276,.156,-.844],
    [.743,-.192,-.264,.196,.119,-.383],
    [.858,-.302,-.245,.082,.102,.162],
    [1,-.338,-.243,.038,.053,.033]
  ]:null;
  const course=at=>{
    let i=1;
    while(i<current.length-1&&at>current[i][0])i++;
    const q=current[i-1],b=current[i],l=current[Math.max(0,i-2)],r=current[Math.min(current.length-1,i+1)];
    const t=norm(at,q[0],b[0]),dt=b[0]-q[0],z=smooth(t);
    return q.slice(1).map((v,j)=>{
      j++;return lerp(v,b[j],z)+dt*t*(1-t)*((1-t)*(b[j]-l[j])/(b[0]-l[0])-t*(r[j]-v)/(r[0]-q[0]));
    });
  };
  if(fine&&churn){
    // The lower corner lags while the crest crosses. The last white flecks
    // skim the surface after the headline is already visible.
    const skew=[.041,.031,.019,-.049,-.061,-.021,.029,.047,.031,.03,.027,.039];
    const shear=[-.04,-.13,-.066,-.126,.067,.051,.09,.077,.053,.115,-.159,-.041];
    for(const [i,row] of current.entries()){
      row[1]+=i<7?-.007:i<9?.007:.062;
      row[2]+=skew[i];row[3]*=i<8?1.049:1.217;row[4]*=i<8?1.057:1.24;
      row[5]+=shear[i];
    }
  }
  const funnelPoint=Array.isArray(converge)&&churn;
  const field=churn&&course(p),nextField=churn&&course(p+.007);
  const wind=useFolds&&(billow?billowWind(p):foldWind(p));
  const ribbon=billow?billowBody:foldRibbon;
  const face0=useFolds&&ribbon(p),face1=useFolds&&ribbon(p+.011);
  const flecks=[];
  const parts=Array.from({length:useFolds?60:36},()=>[]);
  for(let [x0,y0,x1,y1,ma,ca,mb,cb,lo,hi,r,s,d,z,u,v,U,V] of cache.get(qkey)){
    if(register){
      if(mb===2)hi=Math.min(hi,Math.min(.924,.779-.297*U-.134*V+.114*(r-.48)));
      else if(cb>.481)hi=Math.min(hi,.706-.171*U-.136*V+.088*(r-.58));
      else hi=Math.min(hi,.806-.152*U-.158*V+.047*(r-.531));
      if(x1>register[0]-register[2]/2&&x1<register[0]+register[2]/2&&
         y1>register[1]-register[3]/2&&y1<register[1]+register[3]/2){
        if(vortices){
          const band=.5+.5*Math.sin(24.7*V+10.4*U+2.3*Math.cos(11.3*V+7.2*U));
          const cap=.861+.088*s+.112*(z-.46)-.103*band-.026*Math.sin(48*V);
          hi=mb===2?cap:.76+.109*z+.083*(s-.5);
        }else hi=.793+.118*s+.056*(z-.35);
      }
    }
    if(p<=lo||p>=hi)continue;
    const k=norm(p,lo,hi);
    // Two shear layers curl in opposite directions around a raised center.
    const strand=(s>.22+.58*feather?1:-1)*spin;
    const zone=(d-.5)*.16;
    const position=f=>{
      if(useFolds&&billow){
        const dt=(hi-lo)*(f-k),at=p+dt,a=dt/.011;
        const ht=lerp(face0[1],face1[1],a),top=lerp(face0[0],face1[0],a);
        const far=z<.336,rim=z>.948,front=z>.995;
        const roll=at*(12.18+11.67*z+2.4*d)+r*21.43+4.89*z;
        const curl=roll+3.6*Math.sin(8.2*s+1.467*roll)+.575*Math.cos(4*d);
        // Mirror at the limits. Shears compose without punching repeating
        // horizontal holes in the center of the plume.
        const v=s+.837+.147*Math.sin(roll*.617+7.9*d)+.076*Math.cos(14*d+roll*1.638+z*56)+.046*Math.sin(curl);
        const j=Math.min(511,511*sat(1-Math.abs(1-(v+.163)%2)));
        const n=Math.min(510,j|0);
        const q=sat(lerp(lerp(face0[4][n],face0[4][n+1],j-n),lerp(face1[4][n],face1[4][n+1],j-n),a));
        const i=Math.min(510,q*511|0),g=q*511-i;
        const l=lerp(lerp(face0[2][i],face0[2][i+1],g),lerp(face1[2][i],face1[2][i+1],g),a);
        const rt=lerp(lerp(face0[3][i],face0[3][i+1],g),lerp(face1[3][i],face1[3][i+1],g),a);
        const t=d+1+.243*Math.cos(roll*1.035+11.47*q)+.102*Math.sin(27*q-9*at-4.57*r)+.073*Math.sin(1.713*curl+6.392*r);
        let dr=1-Math.abs(1-t%2);
        const side=d>.5?1:-1;
        if(rim&&z>.989)dr=.5+side*((vortices?.327:.286)+.409*Math.abs(.5-dr)+.172*Math.cos(roll*1.208));
        const tilt=vortices?3.2*Math.sin(6.7*q+8.6*dr-4.8*at)+1.87*Math.cos(19*q-13*dr+2.3*at)+2.11*(r-.5):0;
        const eddy=2.757*Math.sin(q*4.9+14.77*at)+4.56*(dr-.5)+27*at+22*dr+21*q+tilt+(vortices?21*z:0);
        const vol=(rim?(vortices?.046:.061):far?.038:.016)*Math.min(1,ht*2.377)*(1+.287*Math.sin(roll));
        const ripple=(vortices?.009:.012)*Math.sin(5.117*q+18.719*at)*Math.sin(34.01*q-11.24*at);
        let U=lerp(l,rt,dr)+ripple+vol*(Math.sin(curl)+.62*Math.sin(roll*3.38+r*17))+.009*Math.cos(eddy);
        let V=top+q*ht+vol*(Math.cos(curl)+.51*Math.cos(2.44*roll+8.47*s))+(.012+.014*dr)*Math.sin(eddy+4.7*q+2.7*at);
        if(vortices){
          // Offset the sheets by depth and curl the ink around two moving
          // eddies, preserving the leading and trailing edges of the fold.
          const front=1-smooth(norm(z,.81,.989)),mid=smooth(norm(p,.024,.184))*(1-smooth(norm(p,.678,.952)));
          const disp=front*mid;
          const noise=rand((s*51139+r*31129+z*84167)|0)*TAU;
          const fluid=(.63+1.14*dr)*q*17.2+7.45*at-14.74*dr+1.88*Math.cos(8.4*dr+1.73*at+6.41*q);
          U+=disp*(.027*Math.sin(noise+9*at)+.018*Math.cos(q*21-7.1*at+7.73*dr)-.0066*Math.cos(eddy));
          V+=disp*(.034*Math.cos(9*at+noise)+.009*Math.sin(fluid)-(.011+.009*dr)*Math.sin(eddy+4.7*q+2.7*at));
          const angle=(sideflow?.379:.503)*Math.sin(15*at-1.79*Math.cos(7.23*q)+3*d+7.12*dr);
          const dx=U-.538,dy=V-.449;
          const fall=sat(1-3.758*(dx*dx+dy*dy));
          const theta=disp*fall*angle;
          const ca=Math.cos(theta),sn=Math.sin(theta);
          U=.538+dx*ca-dy*sn;
          V=.449+dx*sn+dy*ca;
        }
        const shift=smooth(norm(p,.389,.701))*(1-smooth(norm(p,.723,.961)));
        // The foreground doesn't linger over the icon. A trailing shadow
        // sinks to the receiving plate with the slower grains.
        const fragment=Math.sin(3.37*dr+11.43*q+22*at);
        if(far){
          U+=.087*shift+.048*shift*Math.cos(2.51*curl+31*d);
          V+=shift*(.131*s+.031*Math.cos(3.35*roll)+.171*r*r+.057*fragment+.039*Math.sin(45.3*q+3*at+6.43*dr)+.059*Math.cos(49*q+4.535*dr+2.9*at));
        }
        if(surge){
          // Two sheets stream past the type at different speeds on the
          // tiny upright prints. Fade into the measured anchors at both ends.
          const push=surge*Math.sin(PI*norm(at,.057,.842));
          const race=Math.cos(4.98*at+1.2+2.031*r)*.239;
          const band=smooth(norm(q,.33,.61));
          U+=push*((U-.5)*.834+race+.412*(band-.5));
          V+=push*((.451-V)*.592+.074*Math.sin(9.12*at+4.43*dr)+.39*(band-.5));
        }
        const lead=smooth(norm(f,.013,(far?.223:.134)+.045*z));
        // Before touching down, wind around the contours of the receiving ink.
        // Larger fragments trace the outer whirl. Keep its core transparent.
        let close=smooth(norm(f,(far?.744:.841)+.123*r,.994));
        if(vortices){
          const bend=smooth(norm(at,.382,.664))*(1-smooth(norm(at,.681,.829)));
          U+=.09*(1.07+Math.sin(2.2*q+7*d))*bend*(.492-V);
          V+=.13*bend*(.53-U);
          const onMark=register&&Math.abs(x1-register[0])<register[2]*.5&&Math.abs(y1-register[1])<register[3]*.5;
          if(onMark){
            const land=smooth(norm(f,.772+.149*r,.993));
            const arc=Math.sin(PI*land)*(.044+.118*s);
            const phase=12.77*at+5.31*dr+5.2*r+3.1*(V-.5)+1.121*Math.sin(11*at+12*d);
            U+=arc*(Math.cos(phase)+.451);V+=arc*Math.sin(phase)*.883;
            close=land;
          }
        }
        const px=x+w*flip*(U-.5),py=y+h*(V-.5);
        return [lerp(lerp(x0,px,lead),x1,close),lerp(lerp(y0,py,lead),y1,close)];
      }
      if(useFolds){
        const dt=(f-k)*(hi-lo),at=p+dt,ca=dt/.011;
        const ht=lerp(face0[1],face1[1],ca),top=lerp(face0[0],face1[0],ca);
        const far=z<.33,live=z>.961;
        const spin=(live?-1:1)*(16.41*at+22.4*s-5.67*d)+.452*Math.sin(4.13*s+.13*r);
        const trail=.64+.46*Math.sin(5.19*s+29.81*at);
        const cloth=sat(s+.052*Math.cos(spin)+.024*Math.sin(2.31*spin+7*r));
        const i=Math.min(510,Math.floor(cloth*511)),frac=cloth*511-i;
        const a=lerp(lerp(face0[2][i],face0[2][i+1],frac),lerp(face1[2][i],face1[2][i+1],frac),ca);
        const b=lerp(lerp(face0[3][i],face0[3][i+1],frac),lerp(face1[3][i],face1[3][i+1],frac),ca);
        const fil=20*at+12*d+10.228*cloth;
        const radius=((register?.016:.023)+(live?(register?.081:.132):far?.059:.022)*trail)*Math.min(1,ht*2.21);
        const curl=spin+2*PI*d+1.179*Math.sin(fil);
        let nd=live?.5+(d>.5?1:-1)*(.234+.477*Math.abs(d-.5)):.5+(.965+.117*trail)*(d-.5);
        if(live&&register)nd=.5+(d>.5?1:-1)*(.477+.204*Math.abs(d-.5)+.043*Math.sin(6.1*at+7.91*s));
        let xWave=lerp(a,b,nd)+(d-.5)*.092*Math.sin(PI*norm(at,.021,.573))+radius*(Math.sin(curl)+.536*Math.cos(2.79*fil+8.2*z))+.013*Math.cos(11.61*d+3.4*spin+22*r);
        let yWave=top+ht*cloth+radius*(Math.cos(curl)+.369*Math.sin(2.87*spin+5*r))+.009*Math.sin(2.16*curl-16*d+47*r);
        if(surge){
          const flash=surge*Math.sin(PI*norm(at,.085,.857));
          xWave+=flash*((xWave-.5)*.292+.237*Math.sin(7.6*at+1.01+1.5*s));
          yWave+=flash*((.49-yWave)*.369+.035*Math.cos(9.2*at+2.4*d));
        }
        const lead=smooth(norm(f,.008,.142+.071*z));
        const close=smooth(norm(f,far?.772+.164*r:.739+.158*z,.991));
        const bow=Math.sin(PI*norm(at,.292,.703)),lag=Math.sin(PI*norm(at,.63,.989));
        // Scatter the lower trailing rim as the plume clears the display.
        if(far)xWave+=Math.sin(PI*norm(at,.407,.937))*(.116*Math.sin(4.8*s+11.17*d+2.8*curl)+.026);
        const px=x+w*(xWave-.5+.059*bow+.048*lag-.018*Math.sin(PI*norm(at,-.033,.219))+.038*Math.sin(PI*norm(at,.128,.337)))*flip;
        const delay=far?smooth(norm(at,.399,.618))*(1-smooth(norm(at,.788,.989))):0;
        const mist=far?Math.cos(fil+1.341*curl)*.143*lag+.037*bow+delay*(.055+.176*r*r+.071*Math.sin(4.93*curl)):0;
        const py=y+h*(yWave-.5+mist-.037*bow-.008*lag+.075*Math.sin(PI*norm(at,-.025,.357))-.051*Math.sin(PI*norm(at,.287,.605))*(yWave-.445)*3.03+.015*Math.sin(PI*norm(at,.173,.651)));
        return [lerp(lerp(x0,px,lead),x1,close),lerp(lerp(y0,py,lead),y1,close)];
      }
      if(churn){
        // Use two interleaved vortices. Motion through the near layer
        // produces longer, softer streaks. Detachment is tied to the
        // moving edge of the old panel, landing to the new one's ink.
        const dt=(f-k)*(hi-lo),theta=p+dt;
        const step=dt/.007;
        const fieldAt=j=>lerp(field[j],nextField[j],step);
        const front=z>.671,turn=front?-1:1;
        const H=(s-.5)*2.62+.935*(u+.141)+.48*(V+.087);
        const D=(d-.5)*2.428+.807*v+.783*(U+.147);
        const ht=(z-.5);
        const hand=H*2.74+1.31*D;
        const ph=turn*(theta*19.41+1.461*Math.sin(2.07*H-5.194*theta)+1.35*D)+1.962*ht;
        const wave=Math.sin(H*2.49+3.976*theta+1.67);
        const jolt=2.1*Math.sin(3.026*theta+hand);
        const angle=turn*(24.182*theta+hand+.816*Math.sin(ph))+jolt;
        const tilt=fieldAt(4);
        const dx=H+(.351+.211*z)*Math.cos(ph)+.211*Math.sin(angle)+.082*Math.sin(2.88*ph+11.62*v);
        const dy=1.077*D-.19*wave+.51*Math.sin(ph)+.218*Math.cos(angle)+.154*Math.cos(2.81*ph+11.81*u);
        const haze=z<.387?.653:.05;
        const xx=dx+haze*Math.sin(3.12*angle+21.7*ht+18.5*r)+.24*Math.cos(5.479*theta+2.4*D)+.149*turn;
        const yy=haze*.81*Math.cos(3.41*ph+16.61*s)+dy*Math.sqrt(1-tilt*tilt)+tilt*dx+.531*Math.cos(2.81*D+17.22*theta)*turn+.139*turn+.27*Math.sin(3.74*ph+13.57*ht);
        const X0=x+flip*w*(fieldAt(0)+fieldAt(2)*xx),Y0=y+h*(fieldAt(1)+fieldAt(3)*yy);
        const home=funnelPoint?smooth(norm(theta,.422,.923)):0;
        let X=X0,Y=Y0;
        if(funnelPoint){
          // Pull a ribbon of the original panel into the selected icon.
          // The upper edge stays under the heading.
          const edgeX=converge[0], edgeY=converge[1];
          const fold=Math.sin(PI*home);
          const band=.071*w*Math.sin(13.61*theta+4.51*(s-.5)+3.62*H);
          const volume=2*Math.sin(PI*f)*(.148+s*.647);
          const Q=lerp(x-.185*w,edgeX,home);
          X=lerp(Q+31*fold+band*(1-home),X0,.57*(1-home)+.115*fold);
          Y=lerp(y+.118*h+band+63*volume,edgeY,home)+24*fold;
          Y=lerp(Y,Y0,.405*(1-home));
          X=lerp(X,edgeX,home*.336);Y=lerp(Y,edgeY,home*.534);
        }
        const lead=smooth(norm(f,-.008,(fine?.257:.19)+.084*z));
        const close=smooth(norm(f,(funnelPoint?.435:fine?.561:.698)+.076*z,.991));
        return [lerp(lerp(x0,X,lead),x1,close),lerp(lerp(y0,Y,lead),y1,close)];
      }
      if(curl){
        // Move the crest of a cross-current up the height of the screen.
        // One set of particles occupies the core. Another, nearer layer
        // peels back along the outside. The destination writes right to left.
        const theta=p+(f-k)*(hi-lo);
        const lead=smooth(norm(f,0,.314));
        const close=smooth(norm(f,converge?.364:.619,converge?.933:.999));
        const front=z>.917,side=front?-1:1;
        const lane=(v*.563+(s-.5)*.772+(d-.5)*.301);
        const phase=15.19*(theta-.457)-.04;
        const long=lane*6.57+phase;
        const beat=.463*Math.sin(2.27*long-6.1*theta);
        const drift=10.377*f+4*z+2.34*r;
        const wake=theta*(front?15.3:18.671)+5.45*lane+5.2*d;
        const tangent=side*(wake+.53*Math.sin(2.24*long));
        const zdepth=front?1.47:.91;
        const cross=.513*(d-.5)+.271*(r-.5)+.137*(s-.5);
        const fold=.198*Math.sin(long+beat)+.036*Math.sin(2*long+.61*phase);
        const swirlX=.167*zdepth*Math.sin(tangent)+.019*Math.sin(4.51*drift+v*3.18);
        const swirlY=.081*zdepth*Math.cos(tangent)+.026*Math.cos(3.728*drift);
        const rush=1-smooth(norm(theta,.077,.435));
        const tail=smooth(norm(theta,.584,.984));
        const dist=(converge?.706:.89)+.127*Math.sin(4.98*lane+f*4);
        const cx=.473*rush-.438*tail;
        const cy=.062-.204*tail+.038*Math.sin(11.23*theta);
        const contour=lane*dist*(1-.365*tail)+.128*cross;
        const offsetX=cx+fold+cross+swirlX+.054*Math.cos(14.45*lane-6.51*f);
        const offsetY=cy+contour+swirlY+.039*Math.cos(f*13.613+4*s);
        const X=x+w*offsetX*flip,Y=y+h*offsetY;
        return [lerp(lerp(x0,X,lead),x1,close),lerp(lerp(y0,Y,lead),y1,close)];
      }
      if(funnel){
        // A continuous pair of sheets. Each source pixel departs at its local
        // wipe time, circulates in the flow, then settles on an *actual* stroke
        // of the destination. Near points sweep farther than the sand behind.
        const front=s>.786,sgn=front?-1:1;
        const enter=smooth(norm(f,.021,.428)),rest=smooth(norm(f,.579,.991));
        const lane=(v*.64+(r-.5)*.48+(d-.5)*.31+(U*.176+V*.141));
        const bend=f*5.37+lane*4.18+.152*Math.sin(13*lane+2.49*f)+.179*(s-.5);
        const twist=sgn*(bend+.47*Math.sin(10.56*f+4.05*lane));
        const drift=(d-.5)*.23+(s-.5)*.31+.178*(z-.5);
        const radius=.224+.063*Math.sin(9.73*lane-5.7*f)+.052*drift;
        const eddy=.101*Math.cos(2.2*twist+6*lane+z*.54);
        const xx1=-.39*(p-.497)+Math.cos(twist)*radius*1.09+.43*lane+eddy+.21*drift;
        const yy1=.701*lane-.073+.141*Math.sin(twist+drift)+.582*drift+.078*Math.sin(7.39*f+8.412*lane);
        const jolt=(z-.5)*.052+z*z*z*.048;
        const wave=f*10.294+13.233*lane+4.36*s;
        const orbitX=x+w*(xx1+jolt*Math.cos(wave))*flip;
        const orbitY=y+h*(yy1+jolt*Math.sin(wave));
        const wx=lerp(lerp(x0,orbitX,enter),x1,rest);
        const wy=lerp(lerp(y0,orbitY,enter),y1,rest);
        return [wx,wy];
      }
      const phase=smooth(f),arc=Math.sin(f*PI),pack=arc*arc;
      const ax=lerp(u,U,phase),ay=lerp(v,V,phase);
      const phi=(r-.5)*.73+(.58*u+.61*v+.43*U+.42*V)+zone;
      const bend=(f*6.44+(z-.5)*.317+phi*1.82)*strand;
      const theta=bend+(.46+feather)*Math.sin(3.1*phi+9*f);
      const radius=.245+.057*Math.sin(12.1*phi)+.092*(d-.5)+feather*(s-.52);
      const xx=radius*Math.cos(theta)+.371*phi+ax*.33+.081*Math.sin(2*theta+phi);
      const yy=radius*.84*Math.sin(theta)+.252*phi+ay*.4+.06*Math.sin(7.1*phi-9.58*f);
      const lag=arc*(.37-.92*f)*.731;
      const turn=arc*7.83+3.14*z+f*8;
      const dx=.067*(z-.5)*Math.cos(turn)*arc,dy=.102*(s-.5)*Math.sin(turn)*arc;
      const X=x+w*(lerp(ax,xx,pack)+lag+dx)*flip,Y=y+h*(lerp(ay,yy,pack)-.108*arc+dy);
      // Keep the outgoing type in the current and use only the saturated
      // strokes to charge the incoming symbol. Each stroke ends at the symbol.
      if(mixFlow&&converge){
        // Mix red and white strands in the same corkscrew, then draw a
        // fraction of each toward the exact receiving icon. Keep fine motion
        // everywhere else so the new plate can form along the moving edge.
        const swirlP=norm(f,.318,.968);
        const ingress=smooth(swirlP)*(.67+.33*sat(swirlP*4));
        const twist=(.167+z*.43)*Math.sin(swirlP*PI);
        const j=twist*(127+192*d);
        const u2=lerp(X,converge[0]+61*(r-.5),ingress);
        const v2=lerp(Y,converge[1]+48*(d-.5),ingress);
        if(s<.551)return [u2+j*Math.sin(theta*1.08),v2+.83*j*Math.cos(theta*1.08)];
        return [X,Y];
      }
      if(!converge||ma!==2||s<.237)return [X,Y];
      const focus=smooth(norm(f,.144,.877));
      const crimp=Math.sin(PI*norm(f,.071,.952));
      const xf=converge[0],yf=converge[1];
      const curlScale=(.15+s*.45+z*.31);
      const [cx,cy]=pathPoint([x0,y0],[xf+35*(r-.51),yf+46*(d-.5)],
             [x+.58*w+z*135,y+h*(.267+.244*s)],[x+.257*w,y-h*(.806-.516*d)],smooth(f));
      const j=crimp*curlScale*(72+182*z);
      return [lerp(X,cx+j*Math.sin(theta),focus),lerp(Y,cy+j*.749*Math.cos(theta),focus)];
    };
    const [sx,sy]=position(k);
    const near=z*z*z*z;
    const dt=useFolds?.00012+.00207*near+.000257*d+(z>.961?.00884:0):churn?.000113+.00263*near+.000228*d+(z>.959?.0115:0):curl?.00026+.0073*near+.00039*d+(z>.955?.0068:0):funnel?.00113+.0082*near+.00163*(1-s):.00093+(.0126+feather*.116)*near+.002*(1-s);
    let [ex,ey]=position(Math.min(.99999,k+dt));
    if(fine){
      // A short near-horizontal streak at release evolves into granular dust.
      const m=(useFolds?.665:glyphs?.541:1)*(1-smooth(norm(p,.193,.547)));
      const hand=Math.sign(ex-sx)||1;
      ex+=hand*(.97+.644*z+12.3*near)*m;
      ey=lerp(sy,ey,useFolds?.885-.256*m:.822-.477*m);
    }
    if(churn){const g=(ex-sx)*(ex-sx)+(ey-sy)*(ey-sy);const m=useFolds?19+51*near:glyphs?29+54*near:fine?15+41*near:28+64*near;const q=1/Math.sqrt(1+g/(m*m));ex=lerp(sx,ex,1.38*q);ey=lerp(sy,ey,(useFolds?.831:.687)*q)}
    const lum=lerp(ca,cb,smooth(k)),bright=sat(.82*lum+.22*s);
    const baseKind=r<bias?(ma||mb):(mb||ma);
    const kind=curl?((r<(churn?(billow?.166+.16*smooth(norm(p,.347,.599)):useFolds?.27+.269*surge+.196*smooth(norm(p,.354,.571)):glyphs?.235+.312*smooth(norm(p,.339,.65)):fine?.226+.229*smooth(norm(p,.143,.663)):.268+.183*smooth(norm(p,.147,.682))):.325+.367*smooth(norm(k,.632,.996))))?(k>(churn?.898:.783)?mb:2):k<(churn?.021:.12)?ma:0):funnel?((r<.279+.41*smooth(norm(k,.609,.946)))?mb:k<.28?ma:0):mixFlow&&k>.178&&k<.836&&rand(x0+y0*113+z*224)<.612?(rand(x1*18+y0+s*8432)<.427?2:0):baseKind;
    const layer=useFolds?(z>(vortices?.99637:billow?.99763:register?.99841:.9977)?4:z>(vortices?.9891:billow?.99276:register?.99372:.989)?3:z>(vortices?.961:billow?.968:register?.974:.973)?2:z>(billow?.735:.716)?1:0):
       z>(glyphs?.962:curl?.955:funnel?.968:.956)?2:z>(curl?.678:.55)?1:0;
    const lumMix=churn?sat(.444*bright+(useFolds?.226:.164)*(1-smooth(norm(p,.179,.633)))+.529*rand((x0+y0*115+s*13971)|0)):bright;
    const col=kind*4+Math.min(3,Math.floor(lumMix*4));
    if(useFolds){
      // The shape follows the crest, but a flake turns with the local
      // shear. Vary length with velocity and create a parallax layer.
      const U=(sx-x)/w*flip+.5,V=(sy-y)/h+.5;
      const live=layer>1;
      // Use the projected fold to locate each fleck in the volume, including
      // overlaps in screen space. Keep the middle soft and light the near rim.
      const lane=Math.max(0,Math.min(511,Math.round((V-face0[0])*511/Math.max(.05,face0[1]))));
      const xA=face0[2][lane],xB=face0[3][lane];
      const edge=smooth(norm(Math.abs(U-(xA+xB)*.5)/(.001+Math.abs(xA-xB)),.242,.604));
      const gain=smooth(norm(k,.015,.213))*(1-smooth(norm(k,.786,.992)));
      const breeze=wind(U,V);
      const whorl=.159*Math.sin(11.57*U+11.71*V+22*p)+.091*Math.cos(23*V-19*U+11*p);
      const slip=(z-.4)*.17+.242*Math.sin(3.351*d+12.12*r+18.15*s+12.1*k);
      const drift=live?.311*Math.sin(10.57*d+17.23*U-18.13*V+32.629*p):.139*Math.sin(U*16+V*23+41*p);
      const wave=smooth(norm(p,.269,.471))*(register?.931:1);
      const spine=(1.118+.147*wave)*breeze;
      const base=flip*(1-.33*surge)*(spine+(whorl+slip)*(.656+.901*gain)+drift*1.043-.083*(1-gain));
      const theta0=register?base*(live?.734+.551*edge:.792+.397*edge)+.073*Math.sin(p*11+6*d)+.094*Math.cos(U*12.1+V*15.2+14*p):base;
      // Paint some grains tumbling almost face-on and others flattened
      // by velocity. The brightest stream rises from the lower left.
      const cross=V+1.267*(p-.322)-.967+.216*Math.sin(4.6*p-2.24*U-.555)+.173*U;
      const laneHeat=1-smooth(norm(Math.abs(cross),.043,.29));
      const upper=1-smooth(norm(V,.083,.37));
      const skip=.69-.5*smooth(norm(p,.19,.391));
      const jet=laneHeat+(.739-laneHeat)*(skip+.64*upper*smooth(norm(p,.549,.704)));
      const drift2=1.01*breeze+.069*Math.sin(18.66*U-27.31*p+11.78*V)+.072*Math.cos(21*V+11*p-1.13*U);
      const foldAngle=vortices?3.83*Math.sin(7.26*U-9.36*V+2.41*p)+2.147*Math.cos(9.7*U+6.78*V-5.33*p)+2.681*s:0;
      const mottled=.233*Math.sin(32.4*U+16.45*V+22*p+foldAngle)+.248*Math.cos(61.7*U+59.26*V+36.8*p-2.14*foldAngle);
      // Near the displaced outer edge, roll larger fragments into the wind.
      // Keep each mark on a single seeded path across the whole transfer.
      const vortex=vortices&&layer>=2?smooth(norm(p,.017,.208))*(1-smooth(norm(p,.621,.913)))*
            (.249+.781*edge)*(.816*Math.cos(8.17*s+4.37*U-6.13*V+8.45*p)+.437*Math.sin(19*d-11*p+7.2*U)):0;
      const whirl=smooth(norm(p,.04,.198))*(1-smooth(norm(p,.394,.578)));
      const cohere=vortices?.412+.338*laneHeat+.201*smooth(norm(p,.437,.782))+.249*upper*(1-jet)-.207*edge+.281*(1-smooth(norm(p,.23,.45)))-.398*whirl:0;
      const turning=smooth(norm(p,.561,.772));
      const current=vortices?(.095+.081*whirl+.251*edge+.419*turning)*Math.sin(11*V+6*U-18*p+6.29*s+1.29*Math.sin(9.3*V+7.81*U+11*p))+.068*whirl+.048+.295*turning*Math.cos(5*p-3*d+5*s):0;
      const lean=vortices?.111*whirl+.058*Math.sin(6.89*p+3.23*V)+.066*turning*edge:0;
      // Turn the underside around the near lip and the far edge back
      // through the upper strokes. Vary the tangent with particle depth
      // so the wake never resolves to a field of parallel dashes.
      const flowStart=vortices?smooth(norm(p,.011,.162))*(1-smooth(norm(p,.327,.465))):0;
      const flowEnd=vortices?smooth(norm(p,.577,.756))*(1-smooth(norm(p,.827,.961))):0;
      const curlUnder=vortices?Math.sin(12.34*U+5.33*V+7.77*p+2.79*Math.sin(7.51*V-13.53*p+4.697*U)):0;
      const faceTurn=vortices?4.69*r+13.31*d-11.8*p+1.67*Math.sin(11.33*s+4.797*U+7.46*V)+6.11*z:0;
      const returnWind=vortices?(.167+.088*flowStart+.331*flowEnd)*curlUnder+
           (.170+.201*flowStart+.391*flowEnd)*Math.sin(faceTurn)
          +.157*(1-smooth(norm(p,.092,.213)))+.179*flowEnd+.316*flowStart*(.5-U)+.27*flowEnd*(.5-V):0;
      const theta=billow?flip*returnWind+flip*(1-lean)*(1-.258*flowStart)*(1-.43*cohere)*(1-.718*surge)*(drift2+(vortices?.753-.369*jet:.922-.312*jet)*(mottled+1.38*slip+.246*Math.cos(31*V-15*p+7.61*r))-.048*jet+.847*vortex+current):theta0;
      const speed=Math.hypot(ex-sx,ey-sy)*(register?.94:1),u0=Math.abs(Math.sin((r+11*s+15.34*d)*86.733));
      const inter=layer===1;
      const speedGain=Math.min(speed/69,1);
      const closePass=layer>2;
      const len=live?(closePass?6+37*u0*u0+18*speedGain:2+27*u0*u0+9*speedGain)*(.837+.203*gain)*(.749+.669*edge):
               (inter?2.16+7.98*u0+.308*speed:1.05+2.96*u0+.124*speed)*(.726+.344*gain);
      const grainPhase=.5+.5*Math.cos(7.28*U+.677*Math.cos(31.3*V)+9.5*p+4.31*Math.sin(8.4*V+27*p));
      const core=(.59+.41*gain)*(.82+.18*grainPhase)*(register?.807:1);
      if(!billow&&!live&&z<.576*core&&Math.abs(d-.5)<.29*core&&u0>.432)continue;
      if(!billow&&register&&z<.841&&grainPhase<.285&&u0>.594)continue;
      // Near the rolling edge a few blades stay crisp. Across the middle
      // faster grains stretch in the same direction, then thin into the red mark.
      const shape=vortices?(live?.434+.211*edge-.231*smooth(norm(p,.484,.819))+.119*jet+(layer>=3?.109*whirl+.078*(1-turning):0):
                                      1.163+.514*jet+.186*speedGain):1;
      const trail=vortices?(live?1.166+.349*flowStart-.573*flowEnd:1.589+.386*flowStart-.632*flowEnd)*(.571+.754*Math.cos(faceTurn*.72)**2):1;
      const mag=billow?trail*shape*(vortices?.967+.179*laneHeat+.013*smooth(norm(p,.529,.799)):1)*((dust?[.74,.876,.971,1.047,1.138]:[.893,1.143,1.238,1.271,1.179])[layer])*(layer>0?.696+.757*jet:1):1;
      let ax=mag*Math.cos(theta)*len*(1+surge*.964)*(register?live?.925:1.153:1),ay=mag*Math.sin(theta)*len*(register&&live?.922:1);
      if(register&&live&&z>.991&&edge<.49&&r>(billow?.546:.187))continue;
      const twist=(live?(vortices?.154:billow?.243:.183):layer===1?.058:0)*(breeze+.69*Math.cos(s*17+19*p))+.231*vortex+(vortices&&live?.201*Math.sin(faceTurn)+.23*curlUnder:0);
      // The frontmost ribbons are caught by the lateral stream a beat
      // after the center has turned. Keep a gap open under each crest.
      let thin=1;
      if(sideflow&&vortices){
        const whirl=smooth(norm(p,.223,.407))*(1-smooth(norm(p,.711,.926)));
        const chop=.52+.29*Math.sin(22*p+8*V+1.32*Math.sin(16*U+7*p))+.15*Math.cos(17*U+41*V+15*p);
        const solve=(a,b,u)=>Math.exp(-((u-a)**2)/(b*b));
        const pinch=(solve(.284,.069,p)*smooth(norm(V,.56,.725))*(1-smooth(norm(U,.151,.441)))+
          solve(.333,.073,p)*(1-smooth(norm(V,.294,.535)))*smooth(norm(U,.611,.793))+
          solve(.467,.091,p)*solve(.634,.143,V)*(1-smooth(norm(U,.236,.458)))+
          solve(.495,.079,p)*solve(.327,.093,V)*smooth(norm(U,.728,.935))+
          solve(.599,.081,p)*solve(.259,.145,V)*(1-smooth(norm(U,.309,.473)))+
          solve(.611,.068,p)*solve(.724,.137,V)*smooth(norm(U,.548,.763)));
        if(pinch>.014&&r<Math.min(.994,pinch*(1.279+.396*chop)))continue;
        const cross=solve(.242,.113,p)*solve(.292,.231,V)+
            solve(.407,.129,p)*solve(.599,.283,V)+
            solve(.524,.109,p)*solve(.643,.211,V)+
            solve(.631,.114,p)*solve(.244,.276,V);
        const slip=sat(.741*cross+.218*whirl)*(live?.947:.762);
        const vx=ax*(live?.829:1.039),vy=ay*(live?.723:1);
        const rot=live?(.068+.359*Math.sin(7*U+5*V-6*p)+.212*chop):.312*chop;
        const extent=Math.hypot(vx,vy)*Math.sign(vx||1);
        ax=lerp(vx,extent*(1.192-.237*chop),slip);
        ay=lerp(vy,rot*extent,slip);
        thin=1-.76*slip;
      }
      const jx=sx-.368*ax,jy=sy-.368*ay;
      let shade=col;
      if(billow){
        if(layer>1){
          if(z>.973&&jet<.145&&u0<.54)continue;
          shade=rand((y0*73+x0*51+r*71381)|0)<((dust?.223:.31)+jet*(dust?.202:.326)+.085*smooth(norm(p,.28,.531)))?8+(col%4):col%4;
          if(shade===3&&z>.978&&r>.32)shade=2;
        }
        if(layer===0&&d<.024&&lumMix>.67)shade=11;
        const flake=rand(x0+21*y1+Math.floor(93119*d)+Math.floor(71*r));
        if(vortices){
          const fleck=rand((2291*x0+433*y1+13071*z+16739*s)|0);
          // Alternate deep creases and the bright face of each ribbon.
          if(!live&&fleck<.137*flowStart+.506*flowEnd)continue;
          if(fleck>.926-.068*flowStart&&shade>=8&&p<.422)shade-=8;
          if(!live&&fleck>.904-.136*flowEnd&&shade>=8&&p>.5)shade-=8;
          const turn=smooth(norm(p,.363,.489))*(1-smooth(norm(p,.675,.832)));
          if(shade%4===1&&z>.321&&s<.327*turn)shade++;
          if(sideflow&&live&&shade>=8&&s<.164)shade=flake>.489?3:2;
          if(sideflow&&layer>0&&shade<4&&fleck<.046+.092*flowStart)shade=8+shade;
        }
        const bottom=vortices?.036*Math.sin(23*U+17*p)+.052*Math.sin(7*U-13*p)+.122*(r-.5):0;
        if(V>.47+bottom&&p>.397&&flake<.82*smooth(norm(p,.426+bottom*.23,.708+bottom*.4))*smooth(norm(V,.47+bottom,.759+bottom)))continue;
        const glass=Math.sin(V*57.3+U*7.18+11*p+1.32*Math.cos(35*U+41*V+11.75*p))*.5+.5;
        const shimmer=.5+.5*Math.sin(23*p+21*U+9*V+3.38*Math.sin(9*V+7.14*p+6.18*U));
        if(vortices&&layer<2){
          const blue=1-smooth(norm(V,.413,.817));
          if(shade>7&&flake<.395*blue*(1-smooth(norm(p,.586,.812))))shade-=8;
        }
        if(vortices&&live){
          const last=smooth(norm(p,.58+bottom,.827+.579*bottom));
          if(flake<.911*last)continue;
          const outside=(1-smooth(norm(U,.13,.59)))*smooth(norm(p,.267,.514));
          if(shade>7&&flake<.292+.226*outside-.246*laneHeat+.119*upper)shade=flake<.198?0:shade-8;
        }
        if(vortices&&layer<=1){
          const shadeBand=smooth(norm(p,.114,.24))*(1-smooth(norm(p,.616,.824)));
          if((shade===3||shade===2)&&s<.311*shadeBand)shade--;
          const bend=4.97*Math.sin(6.14*U-2.83*V+3.51*p)+1.71*Math.sin(27.41*U+29.33*V+4.11*p);
          const gap=.5+.5*Math.sin(17.8*U+18.52*V-9.8*p+bend+1.761*Math.cos(27.1*V+10.1*p));
          const tint=smooth(norm(p,.104,.215))*(1-smooth(norm(p,.819,.917)));
          if(shade<4&&flake>1-(.091+.109*smooth(norm(p,.298,.595)))*tint)shade+=8;
          if(shade>7&&z<.36&&flake<.122+.211*gap)shade-=8;
          const waist=smooth(norm(p,.127,.346))*(1-smooth(norm(p,.668,.854)));
          const rill=.5+.5*Math.sin(11.87*U+15.94*V-16*p+2.47*Math.cos(11.57*V+6*U+17*p)+1.21*Math.sin(U*24+27*V-9*p));
          const groove=smooth(norm(gap,.597,.962));
          if(z<.914&&flake<waist*(.098+.216*groove+.221*smooth(norm(rill,.569,.926))))continue;
          if(z<.72&&groove>.683&&rill>.558&&shade>1&&flake<.862*waist)shade=0;
          if(p>.592&&flake<.571*smooth(norm(p,.609,.819))&&U<.204)continue;
        }
        if(vortices&&register&&p>.689){
          // Individual grains brake before the letter strokes catch up.
          // Remove their density in rings, never at a rectangular crop.
          const focus=Math.hypot((sx-register[0])/register[2],(sy-register[1])/register[3]);
          const atInk=smooth(norm(p,.733,.884))*(1-smooth(norm(focus,.111,.929)));
          const choose=rand((11671*d+71231*r+88372*z+11321*s)|0);
          if(choose<.896*atInk)continue;
          if(shade>=4&&shade<8&&choose<.891)shade-=4;
          if(choose>.745&&shade>8&&p>.729)shade=choose>.884?2:8;
        }
        if(vortices&&register&&p>.576&&layer<3){
          // Let the dark holes in the glyph stay open as red grains
          // settle. Release the last bright edge on a curved front.
          const a=(sx-register[0])/register[2],b=(sy-register[1])/register[3];
          const slip=1.71*Math.sin(7.62*U-8.61*V+11.32*p)+.71*Math.sin(15*U+13*V+2.13*p);
          const angle=10.31*U-12.17*V+19.11*p+2.71*slip;
          const contour=.5+.5*Math.sin(21*U+27*V-21.14*p-2.27*slip+.831*Math.cos(angle));
          const fringe=.117*Math.sin(21*V-17*p+3.94*U)+.11*(s-.5)+.21*Math.cos(angle*.931);
          const tail=(1-smooth(norm(Math.abs(b-.246*a+fringe),.217,.791)))*(1-smooth(norm(Math.abs(a+.09-fringe*.72),.332,.957)));
          const phase=smooth(norm(p,.568,.747))*tail;
          if(flake<phase*(.386+.342*contour))continue;
          if(shade!==0&&phase>.163&&s<phase*(.71+.229*Math.cos(angle)))shade=shade>7?8:0;
        }
        if(vortices&&p>.467&&layer<3){
          const tunnel=smooth(norm(p,.473,.537))*(1-smooth(norm(p,.65,.721)))*smooth(norm(V,.347,.63));
          if(flake<.52*tunnel)continue;
          const last=smooth(norm(p,.521,.636))*(1-smooth(norm(p,.691,.813)));
          if(shade>7&&shade<11&&s<.361*last&&V<.5)shade++;
          if(shade<2&&z>.34&&s>.82&&d<.91*last)shade++;
        }
        if(dust&&p>.65&&layer>0&&flake<.84*smooth(norm(p,.677,.902)))continue;
        if(dust&&p>.568&&V>.343&&U<.56){
          const cross=smooth(norm(p,.566,.779))*(1-smooth(norm(U,.083,.54)))*smooth(norm(V,.344,.551));
          if(flake<cross*(layer>0?.991:.831))continue;
        }
        if(flake<((dust?(sideflow?.187:.155):.041)+.023*edge)*(1.051-.316*jet)){
          const light=sat(.176*glass+.136*shimmer+.157*rand(11552*d+8)+.786*rand(73819*d+91731*z+13971*r)+.10*edge);
          const kinetic=sat(.211+.711*rand(14911*s)+.211*Math.cos(9*p+3*d+8*U));
          const extent=1.124+kinetic*kinetic*(layer===0?5.671:7.892);
          const angle=theta+.54*Math.cos(16*d+11*s+4*U+15*p);
          const color=rand(5213*r+5765*z)<(dust?(sideflow?.168:.08):.231)+.376*jet+.184*smooth(norm(p,.34,.708))?5:0;
          const ink=light<.742?Math.floor(2.699*light):light<.87?2:light<.984?3:4;
          flecks.push(sx,sy,Math.cos(angle)*extent,Math.sin(angle)*extent,.23+.467*rand(73*U+93*d),color+ink);
        }
        if(layer<2&&shimmer*.389+glass*.281+flake<.24)continue;
        if(layer===0&&p>.523&&z<.349&&flake<.448)continue;
        if(layer>0&&u0>.731&&shimmer<.404)shade=shade%4>2?shade-2:Math.max(0,shade-1);
        if(V>.529&&p>.485&&layer<2&&flake>.648)shade=(flake<.795?0:8)+(col%2);
        if(layer>0&&shade>9&&flake<(sideflow?.324:.624)*smooth(norm(p,.427,.724)))shade--;
        if(layer===2&&edge<.334&&shade===3)shade=shimmer>.463?2:1;
      }
      parts[layer*12+shade].push(jx,jy,jx+ax,jy+ay,jx+ax*.5+ay*twist*thin,jy+ay*.5-ax*twist*thin);
    }else parts[layer*12+col].push(sx,sy,ex,ey);
  }
  const colors=tones||['#39393f','#77787e','#c2c2c6','#f4f4f6','#15233c','#354d84','#5c8dce','#6daeff','#571317','#a32826','#dd342e','#fb4740'];
  if(sideflow&&vortices&&billow&&useFolds)rollCrests(parts,p,x,y,w,h,flip);
  const fade=sat(p*16)*sat((1-p)*23);
  for(let layer=0;layer<(useFolds?5:3);layer++){
    if(billow&&layer===3&&flecks.length){
      const sparks=buffer(1080,1920,()=>{
        // Individual angular grains glint when their face crosses the light.
        for(let j=0;j<flecks.length;j+=6){
          const x=flecks[j],y=flecks[j+1],a=flecks[j+2],b=flecks[j+3],t=flecks[j+4];
          const palette=['#080709c6','#2d2628c0','#bba4a492','#e7dad6da','#faeeeeff',
            '#310505de','#611111c6','#9c2727ca','#f63a36df','#fc6352f5'];
          c.fillStyle=palette[flecks[j+5]];
          c.beginPath();c.moveTo(x,y);
          c.lineTo(x+a,y+b);
          c.lineTo(x+a+b*t,y+b-a*t);
          c.lineTo(x+.16*a+b*t,y+.16*b-a*t);
          c.closePath();c.fill();
        }
      },'chip-light');
      put(sparks,540,960,1,0,dust?.89*fade:fade,vortices?sideflow?.073:.294:dust?.811:.53);
    }

    if(!fracture&&useFolds&&layer===0&&p<.8)phaseInk(a,false);
    if(!fracture&&useFolds&&layer===1&&p>.17)phaseInk(b,true);
    const streaks=buffer(1080,1920,()=>{
      c.lineCap=billow&&layer>0&&!vortices?'square':'round';
      c.globalAlpha=useFolds?(dust?(vortices?(sideflow?[.764,.546,.521,.677,.821]:[.819,.536,.512,.664,.781]):[.93,.542,.523,.637,.804]):billow?[.864,.443,.496,.632,.815]:register?[.891,.389,.427,.539,.683]:[.944,.453,.451,.506,.641])[layer]:churn?(glyphs?[.883,.708,.41]:fine?[.917,.741,.486]:[.798,.643,.541])[layer]:curl?[.679,.691,.637][layer]:funnel?[.586,.623,.783][layer]:[.755,.765,.862][layer];
      for(let id=0;id<12;id++){
        const set=parts[layer*12+id];
        if(!set.length)continue;
        // Closer flakes catch the key light along the outside of the curl.
        const light=register&&useFolds&&layer>=3;
        const highlight=['#211a1d','#45383c','#897a77',layer===4?'#fbe5dc':'#b79c9e','#304070','#587eb3','#94d2e8','#fbfbf6',
                         '#611416','#a82223','#ee3027',layer===4?'#ff583c':'#f9352c'];
        const fast=['#19151a','#382f32','#756669',layer===4?'#e1d5d1':'#ae9893','#304070','#587eb3','#94d2e8','#fbfbf6','#65151b','#aa2527','#ea3834',layer===4?'#ff533f':'#fc352c'];
        c.strokeStyle=billow&&light?fast[id]:light?highlight[id]:colors[id];
        if(sideflow&&layer>2&&id<4)c.strokeStyle=['#141116','#352c30','#817577',layer===4?'#f3e7e5':'#bda9a7'][id];
        if(sideflow&&layer>=3&&id>=8)c.strokeStyle=['#67201f','#b82a31','#ec3935',layer===4?'#ff574b':'#ff3835'][id-8];
        if(vortices&&layer<3&&id<4)c.strokeStyle=['#201d20','#423d40','#70656a','#a999a0'][id];
        c.lineWidth=(useFolds?(dust?(vortices?(sideflow?[1.169,1.551,2.413,4.987,7.673]:[1.296,1.644,2.523,5.217,7.993]):[.97,1.562,2.12,3.738,6.41]):billow?[.939,1.924,2.565,4.905,8.831]:register?[.914,1.38,2.308,4.183,8.279]:[.974,1.534,3.169,6.812,10.455])[layer]:churn?(glyphs?[1.034,1.532,7.581]:fine?[1.078,1.457,5.712]:[.94,1.628,6.823])[layer]:curl?[.864,1.694,5.781][layer]:funnel?[1.04,1.91,4.72][layer]:[.978,1.83,5.65][layer])*(1+.11*(id%3));
        if(vortices&&layer>1){
          // A moving fleck spends more of the exposure near one end.
          // Give the leading edge a short round glint and a soft taper.
          const opacity=c.globalAlpha,width=c.lineWidth;
          c.lineCap='round';
          for(let pass=0;pass<3;pass++){
            const first=[0,.157,.53][pass],last=[1,.912,.834][pass];
            c.lineWidth=width*[.67,1.021,1.13][pass];
            c.globalAlpha=opacity*[.316,.579,.783][pass];
            c.beginPath();
            const p=first,r=1-p,q=last,s=1-q;
            for(let j=0;j<set.length;j+=6){
              const x=set[j],y=set[j+1],a=set[j+4],b=set[j+5],h=set[j+2],k=set[j+3];
              c.moveTo(r*r*x+2*r*p*a+p*p*h,r*r*y+2*r*p*b+p*p*k);
              c.quadraticCurveTo(r*s*x+(r*q+p*s)*a+p*q*h,r*s*y+(r*q+p*s)*b+p*q*k,
                            s*s*x+2*s*q*a+q*q*h,s*s*y+2*s*q*b+q*q*k);
            }
            c.stroke();
          }
          c.globalAlpha=opacity;
          continue;
        }
        c.beginPath();
        for(let j=0;j<set.length;j+=(useFolds?6:4)){
          c.moveTo(set[j],set[j+1]);
          if(useFolds){
            c.quadraticCurveTo(set[j+4],set[j+5],set[j+2],set[j+3]);
          }else if(layer===2){
            c.quadraticCurveTo(.47*set[j]+.53*set[j+2],.55*set[j+1]+.45*set[j+3]-1.9,set[j+2],set[j+3]);
          }else c.lineTo(set[j+2],set[j+3]);
        }
        c.stroke();
      }
    },'streak-'+layer);
    if(vortices&&!layer){
      const gain=smooth(norm(p,.051,.174))*(1-smooth(norm(p,.598,.829)));
      if(gain)put(streaks,540,960,1,0,.438*gain*fade,7.633);
    }
    if(layer!==0)put(streaks,540,960,1,0,fade*(useFolds?(vortices?[.145,.258,.227,.151,.197]:[.146,.18,.219,.241,.321])[layer]:curl?[.146,.194,.346][layer]:[.19,.44,.55][layer]),layer===1?4.5:11);
    put(streaks,540,960,1,0,fade,useFolds?(dust?(vortices?(sideflow?[.733,.946,1.302,1.586,1.962]:[1.371,1.457,1.601,1.748,2.031]):[.912,1.22,1.542,1.862,2.944]):billow?[.517,.9,1.214,1.52,2.07]:register?[.606,.933,1.162,1.812,3.093]:[.653,.958,1.178,1.961,3.511])[layer]:layer===2?(churn?(glyphs?(useFolds?1.771:1.729):fine?1.21:2.408):curl?2.211:1.62+feather*4):layer===0?(fine?.092:.537):0);
  }
}

// Divide a document in its own coordinates. Each part departs the
// moving sender, turns under a soft key light, and meets the corresponding
// corners on the receiver. A single unchanged texture owns the words.
function paperTransfer(key,sheet,from,to,progress,{nx=4,ny=3,seed=32,lift=175,drift=128,axis=1,route=false,hinge=false,curl=1}={}){
  if(!Number.isInteger(nx)||!Number.isInteger(ny)||nx<1||ny<1||nx*ny>64)
    throw Error('Use 1–64 sections in a paper transfer.');
  const W=sheet.width,H=sheet.height,w=W/nx,h=H/ny;
  const plates=[],casts=[];
  let docked=0;
  const shade=fixed('turn-shade-'+key,238,219,()=>state(()=>{
    c.filter='blur(13px)';box(37,33,165,151,13,'#020309cc');
  }));
  if(hinge){
    // The subdivisions share their corners during the entire pass. Send
    // the outer lip first, then carry the name through the bend and
    // flatten against the slot. Compute in sheet space to preserve scale.
    const midFrom=from(0,0,0),midTo=to(0,0,0);
    const zoomA=Math.hypot(...rsub(from(1,0,0),midFrom));
    const zoomB=Math.hypot(...rsub(to(1,0,0),midTo));
    const a=sat(progress),arc=Math.sin(PI*a),f=smooth(a);
    const away=smooth(norm(a,.002,.291)),dock=smooth(norm(a,.648,1));
    const base=rmix(midFrom,midTo,f);
    const sweep=smooth(norm(a,.253,.58))*(1-smooth(norm(a,0.68,.995)));
    const scale=lerp(zoomA,zoomB,f)*(1-.071*arc-0.108*sweep);
    const yaw=axis*(50*arc+9*Math.sin(TAU*a)+2*sweep);
    const tilt=15*arc+13.7*Math.sin(TAU*a);
    const wobble=axis*(-15.2*arc+9.31*Math.sin(TAU*a));
    const pivot=rig(base[0]+axis*drift*(1.413*arc+0.6875*sweep),base[1]-lift*arc+.341*lift*Math.sin(TAU*a),
      base[2]+204*arc,scale,tilt,yaw,wobble);
    const points=[];
    const flex=rad(19+24*Math.cos(PI*a))*arc*curl;
    for(let j=0;j<=ny;j++){
      const row=[];
      for(let i=0;i<=nx;i++){
        const xx=W*(i/nx-.5),yy=H*(j/ny-.5);
        const leading=axis*2*xx/W;
        const trailing=smooth(norm(-leading,-.084,1));
        const amp=flex*(.642+.358*Math.sin(PI*j/ny))*(.11+1.21*trailing);
        const phi=2*xx/W*amp;
        const bend=Math.abs(amp)<.000001?0:(.5*W/amp)*(1-Math.cos(phi));
        const ax=Math.abs(amp)<.000001?xx:.5*W/amp*Math.sin(phi);
        const bank=arc*Math.sin(PI*(i/nx-.43*a)+TAU*a)*(.36+.72*trailing);
        const pos=pivot(ax,yy+bank*12,axis*bend+bank*(14+18*j/ny));
        row.push(rmix(rmix(from(xx,yy,0),pos,away),to(xx,yy,0),dock));
      }
      points.push(row);
    }
    const outer=[points[0][0],points[0][nx],points[ny][0],points[ny][nx]];
    const ctr=rmix(outer[0],outer[3],.5);
    const shadow=outer.map(p=>radd(rmix(ctr,p,1.422-.157*arc),[16*arc,6+55*arc,-11-99*arc]));
    casts.push([shade,shadow,1,-2,0,.626+.044*arc-.315*smooth(norm(a,.748,1))]);
    // Shade the sheet continuously before it bends. Every patch uses
    // the same light and a common reflection measured across the page.
    const atlas=buffer(W,H,()=>{
      c.drawImage(sheet,0,0);
      const band=.422/PI,dx=1/W,dy=band/H;
      const len=(1+band)/(dx*dx+dy*dy);
      const dark=c.createLinearGradient(0,0,dx*len,dy*len);
      for(let j=0;j<=24;j++){
        const u=j/24,d=arc*(.158+.146*Math.cos(5.34*a+u*(PI+.422)));
        dark.addColorStop(u,'rgba(0,0,0,'+d+')');
      }
      state(()=>{c.globalCompositeOperation='source-atop';c.fillStyle=dark;c.fillRect(0,0,W,H)});
    },'sheet-light-'+key);
    for(let j=0;j<nx*ny;j++){
      const i=j%nx,r=Math.floor(j/nx);
      const patch=[points[r][i],points[r][i+1],points[r+1][i],points[r+1][i+1]];
      const image=buffer(Math.ceil(w*1.33),Math.ceil(h*1.33),()=>{
        c.drawImage(atlas,i*w,r*h,w,h,0,0,Math.ceil(w*1.33),Math.ceil(h*1.33));
      },'sheet-fold-'+key+'-'+j);
      const gloss=[1/nx,.26/ny,i/nx+.26*r/ny];
      plates.push([image,patch,1,-.772+2.59*a,.246*arc,1,null,gloss]);
    }
    return {faces:casts.concat(plates),docked:a===1?nx*ny:0};
  }
  for(let j=0;j<nx*ny;j++){
    const col=j%nx,row=Math.floor(j/nx),rng=j*11+seed*117;
    const x=(col+.5)*w-W*.5,y=(row+.5)*h-H*.5;
    const u=x/W,v=y/H;
    const f=rand(1611+rng),g=rand(1848+rng),d=rand(6423+rng);
    const a=route?.061*col+.068*f+.071*(.5-v)+.001:.21*(.5+axis*u)+.087*f+.087*(.5-v)-.026;
    const b=.652+.211*(.5+axis*u)+.049*(.5+v)+.143*(g-.21);
    const k=norm(progress,Math.max(0,a),Math.min(1,b));
    const release=smooth(norm(k,0,.248)),seat=smooth(norm(k,.722,1));
    const ease=smooth(k),arc=Math.sin(PI*k);
    const c1=from(x,y,0),c2=to(x,y,0),p=rmix(c1,c2,ease);
    const radius=1-(.137+.459*f)*arc;
    const s=lerp(Math.hypot(...rsub(from(x+1,y,0),c1)),Math.hypot(...rsub(to(x+1,y,0),c2)),ease)*radius;
    const turn=(d>.431?1:-1);
    const bend=route?(col===0?-114:col===1?135:col===2?142:99)*arc*(.76+.37*d):0;
    const pose=rig(p[0]+bend+drift*arc*(route?(col===0?-.13:.154)+.1*turn:axis*(.649+g*.56)+.596*u+turn*.212),
        p[1]-lift*arc*(.53+.391*v+.391*(d-.5))+41*arc*Math.sin(TAU*k+f*4),
        p[2]+arc*(94+233*g+lift*.19),s,
        -17*arc+(31+129*d)*Math.sin(TAU*k)*(g<.43?1:-1),
        (53+65*f)*turn*arc,(19+34*(1-d))*Math.sin(PI*k)*turn+16*Math.sin(TAU*k));
    const plane=(a,b,z=0)=>rmix(rmix(from(x+a,y+b,z),pose(a,b,z),release),to(x+a,y+b,z),seat);
    const image=buffer(Math.ceil(w),Math.ceil(h),()=>{
      c.drawImage(sheet,col*w,row*h,w,h,0,0,Math.ceil(w),Math.ceil(h));
    },'sheet-'+key+'-'+j);
    if(k===1)docked++;
    const face=plane3(w+.31*(1-arc),h+.31*(1-arc),plane);
    if(arc>.023){
      const sh=plane3(w*1.487,h*1.498,(a,b)=>{
        const m=plane(a,b,0);
        return [m[0]+11+arc*18,m[1]+8+arc*43,m[2]-13-131*arc];
      });
      casts.push([shade,sh,1,-2,0,.644*Math.min(1,arc*3)]);
    }
    plates.push([image,face,1-arc*(.208+.284*d),-1+3*k,.034+.773*arc,1]);
  }
  return {faces:casts.concat(plates),docked};
}

// A short placeholder breaks into an ordered comparison. Arrival time
// belongs to a tile. The caller can use 'parked' for an exact live count.
function splitStrip(cols,rows,count,u,foil=false){
  if(!Number.isInteger(cols)||!Number.isInteger(rows)||cols<1||rows<1||
     !Number.isInteger(count)||count<0||count>cols*rows)throw Error('Invalid comparison capacity');
  const slots=[];
  let parked=0;
  const maxRow=Math.ceil(count/cols)-1;
  for(let j=0;j<count;j++){
    const col=j%cols,row=Math.floor(j/cols),d=rand(4973+j);
    const rank=(foil?.745:.391)*col/Math.max(1,Math.min(cols,count)-1)+(foil?.255:.609)*row/Math.max(1,maxRow);
    const start=(foil?.592:.553)*rank+(foil?.136:.064)*(rand(1663+j)-.286);
    const end=Math.min(.998,start+.26+(foil?.152:.107)*d);
    const q=norm(u,Math.max(0,start),end);
    if(q===1)parked++;
    if(!q)continue;
    const s=1-(1-q)**2.71,twist=Math.sin(PI*q);
    const step=col-(cols-1)/2;
    const x=lerp(.322*step+.261*cols,step,s)+.469*twist*(d-.27);
    const y=lerp(.027*(d-.4),row-(rows-1)/2,s)-.664*twist;
    const roll=(.5-d)*31*twist;
    slots.push({x,y,j,q,roll,turn:94.3*(1-q)+twist*(16+37*d),shine:sat(1-Math.abs(u-end-.022)*11.66)});
  }
  return {slots,parked};
}
function comparisonTiles(cx,cy,step,cols,rows,count,progress,entry=1){
  const strip=splitStrip(cols,rows,count,progress);
  const fadeUp=smooth(norm(entry,.15,1));
  if(fadeUp>0){
    for(let j=0;j<cols*rows;j++){
      const x=cx+(j%cols-(cols-1)/2)*step,y=cy+(Math.floor(j/cols)-(rows-1)/2)*step;
      tokenTile(x,y,.93*step,'off','',.93*fadeUp);
    }
  }
  const f=cubic(entry),k=1-smooth(norm(progress,.212,.834));
  const w=cols*step*.88*k*f;
  if(w>.4){
    const x=cx-cols*step*.44+cols*step*.868*(1-k),y=cy-.492*step;
    box(x,y,w,.984*step,.94,fade(0,y,0,y+step,'#4fbcfa','#2698de','#1884ca'));
  }
  for(const {x,y,j,q,roll,turn,shine} of strip.slots){
    flipCell(cx+step*x,cy+step*y,.95*step,turn,'ocean','',.731*shine,roll,sat(q*4));
  }
  return strip.parked;
}
// Arrange glossy cells in diagonal order and propel each around the turn
// into one seat. The queue length and the count come from the same schedule.
function tileWave(cols,rows,count,step,clock,x,y,stagger=0,packed=false,sequential=false,peel=false){
  const key='tile-order-'+cols+'-'+rows+'-'+count+(sequential?'-dated':'');
  const railLength=Math.max(2.5,cols+1.126);
  // Space the releases uniformly along a feed rail, then slow the ending
  // to let the last few days make separate contacts in the far corner.
  const when=v=>sequential?.762*v:peel?0.582*v+0.2294*v**3.485:.593*v+.166*v**6.741;
  const bendAt=t=>1.64+(railLength-1.64)*(1-(1-sat(t/.603))**2.122);
  if(!cache.has(key)){
    const seats=[];
    for(let j=0;j<count;j++){
      const row=Math.floor(j/cols),col=j%cols;
      seats.push({j,row,col,time:sequential?j:row+col-.273*row/rows+.043*Math.cos(j*7.214)});
    }
    cache.set(key,seats.sort((a,b)=>a.time-b.time));
  }
  const order=cache.get(key),items=[];
  let parked=0;
  const gate=bendAt(clock);
  for(let i=0;i<order.length;i++){
    const {j,row,col}=order[i];
    const size=step*.934;
    const X=x+col*step,Y=y+row*step;
    const portion=i/Math.max(1,count-1),start=when(portion);
    const file=rand(1183+i),other=rand(739+i);
    const dx=bendAt(start)-col;
    const L=Math.hypot(dx,row);
    // Dates have to land in order, including across a line break.
    // Separate the contact sequence from the bend through the rail. The longer
    // diagonal paths begin earlier and every number finishes on its own seat.
    const landing=0.1126+0.6692*portion+0.1945*portion**4.1+(1-portion**15)*(-0.034*(L/rows-.464)-.0012*(file-.5));
    const duration=sequential?.219+.016*portion:peel?Math.min(.999,Math.max(start+.121,landing))-start:Math.min(.997-start,.091+.132*L/rows+.044*file+.038*portion-.024*portion**5.4);
    const u=norm(clock,start,start+duration),lead=(start-clock)*count;
    if(u===1)parked++;
    const bend=1-smooth(norm(lead,.02,packed?.91:2.616));
    const late=smooth(norm(portion,.437,1));
    const rail=x+step*(gate+lead*(peel?.215+.052*late:packed?.166+.032*late:.191+.005*file+.139*late));
    const show=norm(clock,.002,.041)*(1-smooth(norm(lead,23,28)));
    if(!show)continue;
    const swing=Math.sin(PI*u);
    const p=1-(1-u)**(peel?1.489+.204*file:1.221+file*.291);
    // A shallow lateral wave through the feed. Keep the numbered count
    // tied to physical contact even when neighboring flips lag one another.
    const hop=stagger*(.212*Math.sin(.952*i)+.289*(other-.539));
    const entry=y+step*(packed?.013+.004*file-.149*late+.152*hop:.011+.011*file-.273*late+hop);
    const ox=X+dx*step;
    const [a,b]=pathPoint([ox,entry],[X,Y],
          [X+(.627+.244*late)*(ox-X),y+step*(-.073+.091*other-.231*late+.736*hop)],
          [X+(-.305+.495*file)*step+late*(ox-X)*(peel?0.508:.392),Y-step*(peel?0.6844:1)*(.367+.496*file+.585*late)],p);
    const delay=stagger*(.162*Math.sin(2.32*i+.772)+.095*(file-.5));
    const angle=(86+4*file)*(1-smooth(norm(u,(peel?.333:.211)+.118*other+.093*late+delay,Math.min(.994,(peel?.893:.836)+.145*file+.553*delay))))+swing*(file-.47)*(72-22*late)*(peel?0.719:1);
    const twist=-11.1+19.4*other;
    const tilt=(peel?0.9651:1)*(twist*(1-p)*bend*(packed?smooth(norm(u,.002,.223)):1)+(4.13-19.8*row/rows)*swing+(8.31+8.64*file)*Math.sin(PI*u*2));
    const px=u===0?rail:a;
    const py=u===0?lerp(y+(packed?.019-.103*late:.024-.191*late+hop)*step,entry,bend):Math.max(y-(.236+.47*stagger)*step,b);
    const flash=norm(u,.492,.989);
    items.push({j,arrival:start+duration,x:px,y:py,w:size*(.901+.099*p+(peel?.079:.119)*swing),
         angle:lerp(packed?89:89+1.4*other,angle,bend),tilt,op:show,glint:.46*Math.sin(PI*flash),u});
  }
  return {items:items.reverse(),parked};
}

// A three-dimensional grid of marks. The first ring settles before the next
// one. Each new mark has a unique place and entry time. The index can drive
// a synchronized readout. This is an illustration, not a process trace.
function volumeStamp(label){
  return fixed('meter-stamp-'+label,396,121,()=>{
    box(2,2,392,116,7,'#f1f1f1','#d8d8d9',2);
    box(4,3,388,3,1,'#fff');
    const size=Math.min(76,76*344/Math.max(1,measure(label,76,400,'Times New Roman')));
    text(label,198,60+.332*size,size,'#121214',400,'center','Times New Roman',0,367);
    segment(8,117,388,117,'#707074',3);
  });
}
// The out-of-focus trailing tickets share a small set of prefiltered
// surfaces. Blurring each projected rectangle individually would require
// a new offscreen layer for each ticket and every shutter sample.
function softTicket(stamp,label,color,sigma,ax,ay,bx,by){
  const W=Math.hypot(ax,ay),H=Math.hypot(bx,by);
  if(W<.099||H<.099)return;
  const ratio=stamp?3.273:W/H;
  const aspect=stamp?3.273:ratio<1.48?1.15:ratio<2.3?1.9:ratio<3.45?2.865:4.199;
  const h=stamp?68:32,w=Math.round(aspect*h);
  const profile=sigma*h/H;
  const spread=Math.min(28,Math.max(.9,Math.pow(1.37,Math.round(Math.log(profile)/Math.log(1.37)))));
  const outer=Math.ceil(2.94*spread)+1;
  const key='focus-ticket-'+(stamp?'stamp-'+label:color)+'-'+w+'-'+spread;
  const plate=fixed(key,w+2*outer,h+2*outer,()=>{
    c.filter='blur('+spread+'px)';
    if(stamp)c.drawImage(stamp,outer,outer,w,h);
    else{c.fillStyle=color;c.fillRect(outer,outer,w,h)}
  });
  c.drawImage(plate,-.5-outer/w,-.5-outer/h,1+2*outer/w,1+2*outer/h);
}
function countVolume(t,a,b,clearStart,clearEnd,{cols=44,rows=30,cx=540,cy=960,seed=0,label='1 min',firstLabel=null,count=cols*rows,carry=false,rate=4.591,tickEvery=0,majorEvery=0,gate=null,pair=false}={}){
  if(!Number.isInteger(cols)||!Number.isInteger(rows)||cols<2||rows<2||cols>128||rows>128||
      !Number.isInteger(count)||count<1||count>cols*rows||b<=a||clearStart<b||clearEnd<=clearStart)
    throw new RangeError('Provide a positive tile count and an ordered build, hold and clear.');
  if(!Number.isFinite(rate)||rate<.01||rate>14||![tickEvery,majorEvery].every(n=>Number.isInteger(n)&&n>=0))
    throw new RangeError('Use a finite growth rate and whole nonnegative intervals.');
  if(gate!==null&&(!Array.isArray(gate)||gate.length!==3||!gate.every(Number.isFinite)||gate[2]>a))
    throw new RangeError('Set gate to [x, y, source time] no later than the start.');
  if(pair&&(!gate||cols%2||rows%2!==1||count<2))throw Error('Use a gate, paired columns, a middle row and at least two tickets.');
  const metered=majorEvery>0;
  const key='volume-'+seed+'-'+cols+'x'+rows+'-'+pair;
  if(!cache.has(key)){
    const order=[];
    for(let j=0;j<cols*rows;j++){
      const u=(j%cols)-(cols-1)/2,v=Math.floor(j/cols)-(rows-1)/2;
      const x=u/cols,y=v/rows,index=j+seed;
      const base=Math.max(Math.pow(Math.abs(2*x),1/.432),Math.pow(Math.abs(2*y),1/.568));
      const center=pair&&Math.abs(u)<=.5&&Math.abs(v)<=1;
      const radius=center?(-2+(v===0?0:v>0?.1:.2)+.013*u):base+(pair?.0012:.0026)*rand(index+6154);
      order.push({u,v,x,y,radius,idx:index});
    }
    order.sort((l,r)=>l.radius-r.radius);
    cache.set(key,order);
  }
  const order=cache.get(key);
  const stamp=volumeStamp(label),first=pair&&firstLabel?volumeStamp(firstLabel):stamp;
  const run=norm(t,a,b),tail=smooth(norm(t,b,clearEnd));
  const factor=rate,den=Math.expm1(factor);
  // Coast to the final value on a cubic with continuous velocity. Calculate
  // its inverse once, so the readout advances on the exact contact frame.
  const knee=pair?.766:1;
  const base=Math.expm1(factor*knee)/den;
  const slope=factor*Math.exp(factor*knee)*(1-knee)/den;
  const easing=u=>base+(1-base)*smooth(u)+slope*u*(1-u)*(1-u);
  const curve=u=>u<=knee?Math.expm1(factor*u)/den:easing((u-knee)/(1-knee));
  const progress=clock=>count*curve(norm(clock,a,b));
  let seats=null;
  if(pair){
    const token='ticket-arrival:'+count+'@'+factor+'-'+knee;
    if(!cache.has(token)){
      const marks=new Float64Array(count);
      for(let i=0;i<count;i++){
        const y=(i+1)/count;
        if(y>=1){marks[i]=1;continue}
        if(y<=base){marks[i]=Math.log1p(y*den)/factor;continue}
        let lo=0,hi=1;
        for(let j=0;j<31;j++){
          const mid=(lo+hi)*.5;
          if(easing(mid)<y)lo=mid;else hi=mid;
        }
        marks[i]=lerp(knee,1,(lo+hi)*.5);
      }
      cache.set(token,marks);
    }
    seats=cache.get(token);
  }
  const at=clock=>Math.floor(1e-5+progress(clock));
  if((pair?t<gate[2]:t<a-.411)||t>=clearEnd)return at(motion.time);
  const present=progress(t),arriving=pair?Math.max(2,at(t+.587)):at(t+.459);
  // Seats near the center fill first. Four columns of large chips become
  // an elliptical shell. The camera passes through its rim into the
  // final concave wall. Keep the same row and column for each seat.
  const bend=smooth(norm(run,metered?.142:.138,metered?.594:.671));
  const swing=smooth(norm(run,pair?.848:metered?.74:.802,pair?.998:metered?.994:.986));
  const curvature=bend*(1-swing);
  const settleZoom=pair?.038*smooth(norm(run,.818,.995))+.056*smooth(norm(t-clearStart,.023,.217))-.068*smooth(norm(t-clearStart,.226,.677)):0;
  const width=(602+(pair?39:0)*curvature-182*bend+(metered?153:146)*swing+9.5*tail+7.56*curvature)*(1+settleZoom);
  const height=(236+(pair?23:29)*bend+(pair?212:195)*swing+(metered?42*swing:0))*(1+settleZoom);
  const zoom=Math.min(1,(Math.max(14,present+1.3)/count));
  const edge=norm(t,clearStart,clearEnd);
  const baseY=129+177*smooth(norm(t,a-.251,a+.336));
  const dots=[],mx=Math.min(arriving,count);
  const rays=smooth(norm(run,.234,.522))*(1-smooth(norm(run,.817,1)));
  // The column walls fan out from the clock. Whiten the near layer as
  // the perspective opens up. Each streak follows its own ticket.
  const fanOut=pair?smooth(norm(run,.139,.431))*(1-smooth(norm(run,.842,.979))):0;
  const lip=pair?smooth(norm(run,.077,.269))*(1-smooth(norm(run,.827,.965))):0;
  const wind=smooth(norm(edge,.01,.143))*(1-smooth(norm(edge,.822,1)));
  // Sample the preceding curved path for the shutter interval. Each tail
  // originates on its own ticket and dies before the seat is occupied.
  const streaks=[];
  for(let i=0;i<mx;i++){
    const {u,v,x,y,radius,idx}=order[i];
    const amp=rand(4031+idx),d=rand(8122+idx),depth=rand(6301+idx);
    const approach=((metered?.25:.276)+.119*amp+.054*d*d)-(metered?.111:.042)*smooth(norm(run,.584,.928))-(metered?.047:0);
    const time=a+(b-a)*(seats?seats[i]:Math.log1p((i+1)/count*den)/factor);
    const split=gate?1-smooth(norm(i,pair?2:4,pair?22:13)):0;
    const rule=gate&&pair?gate[2]+(i<2?.051*i:.259+.046*(i-2)+.112*(amp-.217)+.039*d):0;
    const open=split?lerp(time-approach,pair?Math.min(time-.019,rule):gate[2]+.017*i,split):time-approach;
    const gust=pair&&i>1?.372*(.219-d*d)+.141*(.5-amp):0;
    const enter=norm(t,open+(time-open)*gust,time);
    const delay=(pair?.573:metered?.531:.544)*(x+.5)+(pair?.075:metered?.072:.082)*d+(pair?.006:metered?.079:.091);
    const drop=norm(edge,delay,delay+(pair?.282:.279)+.049*amp);
    if(enter<=0||drop>=1)continue;
    const flight=Math.sin(PI*enter),trail=Math.sin(PI*drop);
    const size=lerp(Math.min(1,Math.max(zoom,(i+1)/count)),zoom,smooth(norm(enter,.631,1)));
    const ax=size**.432,ay=size/ax;
    const X=x*2/ax,Y=y*2/ay;
    // Parametric projected saddle. Evaluate both tangent vectors for
    // every tile. The seams stay aligned through the inversion.
    const x2=X*X,y2=Y*Y;
    const p=.197*curvature-.123*swing,r=.073*bend-(pair?.334:.028)*swing;
    const g=-.273*curvature+.218*swing,h=.051*curvature-.174*swing;
    const x0=width*X*(1+p*(1-x2)),y0=height*Y*(1+r*(1-y2));
    const bx=x0*(1+g*y2);
    const by=y0*(1+h*x2);
    const dx=2/(ax*cols),dy=2/(ay*rows);
    const vx=width*(1+p*(1-3*x2))*(1+g*y2)*dx;
    const vy=y0*2*h*X*dx;
    const ux=x0*2*g*Y*dy;
    const uy=height*(1+r*(1-3*y2))*(1+h*x2)*dy;
    const bz=168*bend*x2+181*bend*y2+131*curvature*x2-61*bend;
    // Some tickets fly across the foreground, others climb the outer
    // silhouette. Both paths begin under the counter and meet the same
    // tangent plane at the end of their different shutter trails.
    const adv=smooth(enter),across=1-adv,near=depth**5;
    const side=X<0?-1:1;
    // The earliest tickets leave from the top application. Later
    // tickets emerge from several points along the counter's upper edge.
    const relay=carry?1-smooth(norm(i,3,metered?7:18)):0;
    const aim=carry?(1.058*X+1.62*amp-.513-.56*depth)*(metered?.151:.32):0;
    let startX=(metered?43:18)*X+(metered?121:32)*(amp-.5)+(metered?337:324)*aim;
    let startY=baseY+(metered?16:0)+9*amp+relay*(-342-72*depth);
    if(split){
      const home=pair?Math.sign(u)*(i<2?224:247*(1-d)-273*(i%3===2?1:0)):0;
      startX=lerp(startX,gate[0]-cx+home,split);
      startY=lerp(startY,gate[1]-cy+(pair&&i>1?21+108*amp:0),split);
    }
    const polar=Math.atan2(by/height,bx/width);
    const phase=side*(.211+.237*amp)*Math.cos(1.732*polar)+(.48-depth)*.61+(carry?.186*Math.cos(29*amp+13*d):0);
    if(pair&&i>=2){
      // Once the two labels are on the glass, each fresh ticket originates
      // behind the counter. Give the faster front edge room to fan out.
      const behind=smooth(norm(i,1,4));
      const birth=136+111*smooth(norm(t,a-.022,a+.416));
      startY=lerp(startY,birth+56*amp-48*d+33*Math.cos(i*.518)+26*fanOut,behind);
      startX=lerp(startX,((amp-.5)*201+side*41+58*(d-.67)+45*Math.cos(i*.528))*(1-.511*fanOut),behind);
    }
    const intensity=smooth(norm(run,pair?.003:metered?.028:.025,pair?.245:metered?.342:.384))*(1-smooth(norm(run,pair?.88:.855,pair?.965:.992)));
    // The grid remains visible through a sparse, bright rim. Only tickets
    // nearest the lens arc around the outside, the others rise from the
    // counter directly to their own seats on the tangent plane.
    const rimPass=pair&&i>1?(1-smooth(norm(i,23,94))*.243)*(depth<.252||depth>.667?1:.113):1;
    // The outside strips follow the same convex profile as their seats.
    // They climb the flanks and pass above the clock before rolling
    // towards their own rows. This changes no arrival times or counts.
    const wrap=lip*(i>7?1:0)*(depth<.193||depth>.789?.902:depth>.667?.493:0);
    const cross=(pair?depth<.084||depth>.903:depth<(metered?.263:.304)||depth>.879)&&i>5;
    const trajectory=k=>{
      const arc=Math.sin(PI*k),s=smooth(k);
      const settle=smooth(norm(k,(pair?.626:cross?.635:.621)+(pair?.083:.137)*d,pair?.942:1));
      const band=smooth(norm(k,pair?.086:.071,pair?.371:metered?.389:.372))*(1-settle)*intensity*(pair?rimPass>.32?.984:.067+.147*depth:cross?.851:.917+.078*amp);
      const turn=polar-(metered?1.064:1)*phase*(1-s)+.097*Math.sin(k*3.89)*side+(carry?arc*(metered?.623:1.06)*(d-.43):0);
      const radius=(pair?.921+.044*smooth(norm(run,.621,.939)):.962)+.091*(amp-.31)+.116*(d-.31)+.112*near+(carry?(metered?.182*depth*amp-.044:.216*depth*amp-.075):0);
      const acrossFace=pair?smooth(norm(depth,.259,.364))*(1-smooth(norm(depth,.648,.782))):0;
      const wx=width*radius*Math.cos(turn)*(1-.433*acrossFace),wy=height*radius*Math.sin(turn)*(1-.173*acrossFace);
      const z=bz*(.461+.539*s)+88*depth*(1-s)+arc*((pair?112+rimPass*(202*depth+271*near):247+126*depth+141*near)+(cross?(pair?224:154):0))-drop*(114+461*d);
      const magnify=(eye-bz)/(eye-z);
      const ix=lerp(startX,bx,s)+side*arc*(-37+77*amp);
      const iy=lerp(startY,by,s)-arc*(51+57*d+16*amp-91*relay);
      const hop=norm(k,.023,cross?.758+.099*d:(pair?.539:.456)+.179*amp);
      const pass=.5-.5*Math.cos(PI*hop);
      const swing=Math.sin(PI*hop);
      const nx=lerp(startX,wx,pass)+swing*(side*(cross?pair?27+136*amp:-37+39*amp:pair?67+162*amp:33)+(pair?144*(d-.731)+141*Math.sin(i*.571):0));
      const ny=lerp(startY,wy,pass)-swing*((cross?78+64*amp+.28*wy:31)+(pair?128*(d-.38)+29*Math.cos(i*.196):0));
      const directed=fanOut*(1-rimPass*.914);
      const funnel=pair&&i>1?(1-smooth(norm(k,.157,.716)))*(.695+.213*fanOut)*(1-.51*rimPass):0;
      const ox=lerp((ix-side*arc*directed*(-37+77*amp))*magnify,nx,band*(1-.751*directed))+drop*(pair?208-511*depth:177-441*depth)*magnify;
      const oy=lerp((iy+directed*arc*(51+57*d+16*amp))*magnify,ny,band*(1-.741*directed))+(drop*462*(amp-.5)+53*drop*drop)*magnify;
      const axis=136*(amp-.5)+49*Math.cos(i*.578-4.19*k);
      const bow=pair&&i>1?arc*(1-smooth(norm(run,.446,.868))):0;
      let dx=lerp(ox,axis,funnel)+side*bow*(46+18*amp),dy=oy-funnel*43*arc-bow*(68+51*d);
      let shine=band;
      if(wrap>0){
        const grip=wrap*smooth(norm(k,.096,.28+.11*d))*(1-smooth(norm(k,.68+.12*amp,.976)));
        const rise=norm(k,.084,.782+.144*d);
        const phi=.887+.773*(.5-amp)-rise*(2.626+.399*d)+.155*Math.sin(i*3.31+4*k);
        const arcWidth=width*(.978+.102*depth+.069*(d-.5));
        const arcHeight=height*(1.073+.128*amp+.087*(d-.5));
        const bridge=side*arcWidth*Math.cos(phi)+24*(amp-.5);
        const upper=arcHeight*Math.sin(phi)-16+11*(depth-.5);
        dx=lerp(dx,bridge,grip);
        dy=lerp(dy,upper,grip);
        shine=lerp(shine,.985-.141*depth,grip);
      }
      return [dx,dy,z,magnify,shine];
    };
    let [ox,oy,zz,lift,rim]=trajectory(enter);
    const factorX=.92+.022*curvature-(metered?.027:.021)*swing;
    const factorY=.889+.018*curvature-(metered?.043:.004)*swing;
    const w0=Math.max(1,Math.min(vx*factorX,uy*4.81));
    const h0=Math.max(1,Math.min(uy*factorY,vx*(metered?.363:.494)));
    if(Math.abs(ox)>552+w0*lift||Math.abs(oy)>486+h0*lift)continue;
    const angle0=(1-split*(1-smooth(norm(enter,0,.367))))*((carry?(.559*amp+.301*d-.417)*flight:0)+side*(.258*(1-adv)+.124*flight)-.24*X*Y*flight+.253*flight*(2*depth-1)-.424*side*rim+.076*Math.sin(PI*rim)+flight*(cross?(.511-.89*d)*rim:.141*side)+drop*(5.4*amp-2.18));
    const angle=pair?(.682+.34*depth-.174*drop)*angle0+flight*rim*(.41*Math.sin(i*7.314+5.97*enter)+.306*(depth-.5)):angle0;
    const recoil=pair&&i>1?1-.163*smooth(norm(run,.557,.879))*flight*(.682+.318*depth):1;
    const boost=recoil*lift*(1-.394*across+.011*flight+.194*near*flight+(pair?.163:-.063)*rim+(cross?.192*flight:0))*(1+(metered? .185:-.18)*drop)*(1+wind*trail*(metered?.607+1.787*near:.19+.83*near));
    const cosine=Math.cos(angle),sine=Math.sin(angle);
    const rot=boost*Math.cos((pair?.462+1.081*amp:.556+1.996*amp)*trail+1.164*flight*(2*d-1));
    const tip=boost*Math.cos((pair?.268+.833*d:.353+1.143*d)*trail+1.219*flight*(amp-.402));
    let xd=rot*(cosine*w0-sine*vy*factorX);
    let yd=rot*(sine*w0+cosine*vy*factorX);
    let xe=tip*(cosine*ux*factorY-sine*h0);
    let ye=tip*(sine*ux*factorY+cosine*h0);
    if(pair&&i<2){
      // Establish the unit once. A duplicate slides out from behind it.
      // Those same two surfaces take the first two seats on the clock.
      const start=norm(t,gate[2],a);
      const front=smooth(norm(start,0,.206)),spread=smooth(norm(start,.267+i*.033,.62+i*.053));
      const lock=smooth(norm(t,a-.077+.071*i,a+.22+.071*i));
      const seat=1-lock;
      if(seat){
        const arc=Math.sin(PI*spread),sign=i===0?-1:1;
        const sh=431+32*(1-spread)-61*arc+14*Math.sin(front*PI);
        const rz=sign*(i?.085:-.037)*arc;
        const height=113+6*front-7*i*arc;
        xd=lerp(xd,sh*Math.cos(rz),seat);yd=lerp(yd,sh*Math.sin(rz),seat);
        xe=lerp(xe,-height*Math.sin(rz),seat);ye=lerp(ye,height*Math.cos(rz),seat);
        ox=lerp(ox,sign*(225*spread+31*arc),seat);
        oy=lerp(oy,gate[1]-cy+51*(1-front)-sign*12*arc,seat);
        zz+=seat*(i?-159:139);
      }
    }
    const hour=majorEvery>0&&(i+1)%majorEvery===0;
    const white=hour||(tickEvery>0?(i+1)%tickEvery===0:depth>.895);
    const shade=pair?lerp(.601,.308,smooth(norm(run,.177,.798)))-.101*swing:lerp(.624,.321,smooth(norm(run,.177,.743)))-.127*swing;
    const shine=Math.max(0,1-Math.abs((t-time)*9.73));
    const weight=white?.944:shade+.033*amp+(metered?.021:0);
    const quiet=metered?.761-.043*Math.sin(PI*norm(run,.113,.396))+.239*smooth(norm(run,.212,.476)):carry?.493+.507*smooth(norm(run,.319,.591)):1;
    let strength=quiet*sat(weight+.287*shine+.431*flight+.218*rim+(pair?.115:.236)*trail)*(1-drop*drop)*(i===0&&gate?1:cubic(norm(enter,.003,.241)));
    if(pair){
      const still=1-smooth(norm(t,a-.041,a+.212));
      if(i<2)strength=lerp(strength,(i===0?1:.756)*smooth(norm(norm(t,gate[2],a),.344*i,.158+.324*i)),still);
      else if(t<a+.236)strength*=smooth(norm(t,a-.127+(i%7)*.024,a-.045+(i%7)*.024));
      const settled=(1-smooth(norm(run,.436,.841)))*smooth(norm(run,.021,.084));
      if(i>1&&settled>0)strength*=lerp(1-(white?.063:.152)*settled,1+.075*settled,flight);
      // Separate the trails while the center is behind the meter.
      if(i>12&&oy>139&&enter<.942){
        const veil=1-smooth(norm(Math.abs(ox),158,412));
        strength*=1-.987*veil*smooth(norm(oy,138,191))*(1-smooth(norm(enter,.741,.957)));
      }
      if(i>1){
        const tint=1-smooth(norm(run,.42,.727));
        strength*=1-(.081+.052*depth+.034*amp)*tint;
        const visible=smooth(norm(enter,.495-.26*rimPass,.927));
        const haze=.091+.843*rimPass;
        const start=1-smooth(norm(i,8,21));
        strength*=lerp(haze+(.932-haze)*visible,1-.093*flight,start);
        if(i<38)strength=Math.min(1,strength*(1+.406*flight+.159*tint));
      }
      // Raking light on the advancing edge. The punched clock and the glass
      // above it cast their own shadows. Preserve gaps and the white tabs
      // through the turn, then carry a handful of legible slips off screen.
      const flank=smooth(norm(Math.abs(ox)/width,.562,.922));
      const bright=flank*smooth(norm(run,.251,.481))*(1-smooth(norm(run,.854,.952)));
      const face=1-smooth(norm(Math.abs(ox)/width,.396,.759));
      const hush=face*smooth(norm(run,.136,.244))*(1-smooth(norm(run,.487,.644)));
      // Raise the face while a new ticket turns. Let the curved
      // shoulders fall off as the camera enters the grid.
      const keyLight=smooth(norm(run,.006,.084))*(1-smooth(norm(run,.199,.531)));
      strength*=1-.114*hush*flight;
      if(drop>0)strength*=(1-.734*smooth(norm(drop,.03,.588)));
      if(i>1){
        const facePop=keyLight*(.236+.207*face)+.104*hush;
        const rimFall=smooth(norm(run,.497,.674))*(1-smooth(norm(run,.759,.927)));
        strength*=1+facePop-.126*flank*rimFall;
      }
      if(rim>0)strength+=strength*(.264+.412*bright)*rim;
      if(bright>0)strength*=1+bright*(.117+.357*flight);
      if(drop){
        const keep=smooth(norm(depth,.781,.953));
        strength*=1-(.876-.611*keep-.15*(white?1:0))*smooth(norm(drop,.042,.717));
        if(depth>.534)strength*=1+(white?.213:.083)*trail;
      }
      strength=sat(strength);
    }
    const radial=pair&&rimPass<.239&&depth>.66&&depth<.816&&enter>.281&&oy<126;
    if(rays>.001&&flight>.064&&(cross||radial)&&enter<.839){
      const earlier=Math.max(0,enter-(pair?radial?.079+.078*d:.033+.042*d:.022+.027*d)/approach);
      const [x0,y0]=trajectory(earlier);
      const r=Math.max(2.7,Math.min(pair?23:25,(pair?radial?.593:.681:.761)*h0*lift));
      if(Math.hypot(ox-x0,oy-y0)>11)streaks.push([ox,oy,x0,y0,r,strength*flight*rays*(pair?radial?.223+.166*depth:.187+.154*depth:metered?.301+.281*depth:.326+.184*depth)]);
    }
    dots.push([zz,ox,oy,xd,yd,xe,ye,strength,depth,trail*wind*(pair?1-.938*smooth(norm(depth,.799,.913)):1),hour,white,i===0]);
  }
  dots.sort((p,q)=>p[0]-q[0]);
  group(cx,cy,1,0,()=>{
    const alpha=c.globalAlpha;
    for(const [z,x,y,ax,ay,bx,by,k,ink,drop,hour,white,lead] of dots){
      c.save();c.transform(ax,ay,bx,by,x,y);
      c.globalAlpha=k*alpha;
      const textFace=Math.abs(ax)>41&&(!hour||Math.abs(ax)>87);
      const color=hour?(!pair&&run>.988?'#90b3dc':'#fafafa'):(metered?white:ink>.861)?'#fff':'#d8d8da';
      if(drop>(pair?.194:.261)&&ink>(pair?.706:.752)){
        const amount=.572+(pair?2.057+1.328*Math.sin(x*.243+y*.071):1.718)*drop*ink*ink;
        softTicket(textFace?stamp:null,label,color,amount,ax,ay,bx,by);
      }else if(textFace){
        c.drawImage(lead?first:stamp,-.5,-.5,1,1);
      }else{
        c.fillStyle=color;c.fillRect(-.5,-.5,1,1);
        if(Math.abs(by)>9){c.fillStyle='rgba(0,0,0,.25)';c.fillRect(-.49,-.43,.98,.175)}
      }
      c.restore();
    }
    for(const [x,y,tx,ty,r,a] of streaks){
      const tail=fade(tx,ty,x,y,'#f2f2f300','#f4f5f694','#fffffff2');
      c.globalAlpha=a*alpha;
      c.strokeStyle=tail;c.lineWidth=r;c.lineCap='round';
      const turn=(x<0?1:-1)*(.062+.058*Math.cos(ty*.013))*(1-.802*fanOut);
      c.beginPath();c.moveTo(tx,ty);
      c.quadraticCurveTo(.5*(x+tx)+(y-ty)*turn,.5*(y+ty)-(x-tx)*turn,x,y);
      c.stroke();
    }
    c.globalAlpha=alpha;
  });
  return at(motion.time);
}

// The lit pixels of an outgoing panel curl in one ribbon into a precise
// point, such as a favorite, toolbar slot or download arrow. The edge is
// evaluated in panel coordinates, independently of the direction of travel.
// Streamlines through a corner are curved all the way to the seat. The upper
// rim, lower rim and tangent angles change independently as the sheet folds
// underneath itself. Coordinates are relative to the receiver, in a local
// 945 by 580 window. Only geometry travels, never pixels from another video.
function rimWind(progress,w,h){
  const poses=[
    // t     upper left x y  sag   right x  y   lower left x y  sag  right x y  tangent degrees
    [0,      -69,148,    1,  51,146,     -71,204,   3,    49,204,      88,86,76],
    [.072,  -151,114,    8,  58,112,    -140,221,   3,    66,296,      88,83,72],
    [.116,  -295,105,   11,  74,101,    -272,317,  18,    99,451,      88,79,64],
    [.16,   -473,108,   11,  92, 85,    -389,454,  54,   117,635,      87,74,55],
    [.2,    -634,106,   27, 110, 58,    -598,548,  61,   139,702,      84,48,12],
    [.242,  -766,112,   54, 125, 19,    -708,731,  43,   198,763,      72,18,-8],
    [.284,  -853,105,   84, 131,-10,    -759,797,  37,   247,812,      66,21,-22],
    [.327,  -848,127,  107, 125,-27,    -726,842,  31,   251,849,      53,23,-33],
    [.37,   -791,172,  123, 118,-37,    -681,867,  24,   264,824,      40,12,-47],
    [.411,  -732,206,  110, 111,-64,    -599,801,  37,   281,808,      34, 0,-51],
    [.454,  -637,236,   84,  96,-72,    -531,774,  24,   273,766,      25,-11,-54],
    [.496,  -543,278,   52,  83,-69,    -443,765,  34,   251,732,       9,-23,-65],
    [.538,  -421,297,   26,  69,-62,    -358,745,  15,   247,658,      -7,-34,-76],
    [.58,   -348,255,    6,  43,-51,    -192,718,  19,   246,689,     -29,-43,-83],
    [.621,  -251,211,  -11,   9,-40,     -68,628,  33,   246,680,     -42,-56,-86],
    [.663,  -166,173,  -27, -15,-32,      69,546,  13,   245,621,     -43,-74,-91],
    [.707,   -80, 66,   -7, -29,-29,     113,469, -19,   228,503,     -54,-88,-91],
    [.748,   -49, 16,   -3, -30,-31,     110,342, -15,   204,357,     -67,-95,-98],
    [.79,    -45, -6,   -4, -32,-38,      86,213, -17,   164,197,     -79,-103,-109],
    [.833,   -33,-25,   -4, -19,-41,      69,113, -17,   124,97,      -93,-116,-124],
    [.903,   -19,-17,    5,  -9,-20,      28, 41,  -3,    53,30,     -113,-127,-133],
    [1,        0,  0,    0,   0,  0,       0,  0,   0,     0,0,      -133,-153,-157]
  ];
  let a=1;
  while(a<poses.length-1&&poses[a][0]<progress)a++;
  const p=poses[a-1],q=poses[a],m=poses[Math.max(0,a-2)],n=poses[Math.min(a+1,poses.length-1)];
  const t=norm(progress,p[0],q[0]);
  return p.map((x,i)=>{
    const dy=(q[0]-p[0])*t*(1-t)*((1-t)*(q[i]-m[i])/(q[0]-m[0])-t*(n[i]-x)/(n[0]-p[0]));
    return (lerp(x,q[i],smooth(t))+dy)*(i>10?PI/180:i===1||i===4||i===6||i===9?w/945:h/580);
  });
}

function streamFocus(i,flow,peel,seeds){
  if(flow)return [1.172,1.634,2.973][i];
  if(peel)return [.543,.955,2.274][i];
  if(seeds)return [.863,1.227,2.451][i];
  return [.341,.678,1.648][i];
}
function streamTo(key,time,start,end,paint,{origin=[80,890,924,545],goal=[931,777],n=61313,ink=null,flip=1,starRadius=0,launchInk=null,seeds=null,pigmentEdge=0,cornerWind=false}={}){
  if(time<=start){paint();return}
  if(time>=end)return;
  const [x,y,w,h]=origin,[ex,ey]=goal;
  const rolling=norm(time,start,end);
  const flow=cornerWind&&starRadius?rimWind(rolling+.057*smooth(norm(rolling,.276,.461))*(1-smooth(norm(rolling,.548,.903))),w,h):null;
  const at=flow?rolling:starRadius&&seeds?rolling+.095*Math.sin(PI*rolling)*smooth(norm(rolling,.146,.412))*(1-smooth(norm(rolling,.331,.683)))-.049*Math.sin(PI*rolling)*smooth(norm(rolling,.484,.736)):rolling;
  const source=fixed('arc-old-'+key,1080,1920,paint),id='ink-arc-'+key;
  // Build a chamfer distance map from the ink in this specific window.
  // Letter edges let go first. Both the mask and flying particles consult
  // the same field, so the moving edge is registered to the actual logo.
  const peel=typeof pigmentEdge==='number'&&pigmentEdge>0;
  const eid=id+'-edge';
  if(peel&&!cache.has(eid)){
    const raw=source.getContext('2d').getImageData(0,0,1080,1920).data;
    const d=new Uint8Array(540*960);
    for(let j=1;j<959;j++)for(let i=1;i<539;i++){
       const k=4*(2*j*1080+2*i);
       if(raw[k+3]>73&&raw[k+2]>87&&raw[k+2]>raw[k+1]+29)d[j*540+i]=75;
    }
    for(let k=541;k<d.length-541;k++)if(d[k]){
      d[k]=Math.min(d[k],d[k-1]+3,d[k-540]+3,d[k-541]+4,d[k-539]+4);
    }
    for(let k=d.length-542;k>540;k--)if(d[k]){
      d[k]=Math.min(d[k],d[k+1]+3,d[k+540]+3,d[k+541]+4,d[k+539]+4);
    }
    cache.set(eid,d);
  }
  const field=peel?cache.get(eid):null;
  const chip=(i,j)=>{
    if(!field)return 0;
    const rim=field[(j>>1)*540+(i>>1)];
    if(!rim)return .006;
    return pigmentEdge*(smooth(norm(rim,3,32))-.56);
  };
  const release=(u,v)=>{
    const ripple=.019*Math.sin(9.11*u+2.23*v)+.012*Math.sin(25.7*v-8.6*u);
    const edge=Math.max(0,Math.hypot(1-u,.663*v)-.016);
    if(flow)return .034+.257*Math.hypot(1-u,.522*v)+.521*ripple;
    if(!seeds)return .023+.312*edge+.51*ripple;
    let nearest=2;
    for(const [x,y,delay] of seeds){
      nearest=Math.min(nearest,delay+.312*Math.hypot(u-x,.644*(v-y)));
    }
    return .017+Math.min(.024+.274*edge,nearest)+.65*ripple;
  };
  if(!cache.has(id)){
    const m=source.getContext('2d').getImageData(0,0,1080,1920).data;
    const dots=[],picks=[],inks=[];
    for(let j=0;j<1920;j+=3)for(let i=0;i<1080;i+=3){
      const l=(j*1080+i)*4;
      if(m[l+3]<58)continue;
      const L=Math.max(m[l],m[l+1],m[l+2]);
      if(L<17)continue;
      const u=flip===1?(i-x)/w:1-(i-x)/w;
      const v=(j-y)/h;
      if(u<-.022||u>1.023||v<-.025||v>1.027)continue;
      const row=[i,j,u,v,Math.max(.008,release(u,v)+chip(i,j)),L,chip(i,j)];
      picks.push(row);
      if(L>68)inks.push(row);
    }
    if(!picks.length)throw Error('No illuminated pixels inside the specified source bounds.');
    for(let i=0;i<n;i++){
      const j=631+19*i;
      const set=inks.length&&rand(j)<.387?inks:picks;
      const [sx,sy,u,v,t0,lum,rim]=set[Math.floor(rand(j+1)*set.length)];
      const depth=rand(j+2),a=rand(j+3),b=rand(j+4),d=rand(j+5);
      const first=flow?Math.max(.001,t0+.051*(a-.5)+.012*Math.sin(14*u+22*v)):Math.max(.001,t0+(peel?.077:.084)*(a-.5)+(peel?.013:.022)*Math.sin(u*37+v*14));
      const at=.488*(1-u)+.451*(1-b)+.061*d;
      const seat=flow?.779+.164*rand(j+10): (starRadius&&seeds?.801:starRadius>0?.717:.706)+(starRadius&&seeds?.198:starRadius>0?.277:.294)*at;
      const row=rand(j+6);
      const col=(rand(j+7)<(flow?.181+.109*v:peel&&rim<0?.158:.377+.179*v)?0:4)+Math.min(3,Math.floor(3.999*rand(j+8)**1.24));
      dots.push([sx,sy,u,v,first,seat,a,b,d,depth,col,row]);
    }
    cache.set(id,dots);
  }
  if(at<(seeds?.551:.409)){
    // Release the underlying ink from the upper outside corner first.
    const mask=buffer(540,960,()=>{
      const map=c.createImageData(540,960);
      for(let j=0;j<960;j++){
        const v=(2*j-y)/h;
        if(v<-.1||v>1.1)continue;
        for(let i=0;i<540;i++){
          const u=flip===1?(2*i-x)/w:1-(2*i-x)/w;
          const k=release(u,v)+chip(i*2,j*2)+(peel?.063:.04)*(rand(1131*i+j*843)-.5)-at;
          map.data[4*(i+j*540)+3]=255*smooth(norm(k,-.029,.043));
        }
      }
      c.putImageData(map,0,0);
    },'arc-opacity');
    const eaten=buffer(1080,1920,()=>{
      c.drawImage(source,0,0);
      c.globalCompositeOperation='destination-in';c.drawImage(mask,0,0,1080,1920);
    },'arc-decay');
    c.drawImage(eaten,0,0);
  }
  // A flexible sheet, sampled along its top, middle and lower rims.
  // Every knot holds a pair of [x,y] endpoints, a dip between them and
  // the tangents followed by the near streaks. Coordinates are relative
  // to the width of the source and the depth of the recipient icon.
  const turns=[
    [0,    .02,.158,1,.163, .04,  .069,.64,.984,.639,.041, .135,1.082,.996,1.03,.08, .096,.024],
    [.173, .011,.193,1.009,.148,.001, .079,.647,1,.737,.183, .093,1.032,.961,.926,.238, .313,-.176],
    [.254,-.043,.176,1.019,.034,.082, .081,.719,.997,.634,.163, .111,1.176,1.019,1.13,.159, .48,-.263],
    [.328,-.028,.216,1.014,.008,.109, .066,.757,1.028,.623,.158, .058,1.347,1.033,1.185,.121, .677,-.587],
    [.402,-.018,.261,1.021,-.006,.147, .042,.904,1.044,.739,.104, .022,1.542,1.048,1.423,.176, .717,-.666],
    [.478, .048,.337,1.028,-.02,.236, .077,.959,1.063,.797,.056, .16,1.64,1.092,1.433,.061, .791,-.764],
    [.554, .109,.457,.988,-.034,.273, .181,1.013,1.074,.704,.087, .19,1.637,1.069,1.396,.279, .745,-.81],
    [.626, .228,.602,.937,-.037,.184, .313,.997,1.08,.521,.081, .307,1.656,1.039,1.087,.103, .695,-.976],
    [.696, .461,.644,.928,-.028,.027, .547,.898,1.072,.488,.026, .47,1.449,1.039,.886,.021, .276,-1.165],
    [.759, .633,.637,.925,-.044,-.067, .731,.829,1.116,.389,-.055, .617,1.164,1.05,.776,-.046,-.322,-1.23],
    [.81, .743,.498,.908,-.057,-.059, .853,.629,1.107,.319,-.076, .915,.943,1.04,.989,-.039,-.83,-1.32],
    [.871, .848,.304,.909,-.066,-.061, .945,.371,1.044,.286,-.071, .999,.668,1.052,.633,-.081,-1.185,-1.783],
    [.933, .886,.097,.888,-.046,-.017, .924,.103,1.006,.117,-.071, .968,.321,.987,.263,-.041,-1.879,-2.03],
    [1,    .912,0,.912,0,0, .912,0,.912,0,0, .912,0,.912,0,0,-2,-2]
  ];
  let ii=1;
  while(ii<turns.length-1&&turns[ii][0]<at)ii++;
  const A=turns[ii-1],B=turns[ii],L=turns[Math.max(0,ii-2)],H=turns[Math.min(turns.length-1,ii+1)];
  const frac=norm(at,A[0],B[0]),delta=B[0]-A[0];
  const keyPose=A.map((a,j)=>lerp(a,B[j],smooth(frac))+delta*frac*(1-frac)*((1-frac)*(B[j]-L[j])/(B[0]-L[0])-frac*(H[j]-a)/(H[0]-A[0])));
  const bands=launchInk?12:1,length=4+4*bands;
  const flecks=flow?[[],[],[]]:null;
  const streams=Array.from({length:length*3},()=>[]);
  const fan=smooth(norm(at,.059,.394)),roll=smooth(norm(at,.284,.791));
  // Let the outer rim lead the wake. The foreground grains settle last.
  const gale=seeds&&starRadius?smooth(norm(at,.31,.584))*(1-smooth(norm(at,.719,.91))):0;
  const tailwind=seeds&&starRadius?smooth(norm(at,.294,.685))*(1-smooth(norm(at,.819,.983))):0;
  const billow=seeds&&starRadius?smooth(norm(at,.295,.524))*(1-smooth(norm(at,.721,.854))):0;
  const thin=smooth(norm(at,starRadius?.468:.496,starRadius?.849:.95));
  for(const [sx,sy,u,v,first,seat,a,b,d,depth,col,row] of cache.get(id)){
    if(at<=first||at>seat)continue;
    if(flow){
      // Untie the texture gradually. Interpolate a continuous curved sheet
      // between its four free corners. The bottom edge follows a slower arc
      // through the lens while the thin top edge feeds the gold inset.
      const local=rolling-first;
      const roll=smooth(norm(rolling,.112,.372));
      const bind=smooth(norm(local,.003,.059+.037*a+.024*depth));
      const life=norm(rolling,first,seat);
      const near=depth>.927,far=depth<.399;
      const breeze=smooth(norm(rolling,.038,.235))*(1-smooth(norm(rolling,.66,.87)));
      const lift=smooth(norm(rolling,.441,.675));
      const gather=smooth(norm(rolling,.652,.891));
      const jolt=13.524*rolling+5.82*a+13.62*row+1.162*Math.sin(17*b+7.73*rolling);
      const spread=2*d-1;
      const v0=2*row-1;
      const lobe=.064*Math.cos(7.381*b+2.66*row+5.151*rolling)+.037*Math.sin(13.3*row+4.87*d+9.34*rolling);
      const lip=1-smooth(norm(rolling,.592,.794));
      const az=4.351*row+2.123*rolling+5*d;
      const nearEdge=1-smooth(norm(d,.041,.308));
      const seed=peel?.584+.41*roll:.8;
      const zeta=lerp(u,d,seed)+.074*Math.sin(jolt)*(1-.32*lift)+.084*Math.sin(az)*roll;
      const band=lerp(v,row,.634+.366*roll);
      // Small elliptical cross sections near the corners taper the plume.
      // Allow grains to pass slightly beyond the outline on purpose.
      const corner=(spread*spread)*(v0*v0);
      // Feed narrow eddies from the lower shoulder. Let their grains
      // separate on long arcs along the outer rim instead of stopping at
      // the straight leading edge of the source texture.
      const shear=Math.sin(17.3*band+22.65*rolling+4.93*b+1.17*Math.cos(42.6*band-17.5*rolling));
      const fray=Math.sin(5.161*jolt+13.1*zeta-2.39*b);
      const flight=nearEdge*(.83+.57*Math.sin(29*rolling))*(.18+.82*breeze);
      const q=.5+.074*smooth(norm(rolling,.374,.533))*(1-lift)+(zeta-.5)*(1-.359*corner*lip)+.129*lobe+flight*(.071*shear+.026*fray);
      const lane=.5+(band-.5)*(1-.168*corner*lip)+.025*Math.sin(jolt+3.42);
      const p=flow,curve=4*q*(1-q);
      const caught=smooth(norm(rolling,.159,.321))*(1-smooth(norm(rolling,.437,.619)));
      const tail=smooth(norm(rolling,.379,.618))*(1-smooth(norm(rolling,.832,.925)));
      const pocket=1-smooth(norm(q,.148,.626));
      const X=lerp(lerp(p[1],p[4],q),lerp(p[6],p[9],q),lane)
         -26*caught*pocket+26*breeze*lane*Math.sin(23.17*rolling+3.718*lane)+tail*(54-37*lane)-28*tail*pocket;
      const Y=lerp(lerp(p[2],p[5],q)+p[3]*curve,lerp(p[7],p[10],q)+p[8]*curve,lane)
          +caught*(57*Math.sin(3.27*q+.14)*(1-lane)-19*pocket-43*lane-46)
          -.079*tail*p[7]*lane+.047*tail*p[2]*pocket;
      const phase=4.118+13*lane+9.256*rolling+5.792*q;
      const lipRoll=19.438*rolling+5.31*lane+.813*Math.sin(phase);
      const wake=(.469+.837*nearEdge)*(1-.503*lift);
      const kick=near?13+61*a:far?4+14*a:11+27*a;
      const size=kick*(.351+.472*roll+.251*lift)*(1-.871*gather);
      const bow=1.08*(1-lift);
      const warpX=41*lobe+Math.sin(lipRoll)*35*wake+17*Math.cos(28*lane+4.718*rolling)*nearEdge+43*shear*flight;
      const warpY=9*Math.cos(phase+3.77*rolling)+19*Math.sin(16*q+6.52*rolling)*bow+41*Math.sin(lipRoll)*nearEdge+24*fray*flight;
      const px=lerp(sx,ex+flip*(X+breeze*warpX+size*Math.sin(jolt)),bind);
      const py=lerp(sy,ey+Y+breeze*warpY+size*Math.cos(jolt+2.19*row),bind);
      const angle=TAU*Math.floor(a*5)/5-PI/2;
      const inner=angle+(row<.5?-1:1)*PI/5;
      const rim=depth>.781&&depth<.897;
      const edge=rim?.954+.046*d:Math.sqrt(b);
      const endX=ex+starRadius*edge*lerp(Math.cos(angle),.475*Math.cos(inner),d);
      const endY=ey+starRadius*edge*lerp(Math.sin(angle),.475*Math.sin(inner),d);
      const take= (rim?-.069:.014)+.079*(a-.5)+.019*(row-.5);
      const lock=smooth(norm(rolling,.596+take+.026*lane,seat-.032*lane));
      const ax=lerp(px,endX,lock),ay=lerp(py,endY,lock);
      const distance=Math.hypot(ax-ex,ay-ey);
      // The leading edge picks up gold before it turns into the star.
      const tint=(1-smooth(norm(distance,49+12*a,95+41*b)))*smooth(norm(rolling,.483+take*.4,.617+take*.3));
      // Short wisps at the far plane stay sharp. The leading ribbons are
      // wider, streaked along their local tangents with a defocused edge.
      const pos=sat(q-.14*(lane-.42));
      const heading=pos<.5?lerp(p[11],p[12],pos*2):lerp(p[12],p[13],2*pos-1);
      const gust=(.359-.137*roll-.146*lift)*Math.cos(11.67*rolling+7.51*q+4.161*lane);
      const randPhase=(.563-.278*roll+.132*breeze-.19*lift)*Math.sin(jolt+2.76*a+4.63*rolling);
      const liftAngle=(.206+.121*lane+.089*pocket)*(1-smooth(norm(rolling,.411,.578)))-.112*tail-.069*smooth(norm(rolling,.661,.777))+.199*smooth(norm(rolling,.714,.812));
      const dir=heading+liftAngle+gust+.206*Math.sin(phase)+randPhase+.105*Math.sin(31*b+9*rolling)+.211*shear*nearEdge;
      const lifeSpan=norm(life,0,.158);
      const streak=(far?1+5.84*b:near?6+29*b**2.34:1.84+17.41*b**1.751);
      const dist=streak*(.468+.569*lifeSpan+.871*breeze+.398*lift)*(1-.91*lock)*(.46+.566*bind);
      const dx=flip*dist*Math.cos(dir),dy=dist*Math.sin(dir);
      const bend=(.231*Math.sin(phase)+.136*Math.sin(jolt))*(near?1:.726)*(1-.834*gather);
      const fire=smooth(norm(tint+.272*(a+b-1),.321,.847));
      const metal=!rim&&d>.74&&a>.63;
      const pigment=col<4?col:metal&&tint<.18?(b>.67?3:2):col+4*Math.floor((bands-.001)*fire);
      const index=rim&&lock>.902&&b>.619?length-1:pigment;
      // Independent highlight selection avoids lighting a single stripe
      // when nearby grains share a trajectory.
      const sheen=(a*13.8635+d*29.5257+row*7.131)%1;
      if(!near&&sheen<.037&&lock<.87){
        const j=sheen<.00089?2:sheen<.024?0:1;
        flecks[j].push(ax,ay,ax+dx*(j===2?.39:.92),ay+dy*(j===2?.39:.92));
      }
      streams[(near?2:far?0:1)*length+index].push(ax,ay,ax+.52*dx+dy*bend,ay+.52*dy-dx*bend,ax+dx,ay+dy);
      continue;
    }
    if(peel&&d<.971*smooth(norm(at,.512,.878))&&(depth<.966&&!(depth>.592&&depth<.709)))continue;
    const f=norm(at,first,seat),high=depth>.942,far=depth<.473;
    const spin=1.875*Math.sin(3.738*b+3.164*v)+PI*2*a;
    const phi=spin+12.291*at;
    // Let the launch contours remain recognizable until the wind has
    // displaced each grain. The near rim still overtakes the rest.
    const grip=peel?.671*(1-smooth(norm(at,.057,.332))):0;
    const sweep=smooth(norm(f,.008+.022*grip,.213-.103*depth+.125*grip));
    // A few early arrivals burn the outline of the destination into
    // the wake. Close grains keep moving over the slower, brighter rim.
    const trace=starRadius>0&&depth>(peel?.592:.661)&&depth<(peel?.715:.732);
    const connect=trace?smooth(norm(f,(peel?.441:.504)+.152*row,(peel?.721:.758)+.082*d)):smooth(norm(f,starRadius?.764+.041*depth:.829+.076*depth,starRadius?.968:.992));
    const closer=smooth(norm(f,starRadius?.678:.573,starRadius?.959:.941));
    const knot=lerp(u,d,.391+.571*fan);
    const nudge=.084*Math.cos(phi+.33*Math.sin(23*row))+.039*Math.sin(19.786*at+17.2*row);
    const q=sat(knot*(.91+.09*fan)+.09*d*(1-fan)+nudge*.69);
    const center=4*q*(1-q);
    const path=sat(lerp(v,row,.459+.476*fan)+.065*Math.sin(phi+1.2));
    const lane=starRadius?path-(.168*path*(1-path)+.106*path*path)*fan*roll*(1-.542*thin):path;
    const j=lane<.5?1:6,s=lane*2-(lane<.5?0:1);
    const U=lerp(lerp(keyPose[j],keyPose[j+2],q),lerp(keyPose[j+5],keyPose[j+7],q),s);
    const V=lerp(lerp(keyPose[j+1],keyPose[j+3],q)+center*keyPose[j+4],
                 lerp(keyPose[j+6],keyPose[j+8],q)+center*keyPose[j+9],s);
    const drift=1-(starRadius?.769:.644)*thin;
    if(!trace&&b<.308*smooth(norm(at,.392,.752))&&depth<.923)continue;
    const float=peel?(.357+.643*Math.sin(PI*q))*(.91+.148*Math.sin(10.18*lane-5.4*at+2.3*q)):
        1;
    const spread=(high?31+25*a:8+16*depth)*drift*float;
    const duck=seeds&&starRadius?.076*(1-smooth(norm(at,.274,.391)))+.139*smooth(norm(at,.582,.766))*(1-smooth(norm(at,.8,.974))):0;
    const Y=ey+h*(V-.163*billow*(1-lane)+.051*tailwind+.087*billow*Math.sin(4.62*q+2.4*lane)+duck)+spread*Math.sin(phi+.63)+8*drift*Math.cos(3.172*phi);
    // A moving lip prevents the sheet from ending on one straight edge.
    const lag=(1-smooth(norm(q,.138,.569)))*fan*(1-.558*thin);
    const lagX=lag*(.073*Math.cos(8.114*lane+at*15.827)+.046*Math.sin(26.92*lane-8.16*at)+.093*(a-.57)-.029);
    const X=ex+flip*(w*(U-.912+lagX+(peel?.327:.283)*gale*(1-U)+.081*tailwind+.037*billow*q)+spread*Math.cos(phi)+13.46*drift*Math.sin(3.167*phi));
    const angle=TAU*(Math.floor(a*5)/5)-PI/2;
    const root=angle+(row<.5?-1:1)*PI/5;
    const along=trace?.966+.041*Math.sin(phi+row):Math.sqrt(b),radius=starRadius||24;
    const endX=ex+radius*along*lerp(Math.cos(angle),.49*Math.cos(root),d);
    const endY=ey+radius*along*lerp(Math.sin(angle),.49*Math.sin(root),d);
    const curl=smooth(norm(at,.37,.722))*(1-smooth(norm(at,.812,.976)));
    const theta=7.16*lane+3*at+1.746*q;
    const coil=starRadius>0?curl*4*q*(1-q)*(.799-.608*connect):0;
    const pull=starRadius?smooth(norm(at,seeds?.628:.714,seeds?.932:.967))*(.817+.149*lane):0;
    // Pick an arrival time per grain, independent of its material band.
    // Wind the far trailing edge towards the same landmark as the near ink.
    const scatter=peel?.075*(row-.5)+.136*(d-.559)+.131*(a-.493)-.103*lane:0;
    const hook=peel?smooth(norm(at,.532+scatter,.9+scatter*.535))*(.776+.221*lane):pull;
    const join=1-(1-connect)*(1-hook);
    if(peel&&join>.573&&!trace&&depth<.943&&a<.979*smooth(norm(join,.573,.876)))continue;
    const driftLeft=peel?smooth(norm(at,.371,.667))*(1-smooth(norm(at,.804,.948)))*(156*lane+56*q-51+57*Math.cos(13*lane+1.927*q+6*at)):0;
    const ax=lerp(lerp(sx,X-flip*driftLeft+coil*(91*Math.cos(theta)+17*Math.sin(8*lane)),sweep),endX,join);
    const ay=lerp(lerp(sy,Y+coil*(89*Math.sin(theta)-12*Math.cos(9*q)),sweep),endY,join);
    const dir=lerp(keyPose[16],keyPose[17],smooth(q))+.054*Math.sin(17.732*at+12.335*q+7.813*lane)
      +.418*(1-roll)*Math.sin((lane-.5)*3.946)+.107*Math.cos(phi*3.72)+.174*Math.sin(4.52*phi+3*lane);
    const rush=starRadius?.235*roll+.219*Math.cos(3.61*at+4*lane+3*q)+.117*Math.sin(phi+21*lane):0;
    const ds=(1-.73*grip)*(far?.551+7.6*depth:high?7+23*d*d:2.51+14.592*b)*(.863+.381*sweep+rush)*(1-.451*connect)*(1-.278*thin);
    const dist=(peel?.852+.344*fan+.058*roll-.159*thin:1)*(trace?ds*(1-(peel?.926:.882)*connect):ds)*(seeds?1.017+.348*roll*(1-.69*connect):1);
    const dx=flip*dist*Math.cos(dir),dy=dist*Math.sin(dir);
    const curveBy=(.182*roll+.168*Math.sin(phi))*(high?1:.43);
    // Color travels with each grain. The lip warms first while the
    // trailing edge still carries the original hue.
    const arrival=seeds&&starRadius?(1-smooth(norm(Math.hypot(ax-ex,ay-ey),starRadius*(peel?.798+.348*b:1.7),starRadius*(peel?1.629+1.897*d:5.68))))*smooth(norm(at,peel?.438+scatter*.57:.602,peel?.721+scatter*.62:.78)):1;
    const warm=launchInk?(starRadius?arrival*sat(.49*f+.16*q+.513*closer+(peel?.394:.279)*(b-.5)-.196*lane+.389*join):
                      sat(.637*f+.259*q+.284*closer+.194*(b-.5)-.179*lane)):0;
    // Grains change pigment independently near a star arm. Keep the
    // purple wake continuous instead of cutting it into two clouds.
    const speck=peel?rand((85821*depth+161801*d+76221*b+4211*a)|0):0;
    const heat=peel?smooth(norm(warm+.39*(speck-.5)+.083*(trace?1:0)+.307*join*thin,
           .621+.046*depth,.895+.029*depth)):0;
    const group=trace&&connect>.902&&arrival>.647?(length-2)+(b>.673?1:0):launchInk&&col>=4?col+4*Math.floor((bands-.001)*(peel?heat:smooth(norm(warm,.51+.116*depth-.079*b,.895+.068*depth)))):col;
    streams[(high?2:far?0:1)*length+group].push(ax,ay,ax+.53*dx+dy*curveBy,ay+.53*dy-dx*curveBy,ax+dx,ay+dy);
  }
  const colors=ink||['#333137','#68656a','#a9a5ad','#e8e7e7','#5f2a15','#a75b16','#f7a82e','#ffca46'];
  const density=flow?smooth(norm(at,.023,.107))*(1-.254*smooth(norm(at,.554,.709)))*(1-smooth(norm(at,.688,.914))):smooth(norm(at,0,.059))*(1-smooth(norm(at,seeds&&starRadius?peel?.651:.786:starRadius>0?.617:.562,starRadius>0?.978:.986)));
  const pigment=colors.slice();
  if(launchInk){
    const rgb=(hex,j)=>parseInt(hex.slice(1+2*j,3+2*j),16);
    for(let z=0;z<bands;z++)for(let i=4;i<8;i++){
      pigment[i+4*z]='rgb('+[0,1,2].map(j=>Math.round(lerp(rgb(launchInk[i-4],j),rgb(colors[i],j),z/(bands-1)))).join(',')+')';
    }
  }
  for(let i=0;i<3;i++){
    const layer=buffer(1080,1920,()=>{
      c.lineCap='round';c.lineWidth=(flow?[1.182,2.631,5.118]:seeds?[1.21,1.99,3.27]:starRadius?[1.03,1.786,3.374]:[1.04,1.611,4.879])[i];
      for(let k=0;k<length;k++){
        const m=flow&&i===2?(k+3)%length:k;
        if(flow)c.lineWidth=[1.182,2.631,5.118][i]*[1.12,.87,.983,1.079][m%4];
        const row=streams[m+i*length];
        c.strokeStyle=pigment[m];c.beginPath();
        for(let j=0;j<row.length;j+=6){c.moveTo(row[j],row[j+1]);c.quadraticCurveTo(row[j+2],row[j+3],row[j+4],row[j+5])}
        c.stroke();
      }
      if(starRadius&&seeds){
        const dusk=flow?.059+.301*smooth(norm(at,.489,.764)):.028+.096*smooth(norm(at,.292,.522))+.114*smooth(norm(at,.597,.818));
        c.globalCompositeOperation='source-atop';
        box(0,0,1080,1920,0,'rgba(18,16,19,'+dusk+')');
      }
    },'arc-layer-'+i);
    put(layer,540,960,1,0,density*(peel?1-.105*fan+.036*thin:1)*(seeds?(1-.133*smooth(norm(at,.761,.955)))*(flow?[.942,.924,.512]:[.982,.939,.812])[i]:[.861,.752,.497][i]),streamFocus(i,flow,peel,seeds));
  }
  if(flow){
    const flash=buffer(1080,1920,()=>{
       c.lineCap='round';
       for(let n=0;n<3;n++){
         const p=flecks[n];
         c.strokeStyle=['#14131a','#9b9a9a','#fffdfa'][n];
         c.lineWidth=[2.769,2.693,3.327][n];
         c.globalAlpha=[.291,.489,.826][n];
         c.beginPath();
         for(let i=0;i<p.length;i+=4){c.moveTo(p[i],p[i+1]);c.lineTo(p[i+2],p[i+3])}
         c.stroke();
       }
    },'arc-highlights');
    put(flash,540,960,1,0,density*(1-.692*thin),.682);
  }
}


// A printed disc with an actual rolled edge and a second enamel face.
// diameter is 2 in this space. Pose returns a world point, including
// the placement, local rotation and radius of the badge.
function enamel(faces,art,pose,back=art,{depth=.187,tint=[.74,.78,.84],sweep=-1}={}){
  const h=depth*.5,round=Math.min(h*.94,.052);
  const normal=(a,b,d)=>rsub(pose(a,b,d),pose(0,0,0));
  const shade=(a,phi,arc)=>{
    const [u,v,w]=normal(Math.cos(a)*Math.cos(phi),Math.sin(a)*Math.cos(phi),Math.sin(phi));
    const k=1/Math.hypot(u,v,w),x=u*k,y=v*k,z=w*k;
    const diffuse=.464+.357*Math.max(0,-x*.5-y*.727+z*.449);
    const shine=1.165*Math.max(0,.172*x-.614*y+.771*z)**22;
    const fill=.617*Math.max(0,.747*x+.652*y+.137*z)**31;
    const chrome=.385*Math.sin((a+.021*Math.cos(phi))*10.5+z*1.74);
    const glint=shine+fill+.271+.124*arc;
    return tint.map(c=>Math.min(1,c*(diffuse+chrome)+glint));
  };
  faces.push(surfaceMesh(92,15,(s,f)=>{
    const a=s*TAU,side=f<.5?-1:1;
    const phi=Math.sign(f-.5)*Math.max(0,(Math.abs(f-.5)-.099)/.401)*PI*.5;
    const radius=1-round*(1-Math.cos(phi));
    const z=(h-round)*side+round*Math.sin(phi);
    return [pose(radius*Math.cos(a),radius*Math.sin(a),z),shade(a,phi,Math.cos(phi))];
  }));
  const size=2-1.53*round;
  faces.push([art,plane3(size,size,(u,v)=>pose(u,v,h)),1,sweep,.84]);
  faces.push([back,plane3(size,size,(u,v)=>pose(-u,v,-h)),.821,1-sweep,.64]);
}


// Relief from a supplied transparent symbol. Trace the alpha contour once.
// A hole is its own closed path and keeps its inward-facing sidewall.
const reliefContours=new WeakMap();
function traceBadge(img){
  if(reliefContours.has(img))return reliefContours.get(img);
  const N=154,W=N+2,threshold=127.47;
  const tmp=buffer(W,W,()=>c.drawImage(img,1,1,N,N));
  const rgba=tmp.getContext('2d').getImageData(0,0,W,W).data;
  const points=new Map(),links=new Map();
  const at=(x,y)=>rgba[4*(x+y*W)+3];
  const pair=(p,q)=>{
    const a=links.get(p)||[],b=links.get(q)||[];
    a.push(q);b.push(p);links.set(p,a);links.set(q,b);
  };
  for(let y=0;y<=N;y++)for(let x=0;x<=N;x++){
    const a=at(x,y),b=at(x+1,y),d=at(x,y+1),e=at(x+1,y+1);
    if(Math.min(a,b,d,e)>threshold||Math.max(a,b,d,e)<threshold)continue;
    const here=[];
    function edge(xx,yy,v,one,two){
      if((one>threshold)===(two>threshold))return;
      const ratio=(threshold-one)/(two-one),key=2*(xx+yy*W)+v;
      points.set(key,[xx+(1-v)*ratio,yy+v*ratio]);
      here.push(key);
    }
    edge(x,y,0,a,b);edge(x+1,y,1,b,e);
    edge(x,y+1,0,d,e);edge(x,y,1,a,d);
    if(here.length===4&&((a>threshold)!==((a+b+d+e)*.25>threshold)))here.push(here.shift());
    for(let j=0;j<here.length;j+=2)pair(here[j],here[j+1]);
  }
  const loops=[],seen=new Set();
  function alphaAt(x,y){
    x=Math.min(N+.999,Math.max(0,x));y=Math.min(N+.999,Math.max(0,y));
    const i=Math.floor(x),j=Math.floor(y);
    return lerp(lerp(at(i,j),at(i+1,j),x-i),lerp(at(i,j+1),at(i+1,j+1),x-i),y-j);
  }
  for(const id of points.keys()){
    if(seen.has(id))continue;
    const ring=[];
    let j=id,prev=-1;
    do{
      if(!points.has(j)||seen.has(j)||links.get(j).length!==2)throw Error('Open icon contour at '+j);
      seen.add(j);ring.push(points.get(j));
      const [a,b]=links.get(j);
      [prev,j]=[j,a===prev?b:a];
    }while(j!==id);
    if(ring.length<9)continue;
    const get=i=>ring[(i+ring.length)%ring.length];
    const uv=[];
    for(let k=0;k<ring.length;k+=2){
      const [x,y]=ring[k],a=get(k-2),b=get(k+2);
      let nx=b[1]-a[1],ny=a[0]-b[0];
      const l=Math.max(.0001,Math.hypot(nx,ny));nx/=l;ny/=l;
      if(alphaAt(x+nx,y+ny)>alphaAt(x-nx,y-ny)){nx=-nx;ny=-ny}
      const i=4*(Math.max(1,Math.min(N,Math.round(x-nx*2)))+W*Math.max(1,Math.min(N,Math.round(y-ny*2))));
      uv.push([(x-.5)/N-.5,(y-.5)/N-.5,nx,ny,[rgba[i]/255,rgba[i+1]/255,rgba[i+2]/255]]);
    }
    loops.push(uv);
  }
  if(!loops.length)throw Error('No visible relief in this image');
  reliefContours.set(img,loops);
  return loops;
}
// The supplied pose maps a unit square into the same camera as the laptop
// or sheet that launched it. It must preserve angles for correct lighting.
function raisedBadge(faces,img,pose,{depth=.121,bevel=.018,light=-.551,gloss=1,tint=null}={}){
  const loops=traceBadge(img),h=.5*depth,b=Math.min(h*.872,bevel);
  const center=pose(0,0,0),up=rsub(pose(0,0,1),center);
  const length=Math.max(.001,Math.hypot(...up));
  const a=up[2]/length;
  for(const ring of loops)faces.push(surfaceMesh(ring.length,9,(s,f)=>{
    const [x,y,nx,ny,rgb]=ring[Math.round(s*ring.length)%ring.length];
    const sign=f<.5?-1:1;
    const phi=sign*Math.max(0,(Math.abs(f-.5)-.059)/.441)*PI*.5;
    const radius=b*Math.cos(phi)-.002;
    const edge=sign*(h-b)+b*Math.sin(phi);
    const p=pose(x+radius*nx,y+radius*ny,edge);
    const normal=rscale(rsub(pose(nx*Math.cos(phi),ny*Math.cos(phi),Math.sin(phi)),center),1/length);
    const [u,v,w]=normal;
    const key=Math.max(0,-.582*u-.576*v+.574*w);
    const fill=Math.max(0,.786*u+.387*v+.472*w);
    const rim=Math.pow(Math.max(0,.79*u-.613*v+.036*w),6);
    const spark=gloss*(.718*key**14+.449*fill**23+.165*rim);
    const lobe=(1-Math.abs(w))**2;
    const tone=tint||rgb;
    return [p,tone.map((v,k)=>Math.min(1,v*(.466+.31*key+.185*fill+.08*w)+
        [.103,.081,.13][k]*lobe+spark*(k===2?1:.96)))];
  }));
  const front=a>=0?1:-1;
  const plate=plane3(1,1,(u,v)=>pose(u,v,front*h));
  faces.push([img,plate,.798+.197*Math.abs(a),light,gloss*(.527+.469*(1-Math.abs(a)))]);
}
