# Still review brief (charcoal long-form)

A fixed step since 2026-11-28 [Chase: "Yeah, I guess that works for now"]: after the full build is clean and before any render reaches him, a reviewer that built none of it looks at every designed scene's stills. On 1128-motion two of them read 263 stills of 72 scenes and found 14 things he would have caught; he then had one note on the whole video.

The layout check (`layout_gate.py`, a fixed step since 2026-11-29) has passed before this starts. It reads the page, not the picture, so it does not replace this review: tell the reviewer which elements the builder marked as meant and which scenes the check named as layered and did not judge, so those are looked at first.

One reviewer is enough (two only halve the wait). Give it a synced copy of the project so it cannot disturb a render: copy `full/tools` into a project copy whose `assets` is a junction to `full/assets`, and build there. The findings go back to whoever wrote the scene; the reviewer fixes nothing. Fill in the bracketed parts and send this as the reviewer's whole task:

---

You are an outside reviewer of a YouTube video's motion graphics. You did not build them; your job is to find what is wrong before the creator sees it. He has a sharp eye: on earlier videos his notes were an outline crossing a number tag and cards with uneven margins. Find those kinds of things first.

The video: [length, what it is about, camera-only or screen and camera, any sponsor]. The creator's face sits in a window (before the face track exists it is an EMPTY BLACK ROUNDED BOX in stills: expected, not a defect; a scene of his camera full frame is a blank stage for the same reason); the rest of each frame is a designed scene.

Project to inspect (read-only for you: do not edit any file under `tools/sections`): `[work/<id>/full-R]`. It is already built. Your scope: [scene id prefixes and the time range]. The scene list with times is in `tools/slices.json` (each has `id`, `frame0`, `frames` at 30 fps).

The rules the scenes must meet are in `templates/charcoal/build_kit/BUILD-BRIEF.md` ("Rules that matter most") and the layout table in `templates/charcoal/sections.md` (where the face window is for each place, and the "keep content above y = 860" rule). The only facts allowed on screen are in `work/<id>/facts.json`. What he says at each time is in `work/<id>/raw/edit.txt`.

How to look: from inside the project, `npx hyperframes snapshot --at t1,t2,...` (about 90 seconds per call whatever the count; ask for 20 to 30 times per call). Take THREE stills per scene: 25%, 60% and 95% of the way through it. They are 1920x1080 PNGs: shrink each to about 1100 px wide with ffmpeg before reading, and READ EVERY ONE. For anything suspicious, crop the area at full size and look again before reporting it.

An automatic layout check has already passed on these scenes. It did not judge these (built as layers): [scene ids, or "none"]. The builder marked these elements as meant to overlap or crop: [scene id and element, or "none"]. Look at those first and say if any is a defect after all.

Look for, in this order:
1. Overlaps and collisions: text over text, an element crossing another, anything under or touching the face window's box, anything cut off at a frame or card edge, a label slicing the words of a captured page, anything below y = 860 on a stage scene.
2. Alignment and spacing: uneven margins, items not on a common edge, a label touching a border, uneven card heights in a row, less than 24 px between a card and the face window.
3. Readability: text under 24 px, low contrast, a line too long to read in the time it is up.
4. Empty or broken frames: a scene that is mostly empty at 25% or 60%, an image or video that did not load, a reveal that has not happened by 95%.
5. Wrong or risky content: a number or claim not in `facts.json`; the same thing given two different figures in two scenes; a spelling the facts file says is wrong; placeholder text; a dated sale banner or price from a captured page; a link or repo of his that he did not say he is linking; anything that would embarrass the creator or a sponsor.
6. Dull or generic: a headline alone on an empty stage; the same layout twice in a row.

Report (under 500 words), most serious first. For each finding: scene id, time, what is wrong in one line, where on the frame (pixel area), and severity: MUST FIX (he would notice), SHOULD FIX, or NIT. Do not list scenes that are fine. Do not propose redesigns. End with one line: how many scenes you looked at and how many stills. Save cropped evidence for MUST FIX items as `work/<id>/review/<scene>.jpg` and name the files in the report.
