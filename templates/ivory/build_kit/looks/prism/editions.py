"""Local art editions of a built Prism project. Use --help for examples."""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/"tools/gpu_lock.py").is_file() and (p/"templates/ivory").is_dir())
KIT=ROOT/"templates/ivory/build_kit/looks/prism"
sys.path[:0]=[str(ROOT/"tools"),str(KIT)]
import gpu_lock, proof
from playwright.sync_api import sync_playwright

PALETTES={
    "original":("Original","Charcoal, silver and red", "#ff594b"),
    "frost":("Frost","Frosted glass and cobalt", "#5aa6ed"),
    "arcade":("Arcade","Violet grid with cyan light", "#ba8bfc"),
    "dusk":("Dusk","Copper under warm evening light", "#ffb276"),
    "paper":("Paper","Cream stock and vermilion ink", "#ecdfbd")
}
FLAGS=["--allow-file-access-from-files","--disable-background-timer-throttling","--disable-accelerated-video-decode"]

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):
            h.update(b)
    return h.hexdigest()

def once(text,before,after):
    if text.count(before)!=1:
        raise ValueError("Unexpected Prism runtime near "+before[:47]+". Build with the current look first.")
    return text.replace(before,after,1)

def markup(source,skin,baseref):
    """Apply style to drawing functions. Leave URLs, text data, camera and timing alone."""
    if skin not in PALETTES:raise ValueError("Unknown edition "+str(skin))
    if "<base " in source or "const PRISM_FINISH=" in source:raise ValueError("Choose the original Prism build")
    page=once(source,"<head>",'<head><base href="'+html.escape(baseref,quote=True)+'">')
    if skin=="original":return page
    code=(HERE/"finishes.js").read_text(encoding="utf-8-sig")
    code=once(code,"__PRISM_EDITION__",json.dumps(skin))
    boot="const canvas=document.getElementById('stage');"
    before,sep,stage=page.partition(boot)
    if not sep:raise ValueError("Missing Prism canvas")
    # Only change the authored drawing API. The data block above this line
    # may contain transcript punctuation, real images or user-provided copy.
    stage=once(stage,"const BG='#101010',","const BG=PRISM_FINISH.p.base,")
    stage=once(stage,"box(0,0,1080,height,0,BG);","PRISM_FINISH.stage(c,t,height);")
    stage=once(stage,"box(0,0,1080,artHeight,0,BG);","PRISM_FINISH.stage(c,t,height);")
    stage=once(stage,"'#555558','#303033','#10101000'","...PRISM_FINISH.p.ambient")
    stage=stage.replace("'#3e3f41','#303032','#10101000'","...PRISM_FINISH.contact")
    # Keep the contact edge of the rotating cover, plus an edition-specific
    # printed treatment. The physical positions do not change.
    stage=stage.replace("segment(12,0,12,h,'#fff2',2);","PRISM_FINISH.binding(c);segment(12,0,12,h,'#fff2',2);")
    stage=stage.replace("fast?['#4987c9','#9cbee6','#3e73b6']", "fast?[PRISM_FINISH.metal[5],PRISM_FINISH.metal[6],PRISM_FINISH.metal[4]]")
    stage=stage.replace("box(2,2,392,116,7,'#f1f1f1','#d8d8d9',2);","box(2,2,392,116,7,PRISM_FINISH.strip[0],PRISM_FINISH.strip[1],2);")
    stage=stage.replace("size,'#121214',400,'center','Times New Roman'", "size,PRISM_FINISH.strip[2],400,'center','Times New Roman'")
    stage=stage.replace("const color=hour?", "const color=PRISM_FINISH.p.light?PRISM_FINISH.strip[white?0:1]:hour?")
    stage=stage.replace("'#f2f2f300','#f4f5f694','#fffffff2'", "PRISM_FINISH.strip[0]+'00',PRISM_FINISH.strip[1]+'94',PRISM_FINISH.strip[0]+'f2'")
    # Earlier projects had an opaque black matte under full-screen captions.
    # Keep that reserved area in the selected palette for both light editions.
    stage=stage.replace("fade(0,488,0,582,'#101010','#10101000')", "fade(0,488,0,582,BG,BG+'00')")
    stage=stage.replace("'#10101000'","BG+'00'")
    stage=stage.replace("c.fillStyle=fill;","c.fillStyle=PRISM_FINISH.color(fill);")
    stage=stage.replace("c.strokeStyle=stroke;","c.strokeStyle=PRISM_FINISH.color(stroke);")
    stage=once(stage,"c.textBaseline='alphabetic';c.fillStyle=color;",
        "c.textBaseline='alphabetic';c.fillStyle=PRISM_FINISH.lettering(c,color,size);")
    raw="Array.isArray(s)?g.addColorStop(...s):g.addColorStop(i/(stops.length-1),s)"
    if stage.count(raw)<2:raise ValueError("Missing Prism gradient helpers")
    stage=stage.replace(raw,"Array.isArray(s)?g.addColorStop(s[0],PRISM_FINISH.color(s[1])):g.addColorStop(i/(stops.length-1),PRISM_FINISH.color(s))")
    border="box(1.5,1.5,w-3,h-3,r,null,fade(0,0,0,h,'#ffffff21','#ffffff0c','#ffffff03'),1.63);"
    # Custom scene packs can omit the standard window helper altogether.
    if "function mac(w,h,name," in stage:
        stage=once(stage,border,border+"PRISM_FINISH.rim(c,w,h,r,bar,light);")
    a=stage.index("function selection(")
    b=stage.index("function prepareCaps()",a)
    sel=stage[a:b].replace("'#287ef7'","PRISM_FINISH.p.pick").replace("'rgba(37,125,244,.152)'","PRISM_FINISH.p.faint")
    if skin=="paper":
        start=sel.index("  if(f>0)")
        stop=sel.index("\n}",start)
        sel=sel[:start]+"""  PRISM_FINISH.underline(c,x+3,y+h+1,w,eased(age,.062,.178,cubic),
    D.handles===false?0:eased(age,.148,.226,smooth));"""+sel[stop:]
    stage=stage[:a]+sel+stage[b:]
    a=stage.index("function caption(t)")
    b=stage.index("function draw(time)",a)
    cap=stage[a:b]
    start=cap.index("const secondary=")
    stop=cap.index(";",start)
    cap=cap[:start]+"const secondary=held&&!reel?PRISM_FINISH.p.quiet:PRISM_FINISH.p.dim"+cap[stop:]
    cap=once(cap,"a.active?'#fdfdfd':secondary","a.active?PRISM_FINISH.p.ink:secondary")
    cap=once(cap,"ink='#fff'","ink=PRISM_FINISH.p.ink")
    # A pale matte is correct for Frost and Paper. Inspect contrast against
    # both foreground colors rather than counting pale pixels as occlusions.
    cap=once(cap,"if(window.prismAudit&&motion.full){","if(window.prismAudit){")
    start=cap.index("let occupied=0,max=0;")
    stop=cap.index("row.peak=max;",start)+len("row.peak=max;")
    cap=cap[:start]+"""const base=PRISM_FINISH.p;
      const lum=(r,g,b)=>{
        const rgb=[r,g,b].map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);
        return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;
      };
      const ink=[base.ink,held&&!reel?base.quiet:base.dim].map(v=>lum(...v.slice(1).match(/../g).map(a=>parseInt(a,16))));
      let n=0,low=0,faint=0;
      for(let i=0;i<p.length;i+=36){
        const v=lum(p[i],p[i+1],p[i+2]);
        const contrast=q=>(Math.max(q,v)+.05)/(Math.min(q,v)+.05);
        if(contrast(ink[0])<3)low++;
        if(contrast(ink[1])<3)faint++;
        n++;
      }
      row.obscured=low/n;row.faint=faint/n;"""+cap[stop:]
    stage=stage[:a]+cap+stage[b:]
    return before+code+"\n"+boot+stage

