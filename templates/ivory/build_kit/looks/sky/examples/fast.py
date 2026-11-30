"""fast-anything as a ONE-SHOT SIDE-SCROLLER on sky+ (plus.py), 2026-11-28: the whole short is one continuous level the
camera travels through (7 zones, a trapdoor drop to an underground test vault and a spring back up). Facts are the shipped
short's own: README demo numbers, the real repo page, verify.gif lines. Its media (work/1125-fast) are local only: copy this
file to work/<id>/v2/sky/short.py and point the paths at your own cut.
  python work/<id>/v2/sky/short.py check | stills 1.9 6 | render"""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "templates/ivory/build_kit/looks/sky"))   # this file is work/<id>/v2/sky/short.py
import plus  # noqa: E402,F401
from plus import blk, svg, main, PROPS  # noqa: E402
from sprites import BOOK, LEVER_UP, LEVER_DN  # noqa: E402

REPO = HERE.parents[3]
W = REPO / "work/1125-fast"
NAME = "sky-fast-scroll"
OUT = HERE
IMG = W / "img"
WORDS = W / "words.json"
FACE, FACE4K, VOICE = W / "assets/face_half.mp4", W / "assets/face_half_4k.mp4", W / "assets/voice.m4a"
END = 31.666666
BEATS = [0, 5.1, 9.333333, 14.366667, 18.9, 21.733333, 26.1]
POSES = None
SOUNDS = []
BIG = [("up", "happy"), ("idle", "n"), ("idle", "side"), ("idle", "shut"), ("pointup", "happy"), ("idle", "wide")]
BIGPX = 22
GHOSTS = ("dash", 4)

BTN = ["..rrrrrr..", ".rrrrrrrr.", "kkkkkkkkkk", "kggggggggk"]
NAVY, SOFT, OR, GRN = "#1d2b53", "#5b6890", "#e8531e", "#3a9d5d"
PROF = [("1", "fuzzy.find_duplicates", 99.9, "99.9%", "✓ port it"),
        ("2", "fuzzy.levenshtein", 99.6, "99.6%", "↳ ported inside it"),
        ("3", "fuzzy.normalize", 0.0, "0.0%", "↳ ported inside it"),
        ("4", "app.py:main", 100.0, "100.0%", "✗ lives in the entry script")]
L_CLAUDE = "▸ claude is writing the Rust port (attempt 1/3)"
L_RUST = "✓ fuzzy.find_duplicates now runs in Rust"
L_REPLAY = "▸ replaying 500 recorded calls against the Rust port"
L_PASS = "✓ 500/500 recorded calls give the same result"

# zone origins in the world (each zone is a 1080 x 998 frame; Z4 sits under Z3)
Z = {1: (0, 0), 2: (1300, 0), 3: (2600, 0), 4: (2600, 998), 5: (3900, 0), 6: (5200, 0), 7: (6500, 0)}
WW = 7700

HILL = ["......gggggg......", "...gggggggggggg...", ".gggggggggggggggg.", "gggggggggggggggggg"]
TAPE = ["wr", "rw", "wr", "rw", "wr", "rw", "wr", "rw", "wr", "rw"]
POST = ["kk", "gg", "gg", "gg", "gg", "gg", "gg", "gg", "gg", "gg", "gg", "gg"]
LEDGE = ["kkkkkkkk", "gggggggg", ".g....g."]
HATCH = ["kykykykykyky", "ykykykykykyk"]
BULB = ["..k..", "..k..", ".yyy.", "yyyyy", ".yyy."]
SPRING = ["kkkkkkkk", ".g.g.g.g", "g.g.g.g.", "kkkkkkkk"]
STAR = PROPS["star"]
SPARK = PROPS["spark2"]
SWEAT = PROPS["sweat"]
PED = ["kkkkkkkkkkkkkk", ".gggggggggggg.", "..gggggggggg..", "..gggggggggg..", ".gggggggggggg.", "kkkkkkkkkkkkkk"]

CSS = f"""
#lvl{{right:auto !important;bottom:auto !important;width:{WW}px;height:1996px;background:transparent !important}}
.zone{{position:absolute;width:1080px;height:998px;z-index:3}}
.ctr{{position:absolute;left:0;right:0;text-align:center}}
.ctr > *{{display:inline-block}}
.lbl{{position:absolute;font:700 28px 'JetBrains Mono';color:{SOFT};letter-spacing:.06em}}
.big{{font:800 120px/1 'Hanken Grotesk';letter-spacing:-.04em}}
.track{{position:absolute;left:34px;width:880px;height:26px;background:#dfe6f5;border:3px solid {NAVY}}}
.fill{{position:absolute;left:0;top:0;height:100%;width:100%;transform-origin:0 50%}}
.pr{{position:absolute;left:0;right:0;height:52px;font:500 22px/52px 'JetBrains Mono';color:{NAVY};white-space:pre}}
.pr .hot{{position:absolute;inset:0;background:rgba(232,83,30,.18)}}
.pr .n{{position:absolute;left:24px;color:{SOFT}}}
.pr .f{{position:absolute;left:58px}}
.pr .bar{{position:absolute;left:340px;top:16px;width:100px;height:20px;background:#dfe6f5}}
.pr .bar i{{position:absolute;left:0;top:0;height:100%;width:100%;transform-origin:0 50%;background:#aab3c8}}
.pr .p{{position:absolute;left:448px;width:90px;text-align:right}}
.pr .v{{position:absolute;left:556px;color:{SOFT};font-size:18px}}
.term{{position:absolute;left:24px;right:24px;font:700 21px/32px 'JetBrains Mono';color:{NAVY};white-space:pre}}
.row{{position:absolute;left:28px;right:28px;height:40px;border:3px solid {NAVY};font:700 22px/34px 'JetBrains Mono';color:{NAVY};padding-left:14px}}
.row b{{position:absolute;right:0;top:0;height:100%;padding:0 14px;font-weight:800;color:#fff;background:{GRN}}}
.blkx{{position:absolute;height:88px;border:4px solid {NAVY};font:800 30px/80px 'JetBrains Mono';color:#fff;text-align:center;box-shadow:8px 8px 0 rgba(29,43,83,.4)}}
.pix{{position:absolute}}
.lfloor{{position:absolute;left:0;top:950px;height:48px;background:linear-gradient(#63c74d,#63c74d) 0 0/100% 12px no-repeat,
  linear-gradient(#3e8948,#3e8948) 0 12px/100% 5px no-repeat, repeating-linear-gradient(90deg,#c97c43 0 46px,#a35b2c 46px 50px)}}
.vault{{position:absolute;background:repeating-linear-gradient(0deg,transparent 0 46px,rgba(0,0,0,.3) 46px 50px),{NAVY}}}
.vault .bricks{{position:absolute;inset:0;background:repeating-linear-gradient(90deg,transparent 0 96px,rgba(0,0,0,.3) 96px 100px);opacity:.6;filter:none}}
.vfloor{{position:absolute;height:48px;background:linear-gradient({SOFT},{SOFT}) 0 0/100% 10px no-repeat,repeating-linear-gradient(90deg,rgba(255,255,255,.12) 0 46px,rgba(0,0,0,.25) 46px 50px),{NAVY}}}
.cloudp{{position:absolute}}
.lens{{position:absolute;width:250px;height:250px;clip-path:polygon(30% 0,70% 0,70% 6%,88% 6%,88% 18%,100% 18%,100% 82%,88% 82%,88% 94%,70% 94%,70% 100%,30% 100%,30% 94%,12% 94%,12% 82%,0 82%,0 18%,12% 18%,12% 6%,30% 6%);
  background:#fff url(assets/img/gh.png) -3672px -508px/4044px 2528px no-repeat}}
.lensrim{{position:absolute;width:274px;height:274px;clip-path:polygon(30% 0,70% 0,70% 6%,88% 6%,88% 18%,100% 18%,100% 82%,88% 82%,88% 94%,70% 94%,70% 100%,30% 100%,30% 94%,12% 94%,12% 82%,0 82%,0 18%,12% 18%,12% 6%,30% 6%);background:{NAVY}}}
"""


