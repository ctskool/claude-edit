"""A measured match cut. Pixel landmarks on the two surfaces occupy a single 3D position."""
from pathlib import Path
import optics as op
from optics import group,key,box,text,ringrect,plate,lens,ramp,track,soft,spring,into,out,linear,sin,pi,ZERO
from shots import shot,frames,keycap,point

def screen(info,disc,after,hit):
    source=Path(info['path'])
    image=op.bpy.data.images.load(str(source),check_existing=True)
    w,h=image.size[:]
    x,y,d=info['match']
    if not (w and h and 0<=x<w and 0<=y<h and 1<=d<=w):
        raise ValueError('The matching feature needs x, y and width in the original pixel grid')
    factor=disc/d
    w0=w*factor;h0=h*factor
    # The anchor is the origin on both screens. Preserve aspect, pixels, and the entire capture.
    offset=((w*.5-x)*factor,(y-h*.5)*factor,0)
    card=group('Result' if after else 'Source',None,offset)
    box('Precision back',card,(0,0,-.263),w0+.306,h0+.306,.361,.297,'polished',.116)
    box('Blue fillet',card,(0,0,-.155),w0+.321,h0+.321,.159,.272,'blue',.059)
    box('Display trim',card,(0,0,-.092),w0+.287,h0+.287,.161,.248,'graphite',.066)
    ringrect('Reflection',card,(0,0,-.051),w0+.264,h0+.264,.236,.014,'pearl')
    op.film(card,source,(0,0,0),w0,h0,.138)
    def pose(px,py,span,tilt=0,yaw=0,roll=0,ap=2.4,z=0,mm=52):
        return ((px-x)*factor,(y-py)*factor,z,span*factor,tilt,yaw,roll,ap,0,mm)
    def overview(span,tilt=0,yaw=0,roll=0,ap=2.4,z=0,mm=52):
        return pose(.5*w,.5*h,span*w,tilt,yaw,roll,ap,z,mm)
    def visibility():
        for ob in [card]+list(card.children_recursive):
            for f,value in [(hit-1,after),(hit,not after)]:
                ob.hide_render=value;ob.keyframe_insert(data_path='hide_render',frame=f)
                ob.hide_viewport=value;ob.keyframe_insert(data_path='hide_viewport',frame=f)
    return card,pose,overview,visibility

def nameplate(card,info):
    panel=group('Feature',card)
    body=group('Title drawer',panel)
    box('Edge',body,(0,0,-.224),7.84,2.344,.44,.526,'silver',.143)
    box('Blue band',body,(0,0,-.059),7.838,2.306,.267,.515,'blue',.086)
    box('Porcelain',body,(0,0,.09),7.844,2.277,.31,.504,'porcelain',.127)
    name=group('Title',body,(.797,.017,.291))
    text('Name',name,ZERO,info['title'],.927,'ink',4.935,700,.029,.005,.982)
    cap=keycap(panel,info['index'],True)
    return panel,cap,body,name

def command(card,info):
    strip=group('Commands',card)
    box('Metal',strip,(0,0,-.224),8.67,1.691,.502,.382,'silver',.16)
    box('Light',strip,(0,0,-.102),8.743,1.733,.225,.398,'ring',.075)
    box('Enamel',strip,(0,0,.012),8.666,1.681,.333,.375,'deep',.148)
    ringrect('Keyline',strip,(0,0,.15),8.538,1.56,.324,.015,'ice')
    text('Base command',strip,(-1.895,.003,.21),info['command'],.564,'white',4.374,'mono',.021,.003,.957)
    knob=group('Action',strip,(2.363,0,.238))
    box('Key trim',knob,(0,0,-.036),3.527,1.27,.183,.306,'ultramarine',.068)
    box('Command key',knob,(0,0,.044),3.517,1.25,.237,.296,'blue',.094)
    terms=[]
    for j,verb in enumerate(info['verbs']):
        g=group('Verb '+str(j),knob,(0,0,.193))
        text('Action',g,ZERO,verb,.514,'white',3.084,'mono',.012,.002,.982)
        terms.append(g)
    return strip,knob,terms

