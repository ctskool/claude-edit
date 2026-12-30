"""Build an original, silent 1080×960 Parallax shot sequence for a Claude Edit upper panel."""
from __future__ import annotations
import argparse, array, hashlib, json, math, os, shutil, subprocess, sys, re, platform
from pathlib import Path
from stage import probe
import sequence,tracking

ROOT=Path(__file__).resolve().parent
PALETTE=('blue','iris','aqua','lavender','orange','ink','ultramarine','mark')
ICONS=('motion','voice','cut','check','film','folder')
KINDS=('timer','edit','steps','download','folders','tools','splice','animate','compare','follow')+sequence.KINDS

def require(ok,what):
    if not ok:raise ValueError(what)

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def save(path,value):
    with Path(path).open('x',encoding='utf-8',newline='\n') as file:json.dump(value,file,indent=2,ensure_ascii=False);file.write('\n')

def text_ok(name,n):
    return isinstance(name,str) and name.strip()==name and 0<len(name)<=n and name.isprintable()

def validate(cfg):
    require(cfg.get('fps')==30,'This kit uses a 30 fps timebase')
    shots=cfg.get('shots')
    require(isinstance(shots,list) and shots,'Add at least one shot')
    end=0
    settings=cfg.get('style',{})
    if 'folder_tint' in cfg:
        require(re.fullmatch(r'#?[0-9a-fA-F]{6}',cfg['folder_tint']),'Use six hex digits for folder_tint')
    if 'signalPeaks' in cfg:
        require(all(len(vals)==100 and all(0<=x<=1 for x in vals) for vals in cfg['signalPeaks'].values()),'Use 100 normalized values for each signalPeaks envelope')
    for k in ('accent','blue','ink'):
        if k in settings:require(re.fullmatch(r'#?[0-9a-fA-F]{6}',settings[k]),f'{k} must be a six-digit hex colour')
    if 'background' in settings:
        bg=settings['background']
        require(len(bg)==5 and all(re.fullmatch(r'#?[0-9a-fA-F]{6}',x) for x in bg),'Use five six-digit colours from centre to edge')
    require(0<=settings.get('shutter',.44)<=1,'Shutter must be between 0 and 1')
    for i,s in enumerate(shots):
        a,b,k=s['in'],s['out'],s['type']
        require(k in KINDS,'Unknown shot '+str(k))
        require(type(a) is int and type(b) is int and a==end and b-a>=12,f'{k} must start at {end} and last at least 12 frames')
        end=b
        if k in sequence.KINDS:sequence.validate(cfg,s,require,text_ok)
        if k=='compare':
            info=cfg['compare']
            require(text_ok(info['title'],17) and text_ok(info['command'],16),'Use a short title and command')
            require(len(info['verbs'])==2 and all(text_ok(v,10) for v in info['verbs']),'Use two concise verbs')
            require(type(s.get('match')) is int and a+40<=s['match']<=b-24,'Allow time to approach and reveal the two pages')
            require(type(info['index']) is int and 1<=info['index']<=9,'Index is 1 to 9')
            for name in ('before','after'):
                sheet=info[name]
                path=Path(sheet['path'])
                require(path.is_file() and path.suffix.lower() in ('.png','.webp','.jpg','.jpeg'),'Provide the original capture for '+name)
                for field in ('match','detail'):
                    triple=sheet[field]
                    require(len(triple)==3 and all(isinstance(x,(int,float)) and x>=0 for x in triple) and triple[-1]>0,'Use [center x, center y, width] in original pixels')
        if k in ('timer','edit'):
            require(b-a>=32 and i+1<len(shots) and shots[i+1]['type']=='steps',f'{k} needs at least 32 frames and then a steps shot')
        if k=='timer':
            require(type(s.get('seconds')) is int and 1<=s['seconds']<=999,'Seconds must be 1–999')
            require(text_ok(s.get('unit','seconds'),12),'Use a short time unit')
        if k=='steps':
            labels=cfg.get('steps',[])
            require(2<=len(labels)<=7 and all(text_ok(label,15) for label in labels),'Use 2–7 concise step names, each up to 15 characters')
            require(type(s.get('selected',1)) is int and 1<=s.get('selected',1)<=len(labels),'Selected step is one-based')
            require(type(s.get('hit')) is int and a+14<s['hit']<b-12,'The hit frame needs room for both the approach and title')
            require(0<=s.get('overview',0)<=6,'Overview can add up to 6 frames')
        if k in ('download','tools','folders','splice'):
            tools=cfg.get('tools',[])
            require(len(tools)==4,'Use four tool records')
            for item in tools:
                require(text_ok(item['name'],18) and item['icon'] in ICONS and item['colour'] in PALETTE,'Check tool name, icon and colour')
                if 'purpose' in item:require(text_ok(item['purpose'],21),'Use a short purpose')
        if k=='folders':
            require(len(cfg.get('folders',[]))==3 and all(text_ok(x,17) for x in cfg['folders']),'Use three folder names, up to 17 characters')
        if k=='tools':
            c=[t['cue'] for t in tools]
            require(all(type(v) is int for v in c) and c[0]>=a+19 and c[-1]<=b-20 and all(y-x>=13 for x,y in zip(c,c[1:])),'Leave 19 frames before, 13 between and 20 after tool cues')
        if k in ('edit','splice','animate'):
            require(text_ok(cfg.get('brand'),14),'Supply a brand name up to 14 characters')
        if k=='edit':require(text_ok(cfg.get('product'),20),'Supply a product name up to 20 characters')
        if k in ('edit','splice'):
            key='opening' if k=='edit' else 'reprise'
            waves=cfg.get('mic') or read(cfg['peaks'])
            require(len(waves[key])==100 and all(0<=v<=1 for v in waves[key]),f'{key} needs 100 measured amplitudes in [0,1]')
        if k in ('rough','recap','board','revise','wheel'):
            peaks=cfg.get('mic') or read(cfg['peaks'])
            for field in ('opening','reprise'):
                require(len(peaks[field])==100 and all(0<=x<=1 for x in peaks[field]),'Use 100 measured values for each of opening and reprise')
        if k in ('splice','rough') and 'proof' in cfg:
            data=read(cfg['proof'])
            require(len(data.get('frames',[])) in (0,8),'The proof takes eight real frames, or no frames')
            for file in data.get('frames',[]):
                path=(Path(cfg['proof']).parent/file).resolve(strict=True)
                require(path.is_file() and path.suffix.lower() in ('.png','.jpg','.jpeg','.webp'),'Check the filmstrip image extensions')
            for key in ('before','pause','after'):
                require(data.get(key) and all(0<=x<=1 for x in data[key]),'Missing or invalid envelope '+key)
            require(0<data.get('duration',0)<100,'Check the measured duration')
    return end

