"""Local, no-render tests for the Prism look. Run with Python -B from Claude Edit V3."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Spec
import subprocess, unittest, sys, shutil
import prism
import new
sys.path.insert(0, str(prism.REPO/"tools"))
import editor_config

WORDS=[dict(text=t,start=i*.268,end=i*.268+.237) for i,t in enumerate(
    "Here are five simple ways to test the on screen captions. Read each one as it appears.".split())]
DURATION=5.

class Template(unittest.TestCase):
    def _motion_js(self,filename,name,extras,checks):
        if not shutil.which("node"):self.skipTest("Node unavailable")
        stage=(prism.HERE/"stage.js").read_text(encoding="utf-8")
        solid=(prism.HERE/"solid.js").read_text(encoding="utf-8")
        constants="\n".join(line for line in (stage+"\n"+solid).splitlines()
                            if line.startswith(("const PI=","const norm=","const cubic=","const rand=",
                                                "const rigW=","const radd=","const rscale=","const rsub=")))
        rot=solid[solid.index("function rot3("):solid.index("function rig(")]
        raw=(prism.HERE/filename).read_text(encoding="utf-8")
        i=raw.index("function "+name+"(")
        code=raw[i:raw.index("\n}",i)+2]
        subprocess.run(["node"],input="\n".join(["const assert=require('node:assert/strict');",
                        constants,rot,extras,code,checks]),check=True,encoding="utf8")

    def _matched_cards_js(self,checks):
        if not shutil.which("node"):self.skipTest("Node unavailable")
        read=lambda f:(prism.HERE/f).read_text(encoding="utf-8")
        stage=read("stage.js")
        solid=read("solid.js")
        phys=read("physical.js")
        scene=read("starter/scenes.js")
        get=lambda raw,key:raw[raw.index("function "+key+"("):raw.index("\n}",raw.index("function "+key+"("))+2]
        constants="\n".join(line for line in stage.splitlines()
                            if line.startswith(("const PI=","const norm=","const cubic=")))
        space=solid[solid.index("const rigW="):solid.index("function shift3(")]
        project=next(s for s in solid.splitlines() if s.startswith("function project3("))
        data="""
const assert=require('node:assert/strict');
const full={x:540,y:1169,focus:960,scale:1},split={x:540,y:500,focus:960,scale:.965};
const D={full:[[0,180]],end:12};
const shots=[{kind:'fan',frame:0,items:['a','b','c','d','e'].map(key=>[key,key]),landFrame:90,trim:2},
             {kind:'publish',frame:180,media:'c',label:'c',trim:8,landFrame:264}];
const motion={full:true,viewport:full},WH='white';
let faces=[];
function save(verts){
    const v=motion.viewport;
    return verts.map(p=>{const [x,y]=project3(p);return [v.x+x*v.scale,v.y+(960-v.focus+y)*v.scale]});
}
function solid(planes){
    for(const [src,points,light,gate,gloss,visible] of planes){
        if(src && src.key)faces.push({key:src.key,seconds:src.seconds,shown:visible,points:save(points)});
    }
}
const reelCard=(key,seconds)=>({key,seconds});
const skip=()=>{},room=skip,grid=skip,setType=skip,floorShade=skip;
const fixed=()=>null,buffer=()=>null,roundedEdge=()=>[null];
const group=(x,y,s,r,fn)=>fn();
function held(incoming,t=0){
    motion.full=!incoming;
    motion.viewport=incoming?split:full;
    faces=[];
    if(!incoming)fanShot(shots[0],0,6+t,1+t/6);
    else batchCards(shots[1],shots[0],1,t/6,8+t,0,0,receiptClock(shots[1],1,t/6,5));
    return faces;
}
"""
        names=['matchFan','landingCue','relayDeck','relayBridge','fanShot','receiptClock','batchCards']
        subprocess.run(["node"],input="\n".join([constants,space,project,get(phys,"ringDown"),
            data,*[get(scene,name) for name in names],checks]),check=True,encoding="utf-8")

    def test_publishing_cut_preserves_all_five_covers_and_clocks(self):
        self._matched_cards_js("""
const before=held(false),after=held(true);
assert.equal(before.length,5);assert.equal(after.length,5);
for(let i=0;i<5;i++){
    const a=before[i],b=after[i];
    assert.equal(a.key,'abcde'[i]);assert.equal(b.key,a.key);
    assert.equal(a.seconds,8);assert.equal(a.seconds,b.seconds);
    assert.equal(a.shown,1);assert.equal(b.shown,1);
    for(let j=0;j<4;j++){
        const [x,y]=a.points[j],[x2,y2]=b.points[j];
        assert.ok(Math.hypot(x-x2,y-y2)<1e-6, [i,j,x,y,x2,y2]);
        assert.ok(x>15&&x<1065&&y>560&&y<975,[i,j,x,y]);
    }
}
for(let n=0;n<=102;n++){
    const t=n/60,cards=held(true,t);
    assert.deepEqual(cards,held(true,t));assert.equal(cards.length,5);
    let center=0,bottomRight=0;
    cards.forEach(c=>{
        assert.ok(Math.abs(c.seconds-(8+t))<1e-6);
        const x=c.points.reduce((sum,p)=>p[0]+sum,0)/4;
        assert.ok(x>center&&x<1080,[n,x,center]);
        assert.ok(c.points.every(([a,b])=>a>14&&a<1066&&b>220&&b<970),[n,c.key]);
        assert.ok(c.points[2][0]>bottomRight,[n,c.key]);
        bottomRight=c.points[3][0];
        center=x;
    });
}
""")

    def test_deck_handoff_leaves_other_sequences_alone(self):
        self._matched_cards_js("""
assert.equal(relayDeck(0),true);
assert.equal(relayDeck(1),false);
const f=shots[0],p=shots[1];
for(const [obj,patch] of [
 [f,{items:f.items.slice(0,4)}],[f,{lead:0}],[f,{landFrame:null}],[p,{landFrame:null}],
 [p,{label:'other'}],[p,{media:'b'}],[p,{trim:9}],[p,{kind:'spread'}],
 [D,{full:[]}],[D,{full:[[0,242]]}],[D,{end:8.5}],[f,{frame:131,trim:8-49/30}]
]){
    const old={...obj};
    Object.assign(obj,patch);assert.equal(relayDeck(0),false);
    Object.keys(obj).forEach(k=>delete obj[k]);Object.assign(obj,old);
    assert.equal(relayDeck(0),true);
}
""")

    def test_fan_preserves_the_center_and_each_edge_length(self):
        self._motion_js("objects.js","fanInsert","", """
const verts=[[-207,-312,0],[207,-312,0],[-207,312,0],[207,312,0]];
const sample=(i,q,fan,back=true)=>fanInsert(verts,i,q,back,fan);
for(const fan of [true,.62,.97,1]){
    assert.equal(sample(2,.919,fan),verts);
    assert.equal(sample(0,.929,fan,false),verts);
    for(const k of [0,1]){
        const view=sample(k,.906,fan);
        assert.deepEqual(view,sample(k,.906,fan));
        assert.notDeepEqual(view,verts);
        for(let i=0;i<4;i++)for(let j=i+1;j<4;j++)
            assert.ok(Math.abs(Math.hypot(...rsub(view[i],view[j]))-
                               Math.hypot(...rsub(verts[i],verts[j])))<1e-6);
    }
}
assert.equal(sample(0,.43,true),verts);
assert.equal(sample(0,.95,false),verts);
assert.equal(sample(1,.97,0),verts);
assert.deepEqual(sample(0,.787,.75),sample(0,.993,.75));
assert.notDeepEqual(sample(1,.83,true),sample(1,.955,true));
for (const bad of ["true",NaN,-.01,1.01,{},null])assert.throws(()=>sample(0,.96,bad),/carryFan/);
""")

    def test_page_light_is_limited_to_the_surface(self):
        if not shutil.which("node"):self.skipTest("Node unavailable")
        context="""
const assert=require("node:assert/strict");
const canvas={},state=fn=>{const s={...c};try{fn()}finally{Object.assign(c,s)}};
let n=0;
const c={canvas,filter:"blur(3px)",shadowColor:"gold",globalAlpha:.5,globalCompositeOperation:"source-over",
         resetTransform(){},fillRect(x,y,w,h){
           assert.deepEqual([x,y,w,h],[0,0,72,64]);
           assert.equal(this.filter,"none");assert.equal(this.shadowColor,"transparent");
           assert.equal(this.globalCompositeOperation,"source-atop");
           assert.equal(this.globalAlpha,16/255);n++
         }};
"""
        checks="""
assert.throws(()=>lightPage(),/buffer/);
c.canvas={width:72,height:64};
assert.throws(()=>lightPage('unknown'),/paper or fine/);
lightPage();assert.equal(n,1);assert.equal(c.filter,"blur(3px)");
assert.equal(c.globalAlpha,.5);assert.equal(c.globalCompositeOperation,"source-over");
assert.equal(c.shadowColor,"gold");
const fixed=(name,w,h,fn)=>fn(),cut=(x,y,w,h,r,fn)=>fn();
c.drawImage=()=>{};
texture('raw',null,0,0,72,64,72,64);assert.equal(n,1);
texture('lit',null,0,0,72,64,72,64,0,null,'paper');assert.equal(n,2);
"""
        subprocess.run(["node"],input=context+(Path(__file__).parent/'surfaces.js').read_text(encoding="utf8")+checks,
                       encoding="utf8",check=True)

    def test_fine_page_preserves_dark_steps_and_alpha(self):
        if not shutil.which("node"):self.skipTest("Node unavailable")
        code=(Path(__file__).parent/'surfaces.js').read_text(encoding="utf8")
        checks="""
const assert=require("node:assert/strict");
const canvas={},pixels=new Uint8ClampedArray([255,230,207,255,16,32,58,128,43,218,254,0]);
let n=0;
const c={canvas:{width:3,height:1},getImageData:()=>({data:pixels}),
  putImageData(frame,x,y){assert.equal(frame.data,pixels);assert.deepEqual([x,y],[0,0]);n++}};
