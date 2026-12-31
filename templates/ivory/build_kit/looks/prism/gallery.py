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

def preview_clock(info):
    # Older galleries rendered their comparison at 30, even for 60 fps masters.
    rate=info.get("preview_fps",30)
    if rate not in (30,60) or rate>info["fps"]:raise ValueError("Invalid comparison frame rate")
    return rate

def composite(clips,dest,seconds,voice,width,rate=30):
    h=width*16//9
    args=["ffmpeg","-v","error","-n","-nostdin"]
    rows=[]
    for i,clip in enumerate(clips):
        args+=["-threads","2","-i",str(clip)]
        rows.append(f"[{i}:v]fps={rate},scale={width}:{h}:flags=lanczos,setsar=1[v{i}]")
    stack="".join(f"[v{i}]" for i in range(len(clips)))+f"hstack=inputs={len(clips)}:shortest=1[v]"
    args+=["-filter_complex_threads","4","-filter_complex",";".join(rows+[stack]),
        "-map","[v]","-map","0:a:0","-c:a","copy","-c:v","libx264","-threads","6","-crf","16","-preset","fast",
        "-g",str(rate),"-keyint_min",str(rate//2),"-pix_fmt","yuv420p","-movflags","+faststart",
        "-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",str(dest)]
    sp.run(args,check=True)
    if inspect(dest)!=(width*len(clips),h,round(seconds*rate),f"{rate}/1") or sound(dest,seconds)!=voice:
        raise ValueError("Preview must match the master voice and duration exactly")

def edition_source(root,names):
    """Only the project ID and edition names travel with the player."""
    project_id=Path(root).resolve().parents[1].name
    if not project_id.strip() or not names or len(names)!=len(set(names)) or not all(
            re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}",tag) for tag in names):
        raise ValueError("Use the original project and distinct edition names")
    return {"project":project_id,"sets":list(names)}

def display(title,stem,out,pack,cues,width,*,openings=None,origin=None):
    # A second experiment can vary a single action in one locked finish.
    labels=PALETTES
    if openings is not None:
        labels={name:(name,description,accent) for name,description,accent in openings['labels']}
        if len(labels)!=len(pack) or [k for k,_,_ in pack]!=list(labels):
            raise ValueError("Every opening needs a distinct label")
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,19}",k) for k in labels):
            raise ValueError("Use a short single-word label for each opening")
        if openings['finish'] not in PALETTES:raise ValueError("Unknown finish")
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
        label,caption,tint=labels[name]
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
    if openings is not None:
        info["opening"]={"finish":PALETTES[openings['finish']][0],"start":openings["join"],"study":bool(openings.get('study',False))}
    if manifest.is_file():
        old=load(manifest)
        if preview_clock(old)==60:info["preview_fps"]=60
        if old.get("opening")!=info.get("opening") or any(info[k]!=old.get(k) for k in info) or sha(dst)!=old["preview_sha256"]:
            raise FileExistsError("Different set or changed composite. Choose another folder.")
        if old.get("origin") and origin and old["origin"]!=origin:
            raise FileExistsError("This gallery belongs to a different project or set")
        origin=origin or old.get("origin")
    if origin:info["origin"]=origin
    for (src,clip),row in zip(sources,tracks):
        copy(src,clip,row["sha256"])
    if not manifest.is_file():
        if rate==60:info["preview_fps"]=rate
        with tempfile.TemporaryDirectory(dir=out) as temp:
            tempdst=Path(temp)/dst.name
            composite([file for _,file in sources],tempdst,seconds,checks[0][3],width,rate)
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

