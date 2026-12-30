"""Blender worker. Start via ../parallax.py. Only isolated background processes are accepted."""
import bpy,sys,os,json,hashlib,struct,time,argparse
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.dont_write_bytecode=True
import optics as op
from shots import SHOTS
import match_cut,course

def main():
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError('Run in a clean background instance of Blender.')
    p=argparse.ArgumentParser()
    p.add_argument('config',type=Path);p.add_argument('folder',type=Path)
    p.add_argument('--frames',default='all');p.add_argument('--scale',type=int,default=100)
    p.add_argument('--samples',type=int,default=32);p.add_argument('--cpu',action='store_true')
    p.add_argument('--save',action='store_true');p.add_argument('--no-render',action='store_true')
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    cfg=json.loads(args.config.read_text(encoding='utf-8-sig'))
    folder=args.folder.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    shots=cfg['shots'];end=shots[-1]['out']
    assert cfg['fps']==30 and int(shots[0]['in'])==0
    assert all(s['in']<s['out'] and s['in']==(shots[i-1]['out'] if i else 0) for i,s in enumerate(shots))
    if 'peaks' in cfg:
        cfg['mic']=json.loads((args.config.parent/cfg['peaks']).read_text(encoding='utf-8-sig'))
    if cfg.get('proof'):
        src=(args.config.parent/cfg['proof']).resolve()
        data=json.loads(src.read_text(encoding='utf-8-sig'))
        data['frames']=[str((src.parent/x).resolve(strict=True)) for x in data.get('frames',[])]
        assert len(data['frames']) in (0,8), 'Use four real frames on each side of the join, or omit the filmstrip'
        for x in data['frames']:
            if Path(x).suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):raise ValueError('Unsupported filmstrip file')
        cfg['signal']=data
    targets=set()
    if args.frames=='all':targets.update(range(end))
    else:
        for spec in args.frames.split(','):
            if '-' in spec:
                a,b=map(int,spec.split('-'));targets.update(range(a,b+1))
            else:targets.add(int(spec))
    assert min(targets)>=0 and max(targets)<end, 'Out-of-range sample'
    for i,shot in enumerate(shots):
        kind=shot['type'];a,b=shot['in'],shot['out']
        selected=sorted(targets.intersection(range(a,b)))
        if not selected:continue
        print('PARALLAX',kind,selected[0],selected[-1],flush=True)
        sig=hashlib.sha256()
        for path in sorted(x for x in HERE.rglob('*') if x.is_file() and x.suffix in ('.py','.ttf','.json')):
            sig.update(path.read_bytes())
        for asset in cfg.get('media',{}).values():sig.update(Path(asset).read_bytes())
        for asset in cfg.get('signal',{}).get('frames',[]):sig.update(Path(asset).read_bytes())
        if kind=='compare':
            for k in ('before','after'):
                asset=(args.config.parent/cfg['compare'][k]['path']).resolve(strict=True)
                cfg['compare'][k]['path']=str(asset)
                sig.update(asset.read_bytes())
        sig.update(json.dumps(cfg['shots'],sort_keys=True).encode())
        obj={'shot':shot,'schema':{k:v for k,v in cfg.items() if k!='shots'},'scale':args.scale,'samples':args.samples,
             'cpu':args.cpu,'version':bpy.app.version_string}
        sig.update(json.dumps(obj,sort_keys=True).encode())
        sha=sig.hexdigest()
        fp=folder/f'{i+1:02d}-{kind}.json'
        if fp.exists() and json.loads(fp.read_text()).get('digest')!=sha:
            raise RuntimeError(f'Changed scene or settings for {kind}. Choose a new output folder.')
        fp.write_text(json.dumps(dict(obj,digest=sha),indent=2))
        todo=[]
        for f in selected:
            final=folder/f'{f:06d}.png'
            if final.is_file():
                data=final.read_bytes()
                if (len(data)>100 and data[:8]==b'\x89PNG\r\n\x1a\n' and data[-8:]==b'IEND\xaeB\x60\x82' and
                  struct.unpack('>II',data[16:24])==(int(1080*args.scale/100),int(960*args.scale/100))):continue
                raise RuntimeError('Incomplete existing image, inspect '+str(final))
            todo.append(f)
        if not todo and not args.save:continue
        sc=op.setup(cfg.get('style',{}),args,a,b)
        sc.name=f'{i+1:02d} · {kind}'
        SHOTS[kind](cfg,shot)
        op.finish()
        sc.frame_set((a+b)//2)
        if args.save:
            sc.render.filepath='//frames/'
            bpy.context.preferences.filepaths.save_version=0
            bpy.ops.file.pack_all()
            bpy.ops.wm.save_as_mainfile(filepath=str(folder/f'{i+1:02d}-{kind}.blend'),compress=True)
        if args.no_render:continue
        for j,f in enumerate(todo):
            if (folder/'STOP').exists():print('STOP at',f,flush=True);return
            t=time.perf_counter()
            temp=folder/f'.wip-{f:06d}.png'
            sc.frame_set(f);sc.render.filepath=str(temp)
            bpy.ops.render.render(write_still=True)
            final=folder/f'{f:06d}.png'
            temp.replace(final)
            row={'frame':f,'shot':kind,'cold':j==0,'digest':sha,'seconds':round(time.perf_counter()-t,3)}
            with (folder/'frames.jsonl').open('a') as h:h.write(json.dumps(row)+'\n')
            print('FINISHED',kind,f,row['seconds'],flush=True)
    print('PARALLAX DONE',flush=True)
main()
