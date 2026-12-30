"""Reusable half-panel choreography. Titles, clips and physical controls."""
from pathlib import Path
import optics as op
from optics import (box,slab,plate,tube,halo,ringrect,stroke,group,text,logo,key,lens,material,film,
    edge,clamp,mix,vlerp,ease,soft,out,into,spring,linear,ex,ramp,track,pi,tau,rad,cos,sin,ZERO)
from shots import shot,frames,glints,keycap,point,badge,playback_mark,wave_section,glyph,tool_piece,folder_geometry,cassette

def clock(s,n):
    for f in frames(s):yield (f,(f-s['in'])*n/(s['out']-s['in']))


def animate(o,f,p=ZERO,r=ZERO,s=1):
    key(o,f,p,r,max(.0001,s))

def add_title(parent,s):
    a=group('Step '+str(s['index']),parent)
    button=keycap(a,s['index'],True)
    paper=group('Slide',a)
    box('Chrome',paper,(0,0,-.228),8.25,2.347,.45,.512,'silver',.133)
    box('Backlight',paper,(0,0,-.052),8.27,2.304,.227,.522,'blue',.094)
    box('Panel',paper,(0,0,.104),8.19,2.265,.315,.471,'porcelain',.134)
    name=group('Engraving',paper,(.894,0,.302))
    text('Name',name,ZERO,s['title'],.935,'ink',5.058,700,.031,.004,.984)
    def move(f,t,leave=32,side=1):
        q=ramp(t,0,14,spring)
        title=ramp(t,5,14,out)
        arrive=ramp(t,-10,4,out)
        down=ramp(t,leave,leave+13,soft)
        animate(a,f,((1-arrive)*7*side,9*down,1.26+1.36*(1-q)+.566*down),(-38*down,-23*side*(1-q),-8*side*(1-q)+6*down),.96)
        animate(button,f,(-3.071*q,0,.305+.72*(1-q)),(0,11*(1-arrive),0),1.35-.509*q)
        key(paper,f,(0,0,-.172-.6*(1-q)),None,(.285+.715*q,.82+.18*q,1))
        animate(name,f,(1.044,.05-.257*(1-title),.28),ZERO,title)
    return move

def device(p,name,size,ink='deep',edge='ring',d=.27,cr=.32):
    w,h=size
    g=group(name,p)
    box('Casing',g,(0,0,-d),w+.132,h+.132,d*1.4,cr+.037,'polished',min(.106,d*.36))
    box('Tint',g,(0,0,-.51*d),w+.145,h+.145,d*.559,cr+.05,edge,min(.059,d*.2))
    box('Enamel',g,(0,0,-.05*d),w,h,d*.87,cr,ink,min(.102,d*.31))
    ringrect('Rim',g,(0,0,.176*d),w+.029,h+.029,cr+.009,.016,edge)
    return g

def photo(parent,path,w,h,ink='ink',tab=0):
    p=device(parent,'Clip',(w+.078,h+.078+tab),ink,'frost',.16,.149)
    film(p,path,(0,tab/2,.103),w,h,.119)
    return p

def small_folder(parent,name,theme,lead=False):
    g=group('Pocket · '+name,parent)
    outline=[(-1.81,-1.02),(-1.81,1.12),(-1.749,1.249),(-1.614,1.315),(-.61,1.315),(-.522,1.29),(-.2,1.002),
             (1.59,1.002),(1.742,.963),(1.81,.84),(1.81,-1.02),(1.754,-1.119),(1.645,-1.149),(-1.63,-1.149),(-1.75,-1.103)]
    slab('Back',outline,.149,theme,g,(0,0,-.341),b=.044,sg=4)
    edge('Edge',outline,'frost',g,(0,0,-.294),thickness=.014)
    box('Axle',g,(0,-1.084,0),3.518,.171,.792,.082,'graphite',.042)
    front=group('Front cover',g,(0,-1.09,.287))
    box('Joint',front,(0,.901,.04),3.751,1.974,.146,.264,'silver',.053)
    box('Blue edge',front,(0,.91,.117),3.714,1.946,.129,.253,theme,.057)
    box('Ceramic',front,(0,.916,.184),3.654,1.842,.145,.226,'blue' if lead else 'porcelain',.069)
    ringrect('Face fillet',front,(0,.918,.177),3.648,1.851,.245,.012,'ice' if lead else theme)
    box('Colored tab',front,(-1.238,1.573,.269),.598,.094,.068,.047,'ice' if lead else theme,.027)
    text('Folder',front,(0,.877,.284),name,.545 if not lead else .57,'white' if lead else 'ink',3.087,700,.017,.003,.987)
    return g,front

def connector(parent,x):
    # The cable grows from the master slot, then its highlight reaches each child.
    gp=group('Wiring',parent)
    pts=[(0,1.71,0),(0,.84,0)]
    sign=-1 if x<0 else 1;r=.43
    if x:
        for j in range(13):
            q=pi/2*j/12
            pts.append((sign*(1-cos(q))*r,.837-r*sin(q),0))
        for j in range(13):
            q=pi/2*j/12
            pts.append((x-sign*r+sign*r*sin(q),.408-(1-cos(q))*r,0))
    pts.append((x,-1.68,0))
    shell=stroke('Conduit',gp,pts,'tint',.122)
    light=stroke('Illumination',gp,pts,'neon',.042,(0,0,.113))
    def draw(f,t,u):
        key(gp,f,(0,.11*u,-.33-1.54*u),None,(1+.792*u,1+1.095*u,1))
        for i,ob in enumerate([shell,light]):
            c=ob.data;c.bevel_factor_end=ramp(t,0+i*3,18+i*3)*(1-ramp(u,.254,.793,soft))
            c.keyframe_insert(data_path='bevel_factor_end',frame=f)
    return draw


