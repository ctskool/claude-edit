"""Local tests for a constant voice, captions, presenter and body after a changed opening."""
from contextlib import contextmanager
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch
from tempfile import TemporaryDirectory
import io,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import openings as op

def frame(n=0):
    return np.full((640,360,3),n,dtype=np.uint8)

@contextmanager
def data(frames):
    yield io.BytesIO(b"".join(f.tobytes() for f in frames))

class Actions(TestCase):
    def test_names(self):
        self.assertEqual(len(op.labels("First",[("beta","Pick","Lift a row")])),2)
        for bad in [("first","COPY"),("file",""),("../movie","Load"),("gain","A"*84)]:
            with self.assertRaises(ValueError):op.labels("First",[("beta",*bad)])
    def test_samples(self):
        before=frame(37);after=frame(38);first=frame(37);first[:373]=0
        with patch.object(op,"preview",data):
            result=op.compare([[before,before],[first,after]],2,1,[True])
            self.assertEqual(result[0]["body"],1.)
            self.assertEqual(result[0]["camera"],0.)
            self.assertGreater(result[0]["first"],10)
            self.assertGreater(op.compare([[before,before],[frame(21),after]],2,1,[False])[0]["first"],5)
    def test_boundaries(self):
        for j in (-2,0,2,3):
            with self.assertRaises(ValueError):op.compare([],2,j)
    def test_frozen(self):
        with patch.object(op,"preview",data):
            with self.assertRaisesRegex(ValueError,"unchanged"):
                op.compare([[frame(),frame()],[frame(),frame()]],2,1)
    def test_camera(self):
        cam=frame(4);cam[381:410,52:86]=122
        with patch.object(op,"preview",data):
            with self.assertRaisesRegex(ValueError,"Presenter"):
                op.compare([[frame(4),frame()],[cam,frame()]],2,1,[True])
    def test_modified_body(self):
        pic=frame(3);pic[20:68,5:45]=218
        with patch.object(op,"preview",data):
            with self.assertRaisesRegex(ValueError,"frame 2"):
                op.compare([[frame()]*3,[frame(59),frame(2),pic]],3,1,[False])
    def test_short(self):
        with self.assertRaisesRegex(ValueError,"ended"):op.nextframe(io.BytesIO(b"not enough data"))
    def test_disagree(self):
        with TemporaryDirectory() as temp:
            empty=Path(temp)/"no-output"
            pairs=[("second","Drag","Drop one line")]
            for field in ("clock","assets","full","audio","lines","captions","fps"):
                with patch.object(op,"read_take",side_effect=[({},None,{field:1}),({},None,{field:2})]):
                    with self.assertRaisesRegex(ValueError,"Keep media"):op.run("root","base",pairs,"dusk",1,"Title",empty,360)
                self.assertFalse(empty.exists())
    def test_reused_name(self):
        with self.assertRaisesRegex(ValueError,"different version"):
            op.run("root","base",[("base","Drag","An action")],"dusk",1,"Title",None,360)

class Finishes(TestCase):
    def setUp(self):
        from copy import deepcopy
        g=dict(fps=30,seconds=5,width=432,audio="voice",clock="timeline",title="Opening actions",
               cues=[[0,"Start"],[1,"Shared cut"]],preview_sha256="A",
               opening=dict(start=1,study=False,finish="Dusk"),
               tracks=[dict(label=a,caption=a+" the file",tint="#123456") for a in ["Drag","Drop"]])
        self.a=g
        self.b=deepcopy(g)
        self.b.update(preview_sha256="B")
        self.b['opening']['finish']="Paper"
        self.groups=[self.a,self.b]

    def test_matches(self):
        op.same_group(self.groups)
        with self.assertRaisesRegex(ValueError,"2 to 5"):op.same_group([self.a])
    def test_master(self):
        for field in ("fps","seconds","width","audio","clock","title","cues"):
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"Match the recording"):
                op.same_group([self.a,dict(self.b,**{field:"other"})])
    def test_join(self):
        for field in ("start","study"):
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"Match the recording"):
                op.same_group([self.a,dict(self.b,opening=dict(self.b["opening"],**{field:7}))])
    def test_order(self):
        self.b["tracks"].reverse()
        with self.assertRaisesRegex(ValueError,"Match the recording"):op.same_group(self.groups)
    def test_duplicate_label(self):
        self.a["tracks"][0]["label"]="drop"
        with self.assertRaisesRegex(ValueError,"distinct opening"):op.same_group(self.groups)
    def test_duplicate_finish(self):
        with self.assertRaisesRegex(ValueError,"distinct, individual"):op.same_group([self.a,self.a])
    def test_nested(self):
        with self.assertRaisesRegex(ValueError,"individual"):op.same_group([self.a,dict(self.b,finishes=[self.a])])
    def test_same_movie(self):
        self.b["preview_sha256"]=self.a["preview_sha256"]
        with self.assertRaisesRegex(ValueError,"different previews"):op.same_group(self.groups)
    def test_file(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/"Cut-01.mp4"
            path.write_bytes(b"one")
            digest=op.ed.sha(path)
            self.assertEqual(op.source_file(root,path.name,digest),path)
            for f in ["../one.mp4","sub/one.mp4","https://example.com/one.mp4","one.mp4.html",None]:
                with self.assertRaisesRegex(ValueError,"plain local"):op.source_file(root,f,digest)
            path.write_bytes(b"two")
            with self.assertRaisesRegex(ValueError,"Changed gallery"):op.source_file(root,path.name,digest)
    def test_new_destination(self):
        with TemporaryDirectory() as temp:
            a,b=(Path(temp)/d for d in ["a","b"])
            a.mkdir();b.mkdir()
            with self.assertRaisesRegex(ValueError,"2 to 5"):op.compare_galleries([a],b)
            with self.assertRaises(FileExistsError):op.compare_galleries([a,b],a)
            with patch.object(op.ed,"ROOT",Path(temp)):
                with self.assertRaisesRegex(ValueError,"directory inside out"):op.compare_galleries([a,b],Path(temp)/"review")
    def test_nested_folder(self):
        with TemporaryDirectory() as temp:
            a,b=(Path(temp)/"out"/d for d in ["a","b"])
            a.mkdir(parents=True);b.mkdir()
            with patch.object(op.ed,"ROOT",Path(temp)):
                with self.assertRaisesRegex(ValueError,"separate folder"):op.compare_galleries([a,b],a/"combined")
    def test_receipt(self):
        with TemporaryDirectory() as temp:
            def simulated(path):
                if path.name=="gallery.json":return self.a if path.parent.name=="a" else self.b
                return dict(frames=150,join=31,fps=30)
            paths=[Path(temp)/z for z in "ab"]
            for p in paths:p.mkdir()
            with patch.object(op.ed,"load",side_effect=simulated),patch.object(op.ed,"ROOT",Path(temp)):
                with self.assertRaisesRegex(ValueError,"receipt"):op.compare_galleries(paths,Path(temp)/"out"/"viewer")
            self.assertFalse((Path(temp)/"out"/"viewer").exists())

if __name__=="__main__":main(verbosity=2)
