"""Prism — seekable split screen and full-height proof shots for Claude Edit V3.

Specs are local to work/<id>/v2/prism. A project snapshots the visual source
when it is created, so changing the kit cannot silently change an older edit.
"""
from __future__ import annotations
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import camera

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
KIT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "blueprint"))
import bp

RUNTIME = ("stage.js", "solid.js", "objects.js", "surfaces.js", "machines.js", "physical.js")
FONTS = (("Figtree", 400, "figtree-400"), ("Figtree", 700, "figtree-700"),
         ("Figtree Text", 500, "figtree-500"), ("Figtree Text", 600, "figtree-600"),
         ("JetBrains Mono", 500, "jetbrains-mono-latin-500-normal"),
         ("JetBrains Mono", 700, "jetbrains-mono-latin-700-normal"),
         ("JetBrains Mono", 800, "jetbrains-mono-latin-800-normal"))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, text):
    payload = text.encode("utf-8")
    if not path.is_file() or path.read_bytes() != payload:
        path.write_bytes(payload)


def pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", r"<\/")


def check_words(words, end):
    if not isinstance(words, list) or not words or not math.isfinite(end) or end <= 0:
        raise ValueError("Need a nonempty timed transcript and positive duration")
    last = -1
    for i, w in enumerate(words):
        a, b = w["start"], w["end"]
        if (not w["text"].strip() or not math.isfinite(a) or not math.isfinite(b)
                or a < max(last, 0) or b < a or a >= end or b > end + .15):
            raise ValueError(f"Check word {i} against the voice and duration: {w}")
        last = a


def chunks(words, stops=None, accents=(), breaks=()):
    """Inclusive end, optional selected word, optional second-line start.
    Every word index is a zero-based array position, even on a retake."""
    n = len(words)
    if stops is None:
        stops = []
        i = 0
        while i < n:
            j = i
            while j+1 < n and j-i < 4:
                if (words[j]["text"].endswith((".", "?", "!", ",", ":"))
                        or words[j+1]["start"]-words[j]["end"] > .28
                        or len(" ".join(w["text"] for w in words[i:j+2])) > 22):
                    break
                j += 1
            stops.append(j)
            i = j+1
    if not stops or stops[-1] != n-1 or list(stops) != sorted(set(stops)) or stops[0] < 0:
        raise ValueError(f"Caption stops must rise and finish at position {n-1}")
    for values in (stops, accents, breaks):
        if any(type(v) is not int or not 0 <= v < n for v in values):
            raise ValueError("Caption indices must be integer array positions")
    out, first = [], 0
    for last in stops:
        chosen = [j for j in accents if first <= j <= last]
        wrap = [j for j in breaks if first <= j <= last]
        if len(chosen) > 1 or len(wrap) > 1 or first in wrap:
            raise ValueError(f"One selection and one internal line break per clause ({first}..{last})")
        out.append(dict(start=first, end=last, select=next(iter(chosen), -1), wrap=next(iter(wrap), -1)))
        first = last+1
    return out


def camera_region(region):
    """The prepared crop may use a different even-pixel rounding from the raw cut."""
    if (not isinstance(region,list) or len(region)!=4
            or not all(type(v) is int and v>=0 and v%2==0 for v in region)):
        raise ValueError("Use four even pixel values [width, height, left, top] in the wide camera crop")
    w,h,x,y=region
    if w<160 or h<136 or w+x>1080 or y+h>800:
        raise ValueError("Use the region of the 1080 by 800 plate that matches face_half")
    return "crop="+":".join(map(str,region))


CAPTION_MODES = ("phrase", "phone", "reel", "reserve", "kinetic")


def caption_offsets(plan):
    """Return zero-based word indices. The JSON form only has string keys."""
    raw=plan.get("captionOffsets",{})
    if not isinstance(raw,dict) or any(not isinstance(k,str) or
            re.fullmatch(r"[1-9][0-9]*",k) is None or type(v) is not int for k,v in raw.items()):
        raise ValueError("Use captionOffsets with decimal word positions after 0 and whole frame offsets")
    return {int(k):v for k,v in raw.items()}