@shot('tree')
def tree(cfg,s):
    hub=group('Project')
    master,door=small_folder(hub,cfg['project'],'ultramarine',True)
    logo0=badge(None,cfg)
    menu=device(hub,'New folder',(6.164,1.288),'porcelain','ice',.297,.265)
    text('New folder',menu,(.589,0,.154),'New folder',.597,'ink',4.078,700,.025,.004)
    plate('Add',menu,(-2.21,0,.191),.414,.135,'blue',.061)
    for i in (0,1):box('Plus',menu,(-2.21,0,.275+i*.014),.496,.111,.086,.051,'white',.029,(0,0,90*i))
    cursor=point(menu,.894)
    ring=halo('Click',menu,(2.264,-.294,.291),.5,.033,'ice')
    rolls=[]
    for j,(rr,ink,wire,tilt,yaw,roll,reach) in enumerate([
        (2.72,'orange',.139,50,13,28,1.117),(3.061,'neon',.029,-59,18,-26,1.66),
        (2.95,'ice',.064,24,-18,36,1.47),(3.66,'tint',.093,-42,44,-36,1.81),
        (3.911,'white',.027,-63,-9,18,.811),(3.96,'iris',.154,34,-51,7,1.039),
        (4.45,'ring',.025,39,-46,8,1.541)]):
        g=group('Orbit '+str(j),hub)
        pts=[(rr*cos(j*.786+k*reach*pi/112),rr*sin(j*.786+k*reach*pi/112),0) for k in range(113)]
        stroke('Track',g,pts,ink,wire)
        plate('Tip',g,pts[-1],wire*1.17,wire*2.2,ink,wire*.83,N=28)
        rolls.append((g,tilt,yaw,roll))
    packet=[]
    for j,name in enumerate(('raw','reference','extra')):
        p=photo(master,cfg['media'][name],2.798,1.89)
        packet.append(p)
    parts=[]
    for j,(name,col,src) in enumerate(zip(cfg['folders'],('blue','orange','lavender'),('raw','reference','extra'))):
        x=(j-1)*4.419
        child,lip=small_folder(hub,name,col)
        cover=photo(child,cfg['media'][src],3.102,2.211)
        port=group('Port',child,(0,-1.439,.12))
        tube('Jack',port,ZERO,.207,.146,.13,'silver',.021,N=48)
        plate('Light',port,(0,0,.031),.126,.112,'neon',.024,N=42)
        parts.append((x,child,lip,cover,connector(hub,x),port))
    for f,t in clock(s,447):
        # A familiar circular mark is collected into the pocket before the action starts.
        down=ramp(t,0,22,soft)
        early=ramp(t,0,16,out)
        open0=ramp(t,11,26,soft)
        animate(logo0,f,(-2.21*down*down,.054+.319*sin(down*pi)-.336*down,.511+.94*down),
                    (0,-8+14*down,51*down),1.435*(1-down)+.218*down*(1-ramp(t,18,22)))
        for i,(g,tilt,yaw,roll) in enumerate(rolls):
            r0=ramp(t,2+i*.42,13+i*.63,soft)
            animate(g,f,(0,.061+.74*sin(r0*pi),.07-.691*r0),(tilt+18*r0,yaw,roll-(246.43+118*early)*(-1 if i%2 else 1)),1-r0)
        enter=ramp(t,7,21,soft)
        push=ramp(t,35,45,out)
        click=ramp(t,42,50)
        contact=sin(click*pi)
        away=ramp(t,47,57,soft)
        animate(menu,f,(0,(-1.747+1.584*enter)+7*away,1.031+.379*(1-enter)-contact*.103),(13*(1-enter)-31*away,4-5*enter,-4+4*enter),enter*(1-.045*contact)*(1-ramp(t,54,59)))
        animate(cursor,f,(2.264+(1-push)*3.118+.715*away,-.294-(1-push)*3.33-away*1.61,.571-.154*contact),(0,0,-4-11*contact),ramp(t,31,40)*(1-.15*contact))
        flash=ramp(t,44,52,out)
        animate(ring,f,(2.264,-.294,.296),ZERO,1.425*flash if t<=51 else .0001)
        load=ramp(t,46,67,spring)
        high=ramp(t,113,146,soft)
        reveal=ramp(t,65,83)
        settle=ramp(t,103,119)
        low=ramp(t,2,19,spring)
        start=1-ramp(t,12,24)
        floatup=max(ramp(t,c-31,c-8,soft)*(1-ramp(t,c+19,c+41,soft)) for c in (241,317,389))
        animate(master,f,(0,-1.66*start-(1-high)*(.646*reveal-.32*settle)+2.73*high+2.85*floatup,-1.521+.701*start+1.786*load-.411*high),
            (-11*load*(1-high),-12*(1-load)+14*load*(1-high),-21*(1-low)+6*start+1.207*load),(1.962*load-.872*high))
        key(door,f,(0,-1.09,.287),(8+29*reveal-32*settle+17*start,0,0))
        for j,p in enumerate(packet):
            q=ramp(t,67+j*5.39,86+j*4.4,out)
            z=ramp(t,91+j*4.5,106+j*4.5,soft)
            offset=j-1
            pulse=sin(pi*q)
            animate(p,f,((1-z)*(offset*1.279+(1-q)*offset*1.1),(.049+1.52*(1-z)+.247*pulse+.09*j*(1-z)),
                            -.121+j*.114-.013*offset),(2*(1-z),5*offset*(1-z),-12*offset*(1-z)),(.796+.122*z)*q*(1-ramp(t,121,131)))
        chapters=[241,317,389]
        zooms=[ramp(t,c-31,c-8,soft)*(1-ramp(t,c+19,c+41,soft)) for c in chapters]
        for j,(x,child,lip,cover,draw,port) in enumerate(parts):
            r=ramp(t,138+j*8,155+j*8,spring)
            draw(f,t-126-j*8,floatup)
            cue=chapters[j]
            hero=zooms[j]
            spread=sum(((j>k)-(j<k))*u for k,u in enumerate(zooms) if j!=k)
            slot=ramp(t,cue-12,cue+6,spring)*(1-ramp(t,cue+19,cue+33,soft))
            seen=ramp(t,cue+20,cue+31)
            key(lip,f,(0,-1.09,.287),(8+14*hero+5*slot,0,0))
            animate(child,f,(x+3.35*spread,-1.931-1.031*(1-r)-.12*hero,.179+1.448*hero-2.4*abs(spread)),(-17*(1-r)-6*hero,8*(1-r)*(1-j),-6*(1-r)*(1-j)),r*(1+.096*hero))
            animate(cover,f,(0,.087+1.81*slot,.007),(-2+4*slot,0,4.5*(1-slot)),(.631+.32*slot)*(1-ramp(t,cue+34,cue+41)))
            animate(port,f,(0,-1.464,.033),ZERO,seen)
        # Continuous camera passes between three folders. Each proof moves toward the lens.
        path=[(0,(0,.007,.407,10.982,5.1,5.48,3.061,1.62)),(11,(0,.232,.311,8.14,17,-17,-4.71,.83)),
              (23,(0,-.118,1.131,8.833,12,-13,-3.713,.96)),(38,(0,-.171,1.203,8.232,2,7,2.145,1.822)),
              (45,(.146,-.163,1.212,7.946,0,8,2.486,2.114)),
              (56,(0,.06,.276,7.645,21,-31,-7.85,1.622)),(70,(0,.031,.834,10.123,6,-16,-3.623,2.067)),
              (85,(0,.619,.432,10.811,-12,6,2.719,2.493)),(99,(0,.856,.34,10.859,-9,17,3.849,2.142)),
              (110,(0,.023,.55,8.948,-15,9,-1.13,1.729)),(124,(0,-.071,.618,9.84,-27,-24,-6,1.86)),
              (145,(-.499,.377,.416,15.438,8,-13,-2.667,2.69)),(169,(0,.16,.151,15.638,5,6,1.849,3.201)),
              (188,(0,.138,.209,15.468,2,11,2.709,3.013)),(208,(-.141,.177,.225,15.381,-6,3,.48,2.816))]
        for j,cue in enumerate([241,317,389]):
            x=(j-1)*4.419
            d=(1 if j!=1 else -1)
            path.extend([(cue-11,(x-.24,-1.519,1.833,7.13,16,-23*d,-5.152*d,1.138),soft),
                         (cue+2,(x,-1.229,1.882,7.146,10,-6*d,-1.137*d,1.851)),
                         (cue+14,(x,-1.271,1.82,7.029,7,8*d,1.959*d,2.012)),
                         (cue+22,(x+.079,-1.36,1.849,7.042,6,17*d,3.793*d,1.707)),
                         (cue+39,(x*.621,-.26,.515,12.323,21,-14*d,-1.879*d,1.73),soft)])
        path.extend([(439,(0,.103,.176,15.141,3,3,1.054,2.67)),(448,(0,.122,.217,15.02,0,0,.57,2.8))])
        lens(f,*track(t,path),0,52)