def prof_rows():
    out = []
    for k, (n, f, pct, ps, v) in enumerate(PROF):
        hot = '<div class="hot" id="ph" data-layout-allow-overlap style="opacity:0"></div>' if k == 0 else ""
        out.append(f'<div class="pr" id="pr{k}" style="top:{120 + k * 56}px;opacity:0">{hot}<span class="n">{n}</span>'
                   f'<span class="f" id="pf{k}">{f}</span><span class="bar"><i id="pb{k}" data-pct="{pct / 100:.3f}"></i></span>'
                   f'<span class="p">{ps}</span><span class="v" id="pv{k}">{v}</span></div>')
    return "".join(out)


def zone(k, inner, extra=""):
    x, y = Z[k]
    return f'<div class="zone" id="z{k}" style="left:{x}px;top:{y}px{extra}">{inner}</div>'


def scenery():
    """parallax hills and clouds along the level, and the continuous floor with the hatch hole"""
    s = []
    for i, x in enumerate(range(-200, WW + 800, 620)):
        s.append(f'<div class="pix" data-depth="0.5" style="left:{x}px;top:{830 - (i % 3) * 22}px;width:{432 + (i % 2) * 120}px;height:{120 + (i % 3) * 22}px;opacity:.55;z-index:0">{blk(HILL)}</div>')
    for i, x in enumerate(range(0, WW + 1500, 470)):
        y = 230 + (i * 137) % 420
        s.append(f'<div class="cloudp" data-depth="0.25" style="left:{x}px;top:{y}px;width:{168 * (0.7 + (i % 3) * 0.2):.0f}px;height:{72 * (0.7 + (i % 3) * 0.2):.0f}px;z-index:0;opacity:.95">{plus.sky.CLOUD_SVG.replace("<svg ", "<svg viewBox=\"0 0 168 72\" style=\"width:100%;height:100%\" ")}</div>')
    hx = Z[3][0] + 780
    s.append(f'<div class="lfloor" style="left:0;width:{hx}px;z-index:2"></div>')
    s.append(f'<div class="lfloor" style="left:{hx + 200}px;width:{WW - hx - 200}px;z-index:2"></div>')
    s.append(f'<div class="lfloor" id="hatchfl" style="left:{hx}px;width:200px;z-index:2"></div>')
    s.append(f'<div class="pix" id="hatch" style="left:{hx}px;top:950px;width:200px;height:24px;z-index:3;transform-origin:0 0">{blk(HATCH)}</div>')
    # the vault under zones 3-4 and the spring pad at zone 5
    vx = Z[4][0] - 260
    s.append(f'<div class="vault" style="left:{vx}px;top:998px;width:1600px;height:998px;z-index:1"><div class="bricks"></div></div>')
    s.append(f'<div class="vfloor" style="left:{vx}px;top:1948px;width:1600px;z-index:2"></div>')
    for i, bx in enumerate((Z[4][0] + 150, Z[4][0] + 520, Z[4][0] + 890)):
        s.append(f'<div class="pix" style="left:{bx}px;top:1000px;width:60px;height:60px;z-index:2">{blk(BULB)}</div>'
                 f'<div style="position:absolute;left:{bx - 120}px;top:1060px;width:300px;height:420px;z-index:1;background:radial-gradient(closest-side,rgba(255,214,120,.16),transparent)"></div>')
    return "".join(s)


