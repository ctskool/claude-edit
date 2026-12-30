"""Object choreography. Times in frames, plate coordinates use 10.8 units per screen width."""
import optics as op
from optics import (box,slab,plate,tube,halo,ringrect,stroke,group,text,logo,key,lens,material,
    edge,clamp,mix,vlerp,ease,soft,out,into,spring,linear,ex,ramp,track,pi,tau,rad,cos,sin,ZERO)
SHOTS={}
def shot(name):
    def decorate(fn):
        SHOTS[name]=fn
        return fn
    return decorate

def frames(s):
    return range(s['in']-1,s['out']+1)
def glints(p,amount=3,style='rect'):
    # The bevels receding behind the subject create real occlusion and parallax.
    rolls=[]
    for i in range(amount):
        g=group('Orbit %d'%(i+1),p,(0,0,-3.6-i*2.6))
        if style=='rect':
            ringrect('Perimeter',g,ZERO,11.6+i*1.5,8.94+i*1.1,2.3,.046,'tint')
            ringrect('Light catch',g,(0,0,.025),11.55+i*1.5,8.89+i*1.1,2.28,.012,'ring')
        else:
            halo('Concentric rim',g,ZERO,6.9+i*1.9,.056,'tint')
            halo('Concentric rim light',g,(0,0,.04),6.87+i*1.9,.012,'ring')
        rolls.append(g)
    return rolls
def point(p,scale=1):
    pointer=group('Cursor',p)
    pts=[(-.04,.04),(.007,.04),(1.28,-1.035),(1.252,-1.097),(.74,-1.1),(1.06,-1.764),(.73,-1.913),(.423,-1.24),(.05,-1.58),(-.014,-1.57)]
    under=slab('Cursor bezel',[(x*scale,y*scale) for x,y in pts],.144*scale,'ink',pointer,b=.016*scale)
    top=slab('Porcelain arrow',[(x*scale,y*scale) for x,y in pts],.055*scale,'white',pointer,(.04*scale,-.106*scale,.09*scale),b=.014*scale)
    top.scale=(.88,.885,1)
    return pointer


def keycap(p,num,active,sz=3.0,label=''):
    k=group('Step '+str(num),p)
    w=sz
    h=w
    # Stepped bezel, sapphire reveal and separated ceramic surface.
    box('Back',k,(0,0,-.285),w-.04,h-.04,.45,.59,'graphite' if active else 'silver',.119)
    box('Band',k,(0,0,-.018),w+.01,h+.01,.21,.627,'polished',.063)
    box('Body',k,(0,0,.102),w+.03,h+.03,.226,.62,'ultramarine' if active else 'polymer',.072)
    box('Raised face',k,(0,0,.273),w,h,.315,.628,'blue' if active else 'frost',.134)
    ringrect('Lip',k,(0,0,.338),w-.048,h-.046,.6,.021,'iris' if active else 'pearl')
    ringrect('Index edge',k,(0,0,.427),w-.357,h-.357,.469,.012,'iris' if active else 'pearl')
    text('Index',k,(0,.04 if active else .37,.473),str(num),1.587 if active else 1.185,'white' if active else 'ultramarine',w-.82,700,.038,.009)
    if active:
        box('Tally',k,(0,-1.048,.446),.38,.07,.046,.035,'orange',.017)
    else:
        text('Task',k,(0,-.716,.454),label,.432,'ink',2.36,600,.016,.003,.975)
    return k

def boxrail(n,p,w,h,z,mat,r,wire,roll=0):
    return ringrect(n,p,(0,0,z),w,h,r,wire,mat,(0,0,roll))