lightPage("fine");
assert.equal(n,1);assert.equal(pixels[0],239);assert.ok(pixels[1]-pixels[2]>23);
assert.deepEqual(Array.from(pixels.slice(3)),[255,16,32,58,128,43,218,254,0]);
for(let i=0;i<256;i++){
  if(i<=58)assert.equal(pageInkCurve[i],i);
  if(i>0)assert.ok(pageInkCurve[i]>=pageInkCurve[i-1]);
}
"""
        subprocess.run(["node"],input=code+checks,encoding="utf8",check=True)

    def test_reel_plan(self):
        lines=["Here are *five* simple","ways to test","the on\nscreen *captions.*","Read *each* one","as it appears."]
        phrases=[dict(start=7,offset=-1)]
        rows=prism.reel_plan(lines,WORDS,phrases,DURATION,[[32,55]])
        self.assertEqual([0,4,7,11,14],[r["start"] for r in rows])
        self.assertEqual(dict(start=7,end=10,select=10,wrap=9,offset=-1),rows[2])
        self.assertEqual([2,-1,10,12,-1],[r["select"] for r in rows])
        self.assertEqual(phrases,[dict(start=7,offset=-1)])
        compound=[dict(text="Trial Reels",start=0,end=.75),dict(text="work.",start=.9,end=1.2)]
        self.assertEqual(0,prism.reel_plan(["*Trial Reels* work."],compound,[],1.3,[])[0]["select"])
        with self.assertRaises(ValueError):
            prism.reel_plan(["*Trial* Reels work."],compound,[],1.3,[])

    def test_reel_plan_bad_edits(self):
        lines=["Here are five simple","ways to test","the on screen captions.","Read each one","as it appears."]
        for bad in ["Here are more simple","Here are *fi*ve simple","here are five simple",
                    "*Here* are *five* simple","Here\nare five\nsimple","Here  are five simple",
                    "Here ar\ne five simple","Here are five simple ","Here are *five simple*",
                    "Here are five simple*","*",None,[],{},6,""]:
            with self.subTest(line=bad),self.assertRaises(ValueError):
                prism.reel_plan([bad]+lines[1:],WORDS,[],DURATION,[])
        for case,offsets,cuts in [(lines[:-1],[],[]),(lines+["Extra"],[],[]),
                (["Here","are five simple"]+lines[1:],[],[]),(lines,[dict(start=3,offset=1)],[]),
                (lines,[],[[32,58]]),(lines,[dict(start=4,offset=-22)],[]),([],[],[])]:
            with self.assertRaises(ValueError):
                prism.reel_plan(case,WORDS,offsets,DURATION,cuts)

    def test_new_project_captions(self):
        from inspect import signature
        self.assertEqual(signature(new.start).parameters["mode"].default,"reel")
        self.assertEqual(signature(new.story_plan).parameters["mode"].default,"reel")
        self.assertEqual(new.make_plan(WORDS,DURATION,"reel")["captionMode"],"reel")

    def test_route(self):
        cfg=editor_config.resolve('short',look='prism')
        self.assertEqual(('ivory','prism','split',False),(cfg['template'],cfg['style'],cfg['bottom'],cfg['allow_full_face']))
        self.assertEqual('editorial',editor_config.style_for('charcoal'))
        self.assertEqual('sky',editor_config.style_for('sky'))
        self.assertEqual('blueprint',editor_config.style_for('blueprint'))
        self.assertIn('prism',editor_config.looks())
        with self.assertRaises(ValueError):
            editor_config.resolve('short',look='prism',bottom='popout')

    def test_words(self):
        prism.check_words(WORDS,DURATION)
        for words in ([],WORDS[::-1],WORDS+[dict(text='bad',start=5.1,end=5.2)],
                      [dict(text='',start=.1,end=.2)],[dict(text='nan',start=float('nan'),end=.2)]):
            with self.assertRaises(ValueError):
                prism.check_words(words,DURATION)
        rows=prism.chunks(WORDS)
        self.assertEqual(list(range(len(WORDS))),[i for r in rows for i in range(r['start'],r['end']+1)])
        self.assertEqual(prism.chunks(WORDS,[4,len(WORDS)-1],[4],[3])[0],
                        dict(start=0,end=4,select=4,wrap=3))
        for stops,a,b in (([3],[],[]),([1,1,16],[],[]),([16],[1,2],[]),([16],[],[0]),([16],[True],[])):
            with self.assertRaises(ValueError):
                prism.chunks(WORDS,stops,a,b)

    def test_camera(self):
        for intervals in ([],[(0,1),(2,3)],[(1,150)]):
            prism.validate_beats(Spec(BEATS=[0,1.5],FULL=intervals,END=DURATION))
        for intervals in ([(0,150)],[(45,61),(60,80)],[(9,4)],[(0,0)],[(1,1.5)],[(-1,1)],[(0,151)]):
            with self.assertRaises(ValueError):
                prism.validate_beats(Spec(BEATS=[0,1.5],FULL=intervals,END=DURATION))
        for times in ([],[.01,.7],[1,2],[0,.008],[0,2,1],[0,5]):
            with self.assertRaises(ValueError):
                prism.validate_beats(Spec(BEATS=times,FULL=[],END=DURATION))

    def test_plan(self):
        for mode in ('phrase','kinetic'):
            plan=new.make_plan(WORDS,DURATION,mode)
            self.assertEqual(0,plan['scenes'][0]['frame'])
            prism.validate_recipe(plan, WORDS, DURATION)
            for shot in (dict(frame=0,kind='guide'),dict(frame=0,kind='speech',first=-1,last=1),
                         dict(frame=1,kind='note'),dict(frame=0,kind='demo',media='missing'),
                         dict(frame=0,kind='terminal'),dict(frame=0,kind='count',count=1,cols=1,title='X')):
                with self.assertRaises(ValueError):
                    prism.validate_recipe(dict(plan,scenes=[shot]),WORDS,DURATION)

    def test_pin_accent(self):
        plan=dict(new.make_plan(WORDS,DURATION,"phrase"))
        shot=dict(frame=0,kind="pin",title="Source",body="Notes",result="Saved")
        for color in ("#892fec","#ffB975","#000000"):
            prism.validate_recipe(dict(plan,scenes=[dict(shot,accent=color)]),WORDS,DURATION)
        for color in ("898989","red",9,"#88119Q",None,False):
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[dict(shot,accent=color)]),WORDS,DURATION)

    def test_pin_save_reveal(self):
        plan=dict(new.make_plan(WORDS,DURATION,"phrase"),images=dict(page="page.png"))
        pin=dict(frame=0,kind="pin",title="Source",body="Prepared excerpt",result="Selected")
        save=dict(frame=0,kind="save",title="Notes",file="review.md",finish="alloy",lock=True)
        slide=dict(frame=0,kind="reveal",title="PC",media="page",body="Memory",result="21 GB")
        for good in (pin,save,dict(save,lock=False),slide,dict(slide,transition="scatter",folds=True),
                     dict(pin,media="page",body="")):
            prism.validate_recipe(dict(plan,scenes=[good]),WORDS,DURATION)
        for bad in (dict(save,file=""),dict(save,lock=1),dict(pin,lock=True),dict(pin,result=""),
                    dict(pin,media="page"),dict(slide,body=""),dict(slide,media=[]),
                    dict(slide,transition="scatter",folds=1),dict(slide,folds=True)):
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[bad]),WORDS,DURATION)

    def test_description_strip(self):
        plan=dict(new.make_plan(WORDS,DURATION,"phrase"),images=dict(page="page.png"))
        guide=dict(frame=0,kind="guide",title="Set up",sub="Notes",images=["page"]*3)
        for name in ("Content OS workflow","Full guide"):
            prism.validate_recipe(dict(plan,scenes=[dict(guide,description=name)]),WORDS,DURATION)
        for name in ("",32,"A"*29,"two\nlines",False):
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[dict(guide,description=name)]),WORDS,DURATION)
        with self.assertRaises(ValueError):
            prism.validate_recipe(dict(plan,scenes=[dict(frame=0,kind="terminal",title="Notes",body="a",description="guide")]),WORDS,DURATION)

    def test_guide_link_cue(self):
        row=dict(kind="guide",title="Demo",sub="Guide",images=["a"]*3,
                 rush=True,point=True,labels=["record","publish","edit"],reveals=["a"]*3,
                 landOn="the",description="Setup",descriptionOn="read")
        def plan(**extra):
            return new.story_plan(dict(images={"a":"a.png"},scenes=[dict(row,**extra)]),WORDS,DURATION)
        shot=plan()["scenes"][0]
        self.assertEqual(shot["landFrame"],new.first_frame(WORDS[7]))
        self.assertEqual(shot["descriptionFrame"],new.first_frame(WORDS[11]))
        self.assertEqual(shot,plan(descriptionOn=11)["scenes"][0])
        for invalid in [dict(descriptionOn="Here"),dict(description=""),dict(descriptionFrame=88),
                        dict(descriptionOn="missing"),dict(descriptionOn=True)]:
            with self.subTest(extra=invalid),self.assertRaises(ValueError):
                plan(**invalid)
        for cue in (16,132,"67",True):
            with self.subTest(cue=cue),self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan(),scenes=[dict(shot,descriptionFrame=cue)]),WORDS,DURATION)
        for cue in (17,131):
            prism.validate_recipe(dict(plan(),scenes=[dict(shot,descriptionFrame=cue)]),WORDS,DURATION)

    def test_billow_rush_and_pair(self):
        plan=dict(new.make_plan(WORDS,DURATION,"phrase"),images=dict(page="page.png"))
        cloud=dict(frame=0,kind="terminal",title="Check",transition="scatter",billow=True,body="tmp")
        jacket=dict(frame=0,kind="guide",title="Test Guide",sub="Notes",rush=True,images=["page"]*3)
        field=dict(frame=0,kind="swarm",title="Time",cols=40,count=3960,unit="cells",pair=True)
        for shot in (cloud,dict(cloud,folds=True),jacket,field,dict(field,cols=2,count=5)):
            prism.validate_recipe(dict(plan,scenes=[shot]),WORDS,DURATION)
        for shot in (dict(cloud,billow=1),dict(cloud,folds=False),dict(cloud,transition="cut"),
                     dict(jacket,quick=False),dict(jacket,rush="true"),dict(cloud,rush=False),
                     dict(field,cols=41),dict(field,count=3920),dict(jacket,pair=True),
                     dict(field,pair=1)):
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[shot]),WORDS,DURATION)

    def test_handoff_and_swarm(self):
        plan=new.make_plan(WORDS,DURATION,"phrase")
        hand=dict(frame=0,kind="handoff",title="Claude",file="spec.md",receivers=["Codex","Review"])
        swarm=dict(frame=0,kind="swarm",title="Uptime",cols=44,count=1320,unit="minutes",chip="1 min")
        for shot in [hand,dict(hand,receivers=["One"]),swarm,dict(swarm,count=78)]:
            prism.validate_recipe(dict(plan,scenes=[shot]),WORDS,DURATION)
        for shot in [dict(hand,file=""),dict(hand,receivers=[]),dict(hand,receivers=[4]),
                     dict(hand,receivers=["X","Y","Z"]),dict(swarm,cols=1),
                     dict(swarm,count=44),dict(swarm,count=9999),dict(swarm,chip=False)]:
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[shot]),WORDS,DURATION)

    def test_laptop_and_split_document(self):
        plain=dict(frame=0,kind="laptop",media="m")
        hand=dict(frame=0,kind="handoff",title="Opus 1",receivers=["Opus 2"],file="plan.md")
        data=dict(images=dict(m="mock.png"))
        def validate(shot):
            prism.validate_recipe(dict(data,scenes=[shot]),WORDS,DURATION)
        for v in ["graphite","alloy"]:validate(dict(plain,finish=v))
        for v in [[1,2],[4,3],[8,8]]:validate(dict(hand,pieces=v))
        validate(dict(hand,hinge=True))
        validate(dict(hand,pieces=[6,2],hinge=True))
        validate(dict(hand,pieces=[4,3],hinge=False))
        for v in [dict(hand,hinge=1),dict(hand,hinge=None),dict(plain,hinge=True)]:
            with self.assertRaises(ValueError):validate(v)
        for v in [None,[],[2,1,2],[1,1],[2,0],[1,False],[-1,3],[8,9],[3,"4"]]:
            with self.assertRaises(ValueError):validate(dict(hand,pieces=v))
        for shot in [dict(plain,finish="brown"),dict(plain,pieces=[1,2]),dict(hand,finish="graphite")]:
            with self.assertRaises(ValueError):validate(shot)

    def test_fast_clauses(self):
        clip=[dict(text=t,start=v,end=v+.078) for t,v in zip(
            ["It","has","almost","five","thousand","stars,","then","the","call","starts."],
            [0,.08,.16,.54,.84,1.2,1.48,1.76,1.91,2.3])]
        plan=new.make_plan(clip,2.85,"phrase")
        self.assertEqual(plan['stops'][-1],9)
        times=[0]+[new.first_frame(clip[i+1]) for i in plan['stops'][:-1]]+[86]
        self.assertGreaterEqual(min(b-a for a,b in zip(times,times[1:])),19)
        self.assertEqual(new.first_frame(dict(start=.8,cue=.72)),21)
        self.assertEqual(new.suggest_stops([],0,0),[])

    def test_camera_clock(self):
        import check_render
        clock=check_render.camera_index
        self.assertEqual([clock(i,60) for i in range(12)], [0,0,1,1,2,2,3,3,4,4,5,5])
        self.assertEqual([clock(i,30) for i in range(12)], list(range(12)))
        for invalid in (0, 15, 50, 90, None, True, 60., '30'):
            with self.subTest(rate=invalid),self.assertRaises(ValueError):
                clock(0,invalid)
        for bad in (-1, .5, True, '4'):
            with self.subTest(frame=bad),self.assertRaises(ValueError):
                clock(bad,60)

    def test_calendar_arrivals(self):
        if not shutil.which('node'):self.skipTest("Node unavailable")
        def src(name):return (prism.HERE/(name+".js")).read_text(encoding='utf-8')
        def take(s,a,b):
            first=s.index(a)
            return s[first:s.index(b,first+len(a))]
        units=[take(src("stage"),"const PI=","const at=i=>"),
               "const cache=new Map();",
               take(src("surfaces"),"function pathPoint(","\nfunction "),
               take(src("physical"),"function tileWave(","\nfunction ")]
        tests="""
