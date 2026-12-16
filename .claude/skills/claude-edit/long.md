# 16:9 long form

Use `--format long`. Lead from [episode direction](creative/episode.md) before looking at scene recipes. Read the hard rules at the top of [Charcoal](../../../templates/charcoal/CARD.md). [Long-form operations](../../../docs/v3/long.md) covers chapter copies, review, cache and delivery. Only the player server is shared with Shorts.

## Cut and direct

Before the spine, inspect the original camera at about 10 seconds and choose a clean, unmasked 4:5 crop in camera pixels. If the face is already masked, stop and explain the recording issue. Use the shared spine and cut page. Listen to short removed gaps and recover clipped speech. Skip Shorts prep.

As soon as the listen starts, run `python -B templates/charcoal/build_kit/new_project.py <id> --quick --crop W:H:X:Y`. Once draft media exist, inspect `face-check.jpg` from `new_project.py <id> --check-face --crop W:H:X:Y` in that kit before using `--refresh-media`. Prepare evidence, storyboard and draft scenes in parallel. Start from the stable spoken passages. Label uncertain words and timing in the existing handoff so a later trim can be traced to every affected scene.

Plan once across the take. Use Chase's four questions in `RUN.md` and a short shared direction in `work/<id>/BUILD-BRIEF.md` or the existing handoff. Give the opening special attention. Preserve the camera and screen demonstration structure. Keep type off his full-frame face. The usual limit on a face-only stretch is about 12 seconds unless it earns more.

## Write in parallel

After choosing the direction, use [recording search and optional motion tools](../../../docs/v3/creative-tools.md) where useful. The lead can start one CPU index from the available recordings. Writers can look up individual passages, prepare crops and measure type in parallel while continuing their own chapters. Verify what the recording actually shows. Use the current cut to relocate work after trims and revisit any uncertain match. A section may mix authored layers with native scenes or use the kit alone. Inspect the preflight motion log for declared holds.

Keep the GPU available for corrected footage during the cut listen. Defer full speculative renders until the cut settles.

Use the [chapter brief](../../../templates/charcoal/build_kit/BUILD-BRIEF.md). One group per copy, parallel by default unless Chase requests a single builder. Give each writer and reviewer the absolute editor root, project path and assigned copy. Set the working directory for each command, including local clip preparation inside that copy. Pass along the spoken edges, real sources and any necessary connections. Every writer finds their own approach before opening the scene inventory. On resume, read the current direction and notes. When footage arrives or the timing changes, use [the chapter commands](../../../docs/v3/long.md#parallel-chapters) to sync active copies to the agreed cut. Keep writing while media refresh. Revisit only affected ideas.

As soon as a group is ready, build its sections in the assigned copy. With current media, run `python -B templates/charcoal/build_kit/preflight.py work/<id> --writer A` from the editor root using that copy's suffix. Cue and join checks run alongside local clip preparation. Layout follows when previews are ready. Add `--scenes first,second` for isolated feedback while writing, then check the whole group. Read each finding, including distant cue warnings. Start the existing independent stills review as each group clears its checks. Keep corrections parallel. Collect just the ready chapters and new assets in `full/`. At assembly check the joins between groups and any distant setups and payoffs using existing stills and playback. Keep the original independent coverage of every designed scene. No additional review team.

## Revise a scene

Use [fast feedback during revisions](../../../docs/v3/long.md#fast-feedback-during-revisions) when iterating on a few scenes. Run `layout_gate.py --preview-scenes` for quick layout feedback. For a small replacement still, keep the original shared file intact and use `scene_still.py` on the lead copy before staging writers or after assembly. Keep the new file outside `full/assets`. Run the usual assembled checks and visual review before sharing.

## Show and finish

Build in `full/` with `node tools/build.mjs --partial` for a pilot or `node tools/build.mjs` for the complete episode. With current footage, run `python -B templates/charcoal/build_kit/preflight.py work/<id> --partial` from the editor root. Omit `--partial` for the full episode. Require all checks to pass and reconcile timing and approvals before sharing. See [the assembly checks](../../../docs/v3/long.md#assembly-checks) for individual diagnostics and cache rules. Keep local chapter clips until assembly finishes. A matching clip or unchanged pilot scene saves rendering work only. Review and approve the whole picture separately.

Show the numbered storyboard and ask once about sound. Default to voice only, preserving any real demo audio that explains the result. Listen to the action and its response together. Keep deliberate pauses. For requested cues keep the clean narration separately. The join reads `full/assets/voice.m4a`. Supply the same length-matched mix for review and final, retain its sources and verify it after a media refresh. Recheck sound across changed cuts. A refresh copies cut audio back into the project. Reconcile any preserved demo sound or custom mix to the new timing before previewing.

Show the intro and first chapter as a pilot before committing to the rest. Follow the [player listener](application.md) for the pilot and again for the complete review. A pilot click applies only to the pilot. Warm the 4K slices while he watches. Use normal priority unless he is recording. Address only his notes.

On his approval of the full current review, use `render_slices.py work/<id> --rev final --res 4k` from the kit as described in [the guide](../../../docs/v3/long.md). If he approved in chat, capture his words against that exact picture. Never fabricate a quote or infer scope from a legacy file. Preserve prior finals. Use the next available revision on a requested change. Verify the sole -14 LUFS 4K delivery. Provide local links, chapters and captions as requested. Publishing requires explicit direction.

### Showing revisions

If the user wants to find the edits on the timeline, [mark the revised ranges](../../../docs/v3/highlights.md) against the exact picture after the round. Use the new frame positions and short labels that describe what changed. Verify the bars in the player and share its full link. A highlight carries no approval.