def gateway(cfg,s,cover=None):
    # This move straddles a cut. Sample the identical camera path from either side.
    labels=cfg['steps'];n=len(labels);sel=int(s.get('selected',1))-1
    assert 2<=n<=7 and 0<=sel<n
    a,b,hit=s['in'],s['out'],s['hit']
    assert a+14<hit<b-12
    stage=group('Five-step passage')
    panels=[]
    others=list(reversed([i for i in range(n) if i!=sel]))
    for j,idx in enumerate(others):
        tile=keycap(stage,idx+1,False,3.0,labels[idx])
        panels.append(tile)
    key1=keycap(stage,sel+1,True,3.0)
    glint=ringrect('Focus catch',key1,(0,0,.431),2.636,2.636,.465,.022,'ice')
    idx=cfg['shots'].index(s)
    transit=idx+1<len(cfg['shots']) and cfg['shots'][idx+1]['type']=='download' and not s.get('hold')
    ending=s.get('hold',idx==len(cfg['shots'])-1)
    if transit:
        bridge=group('Cut on falling arrow')
        previewtray,previewarrow=download_body(bridge)
        previews=glints(bridge,3,'circle')
    pack=group('Inscribed drawer',stage)
    label=labels[sel]
    box('Lower chassis',pack,(0,0,-.37),7.26,2.235,.45,.59,'silver',.127)
    box('Rim',pack,(0,0,-.214),7.36,2.28,.348,.596,'clear',.092)
    box('Slider',pack,(0,0,.0),7.21,2.17,.4,.545,'porcelain',.117)
    typegroup=group('Full title',pack,(.57,0,.224))
    text('Stage title',typegroup,ZERO,label,.927,'ink',3.55,600,.018,.003,.97)
    down=group('Advance',pack,(2.93,-.008,.255))
    plate('Advance pad',down,ZERO,.44,.089,'blue',.034)
    for k in (-1,1):
        box('V',down,(k*.082,0,.06),.253,.062,.039,.03,'white',.01,(0,0,k*39))
    # Continuous sleeves are hidden inside the first key until the camera arrives.
    arrow=point(stage,.82)
    touch=halo('Click',stage,ZERO,.3,.023,'ice')
    ribs=[]
    for j in range(8):
        g=group('Depth marker %d'%j,stage)
        boxrail('Window',g,13.7,11.65,0,'tint',2.45,.094,0)
        boxrail('Light line',g,13.74,11.69,.079,'ring',2.47,.016,0)
        ribs.append(g)
    def update(f):
        t=f-a if f<a else ((f-a)/(hit-a)*32 if f<hit else 32+(f-hit)/(b-hit)*41)
        key(stage,f,None,None,.0001 if t<-15 else ramp(t,-15,-10,out)+.0001)
        z=track(t,[(-16,0),(-8,.45,into),(0,9.7,linear),(5,16.6,out),(14,18.1,linear),(18,18.85,linear),(31,24.62,ease),(35,24.25),(73,24.15)])
        c=ramp(t,17,34,soft)
        leap=ramp(t,19,31,into)
        # The four air gaps converge on a single word rather than another cut.
        arr=ramp(t,4,21,ease)
        twist=4.2*sin((t+6)*.146)
        for j,o in enumerate(panels):
            xn,yn,zn,roll,tilt,yaw=[
                (-3.17,1.94,2.53,10,-17,23),(3.03,2.12,1.45,-10,-14,-21),
                (-3.50,-2.32,-.38,8,13,24),(3.85,-2.61,-1.89,-7,15,-23),
                (-.36,5.0,-3.1,6,-19,4),(.37,-5.1,-4.88,-4,21,3)][j]
            if n==3 and j==1:xn,yn,zn,roll,tilt,yaw=3.58,-2.23,.39,9,14,-21
            if n==4 and j==2:xn,yn,zn,roll,tilt,yaw=0,-3.35,-1.849,5,18,-4
            if n==4 and j==1:xn=3.34
            sign=1 if xn>0 else -1
            extra=s.get('overview',0)
            v=ramp(t,6+j*4.31+extra,20+j*4.06+extra*(1-j*.19),into)
            land=ramp(t,-4+j*1.78-1.7*extra,6+j*1.78-1.7*extra,soft)
            key(o,f,(xn+sign*(.031-.17*arr+4.36*v),yn*(.953+.079*arr+1.4*v),zn+z-18+v*9-1.08*(1-land)),
                (tilt+6*arr+43*(1-land), yaw+sign*(9*arr+26*(1-land)),roll+twist*.74+sign*24*v),(.767+.092*arr)*(.95+.05*land))
        for j,g in enumerate(ribs):
            # The casing travels past the lens as later planes resolve.
            gZ=-12.4-j*3.5+z+2.5*c
            key(g,f,(0,0,gZ),(0,0,-9+j*3.7+twist),1+.15*c+(1.66*ramp(t,64,72) if transit else 0))
        sp=ramp(t,30.2,49.2,soft);seldepth=z-24.32
        kicking=ramp(t,64,77,into) if not ending else 0
        wob=track(t,[(12,-13),(29,10),(36,-3),(53,-8),(73,2)])
        yk=.04+6.3*kicking
        key(key1,f,(-2.67*sp,yk,seldepth+.186*sp+1.86*(1-c)),(-13+10*c+3*sp+28*kicking,wob*(1-sp),-14+13*c+1*sp),1.07-.305*sp+.388*(1-c))
        key(glint,f,(0,0,.421-.105*ramp(t,7,17)))
        if transit:
            tr=ramp(t,65,73,ease)
            key(bridge,f,(.08*(1-tr),-3.6-3.92*(1-tr),0),None,.0001 if t<54 else 1)
            key(previewtray,f,(0,-.676,0),(4,0,0))
            for j,o in enumerate(previews):
                key(o,f,(0,-.18,-4-j*3-15*(1-tr)),None,.64+.064*j+1.42*(1-tr))
            key(previewarrow,f,(0,1.442+min(1,max(0,(73-t)/6))*.137,.07),(6,-48-3.4*(73-t),0))
        key(pack,f,(0,yk,seldepth-.317-1.4*(1-sp)),(0,0,0),(.26+.74*sp,.72+.28*sp,1))
        letter=ramp(t,40.8,46.3,out)
        key(typegroup,f,(.57,-.112*(1-letter),.225),None,.001+letter)
        dip=track(t,[(55.8,0),(59,1),(63,0)])
        if ending:dip=0
        key(down,f,(2.91,0,.27-dip*.055),(0,0,90 if ending else 90*(1-ramp(t,57,65))))
        cursor=ramp(t,45,56.5,out)
        k2=ramp(t,60,68,into)
        cx=2.895+(1-cursor)*8.75+k2*4
        cy=.024-(1-cursor)*7.4-k2*4
        key(arrow,f,(cx,cy,seldepth+.38+(1-cursor)*2-dip*.201+k2*2),(-19+14*dip,8,9-7*dip),(.0001 if t<43 or ending else 1-.13*dip))
        touchT=ramp(t,58,65,out)
        key(touch,f,(2.91,0,seldepth+.12),None,.001+(1.96*touchT if 58<t<65 and not ending else 0))
        if cover and f<a+6:
            cover[0](f,z)
        if cover and f<a-6:
            cover[1](f)
        else:
            drift=ramp(t,-6,14);approach=ramp(t,15,34,soft)
            near=ramp(t,34,50,soft)
            width=track(t,[(-6,10.45),(6,11.66),(17,11.30,linear),(31,5.77,soft),(34,5.89),(49,9.58,soft),(65,9.035),(74,6.2,into)])
            ax=track(t,[(-6,0),(12,-.085),(26,.24),(34,0),(53,-.17),(64,.015),(73,.43)])
            ay=track(t,[(-6,0),(10,-.07),(21,.087),(34,0),(54,-.06),(64,-.14),(73,-1.89,into)])
            az=track(t,[(-6,0),(18,0),(33,.27),(49,.06),(73,0)])
            tilt=track(t,[(-6,0),(12,-1.5),(29,1.4),(37,4),(51,14),(66,5),(73,-10)])
            yaw=track(t,[(-6,0),(15,-2),(26,3),(34,-9),(53,12),(68,8),(73,0)])
            roll=track(t,[(-6,0),(11,4.2),(29,-6.5),(36,-2),(52,3),(64,1.7),(74,-4)])
            focus=track(t,[(-6,-4),(0,11),(7,5.37),(14,4.389),(24,1.15),(30,-.28),(35,-.18),(52,-.013),(73,0)])
            ap=track(t,[(-6,1.6),(0,2.18),(8,2.55),(15,1.76),(24,.58),(35,1.7),(60,2.08),(74,.65)])
            if transit and t>=64:
                ax,ay,az,width,tilt,yaw,roll,ap=vlerp((ax,ay,az,width,tilt,yaw,roll,ap),(.08,-2.883,.105,6.68,7,-6,-3,1.8),ramp(t,64,73))
            if ending and t>55:
                ax,ay,az,width,tilt,yaw,roll,ap=vlerp((ax,ay,az,width,tilt,yaw,roll,ap),(0,-.045,.028,9.28,4.67,3.04,.24,2.86),ramp(t,55,65))
            lens(f,ax,ay,az,width,tilt,yaw,roll,ap,focus,46)
    return update

@shot('steps')
def steps(cfg,s):
    move=gateway(cfg,s)
    for f in frames(s):move(f)

