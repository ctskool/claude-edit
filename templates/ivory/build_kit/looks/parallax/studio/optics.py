"""Physical type and hardware, in a Y-up composition with the lens on +Z."""
import bpy, math, json, os
from mathutils import Vector, Euler
from math import sin, cos, pi, tau, radians as rad, sqrt
from pathlib import Path

HERE=Path(__file__).resolve().parent
S=.12
V=Vector
ZERO=(0,0,0)
def clamp(x): return max(0.,min(1.,x))
def mix(a,b,t): return a+(b-a)*t
def vlerp(a,b,t): return tuple(mix(q,r,t) for q,r in zip(a,b))
def ease(t): return (3-2*t)*t*t
def soft(t): return t*t*t*(10+t*(6*t-15))
def out(t): return 1-(1-t)**3
def into(t): return t*t*t
def ex(t): return 0 if t==0 else (1 if t==1 else 1-2**(-8*t))
def spring(t): return 1+(t-1)**2*(2.16*(t-1)+1.16)
def linear(t): return t
def ramp(t,a,b,fn=ease): return fn(clamp((t-a)/(b-a)))
def track(t,knots,fn=ease):
    if t<=knots[0][0]:return knots[0][1]
    for k,l in zip(knots,knots[1:]):
        if t<=l[0]:
            r=ramp(t,k[0],l[0],l[2] if len(l)>2 else fn)
            return vlerp(k[1],l[1],r) if isinstance(l[1],(list,tuple)) else mix(k[1],l[1],r)
    return knots[-1][1]
def rgb(value):
    if not isinstance(value,str):return (*value[:3],1.0)
    h=value.strip('#')
    def lin(n):
        v=int(n,16)/255
        return v/12.92 if v<.04045 else ((v+.055)/1.055)**2.4
    return tuple(lin(h[i:i+2]) for i in (0,2,4))+(1.0,)
def rot(xyz):return Euler(tuple(rad(i) for i in xyz),'XYZ')
def put(n,data=None,p=None,loc=ZERO,r=ZERO):
    o=bpy.data.objects.new(n,data)
    coll.objects.link(o)
    if p is not None:o.parent=p
    o.location=loc;o.rotation_euler=rot(r)
    if data is None:o.empty_display_size=.22
    return o
def group(name,p=None,loc=ZERO,r=ZERO):return put(name,None,p or root,loc,r)
def key(o,t,x=None,r=None,s=None):
    for attr,val in (('location',x),('rotation_euler',rot(r) if r is not None else None),('scale',(s,s,s) if isinstance(s,(int,float)) else s)):
        if val is not None:
            setattr(o,attr,val)
            o.keyframe_insert(data_path=attr,frame=t,group='Motion')
def material(name,col,rough=.3,metal=0,coat=.0,light=0,spec=.32,trans=0):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    c=rgb(col)
    m.diffuse_color=c
    b=m.node_tree.nodes.get('Principled BSDF')
    for key,value in {'Base Color':c,'Roughness':rough,'Metallic':metal,'Coat Weight':coat,'Coat Roughness':.14,'Emission Color':c,'Emission Strength':light,'Specular IOR Level':spec,'Transmission Weight':trans}.items():
        b.inputs[key].default_value=value
    MAT[name]=m
    return m
def colors(cfg):
    global MAT
    MAT={}
    material('porcelain','edf3ff',.3,.04,.17,.05)
    material('frost','accdff',.25,.32,.45,.02)
    material('pearl','d3e3ff',.26,.2,.36,.03)
    material('polymer','90b6fa',.34,.16,.3)
    material('silver','c1d4f4',.21,.94,.34)
    material('polished','f1f8ff',.115,.98,.24)
    material('graphite','20335c',.22,.69,.32)
    material('white','ffffff',.29,0,.04,.54,.1)
    material('ink',cfg.get('ink','04163c'),.31,0,0,0,.10)
    material('muted','49639c',.33,.08,.0,.0,.15)
    material('blue',cfg.get('blue','1248ed'),.28,.18,.25,.20,.18)
    material('ultramarine','062aa5',.18,.27,.36,.1,.26)
    material('deep','061954',.215,.25,.28,.13,.21)
    material('iris','3675ff',.23,.20,.43,.19,.21)
    material('ice','62cbff',.22,.12,.47,.42)
    material('neon','89eaff',.16,0,.12,1.36)
    material('ring','76baff',.17,.46,.38,.34,.42)
    material('azure','3667f4',.22,.28,.44,.25)
    material('aqua','4ddfc7',.29,.09,.25,.24)
    material('orange',cfg.get('accent','ff5927'),.285,.06,.22,.32,.24)
    material('copper','e55e35',.22,.67,.21,.15)
    material('mark','fc6237',.235,.1,.22,.32,.26)
    material('tangerine','ffab55',.23,.24,.31,.23,.3)
    material('lavender','9862ff',.23,.15,.24,.2,.24)
    material('clear','b1d8ff',.12,.08,.64,.015,.42,.77)
    material('tint','347dff',.17,.12,.45,.095,.40,.52)
    material('ground','1859dd',.45,.07,.01,.15)
