# Short review

Use after the build checks on the approved cut. The visual reviewer gets rendered evidence only. Record checking work in the existing handoff. Use the reports and stills from the [full preflight](short-build.md) for the same build. Repeat affected checks after edits. The player still needs a checked render.

## 5. Review render

During kit capture, an `EARLY JOIN` advisory identifies a possible flash or double cut by beat and frame. Inspect those frames on the stitched review and check the surrounding motion and sound. Let capture finish before changing any inputs. Read the complete checks even when there are no early warnings.

Run one heavy job at a time in a tracked background process. For the kit use `python -B tools/beat_render/run.py draft $P --profile review`. For Sky, Blueprint and Prism follow the engine's `player` command. The kit stitches every beat at review resolution, voice only. Read the generated reports before sharing.

| Exit | Meaning and action |
|---|---|
| 0 | Both checks finished with no fail. Review loudness can be UNVERIFIED until delivery. |
| 1 | Inspect FAIL evidence. Fix the source and recheck the affected picture. Only Chase can waive a finding in the player. |
| 2 | Refused. Inspect the cause, especially stale sources, audit or lock. Resolve it before retrying. |
| 3 | Missing references or unfinished checks. Complete the relevant checks before relying on the result. |

`beat/current.json` advances after completed checks without a failure. `beat/last_attempt.json` may contain a newer attempt. Check `tools/project.py status <id> --verify` and `review.state(project)`. Explain any remaining uncertainty.

The kit measures exact timeline positions in batches on one page. The full set of requested frames, owner audit, sample comparisons, jump scan and visual review still apply. For an unexpected source finding, rerun the same `conform.py` command with `CLAUDE_EDIT_BATCH_MEASURE=0` in that process to compare single seeks. Investigate any disagreement before sharing.

### One independent visual review

Inspect the entire stitched picture on one-frame-per-second contact sheets. Run `python -B tools/beat_check/jumps.py $P` on a kit picture. Inspect every named frame. A JOIN line is a defect. Check the frame before, the switch and two frames after each layout change at full size. Look especially for empty first frames, a caption on the wrong side, double cuts, clipping and face framing. A sheet can miss a one-frame snap. Verify the opening in motion. Keep uninspected stretches marked UNVERIFIED.

Use the **existing** fresh read-only reviewer once. Work in parallel with your frame checks. In the same brief, let them first see the opening without the pitch or transcript, muted if possible, then read the transcript and examine the sheets. Give the picture path, transcript path, switch times and the defect list in `LIGHT.md`. For Prism include the layout exception in that same brief. Use the real camera at y=1120 through 1919. The upper stage includes captions. Screens can tilt or lift, and a demo may temporarily fill the frame while the presenter clock continues. Check the chosen Reel, Phone or Phrase captions. Intentional word selection handles are part of the Reel treatment. Check whether they stay clear of the proof. Withhold the sources, plan and creative rationale. A brief first impression about what the opening actually communicates helps reveal a confusing execution. It does not create a taste vote, redesign request or extra pass.

In Claude Code with Codex available, use the configured reviewer via `codex exec --sandbox read-only --skip-git-repo-check -i <sheet> -`, one `-i` per sheet and the brief on stdin. If Codex is missing or unavailable, use a fresh Claude reviewer. In Codex use an available read-only isolated reviewer according to the local adapter. If a named reviewer is unavailable disclose the substitution. Never add a chain of reviewers or buy a service for it.

Each defect needs the item, frame, expected and observed result. Pull extra full-size frames only for a concrete doubt. Check each claim, repair supported defects in authored sources once, then run the affected checks. Repairing a failed check is ordinary QA. Carry unfixed findings into the handoff. Taste and scope changes belong to Chase. Unrelated polish does not enter a note round.

## 6. Player

Use the verified project session, cursor and event handling in [project operations](application.md). Launch `python -B tools/beat_review_v2/server.py $P`. Share the exact printed URL with a short account of what changed, relevant checks, unresolved findings and the next decision. Chase can play the actual cut, pause and press N to leave a note. Notes persist with the picture in `work/<id>/notes.jsonl`. Keep the picture stable while he reviews.

The first-view opening show plays only in the foreground, once per project when the camera proxy exists. Shift+P or `?show` replays it and `?noshow` skips it. For an explicit capture use `tools/cut_review/capture_spectacle.py` with the full verified URL and `?capture`, using `&capture` when a query already exists. The wide skin uses `?skin=wide`.

A return to an earlier round restores its sources, timing, ownership and picture. A note undone by go-back or attached to an older picture needs Chase's decision before adoption. See [short notes](short-notes.md). A waiver applies only at matching composition and frames. Do not extend it to a different frame grid.