const assert=require('node:assert/strict');
for(const [c,r,n,step,seq,peel] of [[7,7,48,94,false,true],[4,3,12,173,true,false]]){
  const at=t=>tileWave(c,r,n,step,t,0,0,.876,peel,seq,peel);
  const end=at(1);
  assert.equal(end.parked,n);
  assert.equal(new Set(end.items.map(a=>a.j)).size,n);
  const bySeat=end.items.slice().sort((a,b)=>a.j-b.j);
  for(const {j,x,y,u,angle,tilt} of bySeat){
    assert.equal(u,1);
    assert.ok(Math.hypot(x-step*(j%c),y-step*Math.floor(j/c))<.002);
    assert.ok(Math.abs(angle)+Math.abs(tilt)<.002);
  }
  if(seq)for(let i=1;i<n;i++)assert.ok(bySeat[i].arrival>bySeat[i-1].arrival);
  let prev=0,largest=0;
  for(let i=0;i<=29;i++){
    const {parked,items}=at(i/29);
    assert.equal(parked,items.filter(p=>p.u===1).length);
    assert.ok(parked>=prev);
    largest=Math.max(largest,parked-prev);
    prev=parked;
  }
  if(peel)assert.ok(largest<=3);
  assert.deepEqual(at(.391),at(.391));
  assert.deepEqual(at(1),end);
}
"""
        subprocess.run(['node'],input='\n'.join(units)+tests,encoding='utf8',check=True)

    def test_saved_camera_region(self):
        self.assertEqual(prism.camera_region([936,800,72,0]),'crop=936:800:72:0')
        for region in ([936,800,-2,0],[936,800,162,0],[937,800,72,0],["936",800,72,0],None,[],[0,0,0,0]):
            with self.subTest(region=region),self.assertRaises(ValueError):
                prism.camera_region(region)

    def test_phrases_from_story(self):
        words=[dict(w) for w in WORDS]
        words[2]['text']='five ways'
        story=dict(scenes=[dict(kind='terminal',title='A',body='B',
            full=False,phrases=['Here are five ways simple','ways to test the on screen captions.',
                               ]),dict(kind='terminal',title='C',body='D',on=11,full=True,phrases=['Read each one\nas it appears.'])])
        plan=new.story_plan(story,words,DURATION)
        self.assertEqual(plan['stops'],[3,10,16])
        self.assertEqual(plan['breaks'],[14])
        self.assertEqual(words[2]['text'],'five ways')
        row=story['scenes'][0]
        story['scenes'][1]['full']=False
        with self.assertRaises(ValueError):new.story_plan(story,words,DURATION)
        story['scenes'][1]['full']=True
        for bad in (['Here are five'],['Here are five ways simple'],['Here are five ways simple','','test'],[]):
            row['phrases']=bad
            with self.assertRaises(ValueError):new.story_plan(story,words,DURATION)

    def test_multi_media_recipes(self):
        pairs=[['a',1],['b',2]]
        groups=[
          ('total',dict(items=pairs),{'items':[['a',5],['bad',8]]}),
          ('rank',dict(items=pairs,badges=['clip','a'],chosen=1),{'limit':1}),
          ('scan',dict(items=['a','b','a'],chosen=1,label='A',result='Follow',amount='12'),{'chosen':3}),
          ('draft',dict(items=['A','B'],chosen=0,body='One\nTwo',result='Ideas'),{'body':'One\nTwo\nThree\nFour'}),
          ('fan',dict(items=[['a','A'],['clip','Demo']],result='Alternatives'),{'lead':-1}),
          ('timeline',dict(media='clip',output='a',steps=['Cut','Add','Sync'],wave=[.5]*36),{'wave':[1.1]*36}),
          ('publish',dict(media='clip',icon='b',trigger='WORD',body='Use WORD',file='A',result='Link'),{'trigger':'missing'}),
          ('spread',dict(media='clip',icons=['a','b','a'],names=['A','B','C']),{'icons':['a','b','clip']}),
          ('write',dict(media='clip',items=[['A','One'],['B','Two']]),{'items':[['A','One']]}),
        ]
        for kind,params,bad in groups:
            with self.subTest(kind=kind):
                one=dict(kind=kind,title='Test',**params)
                story=dict(scenes=[one],images={'a':'p.svg','b':'q.png'},clips={'clip':['c.mp4',24,360]})
                self.assertEqual(new.story_plan(story,WORDS,DURATION)['scenes'][0]['kind'],kind)
                one.update(bad)
                with self.assertRaises(ValueError):new.story_plan(story,WORDS,DURATION)

    def test_feed_network(self):
        story=dict(images={"a":"a.svg","b":"b.svg","c":"c.svg"},clips={"post":["clip.mp4",24,400]},
                   scenes=[dict(kind="spread",media="post",title="Main feed",icons=["a","b","c"],
                           names=["A","B","C"],network=True)])
        for active in (False,True):
            story["scenes"][0]["network"]=active
            self.assertIs(new.story_plan(story,WORDS,DURATION)["scenes"][0]["network"],active)
        for bad in ("true",2,None):
            story["scenes"][0]["network"]=bad
            with self.assertRaisesRegex(ValueError,"network"):
                new.story_plan(story,WORDS,DURATION)
        story["scenes"]=[dict(kind="note",title="One",body="A",network=True)]
        with self.assertRaisesRegex(ValueError,"network"):
            new.story_plan(story,WORDS,DURATION)

    def test_recorder_to_picture_edit(self):
        data=dict(images={"picture":"p.png"},clips={"clip":["clip.mp4",30,850]})
        row=dict(kind="timeline",title="Editor",media="clip",output="clip",monitor="picture",
                 command="/edit",file="Recording.mp4",wave=[.8]*20,steps=["Cut","Show","Caption"],
                 fullUntil=4)
        def build(shot):
            return new.story_plan(dict(**data,scenes=[shot]),WORDS,DURATION)
        valid=build(row)
        self.assertEqual(valid["scenes"][0]["command"],"/edit")
        self.assertEqual(valid["full"][0][0],0)
        for key in ("monitor","file","output","fullUntil"):
            with self.assertRaises(ValueError):build({k:v for k,v in row.items() if k!=key})
        for bad in [dict(command="x"*55),dict(command=1),dict(file="a\nb"),dict(monitor="unknown")]:
            with self.assertRaises(ValueError):build({**row,**bad})

    def test_evidence_labels(self):
        def plan(row):
            story=dict(scenes=[row],images={'a':'p.svg','b':'q.png'},clips={'clip':['s.mp4',24,360]})
            return new.story_plan(story,WORDS,DURATION)
        r=dict(kind="rank",title="Scores",items=[["A",7],["B",16]],chosen=1,
               parts=[["Signal",10],["Fit",3],["Urgency",3]])
        h=dict(kind="guide",title="Guide",sub="Set up",images=['a','b','a'],
               reveals=["clip","a","b"],labels=["First","Second","Last"])
        s=dict(kind="spread",title="Feed",media="clip",icons=["a","b","a"],
               names=["A","B","C"],label="Name",outcome="On feed")
        intro=dict(kind='total',title='Audience',items=[['a',12],['b',8]],promise="One take. Five edits.")
        dated=dict(kind="handoff",title="Earlier example",context="Dec 10",file="Outline",receivers=["Editor"])
        for good in (r,h,s,intro,dated):
            self.assertEqual(plan(good)["scenes"][0]["kind"],good["kind"])
        for bad in (dict(r,chosen=0),dict(r,parts=[["A",16]]),dict(r,result="Full"),dict(r,parts=[["A",True],["B",15]]),
                    dict(h,labels=["one","two"]),dict(h,reveals=[]),dict(s,outcome=""),dict(s,label=3),dict(h,parts=[]),
                    dict(intro,promise=''),dict(s,promise='Wrong'),dict(dated,context=14),dict(intro,context='Wrong')):
            with self.assertRaises(ValueError):plan(bad)

    def test_story(self):
        rows=[
            dict(kind='terminal',title='Plan',body='First',select='five'),
            dict(on='ways to',kind='compare',title='Examples',count=12,cols=3,before=3,after=6,full=True),
            dict(on=7,kind='extract',media='cover',mark=[80,57,320,161],full=True),
            dict(on='Read each one',kind='guide',title='Setup',sub='Guide',select='Read',
                 images=['cover','cover','cover'],reveals=['cover','demo','cover'])]
        data=dict(images={'cover':'shot.png'}, clips={'demo':['demo.mp4',20,800]},scenes=rows)
        plan=new.story_plan(data,WORDS,DURATION)
        self.assertEqual(plan["accents"],[2,11])
        self.assertEqual([r['frame'] for r in plan["scenes"]],[0,32,56,88])
        self.assertEqual(plan["full"],[[32,88]])
        self.assertTrue({3,6,10}.issubset(plan['stops']))
        self.assertNotIn('frame',rows[0])
        self.assertTrue(rows[1]["full"])
        self.assertEqual(10,new.cue_index('captions',WORDS))
        for cue in ('first',-1,88,False,' '):
            with self.assertRaises(ValueError):new.cue_index(cue,WORDS)
        with self.assertRaises(ValueError):new.cue_index('one',WORDS+WORDS)
        with self.assertRaises(ValueError):
            new.story_plan(dict(data,scenes=[dict(rows[0],full=True)]),WORDS,DURATION)
        with self.assertRaises(ValueError):
            new.story_plan(dict(data,scenes=[rows[0],rows[2],rows[1]]),WORDS,DURATION)
        with self.assertRaises(ValueError):
            new.story_plan(dict(data,scenes=[dict(rows[0],select='five simple')]),WORDS,DURATION)
        with TemporaryDirectory() as name:
            source=Path(name)/'story.json'
            with self.assertRaises(ValueError):new.story_files(plan,source)
            folder=source.parent/'media'
            folder.mkdir()
            (folder/'shot.png').touch()
            (folder/'demo.mp4').touch()
            self.assertEqual(set(new.story_files(plan,source)),{'shot.png','demo.mp4'})

    def test_story_inputs(self):
        good=dict(frame=0,kind='extract',media='p',crop=[20,10,84,92],mark=[31,33,67,21],exposure=[3,144])
        data=dict(images=dict(p='s.png'),scenes=[good])
        prism.validate_recipe(data,WORDS,DURATION)
        for wrong in (dict(mark=[10,1,10,10]),dict(mark=[]),dict(exposure=[2,100]),
                      dict(exposure=[3,-1]),dict(exposure=[25,132]),dict(quick=0)):
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(data,scenes=[dict(good,**wrong)]),WORDS,DURATION)
        for bad in (dict(full=[[1,0]]),dict(full=[[1]]),dict(images={'p':'../s.png'}),
                    dict(clips={'q':['x.mp4',12,329]}),dict(clips={'q':'x.mp4'})):
            with self.assertRaises(ValueError):prism.validate_recipe(dict(data,**bad),WORDS,DURATION)

    def test_full_screen_within_scene(self):
        row = dict(kind="heading", fullFrom="ways to", phrases=["Here are five simple","ways to test", "the on screen captions."])
        second = dict(kind="detail", on=11, fullUntil=14, phrases=["Read each one","as it appears."])
        story=dict(scenes=[row,second],captionOffsets={"4":-2,"14":1})
        plan=new.story_plan(story,WORDS,DURATION)
        self.assertEqual(plan["full"],[[30,new.first_frame(WORDS[14])+1]])
        self.assertEqual(plan["stops"],[3,6,10,13,16])
        self.assertNotIn("fullFrom",plan["scenes"][0])
        self.assertEqual(plan["scenes"][1]["frame"],new.first_frame(WORDS[11]))
        window = new.story_plan(dict(scenes=[dict(kind="heading", fullFrom=4, fullUntil=14)]),WORDS,DURATION)
        self.assertEqual(window["full"],[[new.first_frame(WORDS[4]),new.first_frame(WORDS[14])]])
        self.assertTrue({3,13}.issubset(set(window["stops"])))
        for bad in ({"full":True},{"fullFrom":5},{"fullUntil":2},{"fullFrom":4,"fullUntil":4},
                    {"fullFrom":"Read each one"},{"fullUntil":None},{"fullFrom":True},
                    {"phrases":["Here are five simple ways","to test the on screen captions."]}):
            with self.assertRaises(ValueError):
                new.story_plan(dict(scenes=[dict(row,**bad),second]),WORDS,DURATION)
        bad=dict(row,phrases=["Here are\nfive simple","ways to test","the on screen captions."])
        with self.assertRaises(ValueError):
            new.story_plan(dict(scenes=[bad,second]),WORDS,DURATION)
        good=dict(row,phrases=["Here are five simple","ways to\ntest","the on screen captions."])
        self.assertEqual(new.story_plan(dict(scenes=[good,second]),WORDS,DURATION)["breaks"],[6])

    def test_phone_reel_switch(self):
        data = dict(scenes=[dict(kind="heading",select=1),dict(kind="detail",on=4,full=True),
                            dict(kind="closing",on=11,select=12)],captionOffsets={"4":-2,"11":3})
        original = new.story_plan(data, WORDS, DURATION)
        self.assertEqual(original["accents"], [1,12])
        for mode in ("reel","phone","reserve","phrase"):
            p = new.story_plan(dict(data,captionMode=mode), WORDS, DURATION)
            self.assertEqual(p, dict(original,captionMode=mode))
            prism.validate_recipe(p, WORDS, DURATION)
        for mode in ("", None, False, "pharse", ["phone"], "kinetic"):
            with self.assertRaises(ValueError):
                new.story_plan(dict(data,captionMode=mode), WORDS, DURATION)

    def test_story_offsets(self):
        data=dict(scenes=[dict(kind="heading"),dict(kind="detail",on=4,full=True),
                          dict(kind="closing",on=11)],captionOffsets={"4":-2,"11":3})
        plan=new.story_plan(data,WORDS,DURATION)
        self.assertEqual(plan["full"],[[30,91]])
        self.assertEqual([row["frame"] for row in plan["scenes"]],[0,30,91])
        self.assertEqual(prism.caption_offsets(plan),{4:-2,11:3})
        for wrong in ({"0":0},{"11":True},{"4":3.5},{"04":0},{4:0},{"4":-58},
                      {"100":1},{"4":88},{"xx":1},{"01":2},[],None):
            with self.assertRaises(ValueError):
                new.story_plan(dict(data,captionOffsets=wrong),WORDS,DURATION)
        with self.assertRaises(ValueError):
            new.story_plan(dict(data,captionMode="kinetic"),WORDS,DURATION)
        with self.assertRaises(ValueError):
            prism.validate_recipe(dict(plan,captionOffsets={"1":-3}),WORDS,DURATION)
        self.assertEqual(prism.caption_offsets({}),{})

    def test_custom_motion(self):
        if not shutil.which('node'):self.skipTest("Node unavailable")
        script=(prism.HERE/"starter/scenes.js").read_text(encoding='utf-8')
        before="""
const assert=require('node:assert/strict');
const D={end:3,content:[{frame:0,kind:'article'},{frame:30,kind:'tally'}]};
const norm=(t,a,b)=>(t-a)/(b-a);
let customExposure,customShot;
"""
        tests="""