def mat(name):
    return MAT[name] if isinstance(name,str) else name
def geom(n,vs,fs,m,p,xyz=ZERO,r=ZERO,bevel=0,seg=3,smooth=True):
    mesh=bpy.data.meshes.new(n)
    mesh.from_pydata(vs,[],fs);mesh.update()
    mesh.materials.append(mat(m))
    o=put(n,mesh,p or root,xyz,r)
    if smooth:mesh.polygons.foreach_set('use_smooth',[True]*len(fs))
    if bevel>0:
        b=o.modifiers.new('Machined edge','BEVEL')
        b.width=bevel;b.segments=seg;b.limit_method='ANGLE';b.angle_limit=.42
        b.harden_normals=True
        b.use_clamp_overlap=True
        w=o.modifiers.new('Face normals','WEIGHTED_NORMAL')
        w.keep_sharp=True
    return o
def loop(w,h,cr,k=12):
    rx=min(cr,w*.49999,h*.49999)
    if rx<=0:return [(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]
    pts=[]
    for i,(x,y) in enumerate([(1,1),(-1,1),(-1,-1),(1,-1)]):
        for j in range(k+1):
            a=(i+j/k)*pi/2
            pts.append((x*(w*.5-rx)+cos(a)*rx,y*(h*.5-rx)+sin(a)*rx))
    return pts
def disk(rad,segments=128):return [(rad*cos(i*tau/segments),rad*sin(i*tau/segments)) for i in range(segments)]
def edge(n,pts,m,p,xyz=ZERO,r=ZERO,thickness=.015,closed=True,sides=3):
    c=bpy.data.curves.new(n,'CURVE')
    c.dimensions='3D';c.resolution_u=2;c.bevel_depth=thickness;c.bevel_resolution=sides;c.use_fill_caps=True
    spline=c.splines.new('POLY')
    spline.points.add(len(pts)-1)
    spline.points.foreach_set('co',[q for pt in pts for q in (pt[0],pt[1],pt[2] if len(pt)>2 else 0,1)])
    spline.use_cyclic_u=closed
    c.materials.append(mat(m))
    return put(n,c,p or root,xyz,r)
def slab(n,pts,d,m,p,xyz=ZERO,r=ZERO,b=.01,sg=3):
    pts=list(pts)
    if math.dist(pts[0],pts[-1])<.00001:pts.pop()
    if sum(v[0]*w[1]-v[1]*w[0] for v,w in zip(pts,pts[1:]+pts[:1]))<0:pts.reverse()
    N=len(pts);vs=[(x,y,z) for z in [-d*.5,d*.5] for x,y in pts]
    fs=[tuple(reversed(range(N))),tuple(range(N,N*2))]
    for i in range(N):
        j=(i+1)%N;fs.append((i,j,j+N,i+N))
    return geom(n,vs,fs,m,p,xyz,r,min(b,d*.465),sg,b>0)
def box(n,p,xyz,w,h,d,cr,m,b=.018,r=ZERO,k=10):
    # Loft the edge profile explicitly. Thin capsules keep their highlights even at macro scale.
    b=min(b,cr*.87,d*.48)
    if b<.0008:return slab(n,loop(w,h,cr,k),d,m,p,xyz,r,b)
    rings=[]
    for j in range(5):
        a=(1-j/4)*pi/2
        rings.append((b*(1-cos(a)),-d*.5+b*(1-sin(a))))
    rings += [(q,-z) for q,z in reversed(rings)]
    vs=[]
    for q,z in rings:
        vs.extend((x,y,z) for x,y in loop(w-2*q,h-2*q,cr-q,k))
    N=len(vs)//len(rings)
    L=len(vs)-N
    fs=[tuple(reversed(range(N))),tuple(range(L,L+N))]
    for j in range(len(rings)-1):
        for i in range(N):
            u=j*N+i;v=j*N+(i+1)%N
            fs.append((u,v,v+N,u+N))
    o=geom(n,vs,fs,m,p,xyz,r)
    for f in o.data.polygons[:2]:f.use_smooth=False
    return o
def plate(n,p,xyz,radius,d,m,b=.013,r=ZERO,N=96):
    return slab(n,disk(radius,N),d,m,p,xyz,r,b,4)
def halo(n,p,xyz,radius,th,m,r=ZERO):
    return edge(n,disk(radius,160 if radius>1 else 64),m,p,xyz,r,th,True)
def tube(n,p,xyz,ro,ri,d,m,b=.012,r=ZERO,N=144):
    vs=[(x,y,z) for z,rr in [(-d*.5,ro),(d*.5,ro),(d*.5,ri),(-d*.5,ri)] for x,y in disk(rr,N)]
    fs=[]
    for j in range(4):
        for i in range(N):
            a=j*N+i;b1=j*N+(i+1)%N
            fs.append((a,b1,(b1+N)%(4*N),(a+N)%(4*N)))
    return geom(n,vs,fs,m,p,xyz,r,b,4)
def stroke(n,p,pts,m,thick=.035,xyz=ZERO,r=ZERO):
    return edge(n,pts,m,p,xyz,r,thick,False)
def ringrect(n,p,xyz,w,h,cr,th,m,r=ZERO):
    return edge(n,loop(w,h,cr),m,p,xyz,r,th)
def text(n,p,xyz,body,h,m='ink',w=99,weight=600,depth=.008,bevel=.002,spacing=.982,align='C',r=ZERO):
    if not body:return
    fontkey=str(weight)
    if fontkey not in faces:
        path=HERE/'type'/('jetbrains-mono-600.ttf' if weight=='mono' else f'inter-tight-{weight}.ttf')
        faces[fontkey]=bpy.data.fonts.load(str(path),check_existing=True)
    c=bpy.data.curves.new(n,'FONT')
    c.body=str(body);c.font=faces[fontkey];c.align_x='CENTER';c.align_y='CENTER'
    c.size=1;c.space_character=spacing;c.resolution_u=10;c.materials.append(mat(m))
    o=put(n,c,p,xyz)
    bpy.context.view_layer.update()
    bb=o.bound_box;xs=[v[0] for v in bb];ys=[v[1] for v in bb]
    a,b=min(xs),max(xs);d,e=min(ys),max(ys)
    scale=min(h/max(.001,e-d),w/max(.001,b-a))
    c.offset_x= -({'C':(a+b)/2,'L':a,'R':b}[align])
    c.offset_y= -(d+e)/2
    c.extrude=depth/scale;c.bevel_depth=bevel/scale;c.bevel_resolution=2
    o.scale=(scale,)*3;o.rotation_euler=rot(r)
    return o
def logo(p,xyz,size=1.0,depth=.068,m='mark',r=ZERO):
    pts=json.loads((HERE/'art/claude.json').read_text())
    return slab('Claude · brand mark',[(x*size,y*size) for x,y in pts],depth,m,p,xyz,r,min(.007,depth*.21),3)
def area(n,loc,target,size,sz2,power,c):
    d=bpy.data.lights.new(n,'AREA');d.energy=power*S*S;d.shape='RECTANGLE';d.size=size*S;d.size_y=sz2*S;d.color=rgb(c)[:3]
    o=put(n,d,None,V(loc)*S)
    o.rotation_euler=(V(target)-V(loc)).to_track_quat('-Z','Y').to_euler()
    return o
def panel_bg(config):
    # Matte seamless sweep in camera space plus independent reflective studio illumination.
    m=bpy.data.materials.new('Seamless cobalt light pool')
    m.use_nodes=True
    nodes=m.node_tree.nodes;L=m.node_tree.links.new;nodes.clear()
    out=nodes.new('ShaderNodeOutputMaterial')
    uv=nodes.new('ShaderNodeTexCoord')
    d=nodes.new('ShaderNodeVectorMath');d.operation='DISTANCE'
    L(uv.outputs['Window'],d.inputs[0])
    d.inputs[1].default_value=(.36,.83,0)
    ramp=nodes.new('ShaderNodeValToRGB');c=ramp.color_ramp;c.interpolation='B_SPLINE'
    colors=config.get('background',['79bcff','397cfa','0d43bf','051a65','020c2e'])
    levels=[0,.31,.62,.92,1]
    c.elements.remove(c.elements[-1]);c.elements[0].color=rgb(colors[0])
    for i in range(1,5):c.elements.new(levels[i]).color=rgb(colors[i])
    L(d.outputs['Value'],ramp.inputs['Fac'])
    e=nodes.new('ShaderNodeEmission');e.inputs['Strength'].default_value=1
    L(ramp.outputs['Color'],e.inputs['Color']);L(e.outputs[0],out.inputs[0])
    bg=geom('Cobalt seamless',[(-50,-50,-8),(50,-50,-8),(50,50,-8),(-50,50,-8)],[(0,1,2,3)],m,cam)
    for attr in ['visible_diffuse','visible_glossy','visible_transmission','visible_shadow','visible_volume_scatter']:setattr(bg,attr,False)
    bg.visible_transmission=True
    if hasattr(m,'cycles'):m.cycles.emission_sampling='NONE'
def setup(cfg,opts,start,stop):
    global sc,root,cam,coll,faces
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc=bpy.context.scene;coll=sc.collection;faces={}
    sc.name='Parallax'
    sc.render.engine='CYCLES'
    devices=bpy.context.preferences.addons['cycles'].preferences
    gpu=None
    for api in (['OPTIX','CUDA','METAL','HIP'] if not opts.cpu else []):
        try:
            devices.compute_device_type=api;devices.refresh_devices()
            cards=[d for d in devices.devices if d.type==api]
            if cards:
                for d in devices.devices:d.use=d.type==api
                gpu=cards[0].name+' / '+api;break
        except (TypeError,RuntimeError):pass
    sc.cycles.device='GPU' if gpu else 'CPU'
    print('PARALLAX DEVICE',gpu or 'CPU',bpy.app.version_string,flush=True)
    sc.render.resolution_x=1080;sc.render.resolution_y=960;sc.render.resolution_percentage=opts.scale
    sc.render.fps=30;sc.render.fps_base=1;sc.frame_start=start;sc.frame_end=stop-1
    sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB';sc.render.image_settings.color_depth='8';sc.render.image_settings.compression=20
    sc.render.use_persistent_data=True;sc.render.use_file_extension=True
    sc.cycles.samples=opts.samples;sc.cycles.use_denoising=True;sc.cycles.use_adaptive_sampling=False
    sc.cycles.max_bounces=6;sc.cycles.diffuse_bounces=2;sc.cycles.glossy_bounces=3;sc.cycles.transmission_bounces=5;sc.cycles.transparent_max_bounces=6
    sc.cycles.caustics_reflective=False;sc.cycles.caustics_refractive=False
    sc.cycles.sample_clamp_indirect=3;sc.cycles.sample_clamp_direct=12;sc.cycles.seed=482;sc.cycles.use_animated_seed=False
    if gpu:
        try:sc.cycles.denoiser='OPENIMAGEDENOISE';sc.cycles.denoising_use_gpu=True;sc.cycles.denoising_prefilter='FAST'
        except (TypeError,AttributeError):pass
    sc.render.use_motion_blur=True;sc.render.motion_blur_shutter=cfg.get('shutter',.45)
    sc.view_settings.view_transform='Standard'
    sc.view_settings.look='None';sc.view_settings.exposure=-.19
    sc.render.dither_intensity=1.25
    sc.world=bpy.data.worlds.new('Studio dome');sc.world.use_nodes=True
    env=sc.world.node_tree.nodes.get('Background')
    env.inputs[0].default_value=rgb('b5cbff');env.inputs[1].default_value=.30
    root=put('Parallax • Stage')
    root.scale=(S,)*3
    colors(cfg)
    cam=put('Hero lens',bpy.data.cameras.new('Product lens'))
    sc.camera=cam;cam.data.sensor_width=36;cam.data.sensor_fit='HORIZONTAL';cam.data.clip_start=.001
    cam.data.dof.use_dof=True;cam.data.dof.aperture_blades=8
    panel_bg(cfg)
    area('Key · silk',(-5.1,6.8,9.5),(0,0,0),8,6,930,'fff9ed')
    area('Right · window',(6.8,1.5,5.6),(0,0,.2),3.2,8,340,'d8eaff')
    area('Far · rim',(1.3,5,-3.5),(0,0,0),8,1.2,920,'88c6ff')
    area('Near · long strip',(-2.8,-7,2.1),(0,0,0),8,.85,245,'77b8ff')
    area('Left edge',(-7.6,-.3,-1.7),(0,0,0),.8,6.8,315,'f4f8ff')
    return sc
def lens(f,x,y,z,width,tilt=0,yaw=0,roll=0,ap=1.7,focus=0,mm=52):
    # Aim plus orbit, with a real focus pull independent of dolly or lens length.
    distance=width*mm/36
    rotation=rot((tilt,yaw,roll))
    cam.location=(V((x,y,z))+rotation.to_matrix()@V((0,0,distance)))*S
    cam.rotation_euler=rotation
    cam.data.lens=mm
    cam.data.dof.focus_distance=(distance+focus)*S
    cam.data.dof.aperture_fstop=ap
    for o,attr in [(cam,'location'),(cam,'rotation_euler'),(cam.data,'lens'),(cam.data.dof,'focus_distance'),(cam.data.dof,'aperture_fstop')]:
        o.keyframe_insert(data_path=attr,frame=f)
def finish():
    for action in bpy.data.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for c in bag.fcurves:
                        for k in c.keyframe_points:k.interpolation='LINEAR'
    bpy.context.view_layer.update()


def sweep(obj,base,idle,active):
    # A sharp lighting edge travels through every surface on the same key.
    # Both text and substrate resolve in the key's space, so contrast never fades to grey.
    look=mat(idle).copy()
    look.name='Sweep · '+obj.name
    nodes=look.node_tree.nodes;links=look.node_tree.links
    dark=nodes.get('Principled BSDF')
    light=nodes.new('ShaderNodeBsdfPrincipled')
    proto=mat(active).node_tree.nodes.get('Principled BSDF')
    for i in proto.inputs:
        if hasattr(i,'default_value') and i.name in light.inputs:light.inputs[i.name].default_value=i.default_value
    mix=nodes.new('ShaderNodeMixShader')
    uv=nodes.new('ShaderNodeTexCoord');uv.object=base
    xyz=nodes.new('ShaderNodeSeparateXYZ')
    links.new(uv.outputs['Object'],xyz.inputs['Vector'])
    less=nodes.new('ShaderNodeMath');less.operation='LESS_THAN'
    links.new(xyz.outputs[0],less.inputs[0])
    links.new(less.outputs[0],mix.inputs[0])
    links.new(dark.outputs[0],mix.inputs[1]);links.new(light.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],nodes.get('Material Output').inputs[0])
    obj.data.materials[0]=look
    def run(f,value):
        x=less.inputs[1];x.default_value=value
        x.keyframe_insert(data_path='default_value',frame=f)
    return run
