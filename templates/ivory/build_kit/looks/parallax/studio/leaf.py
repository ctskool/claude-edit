"""Full-size prompt insert. Locked type with a physical index and timed halo."""
import bpy,sys,os,json,argparse,re,math,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.dont_write_bytecode=True
import optics as op
from optics import (plate,box,key,halo,ringrect,stroke,text,group,material,track,ramp,soft,spring,into,out,pi,sin,cos,ZERO)
from shots import keycap

def typeblock(g,paras):
    # Measure the installed outlines in Blender itself, including tracking, before line breaking.
    face=bpy.data.fonts.load(str(HERE/'type/inter-tight-600.ttf'),check_existing=True)
    def fnt(name):
        c=bpy.data.curves.new(name,'FONT');c.font=face;c.align_x='LEFT';c.align_y='TOP_BASELINE'
        c.size=1.0;c.space_character=1.003;c.resolution_u=10
        c.materials.append(op.mat('printed'));c.materials.append(op.mat('change'))
        return op.put(name,c,g)
    tmp=fnt('Measure')
    def boxsize(s):
        tmp.data.body=s
        bpy.context.view_layer.update()
        bb=tmp.bound_box
        return max(v[0] for v in bb)-min(v[0] for v in bb),max(v[1] for v in bb)-min(v[1] for v in bb)
    W,H=boxsize('|H|');H=boxsize('H')[1]
    ends=boxsize('||')[0]
    tokens=[re.findall(r'\[[^]]+\][.,?!]?|\S+',t) for t in paras]
    width={tok:boxsize('|'+tok+'|')[0]-ends for tok in set(sum(tokens,[])+[' '])}
    assert all(' '.join(ts)==' '.join(p.split()) for ts,p in zip(tokens,paras))
    # Use the largest cap height and leading that fit the prescribed area.
    for cap in [i/1000 for i in range(354,243,-2)]:
        scale=cap/H
        lines=[]
        for j,para in enumerate(tokens):
            current=[]
            advance=0
            for word in para:
                w=width[word]*scale
                if w>8.01:raise ValueError('One unbroken prompt token is too wide')
                if current and advance+w>8.039:
                    lines.append((j,' '.join(current)))
                    current=[];advance=0
                current.append(word);advance+=w+width[' ']*scale
            if current:lines.append((j,' '.join(current)))
        gap=.199
        sumgap=gap*(len(paras)-1)
        lead=min(1.856*cap,(7.245-sumgap-1.375*cap)/max(1,len(lines)-1))
        if lead>=1.605*cap:break
    else:raise ValueError('The prompt needs a second page to stay legible')
    total=(len(lines)-1)*lead+sumgap+1.375*cap
    left=-4.191
    y=4.669-(7.245-total)/2-cap
    bpy.data.objects.remove(tmp,do_unlink=True)
    built=[]
    for ix,(j,copy) in enumerate(lines):
        o=fnt('Paragraph %d · line %d'%(j+1,ix+1));c=o.data;c.body=copy
        for m in re.finditer(r'\[[^]]+\]',copy):
            for z in range(m.start(),m.end()):c.body_format[z].material_index=1
        o.location=(left,y-ix*lead-gap*j,.038);o.scale=(scale,)*3
        built.append(o)
    bpy.context.view_layer.update()
    layout=[]
    for o in built:
        xs=[o.location.x+p[0]*o.scale.x for p in o.bound_box]
        ys=[o.location.y+p[1]*o.scale.y for p in o.bound_box]
        assert min(xs)>-4.35 and max(xs)<4.015 and min(ys)>-2.697 and max(ys)<4.94,(o.data.body,max(xs),min(ys))
        layout.append({'text':o.data.body,'bounds':[round(x) for x in [540+100*min(xs),960-100*max(ys),540+100*max(xs),960-100*min(ys)]]})
    assert ' '.join(' '.join(o.data.body for o in built).split())==' '.join(' '.join(paras).split())
    for a,b in zip(layout,layout[1:]):assert a['bounds'][3]<b['bounds'][1]-1,(a,b)
    return dict(cap_px=cap*100,leading_px=lead*100,lines=layout)

