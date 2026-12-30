 function popup(name){
   const anchor=hit.find(q=>q.id==='menu'+name),list=menus[name];
   if(!anchor||!list)return;
   const b=rc(anchor.x,BH-3,281,12+36*list.length);
   region('dismiss',rc(0,0,W,H),'Close menu');
   for(let m of hit.slice())if(m.id.startsWith('menu'))region(m.id,m,m.title);
   fill(b.x-3,b.y+3,b.w+6,b.h+7,'#00000047',10);
   box(b,'#24252a',7);rim(b,'#45474e',7,1);
   let flags={guides:S.guides,mute:muted,full:S.full,loop:S.loop,lite:reduced,solo:S.solo};
   for(const [j,[id,label,shortcut]] of list.entries()){
    let rect=rc(b.x+6,b.y+6+j*36,b.w-12,36),txtVal=id==='play'?(done?'Replay':run?'Pause':'Play'):id==='full'&&S.full?'Exit full screen':id==='mute'&&muted?'Unmute audio':label;
    const over=region('choice:'+id,rect,txtVal+' ('+shortcut+')');
    if(over)box(rect,'#43454c',4);
    if(flags[id])icon('check',rect.x+13,rect.cy,15,lime,2.6);
    txt(txtVal,rect.x+30,rect.cy,14.5,ink,500);
    mono(shortcut,rect.r-12,rect.cy,12.5,over?ink:sub,500,'right')
   }
 }
 function dialog(type){
   const keys=type==='keys';
   const width=keys?768:628,height=keys?456:390;
   const b=rc((W-width)/2,(H-height)/2,width,height);
   region('dismiss',rc(0,0,W,H),'Close dialog');
   region('panel',b,keys?'Keyboard shortcuts':'Project details','dialog');
   fill(0,0,W,H,'#07080b9e');
   fill(b.x-5,b.y+5,b.w+10,b.h+7,'#03040650',15);
   box(b,'#202126',12);rim(b,'#484a54',12,1.3);
   const x=b.x+27,y=b.y+34;
   logoAt(x+11,y,27,accent);
   txt(keys?'Keyboard shortcuts':P.title,x+38,y,20,ink,700,'left',b.w-145);
   iconButton('dismissX',b.r-30,y,'close','Close (Escape)',19);
   line(b.x+1,y+31,b.r-1,y+31,'#353640');
   if(!keys){
    const col=rc(x,y+56,121,215);
    still(0,col.x,col.y,col.w,col.h,6,true);rim(col,'#ffffff21',6);
    const mx=col.r+25;
    mono('CLAUDE EDIT   /   EDIT REPLAY',mx,y+64,12.2,lime,700);
    txt(P.style+' · Approved final cut',mx,y+96,19.5,ink,600);
    const rows=[
     ['Duration',code(end)+'   /   '+P.displayFPS+' fps'],['Format',P.width+' × '+P.height+'   ·   '+aspect],
     ['Timeline',nScenes+' scenes   ·   '+keeps.length+' camera clips'],['Audio','Master   ·   '+P.cues.length+' sound cues'],[P.exactCaptions?'Captions':'Speech',P.captions.length+' groups']
    ];
    for(let [i,[k,v]] of rows.entries()){
     let cy=y+133+i*31;
     txt(k,mx,cy,14,sub,500);txt(v,b.r-29,cy,14.4,ink,500,'right')
    }
    line(b.x+27,b.b-69,b.r-27,b.b-69,edge);
    txt('The pointers, code and controls are staged. The film and beat timings are real.',x,b.b-44,14,soft,500,'left',width-49);
    txt('This replay runs locally and leaves the original project untouched.',x,b.b-22,14,sub,500,'left',width-49)
   }else{
    let help=[
     ['Space','Play, pause or replay'],['F','Toggle full screen'],['R','Reset to empty stage'],['Shift R','Restart immediately'],
     ['Enter','Play final cut from start'],['←  →','Seek five seconds'],['[  ]','Previous or next scene'],
     ['M','Mute or unmute'],['L','Loop entire replay'],['V','Toggle preview only'],['G','Show or hide stage guides'],['D','Show or hide pointer activity'],['I','Project details'],['?','Keyboard shortcuts']
    ];
    for(let [i,[key,title]] of help.entries()){
      let cx=x+i%2*365,cy=y+65+Math.floor(i/2)*43;
      fill(cx,cy-14,72,28,'#33353b',4);stroke(cx,cy-14,72,28,'#484a51',4);
      mono(key,cx+36,cy,14.3,ink,700,'center');txt(title,cx+88,cy,15,soft,500)
    }
    line(x,b.b-58,b.r-26,b.b-58,edge);
    txt('Drag the timeline to seek. Esc returns to review.',x,b.b-29,14.5,sub,500);
    mono('ESC   Close',b.r-29,b.b-29,13.3,lime,600,'right')
   }
 }
