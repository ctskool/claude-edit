Use [creative direction](creative/direction.md) first. For source prep alone use the next section. Keep draft work private until the cut is accepted and reconciled.

## Source prep cases (end of section 2)

As each line settles, match it to the original screen recording, demonstration or other evidence. Work out the visual idea and its connection to the surrounding beats while the camera processes. The standard half-face job can now measure and encode in one pass. Check framing and motion on the result as usual. Keep any needed full-face and 4K work.

For the ordinary 1080p kit use `--needed half`. Use `--needed 4k` for Sky, Blueprint or a 4K swap, `--needed full` for full-face beats, or `--needed 4k,full` for both. Keep the framing arguments unchanged. A later request can extend the same prep. See [prep and recovery](../../../docs/v3/prep.md).

During his listen the same line runs with `--wait-draft` in a background task. After his answer, run it again on the cut he approved ("same cut": everything built stands; "THE CUT CHANGED": make the words again, re-time, rebuild), then the corrected words:
```bash
python tools/prep_source.py $R/cut.mp4 work/<id> --face-top 0.52 --needed half
python tools/prep_source.py --wait half work/<id>    # Kit. Sky and Blueprint use --wait 4k. For other selections wait for the prep process and check its exit.
# Camera-only portrait with no screen above the face. Use a measured head-and-shoulders window.
# python tools/prep_source.py $R/cut.mp4 work/<id> --full-source --face-top 0.15 --face-bottom 0.63 --needed half
# --full-source takes a clean 9:16 recording directly. It implies --no-camera. Keep it on later calls.
# With allow_full_face true, add --needed full for a whole-source portrait. Check a frame before using it.
# For other shapes or a camera rotated against the take, use --no-camera and check the crop.
#   then look at one frame of assets/face_half.mp4: 0.52 on a face-only take crops to his chest (cold test, 2026-11-10)
python tools/make_words.py work/<id>/transcript.json work/<id>/words.json --fix "wrong=right"
```

## 3. Facts and plan

One editor plans and builds the short. Before the kit, answer the four existing planning questions in `RUN.md`. What would a top editor do with this take beyond the literal request? Which raw material will make that credible and where is it? What techniques or tools would realize the idea? What independent check will show whether it worked? Use these answers and keep them short. Carry the opening's promise, payoff and sound intention forward. Use the existing reviewer and measurements where appropriate.

With the concept chosen, use [recording search and optional motion tools](../../../docs/v3/creative-tools.md) where useful. One editor owns the Short. While designing, let CPU workers find relevant passages, extract independent crops and measure type. Use `find --quick` for a phrase before a complete screen scan is ready. Check the surrounding action on the original. For new kit builds, `compose(board)` can own individual beats alongside hand-written scenes. Keep the plan, edit-specific direction and all existing reviews. Inspect declared holds in the preflight motion log as well as in playback.

Now use `templates/ivory/LIGHT.md` and the selected look's `LOOK.md`. For the kit open `templates/ivory/build_kit/README.md` as needed. For a new Sky, Blueprint or Prism project follow its own engine and define `SOUND_V3 = True` with an empty `SOUNDS` before the first player render. A new Sky uses the requested one-shot side-scroller by default, with one or two earned full-frame graphic stretches of two to four seconds. Blueprint uses its continuous engineering drawing. These engines use their own player and sound commands with the same decisions. Preserve existing specs on resume.

