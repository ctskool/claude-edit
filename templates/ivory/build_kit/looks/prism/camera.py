"""Prepare the stable 1080 by 800 camera crop. Camera time is always cut time."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[5]/"tools"))
import gpu_lock


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def thumb(src, crop="null"):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-threads", "3", "-i", str(src),
          "-map", "0:v:0", "-an", "-filter_threads", "2", "-vf",
          crop+",scale=160:136:flags=area,format=gray", "-fps_mode", "passthrough",
          "-threads", "2", "-f", "rawvideo", "-"])
    return np.frombuffer(raw, np.uint8).reshape(-1,136,160)


def signature(src):
    return [src.stat().st_size, src.stat().st_mtime_ns]


def sha(src):
    with src.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ensure(spec, dest):
    """Use the timed 4K cut when available, confirmed frame by frame against the prepared face.
    A prepared 1080x800 WIDE file is also accepted. No motion interpolation or speed changes."""
    home = spec.OUT.parents[1]
    n = round(spec.END*30)
    face = Path(spec.FACE)
    md = load(home/"metadata.json")
    if not face.is_file():
        raise FileNotFoundError("Prism needs the prepared, synchronized camera")
    override = getattr(spec,"WIDE",None)
    raw0 = Path(override or md.get("camera") or "")
    local = home/"keep/prepared"/raw0.name
    raw = local if not override and local.is_file() and (local.parent/"receipts.json").is_file() else raw0
    mapfile = home/"face_map.json"
    stamp=dest.with_suffix(".json")
    rec=load(stamp) if stamp.exists() else {}
    layout=md.get('camera_crops',{}).get('half')
    binding=dict(metadata=sha(home/"metadata.json"), face_map=sha(mapfile) if mapfile.exists() else "",
                 source=str(raw), explicit=bool(override), centre=getattr(spec,"WIDE_CHECK",None))
    if (rec.get("version")==4 and rec.get("binding")==binding and rec["frames"]==n and rec["face"]==signature(face)
            and dest.is_file() and signature(dest)==rec["size"]
            and (not raw.is_file() or [str(raw),*signature(raw)]==rec["camera"])):
        return rec
    if not raw.is_file():
        raise FileNotFoundError("Restore the camera cut, or supply WIDE as a synchronized 1080x800 camera plus WIDE_CHECK")
    mapping=None
    check=getattr(spec,"WIDE_CHECK",None)
    if layout and md.get("camera_size"):
        rx,ry,x,y=map(int,layout.split(":"))
        w,h=map(int,md["camera_size"])
        cw=round(ry*1080/800/2)*2
        ox=min(max(0,round((x+(rx-cw)/2)/2)*2),w-cw)
        ref_w=round(800*rx/ry/2)*2
        ref_x=round((x-ox)*800/ry/2)*2
        if check is None:
            check=f"crop={ref_w}:800:{ref_x}:0"
    elif not (override and check):
        raise ValueError("No separate camera in this cut. Supply a prepared WIDE and WIDE_CHECK for its matching area.")
    if override:
        crop="null"
    else:
        if mapfile.is_file() and md.get("face_retime"):
            mapping=load(mapfile)["map"]
            if (len(mapping)!=n or any(type(i) is not int or i<0 for i in mapping)
                    or any(y<x for x,y in zip(mapping,mapping[1:]))):
                raise ValueError("Check this project's face_map.json against its 30 fps cut")
            if mapping==list(range(n)):
                mapping=None
        if cw>w or y+ry>h or x<ox or x+rx>ox+cw:
            raise ValueError("The cut cannot supply this centered crop. Use a synchronized WIDE and WIDE_CHECK.")
        crop=f"crop={cw}:{ry}:{ox}:{y}"
    # Upgrade a version 3 study crop only when its verified source copy is unchanged.
    if (rec.get("version")==3 and raw==local and not override and mapping is None
            and rec.get("crop")==crop and rec.get("center")==check and rec.get("frames")==n
            and rec.get("face")==signature(face) and dest.is_file() and signature(dest)==rec.get("size")
            and str(raw0)==rec["camera"][0] and sha(dest)==rec["sha256"]
            and sha(raw)==load(home/"keep/source-prep.json")["inputs"][str(raw0)]):
        rec.update(version=4,binding=binding,camera=[str(raw),*signature(raw)])
        stamp.write_text(json.dumps(rec,indent=2)+"\n",encoding="utf8")
        return rec
    dest.parent.mkdir(parents=True, exist_ok=True)
    with gpu_lock.held("Prism camera "+spec.NAME), tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        target=Path(tmp)/"host.mp4"
        prep=home/"keep/source-prep.json"
        if prep.exists() and not getattr(spec,"WIDE",None):
            expected=load(prep).get("inputs",{}).get(str(raw0))
            if expected and sha(raw)!=expected:
                raise ValueError("Source camera no longer matches the recorded cut")
        if mapping is not None:
            import face_retime
            info=face_retime.probe(str(raw))
            face_retime.encode(str(raw),info,mapping,[cw,ry,ox,y],(1080,800),str(target))
        else:
            subprocess.run(["ffmpeg","-v","error","-y","-threads","5","-i", str(raw),"-map","0:v:0",
                "-map_metadata","-1","-an","-filter_threads","4","-vf",
                crop+",scale=1080:800:flags=lanczos+accurate_rnd,setsar=1,format=yuv420p,settb=1/30000,setpts=N*1000",
                "-r","30","-c:v","libx264","-preset","veryfast","-crf","12","-threads","6","-g","18","-bf","0",
                "-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709","-video_track_timescale","30000",
                "-movflags","+faststart", str(target)],check=True)
        original,alt=thumb(face),thumb(target,check)
        if len(original)!=n or len(alt)!=n:
            raise ValueError(f"Expected {n} camera frames. Found {len(original)} prepared, {len(alt)} wide")
        err=np.abs(np.subtract(original,alt,dtype=np.int16)).mean(axis=(1,2))
        shifts=[]
        for i in range(2,n-9,7):
            curr=err[i:i+7].mean()
            if curr<.25:
                continue
            low,offset=min((np.abs(np.subtract(original[i:i+7],alt[i+d:i+d+7],dtype=np.int16)).mean(),d)
                           for d in (-2,-1,0,1,2))
            if offset and low<curr*.97:
                shifts.append([i,offset])
        values=[round(x,4) for x in np.percentile(err,[50,99,100]).tolist()]
        if values[-1]>5 or shifts:
            raise ValueError(f"Camera alignment error {values}, suspected offsets {shifts[:12]}")
        target.replace(dest)
        rec=dict(version=4,binding=binding,frames=n,face=signature(face),camera=[str(raw),*signature(raw)],size=signature(dest),
                 crop=crop,center=check,luma_error_p50_p99_max=values,shift_flags=shifts,sha256=sha(dest))
        stamp.write_text(json.dumps(rec,indent=2)+"\n",encoding="utf-8")
        print(spec.NAME, n, "camera frames verified", values)
        return rec
