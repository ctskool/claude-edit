"""Local, deterministic inspection of Prism's stage. Production handoffs use player."""
import json, math, os, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from base64 import b64decode

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT/"tools"))
import gpu_lock

# Seeking the public timeline (including reverse seeks) exercises the same property
# setter the HyperFrames renderer uses. All pixels come from the local composition.
FRAME = """async ([time,width,mode])=>{
 const tl=window.__timelines.prism;
 tl.seek(time,true);
 const {canvas,motion}=window.prism;
 if (Math.abs(motion.time-time)>.017) throw Error('Stale frame: '+motion.time+' vs '+time);
 const output=mode==='inspect'||width!==1080?window.testCanvas:canvas;
 if(output!==canvas){
    const ctx=output.getContext('2d');
    ctx.imageSmoothingQuality='high';
    ctx.clearRect(0,0,output.width,output.height);
    if(mode==='inspect'&&!motion.full){
       const host=document.getElementById('host');
       if(host.error)throw Error('Camera decode failed '+host.error.message);
       const wanted=(Math.floor(motion.time*30+.0001)+.33)/30;
       if(Math.abs(host.currentTime-wanted)>.0001||host.readyState<2)await new Promise((ok,bad)=>{
          const timer=setTimeout(()=>bad(Error('Camera seek stalled at '+wanted)),5000);
          host.addEventListener('seeked',()=>{clearTimeout(timer);ok()},{once:true});
          host.currentTime=wanted;
       });
       ctx.drawImage(host,0,1120*width/1080,width,800*width/1080);
    }
    ctx.drawImage(canvas,0,0,output.width,output.height);
 }
 return [mode==='audit'?'':output.toDataURL('image/png').split(',')[1],motion];
}"""