Z1 = f"""
 <div class="cd" id="la" style="left:60px;top:300px;width:960px;height:230px">
  <div class="lbl" style="left:36px;top:22px">PYTHON · 700 NAMES</div>
  <div class="big" style="position:absolute;left:34px;top:62px;color:{NAVY}"><span id="tn">0.00</span><span style="font-size:56px"> s</span></div>
  <div class="track" style="top:174px"><div class="fill" id="tnb" style="background:{NAVY}"></div></div>
  <div class="chip" id="pdn" style="right:40px;top:76px;background:{NAVY};color:#fff;font-size:34px;padding:10px 22px;opacity:0">DONE</div></div>
 <div class="lbl" style="left:70px;top:900px;color:{NAVY};z-index:3">START</div>
 <div class="pix" id="tape" style="left:900px;top:830px;width:24px;height:120px;z-index:4;transform-origin:50% 100%">{blk(TAPE)}</div>
 <div class="pix" style="left:924px;top:806px;width:24px;height:144px;z-index:3">{blk(POST)}</div>
 <div class="cd" id="rdone" style="left:560px;top:600px;width:460px;height:150px">
  <div class="lbl" style="left:24px;top:16px;color:{OR}">RUST PORT · SAME JOB</div>
  <div class="big" id="rt0" style="position:absolute;left:22px;top:52px;font-size:80px;color:{OR}">0.000<span style="font-size:40px"> s</span></div>
  <div class="big" id="rt1" style="position:absolute;left:22px;top:52px;font-size:80px;color:{OR};opacity:0">0.042<span style="font-size:40px"> s</span></div>
  <div class="chip" id="rdc" style="right:22px;top:66px;background:{OR};color:#fff;font-size:28px;padding:8px 16px;opacity:0">DONE</div></div>
 <div class="ctr" style="top:120px;z-index:6"><div class="cloudbox" id="x116" style="font-size:300px;line-height:.9;padding:30px 56px 6px;opacity:0">116<span style="color:{OR}">×</span></div></div>
 <div class="ctr" style="top:500px;z-index:6"><div class="chip" id="fs" style="position:relative;background:{OR};color:#fff;font:400 96px/1 'Jersey 15';padding:10px 40px 4px;letter-spacing:.08em;opacity:0">FASTER</div></div>
"""

Z2 = f"""
 <div class="ctr" style="top:160px"><div class="cloudbox" id="nm" style="font-size:132px;line-height:1;padding:26px 50px 12px;opacity:0"><span style="color:{OR}">fast</span>-anything</div></div>
 <div class="ctr" style="top:358px"><div class="chip" id="tag" style="position:relative;background:{NAVY};color:#fff;font-size:30px;padding:8px 20px;opacity:0">A CLAUDE CODE SKILL</div></div>
 <div class="cd" id="lg" style="left:110px;top:560px;width:220px;height:220px;background:#1a1d24 url(img/logo.png) center/cover;z-index:29"></div>
 <div class="cd" id="gh" style="left:440px;top:520px;width:580px;height:300px;background:#fff url(img/gh.png) -1446px -261px/2022px 1264px no-repeat"></div>
 <div class="pix" style="left:400px;top:820px;width:660px;height:146px;z-index:5">{blk(HILL)}</div>
 <div id="hl" style="position:absolute;left:{440 + 6 + 384 - 8}px;top:{520 + 6 + 36 - 8}px;width:158px;height:60px;border:7px solid {OR};opacity:0;z-index:4"></div>
 <div id="lensw" style="position:absolute;left:770px;top:330px;width:274px;height:274px;z-index:7;opacity:0">
  <div class="lensrim" style="left:0;top:0"></div><div class="lens" style="left:12px;top:12px"></div>
  <div class="pix" style="left:236px;top:236px;width:72px;height:72px">{blk(["kk..", "kkk.", ".kkk", "..kk"])}</div></div>
 <div class="chip" id="st" style="left:300px;top:446px;background:#fffaf0;color:{NAVY};font-size:30px;padding:8px 20px;opacity:0;z-index:8">★ 3,965 · CREATED NOV 21</div>
 {''.join(f'<div class="pix" id="gs{i}" style="left:600px;top:380px;width:60px;height:60px;z-index:9;opacity:0">{blk(STAR)}</div>' for i in range(3))}
 <div class="pix" id="lvr" style="left:350px;top:854px;width:96px;height:96px;z-index:4">{blk(LEVER_UP)}</div>
 <div class="pix" id="lvr2" style="left:350px;top:854px;width:96px;height:96px;z-index:4;opacity:0">{blk(LEVER_DN)}</div>
"""

Z3 = f"""
 <h1>Find the <span>slowest</span> function.</h1>
 <div class="pix" style="left:16px;top:500px;width:144px;height:36px;z-index:4">{blk(LEDGE)}</div>
 <div class="cd" id="pc" style="left:190px;top:290px;width:850px;height:470px;z-index:5">
  <div class="lbl" style="left:24px;top:20px;font-weight:500;letter-spacing:0">▸ profiling python app.py</div>
  <div class="pr" style="top:66px;color:{SOFT}"><span class="n">#</span><span class="f">function</span><span class="p" style="left:340px;text-align:left">time</span><span class="v">verdict</span></div>
  {prof_rows()}
  <div style="position:absolute;left:0;right:0;top:356px;height:3px;background:{NAVY}"></div>
  <div class="term" id="tc" style="top:372px"></div>
  <div class="term" id="tk" style="top:406px;color:{OR}"></div>
  <div class="chip" id="rz" style="left:640px;top:126px;background:{OR};color:#fff;font-size:22px;padding:4px 12px;box-shadow:3px 3px 0 {NAVY};opacity:0">RUST</div></div>
 <div class="pix" style="left:300px;top:760px;width:24px;height:190px;z-index:3">{blk(POST)}</div>
 <div class="pix" style="left:900px;top:760px;width:24px;height:190px;z-index:3">{blk(POST)}</div>
 {''.join(f'<div class="pix" id="fsp{i}" style="left:0;top:0;width:50px;height:50px;z-index:6;opacity:0">{blk(SPARK)}</div>' for i in range(6))}
"""

