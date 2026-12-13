# House standards

Every template reads this one file and may add to it, for `/claude-edit`. (untested on ivory) Chase wins any conflict. [Chase]
His sources: STYLE.md "Chase's house rules" and his saved notes. A source tag is not an approval.
Only Trial ideas are off. "(untested on ivory)" rules are active here, but yield to every [Chase] rule and measured STYLE.md number.
Layout numbers here and in STYLE.md are at 1080x1920. Double them on the 2160x3840 canvas. Seam rows: `ivory/layout.md`.
Restate any frame count in seconds, then snap once to the output grid. [Ours]

## The product
- **Raw in, finished edit out.** New Shorts use the Ivory kit and default to Charcoal. The selected look and actual footage guide the edit. The vertical screen rule is in [LIGHT.md](ivory/LIGHT.md).
  Explore opening ideas against the footage before choosing components. Present the chosen direction at the existing pilot.
- **The spine runs once per raw. Each template owns its assets and edit style.** [Chase]
  Why: facts and the cut must match across versions. Met when: a second template re-runs no transcript, cut or audio step.
- **A template may override pacing.** [Chase] Today it does so by taking listed trims before graphics, one template per output. [Ours]
  "Never re-cut from raw" is a proposal waiting on his yes. Why: a blend is no one version anyone can check. Met when: the run names one template version and its trims.
- **Deliver Shorts at 1080p30 by default.** [Chase, 2026-11-24] Use 4K30 or 4K60 only on request. Keep timestamped notes in the player. No CapCut draft. Sending and publishing require separate instructions.

## Build path for Shorts

1. Follow [the spine](../.claude/skills/claude-edit/spine.md) for sync, cut verification, the cut listen and draft prep. Use [creative direction](../.claude/skills/claude-edit/creative/direction.md) before opening the kit.
2. Follow [short build](../.claude/skills/claude-edit/short-build.md) for the needed source sizes and the chosen engine. In `beats.json` keep `layout_hint`, `hint_why` and `visual {type, why}`. Check each beat's words, layout, evidence, hold and join cover. The kit's `plan.json` carries stable event IDs, `cta_start` and `proof_span` times.
3. Use [short review](../.claude/skills/claude-edit/short-review.md) for the voice-only picture and verified player link. Run one heavy render at a time.
4. After picture approval use [short finish](../.claude/skills/claude-edit/short-finish.md) for sound, the listening decision and delivery. Keep sound-only notes off the picture path. Sky and Blueprint use their own engines.

## Non-negotiables
- **Real footage only.** Crop, scale, move, mask or matte his real pixels. Never generate, stretch, mirror-tile, inpaint or extend him or his background. [Chase]
  No generated people, AI cold open or lip-sync. Why: fabricated pixels look fake. Met when: every face or body layer traces to `raw/cut.mp4` or `raw/cam_cut.mp4`.
- **No bottom fade.** No dark fade, floor gradient or scrim. His body runs off the bottom edge in real pixels at every scale. Too tight? Make him bigger or re-layout. [Chase]
  Why: a fade reads as a floating head in a void. Met when: the bottom edge shows camera pixels wherever he is on screen.
- **No full-screen shot of just his face unless a template or Chase turns it on.** For each run, `allow_full_face = template.full_face OR his request for this edit`, default false. Skipping a page or running auto or lock mode grants nothing. [Chase]
  A template opts in through `templates/<name>/template.json`. Ivory does not. Why: he wants them only in certain templates, or when he asks. Met when: `RUN.md` and `plan.json` record the result and its source, and with it off no beat uses `assets/face_full.mp4`.
- **Verified facts only.** Every number, name, price and quote on a graphic traces to a source. No fake "test" slides. [Chase]
  One test everywhere: a figure needs a `facts.json` entry with source and date. His quoted words trace to `raw/cut_words.json`. [Ours]
  The transcript proves only what he said, so an unverified spoken figure stays off graphics and gets flagged. [Ours] Why: one wrong figure breaks the proof. Met when: each fact passes.
- **Safe zones for 9:16.** Ivory: graphics in y 120-880, x 60-1020. Chip on the seam at y 960 in split, y ~1480-1570 on takeovers. [Ours]
  Why: this is STYLE's measured area. Met when: measured on the render, on every entrance's first frame and every hold.
- **Switch on what is said, never on a quota.** Every sound marks an event and rotates. [Chase]
  Why: he rejected hard quotas and repetitive sound. Met when: each switch cites its line, and no sound plays twice in a row.
- **Generated illustration.** Follow the [host-specific image route](../.claude/skills/claude-edit/intake.md). Use the built-in image tool in Codex. In Claude Code use Codex for image jobs. Never fabricate evidence or people.
- **Donor rules may pass in. Donor looks may not:** no near-black grid, 12 fps stepping, bloom, grain, glow, scan lines or CTA components. [Ours]
  Why: copying a donor's process must not change the look. Met when: none of these appear in any composition.

