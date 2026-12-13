# Requested openings and alternate looks

Use this only when Chase asks. For hooks 2 and 3, start with the approved first cut. If he asked for a visual comparison on the same words, preserve those words and vary only the requested dimensions.

## Direct the new opening

Read [creative direction](creative/direction.md) against the new take before studying the first graphic's implementation. Design the opener around this hook's own words and what the viewer can discover. Keep the shared body's editorial decisions, proof and cadence. Give each extra hook a distinct whole-video palette and a different caption font. These are Chase's editorial preferences. No posting results enter the decision.

Hook 1 uses the project's own look. His usual three choices are `charcoal` (warm dark grey and orange), `charcoal-light` (warm off-white with dark text and orange) and `inverse` (orange with black and cream). Rotate the other two between openings. Respect a named look. Inverse keeps white caption text on black. Charcoal-light shares Charcoal's caption type by default, so for a variant use a different bundled face such as Inter or Hanken Grotesk and mention that choice. Verify the rendered font and line widths. Use `paper` or `cobalt` only when requested.

## Build separate revisions

1. Read the approved project's status and the real first body frame. Preview the target on a working copy. `python -B tools/project.py variants <source-id> --look charcoal-light --look inverse` finds project colors a look may miss. For a new look, substitute its name. The kit remaps scene markup and timeline JS. It leaves the project's own stylesheet intact. Resolve fixed UI colors in the working sources. For instance, a neutral bar using `var(--bd)` and a value in `var(--ink)` can survive the shift to a light ground. Preserve intentional footage, logos and brand colors.
2. Give each hook its own `python -B tools/project.py init <id>-h2 --look <look>` and media workspace. In Codex include `--codex`. Carry across the authored body and needed assets only. Keep the original intact. No copied session cursors, approvals, review stores, output receipts or inherited sound decisions. Follow [the spine](spine.md) on the actual takes. Keep the new join on the spoken clock. Listen for a clipped word or a repeated syllable. Recompute word indices, beats, camera and cue times on the new clock. Check any offset at both ends of the body.
3. Use [short build](short-build.md) with the new run's own plan and source files. On the built project use `variants <id>-h2 --look <look>` to check that specific look again. For a quick optional reading of settled text on flat fills, use `node tools/beat_check/contrast.mjs work/<id>-h2/v2/editorial` ([scope and limits](../../../docs/v3/contrast.md)). It cannot judge moving or uncertain backgrounds. Inspect a settled frame per scene, the opening in motion and the new join. Check the bar labels, caption fit, strokes and each light card. An apparent double cut can be a white card arriving with a second `cutIn` movement. Try landing it already composed. Keep the output checks.
4. Follow the existing [review](short-review.md), [notes](short-notes.md) and [finish](short-finish.md) path for this exact picture. Preserve good sound ideas where they still land. Author the changed opening and time each retained event to the actual action. Each version needs its own checked mix and matching decision. Leave earlier files in place. Delivery chooses an unused name. Publishing is separate.

## Named aesthetics

Read the named card under `templates/ivory/build_kit/looks/<look>/LOOK.md` after choosing the idea.

- **Collage.** Use when named. Mark title, number and main stat with `cq-title`, `cq-num` and `cq-stat` where appropriate. Name the cutout. Preserve the paper, red marks, Arial Black and 12 fps stepping. Inspect and explain intentional jitter separately from an actual flash or jump. Never dismiss an unexplained SPIKE.
- **Neo-brutalist.** Use when named. Keep the cream dot grid, outlined cards and hard shadows. Reserve yellow for the important detail. Inspect any inline hairlines, white flashes and thick edges.
- **Blueprint.** Use when named. The drawing leads the action between regions. Build with its own spec and engine. A kit recolor cannot produce this motion.
- **Sky.** Use when named. Let the guide act on the key word, then clear the proof. For requested skies see its card and `skies.py`. Keep every new version separate and check the colors against the evidence on screen. Do not use a distance measurement to choose the edit.
