"""Composite a keyframed 3D pointer above a real recording, keeping the original file intact."""
from pathlib import Path
import subprocess,math
from stage import probe

def setup(cfg,folder,require,digest):
    if not any(x.get('type')=='follow' for x in cfg.get('shots',[])):return
    require(len(cfg['shots'])==1,'Render a cursor pass on its own')
    sheet=cfg['shots'][0]
    source=(folder/sheet['capture']).resolve(strict=True)
    require(source.is_file() and source.suffix.lower() in ('.mov','.mp4'),'Supply a 30 fps clip')
    data=probe(source)
    require(data['width']*8==data['height']*9 and data['r_frame_rate']=='30/1' and data['avg_frame_rate']=='30/1','Use a 9:8, 30 fps capture')
    require(int(data.get('nb_frames',0))>=sheet['out'],'The source recording is shorter than this track')
    sheet['capture']=str(source)
    sheet['source_sha256']=digest(source)
    cues=sheet['points']
    require(isinstance(cues,list) and len(cues)>=2,'Add at least two pointer positions')
    last=-1
    for row in cues:
        require(len(row)==5 and all(isinstance(q,(int,float)) and math.isfinite(q) for q in row),'Use [frame, tip x, tip y, height, degrees]')
        f,x,y,h,ang=row
        require(type(f)==int and last<f<sheet['out'] and 1<=h<=540 and abs(ang)<=180,'Check the order, pointer height and angle')
        last=f

def overlay(capture,folder,count,scale,dest,lossless=False):
    width=1080*scale//100
    height=960*scale//100
    vf=(f'[0:v]settb=1/30,setpts=N,scale={width}:{height}:flags=lanczos,format=yuv420p[plate];'
        f'[1:v]format=rgba,split=2[arrow][mask];'
        f'[mask]alphaextract,gblur=sigma={scale*.078}:steps=3,lut=y=val*0.46[blur];'
        f'color=black:size={width}x{height}:rate=30,format=yuv420p[black];'
        f'[black][blur]alphamerge=shortest=1[shadow];'
        f'[plate][shadow]overlay=x={round(scale*.04)}:y={round(scale*.12)}:shortest=1[ground];'
        f'[arrow]scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[cursor];'
        f'[ground][cursor]overlay=shortest=1:alpha=straight,setsar=1,format=yuv420p[v]')
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-filter_complex_threads','3','-threads','3','-i',str(capture),
        '-framerate','30','-i',str(folder/'%06d.png'),'-filter_complex',vf,'-map','[v]','-an','-frames:v',str(count),
        '-c:v','libx264','-crf','0' if lossless else '12','-preset','ultrafast' if lossless else 'medium','-threads','5',
        '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart','-movie_timescale','48000',
        '-n',str(dest)]
    subprocess.run(cmd,check=True)
