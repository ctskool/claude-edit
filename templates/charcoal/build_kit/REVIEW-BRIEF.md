# Still review brief (charcoal long-form)

Chase’s independent still review runs as each group clears its build, cues, joins and layout. Check all current designed scenes from that writer. Reuse the verified, unchanged stills whenever possible. With one builder do this after the clean build.

The layout check (`layout_gate.py`, a fixed step since 2026-11-29) has passed before this starts. It reads the page, not the picture, so it does not replace this review: tell the reviewer which elements the builder marked as meant and which scenes the check named as layered and did not judge, so those are looked at first.

Give the reviewer a frozen set of current stills or a synchronized project copy. Return findings directly to the writer for a fix and recheck. When the groups join, include new or changed designs in that coverage. The lead checks continuity and the actual motion at assembly. Fill in the bracketed parts below.

---

You are an outside reviewer of a YouTube video's motion graphics. You did not build them; your job is to find what is wrong before the creator sees it. He has a sharp eye: on earlier videos his notes were an outline crossing a number tag and cards with uneven margins. Find those kinds of things first.

The video: [length, what it is about, camera-only or screen and camera, any sponsor]. The creator's face sits in a window (before the face track exists it is an EMPTY BLACK ROUNDED BOX in stills: expected, not a defect; a scene of his camera full frame is a blank stage for the same reason); the rest of each frame is a designed scene.

Inspect [stills location or synchronized copy] read-only. Cover [scene IDs, time range, purpose, and any intentional returns or details to check]. Use `tools/selection.json` for a chapter build or `tools/slices.json` for a complete build. Each scene has `id`, `frame0` and `frames` at 30 fps.

The rules the scenes must meet are in `templates/charcoal/build_kit/BUILD-BRIEF.md` ("Rules that matter most") and the layout table in `templates/charcoal/sections.md` (where the face window is for each place, and the "keep content above y = 860" rule). Check on-screen facts against `work/<id>/facts.json` or the actual capture. Report any mismatch with the spoken take. What he says at each time is in `work/<id>/raw/edit.txt`.

Look at 25%, 60% and 95% through each designed scene. Read every still. For a scene with very few frames keep the samples within the scene. If needed use `npx hyperframes snapshot --at t1,t2,...` on the copy and batch the times. Images are 1920×1080. Use ffmpeg to reduce to about 1100 px wide and inspect suspect areas at full size. Stills establish composition. Flag anything requiring motion or listening for the lead.

An automatic layout check has already passed on these scenes. It did not judge these (built as layers): [scene ids, or "none"]. The builder marked these elements as meant to overlap or crop: [scene id and element, or "none"]. Look at those first and say if any is a defect after all.

Look for, in this order:
1. Overlaps and collisions: text over text, an element crossing another, anything under or touching the face window's box, anything cut off at a frame or card edge, a label slicing the words of a captured page, anything below y = 860 on a stage scene.
2. Alignment and spacing: uneven margins, items not on a common edge, a label touching a border, uneven card heights in a row, less than 24 px between a card and the face window.
3. Readability: text under 24 px, low contrast, a line too long to read in the time it is up.
4. Empty or broken frames: a scene that is mostly empty at 25% or 60%, an image or video that did not load, a reveal that has not happened by 95%.
5. Wrong or risky content: a number or claim not in `facts.json`; the same thing given two different figures in two scenes; a spelling the facts file says is wrong; placeholder text; a dated sale banner or price from a captured page; a link or repo of his that he did not say he is linking; anything that would embarrass the creator or a sponsor.
6. Clarity. Identify a concrete loss of meaning, missed evidence, unintended spoiler or an empty graphic that parrots the line. A sustained layout, quiet stretch or repeated motif can be deliberate. Respect the chapter’s idea. Keep taste suggestions optional.

Report (under 500 words), most serious first. For each finding: scene id, time, what is wrong in one line, where on the frame (pixel area), and severity: MUST FIX (he would notice), SHOULD FIX, or NIT. Do not list scenes that are fine. Do not propose redesigns. End with one line: how many scenes you looked at and how many stills. Save cropped evidence for MUST FIX items as `work/<id>/review/<scene>.jpg` and name the files in the report.