@shot('compare')
def compare(cfg,s):
    m=cfg['compare']
    before=m['before'];after=m['after']
    hit=s['match']
    disc=before['match'][2]*10.8/op.bpy.data.images.load(before['path'],check_existing=True).size[0]
    day,A,W,visible_day=screen(before,disc,False,hit)
    night,B,V,visible_night=screen(after,disc,True,hit)
    panel,cap,drawer,name=nameplate(day,m)
    bar,button,terms=command(day,m)
    cursor=point(bar,.745)
    touch=op.halo('Switch',bar,(0,0,.48),.346,.027,'ice')
    visible_day();visible_night()
    # The lens crosses the cut on a single track, with continuous optical size, position and velocity.
    # Only the two actual screens swap, coincident to the subpixel at the specified feature.
    for f in frames(s):
        t=(f-s['in'])*113/(hit-s['in']) if f<hit else 113+(f-hit)*71/(s['out']-hit)
        widen=ramp(t,2,22,soft)
        release=ramp(t,32,44,soft)
        key(panel,f,(0,.163+7.27*release,2.738+1.187*release),(-33*release,0,0))
        key(cap,f,(-2.963*widen,0,.293+(1-widen)*.69),(-8*(1-widen),-21*(1-widen),-9*(1-widen)),1.19-.41*widen)
        key(drawer,f,(0,0,-.765*(1-widen)),None,(.31+.69*widen,.83+.17*widen,1))
        reveal=ramp(t,12.1,19.61,soft)
        key(name,f,(.972,-.128*(1-reveal),.29),None,.0001+reveal)
        arrive=ramp(t,31,43,soft);send=ramp(t,79,91,soft)
        key(bar,f,(-.109-.262*arrive,-7.983+6.025*arrive-5.991*send,1.647+.472*arrive+send*.942),
            (31*(1-arrive)+26*send,-4+2*arrive,2.057-6*send),.0001 if t<30 else .976)
        wheel=ramp(t,54.5,60.5,soft)
        press=sin(pi*ramp(t,73,80,soft))
        key(button,f,(2.363,0,.238-.104*press),(-3*press,0,0))
        now=ramp(t,60,74,out)*(1-ramp(t,78,87,into))
        key(cursor,f,(3.69+5.86*(1-now),-.4-5.28*(1-now),.922-.143*press-.229*now),
            (-11,5,-7+8*press),.0001 if t<55 or t>88 else 1-.19*press)
        glow=ramp(t,74,82,out)
        key(touch,f,(3.69,-.4,.491),None,.0001+glow*1.292 if 74<t<82 else .0001)
        for j,word in enumerate(terms):
            u=wheel-j
            h=ramp(abs(u),.05,.49,soft)
            key(word,f,(0,.47*u,.193-.077*h),(-86*u,0,0),(.999*(1-h)+.001,.999*(1-h)+.001,1))
        path=track(t,[
            (0,W(.58,17,-19,-7,.46,3.44,55)),
            (12,W(.765,12,-14,-5,1.122,3.102,54),soft),
            (21,W(.968,7,9,3.1,.872,3.079,54),out),
            (32,W(.948,4,3,1.61,.93,3.03,54)),
            (45,W(1.197,16,-17,-6,1.763,1.573,52),soft),
            (59,W(1.132,12,-9,-2,1.821,1.81,52)),
            (74,W(1.136,4,9,2.71,1.903,1.88,55)),
            (79,W(1.112,3,11,2.36,2.109,1.798,55)),
            (89,A(*before['detail'],6,-5,-2.684,2.41,0,54),soft),
            (98,A(*before['detail'],3,-3,-1.13,2.414,0,54)),
            (110,(-.153*disc,-.017*disc,0,disc*2.182,0,0,0,4.45,0,54),soft),
            (117,(-.107*disc,-.016*disc,0,disc*2.137,0,0,0,4.45,0,54),linear),
            (135,B(*after['detail'],-7,8,3.2,2.018,0,53),soft),
            (143,B(*after['detail'],-4,3,1.052,2.536,0,53)),
            (162,V(1.224,14,-14,-3,2.692,0,52),soft),
            (185,V(1.118,2,-2,-.73,2.878,0,53))])
        lens(f,*path)
