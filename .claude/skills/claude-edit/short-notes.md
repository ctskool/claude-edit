Use on Chase's go-ahead. The kit owns picture changes by beat. For Sky or Blueprint change the spec and use the look's `player` command for picture changes. For sound-only changes use the last paragraph. Keep the note ledger and decision rules for all paths.

## 7. Note round

Change only what he requested. Use the current style directory `$P` from status for every call to `tools/beat_review/review.py`. For picture notes run this from the checkout root.
```powershell
python -B -c "import json,sys; sys.path.insert(0,'tools/beat_review'); import review; print(json.dumps(review.freeze(sys.argv[1]),indent=1))" "$P"
```

1. **Freeze.** `review.freeze(project)` returns `{notes_rev, notes, flagged}`. `notes` is the one set this round acts on, and a note added after that waits for the next round. `flagged` is notes left on an older picture: ask him about each, never apply one silently. After he explicitly asks to apply flagged notes, call `review.freeze(project, adopt=["<the ids he chose>"])` before editing and use that returned set. Keep their original ids. If the round already rendered, close it first and adopt into the next round.
2. **Map each note to source.** For a cut change return to [the spine](spine.md). For a Sky or Blueprint picture note find the beat and action in `short.py`. Apply the scope and fact rules below, tell Chase about the whole render, run `player` and continue at step 8. For a kit, `$P/beats.lock.json` gives the beat at the note's frame. In `$P/ownership.json`, the owners whose `frames` hold that frame can affect it. For a scene, confirm its actual `WINDOWS` row. An `EXTRA_ROOTS` scene reaches the end for invalidation even after it is hidden. A video note names its own target.

| Owner | Source |
|---|---|
| `scene.sc-x` | Its `own("sc-x", ...)` in `tools_local/scenes.py`, its block in `tools_local/timeline.js`, its rows in `owners.py` |
| `cap.wNNNN-NNNN` | That chunk in `plan.json` `captions.chunks` |
| `hud.<state>` | Its row in `owners.py`. Every later frame shows it |
| Not an owner | Shell: `style.css`, `timeline.js` outside the blocks, `build.py`. Touches every beat |

3. **Make the smallest change that does what he said, in real sources, never generated HTML.** `index.html`, `ownership.json`, `beats.lock.json` and `events.json` are outputs. Do not tidy anything he did not mention.
4. **Keep the copy in step.** A word changed in a graphic must also change that line in `work/<id>/beats.json` copy and its `COPY_BINDS` row in `owners.py`, or the source check reads FAIL. That FAIL is correct. A changed time moves its `plan.json` anchor and its `EVENT_BINDS` row with it, and keeps its `event_id`.
5. **Rule conflicts.** A note that breaks real footage or verified numbers stops and is raised: no synthesized body pixels, and only numbers in `facts.json`. Leave that note undone and say why. Any other rule conflict: his note wins, and it is flagged in the report. A note asking for a full-screen face turns it on for this edit. Set `allow_full_face` true and `allow_full_face_source` to his exact words in `RUN.md`, `beats.json` and `plan.json`. Extend [source prep](short-build.md) using the same video, framing and `--needed full`. Verify the face crop and full derivative. Hard-link `work/<id>/assets/face_full.mp4` into `work/<id>/v2/editorial/assets` if missing. If the filesystem cannot create a hard link, use a verified copy. Keep any differing hand edit intact and resolve the discrepancy before rebuilding those beats. Never set it without his words.
   **Effects from other skills.** When a note names an effect from `/animate` or `/vfx`, read `effects-bridge.md` before changing anything for it.
6. **Rebuild.** From `$P`, `python tools_local/build.py`. From the editor root use `python -B tools/project.py impact <id>`. It reports affected owners, frames, cached segments and media plans. Tell Chase before a whole-video rebuild. The renderer validates the live engine and cache again.
   - **Expect a build stop.** `BUILD STOPPED` means the change broke a rule of `tools/beat_render/confine.py`: a position that is not a number, a label, a chained tween, a region that is not one element, an id the shell uses. It writes no `ownership.json`, so `run.py` refuses until it is fixed. Its message names the owner, and `templates/ivory/build_kit/README.md` has the table. Fix the source and build again. Never edit `index.html` to get past it.
   - **Watch for a whole render.** `WHOLE RENDER: scene.sc-x stays in the shell` means a tag or call off confine's short list, and that any change to that scene re-renders every beat. A new line from this change is yours: write it with what is on the list. If his note truly needs it, keep it and tell him the cost in the report.
   - **Watch for a frame gap.** `FRAME GAP: show("#x", t)` means a tween on that element at plain `t` starts after its `show`, so a 60 fps final can flash it for one frame. Give the tween `A(t)`. One from this change is yours to fix, and any other goes in the report.
   - For a cut change return to [the spine](spine.md). Reselect, verify, present the new cut with carried joins, then reconcile timing and assets. Rebuild and check scope again. A new media plan or timing change can affect every beat.
7. **Render what it touched.** `python tools/beat_render/run.py change $P --profile review`, in the background. Same exit codes as section 5. It waits its turn in `tools/gpu_lock.py`'s queue behind any other render (another session's, a 4K final), so several sessions can ask at once; a `gpu_lock: waiting for ...` line means it is queued, not stuck. It runs the owner audit, renders every beat with no intact segment, and runs both checks on the stitched picture. On 1 FAIL or 2 refused, fix and run again. A FAIL you cannot fix goes in the report, so he sees it in the player and can waive it.
8. **Close.** `review.close_round(project, done=[note ids], not_done={note id: "why"})` snapshots this revision so Go back can restore it. If the project differs from the newest picture, check the latest kit `change` or look `player` result. Account for every frozen note. Only mark completed work done. Unfinished notes stay open, hold Approve and return on the next freeze until resolved or dropped by Chase.
9. **Report each note as done or explain why it remains open.** Name the changed beats, what rendered, how long it took and any rule conflict. Then return to section 6. Repeat as often as he wants.

Sound notes have their own ledger. Read `review.sound_notes(project)` before changing the mix. For `older_sheet` or `older_picture`, match the original cue and action to the current cut. Never assume a cue index still names the same sound. On his go-ahead resolve the requests in [short finish](short-finish.md), then `review.close_sound(project, done=[ids], not_done={id: "why"})`. Do not freeze them into a picture round, ask Chase to drop them or change the picture to revise cue levels. A picture change needs a separate stale-sheet check after its approval.

### Showing revisions

If the user wants to find the edits on the timeline, [mark the revised ranges](../../../docs/v3/highlights.md) against the exact picture after the round. Use the new frame positions and short labels that describe what changed. Verify the bars in the player and share its full link. A highlight carries no approval.
