"""Offline checks for Prism versions. Run alongside test_prism.py from V3."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess as sp
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gallery
import editions as art

NAMES=["original","frost","arcade","dusk","paper"]
DATA={"end":3.0,"full":[[15,36]],"words":[{"text":"This #10101000 stays."}],
      "images":{"evidence":"assets/confirmed.png"}}

def page():
    runtime=(art.KIT/"stage.js").read_text(encoding="utf-8-sig")
    return "<head></head><script>\nconst D = "+json.dumps(DATA)+";\n"+runtime+"\n</script>"

def row(t,full):
    line=dict(text="Proof",baseline=1000,left=50,right=600,scale=.94)
    return dict(time=t,full=full,samples=1,pointBelow=None,viewport={"x":540},
                cap=dict(start=0,last=0,lines=[line]))

class Editions(unittest.TestCase):
    def test_prompt_editions(self):
        scene=(Path(__file__).parent/"starter/scenes.js").read_text(encoding="utf8")
        data=dict(DATA,content=[dict(frame=0,kind="prompt",action="drag",excerpt="Read this.")])
        src=page().replace(json.dumps(DATA),json.dumps(data))+"\n"+scene
        self.assertEqual(src,art.choose_opening(src,data,None))
        for action in ("drag","paste","fold"):
            actual=art.choose_opening(src,data,action)
            self.assertEqual(art.parse_data(actual),data)
            expected='const firstPromptAction = '+json.dumps(action)+';'
            self.assertEqual(actual.count(expected),1)
            self.assertEqual(actual.replace(expected,"const firstPromptAction = null;"),src)
            for skin in NAMES:
                themed=art.markup(actual,skin,"./")
                self.assertEqual(art.parse_data(themed),data)
                self.assertIn(expected,themed)
            with self.assertRaises(ValueError):art.choose_opening(actual,data,"drag")
        self.assertEqual(data["content"][0]["action"],"drag")

    def test_reject_bad_prompt_overrides(self):
        data=dict(content=[dict(frame=0,kind="prompt")])
        for content in [None,[],{},["prompt"],[dict(frame=0,kind="note")],[dict(frame=8,kind="prompt")]]:
            with self.assertRaisesRegex(ValueError,"first shot"):
                art.choose_opening(page(),dict(content=content),"paste")
        with self.assertRaises(ValueError):art.choose_opening(page(),data,"fold")
        with self.assertRaises(ValueError):art.choose_opening(page(),data,"reveal")

    def test_one_action_per_set(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"project"
            source.mkdir()
            folder=root/"comparisons"
            sample=dict(DATA,content=[dict(kind="prompt",frame=0,action="drag")])
            text=page().replace(json.dumps(DATA),json.dumps(sample))
            text+="\n"+(Path(__file__).parent/"starter/scenes.js").read_text(encoding="utf8")
            f=source/"index.html"
            f.write_text(text,encoding="utf8")
            a,_=art.prepare(source,folder,["paper"],"reel","fold")
            prior=a["paper"].read_bytes()
            with self.assertRaisesRegex(ValueError,"different paper"):
                art.prepare(source,folder,["dusk"],"reel","paste")
            self.assertFalse((folder/"dusk"/"index.html").exists())
            b,_=art.prepare(source,folder,["dusk"],"reel","fold")
            self.assertEqual(list(b),["dusk"])
            self.assertEqual(prior,a["paper"].read_bytes())
            self.assertEqual(text,f.read_text(encoding="utf8"))

    def test_custom_scene_stays_out_of_original(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"P";root.mkdir()
            original="function firstAction(){return 'drag'}\n"
            copy=Path(d)/"fold.js"
            copy.write_text(original.replace("drag","fold"),encoding="utf8")
            js=root/'scenes.js'
            js.write_text(original,encoding="utf8")
            control=page().replace("</script>","\n"+original+"\n</script>")
            (root/"index.html").write_text(control,encoding="utf8")
            pages,data=art.prepare(root,Path(d)/"alt",["paper","dusk"],"reel",
                                    opening_source=("scenes.js",copy))
            self.assertEqual(data,DATA)
            for file in pages.values():
                self.assertIn(copy.read_text(encoding="utf8"),file.read_text(encoding="utf8"))
                self.assertNotIn(original,file.read_text(encoding="utf8"))
            self.assertEqual((root/"index.html").read_text(encoding="utf8"),control)
            self.assertEqual(js.read_text(encoding="utf8"),original)
            copy.write_text(original.replace("drag","paste"),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"already contains"):
                art.prepare(root,Path(d)/"alt",["original"],"reel",opening_source=("scenes.js",copy))
            self.assertFalse((Path(d)/"alt/original").exists())

    def test_custom_reject_stale_and_wrong_file(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            control="\nfunction draw(){}\n"
            js=root/"hook.js";js.write_text(control.strip(),encoding="utf8")
            other=root/"new.js";other.write_text("function draw(){foo()}",encoding="utf8")
            for text,name,f in [(control*2,js.name,other),("stale",js.name,other),
                                 (control,"../hook.js",other),(control,js.name,js)]:
                with self.assertRaises(ValueError):art.custom_opening(root,text,(name,f))
            for bad in ["\n",control,"</SCRIPT>","function draw(){}"]:
                other.write_text(bad,encoding="utf8")
                with self.assertRaises(ValueError):art.custom_opening(root,control,(js.name,other))

    def test_one_override(self):
        with self.assertRaises(ValueError):
            art.prepare(None,None,[],"reel","paste",("scenes.js","other.js"))
        from contextlib import redirect_stderr
        from io import StringIO
        for options in [["--reuse","--master","audio.mp4"],["--opening","fold"]]:
            with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
                art.main(["make","p","--opening-source","scenes.js","other.js"]+options)

    def test_edition_caption_modes(self):
        for mode in ["phone","phrase","reel","reserve","kinetic"]:
            self.assertEqual(art.selected_captions(None,{"captionMode":mode}),mode)
        with self.assertRaisesRegex(ValueError,"offsets"):
            art.selected_captions("kinetic",{"phrases":[{"offset":-1}]})

    def test_kinetic_earlier_selector(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ctl=page().replace("</script>",
                "if(['phone','phrase','reserve','reel'].includes(window.prismProofCaptions)){}\n</script>")
            (root/"index.html").write_text(ctl,encoding="utf8")
            paths,_=art.prepare(root,root/"pages",["original","paper"],"kinetic")
            for f in paths.values():
                self.assertIn("'reel','kinetic'].includes(",f.read_text(encoding="utf8"))
            self.assertEqual((root/"index.html").read_text(encoding="utf8"),ctl)

    def test_speech_match_with_effects(self):
        import numpy as np
        rng=np.random.default_rng(38)
        voice=rng.standard_normal(12000*8)*.15
        mixed=voice*.67+.03*rng.standard_normal(len(voice))
        mixed[3000:4200]+=.21*rng.standard_normal(1200)
        matches=art.compare_speech(voice,mixed)
        self.assertEqual(len(matches),7)
        self.assertTrue(all(abs(r['lag_ms'])<1 for r in matches))

    def test_wrong_take_or_timing(self):
        import numpy as np
        rng=np.random.default_rng(75)
        voice=rng.standard_normal(12000*6)*.18
        for other in [np.roll(voice,400),rng.standard_normal(len(voice)),np.zeros_like(voice),voice[::-1]]:
            with self.assertRaisesRegex(ValueError,"Master speech"):
                art.compare_speech(voice,other)
        with self.assertRaises(ValueError):art.compare_speech(np.zeros_like(voice),voice)

    def test_master_compared_against_project(self):
        from unittest.mock import patch
        root=Path('local/prism')
        with patch.object(art,'voice_hash',return_value='v') as reference,patch('check_render.speech',side_effect=['project','mix']) as pcm,patch.object(art,'compare_speech',return_value=[123]) as align:
            self.assertEqual(art.check_master(root,Path('final.mp4'),'v'),{'match':'same AAC'})
            pcm.assert_not_called()
            self.assertEqual(art.check_master(root,Path('final.mp4'),'alt')['windows'],[123])
            reference.assert_called_with(root/'assets/voice.m4a')
            self.assertEqual(pcm.call_args_list[0].args[0],root/'assets/voice.m4a')
            self.assertEqual(pcm.call_args_list[1].args[0],Path('final.mp4'))
            align.assert_called_once_with('project','mix')

    def test_gallery_request_origin(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"project-abc"/"v2"/"prism"
            origin=gallery.edition_source(root,["first","second"])
            self.assertEqual(origin,{"project":"project-abc","sets":["first","second"]})
            for bad in [[],["one","one"],["a/b"],[".."]]:
                with self.assertRaises(ValueError):gallery.edition_source(root,bad)
        text=(art.HERE/"gallery.html").read_text(encoding="utf8")
        body=text[text.index("function makeRequest("):]
        body=body[:body.index("\n}")+2]
        js="""const T=[{label:"Paper",caption:"Test"}],D={title:"Test",origin:{project:"project-abc",sets:["first"]}};
        const mode="solo",index=0,field={setAttribute:()=>{}},Q=()=>field;
        let act=null;
        """+body+"""
        makeRequest(true);console.log(field.value);
        makeRequest(false);console.log(field.value);
        act={finish:"Frost"};makeRequest(false);console.log(field.value);"""
        hooks,fresh,ref=sp.check_output(["node","-e",js],encoding="utf8").splitlines()
        self.assertIn("project project-abc, set first",hooks)
        self.assertNotIn("project-abc",fresh)
        self.assertIn("project project-abc, set first",ref)

    def test_set(self):
        self.assertEqual(NAMES,art.pathset("set"))
        self.assertEqual(["dusk","frost"],art.pathset("dusk,frost"))
        for name in ("original,original","frost,","cream","../other","",",", "frost, arcade"):
            with self.assertRaises(ValueError):art.pathset(name)
    def test_keep_built_captions(self):
        for name in ("phone","reel","phrase"):
            self.assertEqual(art.selected_captions(None,{"captionMode":name}),name)
        self.assertEqual(art.selected_captions("phone",{"captionMode":"reel"}),"phone")
        with self.assertRaises(ValueError):art.selected_captions(None,{"captionMode":"reserved"})
    def test_default_frame_rate(self):
        from unittest.mock import patch
        with patch.object(art,"project",return_value=("home","loc")), \
             patch.object(art,"prepare",return_value=({},dict(DATA,captionMode="phone"))), \
             patch.object(art,"make") as run,patch("builtins.print"):
            art.main(["make","any-built-project","--master","review.mp4"])
            job=run.call_args.args[-1]
            self.assertEqual((job.fps,job.captions,job.master),(30,"phone",Path("review.mp4")))
            art.main(["make","any-built-project","--fps","60","--captions","reel"])
            job=run.call_args.args[-1]
            self.assertEqual((job.fps,job.captions,job.master),(60,"reel",None))
    def test_frames(self):
        a=row(.5,True)
        b=row(.5,True)
        b["cap"]["lines"][0]["obscured"]=0
        self.assertEqual(art.onframe(a,.5,DATA),art.onframe(b,.5,DATA))
        b["cap"]["lines"][0]["left"]+=.1
        self.assertNotEqual(art.onframe(a,.5,DATA),art.onframe(b,.5,DATA))
        self.assertFalse(art.onframe(row(29/60,False),29/60,DATA)[0])
        self.assertFalse(art.onframe(row(1.2,False),1.2,DATA)[0])
        with self.assertRaises(RuntimeError):art.onframe(row(.5,False),.5,DATA)
        with self.assertRaises(RuntimeError):art.onframe(row(.5,True),31/60,DATA)
        b["cap"]["lines"]=[]
        with self.assertRaises(RuntimeError):art.onframe(b,.5,DATA)
    def test_geometry(self):
        for rate in (30,60):
            rows=[row(f/rate,15<=int(f*30/rate)<36) for f in range(3*rate)]
            first=art.frame_record(rows,DATA,rate)
            rows[0]["viewport"]["x"]=535
            self.assertNotEqual(first,art.frame_record(rows,DATA,rate))
            with self.assertRaises(ValueError):art.frame_record(rows[1:],DATA,rate)
    def test_still_caption_review(self):
        def sample(t,*lines):return {"frame":t,"caption":{"lines":lines}}
        data=[
            sample(0,dict(obscured=.003,faint=.025)),
            sample(8,dict(obscured=.004),dict(obscured=.5)),
            sample(69,dict(faint=.026)),
            sample(109,dict(text="Original split")),
            sample(142,dict(obscured=1,faint=1)),
        ]
        self.assertEqual(art.reading_checks(data),{"check_active":[8,142],"check_secondary":[69,142]})
        self.assertEqual(art.reading_checks([]),{"check_active":[],"check_secondary":[]})

    def test_full_height_caption_matte(self):
        before="fade(0,488,0,582,'#101010','#10101000')"
        after="fade(0,488,0,582,BG,BG+'00')"
        scenes=(art.HERE/"starter/scenes.js").read_text(encoding="utf-8-sig")
        self.assertIn(after,scenes)
        self.assertIn("paintIcon(row.icon,112,161,138,138,color)",scenes)
        for matte in (before,after):
            src=page().replace("</script>","\nif(motion.full)box(-2,-2,1084,586,0,"+matte+");\n</script>")
            for key in NAMES:
                version=art.markup(src,key,"../timed/")
                self.assertIn("box(-2,-2,1084,586,0,"+(matte if key=="original" else after)+");",version)
                self.assertEqual(DATA,art.parse_data(version))
    def test_versions_compile(self):
        src=page()
        for key in NAMES:
            code=art.markup(src,key,"../timed/")
            self.assertEqual(DATA,art.parse_data(code))
            self.assertEqual(code.count("<base "),1)
            self.assertNotIn("__PRISM_EDITION__",code)
            self.assertEqual("PRISM_FINISH" in code,key!="original")
            if key=="original":self.assertEqual(code.replace('<base href="../timed/">',''),src)
            with self.assertRaises(ValueError):art.markup(code,key,"../timed/")
            js=code.split("<script>")[1].split("</script>")[0]
            sp.run(["node","--check"],input=js,encoding="utf-8",check=True)
    def test_window_material(self):
        content=(art.KIT/"objects.js").read_text(encoding="utf-8-sig")
        sample=page().replace("</script>",content+"\n</script>")
        for name in NAMES:
            out=art.markup(sample,name,"../proof/")
            self.assertEqual(out.count("PRISM_FINISH.rim(c,w,h,r,bar,light)"),int(name!="original"))
            self.assertEqual(DATA,art.parse_data(out))
    def test_ink(self):
        for key in NAMES:
            src=art.markup(page(),key,"../proof/")
            detail=src.split("function selection(",1)[1].split("function prepareCaps()",1)[0]
            self.assertEqual("PRISM_FINISH.underline(" in detail,key=="paper")
            self.assertEqual("dot(x-2,y-2," in detail,key!="paper")
            self.assertIn("if(D.captionMode==='phone')return;",detail)
            self.assertIn("D.handles===false",detail)
    def test_built_page(self):
        with self.assertRaises(ValueError):art.markup("<head></head>", "dusk", ".")
        with self.assertRaises(ValueError):art.markup(page(),"unknown",".")
        with self.assertRaises(ValueError):art.markup(page().replace("const BG=", "let BG="),"arcade",".")
    def test_immutable_proof(self):
        with TemporaryDirectory() as temp:
            folder=Path(temp);src=folder/"v2"/"prism";src.mkdir(parents=True)
            (src/"index.html").write_text(page(),encoding="utf-8")
            dest=folder/"qa"/"versions"
            first,data=art.prepare(src,dest,NAMES,"reel")
            self.assertEqual(DATA,data)
            self.assertEqual(first,art.prepare(src,dest,NAMES,"reel")[0])
            first["frost"].write_text("change",encoding="utf8")
            with self.assertRaises(ValueError):art.prepare(src,dest,NAMES,"reel")
            self.assertEqual(first["frost"].read_text(),"change")
            self.assertEqual((src/"index.html").read_text(encoding="utf8"),page())
    def test_variation_changes_hash(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);assets=root/"assets";assets.mkdir()
            (root/"index.html").write_text(page(),encoding="utf8")
            src=assets/"capture.png";src.write_bytes(b"one")
            a=art.identity(root,{},"abc","reel",60)
            src.write_bytes(b"two")
            b=art.identity(root,{},"abc","reel",60)
            self.assertNotEqual(a["assets"],b["assets"])
            self.assertEqual(a["build"],b["build"])
    def test_comparison_rejects_bad_paths(self):
        with TemporaryDirectory() as temp:
            for name in ("../copy", "a b", "C:/media", ""):
                with self.assertRaises(ValueError):
                    gallery.display("Prism",name,Path(temp),[None,None],None,432)
            with self.assertRaises(ValueError):
                gallery.display("Prism","Prism",art.ROOT/"out",[None,None],None,432)
    def test_copy_preserves_edits(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            src=root/"a";dst=root/"b"
            src.write_bytes(b"source")
            gallery.copy(src,dst,art.sha(src))
            gallery.copy(src,dst,art.sha(src))
            dst.write_bytes(b"local")
            with self.assertRaises(FileExistsError):gallery.copy(src,dst,art.sha(src))
            self.assertEqual(dst.read_bytes(),b"local")
    def test_player(self):
        doc=(art.HERE/"gallery.html").read_text(encoding="utf8")
        self.assertEqual(doc.count("__PRISM_DATA__"),1)
        js=doc.rsplit("<script>",1)[1].split("</script>",1)[0]
        sp.run(["node","--check"],input=js,encoding="utf8",check=True)
    def test_opening_cue_precision(self):
        doc=(art.HERE/"gallery.html").read_text(encoding="utf8")
        fn=doc[doc.index("function fmt(s){"):]
        fn=fn[:fn.index("\n}")+2]
        res=sp.check_output(["node","-e",fn+"\nconsole.log(JSON.stringify([0,13/30,25/30,44/30,164/30,989/30,59.999,84.5].map(fmt)))"],encoding="utf8")
        self.assertEqual(json.loads(res),["0.00s","0.43s","0.83s","1.47s","5.47s","32.97s","1:00.00","1:24.50"])

    def test_json(self):
        with TemporaryDirectory() as temp:
            f=Path(temp)/"done.json"
            art.write_json(f,DATA)
            with self.assertRaises(ValueError):art.write_json(f,{"nan":float("nan")})
            self.assertEqual(art.load(f),DATA)

class Artwork(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.page=np.full((480,270),16,dtype=np.uint8)
        self.faded=np.full_like(self.page,240)
        self.row={"frame":90,"full":False,"caption":{"lines":[]}}
        for x in range(60,180,6):
            self.page[120:144,x:x+3]=245
            self.faded[120:144,x:x+3]=249

    def test_lost_wordmark_reports_master_coordinates(self):
        self.assertEqual(art.faded_details(self.page,self.faded,self.row),[[240,480,720,576]])

    def test_reversed_contrast_remains_visible(self):
        self.assertEqual(art.faded_details(self.page,255-self.page,self.row),[])

    def test_existing_contrast_is_not_an_edition_change(self):
        self.assertEqual(art.faded_details(self.faded,self.faded,self.row),[])
        self.assertEqual(art.faded_details(self.page,self.page,self.row),[])

    def test_caption_is_already_covered(self):
        self.row["caption"]["lines"]=[{"baseline":548}]
        self.assertEqual(art.faded_details(self.page,self.faded,self.row),[])

    def test_ignore_camera_but_keep_full_frame(self):
        import numpy as np
        a,b=[np.roll(f,186,axis=0) for f in (self.page,self.faded)]
        self.assertEqual(art.faded_details(a,b,self.row),[])
        self.row["full"]=True
        self.assertEqual(art.faded_details(a,b,self.row),[[240,1224,720,1320]])

    def test_window_edge_can_blend_in(self):
        self.page[:,:]=16
        self.page[120:,62:180]=245
        self.assertEqual(art.faded_details(self.page,self.faded,self.row),[])

    def test_missing_control_leaves_the_requested_set_alone(self):
        for names in (["original"],["paper"],["frost","dusk"]):
            self.assertEqual(art.artwork_checks(dict.fromkeys(names),[self.row],"reel",360),{})

    def test_wrong_dimensions(self):
        with self.assertRaises(ValueError):
            art.faded_details(self.page,self.faded[:360],self.row)

    def test_art_moves_behind_a_dark_surface(self):
        rows=[row(i/60,False) for i in range(9)]
        changes=[self.faded if i in (2,3,4,8) else 255-self.page for i in range(9)]
        spans=gallery.art_ranges(iter([self.page]*9),iter(changes),rows,60)
        self.assertEqual([(s["first"],s["last"],s["at"]) for s in spans],[(2,4,.053333),(8,8,.136667)])
        self.assertEqual(spans[0]["details"][1],dict(frame=3,boxes=[[240,480,720,576]]))

    def test_movie_check_needs_equal_length(self):
        for na,nb,nt in ((1,2,2),(2,1,2),(2,2,1),(1,1,2)):
            with self.subTest(lengths=(na,nb,nt)),self.assertRaises(ValueError):
                gallery.art_ranges([self.page]*na,[self.page]*nb,[row(i/30,False) for i in range(nt)],30)

    def test_movie_check_needs_the_correct_clock(self):
        with self.assertRaisesRegex(ValueError,"frame time"):
            gallery.art_ranges([self.page]*2,[self.faded]*2,[row(0,False),row(1/30,False)],60)
        for fps in (0,24):
            with self.assertRaises(ValueError):
                gallery.art_ranges([self.page],[self.faded],[row(0,False)],fps)
        with self.assertRaises(ValueError):gallery.art_ranges([],[],[],60)

    def test_movie_check_does_not_invent_a_control(self):
        for keys in (["paper"],["original"],["dusk","arcade"]):
            with self.assertRaisesRegex(ValueError,"Original"):
                gallery.check_art(None,[(name,None,None) for name in keys],30)

    def test_preview_clock_and_older_players(self):
        self.assertEqual(gallery.preview_clock(dict(fps=30)),30)
        self.assertEqual(gallery.preview_clock(dict(fps=60)),30)
        self.assertEqual(gallery.preview_clock(dict(fps=60,preview_fps=60)),60)
        for master,preview in [(30,60),(60,45),(60,0)]:
            with self.assertRaises(ValueError):
                gallery.preview_clock(dict(fps=master,preview_fps=preview))

    def test_movie_check_on_a_split(self):
        import numpy as np
        a,b=[np.roll(f,186,axis=0) for f in (self.page,self.faded)]
        spans=gallery.art_ranges([a,a],[b,b],[row(0,False),row(1/30,True)],30)
        self.assertEqual([s["at"] for s in spans],[.04])

if __name__=="__main__":unittest.main(verbosity=2)