def find_blender(explicit):
    if explicit:
        app=shutil.which(str(explicit))
        if app:return app
        path=Path(explicit).expanduser()
        if path.is_file():return str(path.resolve())
        raise FileNotFoundError(explicit)
    if os.getenv('BLENDER_EXE'):return find_blender(os.getenv('BLENDER_EXE'))
    if shutil.which('blender'):return shutil.which('blender')
    if os.name=='nt':
        folder=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Blender Foundation'
        for exe in sorted(folder.glob('Blender 5*/blender.exe'),reverse=True):
            if exe.is_file():return str(exe)
    if platform.system()=='Darwin':return find_blender('/Applications/Blender.app/Contents/MacOS/Blender')
    raise FileNotFoundError('Blender 5 was not found. Pass its executable with --blender.')

def measure(file,start,length):
    """Read the real recording. Only the 100 amplitude samples are kept."""
    cmd=['ffmpeg','-v','error','-nostdin','-ss',str(start),'-t',str(length),'-i',str(file),'-vn','-ac','1','-ar','12000','-f','s16le','pipe:1']
    data=array.array('h',subprocess.check_output(cmd))
    if sys.byteorder!='little':data.byteswap()
    require(len(data)>=12000*(length-.05),'Recording ends before the selected waveform window')
    peaks=[]
    for j in range(100):
        sub=data[j*len(data)//100:(j+1)*len(data)//100]
        peaks.append(math.sqrt(sum(x*x for x in sub)/max(1,len(sub))))
    peak=max(1,max(peaks))
    return [round((x/peak)**.67,4) for x in peaks]

def prepare(args):
    src=args.config.resolve()
    cfg=read(src)
    sequence.setup(cfg,src.parent)
    tracking.setup(cfg,src.parent,require,digest)
    if 'compare' in cfg:
        for k in ('before','after'):
            page=cfg['compare'][k]
            page['path']=str((getattr(args,k) or src.parent/page['path']).resolve())
    if args.waveform:cfg.pop('peaks',None)
    for k in ('peaks','proof'):
        if cfg.get(k):cfg[k]=str((src.parent/cfg[k]).resolve(strict=True))
    if args.selected is not None or args.hold:
        require(any(s['type']=='steps' for s in cfg['shots']),'Use --selected and --hold with the steps shot')
    if args.labels is not None:
        cfg['steps']=[s.strip() for s in args.labels.split('|')]
    for k in ('brand','product','mark'):
        if getattr(args,k) is not None:cfg[k]=getattr(args,k)
    if args.brand and args.brand.lower()!='claude' and args.mark is None:cfg['mark']='initial'
    if args.seconds is not None or args.selected is not None or args.hold:
        require(args.seconds is None or any(s['type']=='timer' for s in cfg['shots']),'Use a timer configuration with --seconds')
        for i,s in enumerate(cfg['shots']):
            if s['type']=='timer' and args.seconds is not None:
                s['seconds']=args.seconds
                if 'unit' not in s and args.seconds==1:s['unit']='second'
            if s['type']=='steps':
                if args.selected is not None:s['selected']=args.selected
                if args.hold:
                    s['hold']=True
                    cfg['shots']=cfg['shots'][:i+1]
                    break
    for k in ('accent','blue'):
        if getattr(args,k):cfg.setdefault('style',{})[k]=getattr(args,k)
    if args.waveform:
        require(any(s['type'] in ('edit','splice') for s in cfg['shots']), 'Use --waveform with the editor opener or splice')
        cfg.pop('peaks',None)
        cfg['mic']={}
        for shot in cfg['shots']:
            k={'edit':'opening','splice':'reprise'}.get(shot['type'])
            if k:cfg['mic'][k]=measure(args.waveform,shot['in']/30,(shot['out']-shot['in'])/30)
    return cfg

def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest() if sys.version_info>=(3,11) else hashlib.sha256(f.read()).hexdigest()

def encode(out,count,scale):
    folder=out/'frames'
    for i in range(count):
        if not (folder/f'{i:06d}.png').is_file():raise ValueError(f'Missing frame {i}. Resume the same render without --frames.')
    target=out/'upper.mp4'
    if target.exists():
        receipt=out/'receipt.json'
        require(receipt.exists() and read(receipt).get('sha256')==digest(target),'Existing MP4 has no matching receipt. Use a new folder.')
        return target
    dest=out/'working.mp4'
    cmd=['ffmpeg','-hide_banner','-v','error','-nostdin','-framerate','30','-start_number','0','-i',str(folder/'%06d.png'),
         '-frames:v',str(count),'-vf','scale=out_color_matrix=bt709:out_range=tv:flags=lanczos,format=yuv420p,setsar=1',
         '-c:v','libx264','-preset','slow' if scale==100 else 'fast','-threads','7','-crf','14','-pix_fmt','yuv420p',
         '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-movflags','+faststart','-an','-n',str(dest)]
    sheet=read(out/'resolved.json')['shots'][0]
    if sheet['type']=='follow':tracking.overlay(sheet['capture'],folder,count,scale,dest)
    else:subprocess.run(cmd,check=True)
    stream=probe(dest)
    width,height=1080*scale//100,960*scale//100
    require((stream['width'],stream['height'],stream['r_frame_rate'],int(stream['nb_frames']))==(width,height,'30/1',count),'Frame or geometry mismatch')
    receipt={'width':width,'height':height,'fps':30,'frames':count,'seconds':count/30,'sha256':digest(dest),'file':target.name}
    save(out/'receipt.json',receipt)
    dest.rename(target)
    return target

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('config',type=Path,help='A cue sheet. See examples/timer.json or examples/editor.json.')
    p.add_argument('--out',type=Path,help='New output folder, or an interrupted render with the same settings')
    p.add_argument('--check',action='store_true',help='Validate the cue sheet without writing anything')
    p.add_argument('--blender',type=Path)
    p.add_argument('--draft',action='store_true',help='540×480, 12 samples')
    p.add_argument('--samples',type=int,help='Override Cycles sample count')
    p.add_argument('--cpu',action='store_true')
    p.add_argument('--save',action='store_true',help='Also save editable Blender scenes with packed media')
    p.add_argument('--scenes-only',action='store_true',help='Write native .blend files without rendering')
    p.add_argument('--frames',default='all',help='Preview only selected PNG frames, e.g. 12,83,120-125')
    p.add_argument('--seconds',type=int,help='Displayed time on the stopwatch')
    p.add_argument('--labels',help='Step names in order, separated by |')
    p.add_argument('--selected',type=int,help='One-based step number')
    p.add_argument('--hold',action='store_true',help='End on the selected step instead of continuing to the tools')
    p.add_argument('--waveform',type=Path,help='Aligned real voice file for the editor example')
    p.add_argument('--brand');p.add_argument('--product');p.add_argument('--mark',choices=['claude','initial'])
    p.add_argument('--before',type=Path);p.add_argument('--after',type=Path)
    p.add_argument('--blue');p.add_argument('--accent')
    args=p.parse_args()
    cfg=prepare(args)
    n=validate(cfg)
    scale=50 if args.draft else 100
    spp=args.samples if args.samples is not None else (12 if args.draft else 64)
    require(1<=spp<=4096,'Check --samples')
    if args.frames!='all':
        for bit in args.frames.split(','):
            require(re.fullmatch(r'\d+(?:-\d+)?',bit), 'Use a list of zero-based frame numbers or inclusive ranges')
            seq=list(map(int,bit.split('-')))
            require(0<=seq[0]<=seq[-1]<n,'Preview frame outside sheet')
    print(f'Checked {len(cfg["shots"])} shots, {n} frames, {n/30:.3f} s.')
    if args.check:return
    if args.out is None:p.error('Specify --out DIRECTORY or --check')
    app=find_blender(args.blender)
    if not args.scenes_only and args.frames=='all':
        for tool in ('ffmpeg','ffprobe'):require(shutil.which(tool),f'{tool} is required for MP4 output')
    out=args.out.resolve()
    cfgpath=out/'resolved.json'
    if out.exists() and any(out.iterdir()):
        require(cfgpath.is_file() and read(cfgpath)==cfg,'Use a fresh output folder for different content')
    else:
        out.mkdir(parents=True,exist_ok=True);save(cfgpath,cfg)
    worker=ROOT/'studio/render.py'
    command=[app,'-b','--factory-startup','-t','7','--python-exit-code','1','--python',str(worker),'--',str(cfgpath),str(out/'frames'),
             '--scale',str(scale),'--samples',str(spp),'--frames',args.frames]
    if args.cpu:command.append('--cpu')
    if args.save or args.scenes_only:command.append('--save')
    if args.scenes_only:command.append('--no-render')
    with (out/'blender.log').open('a',encoding='utf-8') as log:
        proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
        for line in proc.stdout:
            log.write(line)
            if line.startswith('PARALLAX') or line.startswith('STOP at') or (line.startswith('FINISHED') and int(line.split()[2])%15==0):
                print(line.rstrip(),flush=True);log.flush()
        if proc.wait():raise RuntimeError('See '+str(out/'blender.log'))
    if (out/'frames/STOP').exists():print('Paused. Remove the STOP file and repeat this command to resume.');return
    if args.scenes_only or args.frames!='all':
        print('Selected scenes or frames are in',out/'frames');return
    print('Upper panel:',encode(out,n,scale))

if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,subprocess.CalledProcessError) as exc:
        print('Parallax:',exc,file=sys.stderr);raise SystemExit(2)
