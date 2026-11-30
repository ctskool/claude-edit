"""sky+ (the side-scroller engine, default for new sky shorts since 2026-11-28): a layer over sky.py. It does not edit the
kit: it adds a camera, a screen-fixed HUD layer, a contact shadow, squash/stretch, an expressive big guide (2x-res grids
with eye expressions), clones, ghost trails, sky moods and weather, and a few new poses. A pilot's short.py does
    import plus; from plus import blk, svg, ...; plus.main(sys.modules[__name__], sys.argv[1:])
Spec additions (all optional): HUD (markup fixed to the screen, over the camera), BIG (list of (pose, expr) for the big
guide), CLONES (n, poses, px), GHOSTS (pose, n), SHADOW (True), PARALLAX (True).
JS helpers (pasted before the short's JS):
  cam(t, x, y, s, d, ease)   camera shows world point (x, y) at the top-left, at scale s (d=0: cut)
  shake(t, mag, n)           stepped screen shake on #shk         ground(t, y)  the surface the shadow sits on
  squash(t, sx, sy, d, ease) #g scale from his feet (origin 105px 0)   grow(t, s, d)  uniform
  big(t, id) / bigoff(t)     show the big guide's pose-expression `id` (e.g. 'idle-wide'), place #G with tl.set/to
  cpose(t, i, p)             clone i shows pose p (move #k<i> with tl.set/to)
  ghosts(t, pts, d)          after-images of #gh0.. at pts [[x,y],..], fading over d
  mood(t, sel, op, d)        fade a sky mood layer (.mood.<name>) in a scene
"""
import pathlib, re, sys
KIT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(KIT)); sys.path.insert(0, str(KIT.parent / "blueprint"))
import sky  # noqa: E402
from sky import blk, svg, main as _main, frames, peek  # noqa: E402,F401
import sprites  # noqa: E402
from sprites import PAL, POSES, PROPS  # noqa: E402

PAL.setdefault('W', '#ffffff')      # eye glint
PAL.setdefault('B', '#2b6fd6')      # sweat / water blue
PAL.setdefault('S', 'rgba(29,43,83,.28)')

# ── new poses at sprite scale (15 px a pixel), same body ──
NEW = {
 'strain': ['...##########...', '...##e####e##...', '...##########...', '...#############', '...##########...',
            '..##########....', '.#.#..#.#.......', '#.#..#.#........'],
 'skid':   ['....##########..', '....###e####e#..', '....###e####e#..', '..##############', '....##########..',
            '....##########..', '..#.#..#.#......', '.#.#..#.#.......'],
 'lookdn': ['..##########..', '..##########..', '##############', '..##e####e##..', '..##e####e##..',
            '..##########..', '...#.#..#.#...', '...#.#..#.#...'],
 'wave':   ['#.............', '#.............', '#.##########..', '#.##e####e##..', '#.##e####e##..',
            '#############.', '..##########..', '..##########..', '...#.#..#.#...', '...#.#..#.#...'],
 'sit':    ['..##########..', '..##e####e##..', '..##e####e##..', '##############', '..##########..',
            '..##.#..#.##..'],
 'wide':   ['..##e####e##..', '..##e####e##..', '..##e####e##..', '##############', '..##########..',
            '..##########..', '...#.#..#.#...', '...#.#..#.#...'],
 'shut':   ['..##########..', '..##########..', '..#eee##eee#..', '##############', '..##########..',
            '..##########..', '...#.#..#.#...', '...#.#..#.#...'],
 'flat':   ['..............', '..............', '..............', '..............', '..##########..',
            '##e###e##e####', '##############', '.#.#..#.#..#..'],          # flattened under a weight
 'dash':   ['......##########', '.....###e####e#.', '.....###e####e#.', '...#############', '#.....##########',
            '......##########', '..##........##..', '................'],
 'carry':  ['..##########..', '..##########..', '#.##e####e##.#', '#.##e####e##.#', '##############',
            '..##########..', '..##########..', '...#.#..#.#...', '...#.#..#.#...'],   # arms up holding a load on his head
}
POSES.update(NEW)

# small props
PROPS.update({
 'sweat': ['.B.', 'BBB', 'BBB', '.B.'],
 'bang': ['.rr.', '.rr.', '.rr.', '....', '.rr.'],
 'spark2': ['y.y.y', '.yyy.', 'yyyyy', '.yyy.', 'y.y.y'],
 'shadow': ['..SSSSSSSSSS..', 'SSSSSSSSSSSSSS'],
 'star': ['..y..', '.yyy.', 'yyyyy', '.yyy.', 'y...y'],
})


