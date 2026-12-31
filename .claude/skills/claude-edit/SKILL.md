---
name: claude-edit
description: Local video editor for raw OBS takes. Start or resume a short or long-form video, direct the edit, handle cut listens, player notes, sound, look variants and approved exports.
argument-hint: "<takes or project ID> [direction or request]"
disable-model-invocation: true
---

# Claude Edit V3

Run for $ARGUMENTS. Answer questions and status checks without starting an edit. In the guides, Chase means the creator using the editor. Follow the current user's direction and approvals.

## Find the editor

Resolve `root` from `CLAUDE_EDIT_ROOT`, then `root.txt` beside this installed skill, then the checkout that contains this file or the current directory. A checkout contains `tools/project.py` and `.claude/skills/claude-edit/SKILL.md`. If the configured path is invalid, stop and give the [installation instructions](https://github.com/ctskool/claude-edit/blob/main/INSTALL.md). Read the guides in that checkout. Avoid paths recorded by a copied project.

Run every command with the checkout as its working directory and `CLAUDE_EDIT_ROOT` set to that path. Put its `.venv/Scripts` (Windows) or `.venv/bin` (macOS or Linux) first on PATH in each shell. Quote paths and use native argument arrays. On a new install run `python tools/doctor.py --fix-hints`. Project files belong in `work/<id>/` and deliveries in `out/`. After verifying an approved export, also copy the MP4 beside the original take if the destination is free and give the user its path. Never overwrite a source or an earlier delivery.

Keep three responsibilities separate.

- **Direction.** Give the footage and the viewer's question your attention before browsing components. Read [creative direction](creative/direction.md) for a new edit, hook or genuinely new creative problem. Let the idea choose the technique.
- **Editorial decisions.** [Chase's preferences](editorial.md) capture the standing constraints. His latest explicit direction for this project takes priority. A past edit is an example. A preference becomes permanent only when he says so.
- **Application.** [Project operations](application.md) covers state, waits, approvals and delivery. Use the software for time, checks, scope and file identity. A file, a timing row or an old click cannot grant permission.

**Resuming or revising?** Start with `python -B tools/project.py status <id> --json`. Use `path` for `$P` and read the files in `handoff`. Check the live artifacts, current decision and outstanding notes. Go directly to that stage. Keep the approved direction and source material intact. Never reinitialize, open a frozen final as a project, or redesign a finished short to fit a newer default.

## 1. Intake

Read [intake](intake.md) for a new run. Establish format, actual take, voice, the user's words and any reference. Resolve the project once with `tools/project.py init`. The vertical kit is called `ivory`, the ordinary style folder is `editorial`, and the default look is Charcoal. Sky, Blueprint and Prism have dedicated engines. For [Prism](../../../templates/ivory/build_kit/looks/prism/LOOK.md) use `--look prism --bottom split` and a separate camera recording. Keep the presenter below the animation and use full height for a demo when needed. To show five edits becoming Trial Reels within the video, use [the on-screen sequence](../../../templates/ivory/build_kit/looks/prism/LOOK.md#carry-one-edit-across-the-split). For separate exports, see [five finishes](../../../templates/ivory/build_kit/looks/prism/LOOK.md#make-prism-versions), [opening actions](../../../templates/ivory/build_kit/looks/prism/LOOK.md#compare-opening-actions) and [local Trial Reel drafts](../../../templates/ivory/build_kit/looks/prism/LOOK.md#draft-trial-reels-locally).

For [Parallax](../../../templates/ivory/build_kit/looks/parallax/LOOK.md) use `--look parallax --bottom split` and the Blender 5 rendering guide. For Edit Replay (LARP mode) see [project operations](application.md#edit-replay). The 16:9 Charcoal template has its own path.

## 2. Spine

Use [the spine](spine.md) and `templates/story.md` for recording checks, sync, take decisions, the independent read and the cut listen. On a new recording use `rawcut.py prepare`, then `rawcut.py cut $R --verify` after take selection. **Stop for the cut listen, in the cut review page**. Work on the draft while Chase listens. Reconcile his approved cut before showing timed work. For **long form** follow [the long-form route](long.md) from the camera check. Use [episode direction](creative/episode.md) for the whole story and parallel chapter assignments. Sections 3–10 below are for Shorts.

## 3. Facts and direction

One editor plans and builds the short. With the words and raw evidence available, use [creative direction](creative/direction.md) **before** [short build](short-build.md), the look card, library or previous projects. Keep the chosen idea, what the first moment promises, how it pays off and a sound intention in the existing plan. No concept menu, extra reviewer or stop.

## 4. First edit

Use [short build](short-build.md) for sources, pilot and build checks. Show the pilot on the approved timing unless he asked to go straight through. Build the rest from that direction. Preserve the same checks on original work as on a reused component. Check finished beat groups early. Run the full preflight on the stable build and inspect every still before the review render.

## 5. Review render

Use [short review](short-review.md). Inspect actual output, including the opening, in the existing independent review. Keep taste suggestions separate from defects. A review preview can be unmastered.

## 6. Player

Use the project's own verified URL and the click cursor in [project operations](application.md). Keep the picture stable. Hear his notes in the player and wait for his go-ahead in chat. Respond to a click once.

## 7. Note round

Change only what he asked for, in the real sources, never generated HTML. Follow [short notes](short-notes.md). Use `tools/project.py impact` after rebuilding sources to know what needs rendering. Keep sound-only revisions off the picture path.

## 8. Approval

Use [short finish](short-finish.md). Only Chase can waive findings or approve a revision. His player decision counts once for the picture he saw. A silent look's picture approval leads to sound.

## 9. Sound

For a new pass, compare the decisive gesture with the voice alone. Place and check cues on the accepted picture using [sound direction](creative/sound-design.md) and [short finish](short-finish.md). Listen in the player. His sound decision can start the final immediately.

[Shorts SFX · Volume 01](../../../docs/v3/shorts-sfx.md) is available across all Shorts looks. Match the recording to the movement and audition it with the actual voice. Keep existing sound choices on revisions.

## 10. Final

Track the job, verify the receipt and actual media, and give Chase local links to the final and phone copy. Await acceptance. A separate instruction is required for sending, posting or publishing.

## Specific requests

Use [a reference](reference-look.md) for a supplied look, [variants](hook-variants.md) for multiple requested hooks or looks, [effect notes](effects-bridge.md) for a named effect, and [manual final](final-by-hand.md) for recovery or special frame rates. [Status](status.md) describes current support. Never derive creative instructions from post performance.