def project(path,tag):
    root=Path(path).resolve(strict=True)
    if (root.name.lower()!="prism" or root.parent.name!="v2" or not (root/"index.html").is_file()
          or not root.is_relative_to((ROOT/"work").resolve())):
        raise ValueError("Choose a built work/<id>/v2/prism directory")
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}",tag):
        raise ValueError("Use a short lowercase version set name")
    home=root.parents[1]
    loc=(home/"qa"/"prism-editions"/tag).resolve()
    if not loc.is_relative_to(home):raise ValueError("Choose a local version folder")
    return root,loc

def parse_data(source):
    data=json.JSONDecoder().raw_decode(source.split("const D = ",1)[1])[0]
    if not isinstance(data["full"],list) or not data["words"] or not data["end"]>0:raise ValueError("Invalid Prism build")
    return data

def pathset(names):
    ids=list(PALETTES) if names=="set" else names.split(",")
    if not ids or len(set(ids))!=len(ids) or any(k not in PALETTES for k in ids):
        raise ValueError("Choose set or distinct names from "+", ".join(PALETTES))
    return ids

def write_json(p,data):
    import tempfile
    with tempfile.TemporaryDirectory(dir=p.parent) as tmp:
        safe=Path(tmp)/p.name
        safe.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf8")
        safe.replace(p)

