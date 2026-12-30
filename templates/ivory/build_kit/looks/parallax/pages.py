"""Full-screen inserts. The Blender worker lays out the real font and checks every line."""
from __future__ import annotations
from pathlib import Path
import argparse,subprocess,sys,os,json,hashlib
from parallax import require,read,save,find_blender,digest,text_ok,ROOT
from stage import probe

def validate(rows,first):
    require(isinstance(rows,list) and rows and 1<=first<=10-len(rows),'Use page numbers 1 to 9')
    end=0
    for row in rows:
        a,b=row['start'],row['end']
        require(type(a)==int and type(b)==int and a>=end and b-a>=30,'Use ordered, non-overlapping frame ranges of 30+ frames')
        end=b
        require(text_ok(row.get('title'),32),'Use a heading up to 32 characters')
        require(text_ok(row.get('example'),42),'Use an example up to 42 characters')
        p=row['paras']
        require(isinstance(p,list) and 1<=len(p)<=6 and all(text_ok(x,600) for x in p),'Use 1 to 6 plain paragraphs in paras')
        require(all(x.count('[')==x.count(']') for x in p),'Close the editable fields with brackets')
    return rows

def encode(folder,start,end,num,scale):
    n=end-start
    f=folder/f'{num:02d}'
    target=f/'page.mp4'
    if target.is_file():
        receipt=read(f/'receipt.json')
        require(receipt['sha256']==digest(target),'Existing page has changed')
        return
    require(all((f/f'{i:06d}.png').is_file() for i in range(n)),'Missing page frame')
    m=f/'building.mp4'
    subprocess.run(['ffmpeg','-hide_banner','-v','error','-n','-nostdin','-framerate','30','-i',str(f/'%06d.png'),
        '-frames:v',str(n),'-vf','scale=out_color_matrix=bt709:out_range=tv:flags=lanczos,format=yuv420p,setsar=1',
        '-c:v','libx264','-crf','13','-preset','medium','-threads','6','-colorspace','bt709',
        '-color_trc','bt709','-color_primaries','bt709','-movflags','+faststart','-an',str(m)],check=True)
    v=probe(m)
    require((int(v['nb_frames']),v['r_frame_rate'],v['width'],v['height'])==(n,'30/1',1080*scale//100,1920*scale//100),'Unexpected page dimensions or length')
    save(f/'receipt.json',dict(start=start,end=end,frames=n,sha256=digest(m)))
    m.rename(target)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('config',type=Path)
    p.add_argument('--out',type=Path);p.add_argument('--blender',type=Path)
    p.add_argument('--first',type=int,default=1);p.add_argument('--samples',type=int)
    for name in ('check','proof','save','draft','cpu'):p.add_argument('--'+name,action='store_true')
    args=p.parse_args()
    pages=validate(read(args.config),args.first)
    spp=args.samples if args.samples is not None else (12 if args.draft else 48)
    require(1<=spp<=4096,'Check --samples')
    print('Checked',len(pages),'page definitions.')
    if args.check:return
    scale=50 if args.draft else 100
    folder=args.out
    require(folder,'Specify an output directory with --out')
    folder=folder.resolve()
    app=find_blender(args.blender)
    manifest=folder/'run.json'
    sheet=folder/'prompts.json'
    state=dict(pages=pages,scale=scale,samples=spp,first=args.first,cpu=args.cpu,worker=digest(ROOT/'studio/leaf.py'),
         optics=digest(ROOT/'studio/optics.py'),stamps=digest(ROOT/'studio/shots.py'))
    if folder.exists() and any(folder.iterdir()):
        require(manifest.is_file() and read(manifest)==state and read(sheet)==pages,'Use a new folder for changed copy or settings')
    else:
        folder.mkdir(parents=True,exist_ok=True);save(manifest,state);save(sheet,pages)
    cmd=[app,'-b','--factory-startup','-t','5','--python-exit-code','1','--python',str(ROOT/'studio/leaf.py'),'--',
         str(sheet),str(folder),'--scale',str(scale),'--samples',str(spp),'--first',str(args.first)]
    for name in ('save','cpu','proof'):
        if getattr(args,name):cmd.append('--'+name)
    with (folder/'blender.log').open('a',encoding='utf8') as log:
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
        for line in proc.stdout:
            log.write(line)
            if line.startswith('PARALLAX'):print(line.strip(),flush=True);log.flush()
        if proc.wait():raise RuntimeError('See '+str(folder/'blender.log'))
    if (folder/'STOP').exists():print('Paused. Remove STOP and repeat to resume.');return
    if not args.proof:
        for i,item in enumerate(pages):encode(folder,item['start'],item['end'],i+args.first,scale)
    print('Pages saved in',folder)
if __name__=='__main__':
    try:main()
    except (KeyError,ValueError,RuntimeError,FileNotFoundError,subprocess.CalledProcessError) as e:
        print('Parallax:',e,file=sys.stderr);raise SystemExit(2)