assert.throws(()=>showPlate(0,.4),/article/);
customShot=(row,i,t,u,a,b)=>[row.kind,i,t,u,a,b];
assert.deepEqual(showPlate(1,1.5),['tally',1,1.5,.25,1,3]);
assert.deepEqual(shutter(1),[1,0]);
customExposure=(t,u,i,row)=>i===1&&row.kind==='tally'&&u===.5?[9,131]:null;
assert.deepEqual(shutter(1.5),[9,131]);
assert.deepEqual(shutter(.5),[1,0]);
for(const test of [[0,0],[2,139],[25,33],['3',14],[5,NaN],[1,361],[5],false,{}]){
  customExposure=()=>test;
  assert.throws(()=>shutter(1.5),/Invalid custom exposure/);
}
D.content[1].exposure=[3,36];
assert.deepEqual(shutter(1.5),[3,36]);
"""
        subprocess.run(['node'],input=before+script+tests,encoding='utf8',check=True)

    def test_type_display(self):
        s=Spec(CAPTION_MODE='phrase',STOPS=[4,8,16],END=DURATION,CAPTION_OFFSETS={5:-2},
               PUNCTUATION={0:'here,'})
        changed,ph=prism.caption_plan(s,WORDS)
        self.assertEqual(changed[0]["text"],"here,")
        self.assertEqual(WORDS[0]["text"],"Here")
        self.assertEqual(ph[1]["offset"],-2)
        s.PUNCTUATION={0:"Where"}
        with self.assertRaises(ValueError):prism.caption_plan(s,WORDS)
        s.PUNCTUATION={}
        for offsets in ({4:1},{5:-45},{5:2.2},{0:1}):
            s.CAPTION_OFFSETS=offsets
            with self.assertRaises(ValueError):prism.caption_plan(s,WORDS)

    def test_consecutive_words(self):
        words=[dict(text="ready",start=0.,end=.53),dict(text="to",start=.61,end=.61),
               dict(text="go",start=.61,end=.97)]
        edited,_=prism.caption_plan(Spec(END=1.),words)
        self.assertAlmostEqual(.53,edited[1]["cue"])
        self.assertEqual(.61,edited[1]["start"])
        self.assertNotIn("cue",words[1])

    def test_live_examples(self):
        def plan(row):
            story=dict(scenes=[row],images={'a':'a.png','b':'b.png'},clips={'c':['one.mp4',24,320]})
            return new.story_plan(story,WORDS,DURATION)
        total=dict(kind='total',title='Audience',items=[['a',8],['b',5]],covers=['a','b','c'])
        scan=dict(kind='scan',title='Posts',items=['a','b','a'],label='Test',
                  amount='12K',chosen=0,result='7× usual',comparison=['Usual','Selected',7.1])
        draft=dict(kind='draft',title='Ideas',items=['One','Two'],chosen=1,result='List',
                   body='Plan',examples=[dict(media='c',trim=1,crop=[0,.07,.98,.43])])
        timer=dict(kind='rank',title='Views',items=[[str(i),i] for i in range(4)],
                   badges=['a','b','c','a'],chosen=3,checkAfter=24)
        matches=dict(scan,matches=dict(topic="Video",indices=[0,2]))
        monitor=dict(kind='timeline',title='Edit',media='b',monitor='c',wave=[.1]*32)
        for good in (total,scan,draft,timer,matches,monitor):
            self.assertEqual(plan(good)['scenes'][0]['kind'],good['kind'])
        for bad in (dict(monitor,monitor='missing'),dict(monitor,monitor=17),
                    dict(total,monitor='a'),dict(total,covers=['a']),dict(total,covers=['a','missing']),
                    dict(scan,comparison=['Usual','Selected',float('nan')]),
                    dict(scan,comparison=['A','B',True]),dict(scan,comparison=['X','Y']),
                    dict(draft,examples=[dict(media='c',crop=[0,0,0,1])]),
                    dict(draft,examples=[dict(media='a',crop=[.7,.2,.8,.6])]),
                    dict(draft,examples=[dict(media='g')]),dict(draft,examples=[]),
                    dict(timer,chosen=0),dict(timer,checkAfter=0),dict(timer,checkAfter=True),
                    dict(timer,checkAfter=100),dict(scan,checkAfter=24),
                    dict(matches,chosen=1),dict(matches,matches=dict(topic='Topic',indices=[0,0])),
                    dict(matches,matches=dict(topic='Topic',indices=[0,3])),dict(matches,matches=[])):
            with self.assertRaises(ValueError):plan(bad)

    def test_zero_length_connectors(self):
        rows=[dict(start=0,end=.1,text="if"),dict(start=.1,end=.1,text="you"),
              dict(start=.1,end=.32,text="want"),dict(start=.32,end=.54,text="help")]
        w,ph=prism.caption_plan(Spec(END=.54, STOPS=[3]),rows)
        self.assertEqual(w[1]['start'],.1)
        self.assertAlmostEqual(w[2]['cue'],.1+1/30)
        self.assertEqual(new.first_frame(w[2])-new.first_frame(w[1]),1)
        self.assertFalse(any('cue' in r for r in rows))
        unchanged,_=prism.caption_plan(Spec(END=.54,STOPS=[1,3]),rows)
        self.assertNotIn('cue',unchanged[2])
        trios=[dict(start=0,end=0,text="as"),dict(start=0,end=0,text="you"),
               dict(start=0,end=.26,text="know")]
        tri,_=prism.caption_plan(Spec(END=.26,STOPS=[2]),trios)
        self.assertEqual([new.first_frame(w) for w in tri],[0,1,2])
        trios[-1]['end']=.071
        fast,_=prism.caption_plan(Spec(END=.26,STOPS=[2]),trios)
        self.assertFalse(any('cue' in r for r in fast))

    def test_assets(self):
        invalid=[Spec(IMAGES={'p':'./x.doc'},CLIPS={}),Spec(IMAGES={'p':'../x.png'},CLIPS={}),
                 Spec(IMAGES={},CLIPS={'bad name':['missing.mp4',30,1200]})]
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for s in invalid:
                s.OUT=root
                with self.assertRaises(ValueError):
                    prism.media(s,root/'assets')
            rt=prism.project_runtime(root)
            test=rt/'stage.js'
            test.write_text('local change',encoding='utf8')
            prism.project_runtime(root)
            self.assertEqual('local change',test.read_text())
            test.unlink()
            with self.assertRaises(FileNotFoundError):
                prism.project_runtime(root)

    def test_paths_and_pack(self):
        for bad in ('..','../existing','other/edit','c:/outside',' '):
            with self.assertRaises(ValueError):
                new.project_path(bad)
        self.assertNotIn('</script>', prism.pack({'data':'</script>'}))
        for family,weight,name in prism.FONTS:
            self.assertEqual(b'wOF2',(prism.HERE/'fonts'/(name+'.woff2')).read_bytes()[:4])
        self.assertGreaterEqual(len(list((prism.HERE/'fonts').glob('LICENSE*'))),2)
        for item in ('new.py','proof.py','camera.py','prism.py','check_render.py','starter/short.py'):
            code=(prism.HERE/item).read_text(encoding='utf-8-sig')
            compile(code,item,'exec')
        if shutil.which('node'):
            script='\n'.join((prism.HERE/n).read_text(encoding='utf-8') for n in (*prism.RUNTIME,'starter/scenes.js'))
            subprocess.run(['node','--check'],input='(()=>{'+script+'\n})();',encoding='utf8',check=True)

    def test_existing_dry_run(self):
        import contextlib, io, json
        with TemporaryDirectory() as base:
            home=Path(base)
            out=home/'v2/prism'
            out.mkdir(parents=True)
            (out/'edit.json').write_text('custom plan in progress')
            (home/'assets').mkdir()
            for file in ('voice.m4a','face_half.mp4'):
                (home/'assets'/file).touch()
            (home/'words.json').write_text(json.dumps(WORDS))
            (home/'metadata.json').write_text(json.dumps(dict(duration=DURATION)))
            # Planning never opens the current project file or replaces its runtime.
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                new.start(home,dry=True)
            self.assertEqual(new.make_plan(WORDS,DURATION,"reel"),json.loads(capture.getvalue()))
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                new.start(home,mode="phrase",dry=True)
            self.assertEqual(new.make_plan(WORDS,DURATION,"phrase"),json.loads(capture.getvalue()))
            self.assertEqual([out/'edit.json'],list(out.iterdir()))
            self.assertEqual('custom plan in progress',(out/'edit.json').read_text())
            with self.assertRaises(FileExistsError):
                new.start(home)

    def test_new_does_not_overwrite(self):
        with TemporaryDirectory() as temp:
            home=Path(temp)
            (home/'v2/prism').mkdir(parents=True)
            edits=home/'v2/prism/scenes.js'
            edits.write_text('user work')
            with self.assertRaises(FileExistsError):
                new.start(home)
            self.assertEqual('user work',edits.read_text())

    def test_detail_and_caption_cues(self):
        if not shutil.which('node'):self.skipTest("Node unavailable")
        kit=prism.HERE
        stage=(kit/"stage.js").read_text(encoding="utf8")
        constants=stage[stage.index('const BG='):stage.index('function state(')]
        captions=stage[stage.index('const layoutCuts='):stage.index('function draw(')]
        script=(kit/"starter/scenes.js").read_text(encoding="utf8")
        before="""
const assert=require('node:assert/strict');
const D={end:3.1,content:[{frame:0,kind:'extract'}],full:[],
  words:'just check the description below.'.split(' ').map((text,i)=>({text,start:i*.4,end:i*.4+.38})),
  phrases:[{start:0,end:4,select:3,wrap:3}]};
const window={prismAudit:false}, noop=()=>{}, c={beginPath:noop,lineTo:noop,moveTo:noop,globalAlpha:1};
const box=noop,paint=noop,selection=noop,fade=noop,ringDown=()=>0;
let letters=[],arrow;
const state=fn=>fn(), group=(x,y,s,a,fn)=>{if(y<0)arrow=x;fn()};
const measure=(s,size,weight)=>s.length*(weight===700?35:33);
const text=word=>letters.push(word);
"""
        tests="""
const row=shots[0];
for(const cue of [29,41,61]){
  row.landFrame=cue;
  for(const rejoin of [false,true]){
    row.rejoin=rejoin;
    let last=0;
    for(let j=0;j<=930;j++){
      const {settle,pick,sway,dolly,dim,home}=cropMovement(row,0,j/930);
      assert.ok([settle,pick,dim,home,dolly].every(x=>x>=0&&x<=1)&&Math.abs(sway)<=1);
      assert.ok(j<=cue*10?settle>=last:settle<=last);
      if(j===cue*10)assert.equal(settle,1);
      if(j===930)assert.equal(settle,rejoin?0:1);
      last=settle;
    }
    assert.equal(shutter(cue/30)[0],1);
    assert.equal(shutter(cue/30-.15)[0],9);
    assert.equal(shutter(2.84)[0],rejoin?9:1);
  }
}
motion.pointBelow=1.2;
for(const mode of ['phrase','reel','phone']){
  D.captionMode=mode;
  let lastX=null,position=null;
  for(let j=0;j<120;j++){
    letters=[];arrow=null;
    caption(j/60);
    const {lines,last}=motion.cap;
    assert.ok(lines.every(l=>l.baseline+45<=1120&&l.left>=65&&l.right<=1015));
    const words=mode==='reel'?D.words.slice(0,last+1):D.words;
    assert.deepEqual(letters,words.map(w=>w.text));
    assert.equal(lines.map(l=>l.text).join(' '),letters.join(' '));
    if(j>=73){
      if(lastX!==null)assert.equal(arrow,lastX);
      if(position!==null)assert.equal(position,lines[1].left);
      lastX=arrow;position=lines[1].left;
    }
  }
  assert.ok(lastX>0);
}
"""
        subprocess.run(['node'],input='\n'.join((before,constants,captions,script,tests)),encoding='utf8',check=True)

    def test_return_detail(self):
        def plan(shot, *extra):
            return new.story_plan(dict(scenes=[shot,*extra],images={"page":"call.png"}),WORDS,DURATION)
        item=dict(kind="extract",media="page",mark=[24,160,420,90])
        lifted=plan(dict(item,rejoin=True,landOn="screen"))
        self.assertEqual(new.first_frame(WORDS[9]),lifted["scenes"][0]["landFrame"])
        self.assertEqual(plan(item)["stops"],lifted["stops"])
        self.assertTrue(plan(dict(item,rejoin=True))["scenes"][0]["rejoin"])
        for bad in (dict(item,rejoin=1),dict(item,rejoin="false"),dict(item,rejoin=None),
                    dict(kind="note",title="Look",rejoin=True),dict(item,rejoin=True,landOn="one"),
                    dict(item,landOn="are five"),dict(item,rejoin=True,landOn="appears")):
            with self.assertRaises(ValueError):plan(bad)
        with self.assertRaises(ValueError):
            plan(dict(item,rejoin=True),dict(kind="note",on=4,title="Next"))
        self.assertIsInstance(plan(dict(item,landOn="one"))["scenes"][0]["landFrame"],int)

    def test_route_spacing(self):
        """Exercise the exact camera and screen positions used by the post handoff."""
        if not shutil.which("node"):self.skipTest("Node unavailable")
        def src(name):return (prism.HERE/(name+".js")).read_text(encoding='utf-8-sig')
        stage,solid,physical,scene=map(src,("stage","solid","physical","starter/scenes"))
        def part(s,f):
            p=s.index("function "+f+"(")
            return s[p:s.index("\nfunction ",p+14)]
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")],
               solid[:solid.index("let studio3")],part(physical,"ringDown"),part(scene,"feedLayout")]
        tests="""