def load(p):return json.loads(p.read_text(encoding="utf-8-sig"))

def choose_opening(source,data,action):
    """Change the motion of the first built-in prompt without rewriting project files."""
    if action is None:return source
    if action not in ("drag","fold","paste"):raise ValueError("Choose drag, fold or paste")
    rows=data.get("content")
    if not isinstance(rows,list) or not rows or not isinstance(rows[0],dict) or rows[0].get("kind")!="prompt" or rows[0].get("frame")!=0:
        raise ValueError("--opening needs a built-in prompt as the first shot. For a custom scene, author the variants in its own source.")
    anchor="\nconst firstPromptAction = null;\nfunction promptShot(row,id,now,start){"
    return once(source,anchor,anchor.replace("null",json.dumps(action)))

def custom_opening(root,source,files):
    """Replace the authored scene file in the in-memory edition page only."""
    if not files:return source
    filename,path=files
    if not re.fullmatch(r"[a-z0-9_-]+\.js",filename):
        raise ValueError("Give a local scene filename, such as scenes.js")
    base=(root/filename).resolve(strict=True)
    alternate=Path(path).resolve(strict=True)
    if (base.parent!=root.resolve() or alternate.suffix.lower()!=".js"
            or base==alternate or not base.is_file() or not alternate.is_file()):
        raise ValueError("Choose a separate .js copy of the authored scene file")
    old=base.read_text(encoding="utf-8-sig")
    new=alternate.read_text(encoding="utf-8-sig")
    if not old.strip() or not new.strip() or old.strip()==new.strip():
        raise ValueError("Author a different opening in the separate copy")
    if re.search(r"</script\b",new,re.I):
        raise ValueError("Escape closing script tags in scene source")
    # Page generation joins the runtime, scene files and startup with newlines.
    # Require the whole current file, exactly once. Refuse a stale or ambiguous build.
    target="\n"+old+"\n"
    if source.count(target)!=1:
        raise ValueError(filename+" differs from its approved build or is ambiguous. Check the source and the control before rendering.")
    return source.replace(target,"\n"+new+"\n",1)

def prepare(root,loc,ids,style,opening=None,opening_source=None):
    if opening and opening_source:raise ValueError("Choose one opening override")
    source=(root/"index.html").read_text(encoding="utf-8-sig")
    data=parse_data(source)
    source=choose_opening(source,data,opening)
    source=custom_opening(root,source,opening_source)
    if selected_captions(style,data)=="kinetic":
        # Also support earlier projects whose main runtime knows kinetic
        # but whose preview selector allowed only the four held modes.
        allowed="['phone','phrase','reserve','reel'].includes(window.prismProofCaptions)"
        if allowed in source:source=once(source,allowed,allowed.replace("'reel'","'reel','kinetic'"))
    loc.mkdir(parents=True,exist_ok=True)
    # Validate the whole set before adding a new finish. A second command
    # must not put one action in Paper and another in Dusk under one name.
    pages={}
    pending=[]
    others=[k for k in PALETTES if k not in ids and (loc/k/"index.html").exists()]
    for key in [*ids,*others]:
        place=(loc/key).resolve()
        if not place.is_relative_to(loc):raise ValueError("Invalid edition destination")
        path=place/"index.html"
        rel=quote(os.path.relpath(root,place).replace("\\","/"),safe="/.-_")+"/"
        made=markup(source,key,rel)
        if parse_data(made)!=data:raise RuntimeError("Clock or content changed in "+key)
        if path.exists() and path.read_text(encoding="utf8")!=made:
            raise ValueError(f"Set {loc.name} already contains a different {key}. Choose a new --name.")
        if key in ids:
            pages[key]=path
            if not path.exists():pending.append((path,made))
    for path,made in pending:
        path.parent.mkdir(exist_ok=True)
        with path.open("x",encoding="utf8") as stream:stream.write(made)
    return pages,data