For **Prism**, use half prep with the separate recorded camera. Read [Prism](../../../templates/ivory/build_kit/looks/prism/LOOK.md). For a new project run `python -B templates/ivory/build_kit/looks/prism/new.py <id>`. If the shot plan is ready, add `--story <story.json>` on the first run. A [prompt scene](../../../templates/ivory/build_kit/looks/prism/LOOK.md#drag-fold-or-paste-a-prompt) accepts Drag, Fold or Paste. Time the transfer to the recorded words. Edit `edit.json` and `scenes.js` in `work/<id>/v2/prism`. The starter’s spoken excerpts are timing studies. Replace them with the actual demonstrations. Keep the presenter below except during earned full-frame animation. Default to Reel captions. To keep the moving selection box and hide its two dots, use `"captionMode": "reel", "handles": false` in the story. For steady phrases without a box, use `--captions phone`. For the same cut in different finishes, use [Make Prism versions](../../../templates/ivory/build_kit/looks/prism/LOOK.md#make-prism-versions). Keep the original project and approved mix intact.

For **Parallax**, use the standard editorial project with `--look parallax`. Follow [the Parallax render guide](../../../templates/ivory/build_kit/looks/parallax/README.md) to validate the cue sheet, render the 3D shots, and place them in the kit using the supplied scene helper. The theme alone cannot animate a shot.

For **Sky, Blueprint and Prism**, run `python -B "$P/short.py" preflight 3.9 8.2` with times from this cut. One build checks the beat clock, runs the usual HyperFrames check and captures the chosen stills plus any uncovered beats. Inspect the results and the actual motion. Run it again after every fix: an unchanged page answers in seconds. Do not start `hyperframes check` on such a page by hand: that way Windows keeps it on the slow cores and it can take ten minutes. Use the engine's separate `player` step for review.

1. **Facts.** Decide what will appear on screen, then verify only that. Every number, name, price and quote on a graphic gets a `work/<id>/facts.json` entry with source and date. A spoken claim nothing supports stays in the caption, and the graphic shows the neutral thing it is about.
2. **Plates.** Capture only the pages the video needs: write `work/<id>/shots.spec.json` and run `python tools/capture_cache.py work/<id>/shared/shots work/<id>/shots.spec.json`. His own clips go in `shared/clips`. Measure crops on the capture, never by guess.
3. **Plan.** On a fresh V3 kit, write `$P/plan.json` once and add `--from-plan` to the setup command below to create `work/<id>/beats.json`. Or write both from the same data. Keep existing contracts on resume. Caption `words` and event `word_i` are zero-based array positions in `words.json`. Source IDs can skip numbers. Snap every beat edge to a 30 fps frame. Put each BIG join on its frame in the face clip, read from `face_map.json`, not on the cut's own time: on 1106-1 two joins sat one frame apart and failed as double cuts. `beats.json` carries `allow_full_face`, its source, `cta_start` and each beat's `copy`.
   Use the intake fields `look`, `bottom` and `allow_full_face` plus their sources from `run.json`. A later explicit direction can change them. Keep the original in RUN. Label a changed look or bottom source `revision: <request>`. A full-screen face change requires his actual words for this edit. Check brief holds in motion. A two-word chunk that flashes can often borrow a word without changing the transcript.
   In a new kit bind the decisive movement to its actual object and frame. For an instant full-screen takeover, anchor the incoming scene on the cut and keep a later title or word separate. Keep count and typing end times available. After the build use `python -B tools/sound_spot.py map "$P"` to check what the hook, takeovers and payoff target. See [binding examples](../../../docs/v3/sound-study.md#while-building-a-new-kit). Keep the picture pass silent.
4. **Review the idea before building.** The kit validates plan fields, geometry and timing. Use editorial judgment for these questions.
   - Would the hook's first second stop a cold scroller? If it is only fine, it is not done.
   - Every BIG join is covered, on its face-clip frame.
   - No scene's window crosses a beat edge. A picture that holds across two lines is one beat.
   - No top panel only repeats his words.
   - Every payoff (a number, a name, the last row of a list) is on screen at least one second: land it a stressed word earlier if the cut is close.
   - Every line of the intake notes is honoured, one by one.
   Put anything unresolved in `RUN.md`.

## 4. First edit in the chosen look

**Pilot look first.** Build the opening and first step before committing the whole video. Take six to eight stills with `npx hyperframes snapshot --at <times>`. Check the motion, especially the first second and any reveal a still cannot judge. Include geometry in the pilot QA. Missing scenes later in the plan may remain UNVERIFIED. After reconciling the approved cut, share the pilot and a sentence about where the rest goes, then wait for Chase. Skip this stop only if he asked to run straight through. Keep his direction in `RUN.md`. For engine-specific pilots use their look guides.

**While he looks, go on in a provisional copy.** Send the pilot first, then run `python -B tools/ahead.py start work/<id>/v2/<style> --pilot <that mp4>`. Build the remaining beats in `work/<id>-ahead/v2/<style>`: captures, facts, scenes, sound cues, preflight, stills, and the review render last. Leave the pilot's own beats and shared styles there as he sees them. The copy is a guess: never show it, never mention it as done, never count it as approved. If the command refuses, wait as before. End every render in the copy before `adopt` or `drop`.
- **He approves the pilot:** `ahead.py adopt work/<id>/v2/<style> --quote "<his exact words>"`, then the usual full preflight and review render in the real project. The unchanged picture is reused, so this is short. If `adopt` says the copy differs from the pilot he saw, open the picture it names before you decide.
- **He asks for a change inside the pilot:** make it in the real project first, then `adopt`. Look at the later beats again for anything his note also touches.
- **He changes the look, pace or direction:** `ahead.py drop work/<id>/v2/<style> --why "<his exact words>"`. Facts and captures stay. Rebuild the rest from his answer, never from the old scenes.
- **You are not sure which it is:** drop it.

The same agent builds, in the real kit:
```bash
python templates/ivory/build_kit/new_project.py <id>     # --from-plan on first plan-only setup, --full-face only with permission
# write $P/tools_local/scenes.py, timeline.js, owners.py, and style.css only for a new component
# make requested popout assets before building, see below
# from $P
python tools_local/build.py
```
From the checkout root, check a finished beat or group as soon as it builds. Choose real IDs. On the stable build run the complete pass once. Pick times for the important reveals and their settled states.

```bash
python -B tools/beat_render/preflight.py "$P" --beats b01,b02
python -B tools/beat_render/preflight.py "$P" --all --at 0.3,1.7,3.4
```

The early pass checks timing and geometry only in the chosen beats. The full pass runs `python -B tools/beat_check/conform.py "$P" --all`, geometry, HyperFrames lint, snapshots and review media preparation together. It adds a still for any uncovered beat or scene window. Use `--serial` if the machine is busy. Read each result in the printed folder. Require the owner audit to pass, read the motion report and inspect every still before rendering. Exit 1 stops for defects. For exit 3, inspect missing render references and advisory geometry findings. Resolve defects before continuing. Exit 4 means an incomplete check. Rebuild after edits and repeat the full pass. Media preparation never opens or approves a draft.
- Bind each beat's anchor and every `beats.json` copy line. A full-face beat has no scene: bind its anchor to its chip as `present`. An element that is up on the switch frame, one frame ahead of its word, takes `lead_frames` 1 in its bind. Do not move it a frame later, which leaves an empty panel.
- Consult `templates/ivory/library/INDEX.md` when useful for the chosen direction. Invent or adapt components freely. Keep custom work inspectable with owner, timing and copy bindings.
- Follow [intake](intake.md) for image creation. Record generated scene assets in `ASSETS.md` with prompt, dimensions and path. Never generate evidence or a person.
- The popout paragraph and the `build.py` stop, whole-render and frame-gap lines (section 7, step 6) apply as written.

**A look from a reference** (by hand; only when he asked for the whole look at intake). `reference-look.md`.

**Popout.** Only on request. With a clean camera, prepared face map and project assets, prepare the popout before the first build requiring it.
```bash
python tools/popout.py make $P          # about 3 min: measure his head, crop the camera, cut-out, assets/popout.json
```
Inspect warnings and matte edges. If the edge halos or flickers, use split for this edit, identify the reason in RUN and set `bottom_source` to `revision: split because the popout matte failed QA`. Otherwise use the requested popout. Rebuild and recheck the affected layout. Never rebind stale sound across changed timing. After picture acceptance, `tools/sound_mix.py rebind $P --why "<the switch>"` is available only for unchanged events, followed by the sound checks and listen.

**Keep a punch-in independent.** For a kit scene that also zooms `#face`, use the [kit recipe](../../../templates/ivory/build_kit/README.md). Give graphic elements unique IDs. Put each camera move and each graphic tween on its own line, with literal values and absolute times. A `PUNCH-IN` line means a later graphic-only edit can stay within the scene’s visible beats. Keep the intended motion if it needs more complex code. The builder will report the wider scope.

**Reading the build result.** Read the owner audit, which must start PASS, and every `WHOLE RENDER` row. Each row states its rebuild reach and cost; put it in `RUN.md`. An audit that is not PASS is a source problem: fix it in `tools_local` and build again. Read the source check, the actual pre-render `conform.py --all` exit code and summary: exit 3 is expected without a render, with no FAIL lines; every FAIL must be fixed before section 5. Exit 4 means the page was not measured and stops the stage.