def rack_unit(cfg,p):
    from shots import timeline_cut
    unit,parts,void,head,fx,handle=timeline_cut(cfg)
    unit.parent=p
    def adjust(f,delta,fade,px,h=0,dist=0):
        for j,k in enumerate(parts):
            sign=2*j-1
            animate(k,f,(sign*(2.303+1.613*delta),0,.087*fade),ZERO,1)
        animate(void,f,(0,dist*.33,.063+dist),(-21*fade,4*fade,6*fade),max(.0001,1-fade))
        animate(head,f,(px,0,h+.073),ZERO,1)
        animate(fx,f,ZERO,ZERO,0)
    return unit,adjust

@shot('rough')
def rough(cfg,s):
    g=group('Rough cut')
    title=add_title(g,s)
    token=badge(g,cfg)
    base,set_pos=rack_unit(cfg,g)
    needle=point(g,.971)
    for f,t in clock(s,107):
        title(f,t,32,-1)
        deck=ramp(t,24,48,soft)
        rise=ramp(t,23,39,soft)
        badgeFall=ramp(t,40,57,spring)
        squeeze=ramp(t,70,88,soft)
        cut=ramp(t,66,78,soft)
        progress=ramp(t,91,113)
        animate(token,f,(.007,(1-rise)*-6.37+2.175+.541*(1-badgeFall),.197),(-26*(1-rise),19*(1-badgeFall),-20*(1-badgeFall)),rise*1.012)
        animate(base,f,(0,(1-deck)*-7.82-.815,0),(-28*(1-deck),0,0),.795)
        set_pos(f,1-squeeze,cut,track(t,[(27,-4.85),(48,-1.632),(62,-1.601),(77,-.281),(90,.017),(113,4.325)]),0,.27*cut)
        move=ramp(t,42,60,out)
        release=ramp(t,69,80,into)
        push=sin(ramp(t,61,70)*pi)
        animate(needle,f,(.863+5.71*(1-move)+5*release,-1.28-3.91*(1-move)-3*release,.836-.286*push),
                (0,0,-13+7*push),move*(1-.119*push)*(1-release))
        eye=track(t,[
            (0,(0,0,1.228,8.349,12,-18,-5,.88)),(13,(0,.104,1.421,10.949,4,9,2.411,1.53)),
            (27,(0,.052,1.476,10.483,1,-4,-.913,1.911)),
            (36,(0,.722,.62,8.964,-17,23,5.13,.981)),(48,(0,.358,.332,12.65,-8,11,1.35,2.228)),
            (56,(.032,.181,.389,12.432,3,-7,-1.17,2.693)),
            (64,(.158,-.647,.564,6.749,21,-28,-7.112,1.88),soft),
            (72,(.013,-.67,.5,6.655,12,-11,-2.79,1.223)),(81,(.02,-.732,.501,7.66,-1,9,1.32,1.446)),
            (92,(.16,-.042,.395,12.428,-8,15,3.68,2.33),soft),(108,(.1,.012,.416,12.028,-1,-4,-1.087,2.97))])
        lens(f,*eye,0,53)

@shot('repeat')
def repeat(cfg,s):
    g=group('Repeat')
    track0=device(g,'Track',(14.822,2.64),'deep','ring',.34,.432)
    labels=[]
    for j in (0,1):
        p=device(g,'Spoken phrase '+str(j+1),(5.711,1.921),'blue' if j==0 else 'orange','ring' if j==0 else 'tangerine',.196,.281)
        text('Phrase',p,(0,.031,.115),s['term'],.73,'white',4.81,600,.017,.003)
        labels.append(p)
    strike=group('Cross out',labels[1])
    box('Strike',strike,(0,0,.239),5.05,.136,.089,.065,'ink',.041)
    for f,t in clock(s,36):
        lift=ramp(t,14,30,into)
        fade=ramp(t,21,35,soft)
        animate(labels[0],f,(-3.031*(1-fade),0,.46))
        animate(labels[1],f,(3.031,.32+8.89*lift-.32*ramp(t,-5,6),.46+6.422*lift),(9*lift,-18*lift,26*lift),1-fade)
        q=ramp(t,6,14,soft)
        key(strike,f,(-2.523*(1-q),0,.059),None,(.0001+q,1,1))
        eye=track(t,[(0,(-.459,0,.478,15.39,14,-15,-4.517,1.264)),(9,(.058,.02,.442,14.436,3,-5,-1.261,2.41)),
                    (16,(.481,.108,.606,14.261,0,7,1.596,2.512)),(24,(.575,.122,.558,13.578,-13,12,3.817,1.52)),
                    (36,(0,0,.507,7.902,0,0,0,2.106),soft)])
        lens(f,*eye,0,52)


def mic(cfg,kind):
    data=cfg.get('signalPeaks',{}).get(kind,cfg['mic']['opening' if kind=='left' else 'reprise'])
    return [max(a,b) for a,b in zip(data[::2],data[1::2])]

def knob(p):
    seat=group('Scrub control',p)
    plate('Shoulder',seat,(0,0,-.284),2.218,.573,'polished',.164,N=160)
    plate('Blue band',seat,(0,0,-.113),2.204,.399,'blue',.114,N=160)
    plate('Dial',seat,(0,0,.019),2.144,.416,'deep',.159,N=160)
    halo('Blue edge',seat,(0,0,.166),2.097,.025,'ice')
    rotor=group('Knurled ring',seat)
    plate('Axle',rotor,(0,0,.341),1.594,.519,'silver',.109,N=160)
    plate('Insert',rotor,(0,0,.463),1.513,.363,'graphite',.09,N=160)
    plate('Face',rotor,(0,0,.639),1.421,.278,'porcelain',.128,N=160)
    halo('Rim',rotor,(0,0,.74),1.36,.019,'silver')
    for j in range(64):
        a=j*tau/64
        large=j%4==0
        r=1.84 if large else 1.894
        box('Tick',seat,(r*cos(a),r*sin(a),.239),.303 if large else .127,.047 if large else .031,.063,.015,'white' if large else 'ice',.011,(0,0,j*360/64),k=3)
        box('Rib',rotor,(1.587*cos(a),1.587*sin(a),.393),.049,.061,.331,.023,'polished',.013,(0,0,j*360/64),k=3)
    box('Needle',rotor,(0,1.061,.812),.093,.431,.111,.045,'orange',.043)
    tube('Anchor',rotor,(0,0,.791),.511,.446,.038,'silver',.013,N=96)
    plate('Thumb',rotor,(0,0,.801),.45,.075,'blue',.034,N=96)
    for j in (-1,1):
        box('Plus and minus',seat,(2.84*j,.076,.093),.73,.103,.142,.052,'white',.035)
    box('Plus',seat,(2.84,.076,.093),.103,.729,.143,.052,'white',.035)
    return seat,rotor

