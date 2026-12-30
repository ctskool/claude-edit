 // Display-only choreography derived from locked beats and the delivered film.
 const modes=['Expo','Sine','Back','Spring'], names=['Position','Scale','Angle','Opacity'];
 const palette=['#75abff','#fff7e0','#ffd442','#eb8056','#6bd8b4','#293654'];
 const useCut=s=>/\b(cut mistakes|edit the clip|trim the edit)\b/i.test(s.name);
 const useCards=s=>/\b(five (?:edits|versions|videos)|5 (?:edits|versions|videos))\b/i.test(s.name);
 const rolesForScenes=[2,9,1,4,0,2,4,8,5,0,1,4,5,10,1,6,4,2,10,2];
 const rolePlan=B.map((s,i)=>useCut(s)?0:useCards(s)?1:rolesForScenes[i%rolesForScenes.length]);
 const commands=['Trim','Ease','Type','Mix','Align','Build','Color','Sync','Frame','Place','Finish','Level'];
 const cueIndex=B.map(b=>P.cues.findIndex(q=>q.t>=b.start-.01&&q.t<b.end-.012));
 const guideTimes=B.map((b,i)=>Math.min(1.8,Math.max(.1,(b.end-b.start)*(.35+.13*rnd(i+1)))));
 function localSegment(){return A.segments[indexOf(segFrames,at*A.fps)]}
 function bigArt(){return P.wide.some(([a,b])=>f>=a&&f<b)}
 const scenes=B.map((b,i)=>{
   const id=rolePlan[i], label=b.name,words=label.split(/\s+/),verb=commands[id],style=modes[i%4];
   const cue=P.cues[cueIndex[i]], span=b.endFrame-b.frame;
   const captions=P.captions.filter(c=>c.start>=b.frame&&c.start<b.endFrame);
   const func='scene'+pad(i+1), quote=v=>JSON.stringify(v);
   const fields=[label, b.layout+' · '+span+'f', style+' curve', 'Title · '+words[0]];
   if(useCut(b))fields.splice(0,4,'Cut mistakes','Add graphics','Sync captions','Preview inset');
   if(useCards(b))fields.splice(0,4,'Variant cards','Branch paths','Trial reels','Five edits');
   const short=(words.find(w=>w.length>3&&!/^(this|that|with|your|from|have|what|when|into|then|just|once)$/i.test(w))||words[0]).replace(/[,.?!]+$/,'');
   const lines=[
     'function '+func+'(ctx, frame) {',
     ' const start = '+b.frame+', end = '+b.endFrame+';',
     ' const t = (frame - start) / '+rate+';',
     ' const span = end - start;',
     ' const u = clamp((frame-start)/span);',
     ' const ease = curves.'+style.toLowerCase()+'(u);',
     ' const layer = ctx.layer('+quote(b.id)+');',
     ' layer.setLayout('+quote(b.layout)+');',
     ' layer.range(start, end);',
     ' layer.keyframe(0, { scale: 0.96 });',
     ' layer.scale(0.96 + ease * 0.04);',
     ' layer.title('+quote(label)+');',
     ' const marks = [',
     ...captions.slice(0,10).map(c=>'  ['+c.start+', '+c.end+', '+quote(c.text)+'],'),
     ' ];',
     ' for (const [a, b, line] of marks) {',
     '  if (frame >= a && frame < b) {',
     '   ctx.caption(line, frame - a);',
     '  }',
     ' }',
     ...(cue?[' ctx.cue('+quote(cue.name)+', '+cue.t+');']:[]),
     ' layer.opacity(1);',
     ' ctx.draw(layer, t);',
     '}'
   ];
   return {...b,short,title:label,verb,layers:fields,easing:style,object:short,func,lines,
     module:'scene-'+pad(i+1)+'.js',note:'End frame '+b.endFrame+' · '+span+' frames',
     cut:useCut(b),cards:useCards(b)}
 });
 function sceneAt(){return scenes[bi]}
 function progress(i){return i==null?sw:edgeAt(i)}
 function currentLayers(){
  const s=sceneAt();
  return [...s.layers.map((n,j)=>[n,[rolePlan[bi],4,2,1][j],['text','layout','layers','curve'][j]]),
    [P.exactCaptions?'Caption track':'Speech timing',7,'captions'],['Camera A',8,'camera'],[P.style+' · Base',6,'drop'],
    ['Voiceover',11,'voice'],['Sound design',3,'audio'],['Pixel FX',10,'spark']]
 }
 const events=[];
 function addEvent(t,role,text){events.push({t,role,text})}
 addEvent(0,9,'Reading source');
 addEvent(.5,0,'Linked '+keeps.length+' clips');
 addEvent(1.1,11,'Mapping audio peaks');
 if(P.captions.length)addEvent(2.3,7,'Indexed '+P.captions.length+' groups');
 for(const [i,b] of scenes.entries()){
  addEvent(b.start+.015,5,b.func+'()');
  addEvent(b.start+.23,4,'Position '+b.object);
  addEvent(b.start+.53,rolePlan[i],b.verb+' · '+b.title);
  addEvent(b.start+.84,1,b.easing+' / keyframes');
  addEvent(b.end-.48,6,'Match '+P.style+' palette');
  addEvent(b.end-.12,0,'Scene '+pad(i+1)+' locked');
 }
 for(const [j,c] of P.captions.entries())if(j%3===0)addEvent(c.start/rate,7,'Sync · “'+c.text+'”');
 for(const q of P.cues)addEvent(q.t,3,'Place '+q.name);
 for(const k of keeps.slice(1))addEvent(k.s,8,'Cut to clip '+pad(k.i+1));
 events.sort((a,b)=>a.t-b.t);
 const eventT=events.map(k=>k.t);
 const codeColors={keyword:'#d39bea',regular:'#d0d6e4',type:'#77d2ff',string:'#b9d983',call:'#f3d288',num:'#f4a571',note:'#79909b',punct:'#a2aabb',api:'#73e0c4'};
 function syntax(line) {
  const pieces=line.match(/\/\/.*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:const|let|new|if|function|return|for|in|of|else|true|false|break|null|undefined|var|typeof|continue)\b|[a-zA-Z_$][\w$]*|(?:\d*\.)?\d+|\s+|./g)||[];
  return pieces.map((t,i)=>{
   const k=t.startsWith('//')?'note':/^["']/.test(t)?'string':/^(const|let|new|if|function|return|for|in|of|else|true|false|break|null|undefined|var|typeof|continue)$/.test(t)?'keyword':/^[.\d]?\d/.test(t)?'num':/^[a-zA-Z_$]/.test(t)?(pieces[i+1]==='('?'call':pieces[i-1]==='.'?'api':/^[A-Z]/.test(t)?'type':'regular'):'punct';
   return [t,codeColors[k]]
  })
 }
 let lineNo=1;
 for(let s of scenes){
  const label='// '+s.name;
  s.code=[label,...s.lines.map(x=>x.replace(/^\s+/,w=>' '.repeat(Math.min(w.length*2,8)))),'', '// '+s.note, ''];
  s.syntax=s.code.map(syntax);s.first=lineNo;lineNo+=s.syntax.length
 }
 const sourceLines=scenes.flatMap(s=>s.syntax);
 const codeStarts=scenes.map(s=>s.first);
