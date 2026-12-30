 function drawFrame(s){
  timing(s);
  C.setTransform(sx,0,0,sy,0,0);align();C.globalAlpha=1;C.clearRect(0,0,W,H);
  if(S.solo&&!blank){
   const hh=Math.min(H,W/ratioMedia),ww=hh*ratioMedia,x=(W-ww)*.5,y=(H-hh)*.5;
   fill(0,0,W,H,'#08090a');C.clearRect(x,y,ww,hh);
   if(S.composite)S.composite(C,rc(x,y,ww,hh),building,f);
   region('stage',rc(0,0,W,H),run?'Pause (Space)':'Play (Space)');
   let b=rc(W-159,15,143,36);
   if(!run||S.pointer){
    const hover=region('solo',b,'Back to editor (V)');
    box(b,hover?'#424449':'#2a2d32',6);icon('shrink',b.x+20,b.cy,15,ink);
    txt('Editor',b.x+37,b.cy,14,ink,600);mono('V',b.r-14,b.cy,13,sub,500,'right')
   }
   if(done)keysBadge('Space to replay');
   return hit
  }
  fill(0,0,W,H,bg);
  topBar();fileBin(boxes.media);layerPane(boxes.logs);syntaxPanel(boxes.source);motionPanel(boxes.inspect);
  timeBar();monitor();
  if(!blank&&!done&&!reduced)actors();
  if(S.waiting&&!blank)keysBadge('Preparing video');
  if(S.menu)popup(S.menu);
  if(S.info)dialog(S.info);
  const focused=hit.find(v=>v.id===focusId);
  if(focused&&!['stage','seek'].includes(focusId))rim(focused,'#f6ffcb',6,1.8);
  return hit
 }
 function keysBadge(label){
   const w=measure(label,16,600)+56;fill((W-w)/2,H-88,w,44,'#15171bea',7);
   txt(label,W*.5,H-66,16,ink,600,'center')
 }
 return {layout,resize,draw:drawFrame,hitAt,get dims(){return {W,H,stage,view,tl,track,boxes}},get time(){return head}}
}
