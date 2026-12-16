// Build-time only. Emit plain markup and literal, seekable GSAP calls.
// Input times are frames in the current picture. All intervals are half open.
const fail = message => { throw new Error(message); };
function check(test, message) { if (!test) fail(message); }
const integer = Number.isSafeInteger;
const round = t => Math.round(t * 1e7) / 1e7;
const idOK = s => typeof s === "string" && /^[a-zA-Z][a-zA-Z0-9_-]*$/.test(s);
const text = s => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll('"', "&quot;");
const literal = v => JSON.stringify(v, (_, x) => {
  check(!["function","undefined","symbol"].includes(typeof x) && (typeof x !== "number" || Number.isFinite(x)),
        "Use finite literal values or supply custom timeline code");
  return x;
}).replaceAll("<","\\u003c");
const token = w => String(w).normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}+#$%]/gu,"");
const wordText = w => Array.isArray(w) ? w[0] : w.text;
const wordTime = (w, end) => Array.isArray(w) ? w[end ? 2 : 1] : w[end ? "end" : "start"];

export function cubic([a,b,c,d], t) {
  const s = 1-t;
  return a.map((x,i) => s**3*x + 3*s*s*t*b[i] + 3*s*t*t*c[i] + t**3*d[i]);
}

// Project any source-space point or measured rectangle into a placed image.
// The author chooses the framing. Nothing moves or crops the original.
export function registration(source, viewport, fit, align = [.5,.5]) {
  const [w,h] = source, [x,y,width,height] = viewport;
  check([w,h,x,y,width,height,...align].every(Number.isFinite) && Math.min(w,h,width,height)>0 &&
        align.length===2 && align.every(v=>v>=0 && v<=1) && ["cover","contain"].includes(fit),
        "invalid plate geometry");
  const scale = (fit==="cover" ? Math.max : Math.min)(width/w,height/h);
  const left=x+(width-w*scale)*align[0], top=y+(height-h*scale)*align[1];
  const point = ([a,b]) => [round(left+a*scale),round(top+b*scale)];
  const box = ([a,b,c,d]) => [...point([a,b]),round(c*scale),round(d*scale)];
  return {point,box,image:box([0,0,w,h]),scale};
}

// A layer is an arbitrary piece of DOM, with no visual defaults or prescribed motion.
export function layer(key, options = {}) {
  const ops = [];
  return {
    spec: { ...options, key, ops },
    set(at, values) { ops.push({ at, values }); return this; },
    move(at, frames, from, to, ease) { ops.push({ at, frames, from, to, ease }); return this; },
    follow(at, frames, path) { ops.push({ at, frames, path }); return this; },
    track(at, frames, sample) {
      check(typeof sample === "function" && integer(frames) && frames > 0, key + ": expected a sampled motion function and positive duration");
      ops.push({ at, frames, sample }); return this;
    },
    copy(at, hold = 30, options = {}) {
      check(typeof options === "object" && typeof this.spec.label==="string","copy needs a label");
      return this.watch(at,hold,{...options,copy:this.spec.label});
    },
    watch(at, hold, options = {}) { ops.push({ ...options, at, hold }); return this; },
  };
}