def film(p,src,pos,w,h,cr=.048):
    # A flat media plane carries untouched frame pixels, rounded in its local coordinates.
    path=Path(src).resolve(strict=True)
    m=bpy.data.materials.new('Media · '+path.name);m.use_nodes=True
    nodes=m.node_tree.nodes;nodes.clear();link=m.node_tree.links.new
    out=nodes.new('ShaderNodeOutputMaterial')
    tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(path),check_existing=True)
    tex.interpolation='Linear';tex.extension='EXTEND'
    color=nodes.new('ShaderNodeEmission');color.inputs['Strength'].default_value=2**.19
    link(tex.outputs[0],color.inputs[0]);link(color.outputs[0],out.inputs[0])
    if hasattr(m,'cycles'):m.cycles.emission_sampling='NONE'
    verts=loop(w,h,cr,10)
    o=geom(path.name,[(x,y,0) for x,y in verts],[tuple(range(len(verts)))],m,p,pos,smooth=False)
    aspect=tex.image.size[0]/tex.image.size[1];region=w/h
    uu=min(1.,region/aspect);vv=min(1.,aspect/region)
    uv=o.data.uv_layers.new()
    for j,(x,y) in enumerate(verts):uv.data[j].uv=(.5+uu*x/w,.5+vv*y/h)
    return o
