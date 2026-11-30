# Build brief for a long-form builder or chapter writer (charcoal)

The standing brief [Chase, 2026-11-28]. First written for 1128-motion, the video he called "a step above what we have done in the past". **One agent builds a long-form by default** and reads this before writing a scene. Parallel chapter writers are for when he asks for speed: each gets this file plus a task naming its project copy, its section file, its prefix, its exact range as two `at()` expressions, what he says there, and direction.

Fill in for the video, in `work/<id>/BUILD-BRIEF.md` or in the task: the title, what kind of take it is (camera only, or screen and camera), who it is for, and anything he said about this edit in his own words.

## What "ambitious" means here
From Felix Rieseberg's "How to be more ambitious", which he pointed at:
- **Depth, not size.** Do what a top motion designer would do with this material: real footage, real renders, real code, real captures and real numbers, composed with intent, moving on the beat of his words. Not more cards.
- **Use the rawest material.** Go and look at what exists (his take, the pages he names, build logs, repos, earlier renders) before designing. The four questions answered in `RUN.md` (`CARD.md`, "Before the plan") say where it is.
- **An outside judge.** You do not pass your own work on a feeling: you take stills, look at them, and fix what a critical designer would circle, twice at least. Then a reviewer that did not build it goes through every scene (`REVIEW-BRIEF.md`) before Chase sees anything.