@shot('wheel')
def wheel(cfg,s):
    # Keep the lighting on the dial and the waveform independent of the previous pose.
    # The cached Cycles scene can occasionally retain a previous set of smooth normals.
    op.sc.render.use_persistent_data=False
    g=group('Fine cut')
    dial,rotor=knob(g)
    dial.location=(0,-1.576,.24)
    chassis=device(g,'Timeline',(11.513,3.29),'deep','ring',.516,.442)
    chassis.location=(0,2.33,-.219)
    words=[]
    for j,(word,tag) in enumerate(zip(s.get('phrases',['rough cut.','This']),('left','right'))):
        w=device(chassis,word,(3.359,2.491),'blue','iris',.176,.173)
        box('Audio',w,(0,.424,.091),3.303,1.528,.139,.141,'ultramarine',.061)
        wave_section(w,(0,.417,.199),3.147,1.237,mic(cfg,tag),'neon')
        text('Transcript',w,(.521 if j==0 else -.502,-.761,.112),word,.386,'white',2.35 if j==0 else 1.549,600,.014,.002,.98)
        words.append(w)
    mat=group('Space between words',chassis)
    box('Range',mat,(0,0,.361),2.556,2.591,.157,.179,'orange',.062)
    box('Silence',mat,(0,.065,.477),2.412,.04,.054,.018,'white',.013)
    tag=group('Label',chassis)
    text('Pause',tag,(0,-.758,.467),'Pause',.386,'white',2.163,600,.016,.002)
    for j in (-1,1):box('Pause strokes',tag,(.11*j,.722,.489),.131,.551,.06,.045,'white',.026)
    edgebar=group('In point',chassis)
    box('Guide',edgebar,(0,0,.621),.079,3.095,.08,.036,'white',.022)
    slab('Marker',[(-.182,.177),(.182,.177),(.178,-.126),(0,-.268),(-.178,-.126)],.106,'white',edgebar,(0,1.537,.613),b=.031)
    handles=point(chassis,.544)
    for f,t in clock(s,166):
        delta=track(t,[(0,.079),(17,.079),(49,.839,soft),(63,.876),(81,.628,soft),(96,.628),(112,.13,soft),(123,.13),(141,.979,soft),(150,.979),(165,.679,soft)])
        key(rotor,f,ZERO,(0,0,71.5-218*delta))
        for j,w in enumerate(words):animate(w,f,((2*j-1)*(1.835+1.274*delta),0,.281))
        key(mat,f,None,None,(delta,1,1))
        visible=ramp(delta,.375,.603)*min(.997,delta*1.248)
        key(tag,f,None,None,(visible+.0001,visible+.0001,1))
        key(edgebar,f,(1.278*delta,0,0))
        first=ramp(t,-5,8,out)
        leave=ramp(t,36,53,into)
        tap=sin(pi*ramp(t,13,20))
        animate(handles,f,(1.278*delta+1.091*(1-first)+leave*5,.935-.654*(1-first)-leave*6,.814-.103*tap),(0,0,-2-6*tap),
                (1-.116*tap)*first*(1-leave))
        path=track(t,[(0,(.134,2.676,.392,5.895,.021,0,0,4.339)),(13,(.347,2.328,.354,7.679,11,-18,-4.437,1.862)),
            (22,(.031,1.903,.331,9.113,16,-24,-4.897,1.521)),(38,(.487,-.968,.943,6.827,33,27,9.387,1.168),soft),
            (49,(.062,-1.376,.935,6.972,28,19,6.05,1.933)),(61,(0,.044,.47,12.886,4,-7,-2.114,2.641),soft),
            (77,(0,.026,.454,13.647,-4,-8,-1.611,3.038)),(95,(.042,.112,.371,13.71,-1,8,1.691,2.611)),
            (106,(.127,2.316,.289,8.382,14,-21,-6.117,1.685),soft),(119,(0,2.39,.283,8.682,6,-13,-2.104,1.937)),
            (132,(0,.811,.422,12.42,8,12,2.661,2.631)),(143,(0,.097,.351,13.706,9,10,1.721,2.556)),
            (157,(.027,.09,.302,13.336,-2,-6,-1.242,2.591)),(166,(0,.071,.318,13.31,-2,-5,-1.167,2.779))])
        lens(f,*path,0,56)


def storyboard_card(parent,source,name,col='blue'):
    p=group('Scene · '+name,parent)
    shell=device(p,'Border',(3.384,3.693),'porcelain',col,.29,.295)
    surf=group('Thumbnail',p,(0,.33,.124))
    film(surf,source,ZERO,3.198,2.843,.187)
    text('Scene name',p,(0,-1.414,.168),name,.423,'ink',2.742,700,.014,.002)
    return p,surf

def rail(g,name,wide=11.953):
    rail=device(g,name,(wide,1.717),'deep','ice',.297,.283)
    for j in range(51):
        tick=j%5==0
        box('Interval',rail,((j-25)*wide/53,.636-.035*tick,.142),.021,.086+.079*tick,.019,.009,'ice',.004,k=3)
    return rail

def cursor_head(parent,height,width=.064):
    head=group('Timing needle',parent)
    box('Light line',head,(0,0,0),width,height,.102,.029,'orange',.022)
    slab('Cap',[(-.239,.134),(.239,.134),(.229,-.117),(0,-.337),(-.223,-.117)],.13,'orange',head,(0,height*.5,.054),b=.041)
    return head

def words(name,p,body,h,at,width,col='white'):
    g=group(name,p,at)
    text(name,g,ZERO,body,h,col,width,700,.021,.003)
    return g

@shot('board')
def board(cfg,s):
    g=group('Parallel paths')
    title=add_title(g,s)
    cards=[];notes=[]
    rail0=rail(g,'Rough cut')
    rail0.location=(0,-3.627,0)
    label=words('Label',g,'Rough cut',.638,(0,-2.013,.189),5.84)
    board0=words('Title',g,s['title'],.74,(0,4.291,.114),8.594)
    beam=cursor_head(g,2.853,.066)
    beam2=cursor_head(g,1.965,.066)
    for j,k in enumerate(('tools','folders','cut')):
        panel,surf=storyboard_card(g,cfg['media'][k],cfg['beats'][j])
        cards.append(panel)
        channel=group('Word map '+k,rail0)
        box('Lane',channel,(0,-.169,.135),3.723,1.028,.113,.106,'blue',.036)
        wave_section(channel,(0,-.166,.221),3.536,.817,mic(cfg,k),'neon')
        notes.append(channel)
    for f,t in clock(s,313):
        title(f,t,42,1)
        laying=ramp(t,44,71,soft)
        parallel=ramp(t,93,121,soft)
        lift=ramp(t,168,192,soft)
        animate(board0,f,(0,3.273+1.025*parallel+3.861*lift,.18),ZERO,laying*(1-lift))
        animate(rail0,f,(0,-9.23+5.61*parallel-7.17*lift,0),(-26*(1-parallel),0,0),parallel)
        animate(label,f,(0,-5.198+3.204*parallel-7.17*lift,.139),ZERO,parallel*(1-lift))
        scan=ramp(t,118,172,linear)
        for needle,cy,depth in [(beam,1.542,1.04),(beam2,-3.663,.416)]:
            animate(needle,f,(-5.579+11.158*scan,cy,depth),ZERO,ramp(t,112,120,out)*(1-ramp(t,170,181)))
        for j,panel in enumerate(cards):
            arrive=ramp(t,40+8.18*j,65+7.22*j,spring)
            pop=ramp(t,112+j*16,124+j*16,spring)
            glow=sin(pi*clamp(ramp(t,117+17.231*j,137+17.231*j)))
            focus=[206,241,277][j]
            in_view=ramp(t,focus-21,focus-7,soft)*(1-ramp(t,focus+8,focus+23,soft))
            spread=ramp(t,176,196,soft)*(1-ramp(t,291,310,soft))
            # Line the lower recording up to the planned picture before scanning it.
            x=(j-1)*(3.861+1.964*spread)
            y=1.168-.354*(1-parallel)-1.187*lift
            animate(panel,f,(x,-6.227*(1-arrive)+y,(1-arrive)*.794+.107+1.391*in_view+.217*glow),
                 (-42*(1-arrive)-3*in_view,18*(1-arrive)*(j-1)-5*in_view,11*(1-arrive)*(1-j)),arrive*(1+.04*glow+.114*in_view))
            animate(notes[j],f,((j-1)*3.858,.013,.018),ZERO,pop)
        poses=[(0,(0,.08,1.608,8.51,-14,22,8.129,1.05)),(16,(0,.1,1.25,10.784,3,-9,-2.583,1.412)),
           (37,(0,.1,1.21,10.197,5,6,1.779,2.357)),(50,(-1.838,.15,.597,10.671,-27,-18,-4.221,1.14)),
           (69,(-.825,.636,.258,12.681,-13,-17,-3.451,1.488)),(87,(0,.66,.329,14.107,2,5,1.449,2.631)),
           (100,(.047,.329,.408,14.49,6,12,3.78,2.077)),(115,(-.041,.137,.23,15.745,-7,4,.72,3.528)),
           (129,(-.078,.119,.451,15.13,-3,-6,-1.04,2.832)),(154,(0,.105,.275,14.953,5,7,1.54,3.116)),
           (171,(0,.134,.254,14.93,5,9,1.791,2.962)),(183,(-2.216,.059,.83,11.452,15,-16,-6.802,1.245),soft)]
        for j,c in enumerate([206,241,277]):
            x=(j-1)*5.825;d=-1 if j==1 else 1
            poses.extend([(c-9,(x-.091,.031,1.531,6.455,6,-9*d,-3.048*d,1.695),soft),
                 (c+3,(x,.084,1.661,5.946,1,-4*d,-.49*d,2.126)),(c+10,(x+.094,.06,1.637,6.087,5,6*d,1.786*d,1.886))])
            if j<2:poses.append((c+18,(x+2.931,-.094,.551,9.545,-14,23,-5.312,.99),soft))
        poses.extend([(305,(0,.016,.394,14.366,13,9,3.916,1.632),soft),(314,(0,0,.21,14.32,4,2,1.116,2.641))])
        lens(f,*track(t,poses),0,55)