def phone_views(movie):
    """Stream decoded luma so a longer video never requires a full movie in RAM."""
    import numpy as np
    args=["ffmpeg","-nostdin","-loglevel","error","-xerror","-threads","2","-i",str(movie),
          "-map","0:v:0","-an","-filter_threads","1","-vf","scale=270:480:flags=lanczos,format=gray",
          "-fps_mode","passthrough","-f","rawvideo","pipe:1"]
    size=270*480
    with sp.Popen(args,stdout=sp.PIPE) as decoder:
        try:
            while True:
                pixels=decoder.stdout.read(size)
                if not pixels:break
                if len(pixels)!=size:raise ValueError("Incomplete frame in "+movie.name)
                yield np.frombuffer(pixels,dtype=np.uint8).reshape(480,270)
            if decoder.wait():raise RuntimeError("Could not decode "+str(movie))
        finally:
            if decoder.poll() is None:
                decoder.terminate()
                decoder.wait()

def art_ranges(original,version,rows,fps):
    """Group adjacent frames, leaving the rectangles in master coordinates."""
    from editions import faded_details
    if fps not in (30,60) or not rows:raise ValueError("Expected a complete Prism timeline")
    findings=[]
    for i,(a,b,row) in enumerate(zip(original,version,rows,strict=True)):
        if abs(row["time"]-i/fps)>.0001:raise ValueError("Unexpected frame time")
        boxes=faded_details(a,b,dict(caption=row["cap"],full=row["full"]))
        if not boxes:continue
        if not findings or findings[-1]["last"]!=i-1:
            findings.append({"first":i,"details":[]})
        current=findings[-1]
        current["last"]=i
        current["details"].append({"frame":i,"boxes":boxes})
        mid=(current["first"]+i)//2
        current["at"]=round((mid+.2)/fps,6)
    return findings

def check_art(loc,items,fps):
    """Review the actual master files, including instants between stills."""
    from contextlib import closing
    movies={name:(cert,path) for name,cert,path in items}
    if "original" not in movies or len(movies)<2:
        raise ValueError("For --check-art include Original and another finish")
    control,master=movies["original"]
    rows=load(master.parent/"motion.json")
    if sha(master.parent/"motion.json")!=control["motion"]:raise ValueError("Changed control timeline")
    for name,(cert,path) in movies.items():
        if cert["clock"]!=control["clock"] or cert["audio"]!=control["audio"]:
            raise ValueError("Unmatched clock or audio in "+name)
        if sha(path)!=cert["sha256"]:raise ValueError("Changed movie in "+name)
        if inspect(path)!=(1080,1920,len(rows),f"{fps}/1"):
            raise ValueError("Wrong video dimensions or frame count in "+name)
    review={"fps":fps,"frames":len(rows),"width":270,"height":480,
            "coordinates":[1080,1920],"original":control["sha256"],"compared":{}}
    for name,(cert,path) in movies.items():
        if name=="original":continue
        with closing(phone_views(master)) as a,closing(phone_views(path)) as b:
            ranges=art_ranges(a,b,rows,fps)
        if sha(master)!=control["sha256"] or sha(path)!=cert["sha256"]:
            raise ValueError("A movie changed during comparison")
        label=PALETTES[name][0]
        for span in ranges:
            span["view"]=f'index.html#pair=Original,{label}&at={span["at"]}'
        review["compared"][name]={"sha256":cert["sha256"],"ranges":ranges}
        count=sum(len(span["details"]) for span in ranges)
        print(label,len(rows),"frames compared,",count,"flagged in",len(ranges),"ranges",flush=True)
        for span in ranges[:6]:
            print("  Review",span["first"],"to",span["last"],span["view"],flush=True)
    dest=loc/"artwork-movies.json"
    write_json(dest,review)
    print("Frame review",dest)
    return review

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
    p.add_argument("--check-art",action="store_true",help="Check every frame of the selected finishes against Original for lost contrast")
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
    if args.check_art:
        previous=args.out/"gallery.json"
        if previous.is_file() and preview_clock(load(previous))!=source["fps"]:
            raise ValueError("Use a new output folder for a frame-matched preview of this set")
        check_art(loc,items,source["fps"])
    print(display(args.title,args.stem,args.out.resolve(),items,load(args.cues) if args.cues else None,args.width,
                  origin=edition_source(root,[args.name])))

if __name__=="__main__":main()