def page(sc,data,num,n):
    sc.render.resolution_y=1920
    sc.render.use_motion_blur=True
    sc.render.motion_blur_shutter=.33
    sc.name='Prompt %02d · '%num+data['title']
    # Unlit inks preserve contrast. The real edge, key, header and backing catch studio light.
    for name,hex in [('paper','f6f9ff'),('printed','041638'),('change','1148ed')]:
        mat=material(name,hex)
        bs=mat.node_tree.nodes['Principled BSDF']
        e=mat.node_tree.nodes.new('ShaderNodeEmission')
        e.inputs['Color'].default_value=op.rgb(hex);e.inputs['Strength'].default_value=2**.19
        mat.node_tree.links.new(e.outputs[0],mat.node_tree.nodes['Material Output'].inputs[0])
        mat.cycles.emission_sampling='NONE'
    g=group('Prompt card')
    # Continuous paper with a colored band close to its machined edge.
    box('Steel',g,(-.116,1.074,-.491),9.357,11.622,.648,.469,'polished',.194)
    box('Case',g,(-.116,1.109,-.294),9.404,11.623,.346,.477,'blue',.117)
    box('Paper edge',g,(-.116,1.125,-.147),9.322,11.497,.241,.401,'pearl',.107)
    box('Paper',g,(-.116,1.136,-.048),9.218,11.42,.089,.386,'paper',.033)
    ringrect('Cut edge',g,(-.116,1.136,-.027),9.24,11.458,.391,.016,'frost')
    box('Tab trim',g,(-.116,7.183,-.187),9.385,1.82,.392,.382,'silver',.126)
    box('Index',g,(-.116,7.207,.041),9.302,1.768,.348,.374,'deep',.144)
    ringrect('Index light',g,(-.116,7.215,.145),9.239,1.702,.375,.017,'ice')
    index=keycap(g,num,True)
    text('Heading',g,(-2.531,7.203,.283),data['title'],.624,'white',6.196,700,.022,.003,.986,'L')
    for j in (0,1):box('Pause',g,(-4.045+.139*j,5.627,.092),.086,.305,.095,.037,'blue',.017)
    text('Instruction',g,(-3.643,5.638,.072),'PAUSE TO COPY',.241,'printed',3.289,'mono',.004,.001,.991,'L')
    text('Edit fields',g,(3.829,5.64,.066),'EDIT [FIELDS]',.26,'change',3.279,'mono',.004,.001,.998,'R')
    box('Rule',g,(-.172,5.173,.028),8.032,.016,.019,.006,'polymer',.004,k=3)
    layout=typeblock(g,data['paras'])
    box('Rule',g,(-.172,-2.957,.028),8.032,.016,.019,.006,'polymer',.004,k=3)
    text('Example',g,(-4.137,-3.675,.067),'EXAMPLE',.216,'change',1.616,'mono',.004,.001,.995,'L')
    text('Value',g,(-2.063,-3.653,.069),data['example'],.331,'printed',5.983,600,.005,.001,.995,'L')
    # Reflections and a physical detent at the edge mark the entry. Copy stays still on every frame.
    coils=[]
    for j,c in enumerate(('tint','ring','iris','tint','ice')):
        rail=group('Depth '+str(j))
        halo('Sweep',rail,ZERO,7.235+j*.545,.092 if j%2==0 else .037,c)
        coils.append(rail)
    pin=group('Index light',g)
    plate('Rim',pin,ZERO,.114,.082,'polished',.032,N=44)
    plate('Dot',pin,(0,0,.044),.081,.055,'aqua',.019,N=42)
    for f in range(-1,n+1):
        t=f/(n-1)
        move=ramp(f,-2,11,spring)
        key(index,f,(-3.642,7.165+.389*(1-move),.272+.671*(1-move)),(5*(1-move),-26*(1-move),-7*(1-move)),.567+.12*(1-move))
        key(pin,f,(4.073,7.224,.258),ZERO,.0001+ramp(f,5,15,spring))
        for j,item in enumerate(coils):
            key(item,f,(-1.1,1.819,-6.381-.768*j),(23+j*4,7+13*(j%2),9+j*12+t*(45+num*7)))
        op.lens(f,0,0,.038,10.8,0,0,0,6.8,0,86)
    return layout

def main():
    if not bpy.app.background or bpy.data.filepath:raise RuntimeError('Open a clean background instance')
    p=argparse.ArgumentParser()
    p.add_argument('config',type=Path);p.add_argument('folder',type=Path)
    p.add_argument('--first',type=int,default=1);p.add_argument('--scale',type=int,default=100);p.add_argument('--samples',type=int,default=48)
    for k in ['cpu','save','proof']:p.add_argument('--'+k,action='store_true')
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    cfg=json.loads(args.config.read_text('utf8'))
    for j,data in enumerate(cfg):
        n=data['end']-data['start'];num=j+args.first
        base=args.folder/f'{num:02d}'
        base.mkdir(exist_ok=True,parents=True)
        sc=op.setup({'shutter':.34},args,0,n)
        report=page(sc,data,num,n)
        (base/'copy.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
        op.finish()
        sc.frame_set(n//2)
        if args.save:
            sc.render.filepath='//frames/'
            bpy.context.preferences.filepaths.save_version=0
            bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(base/'prompt.blend'),compress=True)
        print('PARALLAX',num,report['cap_px'],len(report['lines']),'lines',flush=True)
        for f in ([n//2] if args.proof else range(n)):
            if (args.folder/'STOP').is_file():return
            file=base/f'{f:06d}.png'
            if file.is_file():
                with file.open('rb') as h:
                    h.seek(-8,2)
                    if h.read(8)!=b'IEND\xaeB\x60\x82':raise ValueError('Incomplete frame '+str(file))
                continue
            tmp=base/('.in-progress-'+file.name)
            sc.frame_set(f);sc.render.filepath=str(tmp)
            bpy.ops.render.render(write_still=True)
            tmp.replace(file)
main()