const assert=require('node:assert/strict');
function bounds(vertices) {
  const p=vertices.map(project3);
  const xs=p.map(v=>540+v[0]),ys=p.map(v=>960+v[1]);
  return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
}
function edge(v){return Math.min(v[0],1080-v[2],v[1]-442,1448-v[3])}
function room(a,b){return Math.max(a[0]-b[2],a[1]-b[3],b[0]-a[2],b[1]-a[3])}
function inspect(u){
  const {phone,routes}=feedLayout(u);
  const [x,y,s,rx,ry,rz]=phone;
  const device=bounds(plane3(350,693,rig(x-540,y-960,0,s,rx,ry,rz)));
  assert.ok(edge(device)>22);
  const seen=[];
  assert.equal(routes.length,3);
  for(const [i,{pose,name,open,origin,target,at}] of routes.entries()){
    assert.deepEqual(at(0),origin);
    assert.deepEqual(at(1),target);
    const v=bounds(plane3(238,238,pose));
    if(open>.14)assert.ok(edge(v)>18);
    if(open>.7){
      const [x,y]=name;
      const w=[173,147,147][i];
      const text=[x-w,y-58,x+w,y+13];
      assert.ok(Math.min(edge(text),room(device,text),room(v,text))>5);
      if(open>.91){
        assert.ok(room(device,v)>20);
        for(let prior of seen)assert.ok(Math.min(room(v,prior),room(text,prior))>8);
        seen.push(v,text);
      }
    }
  }
  return seen;
}
let last=inspect(1);
for(let j=0;j<=2300;j++)inspect(.42+.58*j/2300);
assert.equal(last.length,6);
assert.deepEqual(last,inspect(1));
"""
        subprocess.run(["node"],input="\n".join(units)+tests,check=True,encoding="utf8")

    def test_particle_lenses(self):
        """A blur must be a number for every ink layer and every movement style."""
        if not shutil.which("node"):self.skipTest("Node unavailable")
        source=(prism.HERE/"physical.js").read_text(encoding="utf-8")
        start=source.index("function streamFocus(")
        unit=source[start:source.index("\nfunction ",start+20)]
        subprocess.run(["node"],input=unit+"""
const assert=require('node:assert/strict');
for(let flow of [true,false])for(let edge of [true,false])for(let guide of [true,false]){
  const b=[0,1,2].map(i=>streamFocus(i,flow,edge,guide));
  assert.ok(b.every(q=>Number.isFinite(q)&&q>=0&&q<6));
  assert.ok(b[0]<b[1]&&b[1]<b[2]);
}
""",check=True,encoding="utf8")

    def test_bar_projection(self):
        """Use the real rotations and clocks at both supported canvas heights."""
        if not shutil.which("node"):self.skipTest("Node unavailable")
        def src(name):return (prism.HERE/(name+".js")).read_text(encoding="utf-8-sig")
        stage,solid,scene=map(src,("stage","solid","starter/scenes"))
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")],
               solid[:solid.index("let studio3")],
               scene[scene.index("function barClock("):scene.index("function barsShot(")]]
        tests="""
const assert=require('node:assert/strict');
const D={end:4},shots=[];
for(let n=2;n<=8;n++)for(const sub of ["","Day 1"])for(const full of [true,false]){
  const row={frame:0,kind:'bars',title:'Test',sub,landFrame:59,chosen:1,
             items:Array.from({length:n},(_,j)=>['Item '+j,j===0?0:157])};
  const last=barPose(row,0,59/30,full);
  assert.equal(last.bars[0].w,0);
  assert.ok(last.bars[1].red&&!last.bars[0].red);
  assert.equal(last.bars[1].w,last.extent);
  assert.equal(barPose(row,0,D.end-19/30,full).incline,0);
  for(let f=0;f<=180;f++){
    const q=barPose(row,0,f/60,full);
    const {W,H,left,head,bottom,face,cx,cy,thick,textWidth}=q;
    const pt=(x,y,z=0)=>{
      const [dx,dy]=project3(face(x,y,z)),s=full?1:.965;
      return [540+(cx+dx-540)*s,(full?960:500)+(cy+dy-960)*s];
    };
    for(const [x,y] of [pt(0,0),pt(W,0),pt(0,H),pt(W,H)]){
      assert.ok(x>30&&x<1050&&y>(full?600:19)&&y<(full?1830:958));
    }
    for(const r of q.bars)if(r.w>.25){
      for(const y of [r.y-thick/2,r.y+thick/2]){
        const gap=pt(left,y,1+r.z)[0]-pt(left-70,y)[0];
        const reach=Math.max(pt(left+r.w,y,1+r.z)[0],pt(left+r.w,y,0)[0]);
        assert.ok(gap>13&&reach<pt(W-24-textWidth,y)[0]-13);
      }
    }
  }
}
const after={transition:'push',frame:39,items:[['left',12],['right',8]],landFrame:80};
assert.equal(barClock(after,1,1.4).build,0);
assert.equal(barClock(after,1,80/30).build,1);
assert.equal(barClock(after,1,4-19/30).incline,0);
"""
        subprocess.run(["node"],input="\n".join(units)+tests,check=True,encoding="utf8")

    def test_group_name_cue(self):
        rows=[dict(text=s) for s in ["to","Trial Reels,","and","Trial","Reels"]]
        self.assertEqual(new.cue_index("trial reels",rows,0,3),1)
        self.assertEqual(new.cue_index("to Trial Reels and",rows),0)
        self.assertEqual(new.cue_index("TrialReels",rows),1)
        self.assertEqual(new.cue_index("Reels",rows),4)
        self.assertEqual(new.cue_index("Trial Reels",rows,2,5),3)
        for cue in ("Trial Reels","Reels","Trial","to trial"):
            with self.assertRaises(ValueError):new.cue_index(cue,rows,0,5 if cue=="Trial Reels" else 3)

    def test_timed_receipts(self):
        fan=dict(frame=0,kind="fan",title="Alternatives",items=[["a","One"],["b","Two"]],result="Two edits")
        row=dict(frame=54,kind="publish",title="Next",media="a",icon="image",body="Send WORD",file="PDF",
                 trigger="WORD",result="Rule",label="One",trim=1.8,landFrame=100)
        def trial(fan=fan,row=row,full=None):
            data=dict(images={"a":"a.jpg","b":"b.jpg","image":"logo.svg"},
                      scenes=[fan,row],full=[[0,54]] if full is None else full)
            prism.validate_recipe(data,WORDS,DURATION)
        trial()
        trial(dict(fan,lead=1),dict(row,label="Two",media="b",trim=1.83))
        for q in (dict(landFrame=95),dict(landFrame=104),dict(trim=1.87),dict(media="b"),dict(label="Alt"),
                  dict(landFrame=54),dict(frame=55,trim=55/30),dict(captionY=.5)):
            with self.assertRaises(ValueError):trial(row=dict(row,**q))
        for full in ([],[[54,150]],[[0,150]]):
            with self.assertRaises(ValueError):trial(full=full)
        with self.assertRaises(ValueError):trial(fan=dict(frame=0,kind="note",title="No",body="Not a fan"))

    def test_timeline_detail(self):
        row=dict(frame=0,kind="timeline",title="The cut",media="a",output="b",wave=[0]*32,steps=["A","B","C"])
        def trial(row=row,end=5.4):
            prism.validate_recipe(dict(images={"a":"a.jpg","b":"b.jpg"},scenes=[row]),WORDS,end)
        trial()
        for v in (.06,.79,.94):trial(dict(row,captionY=v))
        for v in (-1,.059,.942,1.2,True,"0",float("nan"),None):
            with self.assertRaisesRegex(ValueError,"captionY"):trial(dict(row,captionY=v))
        with self.assertRaises(ValueError):trial(dict(row,captionY=.7),5.1)
        with self.assertRaises(ValueError):trial(dict(row,captionY=.7,kind="note",body="text"))

    def test_zoom_pickup(self):
        """The split and full cameras agree on all corners in display pixels."""
        stage=(prism.HERE/"stage.js").read_text(encoding="utf8")
        source=(prism.HERE/"starter/scenes.js").read_text(encoding="utf8")
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")]]
        for key in ("bridgeStart","bridgeFinish","bridgeView","captionDetail"):
            start=source.index("function "+key+"(")
            units.append(source[start:source.index("\nfunction ",start+1)])
        solid=(prism.HERE/"solid.js").read_text(encoding="utf8")
        units.append(solid[:solid.index("// Dense colored")])
        tests="""
const assert=require("node:assert/strict");
const motion={},buffer=(w,h)=>({w,h}),solid=()=>{},row={captionY:.794};
const body=rig(2,-88,-9,.846,2,-1.331,.04);
for(let z=0;z<=1;z+=.25){
  const x=500+z*100,y=480+z*46,scale=.848+z*.15,focus=951+z*54;
  motion.viewport={x,y,scale,focus};
  const last=bridgeStart(row,6,6,2.9,body,1).map(project3).map(([a,b])=>
    [x+a*scale,y+(960+b-focus)*scale]);
  const center=1169;
  const target=rig(0,756-center,0,.612);
  const first=bridgeFinish(row,2.9,0,center,target,null)[1].map(project3).map(([a,b])=>[540+a,center+b]);
  assert.equal(first.length,4);
  first.forEach(([a,b],i)=>{
    assert.ok(Math.hypot(a-last[i][0],b-last[i][1])<1e-6);
    assert.ok(a>240&&a<840&&b>582&&b<930);
  });
  for(let k=0;k<=180;k++){
    const phase=k/180,elapsed=.279*phase;
    const [s,r]=bridgeView(row,2.9+elapsed,phase);
    assert.ok(s.w>=347&&s.w<=881&&s.h>=531&&s.h<=612);
    const end=bridgeFinish(row,2.9+elapsed,elapsed,center,target,null)[1];
    assert.ok(end.flat().every(Number.isFinite));
    if(k===180){
      const expected=plane3(350,693,target);
      end.forEach((p,i)=>assert.ok(Math.hypot(...rsub(p,expected[i]))<1e-7));
    }
  }
}
"""
        subprocess.run(["node"],input="\n".join(units)+tests,check=True,encoding="utf8")

    def test_cue_curves(self):
        stage=(prism.HERE/"stage.js").read_text(encoding="utf8")
        source=(prism.HERE/"starter/scenes.js").read_text(encoding="utf8")
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")]]
        for key in ("receiptClock","landingCue","captionDetail","moveCaptionWindow","postPair","postClock","draftPickup"):
            start=source.index("function "+key+"(")
            units.append(source[start:source.index("\nfunction ",start+1)])
        solid=(prism.HERE/"solid.js").read_text(encoding="utf8")
        units.append(solid[:solid.index("// Dense colored")])
        phys=(prism.HERE/"physical.js").read_text(encoding="utf8")
        start=phys.index("function ringDown(")
        units.append(phys[start:phys.index("\nfunction ",start+1)])
        tests="""
