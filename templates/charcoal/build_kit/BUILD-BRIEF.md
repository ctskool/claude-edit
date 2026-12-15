# Long-form chapter brief

## What the lead passes on

Use [episode direction](../../../.claude/skills/claude-edit/creative/episode.md) once across the take. Share the short direction from `work/<id>/BUILD-BRIEF.md` or the existing plan, who it's for, the recording type and Chase's exact requests. Give each writer its project copy, chapter file(s), unique prefix, two precise boundaries (usually `at()` expressions), the nearby words, available evidence, what the audience knows coming in and what the following chapter can rely on. Point out any real dependencies, protected decisions or surprises to save. Share an idea that needs to travel across chapters in the smallest useful terms. Each writer decides how it appears.

Start ready groups together. See [chapter setup and checks](../../../docs/v3/long.md#parallel-chapters). Record the start and stills pass for each group in `RUN.md`. Only the lead assembles the episode and coordinates any added sound. The existing four plan questions cover ambition, raw material, technique and an independent check.

## Writer, before the kit

Read the project direction and [your part of the episode guidance](../../../.claude/skills/claude-edit/creative/episode.md#writer). Read the **hard rules** at the top of [the card](../CARD.md). Use `raw/edit.txt` around both edges, the real take, `facts.json` and the material itself. If there is a `MEDIA.md` use it to find available clips and stills. Check actual captures before designing.

What can the viewer discover in your passage? Imagine different ways to make that happen. Choose the one that earns attention here. You own the approach, rhythm and visual design within Charcoal. A new idea can carry several sentences or change as the explanation develops. A real demonstration can hold while someone follows it. Use an intentional return where it changes what we understand. Keep an opening specific to this footage and spend exceptional care on its first 30 seconds. No required scene sequence, layout rotation or change interval.

Now read [the technical guide](../sections.md), `tools/kit.mjs` and any project `tools/local.mjs`. Use what helps. If the kit lacks the right move, invent it within your section. A previous edit is an optional implementation reference after choosing your idea.

## Work in your copy

- Write only your assigned `tools/sections/<number>-<name>.mjs` files in `work/<id>/full-X`. Only a solo builder works directly in `full`. Keep new helpers in your section. Do not edit shared code, another group's files or existing assets.
- The setup command gives you private artwork folders. Treat the existing tracks as read-only. Prefix every new file, scene ID and element ID with your assigned prefix. Put new material only in your own `assets/stills/` or `assets/media/` and name any files loaded dynamically in your handoff. The lead collects referenced material with the section. On a legacy shared folder, stage additions separately.
- Follow the workspace image instructions. Use footage and captures you are authorized to use. When appropriate the kit's `capture_page.mjs` can capture a real public or local page. Inspect it for banners, logins, private details and stale offers. Never expose Chase's repo URL unless he says he's linking it.
- Anchor scenes on `at("phrase", after)` and match the actual transcript spelling, including mishears, in `cue()`. Use correct spelling on screen. A project helper such as `design()` can split at BIG joins when available. Keep footage at the intended speed. Clip elements use `data-vs data-vd data-vf muted playsinline`. Keep the face area clear even if it is an empty box before camera media arrive.

## Rules that matter most

- Show something real from the first frame. A graphic earns its place through information, evidence or a useful explanation. Avoid panels repeating his sentence, filler and dead space. No type on the full-frame face. A face-only stretch beyond about 12 seconds needs a reason.
- Respect the real demonstration, any shot list, the face window and the layout table. On a 1920×1080 stage keep content above y = 860 unless covered by full-frame media. Leave at least 24 px between a card and the face window. Keep aligned edges and even margins. Labels on a capture need an opaque band clear of its words. Crop at row boundaries. A clip gets a small descriptive label.
- Readability comes first. Headlines start at 84 px in Hanken Grotesk and other type at 24 px in Geist Mono. Use orange for the thing that matters, square corners and dashed hairlines on our cards. Avoid decorative icons, emoji, hype, exclamation marks, rubber stamps and thrown or tilted cutouts. Stills need 2 source pixels per displayed CSS pixel at 4K. Never blow up a 1080p clip past full frame.
- Time reveals to the relevant words. Use deterministic `tl.fromTo(...)` and supported properties from [the guide](../sections.md). No CSS transform on an element GSAP transforms, randomness, timers or fetches.
- Source figures and quotes in `facts.json` or a real capture. Use the verified figure consistently throughout. Flag any discrepancy with the take. Distinguish illustrations, calculations and reconstructions honestly. Never stage a later result as earlier evidence.

## Check and hand back

1. In your copy run `node tools/build.mjs --sections=NN,NN` with your chapter numbers and `node tools/cuecheck.mjs`. Resolve missing cues. When draft footage is ready, run `python -B tools/make_clips.py --all` in that copy for actual video previews. Rebuild after edits. The current times for your stills are `frame0 / 30` through `(frame0 + frames - 1) / 30` in `tools/selection.json`.
2. From the root run `python -B templates/charcoal/build_kit/joins_check.py work/<id> --writer X` and `python -B templates/charcoal/build_kit/layout_gate.py work/<id>/full-X`. Both must pass. Inspect each finding. Mark intended layering on the specific element only. While refining a fix, use `--preview-scenes a,b` for isolated feedback. Recheck with `--scenes a,b` in the built chapter before handoff. The lead rechecks all joins together.
3. Take mid-reveal and resolved stills with `npx hyperframes snapshot --at t1,t2,...` in your copy. Batch times. Inspect every one and improve the draft. Recheck after fixes. Include every changed scene in the independent [stills review](REVIEW-BRIEF.md) as your group finishes.
4. Hand back a short report. Include scene IDs, ranges, what viewers see, words that aren't his, sources, new assets, any connection needing attention and unresolved concerns. List layered scenes and elements marked as intentional. Mention sound ideas only if they would help the whole. Keep moving independently. Leave any added sound pass and the episode render to the lead.
