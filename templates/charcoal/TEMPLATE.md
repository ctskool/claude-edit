# Charcoal template

Chase's long-form look: a 16:9 video for YouTube. The base is his camera full frame and his screen full frame with his face in a corner; designed graphics on a charcoal stage come in per idea, beside his real face in a window. [Chase]
Use [episode direction](../../.claude/skills/claude-edit/creative/episode.md) and the hard rules in [the card](CARD.md) first. This page describes the look and the choices that still belong to Chase.
His words on the first video in it, 2026-11-09: "we did a really good job in terms of the sort of motion graphics we use, the general aesthetic style", "it gave it some character", "overall it was really solid". He asked for it to be kept in `/claude-edit`.
Layout numbers here and in `sections.md` are at 1920x1080. The final is the same page at twice the density, 3840x2160 at 30 fps. [Chase: "render all of this in 4K"]

## Current V3 route and early trials

- **Two real videos went through it.** `work/1109-fable` (10m41s, a talk: graphics beside his face throughout) and `work/1110-slop` (16m18s, a screen demo: face and screen base, graphics per idea). Both approved, 4K finals rendered voice only. [Ours]
- **V3 uses the [long-form route](../../.claude/skills/claude-edit/long.md).** The lead directs the episode. Chapter writers work in parallel. Use `to_player.py` to load the review and follow [the decision](../../docs/v3/long.md#the-decision) for the current picture. A pilot click covers the pilot. A full-picture click needs no confirmation in chat.
- **The kit was proven on a copy, twice.** 2026-11-09: 1109-fable's sections built all 72 scenes byte for byte. 2026-11-11: 1110-slop's sections built all 62 scene pages and all 62 slice keys identical to the approved video's, and rendered through the GPU route. `CARD.md` lists what was and was not shown. [Ours]

## What makes it charcoal

- **The Keep list holds on every frame.** [Chase]
  Charcoal ground `#1a1917`. Text `#ebe8e0`, greys `#aaa69d` and `#77736a`. One orange, `#ff6a3d` as a fill and `#ff7a50` as text, only on the one thing that matters in the scene.
  Geist Mono for nearly everything, Hanken Grotesk for headlines. Square corners on cards, dashed hairlines `#423f3b`.
  An ASCII ground strip along the bottom 190 px (Geist Mono 22 px, `#77736a`), drifting slowly, never behind text.
  Why: he picked this from six style stills, then the texture from six more ("i love 4 its subtle enough"). Met when: a frame from any scene matches the kit's `COMMON` styles with no new colour or font.
- **The base is his face and his screen.** [Chase, 2026-11-11] "a lot of this should just be like my face and then the screen." Two shots with hard cuts: his camera full frame when he talks, his screen full frame when he shows something, his face in a corner window (360 x 450). Graphics "here and there where it makes sense".
  Why: on 1110-slop the talk layout (graphics on a stage, small corner face) was forced onto a demo; he called it "so much dead space" and nearly asked to restart. Met when: `kit.mjs` `shots()` carries every stretch that has no graphic.
- **In the middle of an explanation, no face-only stretch over about 8 s.** [Chase, 2026-11-11 and 2026-12-22] Face-only stretches of 20 to 45 s with "no additional information" are a problem: "people want to see something". A sentence or two to camera for emphasis is fine.
  Met when: every longer stretch to camera has a graphic for its idea, or a reason in `RUN.md`.
- **Never text over his full-frame face. No slow push on a screen recording with nothing else changing. No floating card on an empty stage.** [Chase, 2026-11-11] "That looks terrible"; "I don't know why we have these subtle sort of zoom ins". Zooms and soft transitions are fine when they have a reason.
- **Beside a designed scene his face is in a window.** [Chase] A 4:5 crop of his real camera, 480 x 600 large (right or left) or 258 x 322 in the bottom-right corner. Rounded corners, radius 113.
  Why: he asked for "my face popping up" beside the graphics, and picked the rounded window ("B") on the pilot. Met when: `sections.md`'s layout table holds and nothing covers the window.
- **He hears the cut before graphics exist, sees stills before anything renders, and reviews by segment.** [Chase, 2026-11-11] He expected a note to cost minutes ("not make this a 5-hour process"). The cut listen takes his timing notes; the storyboard (`build_kit/storyboard.py`) is approved by number; the player groups notes by named segment. A segment can hold a whole demonstration. Rendering is by slice.
  Met when: a note on one graphic re-renders one slice.
- **No label on his face, no banner, no brand bar.** [Chase] "id get rid of the corny chase came thing"; "no banner".
  Why: cute fake labels read as corny to him. Labels that carry real information (the rule number, the docs URL) stay. Met when: every label on screen names something real.
- **Readable first.** [Chase] "we really just want this to be readable", "easy for people to follow and watch".
  Met when: `sections.md`'s size floors hold: headlines 84 px or more, nothing under 24 px.
- **Real sources.** [Chase] He asked for "real pulls from the docs page". A docs pull is a real screenshot with the quoted sentence highlighted where it really sits. Numbers come only from `work/<id>/facts.json`.
  Why: `HOUSE.md`'s verified-facts rule. Met when: every figure and quote on screen traces to `facts.json` or a capture.
- **Let speech motivate reveals.** Anchor them to what he says with `cue("...")`. Give a complicated screen time to read.
- **Design across the episode.** Start with [episode direction](../../.claude/skills/claude-edit/creative/episode.md). Use real evidence, the shared look and a clear story to connect independent chapters. Writers can introduce new scenes, hold a working shot or develop the same idea over time.
- **Voice only is an acceptable final.** [Chase] 2026-11-09: "with no sound effects, it's still just fine".
- **Full-frame face is a base shot here.** `template.json` sets `full_face` true. [Chase, 2026-11-11: picked "Full-frame hook + outro", then asked for face and screen as the base] Long-form only; shorts keep their own rule.

## Open decisions: flag them, never settle them here

- **Sound in long form.** Ask once at the existing storyboard. Voice only is the default. Protect any sound that is part of the demonstration. If requested, plan a coherent pass across chapters on the agreed timing and protect the clean narration. Follow [the long-form route](../../.claude/skills/claude-edit/long.md). The old Shorts cue file alone cannot change a Charcoal mix.
- **The window's corners with a clean camera.** Radius 113 was picked while the camera file had OBS's circle mask baked in. With an unmasked camera a wider or square window becomes possible. His call.
- **Shorts use this look too, as a second look on ivory's kit.** [Chase, 2026-11-10: "couldn't we say that's now one of our styles? Because it did a good job of that."] It lives in `templates/ivory/build_kit/looks/charcoal/`, on ivory's split layout, not this folder's 16:9 kit. Its chip, counter and ground-band placement are calls he has not ruled on.
- **Spoken lines that differ from the source.** On 1109-fable they were logged in `RUN.md` and he never answered. Proposed, not a rule: put them in the cut report so a retake is still cheap.

## Read order

**Long-form chapter writers and reviewers read only their brief in `build_kit/` and the episode brief.** The table is for the lead and for work on the template itself.

Set the direction for the whole episode and each writer’s task before opening the visual references below. Each writer invents a way to show their passage before consulting the scene inventory.

| # | File | What it decides | Read by |
|---|---|---|---|
| 1 | `templates/HOUSE.md` | Standards for every template. Its 9:16 numbers do not apply here; its non-negotiables do | Shorts, and work on the template |
| 2 | `templates/story.md` | Which lines survive the cut | Spine only |
| 3 | `templates/charcoal/TEMPLATE.md` | This page | Everyone past the spine |
| 4 | `templates/charcoal/sections.md` | What goes on screen, layout, style, how a section file is written and checked | Director, section writers, reviewers |
| 5 | `templates/charcoal/CARD.md` | The one page: rules, flow, commands, the scene kit, rendering | Whoever builds or renders |
| 6 | `templates/charcoal/build_kit/README.md` | Reference for each kit script | When the card does not answer it |

- **Chase wins every conflict.** [Chase] Then `HOUSE.md`'s non-negotiables, then this page, then `sections.md`.
- **The look's numbers live in `build_kit/tools/kit.mjs` and `build.mjs`.** [Ours] If a rule file quotes a number and the kit differs, the kit wins and the gap gets flagged. Why: two copies drift.

## What charcoal owns

| Owned by charcoal | Owned by the spine, once per raw |
|---|---|
| How to show each idea and when to hold a shot | The cut, transcript and voice audio |
| Where the face window sits and when it moves | Word timings and BIG joins |
| How each capture is shown | Verified facts in `work/<id>/facts.json` |
| Chapter titles and the chapter list | The clean camera cut |

## The flow

Follow [the card](CARD.md) for the face check, cut listen, facts, storyboard, pilot, full review and 4K delivery. Begin independent chapter work while Chase listens. He can accept the current complete picture in the player or in chat. Keep the pilot decision separate.

For the upload: `out/<id>-<rev>-chapters.txt` is the chapter list. Captions: `python tools/words_srt.py work/<id>/full/assets/words.json <out.srt>` after fixing the transcript's known slips. Titles and thumbnails: `/yt-package`.

## Where the details live

| Detail | Source |
|---|---|
| Palette, type, components, motion helpers | `build_kit/tools/kit.mjs` |
| Stage, ground strip, face window places, slices and their keys | `build_kit/tools/build.mjs` |
| Rendering, storyboard, player load, face track | `build_kit/render_slices.py`, `storyboard.py`, `to_player.py`, `face_track.py` |
| Two approved section files to match | `build_kit/examples/` (another video's content: read, never copy its facts) |
| The first video (a talk) | `work/1109-fable/full`, `work/1109-fable/RUN.md` |
| The second video (a screen demo; the current flow came from it) | `work/1110-slop/full`, `work/1110-slop/RUN.md` |
| The style stills he picked from | `work/fable-prompting/styles/out/` |
