# Chase's editorial decisions

Apply his current instructions, then the decisions for this project, then the standing preferences here. A named reference changes only the parts he requested. Carry explicit feedback forward in his own words. Do not infer editing quality from views, retention, engagement, distribution or platform results. They cannot separate the concept from the edit.

## Every edit

- Keep the real camera pixels. Crop, scale proportionally, move, matte or mask. Never extend Chase, his clothes, body or background with generated pixels. No black bottom fade or scrim. No generated people. Never recreate evidence or present an illustration as a recording.
- Use the actual thing he is discussing whenever it can carry the beat. Trace graphic claims, prices, product names, numbers and quotes to dated sources in `facts.json`. His words trace to the recording. An unverified spoken claim can stay in the caption. Use neutral real material for the visual. Show requested dashboard panels as recorded. Keep actual credentials and unrelated private material out of frame.
- Let each visual do something the caption cannot. Preserve the words and cadence. Check the sound at a join whenever a word seems missing, especially if a transcript looks fine. Restore real speech before adjusting presentation.
- Preserve his scope in revisions. Raise a requested change that would fabricate footage or facts. For other conflicts with a house preference, his note wins. Only Chase waives a finding. Record the decision and check the result.
- If a generated illustration is appropriate, follow the workspace image instruction. In Codex use the built-in image tool directly. In Claude Code delegate image creation to Codex using the command in [intake](intake.md). Without that route use existing real assets or original code-drawn work. Respect service and cost permissions.

## Shorts

- New default from `tools/editor_defaults.json` applies at intake only. Keep the existing look on resume. Alternate shipped looks are available when requested. Choosing a look leaves the idea, timing, art direction and execution open.
- His own screen in a split fills the top exactly, `x=0 y=0 w=1080 h=960`, square edges. No surrounding card, UI frame, labels or decorative overlays. Keep key evidence legible. The split caption may meet the seam. Never fill the top with a second transcript. A graphic may own the whole frame when the thought benefits.
- **Prism.** Follow [Prism](../../../templates/ivory/build_kit/looks/prism/LOOK.md) for its own split and camera. The top 1080 × 1120 contains the animation and caption area. The presenter’s synchronized camera fills the remaining 1080 × 800 from y=1120 to the bottom. Use the real presenter only. Go full height on the animation when a demo or result needs the space. Return to the same running camera when the viewer has seen the proof.
- The camera belongs below by default. Full-screen face needs explicit permission for this short. Keep the frame clean to its bottom edge. Popout requires his request and a clean camera. Follow the specific Sky, Blueprint or Prism guide when named.
- Think about sound during direction. Execute after picture acceptance. Protect speech, proof and CTA, keep the option of silence and use the approved library. No music. A human listening decision belongs to Chase. Deliver 1080p30 unless he requests a different spec.
- In a new Short, let a chosen action read on the first play. For timed typing and counting runs [start with a light trim](../../../docs/v3/sound-study.md#start-a-new-brief). Keep explicit levels and listen for the word next to the action.

## Long form

Use [the long-form route](long.md) and its card. A real full-frame camera and a screen demonstration with a camera inset are normal here. Ask about sound at the existing storyboard decision. Use the 4K final path.

## Further context

For missing or newer decisions, check `~/.claude/projects/C--Users-Chase-shorts/memory/MEMORY.md` and only the matching entries. Keep recent explicit decisions ahead of old examples. If a source is unavailable, say what could not be verified and use the local project records. Never silently change the shared memory, global skill or another project.