@shot('timer')
def timer(cfg,s):
    base=group('Stopwatch')
    hinge=group('Release hinge',base,(-3.02,0,.22))
    face=group('Dial',hinge,(3.02,0,0))
    tube('Case',base,(0,0,-.48),3.26,2.85,.72,'graphite',.13,N=168)
    tube('Cushion',base,(0,0,-.22),3.30,2.88,.32,'polished',.085,N=168)
    tube('Sapphire surround',base,(0,0,.016),3.36,2.97,.43,'tint',.08,N=180)
    tube('Mirror rim',base,(0,0,.153),3.292,3.11,.16,'silver',.046,N=180)
    halo('Bezel glint',base,(0,0,.197),3.302,.026,'ice')
    plate('Face',face,(0,0,.005),3.062,.24,'ultramarine',.056,N=168)
    plate('Satin',face,(0,0,.111),2.535,.095,'blue',.032,N=168)
    halo('Inner ring',face,(0,0,.155),2.545,.022,'ring')
    halo('Bore',face,(0,0,.168),3.045,.027,'tint')
    seconds=int(s['seconds'])
    for j in range(60):
        big=j%5==0
        a=j*tau/60;d=2.806 if big else 2.858
        box('Tick',face,(sin(a)*d,cos(a)*d,.161),.062 if big else .032,.345 if big else .179,.052,.015,'white' if big else 'ring',.005,(0,0,-6*j),k=3)
    hand=group('Accelerating hand',face)
    box('Sweep',hand,(0,2.772,.292),.13,.62,.09,.062,'orange',.025)
    plate('Pin',hand,(0,2.49,.289),.145,.125,'orange',.042,N=48)
    hand2=group('Minute bezel',base)
    for j in range(3):
        plate('Marker',hand2,(0,0,(.015*j)),.58-j*.061,.153-j*.012,['graphite','polished','orange'][j],.032,(90,0,0),N=80)
    hand2.location=(0,3.51,-.33)
    plate('Shoulder',base,(0,3.60,-.33),.361,.734,'polished',.052,(90,0,0))
    for x,ang in [(-1,38),(1,-38)]:
        c=group('Button',base,(sin(-rad(ang))*3.36,cos(rad(ang))*3.36,-.37),(0,0,ang))
        plate('Crown',c,(0,.07,0),.27,.48,'silver',.038,(90,0,0))
        plate('Reset',c,(0,.251,0),.375,.222,'orange' if x==1 else 'silver',.061,(90,0,0))
    hand_pointer=point(base,.718)
    contact=halo('Contact light',base,ZERO,.42,.030,'white')
    dial=group('Crown',base)
    plate('Crown body',dial,ZERO,.724,.41,'silver',.06,(90,0,0))
    for j in range(56):
        u=j*tau/56
        box('Flute',dial,(.721*cos(u),0,.721*sin(u)),.045,.324,.054,.02,'polished',.014,(0,-j*360/56,0),k=3)
    label=group('Face lettering',face)
    text('Seconds value',label,(0,.355,.21),str(seconds),1.98,'white',3.58,600,.044,.009,.96)
    text('Units',label,(0,-1.131,.221),s.get('unit','seconds'),.505,'white',2.76,500,.012,.002)
    box('Orange pip',label,(0,-1.708,.203),.398,.077,.065,.038,'orange',.021)

    # Crown and latch rotate on separate pivots, the back is a hollow optical tube.
    for dy in [-.755,0,.755]:
        plate('Door hinge',base,(-3.091,dy,.228),.139,.66,'polished',.034,(90,0,0))
    halo('Light aperture',base,(0,0,-.644),2.88,.065,'neon')
    for j in range(12):
        u=j*tau/12
        plate('Cap screw',base,(3.19*sin(u),3.19*cos(u),.228),.036,.033,'graphite',.005,N=16)
    def dialtick(f,z):
        u=(f-s['in'])/(s['out']-s['in'])*68
        pr=ramp(u,-5,21,out);settle=ramp(u,18,48)
        t=f-s['out']
        release=ramp(t,-15,-3,soft)
        seat=track(u,[(35,0),(41,1,into),(46,0,out)])
        key(base,f,(0,-.29*(1-ramp(t,-18,-6)),z+.2),(-6+6*pr,-12*(1-pr),-17*(1-pr)+4*settle))
        key(dial,f,(0,3.91-seat*.222,-.33),(0,22+u*2,0))
        key(hinge,f,None,(0,-122*release,0))
        finger=ramp(u,29,44,out);gone=ramp(u,49,58,into)
        depth=track(u,[(44,0),(48,1,ease),(53,0,out)])
        p=3.63-.18*depth
        key(c,f,(sin(rad(38))*(p-.27),cos(rad(38))*(p-.27),-.37))
        xx,yy=p*sin(rad(38)),p*cos(rad(38))
        key(hand_pointer,f,(xx+(1-finger)*3.58+gone*6.5,yy-(1-finger)*1.32+.84*gone,.29+(1-finger)*1.7-.224*depth+gone*3),
            (-5,-8,30-depth*9),1-depth*.12)
        ring=ramp(u,47,55,out)
        key(contact,f,(xx,yy,.04),None,.001 if u<47 or u>54 else 1.69*ring)
        key(hand,f,None,(0,0,152-152*ramp(u,-6,43,out)-360*ramp(u,28,48)))
        key(label,f,None,None,.915+.085*pr)
    def eye(f):
        u=(f-s['in'])/(s['out']-s['in'])*68
        path=track(u,[(0,(-.21,.42,.42,5.62,-21,25,8,1.16)),
            (20,(0,-.08,.36,10.55,-9,8,-3,2.05),out),
            (31,(.055,-.12,.34,10.14,-4,-4,-1,1.54)),
            (40,(.45,.35,.28,8.61,0,-12,1.82,1.8)),
            (46,(.5,.36,.31,8.63,5,-13,1.5,2.2)),
            (56,(0,0,0,10.99,2,-5,.6,2.25)),(62,(0,0,0,10.45,0,0,0,1.6))])
        lens(f,*path,0,46)
    nxt=cfg['shots'][cfg['shots'].index(s)+1]
    fn=gateway(cfg,nxt,(dialtick,eye))
    for f in frames(s):fn(f)


def playback_mark(p,loc,size,m):
    s=size
    pts=[(-.345*s,.49*s),(-.46*s,.46*s),(-.46*s,-.46*s),(-.345*s,-.49*s),(.46*s,-.05*s),(.46*s,.05*s)]
    return slab('Play',pts,.058,m,p,loc,b=.016)
def wave_section(p,loc,w,amp,values,m='white',bar=.65):
    g=group('Mic envelope',p,loc);n=len(values)
    for j,val in enumerate(values):
        b=w/n*bar
        box('Peak',g,((j+.5)/n*w-w/2,0,0),b,.054+val*amp,.036,min(.026,b/2),m,.006,k=3)
    return g
def cassette(p,wave,cut=False):
    # A single playhead is shared by the frame rail and the actual mic envelope.
    casing=group('Editor assembly',p)
    box('Base rim',casing,(0,0,-.23),8.75,3.72,.56,.48,'silver',.126)
    box('Chamfer',casing,(0,0,-.021),8.82,3.78,.24,.485,'clear',.07)
    box('Channel',casing,ZERO,8.63,3.64,.234,.425,'deep',.08)
    ringrect('Glazed edge',casing,(0,0,.112),8.54,3.564,.385,.013,'ring')
    for j in range(51):
        big=j%5==0
        box('Frame ruler',casing,((j-25)*.155,1.497-.04*big,.137),.023,.114+.08*big,.042,.01,'pearl' if big else 'iris',.006,k=3)
    xgap=.053
    left=group('Clip A',casing)
    right=group('Clip B',casing)
    rails=[]
    for i,(g,col) in enumerate([(left,'iris'),(right,'blue')]):
        cl=group('Video',g,(0,.634,.197));rails.append(cl)
        box('Source',cl,(0,0,0),3.715,1.054,.155,.172,col,.062)
        ringrect('Selection',cl,(0,0,.063),3.645,1.003,.15,.014,'ice')
        # Repeated perforations and frame transport glyphs.
        for j in range(12):
            for y in (-.386,.386):
                box('Sprocket',cl,(-1.6+j*.29,y,.085),.15,.068,.014,.016,'deep',.004,k=3)
        playback_mark(cl,(.038,0,.114),.482,'white')
        for x in (-1.579,1.579):
            box('Trim handle',cl,(x,0,.098),.054,.398,.048,.026,'ice',.013)
        mic=group('Audio',g,(0,-.68,.179));rails.append(mic)
        box('Sound channel',mic,(0,0,.0),3.713,1.092,.116,.16,'ultramarine',.04)
        wave_section(mic,(0,0,.083),3.434,.805,wave[i*50:i*50+50],'neon')
    left.location=(-1.9,0,0);right.location=(1.9,0,0)
    cue=group('Playhead',casing)
    box('Playhead luminous core',cue,(0,.005,.496),.078,2.984,.061,.023,'orange',.019)
    slab('In point',[(-.25,.088),(-.202,.158),(.202,.158),(.25,.088),(.249,-.071),(0,-.31),(-.25,-.071)],.147,'orange',cue,(0,1.53,.55),b=.035)
    return casing,left,right,cue,rails

def crest(p,cfg):
    cap=group('Title plaque',p)
    box('Tray backshell',cap,(0,0,-.14),8.762,2.77,.38,.51,'polished',.119)
    box('Tray inner skin',cap,(0,0,.027),8.79,2.794,.279,.533,'polymer',.081)
    box('Script',cap,(0,0,.111),8.7,2.69,.36,.487,'porcelain',.125)
    chip=group('Brand token',cap,(-2.95,0,.354))
    box('Icon bezel',chip,(0,0,.061),2.167,2.167,.266,.497,'silver',.082)
    box('Icon enamel',chip,(0,0,.202),2.153,2.153,.296,.475,'porcelain',.114)
    if cfg.get('mark')=='claude':
        badge=logo(chip,(0,0,.422),1.626,.128)
    else:
        badge=text('Monogram',chip,(0,0,.429),cfg['brand'][:1],1.21,'blue',1.32,700,.077,.007)
    title=group('Product name',cap,(0,0,.322))
    text('Brand',title,(-1.38,.562,.0),cfg['brand'],.66,'blue',4.85,600,.019,.003,.989,'L')
    text('Title',title,(-1.40,-.38,0),cfg['product'],.817,'ink',5.292,700,.024,.003,.987,'L')
    return cap,chip,badge