# ── the big guide: 2x-res grids, eyes redrawn per expression ──
def up2(rows):
    return [''.join(c * 2 for c in r) for r in rows for _ in (0, 1)]


def eye_boxes(g):
    cells = [(r, c) for r, row in enumerate(g) for c, ch in enumerate(row) if ch == 'e']
    if not cells: return []
    cols = sorted({c for _, c in cells}); groups, cur = [], [cols[0]]
    for c in cols[1:]:
        if c - cur[-1] > 1: groups.append(cur); cur = [c]
        else: cur.append(c)
    groups.append(cur); out = []
    for gcols in groups:
        rs = [r for r, c in cells if c in gcols]
        out.append((min(rs), max(rs), min(gcols), max(gcols)))
    return out


def express(rows, expr):
    """2x-res copy of a pose with eyes drawn for expr: n (normal + glint), wide, happy (^), shut (line), squint (> <),
    side (looking right), down, angry (brow)."""
    g = [list(r) for r in up2(rows)]
    boxes = eye_boxes(g)
    def put(r, c, ch):
        if 0 <= r < len(g) and 0 <= c < len(g[r]) and g[r][c] in '#e': g[r][c] = ch
    for k, (r0, r1, c0, c1) in enumerate(boxes):
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1): g[r][c] = '#'
        if expr in ('n', 'angry'):
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1): put(r, c, 'e')
            put(r0, c0, 'W')
            if expr == 'angry': put(r0 - 1, c0 + (1 if k == 0 else 0), 'e'); put(r0 - 2, c0 + (0 if k == 0 else 1), 'e')
        elif expr == 'wide':
            for r in range(r0 - 1, r1 + 2):
                for c in range(c0, c1 + 1): put(r, c, 'e')
            put(r0 - 1, c0, 'W'); put(r0, c0, 'W')
        elif expr == 'happy':       # ^
            m = (r0 + r1) // 2
            put(m - 1, c0, 'e'); put(m - 1, c1, 'e'); put(m - 2, c0, 'e'); put(m - 2, c1, 'e')
            put(m, c0 - 1, 'e'); put(m, c1 + 1, 'e')
        elif expr == 'shut':
            m = (r0 + r1) // 2 + 1
            for c in range(c0 - 1, c1 + 2): put(m, c, 'e')
        elif expr == 'squint':      # > on the left eye, < on the right
            m = (r0 + r1) // 2; d = 1 if k == 0 else -1; a, b = (c0, c1) if k == 0 else (c1, c0)
            put(m - 1, a, 'e'); put(m, b, 'e'); put(m + 1, a, 'e'); put(m - 1, a + d * 0, 'e')
        elif expr == 'side':
            for r in range(r0, r1 + 1):
                for c in range(c0 + 1, c1 + 2): put(r, c, 'e')
            put(r0, c0 + 1, 'W')
        elif expr == 'down':
            for r in range(r0 + 1, r1 + 2):
                for c in range(c0, c1 + 1): put(r, c, 'e')
    return [''.join(r) for r in g]


def bigsvg(pose, expr, px, ident):
    return svg(express(POSES[pose], expr), px, "bp", ident)


