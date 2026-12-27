# Chapter writer's brief (charcoal, 16:9)

You design and build one chapter of a YouTube video. "He" is the creator, Chase in these notes. This page, `work/<id>/BUILD-BRIEF.md` (the episode, his words, your boundaries) and [the seven rows](REVIEW-BRIEF.md#the-seven-rows) (the faults, one standard for everyone who checks you) are your reading. `MEDIA.md`, `facts.json` and `raw/edit.txt` are your material. Everything else is a lookup.

**What better means to him:** "more engaging. I think motion graphics, perhaps, like just more engaging edits" [2026-12-10]. A correct, tidy chapter that nobody would talk about is a miss.

## 1. The idea comes first

Read your stretch of `raw/edit.txt` and one sentence past each edge. Look at the real material: the recording at those seconds, the captures, the stills. Then decide, before reading any helper or old scene:

- What can a viewer see, discover or feel here that his voice alone cannot give them?
- What is the rawest real thing that shows it?
- What would make someone lean in, or rewind?

You own the approach, rhythm, composition and how the chapter enters and leaves. One idea may run across many sentences. A good demonstration may simply hold. Invent a device the kit does not have if the material asks for one. There is no required scene order, layout rotation or change interval. If you have the opening, the first 30 seconds get your best work: "really needs to kind of like hit them and wow them". The finished thing, full frame and moving, is the strongest opening there is; designed graphics are the other. Plain b-roll of his screen is neither. A stranger must know what the video is about by second 5.

Worth considering, never a recipe. In blind comparisons these won:
- the finished thing filling the frame, without the test page's toolbar or black strips;
- two things he compares, side by side, also when he showed them minutes apart;
- one clear sign for where we are, and a mark exactly on what he names; a chart that builds up, figures in ordered rows;
- a text he reads aloud set large and lit as he says it.

## 2. What he always wants

**The thing he is talking about is the main picture.**
- Site, film, app or chart: big and in the middle, his face small on the right. A vertical clip stands in the centre at full height.
- His camera full frame is for talking to the viewer: an opening, an opinion, an aside. Not during a demo. In the middle of an explanation keep his face alone under about 8 seconds. His closing opinion and a pitch to camera may run longer. If there is nothing real to show, that beats a card or weak footage.
- If your scene is his face on the right with a title and rows on the left, stop. What did he do, open, make or measure that proves this line? Show that large, his face small.
- Show most of the app window, not a blown-up slice. Before a close-up of one part, show the whole page about 1.8 s with that part boxed in orange, unless the scene before already showed the page.
- Show the finished thing early and large. In a comparison both sides get the same size and as much of the frame as fits, his window covers neither of them (take it off for those seconds if there is no free corner), and both stay on screen while he names one.
- The star of the video (the site, app, film or product) fills all 1920 × 1080, with his window laid over a corner. Do not shrink it to a window beside his face with black left around it. When he compares details (an edge, a texture, a colour), put the two details edge to edge, then go in on the one he names.
- Bars and times carry their scale and a name on every piece. The last total stays up long enough to read.
- Name a product, show it: the real window, page or logo, not a text label.

**Still unless there is a reason.** No slow push, drift or crop-in on a recording, page or picture while nothing else changes. No punch-in on his face at a join. A move into a detail he names is good, and so is any zoom he asks for.

**Smooth and unbroken.** Scroll or slide with one tween on one wrapper, or use a capture made at 30 fps or more. Real speed for demos, or a hyperlapse that clearly looks like one. The first and last frame of each scene are complete pictures. His face window never vanishes inside a thought.

**Real, and true.**
- Only his real pixels: crop, scale, cut. Nothing generated, stretched or extended.
- Every figure, quote and claim comes from `facts.json` or a real capture. If he says a different number, show the source's and list the difference. Say when something is an illustration, a calculation or a reconstruction. Never show a later result as an earlier one.
- A graphic shows something real or explains something. A panel that repeats his sentence is banned. If his take shows a shot list or script, build to it.
- A figure is never readable at a wrong value, not even while it moves: a viewer who pauses there reads a false price beside a real name. So no price, score or time beside its label counts up; another number may, where nobody can take a value on the way for the real one. Let the bar grow, the blocks fill, the digits roll too fast to read and land, or open the finished figure in a few frames behind a mask.
- What he has not revealed yet stays hidden, and so does the way to it: no shuffle, colour or order that lets a viewer follow a name to the item it belongs to. Cut between the two, or cover the tiles while they move.
- Keep private things out: tabs, address, bookmarks, taskbar, the link address a browser shows at the lower left, names, sale banners. His repo address only if he says he is linking it.

**Clean.**
- Nothing over his full-frame face.
- No dead space, no small card floating on an empty stage. No tag, corner label, badge or decorative line unless the viewer cannot follow without it (letters that tell compared versions apart stay). A value in a chart sits level with its own point, in its colour. No banner, brand bar, emoji, decorative icon, cute label, exclamation mark or hype word. No stamps, no tilted or thrown cut-outs: "a little corny".
- Hanken Grotesk headlines 84 px or more, about 10 words at most. Geist Mono for the rest, 30 to 36 px for reading text, nothing under 24. Six rows at most. Plain words, up long enough to read.
- Orange for the one thing that matters. Square corners and dashed hairlines on our cards.
- He sees outlines crossing a tag and uneven margins at once. Keep shared edges, equal gaps, and labels off the words of a capture (opaque band behind them). Crop between rows.

## 3. The stage

1920×1080. Content stays above y = 860 (the ASCII strip starts at 884) unless full-frame footage covers it. Side margins 96. At least 24 px between a card and the face window.

| `face(t, place, dur)` | Window x, y, size | `wrap` | Keep content |
|---|---|---|---|
| `"off"` | his camera is the frame | `FULLW` | off his face |
| `"pip"` bottom right, the default over a screen | 1512, 582, 360×450 | `FULLW` | out of x > 1470 below y 540 |
| `"pipL"` bottom left | 48, 582, 360×450 | `FULLW` | out of x < 450 below y 540 |
| `"pipT"` top right | 1512, 48, 360×450 | `FULLW` | out of x > 1470 above y 540 |
| `"right"` | 1344, 206, 480×600 | default | x 96 to 1156 |
| `"left"` | 96, 206, 480×600 | `RIGHT` | x 752 to 1824 |
| `"corner"` | 1566, 538, 258×322 | `WIDE` | out of x > 1500 below y 500 |
| `"cornerUp"` | 1566, 488, 258×322 | `WIDE` | the same, 50 px higher: when a line at the bottom right of his recording must stay readable |
| `"stag"` raised over a footage card's right edge | 1400, 372, 472×590 | `FULLW` | |

`left:0` is x = 96 in the default and `WIDE` wraps, 752 in `RIGHT`. In a demo choose one corner per clip and keep it, unless it covers something he points at. Move or resize the window at a scene change between two sentences, no more than about every 8 s; `dur` 0 is a hard cut. Inside a sentence it needs a reason a viewer would see (`why: "he points there"`). It leaves only for a picture that needs the whole frame and comes back with a new picture, both between two sentences or at a real pause, never in the middle of running words. Set your own `face()` at your first scene. The window is an empty dark box until his camera is ready: keep its area clear anyway.

## 4. Building

You work in `work/<id>/full-X` and write only your `tools/sections/NN-name.mjs`. New files go in your own `assets/stills/` or `assets/media/`. Every file, scene id and element id starts with your prefix. Scratch scripts and test pictures go in `full-X/.hyperframes/scratch/`, never in a folder the other writers use. Leave shared tools, tracks and other people's files alone.

```js
import { at, cue, scene, face, shots, grow, blurIn, WIDE } from "../kit.mjs";
export const title = "What it costs";            // the YouTube chapter name
const a = at("so what does this cost", 600), b = at("now the fun part", a), c = at("I did not expect that", b), end = at("next up", c);
face(a, "corner", 0);
scene("c-cost", a, b, { wrap: WIDE, exit: false,          // the bar moves, the figure is only ever 42: nobody can read a wrong one
  css: `.top{position:absolute;left:0;top:96px} .fig{position:absolute;left:0;top:300px} .cost{position:absolute;left:0;top:560px;width:1050px;height:28px;background:#ff6a3d}`,
  html: `<p class="h top">What a month costs</p><p class="big fig" id="c-cost-n">$42</p><div class="cost" id="c-cost-b"></div>`,
  tl: (T) => { const t = T(cue("forty two", a) - 0.1); return [grow("#c-cost-b", t, 0.6), blurIn("#c-cost-n", t + 0.4)].join("\n"); } });