def reveal(surf,source):
    """Slide the comparison edge through the UVs of two versions of the same render."""
    ob=next(x for x in surf.children if x.type=='MESH')
    mat=ob.data.materials[0]
    nodes=mat.node_tree.nodes;link=mat.node_tree.links.new
    prev=next(n for n in nodes if n.type=='TEX_IMAGE')
    new=nodes.new('ShaderNodeTexImage');new.image=op.bpy.data.images.load(str(source),check_existing=True)
    assert new.image.size[:]==prev.image.size[:], 'Use the same dimensions for matched comparison frames'
    new.interpolation='Linear';new.extension='EXTEND'
    emission=next(n for n in nodes if n.type=='EMISSION')
    blend=nodes.new('ShaderNodeMixRGB');blend.blend_type='MIX'
    uv=nodes.new('ShaderNodeTexCoord');xyz=nodes.new('ShaderNodeSeparateXYZ')
    comp=nodes.new('ShaderNodeMath');comp.operation='LESS_THAN'
    link(uv.outputs['UV'],xyz.inputs['Vector']);link(xyz.outputs[0],comp.inputs[0])
    link(comp.outputs[0],blend.inputs[0]);link(prev.outputs[0],blend.inputs[1]);link(new.outputs[0],blend.inputs[2])
    link(blend.outputs[0],emission.inputs['Color'])
    def tick(f,x):
        c=comp.inputs[1];c.default_value=x;c.keyframe_insert(data_path='default_value',frame=f)
    return tick

def note_box(g,phrase):
    bar=device(g,'Revision note',(10.28,1.795),'deep','ring',.35,.451)
    text('Note',bar,(-.65,.012,.168),phrase,.547,'white',8.117,600,.016,.003)
    knob=group('Commit',bar,(4.209,0,.331))
    plate('Rim',knob,ZERO,.664,.172,'polished',.064)
    plate('Button',knob,(0,0,.094),.631,.159,'blue',.065)
    stroke('Arrow',knob,[(-.283,.054),(0,.332),(.28,.048)],'white',.057,(0,0,.227))
    box('Arrow',knob,(0,-.052,.228),.099,.623,.099,.044,'white',.024)
    return bar,knob

def padlock(p,locked):
    gp=group('Hold' if locked else 'Update',p)
    if locked:
        box('Body',gp,(0,-.092,.131),.754,.619,.203,.141,'porcelain',.064)
        edge('Bail',[(-.236,.039,0),(-.236,.251,0)]+[(.236*cos(pi-j*pi/22),.267+.236*sin(pi-j*pi/22),0) for j in range(23)]+[(.236,.019,0)],'silver',gp,(0,0,.131),thickness=.077,closed=False)
        plate('Keyhole',gp,(0,-.091,.245),.084,.061,'ink',.024,N=36)
    else:
        plate('LED',gp,(0,0,.101),.456,.206,'aqua',.048)
        stroke('Check',gp,[(-.226,.038),(-.058,-.142),(.222,.16)],'ink',.067,(0,0,.243))
    return gp

