"""Check all frames of a rendered Prism study against its own prepared camera and voice.

Usage from the V3 root
python -B templates/ivory/build_kit/looks/prism/check_render.py <spec> <movie>
Add --motion <motion.json> for line geometry, --against <older.mp4> to check
that an A/B comparison has matching timing. Add --fps 60 for a 60 fps
render. Cut decisions, voice, and camera still use the 30 fps edit clock.
Inputs are read only.
"""
from pathlib import Path
import argparse, hashlib, importlib.util, itertools, json, math, subprocess, sys
import numpy as np


def run(*args):
    return subprocess.check_output([str(s) for s in args], stdin=subprocess.DEVNULL)


def info(src):
    return json.loads(run("ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,duration,nb_frames,sample_rate,color_space",
        "-of", "json", src))["streams"]


def series(mask, limit=1):
    result = []
    for yes, items in itertools.groupby(enumerate(mask), key=lambda p: bool(p[1])):
        if yes:
            frames = [i for i, v in items]
            if len(frames) >= limit:
                result.append([frames[0],frames[-1]+1])
    return result


def samples(path, height):
    data = run("ffmpeg", "-v","error","-xerror","-threads",4,"-i",path,
        "-map","0:v:0","-filter_threads",2,"-vf",f"scale=216:{height}:flags=area,format=gray",
        "-pix_fmt","gray","-fps_mode","passthrough","-threads",2,"-f","rawvideo","-")
    return np.frombuffer(data,dtype=np.uint8).reshape((-1,height,216))


def speech(path):
    raw=run("ffmpeg","-v","error","-xerror","-i",path,"-vn","-map","0:a:0",
            "-f","f32le","-ar",12000,"-ac",1,"-")
    return np.frombuffer(raw,dtype="<f4").astype(np.float64)


def sync(master, dub):
    # Compare windows of actual speech plus 140 ms of potential offset either side.
    fps=12000; h=5760; radius=1680
    n=min(len(master),len(dub))
    if n<2*(h+radius):h=n//5;radius=n//12
    result=[]
    for center in np.linspace(h+radius+1,n-h-radius-1,7).astype(int):
        x=master[center-h:center+h]; y=dub[center-h-radius:center+h+radius]
        x=x-x.mean(); y=y-y.mean()
        if np.dot(x,x)<.0001:continue
        N=1<<(len(x)+len(y)-1).bit_length()
        corr=np.fft.irfft(np.fft.rfft(y,N)*np.fft.rfft(x,N).conj(),N)[:2*radius+1]
        e=np.r_[0.,np.cumsum(y*y)]
        yenergy=np.maximum(e[len(x):]-e[:-len(x)],1e-13)
        score=corr/(np.linalg.norm(x)*np.sqrt(yenergy))
        best=int(np.argmax(score))
        result.append({"at":round(center/fps,3),"lag_ms":round((best-radius)*1000/fps,4),
                       "correlation":round(float(score[best]),6)})
    return result


def camera_index(frame, fps):
    """The high-rate graphics render samples each source exposure twice."""
    if type(fps) is not int or fps not in (30,60):
        raise ValueError("Choose 30 or 60 for a full-size check")
    if type(frame) is not int or frame<0:
        raise ValueError("Frame index must be a nonnegative integer")
    return frame//(fps//30)