# ── markup, CSS and JS the layer adds ──
CSS = """
#shk,#cam{position:absolute;left:0;top:0;width:1080px;height:998px}
#cam{transform-origin:0 0}
#hud{position:absolute;left:0;top:0;width:1080px;height:998px;z-index:40;pointer-events:none}
#hud h1,#hud .cloudbox{position:absolute}
#G{position:absolute;left:0;top:0;width:0;height:0;z-index:45}
#G .bp{position:absolute;left:0;bottom:0;display:none}
#gsh{position:absolute;left:0;top:0;z-index:29;opacity:.9}
.kl{position:absolute;left:0;top:0;width:0;height:0;z-index:30}
.kl .kp{position:absolute;left:0;bottom:0;display:none}
.ghost{position:absolute;left:0;top:0;width:0;height:0;z-index:29;opacity:0}
.ghost svg{position:absolute;left:0;bottom:0}
.mood{position:absolute;inset:0;z-index:0;opacity:0;pointer-events:none}
.mood.storm{background:linear-gradient(180deg,#3d4a63 0 30%,#4a5875 30% 62%,#56678a 62% 82%,#64779c 82%)}
.mood.night{background:linear-gradient(180deg,#0e1530 0 30%,#16204a 30% 62%,#1e2c5e 62% 82%,#283a74 82%)}
.mood.sunset{background:linear-gradient(180deg,#5a3d8f 0 30%,#c4568a 30% 62%,#f08a5d 62% 82%,#ffc27a 82%)}
/* slate, bp and gold are translucent overlays on the sky bands, so a sky recolour (skies.py) carries them too */
.mood.gold{background:linear-gradient(180deg,transparent 0 28%,rgba(255,214,120,.28) 50%,rgba(255,200,95,.62) 78%,rgba(255,190,85,.78) 100%)}
.mood.slate{background:linear-gradient(180deg,rgba(72,80,98,.62) 0 30%,rgba(84,92,110,.55) 30% 62%,rgba(96,104,120,.48) 62% 82%,rgba(108,114,128,.42) 82%)}
.mood.bp{background:linear-gradient(rgba(255,255,255,.22) 0 3px,transparent 3px) 0 0/60px 60px,linear-gradient(90deg,rgba(255,255,255,.22) 0 3px,transparent 3px) 0 0/60px 60px,rgba(10,40,150,.2)}
.rain{position:absolute;left:0;top:-120px;width:100%;height:1240px;z-index:1;opacity:0;pointer-events:none;
 background-image:repeating-linear-gradient(180deg,transparent 0 40px,rgba(210,225,255,.85) 40px 64px,transparent 64px 120px);
 background-size:60px 120px;-webkit-mask-image:repeating-linear-gradient(90deg,#000 0 6px,transparent 6px 60px);mask-image:repeating-linear-gradient(90deg,#000 0 6px,transparent 6px 60px)}
.beams{position:absolute;inset:0;z-index:1;opacity:0;pointer-events:none;
 background:repeating-conic-gradient(from 0deg at 50% 110%,rgba(255,240,170,.38) 0 6deg,transparent 6deg 18deg)}
.sl{position:absolute;height:6px;background:#fff;opacity:0;z-index:28}
"""

JS = r"""
// ── sky+ helpers ──
const GR = {y: FL};
function ground(t, y) { tl.set(GR, {y: y}, t); }
function cam(t, x, y, s, d, ease) { s = s || 1;
  if (!d) tl.set('#cam', {x: -x * s, y: -y * s, scale: s, transformOrigin: '0 0'}, t);
  else tl.to('#cam', {x: -x * s, y: -y * s, scale: s, transformOrigin: '0 0', duration: d, ease: ease || 'power3.inOut'}, t); }
function shake(t, mag, n) { n = n || 5; for (let i = 0; i < n; i++) { const m = mag * (1 - i / n);
  tl.set('#shk', {x: (i % 2 ? -1 : 1) * m, y: (i % 3 - 1) * m * 0.6}, t + i / 30); } tl.set('#shk', {x: 0, y: 0}, t + n / 30); }
function squash(t, sx, sy, d, ease) { if (!d) tl.set('#g', {scaleX: sx, scaleY: sy, transformOrigin: '105px 0px'}, t);
  else tl.to('#g', {scaleX: sx, scaleY: sy, transformOrigin: '105px 0px', duration: d, ease: ease || S(3)}, t); }
function grow(t, s, d) { squash(t, s, s, d, S(Math.max(2, Math.round((d || 0) * 15)))); }
function land(t) { squash(t, 1.18, 0.78, 0); squash(t + 0.07, 0.92, 1.1, 0); squash(t + 0.14, 1, 1, 0); }
function big(t, id) { tl.set('#G .bp', {display: 'none'}, t); tl.set('#B-' + id, {display: 'block'}, t); tl.set('#G', {visibility: 'visible'}, t); }
function bigoff(t) { tl.set('#G', {visibility: 'hidden'}, t); }
function cpose(t, i, p) { tl.set('#k' + i + ' .kp', {display: 'none'}, t); tl.set('#k' + i + '-' + p, {display: 'block'}, t); }
function ghosts(t, pts, d) { pts.forEach((p, i) => { tl.set('#gh' + i, {x: p[0], y: p[1], opacity: 0.55 - i * 0.08}, t);
  tl.to('#gh' + i, {opacity: 0, duration: d || 0.25, ease: S(3)}, t + 0.03 * i); }); }
function mood(t, sel, op, d) { if (!d) tl.set(sel, {opacity: op}, t); else tl.to(sel, {opacity: op, duration: d, ease: S(Math.max(2, Math.round(d * 10)))}, t); }
function rain(t0, t1, sel) { tl.set(sel, {opacity: 1}, t0); tl.fromTo(sel, {y: 0}, {y: 120 * Math.round((t1 - t0) * 8), duration: t1 - t0, ease: 'steps(' + Math.round((t1 - t0) * 15) + ')', immediateRender: false}, t0); tl.set(sel, {opacity: 0}, t1); }
// full screen [Chase, 2026-11-30: "times where it makes sense to ... give it the full screen before going back to the split"]:
// from t0 to t1 the stage takes the whole 1080 x 1920 frame (his face hidden under it, the sky bands stretch with it), and
// captions starting inside move to frame y capY (default 1520, charcoal's takeover chip; pass the y of a ground line or other
// clear band when the lower frame is busy). Both switches are hard cuts; aim the camera with cam() at t0 so the world fills
// 1920 px of height, and again at t1 for the split.
function full(t0, t1, capY) { tl.set('.top', {height: 1920}, t0); tl.set('.top', {height: 998}, t1);
  D.CAPS.forEach((c, i) => { if (c.t0 >= t0 - 0.01 && c.t0 < t1 - 0.01)
    tl.set('#c' + i, {xPercent: -50, yPercent: -50, x: 0, y: (capY || 1520) - 998}, c.t0); }); }
function speed(t, ys, x0, x1) { ys.forEach((y, i) => { const id = '#sl' + i; tl.set(id, {y: y, x: x0, width: 120 + i * 40, opacity: 0.9}, t);
  tl.to(id, {x: x1, opacity: 0, duration: 0.2, ease: S(4)}, t + i * 0.02); }); }
// the shadow follows him; parallax layers follow the camera (after every render, seek-safe)
const PAR = Array.from(document.querySelectorAll('[data-depth]'));
tl.eventCallback('onUpdate', () => {
  const sh = document.getElementById('gsh');
  if (sh) { const gx = gsap.getProperty('#g', 'x'), gy = gsap.getProperty('#g', 'y'), sx = gsap.getProperty('#g', 'scaleX');
    const air = Math.max(0, GR.y - gy), k = Math.max(0.35, 1 - air / 500);
    const g = document.getElementById('g'); const vis = g && getComputedStyle(g).visibility !== 'hidden' && +gsap.getProperty('#g', 'opacity') > 0.05;
    gsap.set(sh, {x: gx + 105 - 105 * k * sx, y: GR.y - 22, scaleX: k * sx, opacity: vis ? 0.9 * k : 0, transformOrigin: '0 0'}); }
  if (PAR.length) { const cs = gsap.getProperty('#cam', 'scaleX') || 1, cx = -gsap.getProperty('#cam', 'x') / cs, cy = -gsap.getProperty('#cam', 'y') / cs;
    PAR.forEach(e => { const k = 1 - +e.dataset.depth; gsap.set(e, {x: cx * k, y: e.dataset.fixy ? cy * k : 0}); }); }
});
"""