def tab(br,path,style,errs,width=1080):
    page=br.new_page(viewport={"width":1080,"height":1920})
    page.on("pageerror",lambda e:errs.append(str(e)))
    page.on("console",lambda x:errs.append(x.text) if x.type=="error" else None)
    page.add_init_script("window.prismAudit=true;window.prismProofCaptions="+json.dumps(style)+";")
    page.goto(path.as_uri(),wait_until="load",timeout=45000)
    page.wait_for_function("()=>Boolean(window.prism||window.prismError)",polling=100,timeout=30000)
    if page.evaluate("window.prismError") or errs:raise RuntimeError(errs or page.evaluate("window.prismError"))
    if page.evaluate("window.prismCaptionsLoaded")!=style:raise RuntimeError("Caption mode mismatch")
    page.evaluate("w=>{const e=document.createElement('canvas');e.width=w;e.height=w/9*16;window.testCanvas=e}",width)
    probe=page.evaluate("""()=>{
      const gl=document.createElement('canvas').getContext('webgl2');
      if(!gl)return 'canvas';
      const ext=gl.getExtension('WEBGL_debug_renderer_info');
      return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'WebGL 2';
    }""")
    if probe!="canvas" and "SwiftShader" not in probe:raise RuntimeError("Software renderer unavailable")
    return page

def onframe(meta,sec,data):
    n=math.floor(sec*30+.0001)
    full=any(a<=n<b for a,b in data["full"])
    if meta["full"]!=full or abs(meta["time"]-sec)>.0001:raise RuntimeError("Timing changed")
    if not meta["cap"]["lines"]:raise RuntimeError("Missing captions")
    cap=meta["cap"]
    rows=[[r["text"],r["baseline"],r["left"],r["right"],r["scale"]] for r in cap["lines"]]
    return [full,cap["start"],cap["last"],rows,meta["samples"],meta["viewport"],meta["pointBelow"]]

def reading_checks(results):
    """Separate caption timing from visibility. Keep all frames for review."""
    active,dim=[],[]
    for frame in results:
        lines=frame["caption"]["lines"]
        if any(line.get("obscured",0)>.003 for line in lines):
            active.append(frame["frame"])
        if any(line.get("faint",0)>.025 for line in lines):
            dim.append(frame["frame"])
    return {"check_active":active,"check_secondary":dim}

def artwork_samples(folder,rows,style,width):
    """Sample the rendered PNGs. A phone view keeps work bounded at full HD."""
    import numpy as np
    for pos in range(0,len(rows),12):
        batch=rows[pos:pos+12]
        pixels=b"".join((folder/f"{style}-{width}-{row['frame']:06}.png").read_bytes() for row in batch)
        call=["ffmpeg","-nostdin","-loglevel","error","-threads","2","-filter_threads","1",
              "-f","image2pipe","-c:v","png","-i","pipe:0","-an","-vf","scale=270:480:flags=area,format=gray",
              "-frames:v",str(len(batch)),"-f","rawvideo","-threads","1","pipe:1"]
        data=sp.run(call,input=pixels,stdout=sp.PIPE,check=True).stdout
        if len(data)!=270*480*len(batch):
            raise RuntimeError("Could not read all the edition stills")
        yield from np.frombuffer(data,dtype=np.uint8).reshape(len(batch),480,270)

