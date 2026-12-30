"""Additional reusable Parallax scenes for an extended tutorial."""
from pathlib import Path
KINDS=('tree','rough','repeat','wheel','board','revise','bundle','palette','recap')

def setup(cfg,root):
    if not cfg.get('media'):return
    for name,path in cfg['media'].items():
        p=(root/path).resolve(strict=True)
        if p.suffix.lower() not in ('.png','.webp','.jpg','.jpeg') or not p.is_file():raise ValueError('Use an image for '+name)
        cfg['media'][name]=str(p)

def validate(cfg,s,require,text_ok):
    t=s['type'];media=cfg.get('media',{})
    if t=='tree':
        require(len(cfg['folders'])==3 and all(text_ok(b,13) for b in cfg['folders']),'Provide three short folder labels')
        require(text_ok(cfg['project'],14),'Name the project')
        require(all(x in media for x in ('raw','reference','extra')),'Use raw, reference and extra example frames')
    if t in ('tree','rough','bundle','recap'):
        require(text_ok(cfg.get('brand'),14),'Use a short brand')
    if t in ('rough','board','revise','wheel','recap'):
        require('mic' in cfg or 'peaks' in cfg,'Provide mic envelopes')
    if t in ('board','revise'):
        require(all(x in media for x in ('tools','folders','cut')),'Supply three storyboard previews')
        require(len(cfg.get('beats',[]))==3 and all(text_ok(n,12) for n in cfg['beats']),'Use three beat names')
    if t in ('revise','palette'):
        require('variant' in media and 'folders' in media,'Supply both versions of the middle preview')
    if t=='revise':
        require(text_ok(cfg.get('note'),32),'Use a concise revision note')
    if t=='palette':require('third' in media,'Supply a third look for the middle preview')
    if t in ('bundle','recap'):
        require(text_ok(cfg.get('skill'),18),'Supply the skill name')
        require(len(cfg['steps'])==5 and all(text_ok(x,14) for x in cfg['steps']),'Use five step names for this arc')
    if t in ('rough','board','revise','bundle'):
        require(type(s.get('index'))==int and 1<=s['index']<=9,'Give the section its step number')
        require(text_ok(s.get('title'),17),'Give the section a short title')
    if t=='repeat':require(text_ok(s['term'],12),'Supply the repeated text')
    if t=='wheel':
        phrases=s.get('phrases',('rough cut.','This'))
        require(len(phrases)==2 and all(text_ok(p,13) for p in phrases),'Use two short excerpts as phrases')
    if t=='recap':
        require(text_ok(s.get('cta'),23),'Supply the ending direction')
        require(text_ok(cfg.get('product'),20),'Supply a product title')