@shot('revise')
def revise(cfg,s):
    g=group('Beat editor')
    title=add_title(g,s)
    cards=[];holds=[];channels=[];surfaces=[];covers=[]
    lid=device(g,'Preview',(7.781,6.073),'deep','ring',.566,.49)
    track0=rail(g,'Individual clips',12.33)
    tick=cursor_head(track0,1.823)
    front=words('Beats',g,'Video beats',.831,(0,3.296,.123),7.48)
    note,button=note_box(g,cfg['note'])
    pin=point(g,.82)
    select=group('Selection',g)
    ringrect('Outline',select,ZERO,3.758,4.074,.36,.054,'ice')
    ringrect('Glow',select,(0,0,.051),3.795,4.123,.401,.018,'neon')
    bar=group('Render position',g)
    box('Column',bar,ZERO,.059,2.869,.108,.032,'neon',.022)
    for j in (-1,1):
        plate('Point',bar,(0,j*1.432,.047),.088,.1,'white',.034,N=44)
    for j,k in enumerate(('tools','folders','cut')):
        p,surf=storyboard_card(g,cfg['media'][k],cfg['beats'][j])
        cards.append(p);surfaces.append(surf)
        panel=group('Preview '+k,lid)
        film(panel,cfg['media'][k],ZERO,6.268,5.571,.148)
        covers.append(panel)
        channel=group(k,track0)
        core=box('Beat',channel,(0,-.09,.203),3.768,1.087,.168,.157,'blue',.052)
        wave_section(channel,(0,-.085,.314),3.531,.881,mic(cfg,k),'neon')
        channels.append(channel)
        keep=group('Status',g)
        lock=padlock(keep,j!=1)
        lock.location=(-1.157 if j==1 else -1.021,-.004,.083)
        lock.scale=(.877,)*3
        text('State',keep,(.493,-.032,.193),'Kept' if j!=1 else 'Updated',.509,'white' if j!=1 else 'neon',2.269,700,.014,.002)
        holds.append(keep)
    changed=reveal(surfaces[1],cfg['media']['variant'])
    for f,t in clock(s,519):
        title(f,t,29,-1)
        assemble=ramp(t,26,54,spring)
        break_out=ramp(t,112,150,soft)
        appear=ramp(t,128,160,soft)
        select_one=ramp(t,248,274,soft)
        invite=ramp(t,247,271,spring)
        submitted=ramp(t,336,353,soft)
        finish=ramp(t,416,463,soft)
        state=ramp(t,441,469,spring)
        small=1-ramp(t,133,150,soft)
        # A moving preview and three separate audio ranges share the same transport.
        animate(lid,f,(0,1.215-7.221*(1-assemble)+9.2*break_out,-.344),(-35*(1-assemble)-31*break_out,12*(1-assemble),5*(1-assemble)),assemble*small)
        for j,o in enumerate(covers):
            live=j==(0 if t<78 else 1 if t<99 else 2)
            animate(o,f,(0,0,.284),ZERO,1 if live else 0)
        deck=ramp(t,32,62,spring)
        rear=ramp(t,235,272,soft)
        animate(track0,f,(0,-3.161-8*(1-deck)-7*rear-.201*break_out,-.128),(-42*(1-deck),0,0),deck*(1-rear))
        needle=track(t,[(49,-5.922),(120,5.856,linear),(135,6,linear)])
        animate(tick,f,(needle,-.039,.446),ZERO,1-ramp(t,121,131))
        animate(front,f,(0,3.622-.227*finish,.215),ZERO,appear*(1-ramp(t,231,257))+finish)
        selected=track(t,[(161,-1),(196,-1),(208,0,soft),(221,0),(233,1,soft),(249,1),(266,0,soft)])
        visible=ramp(t,170,188)*(1-ramp(t,393,415))
        hot=ramp(t,240,268,soft)*(1-ramp(t,319,353))
        # The middle tile comes forward for the note. Its two neighbors keep their original surfaces.
        X=4.066+.344*select_one-.344*finish
        Y=.191-.555*hot+.161*finish
        h=track(t,[(137,.16),(171,.281),(198,.36),(249,.366),(269,1.067),(302,1.142),(341,.883),(365,1.537),(392,1.603),(426,1.523),(456,.317)])
        ys=[]
        for j,p in enumerate(cards):
            side=j-1
            enter=ramp(t,116+j*7,147+j*6,spring)
            highlight=1-soft(clamp(abs(side-selected)))
            pulse=highlight*visible
            widen=ramp(t,152+j*4,174+j*4,soft)
            ch_x=side*(3.83+.238*widen)
            animate(channels[j],f,(ch_x,-.088-.33*sin(widen*pi),.08+.43*pulse),(7*sin(pi*widen),0,0),1-.102*sin(widen*pi))
            y=Y+.106*pulse
            z=.166+(h-.166)*(highlight if t<280 else float(j==1))
            turn=(.874+.126*enter)*enter*(1+.059*pulse)
            animate(p,f,(side*X,y-5.84*(1-enter),z),(-26*(1-enter)+sin(pi*widen)*5,
                         -13*side*(1-enter)+5*side*hot,6*side*(1-enter)),turn)
            ys.append((y,z,turn))
            come=state if j!=1 else ramp(t,462,481,spring)
            animate(holds[j],f,(side*X,-2.467-.666*(1-come),.36),ZERO,come)
        guide=ys[1] if t>257 else (.316,h,1.05)
        animate(select,f,(selected*X,guide[0],guide[1]+.018),ZERO,visible*guide[2])
        animate(note,f,(0,3.12+5*(1-invite)+6.44*submitted,1.237),(-21*(1-invite)-38*submitted,0,0),invite*(1-submitted))
        press=sin(pi*ramp(t,329,339))
        animate(button,f,(4.209,0,.312-.113*press),ZERO,1-.08*press)
        approach=ramp(t,291,322,soft)
        ping=ramp(t,273,297,out)*(1-ramp(t,336,349,into))
        pt=track(t,[(263,(5.344,-5.864,2.82)),(289,(1.591,-1.796,1.5),out),(300,(1.6,-1.798,1.65)),
                     (323,(4.327,3.004,1.972),soft),(333,(4.26,3.053,1.809)),(350,(8.31,4.11,2.126),into)])
        animate(pin,f,pt,(-8,6,-4-6*press),ping*(1-.166*press))
        wipe=ramp(t,346,381,soft)
        changed(f,wipe)
        cy,cz,sz=ys[1]
        animate(bar,f,((wipe-.5)*3.195*sz,cy+.33*sz,cz+.209*sz),ZERO,sz if .003<wipe<.996 else 0)
        poses=[
           (0,(.065,0,1.29,7.844,15,-16,-6,.92)),(16,(0,.076,1.29,10.892,6,7,1.689,1.36)),(26,(0,0,1.278,10.456,1,3,.833,2.097)),
           (42,(0,.716,-.141,9.86,-15,32,7.296,1.13)),(59,(0,.041,.104,12.96,-4,12,3.466,2.23)),
           (74,(0,.029,.128,14.606,0,1,.548,3.056)),(92,(0,.057,.196,14.297,6,-9,-2.531,2.813)),
           (107,(0,.119,.206,14.539,9,-13,-3.868,2.532)),(124,(-.476,-1.852,.206,10.883,23,-24,-5.671,1.143),soft),
           (147,(-.315,.039,.311,15.45,-12,-11,-2.657,2.515)),(165,(0,.062,.263,15.933,3,5,1.482,2.961)),
           (184,(-.254,.174,.367,15.291,5,-4,-1.661,2.329)),(197,(-1.33,.118,.477,14.943,9,-14,-3.405,1.76)),
           (218,(0,.061,.499,15.811,4,2,.81,2.833)),(240,(1.257,.135,.532,14.822,8,11,3.252,2.183)),
           (257,(.354,.427,.639,14.632,-4,16,4.246,1.611)),(277,(0,.618,.912,14.647,-3,5,1.187,2.944)),
           (296,(.013,.597,.98,14.516,4,-7,-1.595,2.763)),(311,(.065,.966,1.119,13.351,7,-8,-1.812,2.271)),
           (324,(.043,1.314,1.215,12.73,5,-3,-.697,2.699)),(335,(.056,1.391,1.26,12.468,4,2,.665,2.826)),
           (351,(-.284,.281,1.554,7.114,9,-21,-4.731,1.775),soft),(363,(0,.427,1.746,5.336,4,-11,-2.728,1.889)),
           (383,(0,.371,1.693,5.778,1,3,.851,2.339)),(407,(.141,.362,1.697,6.257,12,13,3.698,1.769)),
           (426,(0,.406,1.685,7.067,9,-9,-2.278,1.66)),(448,(-.268,.097,.679,13.835,-9,-18,-4.177,1.414),soft),
           (468,(0,.029,.253,15.467,-2,5,1.402,3.15),soft),(494,(0,.106,.267,15.23,4,7,1.86,3.112)),
           (520,(0,.122,.212,15.044,0,-2,-.74,3.16))]
        lens(f,*track(t,poses),0,57)


def skill_case(g,cfg):
    housing=group('Reusable skill',g)
    shell=device(housing,'Shell',(9.281,4.687),'blue','ice',.765,.565)
    box('Slot',housing,(0,.883,.297),8.85,2.277,.273,.395,'deep',.097)
    ringrect('Slot edge',housing,(0,.881,.427),8.819,2.214,.38,.017,'iris')
    for j in range(5):
        box('Contact',housing,((j-2)*1.726,.884,.429),1.623,1.723,.072,.286,'graphite',.021)
    text('Command',housing,(-.138,-1.048,.352),cfg['skill'],.861,'white',7.341,'mono',.024,.003,.976)
    dot=plate('Ready',housing,(3.971,-1.077,.334),.155,.122,'aqua',.052,N=54)
    return housing,dot