const assert=require("node:assert/strict");
const shots=[{}, {frame:200}],field={frame:0};
const D={full:[[90,220]]};
for(const edge of [.47,.503,.612,.734]){
  let p=-1;
  for(let i=0;i<=1000;i++){
    const u=i/1000,v=postClock(u,edge);
    assert.ok(Number.isFinite(v)&&v>=0&&v<=1&&v>p);
    assert.equal(postClock(u,null),u);
    p=v;
  }
  assert.ok(Math.abs(postClock(edge,edge)-.537)<1e-9);
  assert.ok(Math.abs(postClock(edge-.162,edge)-.252)<1e-9);
}
for(let f=77;f<=99;f++){
  D.full[0][0]=f;
  for(const y of [765,969,1173]){
    const positions=[];
    for(const view of [{focus:960,y:500,scale:.965},{focus:960,y:960,scale:1}]){
      const m=draftPickup({frame:0,examples:[1,2]},0,f/200,y,view);
      assert.equal(m.hide,1);assert.equal(m.prepare,1);
      positions.push([(m.center-view.focus)*view.scale+view.y,m.scale*view.scale])
    }
    assert.ok(Math.abs(positions[0][0]-positions[1][0])<1e-7);
    assert.ok(Math.abs(positions[0][1]-positions[1][1])<1e-7);
  }
}
assert.equal(draftPickup({frame:0},0,.5,0,{}),null);
assert.equal(receiptClock(field,0,.35,4),null);
for (let count=2;count<=5;count++)for(let k=89;k<=102;k++){
  const row={frame:0,landFrame:k},target=k/200;
  let seen=0;
  for(let i=0;i<=2000;i++){
    const u=i/2000,clock=receiptClock(row,0,u,count);
    assert.ok(clock.seen===seen||clock.seen===seen+1);
    seen=clock.seen;
    assert.equal(seen===count,u>=target);
    for(let j=0;j<count;j++){
      const q=clock.tick(j);
      assert.ok(q.pulse>=0&&q.pulse<=1&&q.glint>=0&&q.glint<=1);
    }
  }
}
for(let j=0;j<=600;j++){
  const remain=j/300,g=captionDetail({captionY:.79},6-remain,6,1);
  if(remain<=.098||remain>=1.104)assert.equal(g.w,347);
  if(remain>=.273&&remain<=.827)assert.equal(g.w,881);
  const body=rig(116,-75,12,.872,-11,8,-1.24);
  for(let i=0;i<2;i++)for(let j=0;j<2;j++){
    const corner=body(g.x+g.w*i-479,g.y+g.h*j-308.5,0);
    const actual=moveCaptionWindow(body,g,(i-.5)*350,(j-.5)*612-40.5,0);
    assert.ok(Math.hypot(...rsub(actual,corner))<1e-7)
  }
  assert.ok(g.w>=347&&g.w<=881&&g.x>24&&g.x+g.w<936);
  assert.ok(g.h>=531&&g.h<=612&&g.y>0&&g.y+g.h<617);
}
for(let i=0;i<2;i++){
  const p=postPair(i,.252);
  const start=rig(0,31,15.5,1.47);
  for(let x of [-175,175])for(let y of [-153,153]){
    const desired=start(x,y+(i?153:-153));
    const actual=p.P(x*p.w/350,y*p.h/306,p.d/2);
    assert.ok(Math.hypot(...rsub(desired,actual))<1e-8)
  }
}
"""
        subprocess.run(["node"],input="\n".join(units)+tests,check=True,encoding="utf8")

    def test_reading_pair(self):
        base=dict(kind="swarm",title="Activity",cols=40,count=3960,chip="Running",
                  pair=True,firstChip="Browser")
        row=new.story_plan({"scenes":[base]},WORDS,DURATION)["scenes"][0]
        self.assertEqual(row["firstChip"],"Browser")
        for fields in (dict(firstChip=""),dict(firstChip=True),dict(pair=False),dict(firstChip="  ")):
            with self.assertRaisesRegex(ValueError,"firstChip"):
                new.story_plan({"scenes":[dict(base,**fields)]},WORDS,DURATION)
        with self.assertRaisesRegex(ValueError,"firstChip"):
            new.story_plan(dict(scenes=[dict(kind="note",title="Hello",body="x",firstChip="x")]),WORDS,DURATION)

    def test_bars(self):
        row=dict(kind="bars",title="Time in hours",sub="Source · capture",
                 items=[["Cold",0],["Warm",4.31],["Cached",5]],limit=8,chosen=1)
        def recipe(**fields):
            return new.story_plan(dict(scenes=[dict(row,**fields)]),WORDS,DURATION)
        plain=recipe()
        at=recipe(landOn="the",values=False)
        self.assertEqual(plain["stops"],at["stops"])
        self.assertEqual(at["scenes"][0]["landFrame"],new.first_frame(WORDS[7]))
        self.assertEqual(at["scenes"][0]["items"],row["items"])
        recipe(items=[[str(i),i] for i in range(8)],limit=7)
        for invalid in (dict(chosen=3),dict(chosen=True),dict(values="no"),dict(limit=4),
                        dict(limit=True),dict(unit="x"),dict(sub=None),dict(title="")):
            with self.assertRaises(ValueError):
                recipe(**invalid)

    def test_bar_data(self):
        def recipe(items):
            return new.story_plan(dict(scenes=[dict(kind="bars",title="Demo",items=items)]),WORDS,DURATION)
        for invalid in ([],[["Only",1]],[["Cold",0],["Warm",0]],[["A",1],["a ",3]],
                        [[str(i),i] for i in range(9)],[[None,0],["first",1]],[["Bad\nname",0],["X",1]]):
            with self.assertRaises(ValueError):
                recipe(invalid)
        for value in (-1,True,float("inf"),float("nan"),"3",None,3.012,1234.56,1000000):
            with self.assertRaises(ValueError):
                recipe([["a",value],["b",3]])
        recipe([["Good",999999],["Zero",0.01]])

    def test_bar_clock(self):
        row=dict(frame=0,kind="bars",title="Trial",items=[["One",1],["Two",2]])
        note=dict(frame=0,kind="note",title="A",body="B")
        def run(*shots):
            prism.validate_recipe({"scenes":list(shots)},WORDS,DURATION)
        run(dict(row,landFrame=20))
        run(note,dict(row,frame=85,transition="push",landFrame=116))
        run(note,dict(row,frame=63,transition="scatter",landFrame=116))
        run(note,dict(row,frame=96,transition="cut",landFrame=120))
        for bad in (dict(frame=86,transition="push"),dict(frame=64,transition="scatter"),
                    dict(frame=96,landFrame=115),dict(frame=96,landFrame=121)):
            with self.assertRaisesRegex(ValueError,"bar"):
                run(note,dict(row,**bad))
        p=(Path(__file__).parent/"starter"/"scenes.js").read_text(encoding="utf8")
        for token in ("case 'bars':return barsShot(","row.kind==='bars'","function barPose(","function barClock("):
            self.assertIn(token,p)

    def test_two_row_selection(self):
        import copy
        row=dict(kind='rank',title='Views',items=[['Clip',90],['Usual',45]],
                 sub='Day 1',result='2× usual',chosen=0)
        def plan(**fields):
            return new.story_plan(dict(scenes=[dict(row,**fields)]),WORDS,DURATION)
        revised=plan(landOn='as')
        self.assertEqual(revised['scenes'][0]['landFrame'],new.first_frame(WORDS[14]))
        self.assertEqual(revised['stops'],plan()['stops'])
        for frame in (102,117,135):
            p=copy.deepcopy(revised)
            p['scenes'][0]['landFrame']=frame
            prism.validate_recipe(p,WORDS,DURATION)
        for frame in (101,136,149):
            p=copy.deepcopy(revised)
            p['scenes'][0]['landFrame']=frame
            with self.assertRaisesRegex(ValueError,'two-row'):
                prism.validate_recipe(p,WORDS,DURATION)
        with self.assertRaises(ValueError):plan(landOn='on screen')
        with self.assertRaises(ValueError):plan(landOn='as',items=[['a',1],['b',2],['c',3]])

    def test_three_places_and_recording(self):
        def plan(scene,cue):
            return new.story_plan(dict(images={"a":"example.png"},
                                  scenes=[dict(scene,landOn=cue)]),WORDS,DURATION)["scenes"][0]
        rank=dict(kind="rank",title="Scores",items=[["A",13],["B",12],["C",11]],chosen=0)
        self.assertEqual(plan(rank,"Read")["landFrame"],new.first_frame(WORDS[11]))
        with self.assertRaisesRegex(ValueError,"three places"):
            plan(rank,"screen")
        record=dict(kind="timeline",title="Our take",media="a",wave=[.55,.23,.62,.47]*4)
        self.assertEqual(plan(record,"five")["landFrame"],new.first_frame(WORDS[2]))
        with self.assertRaisesRegex(ValueError,"recording"):
            plan(record,"Read")

    def test_post_accent(self):
        """Use the two recorded network names and the same focal lengths as the video."""
        if not shutil.which("node"):self.skipTest("Node unavailable")
        root=prism.HERE
        stage=(root/"stage.js").read_text(encoding="utf-8-sig")
        scene=(root/"starter/scenes.js").read_text(encoding="utf-8-sig")
        physical=(root/"physical.js").read_text(encoding="utf-8-sig")
        solid=(root/"solid.js").read_text(encoding="utf-8-sig")
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")],
               solid[:solid.index("// Dense colored")]]
        for key in ("postPair","postAccent","postClock","ringDown"):
            s=physical if key=="ringDown" else scene
            start=s.index("function "+key+"(")
            units.append(s[start:s.index("\nfunction ",start+1)])
        tests="""
const assert=require("node:assert/strict");
const row={frame:1549,landFrame:1679,items:[["X","A"],["LinkedIn","B"]]};
const shots=[row,{frame:1762}];
const D={end:68,words:[
  {text:"X",start:54},{text:"written",start:56},{text:"both",start:57.2},
  {text:"X",start:57.5},{text:"and",start:58.06},{text:"LinkedIn.",start:58.22},
  {text:"Blog",start:59}]};
const at=(t,i=0,r=row)=>postAccent(r,0,i,t);
assert.deepEqual(at(54.1),[0,0]);
assert.deepEqual(at(57.29,1),[0,0]);
assert.ok(at(57.66)[0]>.999&&at(57.66,1)[0]===0);
assert.ok(at(58.33,1)[0]>.999&&at(58.33)[0]===0);
const set=(x,y)=>({...row,items:[[x,"1"],[y,"2"]]});
for(const [x,y] of [["XP","In"],["X","X."],["","BLOG"]]){
  for(const i of [0,1])assert.deepEqual(at(58.33,i,set(x,y)),[0,0]);
}
D.words=[{text:"My",start:57.5},{text:"Blog!",start:57.7}];
assert.ok(at(57.74,0,set("My BLOG","X"))[0]>.999);
assert.deepEqual(at(57.74,0,set("My Feed","X")),[0,0]);
assert.deepEqual(at(57.74,0,set("My Blog With Notes","X")),[0,0]);
D.words=[];
assert.deepEqual(at(57.74),[0,0]);
shots.pop();D.end=58;
D.words=[{text:"X",start:58.1}];
assert.deepEqual(at(58.31),[0,0]);
for(let j=537;j<=1000;j+=1)for(const a of [0,.5,1])for(const b of [0,.5,1]){
  const nums=[a,b],bands=[];
  for(const i of [0,1]){
    const {P,w,h,d}=postPair(i,j/1000,nums[i],nums[1-i]);
    const points=plane3(w,h,(x,y)=>P(-x,y,-d/2)).map(project3);
    for(const [x,y] of points)assert.ok(Math.abs(x)<527&&y+1232>550&&y+1232<1895);
    bands.push(points);
  }
  for(let j=0;j<2;j++)assert.ok(bands[1][j][1]-bands[0][2+j][1]>40);
}
"""
        subprocess.run(["node"],input="\n".join(units)+tests,encoding="utf8",check=True)

    def test_written_cue(self):
        base=dict(kind="write",title="Social copy",media="a",
                  items=[["Site","Our first excerpt."],["Notes","Share another detail."]],fullFrom='screen')
        def plan(at):
            return new.story_plan(dict(images={"a":"frame.png"},scenes=[dict(base,landOn=at)]),WORDS,DURATION)
        self.assertEqual(plan("screen")["scenes"][0]["landFrame"],new.first_frame(WORDS[9]))
        with self.assertRaisesRegex(ValueError,"inside the shot"):
            plan("Here")
        for at in ["five","it appears"]:
            with self.assertRaisesRegex(ValueError,"written posts"):
                plan(at)

    def test_land_on(self):
        import copy
        def plan(row):
            story=dict(scenes=[row],images={"a":"cover.png","b":"frame.png"})
            return new.story_plan(story,WORDS,DURATION)
        fan=dict(kind="fan",title="One take",items=[["a","A"],["b","B"]],result="Two edits")
        rank=dict(kind="rank",title="Views",items=[[str(i),i] for i in range(4)],
                  badges=['a','b','a','b'],chosen=3,checkAfter=24)
        self.assertNotIn("landFrame",plan(fan)["scenes"][0])
        for scene,cue,index in ((fan,"screen",9),(rank,"it appears",15)):
            source=dict(scene,landOn=cue)
            before=copy.deepcopy(source)
            revised=plan(source)
            out=revised["scenes"][0]
            self.assertNotIn("landOn",out)
            self.assertEqual(new.first_frame(WORDS[index]),out["landFrame"])
            self.assertEqual(before,source)
            self.assertEqual(plan(dict(scene,landOn=index)),revised)
            self.assertEqual(revised["stops"],plan(scene)["stops"])
            for field in (True,0,1,149,5.8):
                out["landFrame"]=field
                with self.assertRaises(ValueError):prism.validate_recipe(revised,WORDS,DURATION)
        for bad in (dict(fan,landOn="nothing"),dict(fan,landOn=1),
                    dict(rank,landOn="on screen"),dict(rank,landFrame=129),
                    dict(kind="note",landOn="on screen",title="Demo")):
            with self.assertRaises(ValueError):plan(bad)
        repeated=WORDS+[dict(WORDS[-1],start=4.62,end=4.769)]
        with self.assertRaisesRegex(ValueError,"matched 2 times"):
            new.story_plan(dict(scenes=[dict(rank,landOn="appears")]),repeated,DURATION)
        with self.assertRaisesRegex(ValueError,"matched 0 times"):
            new.story_plan(dict(scenes=[dict(fan,landOn="one"),dict(on="Read",kind="note",title="Review")]),WORDS,DURATION)

    def test_terminal_results_on_the_voice_cut(self):
        import copy
        terminal=dict(kind="terminal",title="Checks",body="diagnostics",results=[
            dict(on="five",text="5 cases"),dict(on="captions",text="Timed captions"),
            dict(on=16,text="Last frame")])
        story=dict(scenes=[terminal])
        before=copy.deepcopy(story)
        plan=new.story_plan(story,WORDS,DURATION)
        self.assertEqual(story,before)
        res=plan["scenes"][0]["results"]
        self.assertEqual([new.first_frame(WORDS[i]) for i in [2,10,16]],[r["frame"] for r in res])
        self.assertEqual([v["text"] for v in terminal["results"]],[v["text"] for v in res])
        plan["images"]=dict(stamp="stamp.png")
        plan["scenes"][0]["icon"]="stamp"
        prism.validate_recipe(plan,WORDS,DURATION)
        for bad in ([],None,False,["ready"],[dict(on="five")],[dict(frame=0,text="ready")],
                    [dict(on="missing",text="Ready")],list(reversed(terminal["results"])),
                    terminal["results"]+terminal["results"],[dict(on=True,text="Ready")],
                    [dict(on="it",text="")],[dict(on=14,text="X"*34)],[dict(on=14,text="a\nb")]):
            with self.assertRaises(ValueError):
                new.story_plan(dict(scenes=[dict(terminal,results=bad)]),WORDS,DURATION)
        shot=plan["scenes"][0]
        for wrong in [dict(shot,title="X"*14),dict(shot,icon="missing"),dict(shot,focus=0),
                      dict(shot,body="Y"*29),dict(shot,kind="note"),
                      *[dict(shot,results=[dict(frame=t,text="Ok")]) for t in (-1,150,False,1.2)]]:
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[wrong]),WORDS,DURATION)

    def test_terminal_transition_boundaries(self):
        prefix=dict(frame=0,kind="note",title="Demo",body="Show the clip")
        after=dict(prefix,frame=132)
        plan=new.make_plan(WORDS,DURATION,"phrase")
        for transition,frames in [("cut",0),("push",11),("scatter",33)]:
            row=dict(frame=38,kind="terminal",title="Result",body="Overview",transition=transition)
            def at(*times):
                responses=[dict(frame=t,text="Print") for t in times]
                prism.validate_recipe(dict(plan,scenes=[prefix,dict(row,results=responses),after]),WORDS,DURATION)
            at(38+frames,93,102,131)
            for times in [[37+frames],[132],[92,92],[77,76],[80,90,100,110,120]]:
                with self.assertRaises(ValueError):
                    at(*times)

    def test_fan_stays_optional_and_requires_a_focused_guide(self):
        row=dict(kind="guide",title="Demo",sub="On your PC",images=["a"]*3,
                 rush=True,pockets=True,focusCenter=True,carryFan=True,reveals=["a","b","c"])
        def plan(shot):
            return new.story_plan(dict(images={"a":"a.png","b":"b.png","c":"c.png"},
                     scenes=[shot]),WORDS,DURATION)
        self.assertIs(plan(row)["scenes"][0]["carryFan"],True)
        self.assertIs(plan(dict(row,carryFan=False,focusCenter=False))["scenes"][0]["carryFan"],False)
        self.assertNotIn("carryFan",plan({k:v for k,v in row.items() if k!="carryFan"})["scenes"][0])
        for bad in (dict(row,carryFan=.5),dict(row,carryFan="true"),dict(row,focusCenter=False),
                    dict(row,rush=False),dict(row,reveals=["a"]),dict(kind="terminal",title="Hi",body="OK",carryFan=True)):
            with self.subTest(shot=bad),self.assertRaises(ValueError):
                plan(bad)

    def test_center_insert(self):
        row=dict(kind="guide",title="Demo",sub="On your PC",images=["a"]*3,
                 rush=True,pockets=True,focusCenter=True,reveals=["a","b","c"])
        def plan(**options):
            return new.story_plan(dict(images={"a":"a.png","b":"b.png","c":"c.png"},
                scenes=[dict(row,**options)]),WORDS,DURATION)
        clean=plan()
        at=plan(landOn="the")
        self.assertEqual(clean["stops"],at["stops"])
        self.assertEqual(at["scenes"][0]["landFrame"],new.first_frame(WORDS[7]))
        self.assertEqual(at["scenes"][0]["reveals"][2],"c")
        for invalid in (dict(rush=False,pockets=False),dict(focusCenter=1),dict(reveals=[]),
                        dict(focusCenter=False,reveals=[],landOn="the"),dict(landOn="Here")):
            with self.subTest(fields=invalid),self.assertRaises(ValueError):
                plan(**invalid)
        plan(landOn="appears")
        fan=plan(focusCenter=False,landOn="the")
        self.assertEqual(fan["scenes"][0]["landFrame"],at["scenes"][0]["landFrame"])
        for frame in (33,131):
            prism.validate_recipe(dict(clean,scenes=[dict(row,frame=0,landFrame=frame)]),WORDS,DURATION)
        for frame in (32,132,True):
            with self.subTest(frame=frame),self.assertRaises(ValueError):
                prism.validate_recipe(dict(clean,scenes=[dict(row,frame=0,landFrame=frame)]),WORDS,DURATION)

    def test_guide_preview_after_seek(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        root=Path(__file__).resolve().parent
        script="""const assert=require('node:assert/strict')
