"""Compare opening actions in one finish, or use --compare to combine matched galleries."""
from __future__ import annotations
import argparse,contextlib,re,sys,subprocess as sp
from pathlib import Path
import numpy as np

import gallery as gv
import editions as ed

TINT=("#e8edf2","#91c9ff","#ffad81","#be9ff6","#71d9c0")

def read_take(project,batch,finish):
    root,loc=ed.project(project,batch)
    inputs=ed.load(loc/"inputs.json")
    cert=ed.load(loc/"finished.json")[finish]
    folder=loc/finish
    movie=folder/"movie.mp4"
    for path,proof in [("index.html",inputs["pages"][finish]),("movie.mp4",cert["sha256"]),
                       ("report.json",cert["report"]),("motion.json",cert["motion"])]:
        if ed.sha(folder/path)!=proof:raise ValueError(f"Changed file in {batch} / {finish} / {path}")
    report=ed.load(folder/"report.json")
    if report["issues"] or cert["sha256"]!=report["sha256"] or cert["clock"]!=report["caption_and_cut_clock"]:
        raise ValueError("Review the flagged take before comparing "+batch)
    d=ed.parse_data((folder/"index.html").read_text(encoding="utf-8-sig"))
    if ed.frame_record(ed.load(folder/"motion.json"),d,inputs["fps"])!=cert["clock"]:
        raise ValueError("Caption or camera mismatch in "+batch)
    w,h,n,rate=gv.inspect(movie)
    if (w,h,rate)!=(1080,1920,str(inputs["fps"])+"/1") or n!=round(d["end"]*inputs["fps"]):
        raise ValueError("Unexpected duration or frame rate in "+batch)
    if ed.sound(movie,n/inputs["fps"])!=cert["audio"] or cert["audio"]!=inputs["audio"]:
        raise ValueError("Mixed audio in "+batch)
    combo={k:inputs[k] for k in ("assets","audio","captions","fps")}
    combo.update(frames=n,clock=cert["clock"],lines=d["words"],full=d["full"])
    return cert,movie,combo

@contextlib.contextmanager
def preview(movie):
    # Force identical RGB sampling for every source. Read one frame at a time.
    child=sp.Popen(["ffmpeg","-nostdin","-v","error","-threads","2","-i",str(movie),
                    "-map","0:v:0","-an","-vf","scale=360:640:flags=area,format=rgb24",
                    "-fps_mode","passthrough","-f","rawvideo","pipe:1"],stdout=sp.PIPE)
    try:
        yield child.stdout
        if child.stdout.read(1):raise ValueError("Unexpected extra frames")
        if child.wait():raise ValueError("Could not decode "+str(movie))
    finally:
        if child.poll() is None:child.terminate();child.wait()
        child.stdout.close()

def nextframe(pipe):
    line=pipe.read(360*640*3)
    if len(line)!=360*640*3:raise ValueError("Source ended before its stated duration")
    return np.frombuffer(line,dtype=np.uint8).reshape(640,360,3)