@shot('bundle')
def bundle(cfg,s):
    g=group('One reusable skill')
    title=add_title(g,s)
    base,lamp=skill_case(g,cfg)
    caps=[]
    for j in range(5):
        if j==4:cap=keycap(g,5,True)
        else:cap=keycap(g,j+1,False,label=cfg['steps'][j])
        caps.append(cap)
    flash=ringrect('Receipt',base,(0,0,.24),9.267,4.649,.539,.031,'ice')
    for f,t in clock(s,79):
        title(f,t,23,1)
        assemble=ramp(t,15,37,spring)
        close=ramp(t,53,69,spring)
        animate(base,f,(0,-7.329*(1-assemble)-1.102+.91*close,-.157),(-16*(1-assemble),0,0),assemble)
        for j,k in enumerate(caps):
            snap=ramp(t,25+j*2.416,39+j*2.266,out)
            slot=ramp(t,39+j*2.473,54+j*2.231,spring)
            x=(j-2)*(1.99-.309*slot)
            animate(k,f,(x,3.39+3.23*(1-snap)-(3.609-.91*close)*slot-.157*sin(slot*pi),1.128+.867*sin(slot*pi)-.498*slot),
               (28*(1-snap),15*(2-j)*(1-snap),12*(2-j)*(1-snap)),snap*(.604-.085*slot))
        talk=ramp(t,61,76,out)
        animate(lamp,f,(3.971,-1.077,.334),ZERO,ramp(t,55,65,spring))
        animate(flash,f,(0,0,.248),ZERO,1+2.077*talk if 61<t<76 else 0)
        path=track(t,[(0,(0,0,1.36,8.619,-11,16,5.78,1.01)),(15,(0,.05,1.365,10.856,4,-8,-2.516,1.782)),
           (23,(0,.037,1.309,10.627,1,-2,-.651,1.882)),(33,(-.18,.394,.367,12.927,-19,19,4.117,1.72)),
           (46,(0,.247,.369,13.679,-12,11,2.84,2.476)),(57,(.117,.041,.416,12.803,-7,-8,-1.661,2.324)),
           (68,(0,-.112,.439,11.569,6,-13,-3.574,2.351)),(80,(0,-.175,.423,11.131,0,3,.713,3.024))])
        lens(f,*path,0,53)

def circular_color(g,name,tone):
    p=group(name,g)
    plate('Ring',p,ZERO,.596,.216,'silver',.074)
    plate('Color',p,(0,0,.107),.513,.174,tone,.082)
    halo('Shine',p,(0,0,.129),.518,.017,'ice')
    return p

@shot('palette')
def palette(cfg,s):
    g=group('Save appearance')
    p=device(g,'Style library',(7.317,6.903),'deep','ring',.51,.429)
    op.material('Sweet mint','59f5be',.242,.104,.195,.24)
    op.material('Lilac','9b62fb',.242,.104,.195,.24)
    pages=[]
    for j,name in enumerate(('variant','third','folders')):
        board=group('Look '+str(j),p)
        film(board,cfg['media'][name],ZERO,7.019,6.239,.289)
        pages.append(board)
    for j,frame in enumerate(pages):
        for ob in frame.children_recursive:
            for tt,index in [(-2,0),(39,1),(75,2)]:
                fr=round(s['in']+tt*(s['out']-s['in'])/172)
                ob.hide_render=j!=index;ob.keyframe_insert(data_path='hide_render',frame=fr)
                ob.hide_viewport=j!=index;ob.keyframe_insert(data_path='hide_viewport',frame=fr)
    swatches=[]
    dock=device(g,'Swatches',(5.091,1.474),'porcelain','frost',.284,.618)
    for j,col in enumerate(('Sweet mint','Lilac','blue')):
        swatches.append(circular_color(dock,col,col))
    shine=halo('Selection',dock,ZERO,.653,.043,'ink')
    apply=device(g,'Save as template',(7.571,1.492),'blue','ice',.424,.399)
    text('Action',apply,(-.328,0,.206),'Save as template',.533,'white',5.241,600,.02,.003)
    arrow=padlock(apply,False)
    store=glyph(apply,'folder','white')
    cur=point(g,.764)
    pulse=ringrect('Pressed',apply,ZERO,7.589,1.522,.416,.026,'ice')
    onion=[device(g,'Alt '+str(j),(7.251,6.925),c,'ice',.465,.393) for j,c in enumerate(('blue','lavender','porcelain'))]
    for f,t in clock(s,172):
        start=ramp(t,0,24,soft)
        active=track(t,[(0,0),(32,0),(43,1,soft),(68,1),(79,2,soft)])
        enter=ramp(t,76,101,soft)
        pack=ramp(t,117,139,spring)
        click=sin(pi*ramp(t,131,141))
        animate(p,f,(0,.35+.559*start+1.04*pack,.079),
            (-13*(1-start),21*(1-start)+4.255*sin(pi*active),6.575*(1-start)),1-.205*pack)
        for j,board in enumerate(pages):
            # Three real renders use an identical lens. Change material at the selection detent.
            animate(board,f,(0,.081,.224),ZERO,1)
        animate(dock,f,(0,-3.672+1.021*start-5.736*enter,.815),(9*enter,0,0),1-enter)
        for j,piece in enumerate(swatches):
            h=1-clamp(abs(active-j))
            animate(piece,f,((j-1)*1.512,0,.144+.057*h),ZERO,.843+.092*h)
        animate(shine,f,((active-1)*1.512,0,.266))
        animate(apply,f,(0,-8.432+5.341*enter+.724*pack,.562-.178*click),
                (18*(1-enter),0,0),enter*(1-.049*click))
        ok=ramp(t,134,146,spring)
        animate(arrow,f,(2.961,-.016,.178),ZERO,ok)
        animate(store,f,(2.946,0,.261),ZERO,.562*(1-ramp(t,131,138)))
        shine_out=ramp(t,136,151,out)
        animate(pulse,f,(0,0,-.101-1.184*shine_out),ZERO,1+2.541*shine_out**1.64 if 136<t<149 else 0)
        for j,b in enumerate(onion):
            a=ramp(t,85+7*j,109+7*j,soft)
            offset=2-j
            animate(b,f,((-1 if j%2 else 1)*(.62+offset*.368)*a*(1-pack),
                  .845-(1-a)*6.241+pack*(.49-j*.283),-.797-j*.571),
                  (0,0,(1-pack)*(1 if j%2 else -1)*(13+j*4)*a),a*(1-.173*pack))
        txt=track(t,[(13,(-5.45,-5.39,1.99)),(26,(-1.268,-2.903,1.469),out),(35,(-1.186,-2.903,1.423)),
                    (40,(.157,-2.895,1.319)),(52,(.16,-2.897,1.405)),(64,(.21,-2.897,1.383)),
                    (75,(1.658,-2.921,1.331)),(89,(4.667,-4.973,1.889),into),(106,(5.616,-5.119,1.773)),
                    (127,(2.577,-2.952,1.314),out),(136,(2.558,-2.522,1.057)),(153,(6.691,-6.502,1.791),into)])
        toggle=sin(pi*(ramp(t,32,40)+ramp(t,69,77))*1.0)
        v1=ramp(t,14,26)*(1-ramp(t,79,93))
        v2=ramp(t,104,120)*(1-ramp(t,142,154))
        animate(cur,f,txt,(0,1,-7+6*click),(v1+v2)*(1-.15*abs(toggle)-.157*click))
        eye=track(t,[(0,(.839,1.384,.455,6.107,16,-17,-6.417,1.512)),(18,(.227,.258,.443,11.24,9,9,3.652,2.482)),
          (33,(0,.082,.412,11.871,3,5,1.731,2.622)),(46,(0,.097,.302,11.614,2,-6,-1.838,2.526)),
          (64,(.04,.108,.31,11.688,-2,-9,-2.339,2.396)),(78,(0,.132,.309,11.878,-4,6,1.486,2.528)),
          (95,(0,.28,.187,13.154,-10,16,4.865,1.88)),(112,(0,.32,.159,13.236,-4,11,3.453,2.051)),
          (129,(0,.38,.376,11.804,3,-8,-1.441,2.849)),(136,(.064,.431,.381,11.423,4,-8,-1.361,2.85)),
          (149,(0,.376,.411,11.921,-6,8,2.174,2.33)),(173,(0,.303,.408,11.552,1,3,.868,2.825))])
        lens(f,*eye,0,56)