const js=require('fs').readFileSync('starter/scenes.js','utf8')
const body=js.slice(js.indexOf('function guidePreview('),js.indexOf('function shutter('))
const motion={}
const noop=()=>{}
const labels=[]
const ctx={c:new Proxy({}, {get:()=>noop}),motion,PI:Math.PI,
  lerp:(x,y,t)=>x+(y-x)*t,smooth:t=>t*t*(3-2*t),
  norm:(x,z,y)=>Math.max(0,Math.min(1,(x-z)/(y-z))),
  group:(x,y,s,k,fn)=>fn(),ringDown:()=>0,shadow:noop,fade:noop,
  SANS:'Figtree',WH:'#fff',cubic:t=>t,dot:noop,segment:noop,
  text:(...args)=>{labels.push(args);return 714}}
const draw=Function(...Object.keys(ctx),body+';return guidePreview')(...Object.values(ctx))
let seen
const paint=()=>{seen=motion.guidePreview}
draw(.9,0,3,'Setup guide',paint,2)
assert.equal(labels.length,0)
assert.equal(seen,0)
draw(1.92,0,3,'Setup guide',paint,2)
assert.equal(seen,1)
assert.equal('guidePreview' in motion,false)
assert.deepEqual(labels.map(v=>v[0]),['Setup guide','Check the description'])
assert.ok(labels[0][3]<labels[1][3])
assert.ok(labels[0][9]>0&&labels[0][9]<=775)
labels.length=0
draw(2.12,0,3,'',paint)
assert.equal(labels.length,0)
assert.equal(seen,undefined)
draw(1.4,0,3,'Setup guide',paint)
assert.equal(labels[1][0],'Check the description')
assert.equal('guidePreview' in motion,false)
motion.guidePreview=.4
assert.throws(()=>draw(2.27,0,3,'Items',()=>{throw Error('intentional')}),/intentional/)
assert.equal(motion.guidePreview,.4)
"""
        subprocess.run(["node","-e",script],cwd=root,check=True)

    def test_guide_arrow(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        root = Path(__file__).resolve().parent
        script = """const assert=require('node:assert/strict')
const js=require('fs').readFileSync('starter/scenes.js','utf8')
const arrow=Function(js.slice(js.indexOf('function guideArrow('),js.indexOf('function liveSlip('))+';return guideArrow')()
const w=[{text:'description',start:2},{text:'Below.',start:2.41}]
assert.equal(arrow(w,2.85,2),2.41)
assert.equal(arrow(w,2.85,null),2.41)
assert.equal(arrow(w,2.61,2),2)
assert.equal(arrow(w,2.85,2.45),2.45)
assert.equal(arrow([w[0]],2.85,null),2)
assert.equal(arrow([w[0],{text:'in',start:2.42}],3.06,2.07),2.07)
"""
        subprocess.run(["node","-e",script],cwd=root,check=True)

    def test_surface_coordinates(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        root=Path(__file__).resolve().parent
        script="""const assert=require("node:assert/strict")
const source=require("node:fs").readFileSync("solid.js","utf8")
const [plane,bounds]=Function(source+";return [plane3,localWindow]")()
assert.deepEqual(plane(6,8,(x,y,z=3)=>[x,y,z]),[[-3,-4,3],[3,-4,3],[-3,4,3],[3,4,3]])
for(const bad of [undefined,NaN,Infinity,-Infinity]){
  assert.throws(()=>plane(6,8,(x,y)=>[x,y,bad]),/Invalid corner/)
  assert.throws(()=>bounds([[null,[[bad,0,0]]]],0,0,1),/Invalid x/)
  assert.throws(()=>bounds([[0,null,0,0,0,0,new Float32Array([0,bad,0,0,0,0,0,0])]],0,0,1),/Invalid x/)
}
"""
        subprocess.run(["node","-e",script],cwd=root,check=True)

    def test_guide_clock(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        root=Path(__file__).resolve().parent
        probe="""const fs=require('fs')
const js=fs.readFileSync('starter/scenes.js','utf8');
const a=js.indexOf('function guideClock('),b=js.indexOf('function liveSlip(');
if(a<0||b<a)throw Error("missing clock");
const math="const norm=(t,a,b)=>Math.min(1,Math.max(0,(t-a)/(b-a))),smooth=p=>p*p*(3-2*p),lerp=(a,b,k)=>a+(b-a)*k;";
const [clock,trim]=Function(math+js.slice(a,b)+';return [guideClock,guidePlayback]')();
for(let total of [52,72,85,105,120,173,754]){
  let frame=49,start=frame/30,end=(frame+total)/30;
  for(let cue of [33, Math.round((total+14)/2),total-19]){
    for(const [fields,target] of [[{focusCenter:true},.804],[{},.692],[{labels:['a','b','c']},.671],[{labels:['a','b','c'],description:'Workflow'},.594]]){
    const row={frame,landFrame:frame+cue,...fields};
    const at=clock(row,row.landFrame/30,start,end);
    if(Math.abs(at-(start+target*(end-start)))>1e-8)throw Error("missed word");
    let last=-1;
    for(let i=0;i<=total*2;i++){
      const t=(frame+.5*i)/30,x=clock(row,t,start,end);
      if(x<=last||x<start-1e-7||x>end+1e-7)throw Error("non-monotonic");
      last=x;
    }
    for(let index=0;index<3;index++){
      const x=trim(row,index,end,end),y=trim(row,index,end-.2,end);
      if(Math.abs(x-y-.2)>1e-6)throw Error("changed playback rate");
    }
    if(fields.focusCenter&&Math.abs(clock({frame,focusCenter:true},start+.777*(end-start),start,end)
                   -(start+.804*(end-start)))>1e-7)throw Error("implicit hold changed");
    if(clock({frame},start+.1,start,end)!==start+.1)throw Error("ordinary time");
    }
  }
}
"""
        subprocess.run(["node","-e",probe],cwd=root,check=True,capture_output=True)

    def test_guide_pockets(self):
        plan=dict(new.make_plan(WORDS,DURATION,"phrase"),images=dict(page="page.png"))
        row=dict(frame=0,kind="guide",title="Test Guide",sub="Notes",images=["page"]*3,rush=True,pockets=True)
        for valid in (row,dict(row,pockets=False)):
            prism.validate_recipe(dict(plan,scenes=[valid]),WORDS,DURATION)
        for bad in [dict(row,rush=False),dict(row,pockets=0),dict(row,pockets="yes"),
                    dict(frame=0,kind="note",title="Note",body="test",pockets=True)]:
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[bad]),WORDS,DURATION)

    def test_relief_normals_and_open_areas(self):
        if not shutil.which('node'):self.skipTest("Node unavailable")
        def src(name):return (prism.HERE/(name+".js")).read_text(encoding='utf-8-sig')
        stage,solid,physical=map(src,("stage","solid","physical"))
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")],
               solid[:solid.index("let studio3")],physical[physical.index("const reliefContours="):]]
        tests="""
const assert=require('node:assert/strict');
let reads=0,source;
const c={drawImage(img,x,y,w,h){source=img;assert.deepEqual([x,y,w,h],[1,1,154,154])}};
function buffer(w,h,fn){
  fn();
  const data=new Uint8ClampedArray(w*h*4);
  reads++;
  for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
    const u=x-51,v=y-78,r=Math.hypot(u,v);
    const on=!source.blank&&((r>18&&r<44)||Math.hypot(x-125,v)<16);
    if(on)data.set([86,32,244,255],4*(y*w+x));
  }
  return {getContext(){return {getImageData:()=>({data})}}};
}
const art={},loops=traceBadge(art);
assert.equal(loops.length,3);
assert.equal(traceBadge(art),loops);
const kind=[];
for(const ring of loops){
  let radial=0,radius=0;
  for(const [x,y,nx,ny,rgb] of ring){
    const px=(x+.5)*154+.5,py=(y+.5)*154+.5;
    const dx=px-(px>100?125:51),dy=py-78,r=Math.hypot(dx,dy);
    radius+=r;
    radial+=(dx*nx+dy*ny)/r;
    assert(Math.abs(Math.hypot(nx,ny)-1)<1e-6);
    assert(rgb[2]>.94);
  }
  const r=radius/ring.length;
  const sign=r>17&&r<20?-1:1;
  assert(sign*radial/ring.length>.92);
  kind.push(sign);
}
assert.deepEqual(kind.sort(),[-1,1,1]);
for(const yaw of [0,24,92,152,180,-74]){
  let faces=[];
  raisedBadge(faces,art,rig(15,13,99,430,-21,yaw,11));
  assert.equal(faces.length,4);
  const [tex,quad]=faces.pop();
  assert.equal(tex,art);
  assert(quad.flat().every(Number.isFinite));
  assert(quad.reduce((s,p)=>s+p[2],0)/4>99);
  for(const [i,f] of faces.entries()){
    assert.equal(f[6].length,loops[i].length*9*48);
    assert(f[6].every(Number.isFinite));
    for(let n=0;n<f[6].length;n+=8){
      assert(f[6].slice(n+5,n+8).every(v=>v>=0&&v<=1));
    }
  }
}
assert.equal(reads,1);
assert.throws(()=>traceBadge({blank:true}),/No visible relief/);
"""
        subprocess.run(['node'],input='\n'.join(units)+tests,encoding='utf8',check=True)

    def test_badge_treatment(self):
        def build(x):
            return new.story_plan(dict(images={"icon":"a.png"},scenes=[x]),WORDS,DURATION)
        base=dict(kind="badge",title="Product",icon="icon",landOn="on screen")
        self.assertNotIn("treatment",build(base)["scenes"][0])
        for style in ("tile","raised"):
            item=build(dict(base,treatment=style))["scenes"][0]
            self.assertEqual(item["treatment"],style)
            self.assertEqual(item["landFrame"],new.first_frame(WORDS[8]))
        for bad in ("flat", "Tile", True, 1, None, []):
            with self.assertRaises(ValueError):
                build(dict(base,treatment=bad))
        with self.assertRaises(ValueError):
            build(dict(kind="note",title="Note",body="Hello",treatment="tile"))

    def test_badge_story_timing(self):
        def make(x):
            return new.story_plan(dict(images=dict(a="a.svg",b="b.png",c="c.webp",d="d.jpg"),scenes=[x]),WORDS,DURATION)
        r=dict(kind="badge",title="Yogurt",icon="a")
        self.assertNotIn("landFrame",make(r)["scenes"][0])
        for icon in ("a","b","c"):
            row=make(dict(r,icon=icon,landOn="on screen",sub="Meeting notes",accent="#7634FF"))["scenes"][0]
            self.assertEqual(row["landFrame"],new.first_frame(WORDS[8]))
            self.assertNotIn("landOn",row)
        for data in [dict(icon="d"),dict(icon="missing"),dict(icon=[]),dict(title=""),
                     dict(title="a"*25),dict(sub=[]),dict(sub="a"*35),dict(accent=3),
                     dict(accent="#abc"),dict(landOn=1),dict(landOn=0)]:
            with self.assertRaises(ValueError):make(dict(r,**data))
        plan=make(r)
        plan["scenes"]=[dict(frame=0,kind="note",title="a",body="b"),
             dict(r,frame=100,transition="push",landFrame=121)]
        prism.validate_recipe(plan,WORDS,DURATION)
        for data in [dict(frame=125),dict(landFrame=120),dict(landFrame=133),dict(transition="scatter")]:
            with self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[plan["scenes"][0],dict(plan["scenes"][1],**data)]),WORDS,DURATION)

    def test_badge_motion_clock(self):
        if not shutil.which('node'):self.skipTest("Node unavailable")
        scene=(prism.HERE/"starter/scenes.js").read_text(encoding="utf-8")
        stage=(prism.HERE/"stage.js").read_text(encoding="utf-8")
        units=[stage[stage.index("const PI="):stage.index("const at=i=>")],
               scene[scene.index("function badgeTiming("):scene.index("function badgeShot(")]]
        tests="""
