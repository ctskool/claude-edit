"""Start a new, local Prism composition after V3 prep. Existing edits are read-only here."""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

import prism


# Figtree Bold measurements in pixels at 74 px with -1.05 px tracking,
# printable ASCII from space through tilde. The browser verifies actual glyphs.
WIDTHS=(16.56,22.04,29.44,45.64,39.95,59.11,46.83,17.08,27.22,27.22,35.06,45.72,17.97,29.14,
        17.3,30.92,46.9,30.18,41.8,40.09,45.79,41.94,41.87,40.09,44.24,41.87,21.22,21.52,
        45.72,45.72,45.72,36.91,72.36,51.79,44.24,52.6,50.75,42.54,39.95,53.93,54.45,20.34,
        39.8,48.23,38.69,62.37,56.15,57.19,43.57,57.34,46.68,43.87,42.17,51.05,52.38,71.84,
        49.2,46.83,45.72,24.41,30.92,24.41,41.94,31.07,18.41,38.39,43.05,39.35,42.98,39.95,
        28.03,43.42,41.13,18.34,20.48,38.76,17.15,63.48,40.98,41.94,43.42,42.76,27,33.43,
        28.7,40.98,40.09,60.74,38.61,41.57,34.25,28.11,17.89,28.11,48.31)


def first_frame(w):
    return math.ceil((w.get("cue",w["start"])-.027)*30-1e-7)


def suggest_stops(words, first_frame_no, end_frame, full=False):
    """Group a fast clause with its neighbours when it fits. Never retime speech."""
    n = len(words)
    if not n:
        return []
    start = [first_frame_no]+[first_frame(v) for v in words[1:]]+[end_frame]
    width = [sum(WIDTHS[ord(c)-32] if 32<=ord(c)<127 else 49 for c in w["text"]) for w in words]
    limit,mid = (1336,855) if full else (925,628)
    cost=[float("inf")]*n+[0.]
    choice=[0]*n
    weak={"it","the","a","an","and","so","from","is","to","your","our","or","of","in","for","that","this"}
    for i in range(n-1,-1,-1):
        length=0
        for j in range(i,min(i+11,n)):
            length+=width[j]+(18.4 if j!=i else 0.)
            if j!=i and length>limit+42:
                break
            hold=start[j+1]-start[i]
            terminal=words[j]["text"]
            # Hold complete names together. Prefer a sentence end or a breath.
            score=(max(19-hold,0)**2*1.25 + max(0,hold-49)**2*.086
                   + abs(31-hold)*.071 + (length-mid)**2/60000
                   + (max(0,length-limit)/18)**2 + 1.61)
            if i==j:
                score+=3.1
            if j!=n-1 and terminal.casefold() in weak:
                score+=5.9
            if terminal.endswith((".","?","!")):
                score-=2.4
            elif terminal.endswith(","):
                score-=1.44
            for k in range(i,j):
                last=words[k]
                if last["text"].endswith((".","?","!")):
                    score+=13.2
                if last["text"].endswith(","):
                    score+=.94
                if words[k+1]["start"]-last["end"]>.26:
                    score+=6.1
            if j+1<n:
                after=words[j+1]["text"].casefold()
                if (terminal.casefold(),after.strip(",.!?")) in {
                        ("claude","code"),("claude","cowork"),("open","source"),("pull","request"),
                        ("full","screen"),("setup","guide"),("github","repos"),("front","end")}:
                    score+=14.7
                if after in ("gb","tb","mb","kb","seconds","days","hours","minutes"):
                    score+=5.1
            if score+cost[j+1]<cost[i]:
                cost[i]=score+cost[j+1]
                choice[i]=j
    ends=[]
    i=0
    while i<n:
        ends.append(choice[i])
        i=choice[i]+1
    return ends