def validate_recipe(plan, words, end):
    """Fail early on a broken starter plan, before the camera render or extraction."""
    if not isinstance(plan,dict) or not isinstance(plan.get("scenes"),list) or not plan["scenes"]:
        raise ValueError("edit.json needs scenes in chronological order")
    if plan.get("captionMode","phrase") not in CAPTION_MODES or type(plan.get("handles",True)) is not bool:
        raise ValueError("Check captionMode and the true/false handles setting")
    check_words(words, end)
    from types import SimpleNamespace
    caption_plan(SimpleNamespace(STOPS=plan.get("stops"),ACCENTS=plan.get("accents",()),
                           BREAKS=plan.get("breaks",()),CAPTION_MODE=plan.get("captionMode","phrase"),
                           CAPTION_OFFSETS=caption_offsets(plan),END=end),words)
    layout = plan.get("full", ())
    if not isinstance(layout,(tuple,list)) or any(not isinstance(a,(tuple,list)) or len(a)!=2 for a in layout):
        raise ValueError("Use a list of [first frame, first excluded frame] for full")
    validate_beats(SimpleNamespace(BEATS=[0],FULL=layout,END=end))
    for table in ("images","clips"):
        if not isinstance(plan.get(table,{}),dict):
            raise ValueError(f"Use a dictionary for {table}")
        for key,item in plan.get(table,{}).items():
            name=item
            if table=="clips":
                if (not isinstance(item,(list,tuple)) or len(item)!=3 or type(item[1]) not in (int,float)
                      or not 1<=item[1]<=60 or type(item[2]) is not int or item[2]%2 or not 64<=item[2]<=3840):
                    raise ValueError(f"Use [local clip filename, fps, even width] for {key}")
                name=item[0]
            token=r"[\w.-]+" if table=="images" else r"[\w-]+"
            if (not isinstance(key,str) or not re.fullmatch(token,key) or not isinstance(name,str) or
                    not name or name in ('.','..') or any(c in name for c in ('\\','/',':')) or
                    table=="images" and Path(name).suffix.lower() not in ('.jpg','.jpeg','.webp','.png','.svg')):
                raise ValueError(f"Expected a local {table} filename and simple key at {key}")
    last = -1
    images = set(plan.get("images",{}))
    clips = set(plan.get("clips",{}))
    if images & clips:
        raise ValueError("Use separate keys for stills and clips")
    for i, shot in enumerate(plan["scenes"]):
        where = f"edit.json scene {i+1}"
        if not isinstance(shot,dict) or type(shot.get("frame")) is not int:
            raise ValueError(f"{where} needs a whole start frame")
        f = shot["frame"]
        if (not i and f!=0) or not last < f < round(end*30):
            raise ValueError(f"{where} starts outside the cut or out of order")
        last = f
        kind = shot.get("kind")
        if not isinstance(kind,str) or not kind.strip():
            raise ValueError(f"Set a kind on {where}")
        if shot.get("transition","cut") not in ("cut","push","scatter"):
            raise ValueError(f"Use cut, push or scatter at {where} or define your own transition in scenes.js")
        if "seconds" in shot and not (isinstance(shot["seconds"],(float,int)) and math.isfinite(shot["seconds"]) and shot["seconds"]>0):
            raise ValueError(f"Invalid transition duration at {where}")
        if "captionY" in shot:
            if kind!="timeline" or "output" not in shot or type(shot["captionY"]) not in (int,float) or not .06<=shot["captionY"]<=.94:
                raise ValueError(f"Use captionY from 0.06 to 0.94 on a timeline with an output clip at {where}")
            following=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            finish=following.get("frame") if isinstance(following,dict) else None
            if type(finish) is not int or finish-f<156:
                raise ValueError(f"Allow 5.2 seconds for the cut, graphics and caption detail at {where}")
        if kind=="speech" and not all(type(shot.get(k)) is int for k in ("first","last")):
            raise ValueError(f"Set first and last word indices at {where}")
        if kind=="speech" and not 0 <= shot["first"] <= shot["last"] < len(words):
            raise ValueError(f"Check speech range at {where}")
        if kind in {"terminal","note","count","compare","guide","handoff","swarm","pin","save","reveal"} and not (isinstance(shot.get("title"),str) and shot["title"].strip()):
            raise ValueError(f"Set a concise title at {where}")
        if kind in {"terminal","note"} and not isinstance(shot.get("body"),str):
            raise ValueError(f"Write the body at {where}")
        if "results" in shot:
            items=shot["results"]
            if kind!="terminal" or not isinstance(items,list) or not 1<=len(items)<=4:
                raise ValueError(f"Use one to four timed results on a terminal at {where}")
            def line_ok(v,limit):
                return isinstance(v,str) and bool(v.strip()) and v.isprintable() and len(v)<=limit
            if not line_ok(shot.get("title"),13) or not line_ok(shot.get("body"),28):
                raise ValueError(f"Use a short terminal heading (13 characters) and window label (28) at {where}")
            if "icon" in shot and not (isinstance(shot["icon"],str) and shot["icon"] in images):
                raise ValueError(f"Choose a still image for the terminal icon at {where}")
            if "focus" in shot:
                raise ValueError(f"Choose a typed focus line or timed responses for a terminal at {where}")
            edge=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            stop=edge.get("frame") if isinstance(edge,dict) else None
            if type(stop) is not int or stop<=f:
                raise ValueError(f"Check the shot after the terminal at {where}")
            ready=f
            if i and shot.get("transition","cut")!="cut":
                default=(.704 if shot.get("folds") is False else 1.09) if shot.get("transition")=="scatter" else .353
                ready+=math.ceil(min((stop-f)*.481,30*shot.get("seconds",default))-1e-7)
            for item in items:
                if not isinstance(item,dict) or set(item)!={"frame","text"} or not line_ok(item.get("text"),33):
                    raise ValueError(f"Give each result an integer frame and up to 33 printable characters at {where}")
                at=item["frame"]
                if type(at) is not int or not ready<=at<stop:
                    raise ValueError(f"Time results in order after the transition within the terminal at {where} (frames {ready} to {stop-1})")
                ready=at+1
        if "carryFan" in shot:
            if kind!="guide" or type(shot["carryFan"]) is not bool:
                raise ValueError(f"Use a boolean carryFan on a guide at {where}")
            if shot["carryFan"] and shot.get("focusCenter") is not True:
                raise ValueError(f"Keep the middle card in focus for carryFan at {where}")
        if "focusCenter" in shot:
            if kind!="guide" or type(shot["focusCenter"]) is not bool:
                raise ValueError(f"Use a boolean focusCenter on a guide at {where}")
        if kind=="guide" and (shot.get("focusCenter") or "landFrame" in shot):
            if not (shot.get("rush") and shot.get("reveals")):
                raise ValueError(f"Use a timed guide with rush and three reveals at {where}")
            following=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            until=following.get("frame") if isinstance(following,dict) else None
            if type(until) is not int or until<=f:
                raise ValueError(f"Check the end of the guide at {where}")
            ready=f
            if i and shot.get("transition","cut")!="cut":
                default=(.704 if shot.get("folds") is False else 1.09) if shot.get("transition")=="scatter" else .353
                ready+=math.ceil(min((until-f)*.481,30*shot.get("seconds",default))-1e-7)
            cue=shot.get("landFrame",f+.777*(until-f))
            if type(cue) not in (int,float) or cue-ready<33 or until-cue<19:
                raise ValueError(f"Allow 33 frames for the card reveal after the transition and 19 to read it at {where}")
        if "pockets" in shot and (kind!="guide" or type(shot["pockets"]) is not bool or not shot.get("rush")):
            raise ValueError(f"Use true or false pockets on a rush guide at {where}")
        if kind=="count" and not (type(shot.get("cols")) is int and type(shot.get("count")) is int
                and 2<=shot["cols"]<shot["count"]):
            raise ValueError(f"Provide a count and at least two columns and rows at {where}")
        if "finish" in shot and (kind not in ("laptop","save") or shot["finish"] not in ("graphite","alloy")):
            raise ValueError(f"Set finish to graphite or alloy on a laptop or save at {where}")
        if "folds" in shot and (shot.get("transition")!="scatter" or type(shot["folds"]) is not bool):
            raise ValueError(f"Set folds to true or false on a scatter transition at {where}")
        if "lock" in shot and (kind!="save" or type(shot["lock"]) is not bool):
            raise ValueError(f"Set lock to true or false on a save at {where}")
        def supplied(field):
            return isinstance(shot.get(field),str) and bool(shot[field].strip())
        if kind=="prompt":
            def single(field,limit):
                value=shot.get(field)
                if not supplied(field) or len(value)>limit or not value.isprintable():
                    raise ValueError(f"Use a single line of up to {limit} characters for {field} at {where}")
            single("title",22)
            single("excerpt",70)
            for name,size in (("sub",31),("file",36),("status",32)):
                if name in shot:single(name,size)
            if shot.get("action","drag") not in ("drag","fold","paste"):
                raise ValueError(f"Choose drag, fold or paste for the prompt at {where}")
            if shot.get("modifier","Ctrl") not in ("Ctrl","Cmd"):
                raise ValueError(f"Use Ctrl or Cmd for the paste shortcut at {where}")
            if "accent" in shot and not (supplied("accent") and re.fullmatch("#[0-9a-fA-F]{6}",shot["accent"])):
                raise ValueError(f"Use a six-digit hex accent at {where}")
            if "icon" in shot and (not supplied("icon") or shot["icon"] not in images or
                    Path(plan["images"][shot["icon"]]).suffix.lower() not in {".png",".svg",".webp"}):
                raise ValueError(f"Supply a transparent still for the app mark at {where}")
            if "body" in shot:
                if not supplied("body") or not shot["body"].strip().startswith(shot["excerpt"].strip()):
                    raise ValueError(f"Use the opening text of the actual prompt as the excerpt at {where}")
            if shot.get("transition","cut")!="cut":
                raise ValueError(f"Cut to the prompt so selection starts on a complete page at {where}")
            edge=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            finish=edge.get("frame") if isinstance(edge,dict) else None
            cue=shot.get("landFrame",f+35)
            if type(finish) is not int or type(cue) is not int or cue-f<21 or finish-cue<9:
                raise ValueError(f"Leave 21 frames before the prompt landing and nine frames after it at {where}")
        if "treatment" in shot and (kind!="badge" or shot["treatment"] not in ("raised","tile")):
            raise ValueError(f"Choose tile or raised on a badge at {where}")
        if kind=="badge":
            if (not supplied("icon") or shot["icon"] not in images or
                    Path(plan["images"][shot["icon"]]).suffix.lower() not in {".png",".svg",".webp"}):
                raise ValueError(f"Use a square transparent still as the badge icon at {where}")
            if not supplied("title") or len(shot["title"])>24:
                raise ValueError(f"Use a name of 1 to 24 characters on the badge at {where}")
            if "sub" in shot and (not supplied("sub") or len(shot["sub"])>34):
                raise ValueError(f"Use one short line (34 characters) under the badge at {where}")
            if "accent" in shot and not (supplied("accent") and re.fullmatch("#[0-9a-fA-F]{6}",shot["accent"])):
                raise ValueError(f"Use a six-digit hex accent for the badge at {where}")
            edge=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            final=edge.get("frame") if isinstance(edge,dict) else None
            if type(final) is not int or final<=f:
                raise ValueError(f"Check the end of the badge at {where}")
            ready=f
            if i and shot.get("transition","cut")!="cut":
                default=(.704 if shot.get("folds") is False else 1.09) if shot.get("transition")=="scatter" else .353
                ready+=math.ceil(min((final-f)*.481,30*shot.get("seconds",default))-1e-7)
            if final-ready<36:
                raise ValueError(f"Allow 1.2 seconds after the transition for a badge at {where}")
        if kind in ("total","scan","rank","bars","draft","fan","timeline","publish","spread","write"):
            if not supplied("title"):
                raise ValueError(f"Give {kind} a short title at {where}")
            def sequence(value,low,high):
                return isinstance(value,list) and low<=len(value)<=high
            def words_ok(v):
                return isinstance(v,str) and bool(v.strip())
            def plate(v):
                return words_ok(v) and v in images|clips
            def index(v,items):
                return type(v) is int and 0<=v<len(items)
            def nonnegative(v):
                return type(v) is int and 0<=v<=10**9
            def required(*fields):
                for field in fields:
                    if not supplied(field):
                        raise ValueError(f"Write {field} for {kind} at {where}")
            entries=shot.get("items")
            chosen=shot.get("chosen")
            if kind in ("total","rank","bars","fan","write"):
                lo,hi={"total":(2,4),"rank":(2,5),"bars":(2,8),"fan":(2,5),"write":(2,2)}[kind]
                if not sequence(entries,lo,hi) or not all(sequence(v,2,2) for v in entries):
                    raise ValueError(f"Use {lo} to {hi} pairs as items for {kind} at {where}")
            if kind in ("timeline","publish","spread","write") and not plate(shot.get("media")):
                raise ValueError(f"Supply a source media key for {kind} at {where}")
            if "icon" in shot and not (supplied("icon") and shot["icon"] in images):
                raise ValueError(f"Use a local still as icon at {where}")
            for name in ("label","outcome"):
                if name in shot and kind in ("publish","spread") and not supplied(name):
                    raise ValueError(f"Write a short {name} for {kind} at {where}")
            if kind=="total":
                if not all(words_ok(k) and k in images and nonnegative(v) for k,v in entries):
                    raise ValueError(f"Use [icon key, whole count] pairs at {where}")
            if kind=="scan":
                required("label","amount","result")
                cols=shot.get("cols",3)
                if not (type(cols) is int and 2<=cols<=5 and sequence(entries,cols,cols*5)
                        and all(words_ok(k) and k in images for k in entries) and index(chosen,entries)):
                    raise ValueError(f"Set 2 to 5 columns, 1 to 5 rows of local stills and a zero-based chosen index at {where}")
            if kind=="bars":
                def number(v):
                    # A maximum of six printed digits or decimal characters.
                    return (type(v) in (float,int) and 0<=v<=999999 and round(v,2)==v
                            and len(str(int(v)) if v==int(v) else str(v))<=6)
                def label(v):
                    return words_ok(v) and len(v.strip())<=20 and len(v.splitlines())==1
                if not all(label(k) and number(v) for k,v in entries):
                    raise ValueError(f"Use short bar labels and numbers from zero to 999999, up to two decimals and six characters at {where}")
                if len({k.strip().casefold() for k,_ in entries})!=len(entries):
                    raise ValueError(f"Use distinct bar labels at {where}")
                if not any(v>0 for k,v in entries):
                    raise ValueError(f"Include a positive value in the bar chart at {where}")
                if "limit" in shot and not (number(shot["limit"]) and shot["limit"]>=max(v for k,v in entries)):
                    raise ValueError(f"Set a bar limit at least as high as every value at {where}")
                if "chosen" in shot and not index(chosen,entries):
                    raise ValueError(f"Check the zero-based highlighted bar at {where}")
                if type(shot.get("values",True)) is not bool:
                    raise ValueError(f"Set values to true or false for bars at {where}")
                if "sub" in shot and not words_ok(shot["sub"]):
                    raise ValueError(f"Write a short bar chart source or date at {where}")
                if "unit" in shot:
                    raise ValueError(f"Put the shared unit in the bar chart title at {where}")
                edge=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
                final=edge.get("frame") if isinstance(edge,dict) else None
                if type(final) is not int or final<=f:
                    raise ValueError(f"Check the end of the bar chart at {where}")
                ready=f
                if i and shot.get("transition","cut")!="cut":
                    default=(.704 if shot.get("folds") is False else 1.09) if shot.get("transition")=="scatter" else .353
                    ready+=math.ceil(min((final-f)*.481,30*shot.get("seconds",default))-1e-7)
                if final-ready<54:
                    raise ValueError(f"Leave 1.8 seconds after the transition for the bar chart at {where}")
            if kind=="rank":
                if not all(words_ok(k) and nonnegative(v) for k,v in entries):
                    raise ValueError(f"Rank [label, whole count] pairs at {where}")
                if "limit" in shot and not (nonnegative(shot["limit"]) and shot["limit"]>=max(1,max(v for _,v in entries))):
                    raise ValueError(f"Set a positive limit covering every row at {where}")
                if "chosen" in shot and not index(chosen,entries):
                    raise ValueError(f"Check the zero-based chosen row at {where}")
                if "parts" in shot:
                    pieces=shot["parts"]
                    if (len(entries)>3 or not sequence(pieces,2,3) or shot.get("result")
                            or not all(sequence(pair,2,2) and words_ok(pair[0]) and nonnegative(pair[1])
                                       for pair in pieces)
                            or sum(pair[1] for pair in pieces)!=entries[shot.get("chosen",0)][1]):
                        raise ValueError(f"Use two or three parts that add up to the selected score on a short ranking at {where}")
                if "badges" in shot and (not sequence(shot["badges"],len(entries),len(entries)) or not all(map(plate,shot["badges"]))):
                    raise ValueError(f"Use one local badge per ranked item at {where}")
                if "unit" in shot and not isinstance(shot["unit"],str):
                    raise ValueError(f"Set unit as a short suffix at {where}")
            if "covers" in shot:
                covers=shot["covers"]
                if kind!="total" or not sequence(covers,len(entries),5) or not all(map(plate,covers)):
                    raise ValueError(f"Choose two to five preview covers for a total at {where}")
            if "comparison" in shot:
                ratio=shot["comparison"]
                if (kind!="scan" or not sequence(ratio,3,3) or not all(map(words_ok,ratio[:2]))
                        or type(ratio[2]) not in (int,float) or not math.isfinite(ratio[2]) or not 1<=ratio[2]<=10000):
                    raise ValueError(f"Use [baseline name, example name, multiple] for the scan at {where}")
            if kind=="draft":
                required("body","result")
                if not sequence(entries,2,3) or not all(map(words_ok,entries)) or not index(chosen,entries) or len(shot["body"].splitlines())>3:
                    raise ValueError(f"Use two or three drafts, chosen index, and up to three lines of text at {where}")
                if "examples" in shot:
                    sources=shot["examples"]
                    if not sequence(sources,1,3) or len(sources)!=len(shot["body"].splitlines()):
                        raise ValueError(f"Give one visual for each shot in the outline at {where}")
                    for sample in sources:
                        if not isinstance(sample,dict) or not plate(sample.get("media")):
                            raise ValueError(f"Choose an outline visual from the media at {where}")
                        sec=sample.get("trim",0)
                        crop=sample.get("crop",[0,0,1,1])
                        if (type(sec) not in (float,int) or not math.isfinite(sec) or sec<0 or not sequence(crop,4,4)
                                or not all(type(a) in (int,float) and 0<=a<=1 for a in crop)
                                or min(crop[2:])<=0 or crop[0]+crop[2]>1 or crop[1]+crop[3]>1):
                            raise ValueError(f"Check the trim and normalized x, y, width, height on the outline at {where}")
            if kind=="timeline":
                if "monitor" in shot and not plate(shot["monitor"]):
                    raise ValueError(f"Use an existing local monitor image or clip at {where}")
                if "command" in shot:
                    required("command","file","output","monitor")
                    if (not all(shot[k].isprintable() and len(shot[k])<=32 for k in ("command","file"))
                        or not plate(shot["output"])):
                        raise ValueError(f"Use short single-line command and file labels with an output clip at {where}")
                    following = plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {}
                    stop = following.get("frame",round(end*30)) if isinstance(following,dict) else None
                    if type(stop) is not int or not any(a<=f<b<stop for a,b in layout):
                        raise ValueError(f"Use fullUntil to show the recording, then cut to split during the edit at {where}")
                wave=shot.get("wave")
                if not sequence(wave,16,8192) or not all(type(x) in (int,float) and 0<=x<=1 for x in wave):
                    raise ValueError(f"Supply 16 to 8192 waveform samples in [0,1] at {where}")
                if "output" in shot or "steps" in shot:
                    steps=shot.get("steps")
                    if not plate(shot.get("output")) or not sequence(steps,3,3) or not all(map(words_ok,steps)):
                        raise ValueError(f"Use a local output and three editing steps at {where}")
            if kind=="fan":
                required("result")
                if not all(plate(k) and words_ok(v) for k,v in entries):
                    raise ValueError(f"Use [media key, short label] for every fan item at {where}")
                if "lead" in shot and not index(shot["lead"],entries):
                    raise ValueError(f"Check the zero-based lead index at {where}")
            if kind=="publish":
                required("icon","body","trigger","result","file")
                if shot["trigger"] not in shot["body"]:
                    raise ValueError(f"Include the trigger literally in the caption at {where}")
            if kind=="spread":
                marks,names=shot.get("icons"),shot.get("names")
                if not (sequence(marks,3,3) and sequence(names,3,3) and all(map(words_ok,names))
                        and all(words_ok(k) and k in images for k in marks)):
                    raise ValueError(f"Use three local icons and their three names at {where}")
            if kind=="write" and not all(words_ok(k) and words_ok(v) for k,v in entries):
                raise ValueError(f"Supply two [name, excerpt] pairs at {where}")
        if "matches" in shot:
            matches=shot["matches"]
            group=matches.get("indices") if isinstance(matches,dict) else None
            if (kind!="scan" or not sequence(group,1,len(entries)) or not words_ok(matches.get("topic"))
                    or not all(index(i,entries) for i in group) or chosen not in group or len(set(group))!=len(group)):
                raise ValueError(f"List the topic and its distinct matching cells including the chosen cell at {where}")
        if "rejoin" in shot and (kind!="extract" or type(shot["rejoin"]) is not bool):
            raise ValueError(f"Use a true or false rejoin only on extract shots at {where}")
        if shot.get("rejoin"):
            edge = plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            stop = edge.get("frame") if isinstance(edge,dict) else None
            if type(stop) is not int or stop-f<48:
                raise ValueError(f"Leave at least 1.6 seconds to lift and return the marked area at {where}")
        if "landOn" in shot:
            raise ValueError(f"Resolve landOn to landFrame in the story importer at {where}")
        if "landFrame" in shot:
            target = shot["landFrame"]
            later = plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            finish = later.get("frame") if isinstance(later,dict) else None
            if type(target) is not int or type(finish) is not int or not f<target<finish:
                raise ValueError(f"Choose a frame inside the shot for landFrame at {where}")
            beat = (target-f)/(finish-f)
            if kind=="fan":
                if finish-f<45 or not .30<=beat<=.72:
                    raise ValueError(f"Use landFrame 30–72% into a fan lasting at least 1.5 seconds at {where}")
            elif kind=="badge":
                if target-ready<10 or finish-target<18:
                    raise ValueError(f"Leave 10 frames after the transition before the badge cue and 18 after at {where}")
            elif kind=="prompt":
                pass  # The default and supplied cues have the same frame budget above.
            elif kind=="extract":
                if finish-f<48 or not .31<=beat<=(.66 if shot.get("rejoin") else .82):
                    raise ValueError(f"Time the detail at 31–66% with rejoin or 31–82% without, in at least 1.6 seconds at {where}")
            elif kind=="guide":
                pass  # The timed and default landings share the checks above.
            elif kind=="bars":
                if target-ready<20 or finish-target<30:
                    raise ValueError(f"Leave 20 frames before the bar cue after the transition and 30 frames after the cue at {where}")
            elif kind=="publish":
                prior=plan["scenes"][i-1] if i else {}
                if prior.get("kind")!="fan" or not any(a<=f-1<b for a,b in layout) or any(a<=f<b for a,b in layout):
                    raise ValueError(f"Time the upload count after a full-height fan leading into a split publish shot at {where}")
                group=prior["items"]
                k=prior.get("lead",(len(group)-1)//2)
                trim=shot.get("trim",0)
                if (type(trim) not in (float,int) or not math.isfinite(trim) or
                    tuple(group[k])!=(shot["media"],shot.get("label")) or
                    not abs((f-prior["frame"])/30+prior.get("trim",0)-trim)<.043):
                    raise ValueError(f"Use the fan lead, label and continuous trim for a timed upload counter at {where}")
                if finish-f<96 or not .441<=beat<=.511:
                    raise ValueError(f"Time the final upload between 44.1 and 51.1 percent of a scene at least 3.2 seconds long at {where}")
            elif kind=="rank" and shot.get("checkAfter"):
                if not .73<=beat<=.964:
                    raise ValueError(f"Put the winner cue after the trial rows arrive, at 73–96% in {where}")
            elif kind=="rank" and len(shot["items"])==2:
                if finish-f<48 or not .68<=beat<=.90 or finish-target<9:
                    raise ValueError(f"Time a two-row comparison at 68–90% of a shot of at least 1.6 seconds, leaving at least 9 frames after the selection at {where}")
            elif kind=="rank" and len(shot["items"])==3:
                if finish-f<60 or not .54<=beat<=.68:
                    raise ValueError(f"Reveal three places after the scores, at 54–68% of a shot of at least two seconds at {where}")
            elif kind=="timeline" and not shot.get("output"):
                visible_at=f
                if i and shot.get("transition","cut")!="cut":
                    default=(.704 if shot.get("folds") is False else 1.09) if shot.get("transition")=="scatter" else .353
                    visible_at+=math.ceil(min((finish-f)*.481,30*shot.get("seconds",default))-1e-7)
                if not 0<beat<=.37 or target<visible_at:
                    raise ValueError(f"Arm the recording after its transition and by 37% of its duration at {where}")
            elif kind=="write":
                if finish-f<90 or not .47<=beat<=.734:
                    raise ValueError(f"Land the written posts 47–73% into a shot lasting at least 3 seconds at {where}")
            else:
                raise ValueError(f"Use landFrame on a timed prompt, guide, badge, extract, fan, publish count, bar chart, written post, two-row comparison, three scores, recording or timed trial result at {where}")
        if "checkAfter" in shot:
            hours=shot["checkAfter"]
            if (kind!="rank" or not shot.get("badges") or len(shot["badges"])<4
                    or type(hours) is not int or not 1<=hours<=99 or not index(chosen,entries)
                    or entries[chosen][1]!=max(value for _,value in entries)):
                raise ValueError(f"Set checkAfter to 1–99 whole hours on four or five badges and choose the winner at {where}")
        if "parts" in shot and kind!="rank":
            raise ValueError(f"Use parts on a ranked measurement at {where}")
        if "network" in shot and (kind!="spread" or type(shot["network"]) is not bool):
            raise ValueError(f"Set network to a boolean on a spread at {where}")
        if "outcome" in shot and kind!="spread":
            raise ValueError(f"Use a verified outcome on a spread at {where}")
        if "liftTitle" in shot and (kind!="guide" or not shot.get("rush")
                or type(shot["liftTitle"]) is not int or not 0<=shot["liftTitle"]<=96):
            raise ValueError(f"Give liftTitle a whole number from 0 to 96 on a rush guide at {where}")
        if kind=="guide" and "labels" in shot:
            labels=shot["labels"]
            if (not shot.get("reveals") or not isinstance(labels,list) or len(labels)!=3
                    or not all(isinstance(s,str) and s.strip() for s in labels)):
                raise ValueError(f"Label each of the three guide reveals in {where}")
        for field,scene in (("covers","total"),("comparison","scan"),("examples","draft"),("monitor","timeline")):
            if field in shot and kind!=scene:
                raise ValueError(f"Use {field} only on {scene} at {where}")
        if "symbols" in shot and (kind!="guide" or type(shot["symbols"]) is not bool):
            raise ValueError(f"Set symbols to a boolean on a guide at {where}")
        if "point" in shot and (kind!="guide" or type(shot["point"]) is not bool or len(words)<2):
            raise ValueError(f"Set point to a boolean on a guide with two or more spoken words at {where}")

        for field,scene in (("promise","total"),("context","handoff")):
            if field in shot and (kind!=scene or not supplied(field)):
                raise ValueError(f"Give {field} as a short label on {scene} at {where}")
        if "descriptionOn" in shot:
            raise ValueError(f"Resolve descriptionOn with the story importer at {where}")
        if "descriptionFrame" in shot:
            later=plan["scenes"][i+1] if i+1<len(plan["scenes"]) else {"frame":round(end*30)}
            finish=later.get("frame") if isinstance(later,dict) else None
            cue=shot["descriptionFrame"]
            if kind!="guide" or not supplied("description") or type(cue) is not int:
                raise ValueError(f"Use a whole frame for descriptionFrame with a guide description at {where}")
            if type(finish) is not int or cue-f<17 or finish-cue<19:
                raise ValueError(f"Allow 17 frames to reveal a guide link and 19 to read it at {where}")
        if "description" in shot and (kind!="guide" or not supplied("description") or
                len(shot["description"])>28 or any(not ch.isprintable() for ch in shot["description"])):
            raise ValueError(f"Use a one-line resource name with up to 28 characters on a guide at {where}")
        if kind=="pin":
            if "accent" in shot and not (supplied("accent") and re.fullmatch("#[0-9a-fA-F]{6}",shot["accent"])):
                raise ValueError(f"Use a six-digit color such as #892fec for the pin at {where}")
            if not supplied("result") or (supplied("body")==supplied("media")):
                raise ValueError(f"Pin one body or media, and supply result at {where}")
        if kind=="save" and not supplied("file"):
            raise ValueError(f"Supply a short filename for the save at {where}")
        if kind=="reveal" and not supplied("body"):
            raise ValueError(f"Write the result in body at {where}")
        if kind in ("reveal","pin","save"):
            for option in ("sub","result"):
                if option in shot and not supplied(option):
                    raise ValueError(f"Set concise text for {option} at {where}")
        if "hinge" in shot and (kind!="handoff" or type(shot["hinge"]) is not bool):
            raise ValueError(f"Set hinge to true or false on a handoff at {where}")
        if "pieces" in shot:
            size=shot["pieces"]
            if (kind!="handoff" or not isinstance(size,list) or len(size)!=2 or
                        any(type(q) is not int or q<1 for q in size) or not 2<=size[0]*size[1]<=64):
                raise ValueError(f"Use pieces [columns, rows] on a handoff for 2 to 64 sections at {where}")
        if kind=="handoff":
            parties=shot.get("receivers")
            if not (isinstance(shot.get("file"),str) and shot["file"].strip()
                    and isinstance(parties,list) and len(parties) in (1,2)
                    and all(isinstance(p,str) and p.strip() for p in parties)):
                raise ValueError(f"Use a filename and one or two named receivers at {where}")
        if "billow" in shot and (type(shot["billow"]) is not bool or shot.get("transition")!="scatter"
                or (shot["billow"] and shot.get("folds") is False)):
            raise ValueError(f"Use billow with a folding scatter at {where}")
        if "rush" in shot and (type(shot["rush"]) is not bool or kind!="guide"
                or (shot["rush"] and shot.get("quick") is False)):
            raise ValueError(f"Use rush on a quick guide at {where}")
        if "pair" in shot and (type(shot["pair"]) is not bool or kind!="swarm"):
            raise ValueError(f"Set pair to true or false on a swarm at {where}")
        if "firstChip" in shot and (kind!="swarm" or not shot.get("pair") or not supplied("firstChip")):
            raise ValueError(f"Give firstChip a short label and set pair to true on a swarm at {where}")
        if kind=="swarm":
            if not (type(shot.get("cols")) is int and type(shot.get("count")) is int
                    and 2<=shot["cols"]<=128 and shot["cols"]<shot["count"]<=128*shot["cols"]):
                raise ValueError(f"Give the swarm 2–128 rows and columns and an integer total at {where}")
            if shot.get("pair") and (shot["cols"]%2 or ((shot["count"]-1)//shot["cols"])%2):
                raise ValueError(f"Use paired columns and an odd number of rows at {where}")
        if kind in ("swarm","handoff"):
            for field in ("chip","unit","one","result"):
                if field in shot and (not isinstance(shot[field],str) or not shot[field].strip()):
                    raise ValueError(f"Set concise text for {field} at {where}")
        if "exposure" in shot:
            v = shot["exposure"]
            if not (isinstance(v,list) and len(v)==2 and type(v[0]) is int and
                    v[0]%2 and 1<=v[0]<=23 and type(v[1]) in (int,float) and 0<=v[1]<=360):
                raise ValueError(f"Use exposure [odd samples 1–23, shutter angle 0–360] at {where}")
        for name in ("quick","fold"):
            if name in shot and type(shot[name]) is not bool:
                raise ValueError(f"Use a boolean for {name} at {where}")
        if kind=="compare":
            if not (all(type(shot.get(k)) is int for k in ("cols","count","before","after"))
                    and 2<=shot["cols"]<shot["count"] and 0<=shot["before"]<=shot["count"]
                    and 0<=shot["after"]<=shot["count"]):
                raise ValueError(f"Use columns, count and integer before/after values within the total at {where}")
        if kind in ("laptop","demo","extract","reveal") or kind=="pin" and "media" in shot:
            if not isinstance(shot.get("media"),str) or shot["media"] not in images|clips:
                raise ValueError(f"Identify a local image or clip at {where}")
            if kind=="extract" and not shot.get("mark"):
                raise ValueError(f"Identify a visible source rectangle with mark at {where}")
            for name in ("crop","mark"):
                xywh=shot.get(name)
                if xywh is not None and not (isinstance(xywh,list) and len(xywh)==4 and all(
                        type(v) in (int,float) and v>=0 and math.isfinite(v) for v in xywh)
                        and xywh[2]>0 and xywh[3]>0):
                    raise ValueError(f"Check {name} [x,y,width,height] on {where}")
            if shot.get("crop") and shot.get("mark"):
                x,y,w,h=shot["crop"]
                a,b,c,d=shot["mark"]
                if a<x or b<y or a+c>x+w or b+d>y+h:
                    raise ValueError(f"Keep the highlight inside the crop at {where}")
            for name,default in (("zoom",1),("trim",0)):
                v=shot.get(name,default)
                if type(v) not in (float,int) or not math.isfinite(v) or v<default:
                    raise ValueError(f"{name} must be at least {default} on {where}")
        if kind=="guide":
            if "reveals" in shot and not (isinstance(shot["reveals"],list) and len(shot["reveals"])==3 and all(isinstance(k,str) and k in images|clips for k in shot["reveals"])):
                raise ValueError(f"Use three local image or clip keys for reveals at {where}")
            if not (isinstance(shot.get("images"),list) and len(shot["images"])==3 and all(k in images for k in shot["images"])):
                raise ValueError(f"Choose three local image keys for the guide in {where}")
            if not shot.get("sub"):
                raise ValueError(f"Add the sub line to {where}")
            if not re.fullmatch("#[0-9a-fA-F]{6}",shot.get("accent","#185ce7")):
                raise ValueError(f"Provide a six-digit accent colour at {where}")


def project_runtime(out):
    path = out/"runtime"
    if not path.exists():
        path.mkdir()
        for item in RUNTIME:
            shutil.copy2(HERE/item, path/item)
    for item in RUNTIME:
        if not (path/item).is_file():
            raise FileNotFoundError(f"Restore missing {path/item} from this edit's snapshot")
    return path


def media(spec, a):
    paths = {}
    for key, rel in getattr(spec, "IMAGES", {}).items():
        src = spec.OUT/"media"/rel
        if (src.resolve().parent != (spec.OUT/"media").resolve() or src.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".svg"}
                or not re.fullmatch(r"[\w.-]+", key) or not src.is_file()):
            raise ValueError(f"Expected a local still in media/: {rel}")
        dst = a/"plates"/src.name
        bp.sync_input(src, dst)
        paths[key] = dst.relative_to(spec.OUT).as_posix()
    loops = {}
    for key, (name, fps, width) in getattr(spec, "CLIPS", {}).items():
        src = spec.OUT/"media"/name
        if (src.resolve().parent != (spec.OUT/"media").resolve() or not src.is_file()
                or type(fps) not in (int,float) or type(width) is not int
                or not 1 <= fps <= 60 or not 64 <= width <= 3840 or width%2
                or key in paths or not re.fullmatch(r"[\w-]+", key)):
            raise ValueError("Expected local demo clip, simple key, fps and width")
        with src.open("rb") as fp:
            hasher = hashlib.file_digest(fp, "sha256")
        hasher.update(f"/{fps}/{width}/v2".encode())
        tag = hasher.hexdigest()[:16]
        target = a/"plates"/(key+"-"+tag)
        if not target.is_dir():
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as temp:
                sequence = Path(temp)/"frames"
                sequence.mkdir()
                subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src), "-an", "-vf",
                    f"fps={fps},scale={width}:-2:flags=lanczos", "-q:v", "2", "-pix_fmt", "yuvj444p",
                    str(sequence/"%04d.jpg")], check=True)
                if not any(sequence.glob("*.jpg")):
                    raise ValueError(f"No demo frames: {src}")
                # A receipt catches a missing final frame as well as holes in the middle.
                write(sequence/"frames.json", pack([f.stat().st_size for f in sorted(sequence.glob("*.jpg"),key=lambda f: int(f.stem))]))
                sequence.rename(target)
        files = sorted(target.glob("*.jpg"), key=lambda f: int(f.stem))
        if (not files or any(f.stem != f"{i:04}" for i, f in enumerate(files, 1))
                or not (target/"frames.json").is_file()
                or read(target/"frames.json") != [f.stat().st_size for f in files]):
            raise ValueError(f"Damaged frame cache: {target}")
        for i, f in enumerate(files):
            paths[f"{key}/{i}"] = f.relative_to(spec.OUT).as_posix()
        loops[key] = [fps, len(files)]
    return paths, loops