@shot('edit')
def edit(cfg,s):
    root=group('Deck')
    panel,L,R,cue,rails=cassette(root,cfg['mic']['opening'])
    title,brand,mark=crest(root,cfg)
    panel.location=(0,-1.394,0)
    title.location=(0,1.861,.058)
    tabs=[]
    for j in range(2):
        tab=group('Independent layers',root)
        box('Prismatic back',tab,ZERO,8.46,3.4,.22,.507,['tint','iris'][j],.09)
        ringrect('Bright edge',tab,(0,0,.031),8.46,3.4,.48,.014,'ice')
        tabs.append(tab)
    def e_update(f,z):
        u=(f-s['in'])/(s['out']-s['in'])*72
        t=f-s['out']
        unseal=ramp(t,-15,-1,soft);seal=ramp(t,-9,0)
        up=ramp(u,11,32,soft)
        key(root,f,(0,0,z),(0,0,3*(1-up)))
        key(panel,f,(0,-1.436-7.2*unseal,.25-.26*up+4.28*unseal),(-33*unseal,0,1.2*(1-up)))
        key(title,f,(0,1.925+7.35*unseal,.052+.19*(1-up)+5.4*unseal),(42*unseal,0,0))
        key(brand,f,(-2.95-.254*(1-up),0,.354+track(u,[(0,.56),(21,.985),(37,-.072,soft),(43,.081),(49,0)])),(0,-17*(1-up),-9*(1-up)))
        if cfg.get('mark')=='claude':key(mark,f,None,(0,0,-78*(1-up)+4*unseal))
        p=ramp(u,-6,41,out)
        key(cue,f,(mix(-2.83,2.56,p)-2.56*ramp(u,40,58),0,.063+.73*(1-up)))
        for j,g in enumerate(rails):
            wt=1-ramp(u,6+j*3,31+j*3,spring)
            key(g,f,((1 if j>=2 else -1)*.54*wt,(.634 if j%2==0 else -.68)+(.27 if j%2==0 else -.27)*wt,.196+wt*(1.306 if j%2 else .665)),(0,12*wt*(-1 if j>=2 else 1),0))
        for j,g in enumerate(tabs):
            key(g,f,(-.48+j*.88,(-1 if j==0 else 1)*(1.79+7.4*unseal),-.72-.68*(1-up)+unseal*3.1),(0,0,(2-4*j)*(1+unseal)))
    def eye(f):
        u=(f-s['in'])/(s['out']-s['in'])*72
        path=track(u,[
          (0,(-.96,.29,.756,9.01,24,-27,-9,1.33,-.26)),
          (12,(-.65,-.35,.8,9.3,19,-18,-4,1.5,-.35),out),
          (26,(-.51,-.242,.7,11.86,14,6,4,1.76,-.27)),
          (37,(0,.081,.34,11.48,6,10,2.32,2.2,0)),
          (54,(0,.039,.286,10.84,1,-7,-1.2,2.37,0)),
          (59,(0,.046,.23,11.34,0,-6,-1.5,1.7,-.61)),
          (66,(0,0,0,10.45,0,0,0,1.6,0))])
        lens(f,*path,46)
    nxt=cfg['shots'][cfg['shots'].index(s)+1]
    fn=gateway(cfg,nxt,(e_update,eye))
    for f in frames(s):fn(f)


def glyph(p,name,m='blue'):
    g=group('Glyph '+name,p)
    if name=='motion':
        slab('Transport',[(-.333,.484),(-.42,.42),(-.42,-.42),(-.333,-.484),(.47,-.066),(.47,.066)],.112,m,g,(.205,0,.022),b=.039)
        for i in (0,1):
            box('Motion trail',g,(-.395-i*.245,0,.002),.132,.93-i*.395,.121,.061,m,.035,k=5)
    elif name=='voice':
        for j,h in enumerate([.39,.98,1.39,.751,1.087,.46]):
            box('Band',g,((j-2.5)*.22,0,0),.137,h,.126,.066,m,.043,k=6)
    elif name=='cut':
        for j in (-1,1):
            tube('Scissor grip',g,(-.456,.393*j,.01),.263,.131,.132,m,.026,N=42)
            box('Blade',g,(.198,-.123*j,.041*j),1.335,.149,.089,.073,m,.024,(0,0,-j*34))
        plate('Shoulder bolt',g,(0,0,.099),.067,.047,'polished',.011,N=24)
    elif name=='check':
        for x in (-1,1):
            for y in (-1,1):
                pts=[(.24*x,.585*y),(.45*x,.585*y)]
                for j in range(9):pts.append((x*(.45+.135*sin(j*pi/16)),y*(.45+.135*cos(j*pi/16))))
                pts.append((.585*x,.24*y))
                stroke('Bracket',g,pts,m,.068)
        stroke('Check',g,[(-.333,.028),(-.09,-.191),(.345,.244)],m,.087)
    elif name=='film':
        ringrect('Frame',g,ZERO,1.32,1.02,.221,.055,m)
        playback_mark(g,(.03,.0,.016),.488,m)
    elif name=='folder':
        slab('Folder',[(-.7,.6),(-.1,.6),(.08,.424),(.7,.424),(.7,-.48),(-.7,-.48)],.12,m,g,b=.056)
    else:raise ValueError('Unknown glyph '+name)
    return g

def tool_piece(parent,info):
    p=group(info['name']+' · key',parent)
    box('Trim',p,(0,0,-.076),1.96,1.96,.31,.456,'silver',.09)
    box('Core',p,(0,0,.031),1.99,1.99,.255,.467,info['colour'],.076)
    box('Porcelain',p,(0,0,.166),1.96,1.96,.292,.447,'porcelain',.113)
    glyph_obj=glyph(p,info['icon'],info['colour'])
    glyph_obj.location=(0,0,.393)
    return p,glyph_obj

def arrow_head(parent):
    a=group('Download arrow',parent)
    pts=[(-.314,1.069),(-.268,1.111),(.268,1.111),(.314,1.069),(.314,.106),(.834,.106),(.893,.012),(.079,-.924),(-.079,-.924),(-.893,.012),(-.834,.106),(-.314,.106)]
    slab('Edge',pts,.318,'copper',a,(0,0,-.133),b=.077,sg=6)
    slab('Inset',pts,.239,'orange',a,(0,0,.044),b=.066,sg=5)
    return a

def toolmotion(i,t):
    xdir=1 if i%2 else -1;ydir=1 if i<2 else -1
    q=ramp(t,14.1+i*1.37,27.5+i*1.99,spring)
    arc=sin(q*pi)
    travel=ramp(t,22,50)
    leave=0
    x=xdir*(1.372-.26*travel)*q+xdir*.62*arc+.106*ydir
    y=ydir*(1.246-.079*travel)*q-.38*(1-q)+arc*.457+leave*4.3
    z=.39+arc*1.24+(1-q)*(-.25+i*.088)+ydir*.26-xdir*.21+2*leave
    return (x,y,z),(-48*(1-q)-ydir*6.4+leave*66, xdir*(-18-19*arc+12*travel), xdir*(13-9*travel)*ydir),.016+.987*q

def download_body(base):
    tray=group('Tray',base)
    box('Bottom',tray,(0,-.607,0),3.26,.391,.476,.174,'silver',.093)
    box('Slot',tray,(0,-.548,.067),3.22,.297,.49,.132,'porcelain',.088)
    for sign in (-1,1):
        box('Return',tray,(1.458*sign,-.236,.059),.305,.816,.469,.147,'porcelain',.102)
    return tray,arrow_head(base)