const assert=require('node:assert/strict');
const shots=[{frame:0},{frame:72},{frame:152}], D={end:7};
for(let row of [{frame:72},{frame:72,landFrame:104,transition:'push'},
               {frame:72,landFrame:122,transition:'scatter'}]){
  const at=t=>badgeTiming(row,1,t);
  const q=at(72/30);
  assert.equal(q.lift,0);
  assert.equal(q.show,0);
  const x=q.center;
  if(row.landFrame)assert.equal(x,row.landFrame/30);
  for(const n of [1,12,180,776,1,0,-1,-52,-261,-13,-1]){
    const t=x+n/600;
    assert.equal(at(t).show===1,t>=x);
    if(n===-1)assert(at(t).lift>.99&&at(t).lift<1);
  }
  assert.equal(at(x).lift,1);
  assert.equal(at(151/30).lift,0);
  assert.deepEqual(q,at(72/30));
}
const light=rgb=>badgeLighting([[[0,0,0,1,rgb]]]);
assert.deepEqual(light([0,0,0]),{charcoal:false,bounce:1});
assert.deepEqual(light([1,1,1]),{charcoal:true,bounce:0});
assert.deepEqual(light([.88,.495,.33]),{charcoal:false,bounce:0});
assert.throws(()=>badgeLighting([]),/visible symbol/);
"""
        subprocess.run(['node'],input='\n'.join(units)+tests,encoding='utf8',check=True)

    def test_indicator_and_source_clock(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        root=Path(__file__).resolve().parent
        probe="""const fs=require('fs'),assert=require('node:assert/strict')
const js=fs.readFileSync('starter/scenes.js','utf8');
function between(start,end){
  const a=js.indexOf('function '+start+'('), b=js.indexOf('function '+end+'(');
  assert(a>=0&&b>a); return js.slice(a,b);
}
const math="const norm=(t,a,b)=>Math.min(1,Math.max(0,(t-a)/(b-a))),smooth=p=>p*p*(3-2*p);";
const [on,at,pointer]=Function(math+between('recordingActive','timelineShot')+between('spreadTime','spreadShot')+';return [recordingActive,spreadTime,capturePointer]')();
const row={frame:1411,kind:'spread',trim:1.756,media:'take2'};
const start=1411/30,stop=1549/30;
const end={frame:1549,kind:'write',trim:7.162,media:'take2',landFrame:1679};
for(let delta of [-.91,-.12,0,.08,.806,.91]){
  const n={...end,trim:row.trim+stop-start+delta};
  const point=t=>at(row,n,t);
  assert(Math.abs(point(start)-row.trim)<1e-10);
  assert(Math.abs(point(stop)-n.trim)<1e-10);
  for(let j=0;j<552;j++){
    const slope=120*(point(start+(j+1)/120)-point(start+j/120));
    assert(slope>.7&&slope<1.3);
    if(j===0||j===551)assert(Math.abs(slope-1)<.003);
  }
}
for(let fields of [{media:'take1'},{trim:13},{trim:0},{landFrame:undefined},{kind:'spread'}]){
  assert(Math.abs(at(row,{...end,...fields},stop)-(row.trim+stop-start))<1e-10);
}
for(let frame of [0,13,657,10111])for(let rate of [30,60,120]){
  for(let j=-8;j<=8;j++){
    const t=frame/30+j/rate;
    assert.equal(on({landFrame:frame},t),j>=0);
    assert(on({landFrame:frame,output:'finished'},t));
    assert(on({},t));
    const test={frame:frame-12,landFrame:frame};
    const stop=frame/30+2.4;
    if(j<=0){assert.equal(pointer(test,t,stop),22);assert.equal(pointer({...test,trim:.4},t,stop),22);}
    else assert(pointer(test,t,stop)>22);
    assert(Math.abs(pointer(test,stop,stop)-(36+898*2.8/6))<1e-7);
  }
}
"""
        subprocess.run(['node'],input=probe,cwd=root,encoding='utf8',check=True)

class PromptRecipe(unittest.TestCase):
    sample=dict(kind="prompt",title="Editor",excerpt="Color the selected words.",file="Brief.md")
    def plan(self,**changes):
        row={**self.sample,**changes}
        return new.story_plan(dict(images=dict(a="icon.svg",b="photo.jpg"),scenes=[row]),WORDS,DURATION)
    def test_three_prompt_actions(self):
        for action in ("drag","fold","paste"):
            for key in ("Ctrl","Cmd"):
                row=self.plan(action=action,modifier=key,icon="a",accent="#A0204c",status="Running",
                    body="Color the selected words.\nLeave other text alone.")["scenes"][0]
                self.assertEqual((action,key),(row["action"],row["modifier"]))
                self.assertEqual(self.sample["excerpt"],row["excerpt"])
        self.assertNotIn("landFrame",self.plan()["scenes"][0])
    def test_prompt_word_cue_and_layout(self):
        first=dict(self.sample,landOn="ways",full=True)
        plan=new.story_plan(dict(scenes=[first,dict(kind="terminal",on="the on",title="Editor",body="Next")]),WORDS,DURATION)
        self.assertEqual(plan["scenes"][0]["landFrame"],new.first_frame(WORDS[4]))
        self.assertEqual(plan["full"],[[0,new.first_frame(WORDS[7])]])
        self.assertNotIn("landOn",plan["scenes"][0])
    def test_prompt_shape(self):
        for k in ["excerpt","title","status","file","sub"]:
            for v in ["",None,True,"a\nb","x"*71]:
                with self.subTest(field=k,invalid=v),self.assertRaises(ValueError):
                    self.plan(**{k:v})
        for fields in [dict(icon="b"),dict(icon=[]),dict(icon="unknown"),dict(modifier="Alt"),
                       dict(accent="#222"),dict(transition="push"),dict(body="Missing the opening"),
                       dict(action="fade"),dict(action={}),dict(body=[])]:
            with self.subTest(fields=fields),self.assertRaises(ValueError):self.plan(**fields)
    def test_prompt_material_and_title_cue(self):
        """Draw commands must stay finite for short and long prompts in each layout."""
        scene=(prism.HERE/"starter/scenes.js").read_text(encoding="utf8")
        stage=(prism.HERE/"stage.js").read_text(encoding="utf8")
        action=scene[scene.index("const firstPromptAction ="):scene.index("function showPlate(")]
        basics=stage[stage.index("const PI="):stage.index("const at=i=>")]
        fit=stage[stage.index("function fitLines("):]
        fit=fit[:fit.index("\n}")+2]
        scaffold="""
const assert=require('node:assert/strict');
const cache=new Map(),motion={full:true},MONO='mono',WH='white',eye=2750;
const measure=(t,size)=>t.length*size*.61;
const finite=(...args)=>args.forEach(v=>{if(typeof v==='number')assert(Number.isFinite(v));});
const box=finite,segment=finite,paintIcon=finite,mono=finite,cursor=finite,dot=finite;
const promptLine=finite,spinMark=finite,consoleFoot=finite,put=finite,fade=finite;
const centered=finite,floorShade=finite,solid=finite,roundedEdge=finite;
const calls=[],c={drawImage:finite};
const alpha=(v,f)=>{finite(v);if(v>0)f()};
const group=(x,y,z,r,f,a=1)=>{finite(x,y,z,r,a);f()};
const mac=(w,h,title)=>{finite(w,h);calls.push([w,h,title]);};
const buffer=(w,h,f)=>{assert(w>0&&h>0);f();return {width:w,height:h}};
const fixed=(key,w,h,f)=>buffer(w,h,f);
const ringDown=()=>0;
const rig=(x,y,z,s,rx,ry,rz)=>{finite(x,y,z,s,rx,ry,rz);return (a,b,d=0)=>[x+a*s,y+b*s,z+d*s]};
const plane3=(w,h,project)=>{finite(w,h);for(const sign of [-1,1])finite(...project(sign*w/2,sign*h/2))};
"""
        tests="""
for(const full of [true,false])for(const action of ["fold","drag","paste"]){
  motion.full=full;
  for(const lines of [0,2,23,59]){
    cache.clear();
    const row={frame:0,title:"Receiving app",action,excerpt:"Make a chart."};
    row.body=row.excerpt+"\\nData sample".repeat(lines);
    for(let f=0;f<=94;f++){
      calls.length=0;
      promptShot(row,0,f/60,0);
      const visible=calls.find(x=>x[0]===944);
      if(f<70&&visible)assert.equal(visible[2],"");
      if(f>=70)assert.equal(visible[2],row.title);
    }
    if(action==="fold"){
      const v=cache.get("prompt-0-layout");
      assert.equal(v.sheetHeight%v.segments,0);
      assert(v.sheetHeight<=1296&&v.sheetHeight>=342);
      if(!lines)assert(v.sheetHeight<=348);
      if(lines>=23)assert(v.sheetHeight>=900);
    }
  }
}
"""
        subprocess.run(["node"],input="\n".join((basics,fit,action,scaffold,tests)),encoding="utf8",check=True)

    def test_prompt_budget(self):
        plan=self.plan()
        q=plan["scenes"][0]
        for cue in (21,141):
            prism.validate_recipe(dict(plan,scenes=[dict(q,landFrame=cue)]),WORDS,DURATION)
        for cue in (20,142,"21",True,21.3):
            with self.subTest(cue=cue),self.assertRaises(ValueError):
                prism.validate_recipe(dict(plan,scenes=[dict(q,landFrame=cue)]),WORDS,DURATION)
        short=dict(plan,scenes=[q,dict(frame=43,kind="terminal",title="Name",body="Next")])
        with self.assertRaises(ValueError):prism.validate_recipe(short,WORDS,DURATION)
        with self.assertRaises(ValueError):self.plan(landOn="are")
    def test_prompt_selection_and_rejoin_clocks(self):
        scene=(prism.HERE/"starter/scenes.js").read_text(encoding="utf-8")
        action=scene[scene.index("function promptShot("):scene.index("function showPlate(")]
        probe="""
const assert=require("node:assert/strict");
const cache=new Map(),firstPromptAction=null,MONO="Mono",norm=(t,a,b)=>Math.min(1,Math.max(0,(t-a)/(b-a)));
const fitLines=s=>[s],measure=x=>x.length*19;
"""
        # Replace only the painters. The real selection clock and dispatch still run.
        action=action[:action.index("  function promptSheet(")] + """
  return {action,clock,numWords,widths};
}
"""
        probe+=action+"""
for(const frame of [0,96,287]){
  for(const land of [21,26,35,49,141]){
    for(const a of ["drag","paste","fold"]){
      const row={action:a,frame,excerpt:"A sample",body:"A sample\\nwith two lines",landFrame:frame+land};
      const at=j=>promptShot(row,frame?2:0,(frame+land+j)/30,frame/30);
      assert.equal(at(-land).action,a);
      assert.equal(at(-land).numWords,5);
      assert.deepEqual(at(-land).widths,[161]);
      assert.equal(at(-land).clock,0);
      assert(Math.abs(at(0).clock-35/30)<1e-9);
      assert(at(7).clock<1.433);
      assert(at(8).clock>=1.433);
      for(let i=-land+1;i<=9;i++)assert(at(i).clock>at(i-1).clock);
    }
  }
}
"""
        subprocess.run(["node"],input=probe,encoding="utf8",check=True)

if __name__=='__main__':unittest.main(verbosity=2)