## Popout bottom [Chase]

- **Popout is a bottom option.** [Chase, 2026-11-02] “every one of them could have the pop out version of it.” Split beats put him in a rounded card that runs off the frame's bottom edge, with his real cut-out rising above the card's top. Full-graphic beats and full-face beats when `full_face` allows them stay unchanged.
  Why: a different look on rules he already trusts, without a new routine. Met when: the template's `template.json` has a `popout` block and `plan.json` records `bottom` and `bottom_source`.
- **Per edit, `bottom` is `split` unless Chase asks for popout.** Keep his words in `RUN.md`. Copy `bottom_source` from intake or use `revision: <request>` on a later switch, which affects the whole video. The kit supports popout with a clean camera. Sky and Blueprint do not currently implement it.
- **The kit uses `tools/popout.py`.** It measures where his head sits across the video, crops the clean camera and makes the cut-out with `tools/matte.py`. It picks the largest size whose highest head position still clears `clear_y` and puts the card edge 65 px under the top of his head.
- **A template gives only its own parts.** In its `template.json` `popout` block: `card_x`, `card_w`, `clear_y` (the lowest edge of its seam caption plus a margin, which his head never crosses), `radius` and `card_css` (its card look). Its build kit swaps in `popout.css`, `popout.markup`, `popout.twin` and `popout.roots` when `plan.json` says `bottom: popout`.
- **Faces stay out of the platforms' caption block.** TikTok and Reels cover roughly the bottom quarter and a right-hand button column. `popout.py` warns when his face centre falls below y 1440. Why: Chase, on the first small popout: "you'd barely be able to see me."
- **A bad cut-out means split for that video.** A halo, flicker or missing fingers on the edge: use split, never ship the edge. `popout.py` flags cut-out area jumps between sampled frames. Check them by eye.
- Proof: `work/1030-2-popout/POPOUT.md`. Chase picked the size from four mocks (variant 2).

## Warn only, until Chase rules
Active but untested. A miss is logged as a warning, unless the defect list below names it. [Ours]
- **Platform bands.** No key content in the top 200 px or bottom 300 px, so y 200-1620. His body may run past it. (untested on ivory)
  Why: platform UI covers those bands. Met when: ink above y 200 or below y 1620 is logged. STYLE's safe area stays the hard rule.
- **Face and caption stay clear.** No ink on his face, hair or the caption band. The graphic gives way first. No room in a tight take: flag it. (untested on ivory)
  With `full_face` on, his title or chip on the shirt stands. [Chase] Why: a card on the hair reads as a mistake. Met when: no sampled frame shows ink on either.
- **Readable means whole, big and flat.** The words being read hold still. Past 1.5 s something else keeps moving (STYLE.md). (untested on ivory)
  Why: a clipped or tilted screen proves nothing. Met when: at phone size, nothing the viewer must read is cut off.
- **On the word, measured on the render.** Picture, caption and sound land on their word. A designed lead gets named. (untested on ivory)
  Why: a clock error can pass every still. Met when: render-pixel events match word times. No such check yet means UNVERIFIED.

## Defects versus taste
- **A defect is provable from evidence. Everything else is taste.** (untested on ivory)
  Why: defects are finite, and taste never converges. Met when: every defect names a frame or timestamp, expected and actual.
- **Claude finds the defects. Chase's pass is taste. He has final say on which is which.** [Ours] (untested on ivory)
  Why: each defect he spots costs him a watch and a message. Met when: each defect note he gives adds a check or a named gap.
- **Measurable defects get checks, not more written rules.** [Ours] (untested on ivory)
  Why: a written rule does not stop a defect. Met when: each new check shows red on an old render before it is trusted.
Only these are defects:
- A broken non-negotiable, or anything under "Chase's rules and rejections" in a template's ledger, shown by a frame or a count.
- Copy: a typo, clipped text, wording that differs from the plan, or content outside its card.
- Caption: a wrong, dropped or uncaptioned word. Timing: a graphic off its word, or a readable graphic held too short to read.
- Render: a one-frame flash, black frame, frozen video, double cut, or a state snapping back at a clip join.
- Depiction: a visual that does not show its line, a half-loaded screen, or an annotation off target. Story order: a payoff before its proof.
- Coverage: a request line or template requirement with no evidence.

