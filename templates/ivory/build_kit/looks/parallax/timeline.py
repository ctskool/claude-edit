"""Assemble a local Parallax comparison from the plates in a JSON cut list. Voice stays continuous."""
from __future__ import annotations
import argparse,sys,json,subprocess,shutil,tempfile,os
from pathlib import Path
from stage import ass,probe,validate,ROOT,FPS

def check(flag,message):
    if not flag:raise ValueError(message)
def clock(stream):
    return stream['r_frame_rate']=='30/1' and abs(int(stream['nb_frames'])/float(stream['duration'])-30)<.004

def assemble(plan,camera,voice,out,draft=False,check_only=False):
    plan=Path(plan).resolve()
    src=plan.parent
    sheet=json.loads(plan.read_text('utf-8-sig'))
    if out:
        out=Path(out).resolve()
        check(out.suffix.lower()=='.mp4' and not out.exists(),'Choose a new output MP4')
    camera,voice=Path(camera).resolve(),Path(voice).resolve()
    cam=probe(camera);audio=probe(voice,'a')
    check(clock(cam) and cam['width']*8>=cam['height']*9,'Use a 30 fps split-ready camera source, 9:8 or wider')
    caps=json.loads((src/sheet['captions']).read_text('utf-8-sig'))
    rows=sheet['clips']
    check(rows and len(rows)<100,'Use 1–99 ordered clips per timeline')
    ff=['ffmpeg','-hide_banner','-nostdin','-v','error','-filter_complex_threads','4']
    vf=[];page_windows=[];n=0
    for j,row in enumerate(rows):
        a,b=row['in'],row['out'];mode=row['layout']
        offset=row.get('offset',0)
        check(mode in ('upper','page'),'Layout is upper or page')
        check(all(type(v)==int for v in (a,b,offset)) and a==n and b>a and offset>=0,f'Clip {j+1} must start on frame {n}')
        path=(src/row['file']).resolve(strict=True)
        stream=probe(path)
        page=mode=='page'
        height=1920 if page else 960
        check(clock(stream) and stream['width']*height==stream['height']*1080 and int(stream['nb_frames'])>=offset+b-a,'Use 30 fps plates at the planned size and duration for '+str(path))
        ff+=['-threads','2','-i',str(path)]
        vf.append(f'[{j}:v]trim=start_frame={offset}:end_frame={offset+b-a},settb=expr=1/30,setpts=N,scale=1080:{height}:flags=lanczos,format=yuv420p,setsar=1,pad=1080:1920:0:0:color=black[v{j}]')
        if page:page_windows.append((a,b))
        n=b
    k=len(rows)
    validate(caps,n)
    for a,b in page_windows:
        for c in caps:
            if a<c['out'] and b>c['in']:
                check(c['in']>=a and c['out']<=b,'Split a caption at the edge of the full-screen shot')
                c.setdefault('center',1514)
    check(int(cam['nb_frames'])>=n and float(audio['duration'])+1e-4>=n/FPS,'Your aligned voice or camera is too short')
    print(f'{n} frames, {len(rows)} clips, {len(page_windows)} full-page inserts, {len(caps)} captions.',flush=True)
    if check_only:return
    check(out,'Use --out for a preview')
    ff+=['-threads','4','-i',str(camera),'-i',str(voice)]
    vf.append(''.join(f'[v{j}]' for j in range(k))+f'concat=n={k}:v=1:a=0,settb=expr=1/30,setpts=N[art]')
    vf.append(f'[{k}:v]trim=end_frame={n},settb=expr=1/30,setpts=N,crop=trunc(ih*9/16)*2:ih:(iw-ow)/2:0,scale=1080:960:flags=lanczos,setsar=1,format=yuv420p[low]')
    mask='+'.join(f'between(n,{a},{b-1})' for a,b in page_windows) or '0'
    size=',scale=540:960:flags=lanczos' if draft else ''
    vf.append(f"[art][low]overlay=0:960:shortest=1:enable='not({mask})',ass=lines.ass:fontsdir=type{size},format=yuv420p[v]")
    vf.append(f"[{k+1}:a]atrim=end_sample={round(n*int(audio['sample_rate'])/30)},asetpts=N/SR/TB[a]")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='parallax-cut-',dir=out.parent) as folder:
        tmp=Path(folder)
        (tmp/'type').mkdir()
        shutil.copyfile(ROOT/'studio/type/jetbrains-mono-600.ttf',tmp/'type/mono.ttf')
        ass(caps,n,tmp/'lines.ass')
        ff+=['-filter_complex',';'.join(vf),'-map','[v]','-map','[a]','-c:v','libx264','-threads','7',
              '-pix_fmt','yuv420p','-preset','veryfast' if draft else 'medium','-crf','18' if draft else '14',
              '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart','-movie_timescale','48000',
              '-metadata','title=Parallax | Vertical review','-c:a','aac','-b:a','224k','-n','preview.mp4']
        subprocess.run(ff,check=True,cwd=tmp)
        m=tmp/'preview.mp4'
        v=probe(m);a=probe(m,'a')
        width=540 if draft else 1080
        check((int(v['nb_frames']),v['width'],v['height'],v['r_frame_rate'])==(n,width,width*16//9,'30/1'),'Export frame count or dimensions changed')
        check(abs(float(a['duration'])-n/30)<.011,'Audio duration mismatch')
        if out.exists():raise FileExistsError(out)
        m.rename(out)
    print('Wrote',out)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    for n in ['camera','voice','out']:p.add_argument('--'+n,type=Path,required=n!='out')
    p.add_argument('--draft',action='store_true');p.add_argument('--check',dest='check_only',action='store_true')
    try:assemble(**vars(p.parse_args()))
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:
        print('Parallax:',e,file=sys.stderr);raise SystemExit(2)