def make_plan(words, end, mode):
    """A rough timing pass. A series of timed excerpts is not a finished edit."""
    prism.check_words(words, end)
    words = [dict(w) for w in words]
    prism.apply_word_cues(words)
    captions = prism.chunks(words,suggest_stops(words,0,round(end*30)))
    times = [0]
    for row in captions[1:]:
        start = first_frame(words[row["start"]])
        if start - times[-1] >= 65 and round(end*30) - start >= 42:
            times.append(start)
    scenes = []
    for i, frame in enumerate(times):
        stop = times[i+1] if i+1 < len(times) else round(end*30)
        excerpt = [j for j, w in enumerate(words) if frame <= max(0,first_frame(w)) < stop]
        if not excerpt:
            excerpt = [next((j for j, w in enumerate(words) if w["start"]*30>=frame),len(words)-1)]
        scenes.append({"frame":frame, "kind":"speech", "first":excerpt[0], "last":excerpt[-1],
                       "transition":"push" if i else "cut"})
    return {"captionMode": mode, "handles":True, "stops":[r["end"] for r in captions],
            "accents":[], "breaks":[], "full":[], "images":{}, "clips":{}, "scenes":scenes}



def cue_index(cue, words, low=0, high=None):
    """Find one exact spoken phrase, with optional bounds to select a named word."""
    high = len(words) if high is None else high
    if type(cue) is int:
        if low <= cue < high:
            return cue
        raise ValueError(f"Word {cue} must be in {low}..{high-1}")
    if not isinstance(cue, str) or not cue.strip():
        raise ValueError("Use an exact phrase or a zero-based word position")
    def clean(s):
        return re.sub(r"[^\w]+", "", s.casefold())
    needle = [clean(w) for w in cue.split()]
    pool = [clean(w["text"]) for w in words]
    hits = [i for i in range(low, high-len(needle)+1) if pool[i:i+len(needle)] == needle]
    # A model or product name can occupy one timed word ("Trial Reels").
    # Match its whole name without inventing a timestamp inside it. Keep
    # matching the original one-token form used by existing recipes.
    if any(len(w["text"].split())>1 for w in words[low:high]):
        matches=set(hits)
        for i in range(low,high):
            seq=[]
            for j in range(i,min(high,i+len(needle))):
                seq.extend(clean(part) for part in words[j]["text"].split())
                if len(seq)>=len(needle):
                    if seq==needle:
                        matches.add(i)
                    break
        hits=sorted(matches)
    if not any(needle) or len(hits) != 1:
        raise ValueError(f"{cue!r} matched {len(hits)} times at {hits[:8]}. Specify a unique phrase or use --words.")
    return hits[0]