export function compose({id, start, end, fps = 30, words = [], beat, layers, engine = "short",
                         total = Infinity, origin = 0, reserve = 0, raw = "", events = [], full = false, style = ""}) {
  const kit = engine === "short";
  const long = engine === "long";
  const snap = t => {
    check(Number.isFinite(t) && t >= 0, id + ": invalid time " + t);
    const v = t*fps;
    if (engine === "sky" && Math.abs(v-Math.round(v)) < .01) return Math.round(v);
    return Math.max(0, kit ? Math.ceil((t-.004)*fps-1e-6) : Math.ceil(v-1e-4));
  };
  check(idOK(id) && integer(fps) && fps > 0 && ["short","sky","blueprint","long"].includes(engine),
        "Expected a stable scene id, engine and integer frame rate");
  const first = snap(start), limit = Math.min(total, snap(end)), owner = "scene." + id;
  // The stock chapter reel starts on the first whole picture frame.
  if (long) origin = first/fps;
  const seconds = f => round(long ? (f-first)/fps : f/fps - origin);
  check(first < limit && seconds(first) >= 0, id + ": empty or reversed window");
  const binds = {}, copies = [], probes = [], lines = [], items = new Map();
  const cues = new Map();
  function at(q) {
    if (integer(q)) return first + q;
    check(q && typeof q === "object", id + ": expected a local frame or cue");
    const {offset = 0, edge = "start"} = q;
    check([q.event!=null, q.frame!=null, q.word!=null || q.index!=null || q.source!=null].filter(Boolean).length<=1 &&
          !(edge==="end" && (q.frame!=null || q.event!=null)),id+": combine one anchor with an offset");
    check(integer(offset) && ["start","end"].includes(edge), id + ": invalid cue offset or edge");
    if (q.event != null) {
      const e = events.find(e => e.event_id === q.event);
      check(e, id + ": unknown plan event " + q.event);
      return snap(e.t) + offset;
    }
    if (q.edge === "end" && !q.word && q.index == null) return limit + offset;
    if (q.frame != null) {
      check(integer(q.frame), id + ": expected an absolute frame");
      return q.frame + offset;
    }
    const phrase = q.word?.trim().split(/\s+/).map(token);
    check((phrase?.length && phrase.every(Boolean)) || (!phrase && integer(q.index)), id + ": missing cue text");
    const hits = [];
    for (let i = 0; i < words.length; i++) {
      if (q.index != null && q.index !== i) continue;
      // Long-form words carry original raw transcript offsets. Shorts' i is NOT this identity.
      if (q.source != null && (!integer(q.source) || !Array.isArray(words[i]) || words[i][3] !== q.source)) continue;
      if (phrase && !phrase.every((s,j) => words[i+j] && token(wordText(words[i+j])) === s)) continue;
      const f = snap(wordTime(words[i], false));
      if (first <= f && f < limit) hits.push(i);
    }
    check(hits.length === 1, id + ": " + literal(q) + " matched " + hits.length +
          " words in this window. Check the cut and disambiguate with more words or a verified position");
    const i = hits[0], last = i + (phrase?.length ?? 1) - 1;
    check(snap(wordTime(words[last], false)) < limit, id + ": phrase crosses a scene boundary");
    cues.set(i, [q.word ?? wordText(words[i]), wordTime(words[i],false)]);
    return snap(wordTime(words[edge === "end" ? last : i], edge === "end")) + offset;
  }
  for (const entry of layers) {
    const l = entry.spec ?? entry;
    check(idOK(l.key) && !items.has(l.key), id + ": invalid or duplicate layer " + l.key);
    items.set(l.key, {...l, children: []});
  }
  const roots = [];
  const selector = key => {
    check(items.has(key), id + ": missing layer " + key);
    return "#" + id + "-" + key;
  };
  for (const l of items.values()) {
    if (l.parent == null) roots.push(l);
    else {
      const visited = new Set([l.key]);
      for (let p = l.parent; p != null; p = items.get(p).parent) {
        check(items.has(p) && !visited.has(p), id + ": missing or circular parent " + p);
        visited.add(p);
      }
      items.get(l.parent).children.push(l);
    }
  }
  function render(l) {
    const {box, style = "", html, label} = l;
    check(html == null || label == null, id + ": choose raw html or escaped label");
    if (box) check(box.length === 4 && box.every(Number.isFinite) && box[2]>0 && box[3]>0, id + ": invalid box");
    const place = box ? 'position:absolute;left:'+box[0]+'px;top:'+box[1]+'px;width:'+box[2]+'px;height:'+box[3]+'px;' : "";
    return '<div id="'+selector(l.key).slice(1)+'" style="'+text(place+style)+'">'+
           (label != null ? text(label) : html ?? "")+l.children.map(render).join("")+'</div>';
  }
  for (const l of items.values()) {
    const target = selector(l.key), sel = literal(target), tracks = new Map();
    function requireFrame(f) {
      check(integer(f) && f >= first && f < limit, target + ": frame " + f + " outside ["+first+","+limit+")");
    }
    function tween(a, b, from, to, ease) {
      requireFrame(a); requireFrame(b);
      const instant = a === b;
      check(to && typeof to === "object" && !Array.isArray(to) && Object.keys(to).length &&
            (instant || (from && typeof from==="object" && !Array.isArray(from) && typeof ease === "string" && ease.length)),
            target + ": specify states and an ease");
      for (const k of new Set([...Object.keys(from ?? {}), ...Object.keys(to)])) {
        check(!/^(delay|duration|repeat.*|ease|paused|yoyo|stagger|keyframes|startAt|on[A-Z].*|overwrite|immediateRender|scrollTrigger|__proto__)$/.test(k),
              target + ": use raw timeline for " + k);
        const spans = tracks.get(k) ?? [];
        check(!spans.some(([p,q]) => (a < q && p < b) || (a===p && b===q)),
              target + ": competing writes to " + k + " at " + a);
        spans.push([a,b]); tracks.set(k,spans);
      }
      const t = seconds(a);
      if (instant) lines.push("tl.set("+sel+","+literal(to)+","+(kit && t>0 ? "A("+t+")" : t)+");");
      else lines.push("tl.fromTo("+sel+","+literal(from)+","+literal({...to,duration:round((b-a)/fps),ease,immediateRender:false})+","+t+");");
    }
    for (const op of l.ops ?? []) {
      const f = at(op.at);
      requireFrame(f);
      if (op.hold != null) {
        const {hold, safe, avoid = [], event, expect, copy, lead = 0, why, change} = op;
        check(integer(hold) && hold > 0 && f+hold <= limit-reserve,
              target + ": needs " + hold + " frames from " + f + ", only " + (limit-reserve-f) + " before exit");
        check(!safe || (safe.length === 4 && safe.every(Number.isFinite) && safe[2]>0 && safe[3]>0), target + ": invalid safe box");
        check(why == null || (typeof why==="string" && why.trim()), target + ": explain the intentional exception");
        check(Array.isArray(avoid) && !avoid.includes(l.key), target + ": cannot avoid self");
        if (op.change) check(f > first, target + ": checking a change needs a preceding frame, use a presence check at the cut");
        if (event != null) {
          const e = events.find(e => e.event_id === event);
          check(kit && e && !Object.hasOwn(binds,event) && ["appear","change","present"].includes(expect),
                target + ": unknown, duplicate or incomplete event " + event);
          check(integer(lead) && lead >= 0 && f === snap(e.t)-lead, target + ": binding misses " + event + " at frame " + snap(e.t));
          check(hold>lead, target + ": hold ends before event");
          binds[event] = [owner,target,expect,copy ?? null,hold-lead,lead];
        }
        if (copy != null) {
          check(kit && typeof copy === "string" && copy.length, target + ": copy needs Short plan text");
          copies.push([beat,copy,owner,target,round(f/fps),...(op.extra ? [op.extra] : [])]);
        }
        const bounds = safe ?? (kit ? [0,0,1080,full ? 1920 : 960] : undefined);
        probes.push({target, beat, start:f, hold, safe:bounds, avoid:avoid.map(selector), why, change, label:l.label});
      } else if (op.values != null) tween(f,f,null,op.values);
      else {
        check(integer(op.frames) && op.frames > 0, target + ": give a positive duration in frames");
        const a = f-op.frames;
        requireFrame(a);
        if (op.sample != null || op.states != null) {
          if (op.states) check(op.states.length===op.frames+1, target + ": missing state samples");
          const value = i => op.states ? op.states[i] : op.sample(i/op.frames);
          let before = value(0);
          const keys = s => s && !Array.isArray(s) && typeof s==="object" ? Object.keys(s).sort() : [];
          const firstKeys = keys(before);
          check(firstKeys.length, target + ": expected sampled properties");
          for (let i=1; i<=op.frames; i++) {
            const next = value(i);
            check(literal(keys(next))===literal(firstKeys), target + ": inconsistent sampled properties");
            tween(a+i-1,a+i,before,next,"none");
            before = next;
          }
        } else if (op.path != null || op.samples != null) {
          if (Array.isArray(op.path)) check(op.path.length===4 && op.path.every(p=>Array.isArray(p) && p.length===2),
                                            target + ": give four [x,y] control points");
          if (op.samples) check(op.samples.length===op.frames+1, target + ": missing path samples");
          const sample = typeof op.path === "function" ? op.path : t => cubic(op.path,t);
          const point = i => {
            const [x,y] = op.samples ? op.samples[i] : sample(i/op.frames);
            check(Number.isFinite(x) && Number.isFinite(y), target + ": invalid path");
            return {x:round(x),y:round(y)};
          };
          let prev = point(0);
          for (let i=1; i<=op.frames; i++) {
            const next = point(i);
            tween(a+i-1,a+i,prev,next,"none");
            prev = next;
          }
        } else tween(a,f,op.from,op.to,op.ease);
      }
    }
  }
  const labels = [...items.values()].filter(l=>l.label!=null).map(l=>selector(l.key));
  // Keep a moved chapter's page byte-identical if its local picture did not change.
  // The player, the checks and the reel all see frame zero at the first retained frame.
  if (probes.length) {
    const record = {id,fps,origin:long ? 0 : origin,probes,labels};
    if (long) for (const p of probes) p.start -= first;
    lines.push("// ce-watch:"+Buffer.from(JSON.stringify(record)).toString("base64"));
  }
  let inner = roots.map(render).join("\n");
  if (!kit && !long) {
    const sel = literal("#"+id);
    inner = '<div id="'+id+'" style="position:absolute;inset:0;opacity:0;pointer-events:none">'+inner+'</div>';
    lines.unshift("tl.set("+sel+",{opacity:1},"+seconds(first)+");");
    lines.push("tl.set("+sel+",{opacity:0},"+seconds(limit)+");");
  }
  if (raw) lines.push(typeof raw === "function" ? raw({at:q=>seconds(at(q)),selector}) : raw);
  const html = kit ? '<div id="'+id+'" class="scene'+(full?" full":"")+'"'+(style ? ' style="'+text(style)+'"' : '')+'>'+inner+'</div>' : inner;
  return {id, html, js:lines.join("\n")+"\n", binds, copies, cues:[...cues.values()], window:["#"+id,start,end]};
}

// Use the chapter's current words and the kit's actual remapping, including pilot copies.
export function chapter(kit, id, start, end, layers, options = {}) {
  const {raw, ...sceneOptions} = options;
  const fps = kit.CFG.fps || 30, origin = kit.mapT(start);
  const reserve = sceneOptions.exit !== false && end < kit.END0-.001 ? Math.ceil(.26*fps) : 0;
  const total = Math.round(kit.mapT(kit.END0)*fps);
  const result = compose({engine:"long",id,start:origin,end:kit.mapT(end),total,fps,words:kit.W,layers,raw,reserve});
  // Keep the kit's cue report on its original clock. Refuse a non-invertible cut.
  for (const [phrase,time] of result.cues) {
    let after = time;
    for (const [t, delta] of kit.RETIME ?? []) {
      if (after > t+delta-1e-6) after -= delta;
      else break;
    }
    const original = kit.cue(phrase,after-1e-6);
    check(Math.abs(kit.mapT(original)-time)<.001, id+": ambiguous remapped cue "+phrase+" at "+time);
  }
  kit.scene(id,start,end,{...sceneOptions,html:result.html,tl:()=>result.js});
  return result;
}