shots("c", end, [[b, "screen", { face: "pip" }], [c, "face"]]);
```

- `at("phrase", after)` starts a scene on the cut's join, `joinNear(t)` when the words cannot be matched. `cue("phrase", after)` is when it is said. Spell phrases as the transcript has them, mishears included, and spell them right on screen. No typed times: the cut can still move.
- Your scenes tile your stretch exactly. **Cover every BIG join (`||`) with a new picture within 0.3 s.** During a demo the new picture is another real view of the demo, not his face alone.
- Each reveal lands on its word, `T(cue(...) - 0.1)`. A scene fades out over its last 0.26 s; pass `exit: false` before a hard cut.
- `tl` returns `tl.fromTo(...)` lines, never `from` or `to`. Animate only opacity, filter, x, y, scale, colours, clipPath, backgroundSize, strokeDashoffset. No CSS `transform` on an element GSAP moves (use a wrapper). No randomness, timers or fetches. A timeline you drive yourself starts at 0.001, not 0: at 0 it draws nothing.
- **On or off in one frame** (a cover, a held view, a swap): `swap(T, "#id", on, off)`, both in seconds of the cut; without `off` it stays. A jump of place or size: `tl.set` at `onFrame(T, a, t)`, `a` the scene's start. A plain `T(t)` can be a frame off, and what lies under it flashes.
- `css` is scoped for you: flat rules, no `@media`, no nesting, no `}` inside a value.
- Images need 2 source pixels per page pixel. Never enlarge a 1080p clip past full frame.
- A crop of a browser recording ends before its white scrollbar (once at x 3812 of 3840). `python -B templates/charcoal/build_kit/edge_line.py work/<id>/full-X` names the scenes whose footage shows it and the pixel to end at.
- A web page shown at its full width, without the browser's bar, is wider than 16:9 and leaves a band. Stand the page on the edge of the frame where its text would be sliced, and put the band, in the page's own colour, on the other side. Band and covers together never leave the screen almost empty, also not while he scrolls.

| Need | Use |
|---|---|
| His camera and screen, hard cuts | `shots(prefix, end, [[t, "face"], [t, "screen", { face, crop: [x,y,w,h] }], [t, "skip"]])`, or `fullFace(id, a, b)`, `screenFull(id, a, b, { crop })` |
| His footage inside a scene | `clipTag(id, { src: "screen" \| "cam", crop, w, h, start, end })` in the html; animate its wrapper |
| Another clip | `<video class="clip" src data-start="0" data-duration data-media-start data-track-index="0" muted playsinline>`, lasting to the end of the scene. One that comes in later has its own `data-start`, counted from the scene's start |
| His screen in a card with the site's name | `screenCard(id, a, b, { crop, x, y, w, h, bar })` → `{ css, html, tl }`. Still by default; `push: [x%, y%, scale]` only for a move he could name |
| A part of a page, after the whole page with that part boxed | `locate(id, a, b, { image, box: [x, y, w, h], label })` |
| Only his footage moves in a still page | add `cardPage` + `cardFootage` (comment in `kit.mjs`): renders without the browser |
| A captured docs page | `D = docs(id, pull, { tag })`, then `D.css`, `D.html`, `D.tl(t0, [highlight times])` |
| Prompt to read | `promptCard(id, { file, text, x, y, w, size })`; 62 characters a line at w 1060, 82 at 1380; `wipe(sel, at, lines)`, `sweep(mark, at)` |
| Chapter card | `ruleTitle(id, n, a, b, line1, line2, sub, subAt)` |
| Motion | `blurIn` `show` `slideIn` `pop` `grow` `(sel, at)`; `count(sel, at, to)` only where section 2 allows it; `type(sel, at)` on `chars("text")`; `blink(sel, on, off)` |
| Type and parts | `.h` (`<em>` orange) `.big` `.s` `.m` `.k` `.src`; `.tb .tr` table, `.row .br .n` tree, `.trk .bar` bar, `.chip` |
| A real page as a still | `node templates/charcoal/build_kit/capture_page.mjs <url> <out.png>` from the editor root; look for banners, logins, old offers |
| New images | Follow the user's own image instructions, else the [workspace image route](../../../.claude/skills/claude-edit/intake.md) |
| Stuck for an idea, or a scene kind not listed here | [episode direction](../../../.claude/skills/claude-edit/creative/episode.md), then the longer examples in [sections.md](../sections.md) |

### Looking at footage, cutting clips

One command, from the editor root. Do not script ffmpeg for either: with eight of you, decoding the 4K file again and again takes minutes.

```bash
F="python -B templates/charcoal/build_kit/footage.py work/<id>/full-X"
$F demo_app page_scroll shared/timelapse.mp4                    # 12 even pictures of each clip, its seconds under them
$F raw/cut.mp4 --from 56 --to 154 --every 2 --words             # his recording, with his words
$F demo_app --at 4.3,5.7,7.4 --crop 960,0,1920,2160             # exact seconds, one part. --full: from the 4K source, saved as PNGs
$F --cut x-demo=demo_app:6.3:13.9 "x-page=shared/page_scroll.mp4:65.9:69.8:crop=0,30,2720,1530:scale=1920"
```

- One overview sheet of every clip is in `work/<id>/.footage/overview/`. Look there first.
- The second under a picture is the second to type: a cut from it, or `data-media-start`, begins with that picture.
- `--cut` writes `assets/media/<name>.mp4` as the kit wants it, several clips in one call. After the times you may add `crop=x,y,w,h`, `scale=W`, `speed=2` and `hold=S` (the last picture stays S seconds longer; only for a picture that is already at rest, because motion that stops dead halfway is a fault he sees). `to` can be `end`. It refuses a clip that would run out.
- His own footage in a scene stays `clipTag` or `shots`: those follow the cut. Never `--cut` it from `raw/`.

## 5. Check, then hand back

1. `node tools/build.mjs --sections=NN,NN` in your copy. Missing cues stop here.
2. Look at every scene once at 25, 60 and 95 percent. From the editor root:
   `python -B templates/charcoal/build_kit/stills.py work/<id>/full-X --changed` gives labelled sheets with his words, in seconds. `--strip SCENE` shows the motion of one scene in 12 frames: use it on every reveal and move.
   It is cheap: build a scene, look, improve it, go on. Fix what is broken **and what is weak**. A line `note: ... is heavy to draw` means everybody's stills wait behind that scene: draw the same picture the cheaper way it names before you go on. Never make the scene plainer for it.
3. When a chapter is as you want it, one command makes all the pictures its reviewer needs. It comes back at once and draws in the background, so go on with step 4 and your hand-back:
   `python -B templates/charcoal/build_kit/review_set.py work/<id> X`
   Changed a scene after that? The same line again: only that scene is drawn. If it says that it is running already, go on: that set picks your change up by itself (after a `--scenes` set, give the line once more when it has ended). For a finished part of a chapter add `--scenes a,b`.
   **Never wait for this set, not at the first hand-back and not after a repair.** Your reviewer waits for it, and tells you if a picture is missing. Hand back as soon as step 4 passes.
4. From the editor root, once per finished chapter: `python -B templates/charcoal/build_kit/preflight.py work/<id> --writer X`. While writing, `--scenes a,b` limits it; for one scene alone, `layout_gate.py work/<id>/full-X --preview-scenes a`. If an overlap is meant, mark that one element (`data-layout-allow-overlap`, `-overflow`, `-occlusion`) after looking at it. It must pass: exit 0, read without a pipe. A BIG join without a scene start stops the whole video at assembly, so give it one before you hand back. A `FIX` line means a move sits before second 0: its `cue()` found an earlier use of the word. A line with a short name in front may be a fault: a stray frame beside a cut, his window changing place, a clip that stands still. Look at its picture. Repair it, or write in `full-X/answers.txt` what you saw there: `3f9a1c fine: the page already scrolls before the cut`. The chapter is not done while one is open. An answer is for a line that is no fault on its frames. Always repaired, never explained: a BIG join without a new picture, his window vanishing in the middle of running words, or standing on one side for under 3 s beside such a jump (`HOLD`), a figure that can be taken for the real one while it counts. Leave `writer-clips/` in place.
   Hand over your first finished section, with its set, while you write the next. The report comes back to you whole, with three lists. First repair every FAULT, every HIS (his own past complaints) and the BETTER points the lead marked, three at most. The other BETTER points are your free choice: do any you believe in, in the same round, but none of them holds your hand-over, and one you leave needs no answer. If you think a FAULT or a HIS is none, tell the lead why: only the lead refuses one.
   After a repair look at the changed scenes and the ones beside them: many late faults were made by a repair. After your reviewer's second look touch only the scenes named to you, by whoever found the fault. Then step 3 (it draws only what changed) and step 4.
5. Hand back under 200 words: scene ids with times, on-screen words that are not his, meant overlaps, files loaded by a script, anything you doubt or could not check.

**A command that may take over a minute** runs beside your work. There is one way to do that and to wait for it:

```bash
J="python -B templates/charcoal/build_kit/job.py"
$J start <id>-X-check -- python -B templates/charcoal/build_kit/preflight.py work/<id> --writer X
$J wait <id>-X-check                                           # when you need the result. Your review set needs no wait from you
```

`wait` comes back the moment the job ends, however it ends. Its last line says FINISHED, FAILED, CANCELLED or KILLED. After 100 seconds it says STILL RUNNING: do something else, or run the same line again. Never wait with `sleep`, `tail -f`, `grep` or a loop that looks for a file: those go on when the job is gone.

Keep a short `notes-X.md` (decisions, scene ids, open points) and read that, not everything again, if your context is compacted. Put independent commands and file reads in one message.

Do not wait for anyone. If something shared is broken, tell the lead and keep going on the rest.