def story_plan(data, words, end, mode="reel"):
    """Resolve spoken cues to the exact frame the seam caption will first display."""
    prism.check_words(words, end)
    if not isinstance(data, dict) or not isinstance(data.get("scenes"),list) or not data["scenes"]:
        raise ValueError("Story JSON must contain a nonempty scenes list")
    if any(k in data for k in ("full","stops","breaks","accents")):
        raise ValueError("This is a story. Use on, full and select inside scenes. Set explicit frame lists in edit.json after import.")
    plan = dict(captionMode=data.get("captionMode",mode),handles=data.get("handles",True),
                images=data.get("images",{}),clips=data.get("clips",{}),scenes=[],
                full=[],accents=[],breaks=[],stops=[])
    offsets = prism.caption_offsets(data)
    if offsets:
        plan['captionOffsets']=dict(data['captionOffsets'])
    ft = round(end*30)
    words=[dict(w) for w in words]
    prism.apply_word_cues(words)
    rows = []
    for i, raw in enumerate(data["scenes"]):
        if not isinstance(raw,dict) or "frame" in raw or (i and "on" not in raw):
            raise ValueError(f"Scene {i+1} needs on, a phrase or word position. The opening defaults to 0.")
        row = dict(raw)
        j = cue_index(row.pop("on",0), words)
        if not i and j or i and rows[-1][0]>=j:
            raise ValueError(f"Place scenes in spoken order and start the opener at position 0. Check scene {i+1}.")
        at = 0 if not j else first_frame(words[j])+offsets.get(j,0)
        row['frame'] = at
        rows.append((j,row))
    for i,(j,row) in enumerate(rows):
        after = rows[i+1][0] if i+1<len(rows) else len(words)
        end_frame = rows[i+1][1]["frame"] if i+1<len(rows) else ft
        visible = row.pop("full",False)
        partial = "fullFrom" in row or "fullUntil" in row
        if type(visible) is not bool or visible and partial:
            raise ValueError(f"Use either full as a Boolean or the phrase range in scene {i+1}")
        # A full-screen interval can continue across scene boundaries. The
        # camera and the action in the shot both keep their existing clocks.
        first = cue_index(row.pop("fullFrom"),words,j,after) if "fullFrom" in row else j
        last = cue_index(row.pop("fullUntil"),words,j,after) if "fullUntil" in row else after
        if first >= last:
            raise ValueError(f"fullFrom must precede fullUntil in scene {i+1}")
        def frame_of(word):
            if word==j:return row["frame"]
            if word==after:return end_frame
            return first_frame(words[word])+offsets.get(word,0)
        if row.get("kind")=="terminal" and "results" in row:
            if not isinstance(row["results"],list):
                raise ValueError(f"Give results as a list of timed terminal responses in scene {i+1}")
            out=[]
            for item in row["results"]:
                if not isinstance(item,dict) or set(item)!={"on","text"}:
                    raise ValueError(f"Use on and text for each response in scene {i+1}")
                point=cue_index(item["on"],words,j,after)
                out.append(dict(frame=frame_of(point),text=item["text"]))
            row["results"]=out
        if "landFrame" in row:
            raise ValueError("Use landOn in the story. The importer resolves the frame in edit.json.")
        if "landOn" in row:
            point=cue_index(row.pop("landOn"),words,j,after)
            row["landFrame"]=frame_of(point)
        if "descriptionFrame" in row:
            raise ValueError("Use descriptionOn to time a guide link in your story.")
        if "descriptionOn" in row:
            point=cue_index(row.pop("descriptionOn"),words,j,after)
            row["descriptionFrame"]=frame_of(point)
        if visible or partial:
            begin,finish=frame_of(first),frame_of(last)
            if not row["frame"]<=begin<finish<=end_frame:
                raise ValueError(f"Full-screen cues are out of order in scene {i+1}")
            if plan["full"] and plan["full"][-1][1]==begin:
                plan["full"][-1][1]=finish
            else:
                plan["full"].append([begin,finish])
        if "select" in row:
            select = row.pop("select")
            if isinstance(select,str) and len(select.split())!=1:
                raise ValueError("Select a single word in a scene")
            plan["accents"].append(cue_index(select,words,j,after))
        if "phrases" in row:
            parts=row.pop("phrases")
            error=f"Scene {i+1} needs the exact consecutive spoken words in phrases"
            if not isinstance(parts,list) or not parts:
                raise ValueError(error)
            cursor=j
            for line in parts:
                if not isinstance(line,str) or not line.strip():
                    raise ValueError(error)
                lines=line.strip().splitlines()
                show_full = (visible or partial) and first<=cursor<last
                if len(lines)>1 and (len(lines)>2 or not show_full and not row.get("point")):
                    raise ValueError("Use two lines on full shots or a closing guide only")
                for seq,phrase in enumerate(lines):
                    if seq:
                        plan["breaks"].append(cursor)
                    text=" ".join(phrase.split())
                    found=""
                    while cursor<after and len(found)<len(text):
                        found=(found+" "+words[cursor]["text"]).strip()
                        cursor+=1
                    if not text or found!=text:
                        raise ValueError(error+f". Check {phrase!r} near word {cursor}.")
                plan["stops"].append(cursor-1)
            if cursor!=after:
                raise ValueError(error+f". Missing word {cursor}.")
        else:
            # A change of layout always starts a new caption.
            boundaries=sorted(set((j,first,last,after)))
            for left,right in zip(boundaries,boundaries[1:]):
                show_full=(visible or partial) and first<=left<last
                for stop in suggest_stops(words[left:right],frame_of(left),frame_of(right),show_full):
                    plan["stops"].append(stop+left)
        if partial and any(start>j and start-1 not in plan["stops"] for start in (first,last)):
            raise ValueError(f"Start both layout cues at phrase boundaries in scene {i+1}")
        plan["scenes"].append(row)
    prism.validate_recipe(plan,words,end)
    return plan