@shot('download')
def download(cfg,s):
    base=group('Install tools')
    tray,cloud=download_body(base)
    idx=cfg['shots'].index(s)
    next_scene=cfg['shots'][idx+1] if idx+1<len(cfg['shots']) else None
    join=bool(next_scene and next_scene['type']=='folders' and not s.get('settle'))
    if join:
        move=filing(cfg,next_scene)
    tap=halo('Discharge',base,(0,-1.5,0),1,.042,'ice')
    kit=[tool_piece(base,item) for item in cfg['tools']]
    rails=glints(base,3,'circle')
    for f in frames(s):
        t=(f-s['in'])*50/(s['out']-s['in'])
        if s.get('settle') and t>36:
            t=36+7*out((t-36)/14)
        height=track(t,[(0,1.442),(5,1.056,out),(9,1.201),(14,-.411,into),(22,-1.45)])
        wd=track(t,[(9,1),(14,.812),(18,.001,into)])
        key(cloud,f,(0,height,.07),(6,track(t,[(0,-48),(7,-18),(15,16)]),0),wd)
        bounce=track(t,[(12,0),(15,1,out),(19,0)])
        veer=ramp(t,14,26,into)
        key(tray,f,(0,-.676-.18*bounce-6*veer,0),(4+22*veer,0,0),1-.3*veer)
        expl=ramp(t,14,30,out)
        key(tap,f,(0,-.74,-.34),(70-58*expl,0,0),.0001 if t<14 else .01+8*expl)
        if join:move(f,t-50,kit)
        else:place_tools(f,t,kit)
        for j,o in enumerate(rails):
            key(o,f,(0,-.18,-4-j*3+expl*3.2),None,(.64+.064*j+.16*expl)*(1+1.63*ramp(t,27,40) if join else 1))
        if join and t>=38:continue
        lens(f,*track(t,[
            (0,(.08,.717,.105,6.68,7,-6,-3,1.8)),
            (7,(0,.26,0,5.95,5,-8,-2,1.53),out),
            (14,(0,-.463,.1,5.98,-3,3,-4,1.42)),
            (19,(.04,-.02,.22,7.15,9,15,-7,1.15),out),
            (31,(0,.05,.41,8.43,16,22,-2,1.64)),
            (43,(0,.02,.36,7.35,6,-4,3,1.49)),
            (51,(0,-.37,.1,7.98,-9,-16,6,1.14),into)]),0,46)


def place_tools(f,t,kit,stow=False):
    for j,(obj,ic) in enumerate(kit):
        loc,r,sc=toolmotion(j,t)
        if stow:
            d=ramp(t,45-j*.88,61-j*1.89,soft)
            xdir=1 if j%2 else -1
            loc=vlerp(loc,(xdir*(.935 if j<2 else 1.68),-1.33,0),d)
            loc=(loc[0],loc[1]+.51*sin(d*pi),loc[2])
            r=vlerp(r,(-45,0,-21*xdir),d)
            sc*=1-.9999*d
        key(obj,f,loc,r,.0001 if t<14 else sc)
def folder_geometry(p,tint=None):
    tone='blue';legend='white'
    if tint:
        tone='Folder enamel'
        m=op.material(tone,tint,.257,.105,.26,.202,.202)
        r,g0,b,_=op.rgb(tint)
        if (.2126*r+.7152*g0+.0722*b)>.27:legend='ink'
    g=group('Folder',p)
    # The ear and shoulders are one continuous die-cut. A separate front leaf tips on the spine.
    outline=[(-3.38,-1.80),(-3.38,1.77),(-3.354,1.91),(-3.265,2.043),(-3.102,2.12),(-2.984,2.14),
             (-1.027,2.14),(-.88,2.115),(-.755,2.04),(-.266,1.632),(-.19,1.585),(-.01,1.56),
             (3.09,1.56),(3.25,1.51),(3.34,1.407),(3.38,1.238),(3.38,-1.81),(3.3,-1.995),(3.1,-2.09),(-3.13,-2.09),(-3.29,-1.99)]
    slab('Machined folder back',outline,.185,tone,g,(0,0,-.698),b=.06,sg=5)
    edge('Blue edge',outline,'iris',g,(0,0,-.628),thickness=.018)
    box('Hinge rail',g,(0,-1.966,0),6.59,.22,1.47,.1,'ultramarine',.073)
    front=group('Folder face',g,(0,-1.94,.64))
    box('Face trim',front,(0,1.546,0),6.87,3.38,.253,.354,'tint',.10)
    box('Enamel',front,(0,1.546,.13),6.798,3.296,.154,.331,tone,.069)
    ringrect('Polished edge',front,(0,1.546,.158),6.782,3.28,.32,.023,'ice')
    # Twin pads on a real axle.
    for x in (-2.65,2.65):
        plate('Joint',g,(x,-1.96,.678),.161,.539,'silver',.027,(0,90,0),N=44)
    badge=glyph(front,'film',legend)
    badge.location=(-2.015,1.575,.292);badge.scale=(.81,)*3
    text('Name',front,(.589,1.552,.258),'Project',.847,legend,3.418,600,.022,.004)
    return g,front
def figure(p,n,color):
    gp=group('File',p)
    box('Page',gp,ZERO,5.982,3.91,.104,.234,'porcelain',.048)
    box('Tinted inlay',gp,(-2.322,1.353,.074),.657,.657,.072,.167,color,.034)
    if n==0:playback_mark(gp,(-2.273,1.351,.138),.375,'white')
    elif n==1:
        for j in range(3):
            box('Text',gp,(-2.34,1.486-j*.137,.132),.335 if j<2 else .217,.045,.028,.018,'white',.007)
    else:
        for j in (-1,1):
            box('Frames',gp,(-2.32+.097*j,1.35,.123),.131,.315,.031,.031,'white',.008)
    box('Rule',gp,(0,.825,.06),5.306,.017,.011,.005,'polymer',.003,k=3)
    return gp
def pop_keys(pieces,f,t):
    # The same keys that went into the pocket now land in four working slots.
    for j,o in enumerate(pieces):
        lift=ramp(t,-11.34+j*.96,-1.6+j*.964,soft)
        dock=ramp(t,-.44+1.44*j,9.51+j*1.34,soft)
        tx=(j-1.5)*(1.353+.506*lift)
        ty=-1.94+lift*(3.918-.457*j)
        tz=.81+.44*lift
        ax=sin(pi*dock)
        center=vlerp((tx,ty,tz),(-3.202,(1.5-j)*2.21,.722),dock)
        xyz=(center[0]-.532*ax,center[1]+ax*(-.482+j*.177),center[2]+ax*(1.113+.466*j))
        scales=(.11+.677*lift)*(1-dock)+.815*dock
        key(o,f,xyz,((27*(1-lift)+3)* (1-dock)+14*ax,(12*(1.41-j))*(1-dock)+19*ax,(1.5-j)*(1-dock)*5-10*ax),.0001 if lift==0 else scales)

def filing(cfg,s):
    idx=cfg['shots'].index(s)
    coming=idx+1<len(cfg['shots']) and cfg['shots'][idx+1]['type']=='tools'
    fold,hinge=folder_geometry(None,cfg.get('folder_tint'))
    dividers=[]
    for j,body in enumerate(cfg['folders']):
        g=figure(fold,j,['blue','orange','lavender'][j%3])
        text('File '+body,g,(-1.676,1.363,.085),body,.512,'ink',4.17,600,.012,.002,.987,'L')
        dividers.append(g)
    def join(f,t,kit):
        place_tools(f,50+t,kit,True)
        enter=ramp(t,-10,10,soft)
        unfold=ramp(t,9,28,out)
        exit=ramp(t,43,56,soft) if coming else 0
        drop=ramp(t,55,65,soft) if coming else 0
        top=track(t,[(-10,-7.91),(2,-1.951,soft),(9,-.366,out),(19,-1.231,soft),(27,-1.177,soft),(56,-1.177)])
        key(fold,f,(0,top-.47*exit-8.5*drop,-.451+.533*enter+.205*unfold-.2*exit),(3+3*unfold-6*exit-18*drop,9*enter-6*unfold-11*exit,6*(1-unfold)+exit*2.3),.0001 if t<-13 or t>68 else 1)
        key(hinge,f,(0,-1.94,.64),(6+17*unfold+16*(1-enter)+exit*7,0,0))
        for j,o in enumerate(dividers):
            a=ramp(t,8.5+j*3.32,26+j*3.52,spring)*(1-ramp(t,45.7-j*1.7,55-j*1.5,soft) if coming else 1)
            key(o,f,((1-a)*(-.031+.032*j),(-.455)*(1-a)+(3.116-j*1.179)*a-.127*exit,-.417+j*.465),
                (-2+2*j*a,0,(.85-j)*1.57*(1-a)),(1,.704+.296*a-.161*exit,1))
        if t< -12 or t>=56:return
        eye=track(t,[(-12,(0,.031,.379,7.763,9.76,5.779,1.12,1.565)),
                (-6,(0,.04,.365,8.572,-2,-10,4,1.91)),
                (4,(.104,-.271,.24,10.079,-18,-19,1.3,1.31)),
                (12,(0,.021,.477,10.346,-10,-13,-4,2.07)),(18,(0,.224,.385,10.918,-7,-5,-1.52,2.43)),
                (26,(.004,.288,.337,10.82,-3,9,3,2.6)),
                (37,(.046,.157,.247,10.531,-6,13,2.65,2.42)),
                (43,(0,.103,.229,10.45,-2,-3,-.88,2.14)),
                (56,(-.035,-.43,.45,9.622,-10,-16,-3.17,2.09) if coming else (0,.081,.322,10.482,1,-6,-1.59,2.24))])
        lens(f,*eye,0,46+6*ramp(t,0,27))
    return join