def stage_extra(spec):
    out = []
    if getattr(spec, "SHADOW", True):
        out.append(f'<div id="gsh">{svg(PROPS["shadow"], 15)}</div>')
    for i in range(16): out.append(f'<div class="sl" id="sl{i}"></div>')
    big = getattr(spec, "BIG", ())
    if big:
        px = getattr(spec, "BIGPX", 30)
        out.append('<div id="G" style="visibility:hidden">' + "".join(bigsvg(p, e, px, f'id="B-{p}-{e}"') for p, e in big) + '</div>')
    cl = getattr(spec, "CLONES", None)
    if cl:
        n, poses, px = cl
        for i in range(n):
            out.append(f'<div class="kl" id="k{i}">' + "".join(svg(POSES[p], px, "kp", f'id="k{i}-{p}"') for p in poses) + '</div>')
    gh = getattr(spec, "GHOSTS", None)
    if gh:
        pose, n = gh
        for i in range(n): out.append(f'<div class="ghost" id="gh{i}">{svg(POSES[pose], 15)}</div>')
    return "".join(out)


_page = sky.page


def page(spec):
    html = _page(spec)
    html = html.replace("<div class='top'>", "<div class='top'><div id='shk'><div id='cam'>", 1)
    hud = getattr(spec, "HUD", "")
    html = html.replace('</div><div class="cap" id="c0">', f'</div></div><div id="hud">{hud}</div></div><div class="cap" id="c0">', 1)
    return html


def prep(spec):
    spec.CSS = getattr(spec, "CSS", "") + CSS
    spec.STAGE = getattr(spec, "STAGE", "") + stage_extra(spec)
    spec.JS = JS + spec.JS
    if getattr(spec, "POSES", None) is None: spec.POSES = list(POSES)
    sky.page = page


def main(spec, argv):
    prep(spec)
    _main(spec, argv)