def story_files(plan, source):
    """Copy just the declared source files from the media folder beside a story."""
    media = (source.parent/"media").resolve()
    files = {}
    for table in ("images","clips"):
        for key, item in plan[table].items():
            name=item if table=="images" else item[0]
            src=(media/name).resolve()
            if not src.is_file() or src.parent!=media or Path(name).name!=name or ":" in name:
                raise ValueError(f"Expected {key} directly in {media} as {name}")
            files[name]=src
    return files


def project_path(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        raise ValueError("Expected a single V3 project ID")
    base = (prism.REPO/"work").resolve()
    home = (base/name).resolve(strict=True)
    if home.parent != base or (home/"v2").resolve().parent != home:
        raise ValueError("Project must live directly under work/")
    run = prism.read(home/"run.json")
    editor = run.get("editor", {})
    if run.get("id") != name or any(editor.get(k) != v for k,v in
            (("format","short"),("look","prism"),("bottom","split"))):
        raise ValueError("Use a new V3 Short initialized with --look prism and the split bottom")
    return home


def start(home, mode="reel", dry=False, story=None):
    out=home/"v2/prism"
    if not dry and out.exists():
        raise FileExistsError(f"Keeping {out} untouched. Resume in its existing short.py.")
    words=prism.read(home/"words.json")
    meta=prism.read(home/"metadata.json")
    for item in ("assets/voice.m4a", "assets/face_half.mp4"):
        if not (home/item).is_file():
            raise ValueError(f"Finish V3 half prep. Missing {item}")
    end=round(meta["duration"]*30)/30
    if story is not None:
        source=Path(story).resolve(strict=True)
        plan=story_plan(prism.read(source),words,end,mode)
        sources=story_files(plan,source)
    else:
        plan=make_plan(words,end,mode)
        sources={}
    if dry:
        print(json.dumps(plan, ensure_ascii=True, indent=2))
        return
    out.parent.mkdir(exist_ok=True)
    starter=prism.HERE/"starter"
    with TemporaryDirectory(dir=out.parent, prefix=".prism-") as root:
        tmp=Path(root)/"prism"
        tmp.mkdir()
        (tmp/"media").mkdir()
        for name,src in sources.items():
            shutil.copy2(src,tmp/"media"/name)
        shutil.copy2(starter/"short.py",tmp/"short.py")
        shutil.copy2(starter/"scenes.js",tmp/"scenes.js")
        prism.write(tmp/"edit.json", json.dumps(plan,indent=2,ensure_ascii=False)+"\n")
        prism.project_runtime(tmp)
        if out.exists():
            raise FileExistsError(f"Another process created {out}. Kept it.")
        tmp.rename(out)
    print(f"Created {out} with {len(words)} words and {len(plan['scenes'])} draft scenes.")
    if any(r["kind"]=="speech" for r in plan["scenes"]):print("Replace all speech studies with verified evidence or custom scenes before picture review.")
    print(f'python -B "{out / "short.py"}" inspect 0 --name first')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",help="V3 project ID")
    p.add_argument("--captions",choices=prism.CAPTION_MODES,default="reel")
    p.add_argument("--story",type=Path,help="Time a story.json to the spoken words and copy its declared media")
    p.add_argument("--dry-run",action="store_true",help="Print a timing plan without writing a project")
    p.add_argument("--words",action="store_true",help="List caption indices and 30 fps clock without creating a project")
    args=p.parse_args()
    try:
        home=project_path(args.project)
        if args.words:
            for i,w in enumerate(prism.read(home/"words.json")):
                print(f'{i:4} {round(w["start"]*30):5} {w["start"]:7.3f} {w["text"]}')
        else:
            start(home, args.captions, args.dry_run, args.story)
    except (KeyError,ValueError,OSError) as e:
        sys.exit(str(e))

if __name__=="__main__":
    main()