Z4 = f"""
 <h1 id="h4a">It <span>records</span> real calls.</h1>
 <h1 id="h4b" style="opacity:0">Then it <span>compares.</span></h1>
 <div class="cd" id="rcd" style="left:60px;top:370px;width:700px;height:520px;z-index:4">
  <div id="rec" style="position:absolute;inset:0">
   <div id="dot" style="position:absolute;left:28px;top:24px;width:28px;height:28px;background:#aab3c8"></div>
   <div class="mono" style="position:absolute;left:72px;top:18px;font-size:32px;font-weight:800;color:{NAVY}">RECORD · ORIGINAL</div>
   <div style="position:absolute;left:28px;right:28px;top:70px;height:204px;overflow:hidden;border:3px solid {NAVY}">
    <div id="rows" data-layout-allow-overflow style="position:absolute;left:16px;top:6px;font:500 22px/30px 'JetBrains Mono';color:{SOFT};white-space:pre">{chr(10).join(f'call {k + 1:03d}   find_duplicates(…)   saved' for k in range(40))}</div></div>
   <div class="big" id="ctr" style="position:absolute;left:24px;top:296px;font-size:130px;color:{NAVY}">0</div>
   <div class="lbl" id="rl" style="left:28px;top:446px;color:{OR};opacity:0">REAL CALLS · RECORDED</div></div>
  <div id="cmp" style="position:absolute;inset:0;opacity:0">
   <div class="term" id="tr4" style="top:18px;left:24px;font-size:18px"></div>
   <div class="lbl" style="left:28px;top:70px;color:{NAVY}">ORIGINAL</div>
   <div class="lbl" id="rh" style="left:300px;top:70px;color:{OR}">RUST</div>
   {''.join(f'<div class="row" id="cr{k}" style="top:{114 + k * 52}px;opacity:0">call {k * 71 + 1:03d}<span style="position:absolute;left:260px">= </span><b>SAME</b></div>' for k in range(7))}</div></div>
 <svg style="position:absolute;left:0;top:0;width:1080px;height:998px;z-index:3;overflow:visible"><path id="wire" d="M 760 780 L 880 780 L 880 935" fill="none" stroke="{NAVY}" stroke-width="10" stroke-dasharray="300" stroke-dashoffset="300"/></svg>
 <div id="btn" class="pix" style="left:860px;top:902px;width:120px;height:48px;z-index:3;transform-origin:50% 100%">{blk(BTN)}</div>
 <div class="pix" id="vsw" style="left:900px;top:870px;width:42px;height:56px;z-index:6;opacity:0">{blk(SWEAT)}</div>
"""

Z5 = f"""
 <h1>If it passes, <span>swap it in.</span></h1>
 <div class="cd" style="left:60px;top:290px;width:960px;height:90px">
  <div class="term" id="tp" style="top:24px;font-size:26px;color:{GRN}"></div></div>
 <div class="lbl" style="left:424px;top:612px;color:{NAVY}">YOUR APP</div>
 <div class="blkx" id="bk0" style="left:340px;top:854px;width:600px;background:{NAVY}">app.py:main</div>
 <div class="blkx" id="bk1" style="left:380px;top:758px;width:520px;background:#4a5a8a">fuzzy.normalize</div>
 <div class="blkx" id="bk2" style="left:420px;top:662px;width:440px;background:#aab3c8;color:{NAVY}">find_duplicates · 99.9%</div>
 <div class="blkx" id="bk3" style="left:420px;top:662px;width:440px;background:{OR};opacity:0">find_duplicates · RUST</div>
 <div class="pix" style="left:60px;top:918px;width:120px;height:48px;z-index:3">{blk(SPRING)}</div>
 <div class="pix" id="sw5" style="left:330px;top:700px;width:42px;height:56px;z-index:6;opacity:0">{blk(SWEAT)}</div>
"""

Z6 = f"""
 <h1 id="h6a">A much <span>quicker</span> app.</h1>
 <h1 id="h6b" style="opacity:0">Only the part <span>that matters.</span></h1>
 <div class="beams" id="beams" style="z-index:0"></div>
 <div class="cd" style="left:60px;top:300px;width:960px;height:470px;z-index:3">
  <div class="lbl" style="left:34px;top:24px">python app.py · END TO END</div>
  <div class="lbl" style="left:34px;top:78px;color:{NAVY}">PYTHON</div>
  <div class="big" id="jn" style="position:absolute;left:30px;top:110px;font-size:104px;color:{NAVY};opacity:0">5.05 s</div>
  <div class="track" style="top:222px"><div class="fill" id="jb" style="background:{NAVY}"></div></div>
  <div class="lbl" style="left:34px;top:282px;color:{OR}">RUST</div>
  <div class="big" id="rn" style="position:absolute;left:30px;top:314px;font-size:104px;color:{OR};opacity:0">49 ms</div>
  <div class="track" style="top:426px"><div class="fill" id="rb" style="background:{OR};width:{880 * 0.049 / 5.05:.1f}px;min-width:8px"></div></div></div>
 <div style="position:absolute;left:60px;top:796px;z-index:4"><div class="chip" id="one" style="position:relative;background:#fffaf0;color:{NAVY};font-size:30px;padding:8px 20px;opacity:0">1 FUNCTION · 99.9% OF THE TIME</div></div>
 {''.join(f'<div class="pix" id="ss{i}" style="left:0;top:0;width:50px;height:50px;z-index:6;opacity:0">{blk(STAR)}</div>' for i in range(6))}
"""

Z7 = f"""
 <div class="cd" style="left:430px;top:160px;width:220px;height:220px;background:#1a1d24 url(img/logo.png) center/cover"></div>
 <div class="ctr" style="top:430px"><div class="cloudbox" id="fo" style="font-size:92px;line-height:1;padding:24px 46px 8px;opacity:0">free · <span id="os" style="color:{OR};opacity:0">open source</span></div></div>
 <div class="ctr" id="sg" style="top:600px;font:400 84px/1 'Jersey 15';color:{NAVY};text-shadow:0 5px #fff;opacity:0">the full setup guide</div>
 <div class="ctr" id="pp" style="top:682px;font:400 64px/1 'Jersey 15';color:{NAVY};text-shadow:0 5px #fff;opacity:0">+ the prompt</div>
 <div class="ctr" id="dsc" style="top:768px;font:700 40px 'JetBrains Mono';color:{NAVY};opacity:0">check the description ↓</div>
 {''.join(f'<div class="pix" id="cs{i}" style="left:0;top:0;width:50px;height:50px;z-index:6;opacity:0">{blk(STAR)}</div>' for i in range(5))}
 <div id="book" class="pix" style="left:0;top:0;width:120px;height:84px;z-index:29;opacity:0">{blk(BOOK)}</div>
"""

