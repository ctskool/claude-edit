"""Local-only preview utility. Reuse a single clean, aligned voice and camera take at 30 fps.
Final delivery and sound still go through Claude Edit. Requires FFmpeg with libass and libx264."""
from __future__ import annotations
import sys,pathlib,shutil,subprocess,json,tempfile,re,os,argparse
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FPS=30
def probe(file,kind='v'):
    q=subprocess.run(['ffprobe','-v','error','-select_streams',kind+':0','-show_streams','-of','json',str(file)],check=True,capture_output=True)
    lst=json.loads(q.stdout)['streams']
    if not lst:raise ValueError(f'{file} has no {kind} stream')
    return lst[0]

def validate(rows,frames):
    if not rows or rows[0]['in']!=0 or rows[-1]['out']!=frames:raise ValueError('Caption list must span the entire preview')
    prev=0
    for row in rows:
        name=row['text'].strip().upper()
        if not name or len(name)>26 or any(ch in name for ch in '\\{}'+'\r\n'):
            raise ValueError('Use 1–26 ordinary characters on a single caption line')
        if type(row.get('center',960)) is not int or not 96<=row.get('center',960)<=1824:raise ValueError('Keep the caption center between 96 and 1824 px')
        a,b=row['in'],row['out']
        if type(a) is not int or type(b) is not int or b<=a or a!=prev:raise ValueError('Caption boundaries must meet exactly on the frame grid')
        prev=b

def captime(f):
    # ASS rounds to centiseconds. Land strictly after frame f-1, at or before f.
    n=max(0,(f*100-1)//FPS)
    return f'{n//360000:d}:{n//6000%60:02d}:{n//100%60:02d}.{n%100:02d}'

def ass(rows,frames,file):
    validate(rows,frames)
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Chip,Parallax Mono SemiBold,68.64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,2.08,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    entries=[]
    for row in rows:
        a,b=map(captime,[row['in'],row['out']])
        txt=row['text'].strip().upper()
        y=row.get('center',960)
        w=2*round((len(txt)*33.28+54)/2)
        path=(f'm 14 0 l {w-14} 0 b {w-6} 0 {w} 6 {w} 14 l {w} 82 b {w} 90 {w-6} 96 {w-14} 96 '
              f'l 14 96 b 6 96 0 90 0 82 l 0 14 b 0 6 6 0 14 0')
        setting=f'{a},{b},Chip,,0,0,0,,'
        box=r'{\an7\pos('+str((1080-w)//2)+','+str(y-48)+r')\p1\1c&H3C1604&\fsp0}'
        ink=r'{\an5\pos(541,'+str(y-2)+')'+(r'\1c&HFFE689&' if row.get('accent') else '')+'}'
        entries.extend(['Dialogue: 0,'+setting+box+path+r'{\p0}','Dialogue: 1,'+setting+ink+txt])
    file.write_text(header+'\n'.join(entries)+'\n','utf-8-sig')

def encode(plate,camera,voice,captions,out,draft=False,verbose=False):
    plate,camera,voice,captions,out=[Path(p).resolve() for p in (plate,camera,voice,captions,out)]
    if out.exists():raise FileExistsError(out)
    if out.suffix.lower()!='.mp4':raise ValueError('Choose a new MP4 output')
    clip=probe(plate);face=probe(camera);audio=probe(voice,'a')
    frames=int(clip['nb_frames'])
    if clip['width']*8!=clip['height']*9:raise ValueError('The plate must have the 9:8 aspect ratio of the upper panel')
    for stream in [clip,face]:
        if stream['r_frame_rate']!='30/1' or stream['avg_frame_rate']!='30/1':
            if abs(float(stream['nb_frames'])/float(stream['duration'])-30)>.003:
                raise ValueError('Use a 30 fps CFR camera and plate')
    if face['width']*8<face['height']*9:raise ValueError('A wider, split-ready camera source is needed to preserve the full height')
    if int(face['nb_frames'])<frames or float(audio['duration'])+1e-4<frames/30:raise ValueError('The aligned source is shorter than the plate')
    samples=round(frames*int(audio['sample_rate'])/30)
    items=json.loads(captions.read_text('utf-8-sig'))
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='parallax-',dir=out.parent) as folder:
        base=Path(folder)
        ass(items,frames,base/'lines.ass')
        (base/'type').mkdir()
        shutil.copy2(ROOT/'studio/type/jetbrains-mono-600.ttf',base/'type')
        vf=(f'[0:v]trim=end_frame={frames},setpts=N/(30*TB),scale=1080:960:flags=lanczos,setsar=1,format=yuv420p[up];'
            f'[1:v]trim=end_frame={frames},setpts=N/(30*TB),crop=trunc(ih*9/16)*2:ih:(iw-ow)/2:0,scale=1080:960:flags=lanczos,setsar=1,format=yuv420p[low];'
            '[up][low]vstack=inputs=2:shortest=1,ass=lines.ass:fontsdir=type,format=yuv420p[v];'
            f'[2:a]atrim=end_sample={samples},asetpts=N/SR/TB[a]')
        cmd=['ffmpeg','-hide_banner','-nostdin','-loglevel','info' if verbose else 'error','-filter_complex_threads','4',
             '-i',str(plate),'-threads','4','-i',str(camera),'-i',str(voice),'-filter_complex',vf,'-map','[v]','-map','[a]',
             '-c:v','libx264','-threads','8','-pix_fmt','yuv420p','-crf','17' if draft else '14','-preset','veryfast' if draft else 'slow',
             '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:a','aac','-b:a','224k',
             '-metadata','title=Parallax | Split preview','-movflags','+faststart','-movie_timescale','48000','-n','preview.mp4']
        subprocess.run(cmd,check=True,cwd=base)
        temp=base/'preview.mp4'
        v=probe(temp);a=probe(temp,'a')
        if int(v['nb_frames'])!=frames or abs(float(a['duration'])-frames/30)>.01 or v['height']!=1920 or v['width']!=1080:
            raise ValueError('Encoded picture or audio length mismatch')
        if out.exists():raise FileExistsError(out)
        temp.rename(out)
    print(f'Wrote {out} | {frames} frames | {len(items)} captions | no additional sound')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('plate','camera','voice','captions','out'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--draft',action='store_true')
    p.add_argument('--verbose',action='store_true')
    encode(**vars(p.parse_args()))