## Review contract
Check the complete review render before the player handoff. Keep the cut listen and pilot at their usual stages. [Ours]
- **Required checks end PASS, FAIL or UNVERIFIED. Missing evidence is never green.** Fix failures before delivery. Only Chase can waive a finding in the player. [Ours]
  A deviation is a logged waiver, never a sentence in a report. [Jason] (untested on ivory)
  Why: green checks can give false confidence. Met when: each result is tied to its inputs and the exact file.
  - Black frames, audio stream, loudness: `tools/gates.py`. Read its findings, not its verdict.
    `black`, `audio`, `loudness` and `true-peak` count. `frozen-band`, `hold`, `freeze` and `layout-run` only warn, and need a 1080x1920 file.
  - Kept words: `rawcut.py verify`, read as `story.md` says. Picture structure and the full_face setting: `tools/motionlint.py <index.html> --pack editorial`.
  - Flash scan: `tools/flash_scan.py`, with every planned switch and card swap as expected cuts.
  - For the editorial kit after picture approval, run `python tools/sound_mix.py check-sheet <project>` for placement, palette, rotation, source-file share, event coverage, CTA/proof spans and revision. For Sky and Blueprint use the [look sound checks](../docs/v3/sound.md).
  - For kit stems run `python tools/sound_mix.py check-mix <project>`. The range is 10–26 LU under speech. Density above 8 cues per 30 seconds warns. Deliberate silence needs an `empty_reason`.
  - Delivered sound and duration: `python tools/sound_mix.py check-media out/<base>.mp4`, bound by `out/<base>-delivery.json`. `deliver.py` runs all three for finals and preserves the unchanged `finish.py` mastering step.
  - Final-audio re-transcribe, caption checks: UNVERIFIED until built, so step every cut frame by eye. How it sounds: UNVERIFIED until Chase listens.
- **One discovery round, never a second. Re-checking a repair is not a round.** Unfixed findings go open in the handoff. (untested on ivory)
  Why: a repeat round oscillates. Chase's taste rounds are a separate loop and stay unlimited. Met when: the run logs one round.
- **One independent visual review.** Use the [short review procedure](../.claude/skills/claude-edit/short-review.md). If `finish.py` ends its sheet at 48 seconds, cover the rest too. Check motion and joins on the actual render. Label unseen stretches UNVERIFIED. The existing builder checks claims on full-size frames. Each kept finding needs an item, frame, expected and observed state. A frame contradicting a software check is a check bug.
- **Banned findings, discarded unjudged:** redesigns, "this could be better", another template, different copy phrasing, motion-feel opinions,
  more or fewer graphics unless a required item is missing, and any redesign of the template's own spec. (untested on ivory)
  A spec conflict is not banned: two lines that cannot both hold, or a rule breaking a [Chase] rule, goes out with the exact lines. [Ours]

## Chase's notes
- **Use the player's `notes.jsonl` ledger.** The player records scope, timing and revision. Follow [short notes](../.claude/skills/claude-edit/short-notes.md) on his go-ahead. Recheck affected work and keep the picture stable during sound revisions.
- **"Slightly" is one notch, about 15 to 20%, on placement or size. "Go back" means the approved version exactly.** [Jason] (untested on ivory)
  Why: a placement note is never a redesign. Met when: a revert is proven identical. A note covers what he named, nothing more. [Ours]
- **Verify the exact approved inputs and delivered file.** A checked candidate can be reused when it still matches. A material change goes back to Chase. Never quit CapCut or restore over his hand edits. [Ours] [Jason]

## Handoff report
Short enough to read before watching. Claim only evidence gathered: what changed and the file, each required check as PASS, FAIL or UNVERIFIED for this exact file, and what is still open (unfixed findings, waivers, placeholders, anything a take created). [Ours] Why: he must see what is proven.

## What becomes a rule, and locks
- **Only Chase's yes writes a rule, with his note attached.** Hand edits outrank approvals, which outrank Claude's calls. [Ours] (untested on ivory)
  Why: the final state wins, and an early choice he corrected is an anti-pattern. Met when: each new rule cites its note.
- **Never a rule:** per-shoot measurements (face, seam, framing, fills), brands, keywords, delivery names, a device seen once. (untested on ivory)
  Why: counts, timestamps and shares are outcomes, never targets. Met when: each job re-measures its own shoot.

## Trial ideas, off until Chase says yes
- A handoff part listing what no reviewer was shown, opening with "Nobody listened to the audio". (untested on ivory)
- Reading means show the source, explaining means show him. Matching words stands in for his gaze. (untested on ivory)
- A highlight wipe timed to reading, proven first on a real capture. (untested on ivory)
- A short black title box at the top of the upper panel, captions staying on the seam. Copy the form only. (untested on ivory)

## Open decisions: Chase owns each one, so keep current behaviour and flag it
- Loudness target. Caption chunk length. Tail padding. Hook line moves. Whether isometric scenes stay.
- Real captures versus rebuilt cards as ivory's default. Current rule stands: rebuilt vector UI cards, real artifacts, verified numbers only.
- Also unanswered: the one-minute cut listen. Safe-zone top: ivory's y 120 sits inside the y 200 band, and STYLE.md stands until he rules.
- A spoken, unverified figure on a graphic. Review at preview size or on the publish grid. "Never re-cut from raw". Each file's own flags.
