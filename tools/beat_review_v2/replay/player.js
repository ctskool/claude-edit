(async()=>{
 'use strict';
 const tell=event=>window.parent.postMessage({type:'edit-replay',event},location.origin);
 async function load(path){
   const response=await fetch(path,{cache:'no-store'});
   if(!response.ok)throw new Error('Replay expired');
   return response
 }
 const doc=document, $=id=>doc.getElementById(id),root=doc.documentElement,body=doc.body;
 const canvas=$('editor'),intro=$('intro'),master=$('master'),notice=$('notice'),readout=$('readout');
 const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
 const controls=Object.fromEntries([...doc.querySelectorAll('[data-action]')].map(b=>[b.dataset.action,b]));
 const media=[intro,master];
 const fullWindow=window.matchMedia('(display-mode: fullscreen)');
 const isFull=()=>!!(doc.fullscreenElement||doc.webkitFullscreenElement||fullWindow.matches);
 const S={mode:'ready',time:0,playing:false,full:!!doc.fullscreenElement,loop:false,guides:true,lite:false,muted:false,solo:false,menu:null,info:null,hot:'',focus:'',hoverSeek:null,pointer:false,drag:false,noVideo:true,idle:0};
 const project=await (await load('project.json')).json(),duration=project.duration;
 const ratio=project.width/project.height;
 doc.title=project.title+' · Edit Replay';
 const beats=project.beats.map(q=>q.start);
 const art={},fps=project.fps;
 let view,layout,video=null,booted=false,dirty=true,raf=0,serial=0,readyStart=0,lastTime=-100,lastUI=-1;
 let lastRAF=-1000,backup=0,queued=false;
 let lastMove=-10e3,noticeDelay,drag=null,pending=null,mediaWait=0,deviceScale=0,clientW=0,clientH=0;
 const now=()=>performance.now();
 function message(text,permanent=false){
   clearTimeout(noticeDelay);notice.textContent=text;
   if(!permanent)noticeDelay=setTimeout(()=>{notice.textContent=''},3400)
 }
 function fail(err){
   console.error(err);
   if(!booted)$('splash')?.remove();
   tell('error')
 }
 function createBuffer(w,h){let c=doc.createElement('canvas');c.width=w;c.height=h;return c}
 // Composite the stage, pointer handles and time ruler into the same presented frame.
 // The native layer below it is available during seeks and decoder changes.
 S.composite=function(ctx,q){
   if(video&&video.readyState>=2){
     ctx.drawImage(video,q.x,q.y,q.w,q.h)
   }else ctx.clearRect(q.x,q.y,q.w,q.h)
 };
 async function makeVideo(v){
   const url=v===intro?URL.createObjectURL(await (await load('intro.mp4')).blob()):'master.mp4';
   return new Promise((resolve,reject)=>{
    v.addEventListener('error',()=>{
      if(booted)tell('error');
      else reject(new Error('Cannot load the replay media'))
    },{once:true});
    v.addEventListener('loadeddata',resolve,{once:true});
    v.src=url;v.load()
   })
 }
 async function loadImages(){
   const a=art.reel=new Image();
   a.src='data:image/jpeg;base64,'+project.reel;
   await a.decode()
 }
 function fitVideo(){
   if(!layout)return;
   const {W,H,stage}=layout;
   const q=S.solo&&S.mode!=='ready'?{w:Math.min(W,H*ratio),h:Math.min(H,W/ratio)}:stage;
   const x=q.x??(W-q.w)*.5,y=q.y??(H-q.h)*.5;
   for(let v of media)Object.assign(v.style,{left:(100*x/W)+'%',top:(100*y/H)+'%',width:(100*q.w/W)+'%',height:(100*q.h/H)+'%',visibility:video===v?'visible':'hidden'})
 }
 function resize(){
   if(!view)return;
   S.full=isFull();
   clientW=Math.max(1,canvas.clientWidth);clientH=Math.max(1,canvas.clientHeight);
   deviceScale=window.devicePixelRatio||1;
   layout=view.resize(clientW,clientH,deviceScale);
   fitVideo();requestPaint()
 }
 function announce(){
   if(!booted)return;
   const mode=S.mode;
   const state=mode==='ready'?'Empty stage':mode==='complete'?'Replay complete':mode==='assembly'?'Building edit':'Final cut';
   const msg=state+(mode==='program'||mode==='assembly'?(S.playing?' playing':' paused'):'');
   body.dataset.mode=mode;body.dataset.playing=String(S.playing);
   body.dataset.full=String(S.full);body.dataset.view=S.solo?'preview':'editor';
   controls.play.textContent=mode==='ready'?'Start replay':mode==='complete'?'Replay':S.playing?'Pause':'Play';
   controls.full.textContent=S.full?'Exit full screen':'Full screen';
   controls.mute.textContent=S.muted?'Turn sound on':'Mute sound';
   controls.solo.textContent=S.solo?'Back to editor':'Preview only';
   for(let [id,state] of Object.entries({mute:S.muted,loop:S.loop,full:S.full,guides:S.guides,solo:S.solo}))controls[id].setAttribute('aria-pressed',state);
   if(readout.textContent!==msg)readout.textContent=msg
 }
 function requestPaint(sync=false){
   dirty=true;
   if(sync)announce();
   if(!booted)return;
   if(!raf)raf=requestAnimationFrame(frame);
   if(S.playing&&!backup)backup=setInterval(mediaClock,16);
   if(!S.playing&&backup){clearInterval(backup);backup=0}
   if(!queued&&now()-lastRAF>45){
     queued=true;
     queueMicrotask(()=>{queued=false;if(dirty&&!doc.hidden)paint(now())})
   }
 }
 // Some desktops keep decoding video while slowing animation-frame callbacks.
 // The alternate tick only repaints while those callbacks are missing.
 function mediaClock(){
   if(!S.playing||doc.hidden)return;
   const t=now();
   if(t-lastRAF>42&&t-lastUI>11)paint(t)
 }
 function frame(stamp){
   raf=0;
   lastRAF=now();
   paint(Math.max(stamp,lastUI))
 }
 function paint(stamp){
   if(!booted)return;
   if(deviceScale!==(window.devicePixelRatio||1)||canvas.clientWidth!==clientW||canvas.clientHeight!==clientH)resize();
   const showing=stamp-lastMove<((S.full||S.playing)?1060:3500);
   if(S.pointer!==showing){
    S.pointer=showing;
    if(!showing){S.hot='';S.hoverSeek=null}
    dirty=true
   }
   canvas.style.cursor=!showing&&(S.playing||S.full)?'none':S.hot==='seek'||S.drag?'ew-resize':(S.hot&&!['panel','dismiss'].includes(S.hot))?'pointer':'default';
   S.time=video?video.currentTime:0;
   S.idle=(stamp-readyStart)/1000;
   S.waiting=S.playing&&mediaWait!==0&&stamp-mediaWait>300;
   if(S.mode==='complete')S.time=duration;
   const moving=S.playing&&S.time!==lastTime&&stamp-lastUI>=7.5;
   const idleFrame=S.mode==='ready'&&!S.lite&&stamp-lastUI>64;
   if(dirty||moving||idleFrame||S.waiting&&stamp-lastUI>250){
    dirty=false;lastTime=S.time;lastUI=stamp;
    view.draw(S);
   }
   if(!raf&&(S.playing||S.mode==='ready'&&!S.lite||showing))raf=requestAnimationFrame(frame)
 }
 function hideMenus(){
   S.info=null;S.menu=null;S.focus='';S.hot='';S.hoverSeek=null;
   if(doc.activeElement?.dataset?.action)doc.activeElement.blur();
   requestPaint()
 }
 function pause(){
   ++serial;
   if(video)video.pause();S.playing=false;mediaWait=0;
   requestPaint(true)
 }
 function start(){
   if(!video)return;
   clearTimeout(noticeDelay);notice.textContent='';
   const n=++serial,v=video;
   if(v.ended)v.currentTime=0;
   S.playing=true;mediaWait=0;
   v.play().catch(err=>{
    if(n!==serial||v!==video||!S.playing)return;
    S.playing=false;mediaWait=0;requestPaint(true);
    if(err.name==='NotAllowedError'){
     if(S.mode==='assembly'&&v.currentTime<.05)prepareStart();
     message('Press Space to play with sound.')
    }
    else if(err.name!=='AbortError')message('Playback stopped. Press R to reset, then Space to play.')
   });
   requestPaint(true)
 }
 function use(mode,t=0,play=true){
   const previous=video;
   serial++;mediaWait=0;
   const cur=mode==='assembly'?intro:mode==='program'||mode==='complete'?master:null;
   if(previous&&previous!==cur)previous.pause();
   S.mode=mode;video=cur;S.time=t;S.playing=false;
   if(cur){
    if(!play&&!cur.paused)cur.pause();
    if(Math.abs(cur.currentTime-t)>.0005||cur.ended)cur.currentTime=t;
   }
   fitVideo();
   if(cur&&play)start();
   else requestPaint(true)
 }
 function prepareStart(){
   S.drag=false;drag=null;S.solo=false;readyStart=now();lastMove=-10e3;
   clearTimeout(noticeDelay);notice.textContent='';
   use('ready',0,false);
   for(let v of media){v.pause();if(v.currentTime>.0001||v.ended)v.currentTime=0}
 }
 function replay(){
   if(master.currentTime>.0001||master.ended)master.currentTime=0;
   lastMove=-10e3;use('assembly',0,true)
 }
 function toggle(){
   if(S.mode==='ready'||S.mode==='complete')replay();
   else S.playing?pause():start()
 }
 function jump(t,play=S.playing){
   let sec=clamp(t,0,duration-.5/fps);
   if(S.mode==='program'&&play===S.playing){
    master.currentTime=sec;S.time=sec;requestPaint()
   }else use('program',sec,play)
 }
 function hop(d){
   const t=S.mode==='program'?master.currentTime:S.mode==='complete'?duration:0;
   const off=1/(2*fps);
   let k=0;while(k+1<beats.length&&beats[k+1]<=t+off)k++;
   if(d<0&&t>beats[k]+.65)d=0;
   if(S.mode==='ready'||S.mode==='assembly')k=d=0;
   jump(beats[clamp(k+d,0,beats.length-1)])
 }
 function mediaListeners(v){
  v.addEventListener('ended',()=>{
   if(v!==video||!S.playing||!v.ended)return;
   if(v===intro){
    use('program',0,true)
   }else if(S.loop){
    replay()
   }else{
    serial++;S.mode='complete';S.playing=false;S.time=duration;
    if(intro.currentTime>.0001)intro.currentTime=0;
    requestPaint(true)
   }
  });
  for(let ev of ['seeked','timeupdate','loadeddata','pause','canplay','playing'])v.addEventListener(ev,()=>{
   if(video!==v)return;
   if(ev==='playing'||ev==='canplay')mediaWait=0;
   if(ev!=='timeupdate'||!S.playing)requestPaint()
  });
  v.addEventListener('waiting',()=>{if(video===v&&S.playing)mediaWait=now()})
 }
 async function fullScreen(){
  try{
   if(doc.fullscreenElement||doc.webkitFullscreenElement)await (doc.exitFullscreen||doc.webkitExitFullscreen).call(doc);
   else if(fullWindow.matches)message('Press F11 to leave browser full screen.');
   else if(body.requestFullscreen)await body.requestFullscreen();
   else await body.webkitRequestFullscreen()
  }catch(err){
   console.warn('Full screen request failed',err.name,err.message);
   message('Full screen is unavailable in this window. Press F11 to fill the screen.')
  }
  changedScreen()
 }
 function changedScreen(){
   S.full=isFull();
   lastMove=-10e3;resize();requestPaint(true)
 }
 function handle(name){
   if(!name||name==='panel')return;
   if(name.startsWith('choice:'))name=name.slice(7);
   if(name.startsWith('menu')){
    const m=name.slice(4);
    S.menu=S.menu===m?null:m;S.info=null;S.focus='';requestPaint();return
   }
   const open=S.info;
   hideMenus();
   if(name==='full'){fullScreen();return}
   if(name==='return'){pause();tell('close');return}
   if(!booted){pending=name;return}
   switch(name){
    case 'stage':case 'play':toggle();break;
    case 'restart':S.solo=false;replay();break;
    case 'reset':prepareStart();break;
    case 'skip':use('program',0,true);break;
    case 'prev':hop(-1);break;
    case 'next':hop(1);break;
    case 'back':case 'forward':jump((S.mode==='assembly'||S.mode==='ready'?0:master.currentTime)+(name==='back'?-5:5));break;
    case 'mute':S.muted=!S.muted;for(let v of media)v.muted=S.muted;break;
    case 'loop':case 'guides':case 'lite':S[name]=!S[name];break;
    case 'solo':
     if(S.mode==='ready')use('program',0,false);
     S.solo=!S.solo;fitVideo();break;
    case 'info':case 'keys':
     if(name!==open){
      if(S.solo){S.solo=false;fitVideo()}
      S.info=name
     }break
   }
   requestPaint(true)
 }
 const shortcuts={' ':'play','spacebar':'play','enter':'skip',r:'reset',f:'full',m:'mute',g:'guides',d:'lite',l:'loop',v:'solo',i:'info','?':'keys','/':'keys','[':'prev',']':'next',arrowleft:'back',arrowright:'forward'};
 doc.addEventListener('keydown',e=>{
   if(e.ctrlKey||e.metaKey||e.altKey)return;
   const k=e.key.toLowerCase();
   if(k==='escape'){
    if(S.info||S.menu){e.preventDefault();hideMenus()}
    else if(S.solo){e.preventDefault();handle('solo')}
    else if(!doc.fullscreenElement&&!doc.webkitFullscreenElement){e.preventDefault();handle('return')}
    return
   }
   if((e.key===' '||k==='enter')&&e.target?.dataset?.action)return;
   const action=k==='r'&&e.shiftKey?'restart':shortcuts[k]||(e.code==='Space'?'play':null);
   if(!action)return;
   e.preventDefault();
   if(e.repeat&&action!=='forward'&&action!=='back')return;
   lastMove=-10e3;handle(action)
 },true);
 function point(e){
  const q=canvas.getBoundingClientRect();
  return {x:(e.clientX-q.left)/q.width*layout.W,y:(e.clientY-q.top)/q.height*layout.H}
 }
 function target(e){const p=point(e);return view.hitAt(p.x,p.y)}
 function timeAt(e){
  const b=layout.track;
  return duration*clamp((point(e).x-b.x)/b.w)
 }
 canvas.addEventListener('pointermove',e=>{
   if(!booted)return;
   lastMove=now();
   if(drag){jump(timeAt(e),false);return}
   let id=target(e)?.id||'';
   if(S.menu&&id.startsWith('menu'))S.menu=id.slice(4);
   S.hot=id;S.hoverSeek=id==='seek'?timeAt(e):null;
   requestPaint()
 });
 canvas.addEventListener('pointerleave',()=>{
   S.hot='';S.hoverSeek=null;requestPaint()
 });
 canvas.addEventListener('pointerdown',e=>{
   if(!booted||e.button!==0)return;
   e.preventDefault();lastMove=now();
   if(doc.activeElement?.dataset?.action)doc.activeElement.blur();
   const h=target(e);
   if(!h){hideMenus();return}
   if(h.id==='seek'){
    drag={was:S.playing,pointer:e.pointerId};S.drag=true;S.hot='seek';
    canvas.setPointerCapture(e.pointerId);
    pause();jump(timeAt(e),false);return
   }
   handle(h.id)
 });
 function endDrag(e){
   if(!drag||drag.pointer!==e.pointerId)return;
   const was=drag.was;drag=null;S.drag=false;
   if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
   if(was&&video)start();requestPaint()
 }
 for(let k of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(k,endDrag);
 canvas.addEventListener('contextmenu',e=>{if(S.playing||S.full)e.preventDefault()});
 for(let [k,v] of Object.entries(controls)){
   v.addEventListener('click',()=>handle(k));
   v.addEventListener('focus',()=>{S.focus=k;requestPaint()});
   v.addEventListener('blur',()=>{S.focus='';requestPaint()})
 }
 doc.addEventListener('fullscreenchange',changedScreen);
 doc.addEventListener('webkitfullscreenchange',changedScreen);
 fullWindow.addEventListener?.('change',changedScreen);
 window.addEventListener('resize',resize);
 doc.addEventListener('visibilitychange',()=>{if(!doc.hidden)requestPaint()});
 window.addEventListener('pageshow',()=>{if(booted)resize()});
 async function boot(){
   for(let v of media)mediaListeners(v);
   const fonts=[...([400,500,600,700,800].map(n=>doc.fonts.load(n+' 16px DisplayUI'))),...([400,500,700].map(n=>doc.fonts.load(n+' 14px DeskMono')))];
   await Promise.all([loadImages(),...fonts,makeVideo(intro),makeVideo(master)]);
   view=createShow(canvas,project,art,createBuffer);
   resize();S.noVideo=false;booted=true;
   readyStart=now();view.draw(S);
   $('splash').remove();requestPaint(true);
   window.addEventListener('message',e=>{
     if(e.origin!==location.origin||e.source!==window.parent||e.data?.type!=='edit-replay')return;
     if(e.data.event==='start'&&S.mode==='ready'&&!S.playing)replay()
   });
   tell('ready');
   if(pending)handle(pending)
 }
 await boot().catch(fail)
})().catch(()=>window.parent.postMessage({type:'edit-replay',event:'error'},location.origin));