def faded_details(original,edition,row):
    """Point out detail that nearly vanished on a different ground."""
    import numpy as np
    if original.shape!=(480,270) or edition.shape!=original.shape:
        raise ValueError("Unexpected phone view")
    # Work in six-pixel cells. Exclude the camera, the caption line itself
    # and the extra room for letters with descenders and the selection box.
    stop=480 if row["full"] else 280
    height=(stop//6)*6
    def cells(frame):
        return frame[:height].reshape(height//6,6,45,6).transpose(0,2,1,3)
    a,b=cells(original),cells(edition)
    def edge(c):
        return c.max(axis=(2,3))-c.min(axis=(2,3))
    # The whole new cell must be quiet. A polarity flip with equivalent
    # contrast, such as black type on Paper, is fine.
    suspect=(edge(a)>=114)&(edge(b)<=45)
    for line in row["caption"]["lines"]:
        top=max(0,int((line["baseline"]-88)//24))
        bottom=min(len(suspect),int((line["baseline"]+41)//24+1))
        suspect[top:bottom,:]=False
    # Only flag groups of adjoining cells. A glint or a small texture
    # change on its own does not merit a review of a whole shot.
    padded=np.pad(suspect.astype(np.int16),1)
    near=sum(padded[y:y+height//6,x:x+45] for y in range(3) for x in range(3))
    points=set(zip(*np.nonzero(suspect&(near>=3))))
    groups=[]
    while points:
        seed=points.pop()
        found=[seed]
        for y,x in found:
            for v in range(y-1,y+2):
                for u in range(x-1,x+2):
                    if (v,u) in points:
                        points.remove((v,u))
                        found.append((v,u))
        if len(found)<6:continue
        ys,xs=zip(*found)
        wide,tall=max(xs)+1-min(xs),max(ys)+1-min(ys)
        if min(wide,tall)<2 or len(found)<.33*wide*tall:continue
        # A window edge may legitimately melt into the page. Keep
        # concentrated changes with internal strokes, such as a wordmark.
        patch=original[6*min(ys):6*(max(ys)+1),6*min(xs):6*(max(xs)+1)]
        strokes=np.count_nonzero((patch[:,1:]>128)!=(patch[:,:-1]>128),axis=1)
        if (strokes>=4).sum()<2:continue
        groups.append([int(min(xs)*24),int(min(ys)*24),int((max(xs)+1)*24),int((max(ys)+1)*24)])
    return sorted(groups)

def artwork_checks(pages,rows,style,width):
    """The shared Original is optional. A subset must stay a subset."""
    if "original" not in pages or len(pages)<2:return {}
    truth=pages["original"].parent
    reads={}
    for name,page in pages.items():
        if name=="original":continue
        regions=[]
        for row,a,b in zip(rows,artwork_samples(truth,rows,style,width),
                           artwork_samples(page.parent,rows,style,width),strict=True):
            boxes=faded_details(a,b,row)
            if boxes:regions.append({"frame":row["frame"],"boxes":boxes})
        reads[name]=regions
    return reads

def stills(loc,pages,style,data,times,width):
    frames=sorted(set(round(t*60) for t in times))
    if not frames or frames[0]<0 or frames[-1]>=round(data["end"]*60):
        raise ValueError("Choose valid times from this edit")
    truth={}
    sampled={}
    with gpu_lock.held("Prism edition stills "+loc.name),sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,args=FLAGS)
        try:
            for name,path in pages.items():
                errors=[]
                page=tab(browser,path,style,errors,width)
                results=[]
                for f in frames:
                    png,m=page.evaluate(proof.FRAME,[f/60,width,"inspect"])
                    if errors:raise RuntimeError(errors[:3])
                    record=onframe(m,f/60,data)
                    if truth.setdefault(f,record)!=record:raise RuntimeError(f"Changed caption in {name} at frame {f}")
                    (path.parent/f"{style}-{width}-{f:06}.png").write_bytes(base64.b64decode(png))
                    results.append({"frame":f,"caption":m["cap"],"full":m["full"]})
                write_json(path.parent/f"frames-{style}-{width}.json",results)
                sampled[name]=results
                checks=reading_checks(results)
                write_json(path.parent/f"reading-{style}-{width}.json",checks)
                page.close()
                print(name,len(results),"frames matched the caption timing",flush=True)
                for key,items in checks.items():
                    if items:
                        print("Review",name,key,"at frames",items,"in the stills folder",flush=True)
        finally:browser.close()
    # Check the actual rendered art as well as the caption diagnostics.
    if "original" in sampled and len(pages)>1:
        for name,regions in artwork_checks(pages,sampled["original"],style,width).items():
            path=pages[name].parent/f"reading-{style}-{width}.json"
            checks=reading_checks(sampled[name])
            checks["check_art"]=[v["frame"] for v in regions]
            checks["art_regions"]=regions
            write_json(path,checks)
            if regions:
                print("Review",name,"check_art at frames",checks["check_art"],"in the stills folder",flush=True)

def voice_hash(path):
    r=sp.run(["ffmpeg","-nostdin","-v","error","-i",str(path),"-map","0:a:0","-c:a","copy",
              "-f","hash","-hash","sha256","-"],capture_output=True,text=True,check=True)
    return r.stdout.strip().split("=")[-1]

def sound(path,seconds):
    args=["ffprobe","-v","error","-select_streams","a:0","-show_entries",
          "stream=codec_name,duration,start_time,sample_rate","-of","json",str(path)]
    streams=json.loads(sp.check_output(args))["streams"]
    if (len(streams)!=1 or streams[0]["codec_name"]!="aac" or
        abs(float(streams[0].get("start_time",1)))>1/48000 or
        abs(float(streams[0]["duration"])-seconds)>1/30):
        raise ValueError("Choose a time-matched Prism master with a complete AAC track")
    return voice_hash(path)

def artwork(path,ticks,stride,workers,style):
    # One lock and bounded queues, with an independent page per rendering worker.
    import threading,queue,traceback
    cancel=threading.Event()
    mail=[queue.Queue(maxsize=3) for _ in range(workers)]
    def put(k,row):
        while not cancel.is_set():
            try:
                mail[k].put(row,timeout=.5)
                return
            except queue.Full:
                pass
    def run(k):
        try:
            with sync_playwright() as pw:
                errors=[]
                browser=pw.chromium.launch(headless=True,args=FLAGS)
                try:
                    page=tab(browser,path,style,errors)
                    for f in range(k*stride,ticks,workers*stride):
                        if cancel.is_set():break
                        png,meta=page.evaluate(proof.FRAME,[f/60,1080,"proof"])
                        if errors:raise RuntimeError(errors[:3])
                        put(k,(f,base64.b64decode(png),meta))
                finally:browser.close()
        except Exception:
            put(k,(-1,None,traceback.format_exc()))
    threads=[threading.Thread(target=run,args=(k,),daemon=True) for k in range(workers)]
    for job in threads:job.start()
    try:
        for k,f in enumerate(range(0,ticks,stride)):
            n,png,m=mail[k%workers].get(timeout=210)
            if n<0:raise RuntimeError(m)
            if n!=f:raise RuntimeError("Out-of-order exposure")
            yield n,png,m
    finally:
        cancel.set()
        for job in threads:job.join(timeout=60)

def camera_mix(root,voice,data,dest,fps):
    period=round(data["end"]*60)/60
    mask="+".join(f"gte(t+0.0001,{a/30:.8f})*lt(t+0.0001,{b/30:.8f})" for a,b in data["full"]) or "0"
    graph=("[0:v]scale=flags=accurate_rnd+full_chroma_int:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p[art];"
          f"[1:v]fps={fps},scale=1080:800:flags=lanczos,format=yuv420p[camera];"
          f"[art][camera]overlay=0:1120:enable='not({mask})':eof_action=repeat[out]")
    command=["ffmpeg","-nostdin","-v","error","-n","-threads","2","-f","image2pipe","-framerate",str(fps),
        "-c:v","png","-i","-","-t",str(period),"-threads","2","-i",str(root/"assets/wide.mp4"),"-i",str(voice),
        "-filter_complex_threads","2","-filter_complex",graph,"-map","[out]","-map","2:a:0","-c:v","libx264",
        "-threads","5","-preset","fast","-crf","14","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
        "-c:a","copy","-movflags","+faststart","-t",str(period),str(dest)]
    return sp.Popen(command,stdin=sp.PIPE)

def identity(root,pages,voice,style,fps):
    # Genuine source files are shared, so a cache hit must include their content.
    inputs=sorted(p for p in (root/"assets").rglob("*") if p.is_file() and p.suffix.lower()!=".wav")
    h=hashlib.sha256()
    for src in inputs:
        h.update(src.relative_to(root).as_posix().encode()+b"\0"+sha(src).encode())
    return {"build":sha(root/"index.html"),"assets":h.hexdigest(),"audio":voice,
            "captions":style,"fps":fps,"renderer":sha(Path(__file__)),
            "pages":{k:sha(v) for k,v in pages.items()}}

def frame_record(rows,data,fps):
    ticks=round(data["end"]*fps)
    if len(rows)!=ticks:raise ValueError("Frame count differs from the composition")
    clock=[onframe(m,i/fps,data) for i,m in enumerate(rows)]
    return hashlib.sha256(json.dumps(clock,ensure_ascii=False).encode("utf8")).hexdigest()

def audit_one(root,data,voice,path,motion,fps,reference):
    from types import SimpleNamespace
    from check_render import examine
    spec=SimpleNamespace(END=data["end"],FULL=data["full"],VOICE=voice,OUT=root,WORDS=root.parents[1]/"words.json")
    report=examine(spec,path,motion,None,fps)
    if voice_hash(path)!=reference:raise ValueError("Encoded audio differs from the approved clock")
    rows=load(motion)
    record=frame_record(rows,data,fps)
    report["audio_packets"]=reference
    report["caption_and_cut_clock"]=record
    report["dim_text_reviews"]=[i for i,row in enumerate(rows) if any(
        r.get("faint",0)>.025 for r in row["cap"]["lines"])]
    return report

def compare_speech(reference,mix):
    """Check the cut independently of the AAC file chosen for all versions."""
    from check_render import sync
    samples=sync(reference,mix)
    # Use the comparison threshold for speech under an effects mix. At
    # least half the active samples must match, and every strong peak
    # must fall within the normal master sync tolerance.
    good=[row for row in samples if row["correlation"]>=.79]
    if (not good or 2*len(good)<len(samples)
            or any(abs(row["lag_ms"])>8 for row in good)):
        raise ValueError("Master speech does not match the project voice and edits. Check the approved mix and timing before rendering.")
    return samples

def check_master(root,master,digest):
    from check_render import speech
    voice=root/"assets/voice.m4a"
    if digest==voice_hash(voice):return {"match":"same AAC"}
    readings=compare_speech(speech(voice),speech(master))
    return {"match":"aligned mix","windows":readings}

def make(root,loc,pages,data,args):
    import tempfile,shutil
    voice=(Path(args.master).resolve(strict=True) if args.master else root/"assets/voice.m4a")
    fps=args.fps
    reference=sound(voice,data["end"])
    origin=check_master(root,voice,reference) if args.master else {"match":"project voice"}
    new=identity(root,pages,reference,args.captions,fps)
    manifest=loc/"inputs.json"
    if manifest.exists():
        prev=load(manifest)
        if any(prev[k]!=new[k] for k in new if k!="pages"):
            raise ValueError(f"Different source, clock or program in {loc.name}. Choose a fresh --name.")
        for k,v in prev["pages"].items():
            if new["pages"].setdefault(k,v)!=v:raise ValueError("An edition page changed")
    write_json(manifest,new)
    n=round(data["end"]*60)
    report_path=loc/"finished.json"
    saved=load(report_path) if report_path.exists() else {}
    # Never treat a partial or an old render as a completion.
    for name,meta in saved.items():
        if name not in PALETTES:raise ValueError("Unexpected edition")
        folder=loc/name
        if (sha(folder/"index.html")!=new["pages"][name] or sha(folder/"movie.mp4")!=meta["sha256"]
                or sha(folder/"motion.json")!=meta["motion"] or sha(folder/"report.json")!=meta["report"]):
            raise ValueError("Changed output. Give the next set a new name.")
        if meta["audio"]!=reference:raise ValueError("Sound origin changed")
    golden=next(iter(saved.values()))["clock"] if saved else None
    for name,path in pages.items():
        folder=path.parent
        if name in saved:
            print(name,"verified cached master",flush=True)
            continue
        print(name,loc.name,"starting",flush=True)
        with tempfile.TemporaryDirectory(dir=folder,prefix=".frames-") as tmp:
            movie=Path(tmp)/"movie.mp4"
            meta=Path(tmp)/"motion.json"
            original=False
            if args.reuse and args.master and name=="original":
                # Reuse only checked renders from exactly this Prism project.
                cert=voice.with_name("report.json")
                track=voice.with_name("motion.json")
                if (not voice.is_relative_to(root.parents[1]/"qa") or not cert.is_file() or not track.is_file()):
                    raise ValueError("Use a checked Prism master for --reuse")
                check=load(cert)
                g=load(voice.with_name("graphics.json"))
                current=hashlib.sha256((root/"index.html").read_text(encoding="utf-8-sig").encode("utf8")).hexdigest()
                if (g.get("html_sha256")!=current or g.get("captions")!=args.captions or
                    g.get("width")!=1080 or check.get("motion_sha256")!=sha(track)):
                    raise ValueError("The approved picture, motion log or caption mode differs from this page")
                if check["issues"] or check["sha256"]!=sha(voice) or check.get("fps")!=fps:
                    raise ValueError("Original master is unverified or has a different clock")
                shutil.copy2(voice,movie)
                shutil.copy2(track,meta)
                original=True
            if not original:
                with gpu_lock.held("Prism edition "+root.parents[1].name+" "+name):
                    out=camera_mix(root,voice,data,movie,fps)
                    rows=[]
                    start=time.monotonic()
                    stream=artwork(path,n,60//fps,args.workers,args.captions)
                    try:
                        for f,png,m in stream:
                            onframe(m,f/60,data)
                            out.stdin.write(png)
                            rows.append(m)
                            if len(rows)%120==1:print(name,len(rows),"/",round(n*fps/60),round(time.monotonic()-start,1),"s",flush=True)
                        out.stdin.close()
                        if out.wait():raise RuntimeError("Could not write "+name)
                    finally:
                        if out.poll() is None:
                            out.terminate()
                            out.wait()
                        stream.close()
                write_json(meta,rows)
            report=audit_one(root,data,voice,movie,meta,fps,reference)
            report["voice_source"]=origin
            if report["issues"]:
                write_json(folder/"inspect.json",report)
                raise RuntimeError(f"Check {name} before delivery. "+str(report["issues"][:3]))
            if golden is None:golden=report["caption_and_cut_clock"]
            if golden!=report["caption_and_cut_clock"]:raise RuntimeError("Caption timing or layout drift in "+name)
            check=identity(root,{name:path},reference,args.captions,fps)
            if check["pages"][name]!=new["pages"][name] or any(check[k]!=new[k] for k in check if k!="pages"):
                raise ValueError("Composition changed during the render")
            for file in (movie,meta):
                dest=folder/file.name
                if dest.exists() and sha(dest)!=sha(file):raise FileExistsError(dest)
                if not dest.exists():file.replace(dest)
            write_json(folder/"report.json",report)
            saved[name]={"sha256":sha(folder/"movie.mp4"),"motion":sha(folder/"motion.json"),
                         "report":sha(folder/"report.json"),"audio":reference,"clock":golden}
            write_json(report_path,saved)
            print(name,"checked",report["frames"],"frames",flush=True)
    return saved


def selected_captions(mode,data):
    choice=mode or data.get("captionMode","reel")
    if choice=="kinetic" and any(r.get("offset") for r in data.get("phrases",[])):
        raise ValueError("Kinetic uses word timings. Keep the approved caption mode for a cut with phrase offsets.")
    if choice not in ("reel","phone","phrase","reserve","kinetic"):
        raise ValueError(f"The build uses {choice!r}. Choose a supported caption plan explicitly before comparing versions.")
    return choice

def main(argv=None):
    p=argparse.ArgumentParser(description="Create local Prism editions with one caption plan and camera.")
    p.add_argument("action",choices=["list","pages","stills","make"])
    p.add_argument("project",nargs="?")
    p.add_argument("--set",dest="names",default="set",help="set or comma-separated finish names")
    p.add_argument("--name",default="first")
    p.add_argument("--captions",choices=["reel","phone","phrase","reserve","kinetic"],help="By default keep the built Prism caption mode")
    action=p.add_mutually_exclusive_group()
    action.add_argument("--opening-source",nargs=2,metavar=("SCENE","COPY"),help="Use a separate authored .js copy in this comparison. Leave the approved scene and build unchanged.")
    action.add_argument("--opening",choices=["drag","fold","paste"],help="Override the action of the first built-in prompt in this new edition set only")
    p.add_argument("--times",nargs="+",type=float)
    p.add_argument("--width",type=int,choices=[270,360,540,720,1080],default=360)
    p.add_argument("--master",type=Path,help="Copy the complete encoded voice track from a checked master")
    p.add_argument("--reuse",action="store_true",help="Reuse a matching checked Prism original as the control")
    p.add_argument("--workers",type=int,choices=range(1,7),default=3)
    p.add_argument("--fps",type=int,choices=[30,60],default=30,help="30 for regular V3 delivery. Choose 60 for a motion study or an explicit 60 fps output")
    args=p.parse_args(argv)
    if (args.opening or args.opening_source) and (args.reuse or args.action=="list"):p.error("Opening overrides need a new render or preview of a built project")
    if args.reuse and not args.master:p.error("--reuse needs a master")
    ids=pathset(args.names)
    if args.action=="list":
        for k in ids:print(k.ljust(10),PALETTES[k][1])
        return
    if not args.project:p.error("Provide the path to a built Prism project")
    root,loc=project(args.project,args.name)
    pages,data=prepare(root,loc,ids,args.captions,args.opening,args.opening_source)
    args.captions=selected_captions(args.captions,data)
    if args.action=="stills":
        times=args.times or [data["end"]*x for x in (.031,.144,.322,.543,.732,.946)]
        stills(loc,pages,args.captions,data,times,args.width)
    if args.action=='make':
        if args.master:print("Copying AAC from",args.master,flush=True)
        else:print("Voice-only proof. To keep an approved mix, specify its --master in a new set.",flush=True)
        print("Prism",args.captions,args.fps,"fps",flush=True)
        make(root,loc,pages,data,args)
    print(loc)

if __name__=="__main__":main()