SCENES = f"""
<div class="scn" id="lvl">
 <div class="mood slate" id="mSlate" data-depth="0" data-fixy="1" style="opacity:1;width:1300px;height:1100px"></div>
 <div class="mood bp" id="mBp" data-depth="0" data-fixy="1" style="width:1300px;height:1100px"></div>
 <div class="mood gold" id="mGold" data-depth="0" data-fixy="1" style="width:1300px;height:1100px"></div>
 {scenery()}
 {zone(1, Z1)}{zone(2, Z2)}{zone(3, Z3)}{zone(4, Z4)}{zone(5, Z5)}{zone(6, Z6)}{zone(7, Z7)}
</div>
"""

JS = """const T = __T__;
const ZX = {1:0, 2:1300, 3:2600, 4:2600, 5:3900, 6:5200, 7:6500}, ZY = {4:998};
const wx = (z, x) => ZX[z] + x, wy = (z, y) => (ZY[z] || 0) + y;
const txt = (id, s) => { document.getElementById(id).textContent = s; };
tl.set(['#tnb', '#jb', '#rb'], {scaleX:0}, 0);
document.querySelectorAll('.pr .bar i').forEach(e => tl.set(e, {scaleX:0}, 0));
scene(0, '#lvl');
function pop(sel, t, s) { tl.fromTo(sel, {opacity:0, scale:s || 1.4}, {opacity:1, scale:1, duration:0.1, ease:S(3)}, t); }
function burstAt(ids, t, x, y, spread) { ids.forEach((id, i) => { const a = i / ids.length * 6.283 + 0.4, r = spread || 120;
  tl.set(id, {x:x, y:y, opacity:1, scale:0.6}, t);
  tl.to(id, {x:x + Math.cos(a) * r, y:y + Math.sin(a) * r * 0.7 - 40, scale:1, duration:0.24, ease:S(4)}, t);
  tl.to(id, {opacity:0, duration:0.08, ease:S(2)}, t + 0.3); }); }

// ═══ Z1 RACETRACK (0 - 5.1): he IS the Rust port. Python crawls the whole beat (4.91 s, the README's number) ═══
cam(0, 0, 0, 1, 0);                                           // both racers readable from frame 0 (judges' note)
ground(0, 950); tl.set('#g', {x:70, y:950}, 0); pose(0, 'crouch');
const pn = {v:0};
tl.fromTo(pn, {v:0}, {v:4.91, duration:4.91, ease:'none', onUpdate:() => txt('tn', pn.v.toFixed(2))}, 0);
tl.to('#tnb', {scaleX:1, duration:4.91, ease:'none'}, 0);
pose(0.033, 'dash');                                          // GO on frame 1: Rust is done before he says 'Claude' (42 ms)
tl.to('#g', {x:820, duration:0.1, ease:S(3)}, 0.033);
ghosts(0.05, [[200,950],[380,950],[560,950],[700,950]], 0.3);
speed(0.05, [810, 850, 890, 830], 120, 900);
tl.to('#tape', {rotation:70, duration:0.1, ease:S(3)}, 0.133);
pose(0.133, 'skid'); puffs(0.133, [[860,925],[960,925]]);
tl.set('#rt0', {opacity:0}, 0.133); tl.set('#rt1', {opacity:1}, 0.133); pop('#rdc', 0.133);

pose(0.3, 'idle'); pose(0.5, 'lookl'); blink(0.9); pose(1.0, 'lookl');                       // he looks back at Python still crawling
pose(1.3, 'idle'); blink(1.45); pose(1.55, 'idle');           // deadpan to camera
pose(1.66, 'crouch'); pose(1.72, 'jump'); tl.to('#g', {y:700, duration:0.06, ease:S(2)}, 1.72);
tl.to('#g', {y:950, duration:0.06, ease:S(2)}, 1.78);
pose(1.84, 'crouch'); land(1.84); shake(1.84, 7, 4); puffs(1.84, [[760,925],[1000,925]]);   // '116'
mood(1.84, '#mSlate', 0, 0);                                  // the overcast lifts
tl.to('#la', {opacity:0.35, duration:0.01}, 1.84); tl.to('#rdone', {opacity:0.35, duration:0.01}, 1.84);
tl.fromTo('#x116', {opacity:0, scale:1.6}, {opacity:1, scale:1, duration:0.1, ease:S(3)}, 1.84);
pose(2.0, 'up'); pose(2.4, 'idle');
pose(3.04, 'pointup'); tl.fromTo('#fs', {opacity:0, scaleY:0.3}, {opacity:1, scaleY:1, duration:0.1, ease:S(3)}, 3.04);   // 'faster'
tl.to(['#x116', '#fs'], {opacity:0, duration:0.08, ease:S(2)}, 3.84);
tl.to(['#la', '#rdone'], {opacity:1, duration:0.01}, 3.84);
pose(3.84, 'lookl');
walk(4.0, 4.3); moveX(4.0, 0.3, 560, 5);                       // to the seam, centre
pose(4.36, 'lookdn'); cam(4.36, 160, 260, 1.35, 0.2);          // he kneels and looks down at Chase
pose(4.64, 'pointdn');                                         // 'yours'
tl.fromTo('#pdn', {opacity:0, scale:1.3}, {opacity:1, scale:1, duration:0.1, ease:S(3)}, 4.91);   // Python finally done

// ═══ Z2 REPO PLAZA (5.1 - 9.33): catch the logo, pull the lever, the real page rises; the lens finds the stars ═══
pose(5.1, 'run'); tl.to('#g', {x:wx(2, 120), duration:0.3, ease:S(6)}, 5.1);
cam(5.1, 1300, 0, 1, 0.3);
ghosts(5.12, [[700,950],[900,950],[1100,950],[1300,950]], 0.25);
pose(5.4, 'hold'); land(5.4);
tl.fromTo('#lg', {y:-900}, {y:0, duration:0.12, ease:S(4)}, 5.4);
tl.to('#g', {y:958, duration:0.03}, 5.52); tl.to('#g', {y:950, duration:0.08, ease:S(2)}, 5.55);
pop('#nm', 5.52, 0.6); tl.fromTo('#tag', {opacity:0, y:14}, {opacity:1, y:0, duration:0.1, ease:S(3)}, 6.0);
tl.set('#gh', {y:420}, 0);                                     // the repo page waits behind the hill
pose(6.2, 'idle'); tl.to('#lg', {x:-90, y:40, rotation:-8, duration:0.1, ease:S(2)}, 6.2);   // sets the logo down
walk(6.24, 6.48); moveX(6.24, 0.24, wx(2, 290), 4);
pose(6.56, 'strain'); tl.set('#lvr', {opacity:0}, 6.56); tl.set('#lvr2', {opacity:1}, 6.56);  // 'gotten over': lever
tl.to('#gh', {y:0, duration:0.3, ease:S(6)}, 6.56);
pose(6.8, 'lookur');
tl.fromTo('#lensw', {opacity:0, scale:0.4}, {opacity:1, scale:1, duration:0.12, ease:S(3)}, 6.96);   // '3,000': the lens
tl.fromTo('#hl', {opacity:0, scale:1.4}, {opacity:1, scale:1, duration:0.1, ease:S(3)}, 6.96);
pose(6.96, 'pointup');
burstAt(['#gs0', '#gs1', '#gs2'], 7.68, 860, 420, 150); pose(7.68, 'up');          // 'stars'
tl.fromTo('#st', {opacity:0, y:14}, {opacity:1, y:0, duration:0.12, ease:S(3)}, 7.72);
pose(8.0, 'idle'); blink(8.4);
tl.set('#st', {backgroundColor:'#e8531e', color:'#fff'}, 8.88);                      // 'days'
pose(8.88, 'wide'); pose(9.1, 'idle');

// ═══ Z3 PROFILER WORKBENCH (9.33 - 14.37): blueprint sky; rows stamp in; he jumps to the slowest row; off-screen forge ═══
pose(9.333333, 'dash'); tl.to('#g', {x:wx(3, 40), duration:0.24, ease:S(5)}, 9.333333);
cam(9.333333, 2600, 0, 1, 0.26); mood(9.333333, '#mBp', 1, 0.2);
ghosts(9.35, [[2000,950],[2200,950],[2400,950],[2550,950]], 0.25);
pose(9.6, 'skid'); puffs(9.6, [[2640,925],[2720,925]]);
pose(9.76, 'idle');
for (let k = 0; k < 4; k++) {
  tl.fromTo('#pr' + k, {opacity:0, x:-14}, {opacity:1, x:0, duration:0.08, ease:S(2)}, 9.92 + k * 0.06);
  const b = document.getElementById('pb' + k); tl.to(b, {scaleX:+b.dataset.pct, duration:0.3, ease:S(6)}, 9.98 + k * 0.06); }
pose(10.08, 'crouch'); hop(10.16, wx(3, 10), 500, 420); ground(10.16, 500);           // up onto the ledge
tl.set('#ph', {opacity:1}, 10.32); tl.set('#pb0', {backgroundColor:'#e8531e'}, 10.32); tl.set('#pv0', {color:'#3a9d5d'}, 10.32);
pose(10.4, 'point'); burstAt(['#fsp0', '#fsp1', '#fsp2'], 10.34, 250, 430, 70);           // 'slowest'
cam(11.44, 2610, 180, 1.3, 0.22);                                                        // lean in on row 1
pose(11.68, 'lookr'); blink(12.1); pose(12.2, 'lookr');
cam(12.44, 2600, 0, 1, 0.18);
pose(12.64, 'jump'); tl.to('#g', {y:420, duration:0.08, ease:S(2)}, 12.64);              // 'and': he dives behind the console
tl.to('#g', {x:wx(3, 520), y:600, duration:0.1, ease:S(3)}, 12.72); tl.set('#g', {opacity:0}, 12.8);
[12.84, 13.08, 13.32, 13.56].forEach((t, i) => { tl.set('#pc', {x:(i % 2 ? -6 : 6), rotation:(i % 2 ? -0.6 : 0.6)}, t); tl.set('#pc', {x:0, rotation:0}, t + 0.07); });
burstAt(['#fsp3', '#fsp4', '#fsp5'], 12.9, 200, 520, 120); burstAt(['#fsp0', '#fsp1', '#fsp2'], 13.3, 1030, 480, 120);
typeInto('tc', T.claude, 12.8, 0.85);
ground(13.78, 290); tl.set('#g', {x:wx(3, 700), y:420, opacity:1}, 13.78); pose(13.78, 'jump');      // BOOM: out over the top
tl.to('#g', {y:290, duration:0.06, ease:S(2)}, 13.78);
pose(13.84, 'up'); land(13.84);
tl.fromTo('#rz', {opacity:0, scale:1.6}, {opacity:1, scale:1, duration:0.1, ease:S(3)}, 13.84);     // 'Rust'
typeInto('tk', T.rust, 13.84, 0.4);
pose(14.08, 'jump'); tl.to('#g', {x:wx(3, 820), y:950, duration:0.14, ease:S(4)}, 14.08); ground(14.08, 950);
pose(14.22, 'idle');
tl.to('#hatch', {scaleY:-1, duration:0.04, ease:S(2)}, 14.24); tl.set('#hatchfl', {opacity:0}, 14.24);   // the hatch opens
pose(14.27, 'wide');

// ═══ Z4 UNDERGROUND VAULT (14.37 - 18.9): drop, stomp record, counter, compares, big guide ═══
cam(14.366667, 2600, 998, 1, 0.26, 'power2.in'); mood(14.366667, '#mBp', 0, 0);
pose(14.37, 'jump'); tl.to('#g', {x:wx(4, 860), y:1900, duration:0.26, ease:S(5)}, 14.37); ground(14.37, 1948);
tl.to('#g', {y:wy(4, 902) + 0.001, duration:0.12, ease:S(3)}, 14.66);
pose(14.80, 'crouch'); land(14.80);                                   // 'records': stomp
tl.to('#btn', {scaleY:0.45, duration:0.03}, 14.80); tl.set('#dot', {backgroundColor:'#e5484d'}, 14.80);
tl.to('#wire', {strokeDashoffset:0, duration:0.16, ease:S(5)}, 14.80);
tl.to('#rows', {y:-33 * 30, duration:2.4, ease:S(33)}, 14.80);
const rc = {v:0};
tl.fromTo(rc, {v:0}, {v:500, duration:0.32, ease:'none', immediateRender:false, onUpdate:() => txt('ctr', Math.floor(rc.v))}, 14.80);
tl.fromTo('#ctr', {scale:1.25}, {scale:1, duration:0.12, ease:S(3)}, 15.12);            // '500'
tl.to('#dot', {opacity:0.3, duration:0.01, repeat:5, yoyo:true, repeatDelay:0.25}, 15.0);
pose(15.0, 'idle');
tl.fromTo('#rl', {opacity:0, y:10}, {opacity:1, y:0, duration:0.1, ease:S(3)}, 15.84);  // 'calls'
hop(15.84, wx(4, 820), wy(4, 950), wy(4, 860)); ground(15.84, wy(4, 950)); tl.to('#btn', {scaleY:1, duration:0.06, ease:S(2)}, 15.84);
tl.set('#vsw', {opacity:1, y:0}, 16.1); tl.to('#vsw', {y:30, opacity:0, duration:0.2, ease:S(3)}, 16.1); pose(16.1, 'shut'); pose(16.2, 'idle');
pose(16.2, 'crouch'); hop(16.26, wx(4, 520), wy(4, 370), wy(4, 300)); ground(16.26, wy(4, 370));   // up on the console's roof
pose(16.6, 'lookdn'); blink(17.0); pose(17.1, 'lookdn');
pose(17.36, 'bladeup'); pose(17.44, 'chop');                                              // 'compares': chop the corner
tl.to('#rcd', {scaleX:0, duration:0.05, ease:S(2)}, 17.44);
tl.set('#rec', {opacity:0}, 17.49); tl.set('#cmp', {opacity:1}, 17.49);
tl.to('#rcd', {scaleX:1, duration:0.05, ease:S(2)}, 17.49);
tl.set('#h4a', {opacity:0}, 17.44); tl.set('#h4b', {opacity:1}, 17.44);
typeInto('tr4', T.replay, 17.5, 0.5);
for (let k = 0; k < 7; k++) tl.fromTo('#cr' + k, {opacity:0, x:-10}, {opacity:1, x:0, duration:0.06, ease:S(2)}, 17.52 + k * 0.12);
pose(17.6, 'idle');
tl.set('#g', {opacity:0}, 18.16);                                                          // 'Rust': the BIG guide pops up
big(18.16, 'up-happy'); tl.fromTo('#G', {x:wx(4, 700), y:wy(4, 1180)}, {x:wx(4, 700), y:wy(4, 998), duration:0.1, ease:S(3), immediateRender:false}, 18.16);
tl.fromTo('#rh', {scale:1.4}, {scale:1, duration:0.1, ease:S(3)}, 18.16);
big(18.48, 'idle-side'); big(18.7, 'idle-shut'); big(18.76, 'idle-side');
tl.to('#G', {y:wy(4, 1200), duration:0.08, ease:S(2)}, 18.8); bigoff(18.9);

// ═══ Z5 APP TOWER (18.9 - 21.73): spring back up to daylight; the slow block won't budge; then the kick ═══
cam(18.9, 3900, 0, 1, 0.26, 'power3.out'); mood(18.9, '#mGold', 0.0, 0);
tl.set('#g', {opacity:1, x:wx(5, 80), y:1200}, 18.9); ground(18.9, 950); pose(18.9, 'up');
tl.to('#g', {y:600, duration:0.14, ease:S(4)}, 18.92); tl.to('#g', {x:wx(5, 200), y:950, duration:0.14, ease:S(4)}, 19.06);
pose(19.2, 'crouch'); land(19.2); puffs(19.2, [[wx(5,190),925],[wx(5,330),925]]);
typeInto('tp', T.pass, 19.2, 0.38);                                                        // 'passes'
pose(19.3, 'jump'); tl.to('#g', {x:wx(5, 220), y:662, duration:0.1, ease:S(3)}, 19.3); ground(19.3, 758);
tl.to('#g', {y:758, duration:0.04}, 19.4);
pose(19.42, 'strain'); tl.to('#bk2', {x:8, duration:0.06, ease:S(2)}, 19.44); tl.to('#bk2', {x:0, duration:0.06, ease:S(2)}, 19.56);
tl.set('#sw5', {opacity:1, y:0}, 19.46); tl.to('#sw5', {y:-30, opacity:0, duration:0.2, ease:S(3)}, 19.46);
pose(19.62, 'crouch');
pose(19.72, 'jump'); tl.to('#g', {y:600, duration:0.1, ease:S(3)}, 19.72);
pose(19.84, 'kick'); shake(19.84, 6, 4);                                                  // 'swaps': THE KICK
tl.to('#bk2', {x:900, y:-160, rotation:24, duration:0.3, ease:S(6)}, 19.84); tl.set('#bk2', {opacity:0}, 20.14);
tl.to('#g', {y:758, duration:0.12, ease:S(3)}, 19.92); pose(20.04, 'idle');
tl.set('#bk3', {opacity:1}, 20.2); tl.fromTo('#bk3', {y:-760}, {y:0, duration:0.2, ease:S(5)}, 20.2);
tl.to('#bk3', {scaleY:0.86, duration:0.03}, 20.4); tl.to('#bk3', {scaleY:1, duration:0.06, ease:S(2)}, 20.43);   // 'Rust'
puffs(20.4, [[wx(5,430),740],[wx(5,850),740]]);
pose(20.6, 'crouch'); hop(20.68, wx(5, 540), 662, 560); ground(20.68, 662);                 // on top of the new block
pose(21.12, 'up'); pose(21.5, 'idle');
tl.set(['#bk0', '#bk1'], {borderColor:'#e8531e'}, 21.12); tl.set(['#bk0', '#bk1'], {borderColor:'#1d2b53'}, 21.3);

// ═══ Z6 SPEED SUMMIT (21.73 - 26.1): Python drags again (callback); ground-pound; 49 ms; the big guide on 'portions' ═══
cam(21.733333, 5200, 0, 1, 0.24); ground(21.733333, 950);
pose(21.74, 'jump'); tl.to('#g', {x:wx(6, 820), y:700, duration:0.12, ease:S(3)}, 21.74); tl.to('#g', {y:950, duration:0.12, ease:S(3)}, 21.86);
pose(21.98, 'idle'); land(21.98);
tl.fromTo('#jn', {opacity:0, y:14}, {opacity:1, y:0, duration:0.12, ease:S(3)}, 22.0);
tl.to('#jb', {scaleX:1, duration:0.5, ease:'power1.in'}, 22.0);
pose(22.16, 'lookl'); pose(22.36, 'crouch');
pose(22.44, 'jump'); tl.to('#g', {y:720, duration:0.12, ease:S(3)}, 22.44); tl.to('#g', {y:950, duration:0.12, ease:S(3)}, 22.6);
pose(22.72, 'crouch'); land(22.72); puffs(22.72, [[wx(6,800),925],[wx(6,1020),925]]);   // 'quicker'
mood(22.72, '#mGold', 1, 0); tl.fromTo('#beams', {opacity:0}, {opacity:1, duration:0.1, ease:S(2)}, 22.72);
tl.fromTo('#rn', {opacity:0, scale:1.5}, {opacity:1, scale:1, duration:0.1, ease:S(3)}, 22.72);
tl.fromTo('#rb', {scaleX:0}, {scaleX:1, duration:0.06, ease:S(2), immediateRender:false}, 22.72);
burstAt(['#ss0', '#ss1', '#ss2', '#ss3', '#ss4', '#ss5'], 22.74, 900, 820, 160);
pose(23.04, 'dash'); tl.to('#g', {x:wx(6, 120), duration:0.14, ease:S(4)}, 23.04);           // 'application': victory dash
ghosts(23.06, [[wx(6,700),950],[wx(6,520),950],[wx(6,360),950],[wx(6,220),950]], 0.25);
pose(23.2, 'skid'); pose(23.4, 'up'); pose(23.8, 'idle'); blink(24.5);
tl.fromTo('#one', {opacity:0, y:14}, {opacity:1, y:0, duration:0.12, ease:S(3)}, 24.08);      // 'only'
tl.set('#h6a', {opacity:0}, 25.2); tl.fromTo('#h6b', {opacity:0, y:16}, {opacity:1, y:0, duration:0.14, ease:S(3)}, 25.2);   // 'portions'
tl.set('#g', {opacity:0}, 25.2);
big(25.2, 'pointup-happy'); tl.fromTo('#G', {x:wx(6, 730), y:1180}, {x:wx(6, 730), y:998, duration:0.1, ease:S(3), immediateRender:false}, 25.2);
big(25.68, 'idle-n'); big(25.86, 'idle-shut'); big(25.92, 'idle-n');                         // 'matter': straight to camera
tl.to('#G', {y:1200, duration:0.08, ease:S(2)}, 26.0); bigoff(26.1);

// ═══ Z7 OVERLOOK CTA (26.1 - 31.67): free, open source; the book; kneel at the seam on 'description' ═══
cam(26.1, 6500, 0, 1, 0.22); mood(26.1, '#mGold', 0, 0.2);
tl.set('#g', {opacity:1, x:wx(7, 100), y:950}, 26.1); pose(26.1, 'dash');
tl.to('#g', {x:wx(7, 760), duration:0.16, ease:S(4)}, 26.12); pose(26.3, 'skid'); pose(26.42, 'idle');
tl.fromTo('#fo', {opacity:0, scale:0.7}, {opacity:1, scale:1, duration:0.12, ease:S(3)}, 26.32);   // 'free'
tl.fromTo('#os', {opacity:0}, {opacity:1, duration:0.08, ease:S(2)}, 26.72);                         // 'open'
burstAt(['#cs0', '#cs1', '#cs2', '#cs3', '#cs4'], 26.72, 540, 260, 170); pose(26.72, 'up'); pose(27.1, 'idle');
pose(27.6, 'lookl'); blink(28.0);
pose(28.24, 'hold');
const BX = 760 + 45, BY = 950 - 150 - 84;
tl.set('#book', {x:BX, y:BY - 80, opacity:1}, 28.5); tl.to('#book', {y:BY, duration:0.14, ease:S(3)}, 28.5);
tl.to('#g', {y:958, duration:0.03}, 28.64); tl.to('#g', {y:950, duration:0.08, ease:S(2)}, 28.67);
tl.fromTo('#sg', {opacity:0, y:14}, {opacity:1, y:0, duration:0.14, ease:S(3)}, 28.64);            // 'guide'
tl.fromTo('#pp', {opacity:0, y:14}, {opacity:1, y:0, duration:0.12, ease:S(3)}, 29.04);            // 'prompt'
tl.to('#g', {y:930, duration:0.06, ease:S(2)}, 29.1); tl.to('#g', {y:950, duration:0.06, ease:S(2)}, 29.16);
tl.to('#book', {y:BY - 20, duration:0.06, ease:S(2)}, 29.1); tl.to('#book', {y:BY, duration:0.06, ease:S(2)}, 29.16);
tl.to('#book', {x:330, y:866, duration:0.14, ease:S(3)}, 30.56); pose(30.56, 'idle');
walk(30.6, 30.78); moveX(30.6, 0.18, wx(7, 435), 4);
tl.fromTo('#dsc', {opacity:0, y:14}, {opacity:1, y:0, duration:0.2, ease:'power3.out'}, 30.8);     // 'description'
cam(30.8, 6570, 100, 1.12, 0.24);
pose(30.8, 'lookdn'); pose(31.28, 'pointdn'); blink(31.45); pose(31.55, 'pointdn');
"""
JS = JS.replace("__T__", json.dumps({"claude": L_CLAUDE, "rust": L_RUST, "replay": L_REPLAY, "pass": L_PASS}, ensure_ascii=False))

if __name__ == "__main__":
    main(sys.modules[__name__], sys.argv[1:])