@shot('folders')
def folders(cfg,s):
    move=filing(cfg,s)
    idx=cfg['shots'].index(s)
    show=idx+1<len(cfg['shots']) and cfg['shots'][idx+1]['type']=='tools'
    pieces=[tool_piece(None,item)[0] for item in cfg['tools']] if show else []
    kit=[tool_piece(None,item) for item in cfg['tools']]
    for f in frames(s):
        t=(f-s['in'])*56/(s['out']-s['in'])
        move(f,t,kit)
        if show:pop_keys(pieces,f,t-56)
        if t>=56:lens(f,-.035,-.43,.45,9.622,-10,-16,-3.17,2.09,0,52)


def rack_row(base,j,item):
    # The tool can be pulled up independently of its spring-loaded key.
    row=group(item['name']+' · row',base)
    box('Seat',row,(0,0,-.274),8.64,2.087,.33,.44,'graphite',.122)
    box('Backplate',row,(0,0,-.127),8.581,2.05,.305,.427,'polished',.104)
    box('Action edge',row,(0,0,.019),8.566,2.023,.205,.42,'blue',.075)
    face=box('Label key',row,(0,0,.191),8.547,2.006,.334,.409,'porcelain',.14)
    ringrect('Key edge',row,(0,0,.29),8.489,1.947,.4,.023,'pearl')
    box('Socket',row,(-3.202,0,.36),1.76,1.757,.066,.418,'polymer',.025)
    box('Separation',row,(-2.138,0,.36),.019,1.336,.012,.009,'polymer',.004)
    desc=item.get('purpose','')
    tx=text('Tool name',row,(-1.861,.258 if desc else 0,.388),item['name'],.651,'ink',4.951,700,.016,.002,.986,'L')
    sheen=[op.sweep(face,row,'porcelain','blue'),op.sweep(tx,row,'ink','white')]
    if desc:
        sub=text('Task',row,(-1.843,-.446,.381),desc,.391,'muted',4.849,600,.012,.002,.992,'L')
        sheen.append(op.sweep(sub,row,'muted','white'))
    light=group('Confirm',row,(3.611,0,.41))
    plate('Switch',row,(3.611,0,.358),.36,.071,'polymer',.026,N=60)
    plate('Well',row,(3.611,0,.383),.316,.06,'frost',.025,N=60)
    lit=plate('Active',light,ZERO,.326,.08,'blue',.031,N=64)
    sheen.append(op.sweep(lit,row,'blue','orange'))
    stroke('Tick',light,[(-.157,.012),(-.041,-.096),(.177,.124)],'white',.035,(0,0,.054))
    key_light=group('Luminous edge',row)
    ringrect('Running light',key_light,(0,0,0),8.637,2.10,.459,.032,'neon')
    ic,_=tool_piece(row,item)
    return row,ic,light,key_light,sheen

def rack_back(base):
    box('Deck edge',base,(0,0,-.77),9.42,9.502,.607,.799,'silver',.219)
    box('Deck shine',base,(0,0,-.664),9.441,9.564,.293,.834,'tint',.118)
    box('Recess',base,(0,0,-.483),9.241,9.384,.330,.707,'ultramarine',.127)
    box('Dark bed',base,(0,0,-.337),8.934,9.018,.179,.515,'deep',.085)
    ringrect('Track',base,(0,0,-.31),9.109,9.276,.651,.013,'ring')
    return base

@shot('tools')
def tools(cfg,s):
    deck=rack_back(group('Tool rack'))
    tools=cfg['tools']
    rows=[rack_row(deck,j,o) for j,o in enumerate(tools)]
    icons=[x[1] for x in rows]
    for o in icons:o.parent=op.root
    cues=[x['cue'] for x in tools]
    idx=cfg['shots'].index(s)
    through=idx>0 and cfg['shots'][idx-1]['type']=='folders'
    if through:old=filing(cfg,cfg['shots'][idx-1])
    a,b,c,d=cues
    e=s['out']
    for f in frames(s):
        u=f-s['in']
        t=u*115/(s['out']-s['in'])
        peel=ramp(t,106,116,into)
        seat=ramp(f,s['in']+.5,a-6,soft)
        if through:old(f,56+u,[])
        key(deck,f,((1-seat)*15.417,(1-seat)*-.48,(-5.12*(1-seat))-.642*peel),(-6*(1-seat),34*(1-seat),6*(1-seat)),.0001 if f<s['in'] else 1)
        if f<a-4:pop_keys(icons,f,u*20/(a-s['in']))
        for j,(row,ic,light,beam,sheen) in enumerate(rows):
            cue=cues[j]
            nxt=cues[j+1] if j<3 else e-10
            l=ramp(f,cue-7,cue+2,spring)
            active=l*(1-ramp(f,nxt-7,nxt+1))
            # Seat a key and change its entire face in one frame. No split-word highlight.
            live=cue-1<=f<nxt-1
            on=ramp(f,cue-1,cue+4,spring)
            for swipe in sheen:swipe(f,4.56 if live else -4.56)
            y=(1.5-j)*2.21
            key(row,f,(.081*active,y,.17+.622*active),(3.22*active,0,0))
            key(beam,f,(0,0,-.72+active*.76))
            if f>=a-4:
                key(ic,f,(-3.202-.096*active,y-.041*active,.722+.825*active+.108*peel),
                   (3.22*active,-16*active,-4*active),.815+.084*active)
            key(light,f,(3.611,0,.458+.097*sin(on*pi)),(0,0,42*(1-on)),.0001+on)
        # Preserve the full list at phone width, with room for the seam caption.
        eye=track(f,[
            (s['in'],(-.035,-.43,.45,9.622,-10,-16,-3.17,2.09,52)),
            (s['in']+6,(-.046,.181,.612,12.061,1,-11,-2.173,1.877,56),soft),
            (a-5,(0,-.336,.688,13.08,7.8,-8.21,-1.477,3.22,60),soft),
            (a+3,(-.05,-.231,.677,12.658,6.88,-6.01,-1.191,3.04,61)),
            (b+3,(-.023,-.312,.701,12.64,3.51,4.48,.74,3.26,61)),
            (b+14,(.03,-.277,.72,12.659,2.48,6.11,.914,3.07,61)),
            (c+3,(.069,-.265,.667,12.656,-2.6,-4.782,-1.057,3.156,61)),
            (c+12,(.07,-.238,.728,12.673,-3.6,-4.532,-1.034,3.08,61)),
            (d+1,(.026,-.33,.731,12.754,-5.213,3.904,.762,3.174,61)),
            (e-11,(0,-.325,.751,12.645,-1.374,1.464,.27,3.86,60)),
            (e,(.033,-.291,.677,12.677,2.639,3.845,-.917,3.814,58),into)])
        lens(f,*eye[:8],0,eye[8])

def badge(p,cfg):
    puck=group('Render token',p)
    plate('Polished rim',puck,(0,0,-.19),1.383,.39,'polished',.101,N=148)
    plate('Titanium stripe',puck,(0,0,-.042),1.391,.16,'graphite',.052,N=148)
    plate('Accent stripe',puck,(0,0,.029),1.385,.131,'orange',.04,N=148)
    plate('Face',puck,(0,0,.137),1.367,.249,'porcelain',.105,N=148)
    halo('Index',puck,(0,0,.235),1.314,.017,'pearl')
    if cfg.get('mark')=='claude':
        logo(puck,(0,0,.341),1.879,.115)
    else:
        text('Monogram',puck,(0,0,.326),cfg['brand'][0],1.37,'blue',1.61,700,.075,.009)
    return puck

