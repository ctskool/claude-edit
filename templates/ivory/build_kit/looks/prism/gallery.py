"""Package checked, local editions in a synchronized viewer. No network requests."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile

from editions import HERE,ROOT,KIT,PALETTES,project,pathset,sha,load,parse_data,sound,write_json

def copy(src,dest,digest):
    if dest.exists():
        if sha(dest)!=digest:raise FileExistsError("A different render already exists at "+str(dest))
        return
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        pending=Path(tmp)/dest.name
        shutil.copy2(src,pending)
        if sha(pending)!=digest:raise ValueError("Source changed while copying "+dest.name)
        pending.rename(dest)

def inspect(path):
    args=["ffprobe","-v","error","-show_entries","stream=codec_name,width,height,nb_frames,r_frame_rate,codec_type,start_time",
          "-of","json",str(path)]
    v,a=json.loads(sp.check_output(args))["streams"]
    if v.get("codec_name")!="h264" or a.get("codec_name")!="aac" or float(v.get("start_time",1))!=0:
        raise ValueError("Unexpected tracks in "+path.name)
    return v["width"],v["height"],int(v["nb_frames"]),v["r_frame_rate"]

def composite(clips,dest,seconds,voice,width):
    h=width*16//9
    args=["ffmpeg","-v","error","-n","-nostdin"]
    rows=[]
    for i,clip in enumerate(clips):
        args+=["-threads","2","-i",str(clip)]
        rows.append(f"[{i}:v]fps=30,scale={width}:{h}:flags=lanczos,setsar=1[v{i}]")
    stack="".join(f"[v{i}]" for i in range(len(clips)))+f"hstack=inputs={len(clips)}:shortest=1[v]"
    args+=["-filter_complex_threads","4","-filter_complex",";".join(rows+[stack]),
        "-map","[v]","-map","0:a:0","-c:a","copy","-c:v","libx264","-threads","6","-crf","16","-preset","fast",
        "-g","30","-keyint_min","15","-pix_fmt","yuv420p","-movflags","+faststart",
        "-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",str(dest)]
    sp.run(args,check=True)
    if inspect(dest)!=(width*len(clips),h,round(seconds*30),"30/1") or sound(dest,seconds)!=voice:
        raise ValueError("Preview must match the master voice and duration exactly")

def display(title,stem,out,pack,cues,width):
    count=len(pack)
    if count<2 or count>5:raise ValueError("Compare between two and five edits")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,60}",stem):raise ValueError("Use a short filename without spaces")
    if not title or len(title)>72:raise ValueError("Give the story a short title")
    if not out.resolve().is_relative_to((ROOT/"out").resolve()) or out.resolve()==(ROOT/"out").resolve():
        raise ValueError("Choose a new directory inside out")
    if out.exists() and any(out.iterdir()) and not (out/"gallery.json").is_file():
        raise FileExistsError("Choose a new directory inside out")
    out.mkdir(parents=True,exist_ok=True)
    tracks=[]; sources=[]; checks=[]
    for name,cert,src in pack:
        if sha(src)!=cert["sha256"]:raise ValueError("Master has changed "+name)
        w,h,frames,fps=inspect(src)
        if w!=1080 or h!=1920 or fps not in ("60/1","30/1"):raise ValueError("Unexpected master geometry")
        rate=int(fps.split("/")[0])
        seconds=frames/rate
        if sound(src,seconds)!=cert["audio"]:raise ValueError("Different voice track "+name)
        checks.append((frames,rate,cert["clock"],cert["audio"]))
        label,caption,tint=PALETTES[name]
        clip=out/f"{stem}-{label}.mp4"
        sources.append((src,clip))
        tracks.append(dict(label=label,caption=caption,tint=tint,file=clip.name,sha256=cert["sha256"]))
    if len(set(checks))!=1:raise ValueError("Different timebase, cuts, captions or audio")
    if not cues:cues=[[0,"Opening"]]
    prev=-1
    for t,desc in cues:
        if not 0<=t<seconds or not t>prev or not isinstance(desc,str) or not 1<=len(desc)<=42:
            raise ValueError("Cues must be ordered and inside the edit")
        prev=t
    dst=out/(stem+"-Together.mp4")
    manifest=out/"gallery.json"
    info=dict(tracks=tracks,preview=dst.name,width=width,seconds=seconds,fps=rate,audio=checks[0][3],clock=checks[0][2])
    if manifest.is_file():
        old=load(manifest)
        if any(info[k]!=old[k] for k in info) or sha(dst)!=old["preview_sha256"]:
            raise FileExistsError("Different set or changed composite. Choose another folder.")
    for (src,clip),row in zip(sources,tracks):
        copy(src,clip,row["sha256"])
    if not manifest.is_file():
        with tempfile.TemporaryDirectory(dir=out) as temp:
            tempdst=Path(temp)/dst.name
            composite([file for _,file in sources],tempdst,seconds,checks[0][3],width)
            tempdst.rename(dst)
    info.update(cues=cues,title=title,preview_sha256=sha(dst))
    doc=(HERE/"gallery.html").read_text(encoding="utf-8-sig")
    if doc.count("__PRISM_DATA__")!=1:raise ValueError("Unexpected viewer file")
    data=json.dumps(info,ensure_ascii=True,allow_nan=False).replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    types=out/"type"
    types.mkdir(exist_ok=True)
    for file in ["figtree-400.woff2","figtree-700.woff2","jetbrains-mono-latin-500-normal.woff2","LICENSE-figtree.txt","LICENSE-jetbrains-mono.txt"]:
        src=KIT/"fonts"/file
        copy(src,types/file,sha(src))
    write_json(manifest,info)
    (out/"index.html").write_text(doc.replace("__PRISM_DATA__",data),encoding="utf8")
    return out/"index.html"

def main():
    p=argparse.ArgumentParser(description="Compare checked Prism editions as one synchronized local movie")
    p.add_argument("project")
    p.add_argument("--name",default="first")
    p.add_argument("--set",dest="editions",default="set")
    p.add_argument("--title",default="Prism editions")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--stem",default="Prism")
    p.add_argument("--width",type=int,choices=[270,360,432,540],default=432)
    p.add_argument("--cues",type=Path,help="Optional JSON array of [seconds, label] rows")
    args=p.parse_args()
    root,loc=project(args.project,args.name)
    done=load(loc/"finished.json")
    source=load(loc/"inputs.json")
    from editions import identity
    current=identity(root,{},source["audio"],source["captions"],source["fps"])
    if any(source[k]!=current[k] for k in ("build","assets")):
        raise ValueError("Rebuild the set from the edited project")
    items=[]
    for name in pathset(args.editions):
        cert=done[name]
        folder=loc/name
        if (sha(folder/"index.html")!=source["pages"][name] or sha(folder/"motion.json")!=cert["motion"]
            or sha(folder/"report.json")!=cert["report"] or cert["audio"]!=source["audio"]):
            raise ValueError("Edition changed "+name)
        report=load(folder/"report.json")
        if report["issues"] or report["caption_and_cut_clock"]!=cert["clock"] or report["sha256"]!=cert["sha256"]:
            raise ValueError("Unverified "+name)
        items.append((name,cert,folder/"movie.mp4"))
    print(display(args.title,args.stem,args.out.resolve(),items,load(args.cues) if args.cues else None,args.width))

if __name__=="__main__":main()