def validate_beats(spec):
    if not spec.BEATS or spec.BEATS[0]!=0 or any(type(t) not in (int,float) or not math.isfinite(t) for t in spec.BEATS):
        raise ValueError("Start the first beat at zero and give every beat a time in seconds")
    frames = [round(t*30) for t in spec.BEATS]
    if frames != sorted(set(frames)) or frames[-1] >= round(spec.END*30):
        raise ValueError("BEATS must start at zero, rise on unique frames and end before END")
    last = -1
    total = round(spec.END*30)
    takeovers = 0
    for start, stop in getattr(spec, "FULL", ()):
        if type(start) is not int or type(stop) is not int or start < last or not 0 <= start < stop <= total:
            raise ValueError("FULL must be ordered non-overlapping [in, out) pairs on the 30 fps cut")
        last = stop
        takeovers += stop-start
    if takeovers == total:
        raise ValueError("Prism is a split-screen look. Keep the live host in the picture.")


def page(spec, data, rt):
    fonts = "\n".join(
        f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{w};"
        f"src:url('assets/fonts/{file}.woff2') format('woff2')}}" for family, w, file in FONTS)
    code = "\n".join((rt/f).read_text(encoding="utf-8") for f in RUNTIME)
    files = getattr(spec, "SOURCES", ("scenes.js",))
    if (not files or any(not re.fullmatch(r"[a-z0-9_-]+\.js", f) for f in files)
            or len(set(files)) != len(files)):
        raise ValueError("List each local scene script once, in order")
    scene = "\n".join((spec.OUT/f).read_text(encoding="utf-8-sig") for f in files)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=1080, height=1920">