def run(spec, argv):
    import argparse
    p = argparse.ArgumentParser(prog="short.py "+argv[0])
    p.add_argument("times", type=float, nargs="*")
    p.add_argument("--width", type=int, choices=[270, 360, 540, 720, 1080], default=1080)
    p.add_argument("--fps", type=int, choices=[15, 30, 60], default=30)
    p.add_argument("--name", default=None)
    p.add_argument("--captions", choices=("phone","reel","phrase","reserve"),
                   help="Preview a caption treatment. The story and the project default are unchanged.")
    p.add_argument("--graphics", choices=("default","d3d11"),default="default",
                   help="Use --graphics d3d11 to accelerate local Windows previews on a supported GPU")
    p.add_argument("--start", type=float, default=0.)
    p.add_argument("--end", type=float)
    args = p.parse_args(argv[1:])
    if not args.name:
        args.name = "proof-"+args.captions if args.captions else "proof"
    if args.captions and "const reel=D.captionMode===" not in (spec.OUT/"runtime"/"stage.js").read_text(encoding="utf-8-sig"):
        p.error("This project needs a runtime with caption options before previewing alternate captions")
    if not args.name.replace("-", "").replace("_", "").isalnum():
        p.error("--name is a simple filename stem")
    a, b = args.start, spec.END if args.end is None else args.end
    if not 0 <= a < b <= spec.END or any(not 0 <= x < spec.END for x in args.times):
        p.error("Keep the selected times within this edit")
    start = time.perf_counter()
    mode = argv[0]
    out = spec.OUT.parents[1]/"qa"/args.name
    out.mkdir(exist_ok=True, parents=True)
    errors, stats = [], []
    with gpu_lock.held("Prism "+mode+" "+spec.NAME), sync_playwright() as pw:
        flags=["--allow-file-access-from-files","--disable-background-timer-throttling"]
        if args.graphics=="d3d11":
            if sys.platform!="win32":
                p.error("Choose --graphics default on this platform")
            flags+=["--enable-gpu","--use-angle=d3d11"]
        br=pw.chromium.launch(headless=True,args=flags)
        page = br.new_page(viewport={"width":1080,"height":1920})
        page.add_init_script("window.prismAudit=true;window.prismProofCaptions="+json.dumps(args.captions)+";")
        page.on("pageerror", lambda x: errors.append(str(x)))
        page.on("console", lambda x: errors.append(x.text) if x.type=="error" else None)
        page.goto((spec.OUT/"index.html").as_uri(), wait_until="load")
        if errors: raise RuntimeError(errors)
        page.wait_for_function("() => Boolean(window.prism || window.prismError)", polling=100, timeout=30000)
        if errors or page.evaluate("window.prismError"):
            raise RuntimeError(errors or page.evaluate("window.prismError"))
        page.evaluate("""w=>{const el=document.createElement('canvas');el.width=w;el.height=w/9*16;window.testCanvas=el;}""", args.width)
        if args.captions and page.evaluate("window.prismCaptionsLoaded")!=args.captions:
            raise RuntimeError("The requested caption preview was not applied")
        renderer=page.evaluate("""()=>{
            const probe=document.createElement('canvas').getContext('webgl2');
            if(!probe)return 'canvas';
            const info=probe.getExtension('WEBGL_debug_renderer_info');
            return info?probe.getParameter(info.UNMASKED_RENDERER_WEBGL):'WebGL 2';
        }""")
        print("Graphics:",renderer,flush=True)
        (out/"graphics.json").write_text(json.dumps(dict(requested=args.graphics,renderer=renderer,fps=args.fps,
               captions=args.captions or getattr(spec,"CAPTION_MODE","kinetic"),
               width=args.width,start=a,end=b),indent=2),encoding="utf-8")
        def frame(t):
            encoded, info = page.evaluate(FRAME, [t,args.width,mode])
            cp=info["cap"]
            for line in cp["lines"]:
                if line["scale"] < .865 or line["left"] < 65 or line["right"] > 1015:
                    errors.append(f"Caption fit at {t:.3f}: {line}")
            stats.append(info)
            return b64decode(encoded)
        if mode == "inspect":
            for t in args.times or [0]+[(a+b)/2 for a,b in zip(spec.BEATS,spec.BEATS[1:]+[spec.END])]:
                (out/f"{t:06.3f}.png").write_bytes(frame(t))
        else:
            fps = args.fps
            proc = None
            n = round((b-a)*fps)
            if mode=="proof":
                output = out/(args.name+".mp4")
                # Composite the very same wide plate by frame index. The browser only encodes
                # the animation layer. PNG avoids a second chroma subsample in thin colored lines.
                # Copy aligned studio AAC packets on a full picture review.
                # A partial selection or non-AAC source needs a sample-accurate encode.
                voice_meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0",
                        "-show_entries","stream=codec_name,sample_rate,start_time,duration","-of","json",str(spec.VOICE)]))["streams"][0]
                copy_voice=(a==0 and b==spec.END and voice_meta["codec_name"]=="aac"
                      and voice_meta.get("sample_rate")=="48000" and abs(float(voice_meta.get("start_time",0)))<.00001
                      and abs(float(voice_meta.get("duration",0))-n/fps)<1/30)
                interval=[] if copy_voice else ["-ss",str(a),"-t",str(n/fps)]
                audio_args=["-c:a","copy"] if copy_voice else ["-c:a","aac","-b:a","192k"]
                w=args.width
                h=round(w*16/9)
                y=round(w*1120/1080/2)*2
                excludes="+".join(f"gte(t+{a:.8f}+0.0001,{aa/30:.8f})*lt(t+{a:.8f}+0.0001,{bb/30:.8f})" for aa,bb in getattr(spec,"FULL",())) or "0"
                graph=("[0:v]scale=flags=accurate_rnd+full_chroma_int:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p[art];"
                       f"[1:v]fps={fps},scale={w}:{h-y}:flags=lanczos,format=yuv420p[cam];"
                       f"[art][cam]overlay=0:{y}:enable='not({excludes})':eof_action=repeat[v]")
                proc=subprocess.Popen(["ffmpeg","-v","error","-y","-f","image2pipe","-framerate",str(fps),
                    "-c:v","png","-i","-","-ss",str(a),"-t",str(n/fps),"-threads","3","-i",str(spec.OUT/"assets/wide.mp4"),
                    *interval,"-i",str(spec.VOICE),
                    "-filter_complex_threads","4","-filter_complex",graph,"-map","[v]","-map","2:a:0",
                    "-c:v","libx264","-threads","8","-preset","fast","-crf","14","-colorspace","bt709","-color_primaries","bt709",
                    "-color_trc","bt709",*audio_args,"-movflags","+faststart","-t",str(n/fps),str(output)],
                    stdin=subprocess.PIPE)
            try:
                for i in range(n):
                    blob = frame(a+i/fps)
                    if proc:proc.stdin.write(blob)
                    if i%150==0:
                        print(f"{i+1}/{n} frames at {time.perf_counter()-start:.1f}s",flush=True)
            finally:
                if proc:
                    proc.stdin.close()
                    if proc.wait():raise RuntimeError("Encoding failed")
                    print(output)
            if mode in ("proof","audit"):
                # The complete edited timeline must have shown every word.
                shown={j for r in stats for j in range(r['cap']['start'],r['cap']['last']+1)}
                expected=page.evaluate("window.prism.words.length")
                if a==0 and b==spec.END and len(shown)!=expected:
                    errors.append("Missing words: "+str(set(range(expected))-shown))
        br.close()
    (out/"motion.json").write_text(json.dumps(stats,ensure_ascii=False),encoding="utf-8")
    # Text fit is instrumented but monospaced code and diagrams can have a deliberate squeeze.
    issues=sorted({str(row) for s in stats for row in s["metrics"]})
    print(f"{len(stats)} samples, {len(issues)} line-fit advisories, {len(errors)} errors in {time.perf_counter()-start:.2f}s")
    overlaps=[(round(s["time"],3),r["text"],r.get('obscured')) for s in stats for r in s["cap"]["lines"] if r.get("obscured",0)>.003]
    if overlaps: print(f"{len(overlaps)} caption background advisories. First {overlaps[0]}, last {overlaps[-1]}")
    print(out)
    for item in issues[:18]:print("inspect",item)
    if errors:
        sys.exit("\n".join(list(dict.fromkeys(errors))[:8]))