def check_regions(diff,boundary=False):
    # Ignore normal AVC coding variation. A local change can hide in a low mean.
    # Inspect 40 px squares separately and check a smaller strip below a split.
    h,w=diff.shape[:2]
    if h%40:
        diff=np.pad(diff,((0,40-h%40),(0,0),(0,0)),mode="edge")
    blocks=diff.reshape(-1,40,w//40,40,3).mean(axis=(1,3,4))
    avg=float(blocks.mean());peak=float(blocks.max())
    if avg>3.2 or peak>11:
        raise ValueError(("Presenter changed" if boundary else "Different picture after the opening")+
                         f" (mean {avg:.2f}, largest block {peak:.2f})")
    return avg,peak

def compare(files,frames,join,split=None):
    if not 1<=join<frames:raise ValueError("Choose the first shared frame within this movie")
    stats=[dict(first=0,body=0,peak=0,camera=0) for _ in files[1:]]
    with contextlib.ExitStack() as stack:
        sources=[stack.enter_context(preview(f)) for f in files]
        for i in range(frames):
            pictures=[nextframe(src).astype(np.int16) for src in sources]
            for j,shot in enumerate(pictures[1:]):
                delta=np.abs(pictures[0]-shot)
                row=stats[j]
                try:
                    if i<join:
                        art=delta[:373] if split is not None and split[i] else delta
                        row["first"]=max(row["first"],float(art.mean()))
                        if split is not None and split[i]:
                            cam,pk=check_regions(delta[374:],True)
                            row["camera"]=max(row["camera"],cam)
                    else:
                        avg,pk=check_regions(delta)
                        row["body"]=max(row["body"],avg)
                        row["peak"]=max(row["peak"],pk)
                except ValueError as ex:
                    raise ValueError(f"{files[j+1]} / frame {i} / {ex}") from ex
    if min(row["first"] for row in stats)<1.3:
        raise ValueError("An opening appears unchanged at phone size. Check the chosen sets.")
    return stats

def labels(control,alts):
    names=[control]+[label for _,label,_ in alts]
    if not 2<=len(names)<=5:raise ValueError("Compare one to four alternatives")
    if len(set(z.lower() for z in names))!=len(names) or any(not re.fullmatch("[a-zA-Z][a-zA-Z0-9-]{0,19}",tag) for tag in names):
        raise ValueError("Use a different short filename label for every opening")
    descriptions=["Approved opening"]+[s for _,_,s in alts]
    if any(not 1<=len(a.strip())<=52 for a in descriptions):raise ValueError("Describe each opening in up to 52 characters")
    return list(zip(names,descriptions,TINT))

def run(project,control,alternates,finish,join,title,out,width,stem="Prism",label="Control"):
    names=labels(label,alternates)
    keys=[control]+[name for name,_,_ in alternates]
    if len(keys)!=len(set(keys)):raise ValueError("Choose a different version set for each opening")
    if finish not in ed.PALETTES:raise ValueError("Unknown finish")
    takes=[read_take(project,key,finish) for key in keys]
    ref=takes[0][2]
    if any(m!=ref for _,_,m in takes[1:]):
        raise ValueError("Keep media, audio, cut, viewport and caption timing fixed")
    if not 1<=join<ref["frames"]:raise ValueError("Invalid join frame")
    t=join/ref["fps"]
    split=[not any(a<=(i*30//ref["fps"])<b for a,b in ref["full"]) for i in range(join)]
    checks=compare([movie for _,movie,_ in takes],ref["frames"],join,split)
    pack=[(nm[0],item[0],item[1]) for nm,item in zip(names,takes)]
    options=dict(labels=names,join=t,finish=finish)
    target=gv.display(title,stem,out.resolve(),pack,[[0,"Opening"],[t,"Shared cut"]],width,openings=options,origin=gv.edition_source(project,keys))
    receipt=dict(finish=finish,sets=keys,frames=ref["frames"],fps=ref["fps"],join=join,review=checks,
                 movies=[cert["sha256"] for cert,_,_ in takes],
                 samples="360 x 640 RGB, 40 px blocks, every frame",control=takes[0][0]["sha256"])
    ed.write_json(out/"opening-check.json",receipt)
    return target

def same_group(groups):
    """Check that swapping the finish preserves the approved comparison."""
    if not 2<=len(groups)<=len(ed.PALETTES):
        raise ValueError("Choose 2 to 5 opening galleries")
    signatures=[]
    used=set()
    for g in groups:
        cur=g.get("opening") or {}
        name=cur.get("finish")
        if name in used or name not in {item[0] for item in ed.PALETTES.values()} or g.get("finishes"):
            raise ValueError("Use distinct, individual Prism finishes")
        used.add(name)
        lines=[(item["label"],item["caption"],item["tint"]) for item in g["tracks"]]
        if not 2<=len(lines)<=5 or len(set(row[0].casefold() for row in lines))!=len(lines):
            raise ValueError("Use distinct opening labels")
        fields=["fps","seconds","width","audio","clock","title","cues"]
        signatures.append(([g[f] for f in fields],cur["start"],cur["study"],lines,g.get("origin")))
    if any(sig!=signatures[0] for sig in signatures):
        raise ValueError("Match the recording, caption clock, join, master rate, actions, labels, cues and gallery size")
    if len({g['preview_sha256'] for g in groups})!=len(groups):
        raise ValueError("Different finishes must have different previews")

def source_file(folder,name,expected):
    if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*\.mp4",name)
        or (folder/name).is_symlink() or (folder/name).resolve().parent!=folder.resolve()):
        raise ValueError("Use a plain local MP4 filename")
    f=folder/name
    if ed.sha(f)!=expected:raise ValueError("Changed gallery file "+name)
    return f

def compare_galleries(folders,destination):
    """Assemble a new portable folder from checked individual galleries."""
    from tempfile import TemporaryDirectory
    import json
    folders=[Path(d).resolve(strict=True) for d in folders]
    if not 2<=len(folders)<=len(ed.PALETTES):
        raise ValueError("Choose 2 to 5 opening galleries")
    target=Path(destination).absolute()
    if target.exists() or target.is_symlink():raise FileExistsError("Choose a new folder for the combined gallery")
    if not target.resolve().is_relative_to((ed.ROOT/"out").resolve()):raise ValueError("Choose a new directory inside out")
    if any(target.resolve().is_relative_to(folder) for folder in folders):
        raise ValueError("Preserve each individual gallery and choose a separate folder")
    groups=[ed.load(path/"gallery.json") for path in folders]
    same_group(groups)
    receipts=[]
    images=[]
    seen=set()
    for index,(folder,g) in enumerate(zip(folders,groups)):
        meta=ed.load(folder/"opening-check.json")
        act=g["opening"]
        name=act["finish"]
        join=round(act["start"]*g["fps"])
        if (not 0<join<meta["frames"] or join!=meta["join"] or meta["fps"]!=g["fps"] or
            meta["frames"]!=round(g["seconds"]*g["fps"]) or (meta.get("finish") or name).lower()!=name.lower()):
            raise ValueError("Opening receipt does not match "+name)
        clips=g["tracks"]
        if len(meta.get("review",meta.get("checks",[])))!=len(clips)-1:
            raise ValueError("Missing matched-action checks for "+name)
        if act['study']:
            rec=meta.get("receipts",{})
            if (not meta.get('excerpts') or meta.get("audio")!=g["audio"] or
                any(rec.get(row['label'],{}).get('sha')!=row['sha256'] or
                    rec.get(row['label'],{}).get('voice')!=g['audio'] for row in clips)):
                raise ValueError("Missing matching excerpt audio")
        elif meta.get("control")!=clips[0]["sha256"]:
            raise ValueError("Opening receipt does not cover this control")
        elif not meta.get("sets") or len(meta["sets"])!=len(clips) or (receipts and meta["sets"]!=receipts[0]["sets"]):
            raise ValueError("Use the same version sets in the same order for every finish")
        elif "movies" in meta and meta["movies"]!=[row["sha256"] for row in clips]:
            raise ValueError("The chosen movies differ from the checked opening set")
        if not act['study'] and g.get("origin") and g["origin"]["sets"]!=meta["sets"]:
            raise ValueError("The gallery and the checked version sets differ")
        receipts.append(meta)
        sources=[(row,"file",row["sha256"]) for row in clips]+[(g,"preview",g["preview_sha256"])]
        for row,k,digest in sources:
            path=source_file(folder,row[k],digest)
            rate=gv.preview_clock(g)
            expected=((g["width"]*len(clips),g["width"]*16//9,round(g["seconds"]*rate),f"{rate}/1")
                      if k=="preview" else (1080,1920,meta["frames"],str(meta["fps"])+"/1"))
            if gv.inspect(path)!=expected or ed.sound(path,g["seconds"])!=g["audio"]:
                raise ValueError("Different video or soundtrack "+path.name)
            local=path.name if index==0 else name+"/"+path.name
            if local.casefold() in seen:raise ValueError("Duplicate file in one gallery")
            seen.add(local.casefold())
            row[k]=local
            images.append((path,local,digest))
    target.parent.mkdir(exist_ok=True,parents=True)
    joined=dict(groups[0],finishes=groups)
    doc=(ed.HERE/"gallery.html").read_text(encoding="utf-8-sig")
    if doc.count("__PRISM_DATA__")!=1 or "D.finishes" not in doc:raise ValueError("Use the matching Prism viewer")
    data=json.dumps(joined,ensure_ascii=True,allow_nan=False).replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    with TemporaryDirectory(dir=target.parent) as tmp:
        root=Path(tmp)/"gallery"
        root.mkdir()
        for source,path,digest in images:
            (root/path).parent.mkdir(exist_ok=True)
            gv.copy(source,root/path,digest)
        (root/"type").mkdir()
        for file in ["figtree-400.woff2","figtree-700.woff2","jetbrains-mono-latin-500-normal.woff2","LICENSE-figtree.txt","LICENSE-jetbrains-mono.txt"]:
            src=gv.KIT/"fonts"/file
            gv.copy(src,root/"type"/file,ed.sha(src))
        ed.write_json(root/"gallery.json",joined)
        ed.write_json(root/"opening-check.json",dict(receipts[0],finishes=receipts))
        (root/"index.html").write_text(doc.replace("__PRISM_DATA__",data),encoding="utf8")
        if target.exists() or target.is_symlink():raise FileExistsError(target)
        root.rename(target)
    return target/"index.html"


def main():
    if "--compare" in sys.argv[1:]:
        p=argparse.ArgumentParser(description="Switch between finishes on a matched opening comparison.")
        p.add_argument("--compare",required=True,nargs="+",type=Path,metavar="FOLDER",help="Two to five separate opening comparisons")
        p.add_argument("--out",required=True,type=Path,help="New portable viewer folder")
        args=p.parse_args()
        print(compare_galleries(args.compare,args.out))
        return
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project")
    p.add_argument("--control",required=True,help="Existing approved set name")
    p.add_argument("--label",default="Control",help="One word for the approved action")
    p.add_argument("--alt",action="append",nargs=3,metavar=("SET","LABEL","ACTION"),required=True)
    p.add_argument("--finish",choices=tuple(ed.PALETTES),required=True)
    p.add_argument("--join-frame",type=int,required=True,help="Zero-based first shared frame at master fps")
    p.add_argument("--title",default="Opening actions")
    p.add_argument("--stem",default="Prism")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--width",type=int,choices=(270,324,360,432,486,540),default=432)
    args=p.parse_args()
    print(run(args.project,args.control,args.alt,args.finish,args.join_frame,
              args.title,args.out,args.width,args.stem,args.label))

if __name__=="__main__":main()
