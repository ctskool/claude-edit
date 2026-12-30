"""Offline checks for Prism versions. Run alongside test_prism.py from V3."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess as sp
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import editions as art
import gallery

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
    def test_json(self):
        with TemporaryDirectory() as temp:
            f=Path(temp)/"done.json"
            art.write_json(f,DATA)
            with self.assertRaises(ValueError):art.write_json(f,{"nan":float("nan")})
            self.assertEqual(art.load(f),DATA)

if __name__=="__main__":unittest.main(verbosity=2)