## Read these first, in this order
1. `templates/charcoal/CARD.md`: his hard rules. Not negotiable.
2. `templates/charcoal/sections.md`: how a section file is written (scene, face, cue, at, timeline helpers, the layout table).
3. `<your project>/tools/local.mjs`: this video's own helpers, if it has any. The kit's copy is empty. On the author's videos it holds a `design()` that wraps `scene()` and splits a scene at the cut's BIG joins by itself, `broll()` (a clip full frame with his face in a corner), `still()` (a slow move across a still), `card()` (an image or video in a framed card), `term()` (a terminal) and `tile()` (his camera full frame). They are not in the kit yet, so a new project starts from `scene()` and the helpers `sections.md` lists, and puts what it adds here.
4. Two approved section files as the style to match: `templates/charcoal/build_kit/examples/` (another video's facts: read, never copy).
5. `work/<id>/facts.json`: the only figures and claims allowed on screen (plus what is visible in a real capture or clip). Its `spelling` entry lists how he says a name against how the screen spells it.
6. `work/<id>/raw/edit.txt`: the kept script, each sentence with its time. Use the words exactly as it has them in `cue()` / `at()` (mishears included), but spell things correctly on screen.
7. `work/<id>/MEDIA.md` if the video has one: every ready clip and still, with what it shows.

## Where you work
- One agent alone works in `work/<id>/full`. A chapter writer works in its own project copy (`work/<id>/full-X`, whose `assets` is a junction to `full/assets`) and never touches `full` or another writer's copy.
- Run `node tools/build.mjs --sections=NN[,NN]`, `node tools/cuecheck.mjs` and `npx hyperframes snapshot --at t1,t2,...` from inside the project (a snapshot run takes about 80 s whatever the number of times, so ask for many times in one call).
- Shared assets: **never change or delete a file that is already there.** Add new files only, under `assets/stills/` and `assets/media/`. A chapter writer's file names START WITH ITS CHAPTER PREFIX, and so do its scene ids and element ids.
- A chapter writer writes only its own `tools/sections/NN-name.mjs` and does not edit `kit.mjs`, `build.mjs` or `local.mjs`: a helper it needs goes at the top of its own section file.
- Before the face track exists the face window is an empty black box in snapshots: expected. Keep its area clear as the layout table says.
- A real page as a still: from the project root, `node templates/charcoal/build_kit/capture_page.mjs <url> work/<id>/full/assets/stills/<prefix>-<name>.png --w 1440 --h 900 --dsf 3` (options at the top of the script). Public pages and localhost only. Look at the capture before you use it (cookie banners, login walls, dated sale tags). Use `gh api` to check any repo number before it goes on screen.
- Clips play through `<video ... data-vs data-vd data-vf muted playsinline>` inside `design()` (see `broll()`), at their own speed. Cut between parts rather than letting a clip run past what he is saying.
- After his cut approval `assets/words.json` is his cut's words and `tools/retime.json` carries the rows that go with it: a project copy needs the same `retime.json` and `video.json` as `full`, or `cue()` and `at()` drift against the joins.

## Rules that matter most (his words, from past videos)
- **A graphic shows something real.** A panel that only repeats his sentence in text is banned. Never text over his full-frame face.
- **No face-only stretch over about 12 s.** On a camera-only take nearly everything is a designed scene with his face in a window (`right`, `left`, `corner`, `pip`, `pipL`, `pipT`). One or two short moments of his camera full frame per chapter are right on an opinion or an emphasis line, and they make the graphics hit harder.
- **No dead space.** No small card floating on an empty stage. Fill the frame with intent. Never the same layout twice in a row. Something should change on screen at least every 3 to 4 seconds, on his words.
- **Something real on screen from a scene's first frame.** No scene opens on empty boxes waiting for his words.
- **Readable first.** Headlines 84 px or more, nothing under 24 px, at most about 10 words in a headline and 6 rows in a list. Hanken Grotesk for headlines (`.h`), Geist Mono for everything else. Orange (#ff6a3d / #ff7a50) only for the one thing that matters in the scene. Square corners on our own cards, dashed hairlines. No emoji, no decorative icons, no hype words, no exclamation marks, no rubber-stamp words, no tilted or thrown cut-outs.
- **Every reveal lands on the word it belongs to:** `S(cue("phrase", after)) - 0.1`. A reveal with no spoken anchor is a mistake. Scene boundaries are written with `at("phrase", after)` on sentence starts.
- Only `tl.fromTo(...)`; animate only opacity, filter, transforms, colours, clipPath, backgroundSize, strokeDashoffset. No CSS transform on an element GSAP also transforms (use a wrapper). No randomness, timers or fetches.
- **Verified facts only.** If he says something `facts.json` does not back, do not print it as a claim; show the real thing instead. Where his number differs from the source, show the source's number and list the difference for him. **One figure for one thing across the whole video.** On-screen words that are not his must be listed in your report.
- **Edges** (what he and the reviewers catch first): 24 px or more of clear air between any card and the face window; a label over a captured page sits on its own opaque band and never slices the page's words; a capture is cropped on a row boundary and below any dated sale banner; cards in a row share a height; items share a left or right edge.
- A clip gets a small plain label of what it is (`broll`'s `label`).
- An image shown larger than its pixel size is soft in the 4K final: an image displayed W CSS px wide needs about 2W source pixels. A 1080p clip's limit is full frame; do not zoom into it.
- The stage is 1920x1080. Keep content above y = 860 (an ASCII strip runs along the bottom) unless a full-frame clip or still covers it. Respect the face window areas in `sections.md`'s layout table.
- Honesty about our own work: never present something made afterwards as a step that was taken first, or an illustration as a measurement. Arithmetic of ours on screen says it is arithmetic.
- His links: do not show a repo page or URL of his unless he says in the take that he is linking it.

## Check your own work before reporting
1. `node tools/build.mjs --sections=NN,...` must pass. Then `node tools/cuecheck.mjs` (every cue and at phrase is found).
2. `npx hyperframes snapshot --at ...` at two moments per scene (mid-reveal and fully revealed). LOOK at every still (shrink first with ffmpeg if large) and fix: overlaps, text off the edge or under the face window, clipped text, late or missing reveals, anything dull, empty or generic. Snapshot again after fixes. Do this at least twice; treat your first version as a draft.
3. The layout check, a fixed step [Chase, 2026-11-29]: from the repo root, `python templates/charcoal/build_kit/layout_gate.py <your project folder>` (`work/<id>` for the one builder, `work/<id>/full-X` for a chapter writer; `--scenes a,b` after a fix, about 30 s). It must exit 0. Look at a still for each finding, then fix the scene, or mark the one element whose layering is meant with `data-layout-allow-overflow`, `-allow-overlap`, `-allow-occlusion` or `data-layout-ignore`. Never mark what you have not looked at. It does not replace step 2: it cannot see words inside a picture, uneven cards or misalignment.
4. Ask of every scene: would a working motion designer be proud of this frame, and does it show something real? If a scene is a headline on an empty stage, redo it.

## Report (under 300 words)
For each scene: id, time range, one line on what it shows, and any on-screen words that are not his. Then: assets you added (paths), every element you marked as meant for the layout check and any scene it named as layered, anything you could not verify or capture, and any scene you are not happy with.