def timeline_cut(cfg):
    # Kept clip A and B are physical objects. The narrower middle piece is the deleted interval.
    # Its duration is measured; the visual scale deliberately favours the faces on either side.
    g=group('Timeline assembly')
    proof=cfg.get('signal',{})
    samples=proof.get('frames')
    wave=cfg['mic']['reprise']
    for j in range(73):
        bg=j%6==0
        box('Ruler',g,((j-36)*.17,1.799-.042*bg,.067),.027,.143+.106*bg,.053,.011,'white' if bg else 'ring',.005,k=3)
    box('Metal flange',g,(0,0,-.307),13.127,4.237,.632,.548,'silver',.19)
    box('Selection',g,(0,0,-.154),13.163,4.254,.266,.579,'clear',.114)
    box('Well',g,(0,0,-.102),12.978,4.158,.295,.479,'deep',.117)
    ringrect('Track edge',g,(0,0,.031),12.859,4.035,.434,.022,'ring')
    parts=[]
    for j in (0,1):
        k=group('Before' if not j else 'After',g)
        box('Clip',k,(0,0,.103),4.522,3.163,.212,.196,'blue',.079)
        box('Film shoe',k,(0,.592,.198),4.44,1.818,.15,.163,'graphite',.049)
        for a in range(15):
            for b in (-1,1):
                box('Transport tooth',k,((a-7)*.29,.594+.783*b,.28),.17,.071,.034,.024,'pearl',.009,k=3)
        if samples:
            # Two adjacent, uncopied frames on each side. The source's centre is preserved.
            indices=[1,3] if j==0 else [4,6]
            for ix,n in enumerate(indices):op.film(k,samples[n],((-1+2*ix)*1.069,.59,.282),2.085,1.331,.054)
        else:
            box('Clip label base',k,(0,.59,.283),4.227,1.374,.112,.148,'iris',.045)
            playback_mark(k,(.04,.595,.402),.742,'white')
        box('Mic bed',k,(0,-.915,.18),4.432,1.141,.149,.175,'ultramarine',.069)
        values=proof.get(('before','after')[j],wave[50*j:50*j+50])
        wave_section(k,(0,-.923,.287),4.221,.911,values,'neon',.671)
        parts.append(k)
    void=group('Removed pause',g)
    box('Shadow',void,(0,0,.113),3.145,3.178,.323,.233,'copper',.103)
    box('Silence',void,(0,0,.237),3.126,3.156,.303,.252,'orange',.116)
    ringrect('Ridge',void,(0,0,.364),3.018,3.033,.215,.02,'tangerine')
    if 'duration' in proof:
        label=f"{proof['duration']:.2f} s"
    else:label='Pause'
    for sign in [-1,1]:
        box('Pause',void,(.141*sign,.881,.432),.182,.545,.104,.082,'white',.045)
    text('Time removed',void,(0,.035,.41),label,.614,'white',2.485,700,.026,.004,.989)
    if 'pause' in proof:
        wave_section(void,(0,-.917,.41),2.651,.973,proof['pause'],'white',.735)
    else:
        box('Empty',void,(0,-.91,.41),2.6,.042,.057,.021,'white',.015)
    head=group('Razor',g)
    box('Laser',head,(0,-.058,.645),.081,3.499,.096,.04,'orange',.028)
    handle=slab('Handle',[(-.275,.158),(.277,.158),(.272,-.128),(0,-.4),(-.279,-.128)],.151,'orange',head,(0,1.798,.678),b=.043)
    fx=group('Highlight',head)
    box('Contact light',fx,(0,-.052,.734),.037,3.245,.024,.018,'white',.008)
    return g,parts,void,head,fx,handle

@shot('splice')
def splice(cfg,s):
    prev=cfg['shots'][cfg['shots'].index(s)-1]
    join=prev['type']=='tools'
    base=group('Tool rack exit')
    chips=[]
    if join:
        rack_back(base)
        for j,v in enumerate(cfg['tools']):
            row,ic,light,beam,sheen=rack_row(base,j,v)
            row.location=(0,(1.5-j)*2.21,.17);ic.parent=op.root
            light.location=(3.611,0,.458);beam.location=(0,0,-.72)
            for sw in sheen:sw(s['in'],-4.59)
            chips.append(ic)
    else:chips=[tool_piece(None,x)[0] for x in cfg['tools']]
    brand=badge(None,cfg)
    timeline,parts,space,head,fx,handle=timeline_cut(cfg)
    next_id=cfg['shots'].index(s)+1
    tocode=next_id<len(cfg['shots']) and cfg['shots'][next_id]['type']=='animate'
    head.parent=op.root
    if tocode:
        screen,trigger,caret=console()
        caret.scale=(.0001,)*3
        trigger.location=(3.482,0,.418)
    ring=halo('Join pulse',None,(0,0,0),1,.041,'ice')
    for f in frames(s):
        t=(f-s['in'])*72/(s['out']-s['in'])
        fall=ramp(t,-1,13,into)
        key(base,f,(fall*21,-fall*3.47,-.468-fall*6.79),(-20*fall,31*fall,fall*8),.0001 if t>15 else 1)
        for j,chip in enumerate(chips):
            lift=ramp(t,-1+j*.83,13+j*.76,soft)
            pack=ramp(t,14+j*1.12,26+j*.94,soft)
            side=1 if j%2 else -1;hgt=1 if j<2 else -1
            a=(-3.202,(1.5-j)*2.21,.801)
            b=(side*1.359,hgt*1.263,.76+.16*j)
            x,y,z=vlerp(a,b,lift)
            pos=vlerp((x,y+sin(pi*lift)*hgt*.275,z+sin(pi*lift)*(.75+side*.47)),(0,.07,-.29),pack)
            key(chip,f,pos,(4*lift-7*hgt*lift+74*pack,-side*(15*lift+18*sin(lift*pi)),side*lift*(hgt*8.3+18*pack)),.0001+(.815+.209*lift)*(1-pack))
        step=ramp(t,20,33,spring)
        floatup=ramp(t,28,41,soft)
        leave=ramp(t,63,72,soft) if tocode else 0
        key(brand,f,(0,2.383*floatup+9.23*leave,.284+1.113*step-1.217*floatup-.649*leave),
            (-24*(1-step)+floatup*8,35*(1-step)+9*floatup,-46*(1-step)+11*floatup),.0001+step*(1.739-.78*floatup))
        pulse=ramp(t,22,35,out)
        key(ring,f,(0,0,-.53),(-28*pulse,0,0),.0001 if t<22 else .052+pulse*10.751)
        slip=ramp(t,26,39,soft)
        key(timeline,f,(0,-10.75+9.805*slip+8.69*leave,.025-1.55*(1-slip)-3.18*leave),
            (-23*(1-slip)-57*leave,0,-4*(1-slip)),.0001 if t<10 else 1)
        if tocode:
            come=ramp(t,63.28,72,soft)
            key(screen,f,(0,-7.093*(1-come),-2.67*(1-come)),
                (64*(1-come),0,0),.0001 if t<=61 else 1)
        free=ramp(t,39,52,soft)
        pull=ramp(t,46,57,into)
        close=ramp(t,47,59,spring)
        key(space,f,(.26*free+3.59*pull,.011+.531*free+9.0*pull,.047+free*2.276+pull*6.49),
            (-9*free+34*pull,22*free+44*pull,6*free+19*pull),.0001 if t>=59 else 1-.19*free)
        for j,part in enumerate(parts):
            sign=1 if j else -1
            key(part,f,(sign*(3.895-1.586*close),-.021,.04+.085*sin(close*pi)),(0,sign*3.051*sin(close*pi),0))
        pos=track(t,[(49,.013),(57,0),(62,.043),(72,2.406,soft)])
        short=ramp(t,64,72,soft) if tocode else 0
        key(head,f,(pos,-.945+short*.991,.025-.313*short),None,(.0001+ramp(t,53,56)-.284*short,.0001+ramp(t,52,56,out)-.758*short,1) if t>50 else .0001)
        key(handle,f,None,None,1-.9999*ramp(t,63.3,67.7,soft) if tocode else 1)
        key(fx,f,None,None,track(t,[(53,.0001),(56,1),(61,.0001)]))
        eye=track(t,[
            (0,(.033,-.291,.677,12.677,2.639,3.845,-.917,3.814,0,58)),
            (7,(-1.02,-.413,1.08,10.33,14,-9,-7,1.64,-.332,50)),
            (15,(0,.025,.804,7.921,10,-18,-4,1.86,-.32,48)),
            (24,(0,.062,.88,6.721,-5,10,2.52,1.49,-.226,48)),
            (30,(.009,.06,1.125,7.27,-11,15,5.9,2.092,-.296,48)),
            (38,(0,-.163,.291,11.617,6,12,2.54,2.42,0,54)),
            (46,(-.034,-.399,.462,10.733,17,-11,-3.41,1.53,-.775,52)),
            (52,(.102,-.482,1.47,9.957,14,-21,-4.226,1.25,-1.28,49)),
            (57,(.038,-.521,.509,11.277,5,-3,-1.4,2.14,0,50)),
            (65,(.013,-.57,.338,11.007,2,9,2.162,2.57,0,50)),
            (72,(.145,.048,.377,10.878,-9,14,2.61,1.73,0,52) if tocode else (.3,-.203,.46,11.21,-1,5,1.02,2.3,0,50))])
        lens(f,*eye)


