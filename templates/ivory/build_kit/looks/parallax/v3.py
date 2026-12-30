"""Print the native V3 scene and owner definitions for a rendered plate. No project is edited."""
from pathlib import Path,PurePosixPath
import argparse, re
from stage import probe

def snippets(file,asset='clips/parallax.mp4',name='px-demo',event='b01.e1',start=0,offset=0,frames=None):
    src=PurePosixPath(asset)
    if not re.fullmatch('[A-Za-z0-9_-]+',name) or not re.fullmatch('[A-Za-z0-9_.-]+',event):
        raise ValueError('Use a simple scene name and a plan event id')
    if src.is_absolute() or '..' in src.parts or not re.fullmatch('[A-Za-z0-9_./-]+',asset) or not asset.endswith('.mp4'):
        raise ValueError('Use an MP4 path relative to the editorial assets directory')
    stream=probe(file)
    w,h=int(stream['width']),int(stream['height'])
    count=int(stream['nb_frames'])
    if frames is None:frames=count-offset
    if w*8!=h*9 or stream['r_frame_rate']!='30/1' or min(offset,start)<0 or frames<=0 or offset+frames>count:
        raise ValueError('Use a 30 fps, 9:8 plate, and a valid frame range')
    a,b,orig=start/30,(start+frames)/30,offset/30
    uid='sc-'+name
    body=(f'upper = vplate("{name}", [], "{asset}", (0,0,{w},{h}), (0,0,1080,960), {a!r}, {frames/30!r}, {orig!r})\n'
          f'S.append(own("{uid}", f\'<div id="{uid}" class="scene"><div class="px-plate">{{upper}}</div></div>\'))')
    js=f'own("scene.{uid}");\n// The plate supplies the motion. The kit controls the window.'
    declarations=(f'WINDOWS.append(["#{uid}", {a!r}, {b!r}])\n'
                  f'EVENT_BINDS["{event}"] = ("scene.{uid}", "#{name}", "present", None, None, 0)')
    return body,js,declarations

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--asset',default='clips/parallax.mp4')
    parser.add_argument('--name',default='px-demo')
    parser.add_argument('--event',default='b01.e1')
    for key in ('start','offset','frames'):parser.add_argument('--'+key,type=int,default=None if key=='frames' else 0)
    for name,x in zip(['scenes.py · inside build()','timeline.js · in scene order','owners.py · after its declarations'], snippets(**vars(parser.parse_args()))):
        print('\n# '+name+'\n'+x)
