 // Editor chrome, transport and mouse targets.
 const SVG={
 cut:'M7.2 7.9L21 20M7.2 16.1L21 4M5 3a3.6 3.6 0 1 0 .01 0M5 14a3.6 3.6 0 1 0 .01 0',
 curve:'M3 19C12 19 8 5 21 5M4 14V8H10M15 17H20V12',
 text:'M3 8V4H21V8M12 5V20M8 20H16',
 audio:'M2 10V14M6 6V18M10 2V22M14 7V17M18 4V20M22 9V15',
 layout:'M3 3H21V21H3ZM11 3V21M11 11H21',
 code:'M7 6L1 12L7 18M17 6L23 12L17 18M14 3L10 21',
 drop:'M12 2C10 6 4 11 4 15A8 8 0 0 0 20 15C20 11 14 6 12 2ZM8 15C8 17 9 18 11 18',
 captions:'M5 4H19Q22 4 22 7V17Q22 20 19 20H5Q2 20 2 17V7Q2 4 5 4ZM6 11H10M14 11H18M6 15H13M16 15H18',
 camera:'M5 6H14Q16 6 16 8V16Q16 18 14 18H5Q2 18 2 16V8Q2 6 5 6M16 10L22 6V18L16 14',
 media:'M3 4H21V20H3ZM3 17L9 11L15 17M13 15L17 11L21 15M16 7.5a1.4 1.4 0 1 0 .01 0',
 spark:'M10 3L12.3 10L19 12L12.3 14.4L10 21L7.9 14.4L1 12L7.9 10ZM19 2V8M16 5H22',
 sliders:'M3 7H8M12 7H21M3 17H14M18 17H21M8 7a2 2 0 1 0 4 0a2 2 0 1 0 -4 0 M14 17a2 2 0 1 0 4 0a2 2 0 1 0 -4 0',
 expand:'M8 3H3V8M16 3H21V8M8 21H3V16M16 21H21V16',
 shrink:'M3 8H8V3M21 8H16V3M8 21V16H3M16 21V16H21',
 folder:'M2 6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18ZM2 10H22',
 layers:'M12 2L22 7L12 12L2 7ZM2 12L12 17L22 12M2 17L12 22L22 17',
 eye:'M1.5 12C5.5 4 18.5 4 22.5 12C18.5 20 5.5 20 1.5 12ZM12 8.8a3.2 3.2 0 1 0 .01 0',
 lock:'M5 11H19V21H5ZM8 11V7a4 4 0 0 1 8 0V11',
 film:'M2 4H22V20H2ZM7 4V20M17 4V20M2 9H7M2 15H7M17 9H22M17 15H22',
 document:'M5 2H14L19 7V22H5ZM13 3V8H19M8 12H15M8 16H13',
 search:'M11 3a8 8 0 1 0 .01 0M17 17L22 22',
 voice:'M8 6A4 4 0 0 1 16 6V12A4 4 0 0 1 8 12ZM5 11V12A7 7 0 0 0 19 12V11M12 19V22M9 22H15',
 diamond:'M12 3L21 12L12 21L3 12ZM12 8V16M8 12H16',
 check:'M4 12L9 17L20 6',
 fx:'M5 6H14M8 3L5 20M4 12H10M12 20L21 11M13 11L20 20',
 timer:'M12 2a10 10 0 1 0 .01 0M12 6V12L16 15',
 link:'M15 7L17 5a4 4 0 0 1 6 6L17 17a4 4 0 0 1 -6 0M10 17L8 19a4 4 0 0 1 -6 -6L8 7a4 4 0 0 1 6 0M8 16L16 8',
 arrow:'M4 12H20M14 6L20 12L14 18',
 volume:'M3 9H7L12 5V19L7 15H3ZM16 9C18 11 18 13 16 15M19 5C23.4 9 23.4 15 19 19',
 mute:'M3 9H7L12 5V19L7 15H3ZM16 9L22 15M22 9L16 15',
 reset:'M3 10A9 9 0 1 1 5 18M3 4V10H9',
 prev:'M5 5V19M19 5L8 12L19 19Z',
 next:'M19 5V19M5 5L16 12L5 19Z',
 loop:'M3 11V9A3 3 0 0 1 6 6H20M16 2L20 6L16 10M21 13V15A3 3 0 0 1 18 18H4M8 14L4 18L8 22',
 guides:'M9 4H4V9M15 4H20V9M20 15V20H15M4 15V20H9M12 9V15M9 12H15',
 pointer:'M4 2.5L20 12L12.5 13L9 21Z',
 log:'M3 6L9 12L3 18M12 18H21',
 list:'M4 6H20M4 12H20M4 18H20',
 grid:'M3 3H9V9H3ZM15 3H21V9H15ZM3 15H9V21H3ZM15 15H21V21H15Z',
 flash:'M13 2L4 14H11L10 22L20 9H13Z',
 chart:'M3 3V21H22M7 16V11M12 16V6M17 16V9',
 info:'M12 2a10 10 0 1 0 .01 0M12 11V17M12 7V7.2',
 add:'M4 12H20M12 4V20',minus:'M4 12H20',close:'M5 5L19 19M19 5L5 19',
 head:'M7 21H5Q3 21 3 18V12C3 0 21 0 21 12V18Q21 21 19 21H17V13H21M3 13H7V21',
 book:'M3 5Q8 3 12 6Q16 3 21 5V20Q16 18 12 20Q8 18 3 20ZM12 6V20',
 stack:'M5 14H2V2H14V5M19 10H22V22H10V19M7 7H17V17H7Z'
 };
 function icon(k,x,y,size=16,col=sub,weight=1.7){
  if(!SVG[k])return;
  if(!pathCache.has(k))pathCache.set(k,new Path2D(SVG[k]));
  C.save();C.translate(x-size*.5,y-size*.5);C.scale(size/24,size/24);
  C.strokeStyle=col;C.lineWidth=weight;C.lineCap='round';C.lineJoin='round';C.stroke(pathCache.get(k));C.restore()
 }
 function chevron(x,y,dir='down',col=lo,sz=3.8){
  enter(()=>{C.translate(x,y);C.rotate(({down:0,left:1,right:-1,up:2}[dir]||0)*Math.PI*.5);draw([-sz,-sz/2,0,sz/2,sz,-sz/2],col,1.55)})
 }
 function dots(x,y){for(let k=-1;k<2;k++)dot(x+k*5,y,1.32,lo)}
 function iconButton(id,x,y,img,title,size=17,on=false,w=32){
  const b=rc(x-w/2,y-16,w,32),hover=region(id,b,title);
  if(hover)box(b,'#ffffff18',5);
  icon(img,x,y,size,on?lime:hover?ink:soft,1.9)
 }
 function barTitle(q,label,img,smallText='',col=soft){
  if(!q)return;box(q,tile,5);fill(q.x,q.y,q.w,34,high,5);fill(q.x,q.y+28,q.w,6,high);line(q.x,q.y+34,q.r,q.y+34,'#0f1012');
  let x=q.x+12;if(img){icon(img,x+8,q.y+17,16,sub,1.65);x+=23}
  txt(label,x,q.y+17,13.6,col,600);
  if(smallText && q.w>measure(label,13.6,600)+measure(smallText,11,500,true)+68)mono(smallText,q.r-12,q.y+17.5,11,sub,500,'right');
  else if(!smallText)dots(q.r-18,q.y+17)
 }
 const menus={
  Project:[['info','Project details','I'],['reset','Reset to empty stage','R'],['restart','Replay from the start','Shift R']],
  Playback:[['play','Play or pause','Space'],['skip','Play final cut','Enter'],['prev','Previous scene','['],['next','Next scene',']'],['loop','Loop replay','L'],['mute','Mute audio','M']],
  View:[['full','Full screen','F'],['guides','Selection guides','G'],['solo','Preview only','V'],['lite','Reduce motion','D']],
  Help:[['keys','Keyboard shortcuts','?'],['info','About this replay','I']]
 };
 function topBar(){
  fill(0,0,W,BH,'#202125');line(0,BH-1,W,BH-1,'#08090b',1.5);
  const cy=BH*.5,offset=tiny?2:0;
  logoAt(28,cy,29+offset,accent);txt('Claude Edit',50,cy,19+offset,ink,700);
  let xx=186;line(169,cy-10,169,cy+10,'#42434a');
  const back=rc(xx-5,cy-16,91,32),backHover=region('return',back,'Back to review (Esc)');
  box(back,backHover?'#444951':'#31333a',5);
  draw([back.x+19,cy-4,back.x+15,cy,back.x+19,cy+4],soft,1.7);
  txt('Review',back.x+29,cy,13.8,ink,600);xx+=96;
  let nav=W<1120?['Playback','View']:W<1310?['Project','Playback','View']:Object.keys(menus);
  for(const m of nav){
    const w=measure(m,13.8,500)+22,b=rc(xx,cy-15,w,30);
    const hover=region('menu'+m,b,m);
    if(hover||S.menu===m)box(b,'#383a41',5);
    txt(m,xx+11,cy+.5,13.8,hover||S.menu===m?ink:soft,500);
    xx+=w+1
  }
  const wide=W>1300&&!S.full;
  const fwidth=wide?142:41,fb=rc(W-fwidth-13,cy-17,fwidth,34);
  const h=region('full',fb,S.full?'Exit full screen (F)':'Full screen (F)');
  box(fb,S.full?(h?'#414349':'#292b30'):h?'#ebff97':lime,6);
  icon(S.full?'shrink':'expand',wide?fb.x+20:fb.cx,cy,16,S.full?soft:'#171b09',2.3);
  if(wide)txt(S.full?'Exit full screen':'Full screen',fb.x+33,cy+.5,13.9,'#131608',700,'left',102);
  const right=fb.x-10;
  iconButton('mute',right-16,cy,muted?'mute':'volume',muted?'Turn sound on (M)':'Mute sound (M)',19,muted);
  iconButton('reset',right-51,cy,'reset','Reset to empty stage (R)',18);
  const anchor=right-78;
  line(anchor,cy-10,anchor,cy+10,'#42434a');
  const status=blank?'12 agents ready':building?(returning>.03?'12 agents synced':'12 agents building'):done?'Replay complete':run?'12 agents active':'Replay paused';
  const sw=measure(status,13.5,600);
  const pile=anchor-22-sw;
  txt(status,anchor-14,cy,13.5,building||done?lime:ink,600,'right');
  const step=W<1120?8.2:W<1550?10.2:12.2;
  for(let i=0;i<12;i++){
    let x=pile-14-(11-i)*step;
    const a=agents[i];
    const bouncing=building?Math.max(0,Math.sin(at*8-i*.87))**5:0;
    const y=cy-4*bouncing;
    dot(x,y,10.1,blank?a.color:active>i||done?a.color:'#656674','#202125',1.65);
    if(i===11||step>10)icon(a.icon,x,y,10,'#17171c',2.35)
  }
  const infoLeft=xx+2,infoRight=pile-12*step-22;
  if(infoRight-infoLeft>155){
   const c=cl(W/2,infoLeft+79,infoRight-79);
   const b=rc(c-94,cy-21,188,42),hover=region('info',b,'Project details (I)');
   if(hover)box(b,'#ffffff0b',5);
   const title=trunc(P.title,23);txt(title,c,cy-8,15,ink,650,'center',163);chevron(c+cl(measure(title,15,650)/2+11,20,90),cy-8,'down',sub,3);
   mono('EDIT REPLAY   /   '+aspect,c,cy+10.5,10.4,sub,500,'center')
  }
 }
 function monitor(){
  const v=view,q=stage;
  fill(v.x,v.y,v.w,v.h,'#101115',5);fill(v.x,v.y,v.w,29,high,5);fill(v.x,v.y+19,v.w,10,high);
  const cy=v.y+14.5;
  dot(v.x+15,cy,3.3,blank?lo:building?lime:done?roles[9]:'#ff745b');
  mono('STAGE',v.x+27,cy+.5,12.4,ink,700);
  if(v.w>337)mono(P.width+'×'+P.height+'   '+P.displayFPS+' fps',v.r-89,cy+.5,11.6,sub,500,'right');
  iconButton('guides',v.r-59,cy,'guides','Selection guides (G)',17,S.guides);
  iconButton('solo',v.r-20,cy,'expand','Preview only (V)',15);
  if(!S.solo)region('stage',q,done?'Replay (Space)':run?'Pause (Space)':'Play (Space)');
  if(blank||S.noVideo){
    box(q,grad(q.x,q.y,q.r,q.b,['#151821','#101218','#111318']),4);
    for(let i=0;i<4;i++){
      const a=i%2?-1:1,b=i>1?-1:1,x=(a>0?q.x+23:q.r-23),y=b>0?q.y+24:q.b-24;
      draw([x+14*a,y,x,y,x,y+14*b],'#383b48',1.15)
    }
    let y=q.cy-19;
    let z=cl(q.w/530,.81,1.18),hint=S.noVideo?'LOADING MEDIA':'EMPTY STAGE';
    let advance=measure('M',18*z,700,true)+1.6;
    spaced(hint,q.cx-hint.length*advance/2,y,18*z,ink,1.6,700);
    const s1='Press', s2='to start the agents',fs=15*z;
    let area=measure(s1,fs,500)+measure(s2,fs,500)+83*z;
    let x=q.cx-area/2;y+=36*z;
    txt(s1,x,y,fs,sub);x+=measure(s1,fs,500)+9*z;
    const k=S.noVideo?0:(reduced?.45:.5+.5*Math.sin(atmos*2.5));
    fill(x,y-12*z,65*z,24*z,'#292c33',4);
    fade(.12+.15*k,()=>fill(x,y-12*z,65*z,24*z,lime,4));
    stroke(x,y-12*z,65*z,24*z,'#ccd874b0',4,1);
    mono('SPACE',x+32.5*z,y+.2,13.2*z,lime,700,'center');
    txt(s2,x+74*z,y,fs,sub);
  }else{
    if(!S.composite)C.clearRect(q.x,q.y,q.w,q.h);
    else S.composite(C,q,building,f);
    if(building)fade(1-glide(at,.04,.18),()=>box(q,'#101319'));
  }
  if(!blank&&!S.noVideo&&!S.solo){
    if(!done&&S.guides)previewFX();
    if(done){
     const h=cl(q.w/10,44,68),x=q.cx-wDone()*.5,y=q.b-h-24;
     fill(x,y,wDone(),h,'#111317ec',9);icon('reset',x+28,y+h/2,19,lime,2);
     txt('Replay',x+48,y+h/2,16,ink,600);mono('SPACE',x+wDone()-19,y+h/2,13,lime,700,'right')
    }
  }
  function wDone(){return 190}
 }
 function transport(){
  const q=tl;box(q,tile,5);fill(q.x,q.y,q.w,49,high,4);
  const y=q.y+24.5,playRect=rc(q.x+11,y-15,31,31),hover=region('play',playRect,run?'Pause (Space)':'Play (Space)');
  box(playRect,hover?'#efffa0':lime,6);
  const x=playRect.cx;
  if(run){fill(x-5,y-6,3.8,13,bg,1);fill(x+2,y-6,3.8,13,bg,1)}
  else poly([x-4,y-7.2,x+7.5,y,x-4,y+7.2],'#15180e');
  const atEnd=done,tx=q.x+57;
  mono(code(blank?0:head),tx,y+.4,20.7,ink,700);mono('/ '+code(end),tx+153,y+.7,13.3,sub,500);
  if(q.w>1060){line(tx+277,y-10,tx+277,y+10,'#4b4d54');fit(P.title,tx+294,y,13.6,soft,600,85);chevron(tx+386,y,'down',lo,3)}
  const mid=q.x+q.w*.54;
  iconButton('prev',mid-50,y,'prev','Previous scene ([)',16);
  iconButton('skip',mid-14,y,'flash','Play final cut (Enter)',17,building);
  iconButton('next',mid+22,y,'next','Next scene (])',16);
  iconButton('loop',mid+65,y,'loop','Repeat automatically (L)',18,S.loop);
  let xx=q.r-15;
  mono(P.displayFPS+' fps',xx,y,12,sub,500,'right');xx-=63;
  line(xx,y-10,xx,y+10,'#4b4d54');xx-=16;
  const label=blank?'Awaiting input':building?(returning>.03?'Returning to start':'Building  '+pad(Math.floor(100*sw))+'%'):done?'Complete':run?'Playing':'Paused';
  mono(label,xx,y,12.6,blank||!run&&!done?sub:lime,600,'right');
  xx-=measure(label,12.6,600,true)+12;dot(xx,y,3.7,blank?lo:lime);
  if(q.w>1140){
   xx=q.r-241;line(xx,y-10,xx,y+10,'#4b4d54');
   icon('layers',xx-152,y,15,sub);
   mono((blank?'00':pad(1+bi))+' / '+nScenes+' scenes',xx-16,y,12.4,soft,500,'right',121)
  }
  fill(q.x,q.y+48,q.w,1,'#101114')
 }