def examine(spec, movie, motion=None, against=None, fps=30):
    movie=Path(movie)
    source_frames=round(spec.END*30)
    camera_index(0,fps)
    step=fps//30
    total=source_frames*step
    stream=info(movie)
    video=[s for s in stream if s.get("codec_type")=="video"]
    audio=[s for s in stream if s.get("codec_type")=="audio"]
    problems=[]; notes=[]
    if len(video)!=1 or len(audio)!=1:raise ValueError("Expected a picture and voice")
    v=video[0]
    if (v.get("width"),v.get("height"),v.get("r_frame_rate"))!=(1080,1920,f"{fps}/1"):
        problems.append(f"Expected vertical 1080p{fps}")
    if int(v.get("nb_frames",0))!=total:problems.append("Video frame count")
    for t in [v,audio[0]]:
        if abs(float(t["duration"])-spec.END)>1/30:problems.append("Stream duration")
    full=np.zeros(total,bool)
    for a,b in getattr(spec,"FULL",[]):full[step*a:step*b]=True
    raw = samples(movie,384)
    ref = samples(spec.OUT/"assets/wide.mp4",160)
    if len(raw)!=total or len(ref)!=source_frames:
        raise ValueError(f"Expected {total} art and {source_frames} camera frames. Decoded {len(raw)} picture frames and {len(ref)} camera frames.")
    mae=[];fg=[];diff=[];exact=[];best=[]
    for i,f in enumerate(raw):
        camera=f[224:]
        j0=camera_index(i,fps)
        delta=np.subtract(camera,ref[j0],dtype=np.int16)
        error=np.abs(delta).mean()
        mae.append(error)
        if not full[i] and error>1.55 and 1<=j0<len(ref)-1:
            other=min(np.abs(np.subtract(camera,ref[j],dtype=np.int16)).mean() for j in (j0-1,j0+1))
            if other+.24<error:best.append(i)
        region=slice(101,354) if full[i] else slice(0,195)
        panel=f[region]
        fg.append(int(np.count_nonzero(panel>44)))
        if i and full[i]==full[i-1]:
            delta=np.abs(np.subtract(panel,raw[i-1,region],dtype=np.int16))
            diff.append(float(delta.mean()))
            exact.append(not np.any(delta))
        else:
            diff.append(99.);exact.append(False)
    badpanels=series(np.array(fg)<43)
    still=series(np.array(diff)<.078/step,14*step)
    frozen=series(exact,6*step)
    if badpanels:problems.append(f"Inspect nearly empty panels {badpanels[:7]}")
    if still:notes.append(f"Check reading holds {still[:12]}")
    if frozen:notes.append(f"Exact background repeats {frozen[:8]}")
    errs=np.array(mae)
    bad=series(((errs>2.5)&~full)|((errs<4.5)&full))
    if bad or best:problems.append(f"Camera timing or visibility at {bad[:8]}, {best[:8]}")
    report={"file":movie.name,"frames":total,"seconds":round(total/fps,4),"fps":fps,"source_frames":source_frames,"streams":stream,
        "frame_size_checked":[216,384],"camera":{"visible_frames":int(sum(~full)),
           "full_frames":int(sum(full)),"visible_percent":round(float((~full).mean()*100),2),
           "full_ranges":series(full),"split_mean_luma_error":round(float(errs[~full].mean()),4),
           "split_max_luma_error":round(float(errs[~full].max()),4),
           "full_min_camera_difference":round(float(errs[full].min()),4) if full.any() else None,
           "wrong_layout":bad,"shift_suspects":best},
        "art":{"low_content_ranges":badpanels,"near_still_ranges":still,"exact_repeats":frozen,
               "minimum_foreground_px":min(fg),"median_luma_change":round(float(np.median(diff)),4)},
        "issues":problems,"notes":notes}
    if motion:
        transcript=json.loads(Path(spec.WORDS).read_text(encoding="utf-8-sig"))
        raw=Path(motion).read_bytes()
        report["motion_sha256"]=hashlib.sha256(raw).hexdigest()
        data=json.loads(raw.decode("utf-8-sig"))
        if len(data)!=total:raise ValueError(f"Expected the full motion log at {fps} fps")
        seen=set(); over=[]; widths=[]; scales=[]; overtext=[];fit=set()
        for i,row in enumerate(data):
            if row["full"]!=bool(full[i]) or abs(row["time"]-i/fps)>.0003:
                raise ValueError(f"Mismatched frame log {i}")
            cap=row["cap"]; seen.update(range(cap["start"],cap["last"]+1))
            for line in cap["lines"]:
                widths.extend([line["left"],1080-line["right"]])
                scales.append(line["scale"])
                if line.get("obscured",0)>.003:over.append(i)
                if line.get("peak",0)>100:overtext.append(i)
            fit.update(str(r) for r in row.get("metrics",[]))
        missed=sorted(set(range(len(transcript)))-seen)
        if missed or min(widths)<65 or min(scales)<.865:problems.append("Caption coverage or fit")
        if over:problems.append(f"Inspect full caption backgrounds on {len(over)} frames including {over[:12]}")
        # A phrase in motion can legitimately span layouts. Report those
        # boundaries separately so a reviewer can see potential caption jumps.
        switches=[i for i in range(1,len(data)) if full[i]!=full[i-1]]
        mid=[i for i in switches if data[i-1]["cap"]["start"]==data[i]["cap"]["start"]]
        if mid:notes.append(f"Review captions spanning a layout change at {mid}")
        report["captions"]={"words":len(transcript),"shown":len(seen),"missed":missed,
             "layout_switches":switches,"mid_phrase_switches":mid,
             "phrases":len({p["cap"]["start"] for p in data}),"minimum_side_margin":round(min(widths),2),
             "minimum_scale":round(min(scales),4),"obstructed":over,"bright_samples":overtext,
             "graphic_text_fit":sorted(fit)}
    master=speech(spec.VOICE)
    samples_v=sync(master,speech(movie))
    if not samples_v or any(abs(p["lag_ms"])>8 or p["correlation"]<.96 for p in samples_v):
        problems.append("Voice sync or unexpected audio")
    report["voice"]=samples_v
    if against:
        report["comparisons"]={}
        for path in against:
            stream=info(path)
            v=next(x for x in stream if x["codec_type"]=="video")
            align=sync(master,speech(path))
            expected={"30/1":source_frames,"60/1":source_frames*2}.get(v["r_frame_rate"])
            if (int(v.get("nb_frames",0))!=expected or abs(float(v["duration"])-spec.END)>1/30
                or not align or any(abs(r["lag_ms"])>28 or r["correlation"]<.79 for r in align)):
                notes.append("Check comparison sync "+Path(path).name)
            report["comparisons"][Path(path).name]={"frames":int(v["nb_frames"]),"audio":align}
    with movie.open("rb") as h:report["sha256"]=hashlib.file_digest(h,"sha256").hexdigest()
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument("spec",type=Path)
    p.add_argument("movie",type=Path)
    p.add_argument("--motion",type=Path)
    p.add_argument("--fps",type=int,choices=(30,60),default=30)
    p.add_argument("--against",type=Path,action="append",default=[])
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location("check_project",a.spec.resolve())
    short=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(short)
    rep=examine(short,a.movie,a.motion,a.against,a.fps)
    if a.output:a.output.write_text(json.dumps(rep,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(json.dumps(rep,ensure_ascii=False))
    if rep["issues"]:raise SystemExit(2)

if __name__=="__main__":
    main()