<title>Prism</title>
<script src="assets/vendor/gsap.min.js"></script>
<style>{fonts}
*{{box-sizing:border-box}}html,body{{width:100%;height:100%;margin:0;background:#101010;overflow:hidden}}
#root{{width:1080px;height:1920px;position:relative;overflow:hidden}}
#host{{display:block;position:absolute;top:1120px;left:0;width:1080px;height:800px;object-fit:cover;z-index:1}}
canvas{{display:block;position:absolute;inset:0;width:1080px;height:1920px;z-index:2}}</style></head>
<body><div id="root" data-composition-id="prism" data-start="0" data-width="1080" data-height="1920" data-duration="{spec.END}">
<audio id="voice" src="assets/voice.m4a" data-start="0" data-duration="{spec.END}" data-volume="1"></audio>
<audio id="cues" src="assets/cues.wav" data-start="0" data-duration="{spec.END}" data-volume="1"></audio>
<video id="host" src="assets/wide.mp4" muted playsinline preload="auto" data-start="0" data-duration="{spec.END}" data-track-index="0" data-volume="0"></video>
<canvas width="1080" height="1920" id="stage"></canvas></div>
<script>
(() => {{
"use strict";
const D = {pack(data)};
// The local QA renderer may preview another caption treatment without
// changing a story, saved stage, or production recording.
if(window.prismAudit && ['phone','phrase','reserve','reel'].includes(window.prismProofCaptions)){{
  D.captionMode=window.prismProofCaptions;
  window.prismCaptionsLoaded=D.captionMode;
}}
{code}
{scene}
start().catch(e => {{ window.prismError=String(e); console.error(e); }});
}})();
</script></body></html>"""


def apply_word_cues(words):
    # Some aligners assign a connector zero duration at the onset of the
    # next word. Use only unassigned space immediately before that instant.
    for j in range(1,len(words)-1):
        curr,next_word,prev=words[j],words[j+1],words[j-1]
        if curr["start"]==curr["end"]==next_word["start"] and curr["start"]-prev["end"]>=1/30:
            curr["cue"]=max(prev["end"],curr["start"]-.08)


def caption_plan(spec, words):
    """Overlay punctuation and phrase onset edits without touching the transcript."""
    words=[dict(r) for r in words]
    apply_word_cues(words)
    def letters(s):
        return re.sub(r"[\W_]", "", s.casefold())
    for i,value in getattr(spec,"PUNCTUATION",{}).items():
        if (type(i) is not int or not 0<=i<len(words) or not isinstance(value,str)
                or not value.strip() or letters(value)!=letters(words[i]['text'])):
            raise ValueError(f"Only punctuation and case can change at word {i}")
        words[i]['text']=value
    phrases=chunks(words, getattr(spec,"STOPS",None),getattr(spec,"ACCENTS",()),getattr(spec,"BREAKS",()))
    offsets=getattr(spec,"CAPTION_OFFSETS",{})
    index={r["start"]:r for r in phrases}
    for i,frames in offsets.items():
        if (type(i) is not int or i not in index or not i or type(frames) is not int
                or getattr(spec,"CAPTION_MODE","kinetic") not in ("phrase","phone","reel","reserve")):
            raise ValueError(f"Set whole frame offsets on phrase starts after the opener. Check {i}.")
        index[i]["offset"]=frames
    if offsets:
        cues=[0]+[math.ceil(30*(words[r["start"]].get("cue",words[r["start"]]["start"])-.027)-1e-7)+r.get("offset",0) for r in phrases[1:]]+[round(spec.END*30)]
        if cues!=sorted(set(cues)):
            raise ValueError("Keep phrase starts on distinct frames in chronological order")
    # A zero-length connector can share the following onset with no preceding
    # silence. Give it one frame when its phrase and the voiced syllable leave
    # room. Preserve the audio, transcript and each phrase's first frame.
    for phrase in phrases:
        first,last=phrase["start"],phrase["end"]
        j=first
        while j<last:
            stop=j
            onset=words[j].get("cue",words[j]["start"])
            while (stop<last and words[stop]["start"]==words[stop]["end"]==onset
                   and words[stop+1].get("cue",words[stop+1]["start"])==onset):
                stop+=1
            if stop>j:
                bound=words[stop]["end"]
                if stop+1<len(words):
                    after=words[stop+1]
                    bound=min(bound,after.get("cue",after["start"]))
                if bound-onset>=(stop-j+1)/30-1e-8:
                    for k in range(j+1,stop+1):
                        words[k]["cue"]=onset+(k-j)/30
            j=stop+1
    return words,phrases


def reel_plan(lines, words, defaults, end, full):
    """Read optional reel.json. The checked transcript still owns every word."""
    if not isinstance(lines,list) or not lines:
        raise ValueError("Expected a list of caption strings in reel.json")
    offsets={p["start"]:p["offset"] for p in defaults if p.get("offset")}
    def frame(i):
        if i==0:return 0
        w=words[i]
        return math.ceil((w.get("cue",w["start"])-.027)*30-1e-7)+offsets.get(i,0)
    rows=[]
    cursor=0
    for n,raw in enumerate(lines,1):
        msg=f"Check reel.json line {n} at word {cursor}"
        if (not isinstance(raw,str) or raw.count("*") not in (0,2)
                or raw.count("\n")>1 or raw.strip()!=raw or not raw):
            raise ValueError(msg+" (one phrase, at most one *accent* and one line break)")
        start=cursor
        pick=wrap=-1
        mark=raw.find("*")
        stop=raw.rfind("*")-1
        line=raw.replace("*","")
        br=line.find("\n")
        line=line.replace("\n"," ")
        pos=0
        while pos<len(line):
            if cursor==len(words):
                raise ValueError(msg+" (extra text)")
            token=words[cursor]["text"]
            if not token or not line.startswith(token,pos):
                raise ValueError(msg+" (expected "+repr(token)+")")
            if mark==pos and stop==pos+len(token):pick=cursor
            if br>=0 and br+1==pos:wrap=cursor
            pos+=len(token)
            cursor+=1
            if pos<len(line):
                if line[pos]!=" " or pos+1==len(line):
                    raise ValueError(msg+" (keep the original punctuation and spaces)")
                pos+=1
        if cursor==start or (mark>=0 and pick<0) or (br>=0 and wrap<0):
            raise ValueError(msg+" (select one complete timed word and break only between words)")
        row=dict(start=start,end=cursor-1,select=pick,wrap=wrap)
        if start in offsets:row["offset"]=offsets[start]
        rows.append(row)
    if cursor!=len(words):
        raise ValueError(f"reel.json ends before word {cursor}")
    starts={p["start"] for p in rows}
    if offsets.keys()-starts:
        raise ValueError("Keep the caption starts with explicit timing offsets in reel.json")
    frames=[frame(p["start"]) for p in rows]+[round(end*30)]
    for n,(a,b) in enumerate(zip(frames,frames[1:]),1):
        if b-a<19:
            raise ValueError(f"Keep reel.json line {n} for at least 19 frames at 30 fps ({b-a} now)")
    for pair in full:
        for f in pair:
            if f not in frames:
                raise ValueError(f"Start a reel.json phrase at layout cut {f}")
    return rows


def build(spec):
    out = Path(spec.OUT)
    words = read(spec.WORDS)
    check_words(words, spec.END)
    validate_beats(spec)
    words, captions = caption_plan(spec, words)
    reel_path=out/"reel.json"
    reel=reel_plan(read(reel_path),words,captions,spec.END,getattr(spec,"FULL",[])) if reel_path.exists() else None
    mode = getattr(spec, "CAPTION_MODE", "kinetic")
    if mode not in CAPTION_MODES or type(getattr(spec, "HANDLES", True)) is not bool:
        raise ValueError("Check CAPTION_MODE and use a Boolean HANDLES option")
    a = out/"assets"
    rt = project_runtime(out)
    if mode in ("phone","reel","reserve") and "const reel=D.captionMode===" not in (rt/"stage.js").read_text(encoding="utf-8-sig"):
        raise ValueError("This project's runtime predates the caption controls. Back up runtime/stage.js and merge in the updated caption and selection functions before using "+mode+".")
    if reel and "D.reelPhrases" not in (rt/"stage.js").read_text(encoding="utf-8-sig"):
        raise ValueError("Merge captionRows and its callers from the current stage.js before using reel.json")
    for f in ("hyperframes.json", "package.json"):
        bp.sync_input(KIT/"project"/f, out/f)
    bp.sync_input(KIT/"assets/vendor/gsap.min.js", a/"vendor/gsap.min.js")
    for f in (HERE/"fonts").iterdir():
        if f.is_file():
            bp.sync_input(f, a/"fonts"/f.name)
    # Keep face.mp4 for the cut check. wide.mp4 has the same frames with a wider field of view.
    camera.ensure(spec, a/"wide.mp4")
    bp.sync_input(spec.FACE, a/"face.mp4")
    bp.sync_input(spec.VOICE, a/"voice.m4a")
    bp.write_report(out, bp.mix(spec, a/"cues.wav"))
    images, clips = media(spec, a)
    data = dict(end=spec.END, words=words, phrases=captions, full=getattr(spec, "FULL", []),
                captionMode=mode, handles=getattr(spec, "HANDLES", True),
                images=images, clips=clips,
                content=getattr(spec, "CONTENT", {}), beats=spec.BEATS,
                fonts=[f'{w} 74px "{family}"' for family, w, _ in FONTS])
    if reel:data["reelPhrases"]=reel
    write(out/"index.html", page(spec, data, rt))
    return out


def main(spec, argv):
    if not argv:
        sys.exit("build | inspect <seconds...> | proof | preflight | player | sound | final")
    if Path(spec.__file__).resolve().parent != spec.OUT or spec.OUT.parent.name != "v2" or spec.OUT.parents[2] != REPO/"work":
        sys.exit("Prism needs its project-local short.py under work/<id>/v2/prism")
    if argv[0] in ("build", "inspect", "proof", "audit"):
        out = build(spec)
        if argv[0] == "build":
            print(out/"index.html")
            return
        import proof
        proof.run(spec, argv)
        return
    bp.run(spec, argv, build, "prism")