def orbit_arc(p,r,tint,wire,reach,phase):
    # Fixed topology for motion blur. Absolute shape keys draw the tube along its own orbit.
    count=112;sides=10
    cross=[(r+wire*cos(tau*j/sides),wire*sin(tau*j/sides)) for j in range(sides)]
    def sample(n):
        pts=[]
        for i in range(count+1):
            a=phase+reach*max(.0001,n)*i/count
            pts.extend((x*cos(a),x*sin(a),z) for x,z in cross)
        return pts
    quads=[]
    for i in range(count):
        for j in range(sides):
            a=i*sides+j;b=i*sides+(j+1)%sides
            quads.append((a,a+sides,b+sides,b))
    quads.extend([tuple(range(sides)),tuple(reversed(range(count*sides,(count+1)*sides)))])
    path=op.geom('Sweep tube',sample(0),quads,tint,p)
    path.shape_key_add(name='Start',from_mix=False)
    data=path.data.shape_keys;data.use_relative=False
    for k in range(1,25):
        step=path.shape_key_add(name=f'Draw {k:02}',from_mix=False)
        step.data.foreach_set('co',[x for pos in sample(k/24) for x in pos])
        step.interpolation='KEY_CARDINAL'
    length=step.frame
    tip=plate('Orbiting point',p,(0,0,0),wire*1.17,wire*2.2,tint,wire*.83,N=28)
    def run(f,n):
        data.eval_time=length*n
        data.keyframe_insert(data_path='eval_time',frame=f)
        key(tip,f,(r*cos(phase+reach*n),r*sin(phase+reach*n),0),None,.0001 if n<.003 else 1)
        key(path,f,None,None,.0001 if n<.003 else 1)
    return run

def console():
    screen=group('Transform')
    box('Back',screen,(0,0,-.147),9.102,2.146,.515,.581,'silver',.211)
    box('Side light',screen,(0,0,.039),9.108,2.118,.178,.568,'ice',.064)
    box('Enamel',screen,(0,0,.188),9.118,2.084,.264,.546,'deep',.106)
    ringrect('Gasket',screen,(0,0,.275),9.039,2.011,.518,.019,'ring')
    # One valid CSS transform, split for syntax colouring.
    for x,token,ink in [(-3.946,'rotate(','white'),(-.496,'1turn','neon'),(1.957,')','white')]:
        ob=text('CSS',screen,(x,.021,.36),token,.775 if '(' in token or ')' in token else .592,ink,7,'mono',.019,.002,.982,'L')
    caret=box('Text caret',screen,(2.406,.032,.357),.058,.848,.075,.027,'orange',.018)
    run=group('Play button',screen,(3.482,0,.382))
    plate('Button chamfer',run,ZERO,.632,.179,'copper',.051)
    plate('Orange button',run,(0,0,.081),.611,.161,'orange',.064)
    playback_mark(run,(.021,0,.191),.512,'white')
    return screen,run,caret

@shot('animate')
def animate(cfg,s):
    slab,run,caret=console()
    pointer=point(None,.879)
    face=badge(None,cfg)
    halo1=halo('Pulse',None,(0,0,0),1,.032,'neon')
    guides=[]
    for j,(rr,ink,wire,tilt,yaw,roll,reach) in enumerate([
        (2.72,'orange',.139,50,13,28,1.117),
        (3.061,'neon',.029,-59,18,-26,1.66),
        (2.95,'ice',.064,24,-18,36,1.47),
        (3.66,'tint',.093,-42,44,-36,1.81),
        (3.911,'white',.027,-63,-9,18,.811),
        (3.96,'iris',.154,34,-51,7,1.039),
        (4.45,'ring',.025,39,-46,8,1.541)]):
        g=group('Ribbon %d'%(1+j))
        arc=orbit_arc(g,rr,ink,wire,reach*pi,j*.786)
        guides.append((g,arc,tilt,yaw,roll))
    for f in frames(s):
        t=(f-s['in'])*52/(s['out']-s['in'])
        dip=track(t,[(15,0),(19,1),(22,0)])
        launch=ramp(t,20,32,soft)
        press=ramp(t,6,16,out);exit=ramp(t,20,26,into)
        key(slab,f,(0,-11.6*launch,-2.11*launch),(-49*launch,0,-1.21*launch))
        key(run,f,(3.482,0,.418-dip*.092),None,1-.08*dip)
        key(caret,f,None,None,(1,1-.999*ramp(t,7,14),1))
        key(pointer,f,(3.484+(1-press)*4.54+exit*3.7,.013-(1-press)*6.32-5.2*exit,
            .744+(1-press)*1.31-dip*.168),(0,7,12-8*dip),1-.173*dip)
        # A single full clockwise revolution, in direct response to the CSS on screen.
        start=ramp(t,20,32,spring)
        rev=ramp(t,20,46,soft)
        lean=sin(rev*pi)
        key(face,f,(0,.061-.112*lean,.511+.28*lean),(-22*(1-start)+8*lean,-8-29*lean,-360*rev),.001+start*(1.435+.14*lean))
        pulse=ramp(t,22,38,out)
        key(halo1,f,(0,.056,-.258),None,.0001+pulse*12.34)
        for j,(g,arc,tilt,yaw,roll) in enumerate(guides):
            uncoil=ramp(t,22+j*.664,35+j*.591,soft)
            spin=track(t,[(22,0),(40,213,out),(54,252,linear)])
            key(g,f,(0,0,.07),(tilt*(.58+.42*uncoil),yaw+18*(1-uncoil),roll-spin*(-1 if j%2 else 1)),.0001+start)
            arc(f,uncoil)
        eye=track(t,[
            (0,(.145,.048,.377,10.878,-9,14,2.61,1.73)),
            (10,(.004,.01,.516,10.796,9,-10,-3.59,2.19)),
            (17,(.273,.053,.407,10.311,5,9,2.643,2.58)),
            (22,(.31,-.033,.324,10.639,1,13,3.17,1.716)),
            (28,(.278,-.106,.615,8.061,-17,-9,-6,1.29)),
            (36,(.011,.003,.307,12.262,-10,-15,-3.74,1.483)),
            (46,(0,.003,.306,11.669,7,-3,1.714,1.69)),
            (54,(0,.008,.417,10.947,5,6,3.14,1.62))])
        lens(f,*eye,-.41 if t>23 else 0,52)
