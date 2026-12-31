// One physical treatment per Prism edition. The source camera, recorded demo
// textures, font metrics and time functions are outside the material system.
const PRISM_FINISH=(()=>{
  const catalog={
    frost:{
      light:true,base:'#e3effa',ink:'#102c48',dim:'#3d5873',quiet:'#425e7b',
      pick:'#006ee1',faint:'rgba(9,114,235,.11)',edge:'#c8e6ff',
      body:'#12273e',bar:'#203e5e',trim:'#678bae',shadow:'#0b3b64',
      keys:['#081d46','#003c96','#0068eb','#409bfd','#bcf0ff'],
      battery:['#061c35','#0b335d','#29659d','#7cc2fa'],
      ambient:['#6db3eb88','#ffffffbb','#ebf7ff00']
    },
    arcade:{
      light:false,base:'#110b28',ink:'#fffaff',dim:'#cbb9e6',quiet:'#dfcbff',
      pick:'#44efed',faint:'rgba(20,245,234,.121)',edge:'#ffe4ff',
      body:'#201438',bar:'#331f53',trim:'#9769cb',shadow:'#060212',
      keys:['#440861','#77259e','#d729ba','#ff74df','#fff1f7'],
      battery:['#00385a','#066487','#069db6','#64f9fc'],
      ambient:['#b53bee84','#5216a654','#170b4200']
    },
    dusk:{
      light:false,base:'#221316',ink:'#fff6e4',dim:'#d7b69b',quiet:'#eacbb2',
      pick:'#ffba66',faint:'rgba(255,177,62,.153)',edge:'#ffeac7',
      body:'#2b1c1d',bar:'#47302e',trim:'#b87953',shadow:'#180812',
      keys:['#681809','#9e3708','#eb6313','#ffa44b','#ffedbd'],
      battery:['#361313','#9c392b','#c05b3c','#f0a46c'],
      ambient:['#fc904973','#ab3f212b','#431c1600']
    },
    paper:{
      light:true,base:'#f6efdb',ink:'#26241d',dim:'#594f3d',quiet:'#4c483f',
      pick:'#aa3729',faint:'rgba(191,53,36,.089)',edge:'#f8f4e8',
      body:'#232321',bar:'#343530',trim:'#b4a890',shadow:'#58380f',
      keys:['#631c13','#8f2f19','#c74124','#e35a36','#f3996f'],
      battery:['#1e272b','#2a404c','#436678','#82a3ae'],
      ambient:['#d3a56543','#f6f0de76','#e1ccb400']
    }
  };
  const id=__PRISM_EDITION__,p=catalog[id];
  if(!p)throw Error('Unknown Prism edition');
  const arcade=id==='arcade', dusk=id==='dusk',frost=id==='frost', paper=id==='paper';
  const primary=p.keys;
  const table={};
  function aliases(keys,list){for(const [i,row] of list.entries())for(const v of row.split(' '))table['#'+v]=keys[i]}
  aliases(primary,[
   '76120f 6c080e 700403 8d201e 6c1b17 7d1104 550e09 7a1410',
   'c40b05 ad170d d32a23 910902 950a07 ae1312 970f08 c1271a',
   'ed261e e51008 e72e26 ff432e f02a21 ff4136 ff371d dc2926 fe3b2e dc231c ff4733 e84631 f64738',
   'ff7065 ff5b43 ee5449 ff6551 ff6450 ff7560 f8624b ff7668 ff6e4c',
   'ff8d87 ff968d ff9a80 ff9a88 ffc8a6'
  ]);
  aliases(p.battery,[
    '0b477a 103050 044d91',
    '1768ab 1974c9 2b76b5',
    '40b2f8 2797e9 338dca 398fff 4d8bf8',
    '6bc5ff 78c9ff 55afe1 92ccff 92cffa'
  ]);
  for(const v of ['1e1f24','19191d','1f2225','18191e','1e1e22','17181b','191a1d','101013','151618','18191b','15161a','17171a'])table['#'+v]=p.body;
  for(const v of ['303038','303037','282a30','38383e','2e3034','1b1a1f','292a30'])table['#'+v]=p.bar;
  for(const v of ['595b64','474850','46464b','474950'])table['#'+v]=p.trim;
  if(paper){
    for(const v of ['f6f6fa','efefef','f5f5f6','f9f9fa','fafafa','f2f2f1','f0f0ef','f7f7f9','fcfcfc'])table['#'+v]='#fffaf0';
  }
  // Jacket, foil, glow and hinge. Preserve the true product marks on the plates.
  const metal=paper?['#241a17','#32201e','#422b23','#70463b','#a16751','#d48b52','#ffe6ba']:
    arcade?['#110823','#210d3b','#3b1256','#6e2482','#aa65ea','#f04ddd','#6cffff']:
    dusk?['#150e14','#280e19','#4b2427','#733721','#c36834','#ff9042','#ffe6ac']:
         ['#0a182f','#0a284e','#1b3e69','#3062a6','#86bdfe','#4bbcff','#ccfbff'];
  aliases(metal,[
    '070707 040407 101119 0b0c12 00020a 020713 080809 050708 030509',
    '04070c 19191c 1d232d 141417 151516 15161a 19191b 122541 171719 13223d 242426',
    '292a2d 27282a 28292d 34363c 414144 27272b 202023 151e31 10151f',
    '37373b 343539 434449 4b4b50 505055 58585b 38383b 2a2b31 2e2e35',
    '9096a3 9099ac 76767c 7a7a83 4987c9 438bea 3e73b6 104ed6 135cf2 0a53f9 1154ea 184aa0 255b97',
    '4e8cfa 4087ef 0566fc 4485ff 146bf7 1561e7 185ce7 5ca8ff 568fff 5ca3ff 4785cb 56aaff',
    '86cfff aec9fc bbdcff 9cbee6 89aadd d7d7db'
  ]);
  const contact=p.light?[p.shadow+'2f',p.shadow+'13',p.shadow+'00']:[p.ambient[0].slice(0,7)+'32',p.ambient[1].slice(0,7)+'11',p.ambient[2]];
  const strip={paper:['#3a3029','#5e4b3c','#f6efd9'],frost:['#153964','#3d587d','#eff8ff'],
    arcade:['#edccff','#caa2f5','#200935'],dusk:['#efad7a','#ffcd86','#391711']}[id];
  if(p.light){
    table['#000d']=p.shadow+'71';table['#000e']=p.shadow+'79';table['#000c']=p.shadow+'63';
    table['#0007']=p.shadow+'38';table['#0009']=p.shadow+'47';
  }
  // Outline only the cover in the jacket's local coordinates. It turns,
  // drops and folds in the same projection as the underlying artwork.
  function binding(ctx){
    ctx.save()
    if(paper){
      ctx.lineWidth=2;ctx.strokeStyle='#f1c488ac';ctx.strokeRect(21,22,726,1090);
      ctx.lineWidth=1;ctx.strokeRect(28,29,712,1076);
      for(let y=41;y<1104;y+=11)for(let x=43;x<723;x+=11){
        const u=(x/768-.5)*2,v=(y/1134-.5)*2;
        const r=.2+1.37*(u*u+v*v);
        ctx.fillStyle='#ffe5af26';ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill()
      }
    }else if(arcade){
      ctx.lineWidth=3;ctx.strokeStyle='#44efed';ctx.strokeRect(26,24,716,1086);
      for(const [x,y] of [[26,24],[742,24],[26,1110],[742,1110]]){
        const dx=x<300?1:-1,dy=y<500?1:-1;
        line(ctx,x,y,x+65*dx,y,'#ff63ee',7);
        line(ctx,x,y,x,y+65*dy,'#ff63ee',7);
      }
    }else if(frost){
      const g=ctx.createLinearGradient(0,0,854,325);
      for(const [x,c]of [[0,'#60aefd22'],[.41,'#83cbff04'],[.416,'#dcf3ff28'],[.53,'#e0faff05'],[.535,'#c5ebff23'],[1,'#03133829']])g.addColorStop(x,c)
      ctx.fillStyle=g;ctx.fillRect(0,0,768,1134);
      ctx.strokeStyle='#a8dbffa6';ctx.lineWidth=4;ctx.strokeRect(8,8,752,1118)
    }else{
      for(let j=0;j<8;j++){
        const y=1085-14*j,dy=275+j*6;
        line(ctx,538+j*16,y,745,y-dy,'#ffba633b',7-j*.41)
      }
      ctx.strokeStyle='#ffb366b4';ctx.lineWidth=3;ctx.strokeRect(17,17,734,1100)
    }
    ctx.restore()
  }
  function color(v){
    if(typeof v!=='string'||v.charCodeAt(0)!==35)return v;
    if(v.length===9){
      const k=table[v.slice(0,7)];
      return k?k+v.slice(7):v;
    }
    return table[v]||v;
  }
  // White type is correct inside genuine dark windows. Only the free
  // labels drawn into the scene or its exposure buffer need inverting.
  function lettering(ctx,source,size){
    if(!p.light||size<34||ctx.canvas.width!==1080||![978,1920].includes(ctx.canvas.height))return color(source);
    if(source==='#fff'||source==='#fffefe'||source==='#fafafa'||source==='#ffffff'||source==='#f1f4f7'||source==='#fdfdfd'||source==='#f5f5fa'||source==='#f6f6fa')return p.ink;
    if(typeof source==='string'&&/^#[a-f9][a-f0-9]{5}$/i.test(source)){
      const n=parseInt(source.slice(1),16);
      const v=[n>>16,n>>8&255,n&255];
      if(Math.min(...v)>=133&&Math.max(...v)-Math.min(...v)<49)return p.dim;
    }
    return color(source)
  }
  function field(ctx,w,h,colors,down=true){
    const g=ctx.createLinearGradient(0,0,down?0:w,h);
    colors.forEach(([a,b])=>g.addColorStop(a,b));
    ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
  }
  function line(k,x1,y1,x2,y2,v,w=1){
    k.strokeStyle=v;k.lineWidth=w;k.beginPath();k.moveTo(x1,y1);k.lineTo(x2,y2);k.stroke()
  }
  function spot(k,x,y,r,color){
    const g=k.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,color);g.addColorStop(1,color.slice(0,7)+'00');
    k.fillStyle=g;k.fillRect(x-r,y-r,2*r,2*r)
  }
  const plates=new Map();
  function backdrop(h){
    if(plates.has(h))return plates.get(h);
    const el=document.createElement('canvas');el.width=1080;el.height=h;
    const k=el.getContext('2d');const w=1080;
    let seed=90526;
    const rng=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296);
    if(frost){
      field(k,w,h,[[0,'#d6ecff'],[.25,'#f0f9ff'],[.63,'#c7e0fc'],[1,'#eaf7ff']],false);
      spot(k,930,.39*h,1047,'#86bcff99');
      spot(k,32,h*.76,724,'#ffffffd9');
      k.save();k.translate(524,.6*h);k.rotate(-.68);
      // Long, cold reflections caught between slats of frosted glass.
      for(let x=-1460;x<1420;x+=158){
        const a=k.createLinearGradient(x,0,x+158,0);
        for(let [v,t]of [[0,'#5393c909'],[.63,'#ecffff04'],[.96,'#ffffff3d'],[1,'#ffffff58']])a.addColorStop(v,t);
        k.fillStyle=a;k.fillRect(x,-1800,158,3600);
        line(k,x+1,-1800,x+1,1800,'#5683b728',1.5)
      }
      k.restore();
      for(let i=0;i<41;i++){
        const x=rng()*w,y=rng()*h;
        if(x>170&&x<910)continue;
        const s=3+rng()*9;
        line(k,x-s,y,x+s,y,'#ffffffb9',1.8);line(k,x,y-s,x,y+s,'#ffffffbf',1.8);
      }
    }
    if(arcade){
      field(k,w,h,[[0,'#0e0a20'],[.45,'#20113c'],[.68,'#361343'],[1,'#0b0921']]);
      spot(k,954,h*.55,697,'#6b38da70');spot(k,17,.47*h,618,'#154fa359');
      const horizon=h*.697;
      for(let z=0;z<16;z++){
        const v=(z+1)/16,y=horizon+(h-horizon)*v*v;
        line(k,0,y,1080,y,'#ac64fa41',1+v*.97);
      }
      for(let x=-13;x<=13;x++)line(k,540+x*17,horizon,540+x*288,h,'#8769ff43',2);
      line(k,0,horizon,1080,horizon,'#f06bff36',2);
      for(let i=0;i<308;i++){
        const x=rng()*w,y=rng()*horizon;
        const f=rng();
        k.fillStyle=f>.93?'#72fbffc4':f>.7?'#ffffff66':'#bf8bff46';
        k.fillRect(x|0,y|0,f>.93?4:2,f>.93?4:2)
      }
    }
    if(dusk){
      field(k,w,h,[[0,'#240e1c'],[.32,'#491c20'],[.63,'#35171a'],[1,'#160f1b']]);
      // Warm light grazes a series of overlapping circular copper plates.
      const cx=886,cy=h*.38;
      spot(k,cx,cy,965,'#f4702c46');spot(k,10,h*.87,820,'#87321161');
      k.save();
      const rim=k.createLinearGradient(170,cy-760,953,cy+510);
      for(const [u,v]of [[0,'#ff96520b'],[.27,'#ffb3548a'],[.44,'#ffbe6729'],[.72,'#ff99690a'],[1,'#d2531f00']])rim.addColorStop(u,v);
      for(let j=4;j>=0;j--){
        const r=231+j*(124+12*j),cxj=cx+j*13,cyj=cy+j*12;
        const g=k.createRadialGradient(cxj,cyj,r*.69,cxj,cyj,r);
        for(const [u,col] of [[0,'#45152700'],[.57,'#7b363309'],[.94,'#f2994721'],[1,'#ffcf7629']])g.addColorStop(u,col);
        k.fillStyle=g;k.beginPath();k.arc(cxj,cyj,r,0,Math.PI*2);k.fill();
        k.strokeStyle=rim;k.lineWidth=1.95;k.stroke()
      }
      k.restore();
      spot(k,882,cy,495,'#ffb74b2d');
    }
    if(paper){
      field(k,w,h,[[0,'#f2e7c9'],[.38,'#fff9e8'],[1,'#f4e9cf']],false);
      // Ruled stationery with a warm deckled margin and punched binding.
      for(let y=37;y<h;y+=56)line(k,0,y,w,y,'#506f9233',2);
      line(k,80,0,80,h,'#a7352a67',2.8);line(k,87,0,87,h,'#a8352a39',1.8);
      const edge=k.createLinearGradient(0,0,67,0);
      for(const [u,col]of [[0,'#753d152b'],[.23,'#9454160b'],[.65,'#fffbef3b'],[1,'#fffcf000']])edge.addColorStop(u,col)
      k.fillStyle=edge;k.fillRect(0,0,67,h);
      for(let y=115;y<h;y+=336){
        for(const [x0,y0,r,col]of [[35,y+2,13,'#fffdf3'],[35,y,13,'#cbbfa2'],[35,y+1,11,'#ad9a7e'],[36,y+3,10,'#594234']]){
          k.fillStyle=col;k.beginPath();k.arc(x0,y0,r,0,Math.PI*2);k.fill();
        }
      }
      for(let j=0;j<2120;j++){
        const x=rng()*w,y=rng()*h,r=(1+rng()*9);
        line(k,x,y,x+r*(rng()-.5),y+r*(rng()-.5),rng()>.5?'#fffef6a4':'#95734222',rng()*1.8+.41)
      }
    }
    // A single stable, fine grain stays fixed to the stock under every exposure.
    const data=k.getImageData(0,0,w,h),raw=data.data,amp=paper?13:dusk?9:arcade?5:5;
    for(let i=0;i<raw.length;i+=4){
      const add=(rng()+rng()-1)*amp;raw[i]+=add;raw[i+1]+=add;raw[i+2]+=add
    }
    k.putImageData(data,0,0);
    plates.set(h,el);
    return el;
  }
  function stage(k,t,h){
    k.save();k.drawImage(backdrop(h),0,0);
    const phase=t*.61;
    if(arcade){
      const y=h*(.697+.293*((t*.25)%1)**2);
      const u=Math.sin(Math.PI*((t*.25)%1));
      k.globalAlpha=u*.39;line(k,0,y,1080,y,'#41edfc',2.16);k.globalAlpha=1;
      for(let j=0;j<13;j++){
        const x=27+(j*227)%1030,y=h*.68*((j*.2561+.92)%1),a=Math.sin(t*2+j*1.72)**8;
        k.globalAlpha=.69*a;line(k,x-6,y,x+6,y,'#fbc2ff',2);line(k,x,y-6,x,y+6,'#e8dbff',2)
      }
    }else if(dusk){
      for(let j=0;j<34;j++){
        const x=(j*173+27+11*Math.sin(phase+j))%1080,rate=.027+(j%6)*.004;
        const a=(j*.35282+t*rate)%1;
        k.globalAlpha=Math.sin(a*Math.PI)*.45;
        k.fillStyle='#ffbd78';k.beginPath();k.arc(x,h*(1-a),1+j%4*.42,0,Math.PI*2);k.fill();
      }
    }else if(frost){
      spot(k,210+380*Math.sin(t*.37),h*.138,630,'#ffffff60')
    }
    if(h===1120){
      // Keep the reading strip clear without introducing a hard panel.
      k.globalAlpha=1;
      const g=k.createLinearGradient(0,846,0,977);
      g.addColorStop(0,p.base+'00');g.addColorStop(1,p.base);
      k.fillStyle=g;k.fillRect(0,846,1080,274)
    }
    k.restore();
  }
  function rim(k,w,h,r,bar,light){
    // Rules and highlights are attached to authored windows before perspective.
    if(w<118||h<100||bar<25)return;
    k.save();
    const rule=(z,ink,weight)=>{
      k.beginPath();k.roundRect(z,z,w-2*z,h-2*z,Math.max(0,r-z+1));
      k.strokeStyle=ink;k.lineWidth=weight;k.stroke()
    };
    if(paper){
      rule(2.4,'#231f19eb',4.2);
      rule(6.8,light?'#453b2866':'#fdedd699',2.3);
      line(k,6,bar-2,w-6,bar-2,light?'#372c23a6':'#ffe4b6a4',2.4);
      if(w>bar*9){
        for(let i=0;i<5;i++){
          const x=w-18-i*8;
          line(k,x-9,bar*.64,x,bar*.33,light?'#382818ad':'#fff2c498',2.4)
        }
      }
    }else if(frost){
      const g=k.createLinearGradient(0,0,w,h);
      for(const [a,b]of [[0,'#fff'],[.22,'#f1faff5e'],[.48,'#5f93e7bd'],[.51,'#e3fcffe9'],[1,'#20497982']])g.addColorStop(a,b);
      rule(2.3,g,3.35);rule(5.5,'#a3dfff38',2)
    }else if(arcade){
      rule(2.2,'#c29bff9c',2.9);
      for(const [x,dx]of [[r,1],[w-r,-1]])line(k,x,2.5,x+dx*Math.min(.16*w,109),2.5,'#6affefcb',3.9);
    }else{
      const g=k.createLinearGradient(0,0,w,h*.18);
      for(const [a,b]of [[0,'#cf713499'],[.22,'#ffbd7cbd'],[.49,'#7139156f'],[.94,'#fc936393'],[1,'#fff2cf86']])g.addColorStop(a,b);
      rule(2.6,g,3.8);rule(6.3,'#eda85e2b',1.8)
    }
    k.restore()
  }
  function underline(k,x,y,w,amount,returning){
    // Ink follows the active word as the phrase assembles. Pressure trails off
    // near the tip. Leave room for descenders and respect the next line.
    if(amount<=0||w<6)return;
    const width=w-6;
    k.save();
    k.beginPath();k.rect(x-1,y-6,6+width*amount,12);k.clip();
    k.fillStyle=p.pick;
    k.beginPath();
    k.moveTo(x+1,y+2);
    k.bezierCurveTo(x+.23*width,y-3,x+.62*width,y-4,x+width+2,y-.7);
    k.quadraticCurveTo(x+width+5,y+.7,x+width-3,y+1.5);
    k.bezierCurveTo(x+.5*width,y+.4,x+.25*width,y+2,x+4,y+4.1);
    k.quadraticCurveTo(x-2,y+4.6,x+1,y+2);k.fill();
    k.restore();
    if(returning<=0)return;
    k.save();k.lineCap='round';k.strokeStyle=p.pick+'a2';k.lineWidth=1.65;
    k.beginPath();k.moveTo(x+width-.5,y+3.2);
    k.quadraticCurveTo(x+width*(1-.17*returning),y+2.6,x+width*(1-.39*returning),y+3.9);
    k.stroke();k.restore()
  }
  return {id,p,color,lettering,stage,contact,strip,metal,binding,underline,rim};
})();
