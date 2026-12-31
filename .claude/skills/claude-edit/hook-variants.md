# Requested openings and alternate looks

Use this only when Chase asks. For hooks 2 and 3, start with the approved first cut. If he asked for a visual comparison on the same words, preserve those words and vary only the requested dimensions.

## Prism on the same recording

To show five edits moving into Trial Reels on screen, use [the Content OS sequence](../../../templates/ivory/build_kit/looks/prism/LOOK.md#carry-one-edit-across-the-split). That creates a single scene inside the edit. Only prepare separate versions or drafts on request.

For a Prism skin or a set on one approved cut, use [Make Prism versions](../../../templates/ivory/build_kit/looks/prism/LOOK.md#make-prism-versions). Choose Original, Frost, Arcade, Dusk or Paper. “All five” uses the default set. Keep the opening action, capture, live camera, words, font, caption timing, evidence and approved audio fixed for this comparison. Start with matching stills, then build the local movies and synchronized viewer with the Prism kit’s `editions.py` and `gallery.py`. Check the actual frames and mix before delivery. Stop here for a skin change.

For a separate test of the opening on the same words, keep the selected finish. Vary the action on the first spoken beat and reconnect to the same approved body. Keep a matching control for each finish. Follow [Compare opening actions](../../../templates/ivory/build_kit/looks/prism/LOOK.md#compare-opening-actions) to review Drag, Fold, Paste or custom actions with `openings.py`. For multiple finishes, combine the comparisons using `--compare`. A request to test different recorded hooks follows the next section.

For [local Trial Reel drafts](../../../templates/ivory/build_kit/looks/prism/LOOK.md#draft-trial-reels-locally), run `trial_drafts.py` on the reviewed full-length gallery. Keep one shared caption. Test the finishes first and then the new actions in the selected finishes. If the controls have already run, use only the follow-up file. Run `--verify` and show the user the files and caption. Publishing requires separate approval.

## Direct the new opening

Read [creative direction](creative/direction.md) against the new take before studying the first graphic's implementation. Design the opener around this hook's own words and what the viewer can discover. Keep the shared body's editorial decisions, proof and cadence. Give each extra hook a distinct whole-video palette and a different caption font. These are Chase's editorial preferences. No posting results enter the decision.

Hook 1 uses the project's own look. His usual three choices are `charcoal` (warm dark grey and orange), `charcoal-light` (warm off-white with dark text and orange) and `inverse` (orange with black and cream). Rotate the other two between openings. Respect a named look. Inverse keeps white caption text on black. Charcoal-light shares Charcoal's caption type by default, so for a variant use a different bundled face such as Inter or Hanken Grotesk and mention that choice. Verify the rendered font and line widths. Use `paper` or `cobalt` only when requested.

## Build separate revisions

1. Read the approved project's status and the real first body frame. Preview the target on a working copy. `python -B tools/project.py variants <source-id> --look charcoal-light --look inverse` finds project colors a look may miss. For a new look, substitute its name. The kit remaps scene markup and timeline JS. It leaves the project's own stylesheet intact. Resolve fixed UI colors in the working sources. For instance, a neutral bar using `var(--bd)` and a value in `var(--ink)` can survive the shift to a light ground. Preserve intentional footage, logos and brand colors.
2. Give each hook its own `python -B tools/project.py init <id>-h2 --look <look>` and media workspace. In Codex include `--codex`. Carry across the authored body and needed assets only. Keep the original intact. No copied session cursors, approvals, review stores, output receipts or inherited sound decisions. Follow [the spine](spine.md) on the actual takes. Keep the new join on the spoken clock. Listen for a clipped word or a repeated syllable. Recompute word indices, beats, camera and cue times on the new clock. Check any offset at both ends of the body.
3. Use [short build](short-build.md) with the new run's own plan and source files. On the built project use `variants <id>-h2 --look <look>` to check that specific look again. For a quick optional reading of settled text on flat fills, use `node tools/beat_check/contrast.mjs work/<id>-h2/v2/editorial` ([scope and limits](../../../docs/v3/contrast.md)). It cannot judge moving or uncertain backgrounds. Inspect a settled frame per scene, the opening in motion and the new join. Check the bar labels, caption fit, strokes and each light card. An apparent double cut can be a white card arriving with a second `cutIn` movement. Try landing it already composed. Keep the output checks.
4. Follow the existing [review](short-review.md), [notes](short-notes.md) and [finish](short-finish.md) path for this exact picture. Preserve good sound ideas where they still land. Author the changed opening and time each retained event to the actual action. Each version needs its own checked mix and matching decision. Leave earlier files in place. Delivery chooses an unused name. Publishing is separate.

## Versions of an approved Sky short on the same words

Other skies, full screen, or another opening picture over the same words: one command does the plumbing for the whole set. Do not write build, render, sound or delivery scripts for it.

```bash
python -B tools/editions.py example                 # a list to start from
python -B tools/editions.py check work/<id>/versions/set.json    # builds, checks and a still sheet of each version, no render
python -B tools/editions.py make  work/<id>/versions/set.json    # renders, approved sound, checks, out/<id>-versions/ with overview.html
python -B tools/editions.py player work/<id>/versions/set.json --only "Noir"   # one finished version as its own project in the beat player
```

The list gives each version a name, its `sky`, `screen` (`split` or `full`) and, for another opening, `opening` with `until` (the frame where the shared body starts). What a version looks like stays yours: write `opening(spec, v)`, `full(spec, v)` or `sky(spec, v)` in `work/<id>/versions/edit.py`, which the command calls on a fresh copy of the approved spec. A short that paints its scenes on a canvas needs its own `sky()`. A full-screen version always needs its own `full()`. Design each opening for its hook, as above: the command only refuses, builds and checks.

Look at the `check` sheets before `make`, and watch the finished files. **Read every line that starts with NOTE.** The last line names the versions that have one, and the overview marks them:

- `hard to read`: a text the approved short does not have that pale, with its contrast and time. This is a real fault in most recolours. Fix the colour in `sky()` or `page()` and run `make` again. The command says it, it does not hold the version back.
- a new hard cut, also inside a new opening, and a new motion lint warning: look at that moment.
- HyperFrames' slower route: run that version again when the machine is quiet. When its fast parallel drawing is switched off for the whole machine, renders take longer and the checks are the same.

Finished, unchanged versions are kept, and a version that only moved in the list gets its new number without a render. A file that no longer matches the list, the approved picture or the tools goes to `earlier/`, and the overview says which version is missing. When he approved the picture in chat and not with the button, add `"approved": "<first 16 characters of the picture's sha256>"`. A picture that a script of the project drew or finished outside the ordinary Sky render is refused. Add `"other_route": true` only when the ordinary render is good enough for every version. A new SPOKEN opening is refused: it changes the clock, so it is its own project (above).

## Named aesthetics

Read the named card under `templates/ivory/build_kit/looks/<look>/LOOK.md` after choosing the idea.

- **Collage.** Use when named. Mark title, number and main stat with `cq-title`, `cq-num` and `cq-stat` where appropriate. Name the cutout. Preserve the paper, red marks, Arial Black and 12 fps stepping. Inspect and explain intentional jitter separately from an actual flash or jump. Never dismiss an unexplained SPIKE.
- **Neo-brutalist.** Use when named. Keep the cream dot grid, outlined cards and hard shadows. Reserve yellow for the important detail. Inspect any inline hairlines, white flashes and thick edges.
- **Blueprint.** Use when named. The drawing leads the action between regions. Build with its own spec and engine. A kit recolor cannot produce this motion.
- **Sky.** Use when named. Let the guide act on the key word, then clear the proof. For requested skies see its card, `skies.py` and the command above. Keep every new version separate and check the colors against the evidence on screen. Do not use a distance measurement to choose the edit.