def recap_row(g,j,caption):
    row=group('Chapter · '+caption,g)
    panel=device(row,'List entry',(8.111,1.269),'porcelain','frost',.243,.218)
    cap=keycap(row,j+1,True)
    cap.location=(-3.394,0,.071);cap.scale=(.468,)*3
    text('Step',row,(-2.271,0,.134),caption,.586,'ink',4.983,700,.02,.003,.981,'L')
    check=group('Complete',row)
    plate('Disc',check,ZERO,.384,.169,'blue',.048,N=56)
    stroke('Tick',check,[(-.204,.014),(-.064,-.117),(.183,.153)],'white',.053,(0,0,.123))
    return row,check

@shot('recap')
def recap(cfg,s):
    from shots import crest,arrow_head
    g=group('Close')
    rows=[recap_row(g,i,name) for i,name in enumerate(cfg['steps'])]
    close=group('Return',g)
    panel,a,b,cue,rails=cassette(close,cfg.get('signalPeaks',{}).get('recap',cfg['mic']['opening']))
    title,cap,symbol=crest(close,cfg)
    cta=device(g,'Direction',(8.313,1.494),'deep','ring',.295,.369)
    text('CTA',cta,(-.58,0,.15),s['cta'],.569,'white',6.473,700,.014,.002)
    arrow=arrow_head(cta)
    tabs=[]
    for j in range(2):
        o=device(close,'Template '+str(j),(8.41,3.618),'blue' if j==0 else 'iris','ice',.256,.466)
        tabs.append(o)
    for f,t in clock(s,244):
        for j,(row,check) in enumerate(rows):
            assemble=ramp(t,-11+4.43*j,9+4.43*j,spring)
            approve=ramp(t,7+5*j,17+5*j,spring)
            compress=ramp(t,75+j*1.78,98+j*1.76,soft)
            out0=ramp(t,81+j*.26,103+j*.26,soft)
            animate(row,f,((-1)**j*(1-assemble)*7.9,(2-j)*(1.577-.022*compress)-9.168*out0,
                           .23+.217*(1-assemble)-.103*j*compress-3.811*compress),
                 ((1-assemble)*24-23*compress,15*(1-assemble)*(-1)**j,4*(1-assemble)*(-1)**j),assemble*(1-out0))
            animate(check,f,(3.292,0,.246),ZERO,approve)
        live=ramp(t,72,100,soft)
        book=ramp(t,88,117,spring)
        settle=ramp(t,164,187,soft)
        animate(close,f,(0,.016+1.148*settle,.127),(0,0,-1.43*(1-settle)),1-.108*settle)
        animate(title,f,(0,1.952+(1-live)*7.956,.107+.91*(1-live)),(31*(1-live),0,0),live)
        rise=ramp(t,91,109,soft)
        animate(cap,f,(-2.949-.238*(1-rise),0,.35+1.248*(1-rise)),(0,22*(1-rise),-13*(1-rise)),live)
        if cfg.get('mark')=='claude':key(symbol,f,None,(0,0,62*(1-rise)))
        animate(panel,f,(0,-1.403-(1-book)*7.624,.08),(-24*(1-book),0,0),book)
        travel=ramp(t,108,175)
        key(cue,f,(-3.31+6.624*travel-3.343*settle,0,.141))
        for j,k in enumerate(rails):
            q=ramp(t,117+6*j,131+6*j)
            phase=sin(pi*q)
            key(k,f,((1 if j>=2 else -1)*.063*phase,(.634 if j%2==0 else -.68)+.046*phase,
                .197+.817*phase),(0,8*(-1 if j>=2 else 1)*phase,0))
        for j,ob in enumerate(tabs):
            fan=ramp(t,130+j*7,155+j*7,spring)
            sign=-1 if j==0 else 1
            animate(ob,f,(sign*.51*fan,sign*1.741,-.792-.487*j),(0,0,-6.21*sign*fan),fan)
        show=ramp(t,177,198,spring)
        animate(cta,f,(0,-3.016-6.301*(1-show),.576),(-32*(1-show),0,0),show)
        drop=sin(pi*ramp(t,191,208))+sin(pi*ramp(t,219,234))
        animate(arrow,f,(3.218,.025-.18*drop,.257),ZERO,.453*show)
        poses=[(0,(-.499,1.38,.311,10.492,14,-16,-5.51,1.236)),(13,(-.332,.67,.372,11.539,8,-11,-3.059,1.761)),
              (28,(0,-.016,.214,11.461,3,5,1.253,2.711)),(49,(0,-.108,.22,11.176,2,2,.498,3.17)),
              (73,(0,-.09,.185,11.069,0,-3,-.672,3.05)),(85,(-.515,.454,.326,11.706,28,-21,-7.038,1.04)),
              (99,(-.704,1.319,.782,10.669,11,-18,-4.38,1.641)),(112,(0,.196,.394,11.621,4,6,2.571,2.223)),
              (136,(0,.021,.309,11.226,1,-4,-.72,2.662)),(161,(.012,.063,.342,12.14,-6,11,3.311,2.206)),
              (178,(.227,.366,.186,12.523,-13,16,3.726,1.754)),(192,(0,.249,.481,12.325,1,-7,-2.034,2.619),soft),
              (207,(0,.229,.375,11.88,3,-5,-1.169,2.82)),(233,(0,.22,.386,11.46,1,1,.162,3.022)),(245,(0,.224,.386,11.441,1,1,.143,3.114))]
        lens(f,*track(t,poses),0,53)



@shot('follow')
def follow(cfg,s):
    """Only the cursor is rendered. The screen stays at its original angle."""
    op.sc.render.film_transparent=True
    op.sc.render.image_settings.color_mode='RGBA'
    op.sc.objects['Cobalt seamless'].hide_render=True
    op.cam.data.type='ORTHO'
    op.cam.data.ortho_scale=10.8*op.S
    op.cam.data.dof.use_dof=False
    op.cam.location=(0,0,2.8)
    pointer=point(None)
    p=[(a,(x,y,h,z)) for a,x,y,h,z in s['points']]
    for f in frames(s):
        x,y,h,angle=track(f,p,linear)
        key(pointer,f,((x-540)/100,(480-y)/100,0),(0,0,angle),h/195.3)
