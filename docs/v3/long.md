# Charcoal review and delivery

Use this with [the long-form card](../../templates/charcoal/CARD.md). Keep the creator's storyboard, pilot, layout check, still review, segment notes and single sound decision at the storyboard. Voice only is the default. Keep the recorded response when sound is part of a demonstration. After a media refresh, check the new timing and listen through any such passages before sharing. A player click records the answer. The player never starts a charcoal final. No extra human checkpoint is added.

## Parallel chapters

Use the [shared first-edit commands](first-edit.md) for the cut. While the creator listens, connect each stable passage to its source material and start the pilot. Keep dependencies such as a later payoff with the chapter notes. After approval, sync the actual media, revisit every affected passage and its connections, then check the assembled episode. The full layout gate can overlap the two browser checks on separate copies. It still checks the same times and reports unresolved findings.

Read [episode direction](../../.claude/skills/claude-edit/creative/episode.md) before references or scene inventory. The session leads the whole story and gives the [chapter writers](../../templates/charcoal/build_kit/BUILD-BRIEF.md) its short direction, real material and spoken edges. Preserve the four answers in `RUN.md`. One copy owns each section. A new idea can cross any number of cuts.

For a new V3 scaffold the optional setup command takes the exact section names without `.mjs`. Use the real split for this episode. Stems can be new or already written.

```powershell
python -B templates/charcoal/build_kit/writers.py work/my-video A=00-hook,01-start B=02-demo C=03-return,04-close
```

It creates `full-A`, `full-B` and `full-C` with independent project code. It leaves `full` alone and never overwrites an existing slot. Each writer gets private artwork, words and preview clips. Existing face and voice tracks use hard links where possible. Treat those tracks as read-only, replace them on a media refresh and use `--copy-assets` for fully separate files. Keep new assets prefix-specific. Only a writer's current chapters come along. Start the writers at once, using the available parallel capacity. No chapter depends on a prior writer's creative decision.

From `work/my-video/full-B` in the example, build the assigned sections. Use `--sections=00,01` in A and `--sections=03,04` in C. Each selection gets a local `tools/selection.json` and preview. Full and pilot builds keep their own slice map and clip recipes.

```powershell
node tools/build.mjs --sections=02
```

When the footage is ready, run this from the editor root. Substitute the actual writer suffix. For quick feedback during writing add `--scenes intro,title` with IDs from the build. The whole chapter must pass before handoff.

```powershell
python -B templates/charcoal/build_kit/preflight.py work/my-video --writer B
```

The command runs cues and joins alongside local clip preparation. Layout starts once the clips are ready. For isolated feedback the stock builder prepares just the clips referenced by the preview. Keep `writer-clips/` until assembly has finished. The lead can copy a match without touching a writer's files.

The local join check covers only selected frames, including disjoint sections, and identifies changed timing or a competing edit in `full`. Stills and layout use actual retimed frames. A changed project brief is a reason to read the new direction. It has no power to invalidate a render or grant approval. Pass current stills directly to the [independent reviewer](../../templates/charcoal/build_kit/REVIEW-BRIEF.md) for that group.

When the render is idle the lead can collect the ready selections with one command. In this example A and B are ready. Files directly referenced by the selected pages in `assets/stills/` and `assets/media/` come along automatically. Use `--asset` only for extra dependencies such as a filename constructed by a script. Repeat it as needed.

```powershell
python -B templates/charcoal/build_kit/writers.py work/my-video --integrate A B --asset A:stills/hk-source.webp
```

This imports the chapters in each named writer’s current build and the artwork they need. It leaves unfinished sections, tool copies, preview files and experiments alone. It checks all selected groups for stale builds and competing edits before copying. Previous sections go in a local `before-chapters-*` folder outside `full`. An existing asset with different contents stays intact. Choose a new filename and update that section. After collection, rebuild and check the assembled scope as usual. A writer can make corrections in the same copy. Use fresh suffixes for a new split.

When draft footage arrives or the spoken cut changes, finish the usual media refresh in `full`. Then bring the current timing, lead helper, face and voice tracks to all active copies at once. After his Approve on the cut, [`after_cut.py`](first-edit.md#long-form-in-one-command) does all of this in one run.

```powershell
python -B templates/charcoal/build_kit/writers.py work/my-video --sync A B C
```

Sync leaves chapter files and artwork alone. It checks for conflicting local edits first. Rebuild changed slots with the same `--sections` command. Keep writing through the media refresh. Run these checks after it settles. On older projects retain their existing tools. If they predate the selection map, use their established manual copies and check joins and layout on the assembled timeline.

## Assembly checks

Start [drawing ahead](#render-and-review) in the background when the writers start (`--warm --watch`, needs an NVIDIA card), and say of each chapter when it is done.

After integrating the chapters, build the current scope from `work/my-video/full`. Use `node tools/build.mjs --partial` for the pilot, then `node tools/build.mjs` for the complete episode. After each build run the corresponding command from the editor root.

```powershell
python -B templates/charcoal/build_kit/preflight.py work/my-video --partial
python -B templates/charcoal/build_kit/preflight.py work/my-video
```

Add `--serial` on a busy machine. Read the individual logs, `layout.json` and timings in the printed `checks/preflight-*/` directory. Exit 1 reports findings, including missing cues. Exit 4 indicates incomplete measurements, changed inputs or a failed command. Investigate all warnings, including distant cues, even on exit 0. A line with a short name in front may be a fault and changes no exit code: `python -B templates/charcoal/build_kit/answers.py work/my-video` (`--writer B` for a copy) exits 1 while one is neither repaired nor answered. Rebuild after changes. The optional `--scenes` preview cannot clear the assembled episode. If an episode has a separate ending after speech, the existing `dialogueEnd0` and `end0` must map to the end of the cut and the end of the build respectively. Start a separate scene on that boundary. Ordinary episodes need only their existing end time.

For individual diagnostics, run `node tools/cuecheck.mjs` and `python -B tools/make_clips.py --all` in the relevant copy. From the editor root, run `python -B templates/charcoal/build_kit/joins_check.py work/my-video` with the same scope and `python -B templates/charcoal/build_kit/layout_gate.py work/my-video/full` on the built folder. Use `full-B` for writer B. While awaiting footage, you can already check the cues. The full preflight includes these checks.

On Windows the layout gate measures small groups of scenes in several browsers and remembers each scene's findings by its page, its files, the stage, the face window during it and its sample moments. A second run measures only what changed, the assembled check reuses what the chapter checks measured, and a scene that only moved by whole frames is not measured again. Its last line says how many scenes were measured and how many were unchanged. When a page cannot be split (a bare `*` rule, one keyframe or font name with two meanings, a script that writes outside its scene) it prints "Checking the assembled page the ordinary way" with the scenes and the reason, and takes the old minutes. Rename or scope that one rule and the next run is quick again. On macOS and Linux the ordinary way is the default ([switches](../../.claude/skills/claude-edit/switches.md)).

The stock preview and render commands use the same verified cut identity. A reusable chapter clip needs the same source, crop, dimensions, mapped time range, scale and frame count. The builder hashes a private copy before using it. Missing or damaged copies are rebuilt. Render-only footage can still come straight from the cut. A project with a customized clip builder keeps its own tool.

On standard static pages the renderer tracks the stills and videos used in that scene. New artwork elsewhere can leave the opening untouched. Changes to the page, its dependencies, footage or camera still invalidate the affected work. Shared resources such as fonts stay in every page's key. Fonts, the animation library, the stage and engine settings are in every designed scene's key. A helper added to `build.mjs` or `kit.mjs`, a data file under `full/assets` or a raised `media_rev` changes no key by itself: what counts is the page they produce. A scene whose window moves is named by its own page, for the first six in a video. Unrecognized pages, further moving windows and dynamic asset choices retain the full artwork check, and the renderer names them. `CLAUDE_EDIT_WIDE_KEYS=1` restores the wide keys. An older pilot can supply matching frames only with verified cache records. The complete input list still governs approval. Keep all creative reviews and check the finished episode.

Use the ordinary numbered storyboard. When a distant return is worth seeing together, the [optional linked view](../../templates/charcoal/build_kit/README.md#storyboardpy) reuses those rows. The lead checks the handoffs between chapter writers, the promise against its payoff and the sound across cuts.

## Fast feedback during revisions

While a cut is still open, keep the GPU available for corrected footage. A full speculative render takes the same GPU lock as the accepted cut. Build the chapter pages and inspect the pilot while the edit is moving. Once the current picture is in review, the ordinary 4K warm-up below is useful.

For a local layout change, rebuild the page in the working copy. Prepare any needed preview media as usual. From the editor root, run the following with the actual scene IDs.

```powershell
python -B templates/charcoal/build_kit/layout_gate.py work/my-video --preview-scenes title,quote
```

This keeps the full clock, camera and sample times, and runs both checks with only the selected scene hosts mounted. Its JSON says `isolated-preview`. It can miss interactions with another scene or global CSS. Use `--scenes title,quote` for those interactions, custom markup or dynamic video paths. The assembled layout gate remembers every scene it has measured, so after a small change it takes seconds: usually run that straight away, and always before sharing. The visual review of a note round looks at the changed scenes and the cut on each side of them. Only a change to a shared helper, a style or the cut needs every scene looked at again.

For a small static PNG, JPEG or WebP used in a few scenes, put the replacement outside `full/assets`. Have the lead package it before staging writers or after assembly. Leave the old file in place. Adding, removing or replacing any file in `full/assets/stills` can invalidate every designed background and footage card.

```powershell
python -B templates/charcoal/build_kit/scene_still.py work/my-video work/my-video/replacement.webp
```

Copy the printed import into the consuming chapter under `full/tools/sections/`. Use the imported URL in the scene, for example `<img src="${still}" alt="">` inside a JavaScript template literal. Rebuild and inspect the result. The content-addressed JSON under `full/tools/scene-stills/` is an authored project input. Each scene that renders the image contains its bytes in the generated HTML. This makes the ordinary slice and browser caches track exactly those uses. A new replacement gets a new import. Give each import its own variable name if the chapter uses several stills. Keep shared styles, fonts, large media and animation in the existing shared asset workflow. Writer integration collects chapter files and shared artwork only.

To see how much work remains after a change, run `python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev check1 --dry` on the lead copy when no writer is building there. This runs the builder and reports the planned work without rendering a movie. The renderer builds in a private copy, so a preflight can run beside it. Cached joins now leave prepared clips at their current resolution. The full preflight prepares browser previews.

## Render and review

Use a new revision label for each distinct cut. Run from the editor root. Substitute the project's actual name for `my-video`.

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev pilot --partial
python -B templates/charcoal/build_kit/to_player.py work/my-video work/my-video/out/my-video-pilot.mp4 --rev pilot
python -B tools/project.py status my-video --json
```

The pilot covers the rendered sections. Use `--until <seconds>` on the load for a shorter *beat list* in the original clock. That option always scopes acceptance to a pilot, even if the movie runs longer. It does not trim an MP4. Use `--no-retime` if the cut page has already moved the edit text to the new timeline. Keep segment titles by default. `--sentences` remains available.

For pilot checks use `python -B templates/charcoal/build_kit/joins_check.py work/<id> --partial`, after a contiguous partial build. It uses the original frame counts and the current slice clock. The first frame past the pilot belongs to the next section. Use the full command without `--partial` once the whole timeline is built. After `node tools/build.mjs` in `full/` prepare local preview clips with `python -B tools/make_clips.py --all` when draft media are ready. Run the card's layout and still checks before sharing.

Review it in the ordinary wide player. A pilot click means proceed with chapter work. Once the full build is ready, use its own review render.

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev v1
python -B templates/charcoal/build_kit/to_player.py work/my-video work/my-video/out/my-video-v1.mp4 --rev v1
python -B tools/project.py status my-video --json
```

**The last check.** `python -B tools/final_set.py work/my-video v1 --wait`, started beside the render, takes labelled stills, both sides of every cut, dense strips of the opening, the section joins and the reveals, and two finished prompts out of the film, into `review/final-v1/`. `machine.txt` says `NOT YET` until the picture check has ended; the command in it reads it again. It refuses a film whose scene list belongs to another build, and says so when the project was built again after the film (names under the pictures may then be off by one). How the two checkers work is in [the lead's page](../../.claude/skills/claude-edit/long.md#5-assemble). After a repair `python -B templates/charcoal/build_kit/changed.py work/my-video v1 v2` finds and shows only what changed.

Read the current picture hash, scope and event cursor before handing off. Use the normal player listener. As soon as the full review is in the player, launch the next command in the background at normal priority. It draws the missing 4K slices, then makes the complete final join with its mastered voice, decodes every frame, measures it and keeps it aside. Add `--background` only if he is recording. Load the review first: the candidate belongs to that exact review.

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --res 4k --candidate
```

Chapters can be drawn before the video is assembled. Start this in the background when the writers start and leave it running. It is a head start, not a gate, so never wait for it.

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --warm --watch
```

It draws a chapter only after somebody said that it is done: its last review fixes are in and its preflight passed. Say it at once for each chapter, not when all are finished. A chapter drawn before its fixes is drawn twice (in one measured edit 63% of the frames changed after the first hand-back, none after the last fix).

```powershell
python -B tools/chapter_done.py work/my-video A
```

Any later change to a file of that chapter takes the word back by itself. Run the preflight and say it again. It is not an approval and nothing is shown because of it. Without a letter the command lists which chapters are done.

Checked 2026-12-23 on an 18-minute video, on Windows with an NVIDIA card: its frames differ from a normal render as much as two normal renders differ from each other (12 scenes with the largest differences, worst frame 34.8 dB both ways, same picture to the eye). With the chapters drawn, the full review render took 49 s instead of 768 s. Drawing all eight chapters takes about 17 minutes, so an ordinary edit gets part of that.

It needs an NVIDIA card. It draws each finished chapter copy at 1080p, into the same cache, in the order they were done. `--res both` adds 4K afterwards. The assembled build finds those scenes by key. Before the cut is approved it draws only designed scenes without his footage. Afterwards it also cuts footage. Beside writers' stills and page checks it goes on at a third of its speed or more, and the log says what it gives way to (`CLAUDE_EDIT_WARM_SHARE=1` gives it less, `0` lets it stand still; `python -B tools/browser_budget.py` shows who has how many browsers; `CLAUDE_EDIT_BROWSER_BUDGET=0` turns the sharing off, `CLAUDE_EDIT_WARM_DONE=0` draws every chapter that passed its preflight). It stops at once for a waiting render, a cut render, a transcription, a face track or an OBS recording, and leaves after 90 idle minutes. Name copies to limit it (`--warm A C`). It never joins and is never shown.

The candidate sits in `work/<id>/slices/candidates/`. It is not a delivery, `status` does not list it, and it grants nothing. A newer candidate replaces it. Do not send it.

If he approves while this command still runs, leave it running and start the final command. The final waits in the GPU queue and then uses the finished candidate. Stopping it throws away the scene being drawn. If he leaves notes that change the picture, stop it when it holds the GPU. Finished slices stay cached.

For an unfinished pilot there is no final to prepare. Warm its slices with `--rev 4k-v1 --res 4k --partial`.

Draft, pilot, ordinary review, dry run, speculative 4K passes and candidates can run before full approval. Never send the speculative movie or treat it as the approved export.

## The decision

A normal player click needs no chat repeat. Read status when the listener fires. Check for **scope full**, the exact approved revision and no open findings. Only if Chase actually approved this full picture **in chat** instead, enter his exact words and the current 64-character picture hash.

```powershell
python -B tools/long_evidence.py approve-chat work/my-video --picture <sha256> --quote "<his exact words approving this cut>"
```

The chat command records a human transcription. It cannot authenticate a conversation. Do not run it from an inferred yes, a draft note, a previous pilot, a timing row, a file's existence or a different picture. A missing or changed approval blocks a new final. For a V3 OBS session, the current cut also needs its own matching reviewed render. Older unscoped reviews and existing approvals remain historical. To deliver a new version from such a project, make a fresh bound review and get the decision on that picture. Do not replay the old decision.

## Final

Run this on his approval whether or not a candidate exists.

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev final --res 4k
python -B tools/project.py status my-video --verify
```

The final asks for the approval, sources, media, review file and slices as always. If a candidate was made from exactly these, by these tools and this ffmpeg, its bytes are published under the final's name instead of being joined and measured again. Otherwise the command says `no prepared 4K join matches this review: joining now` and does the ordinary join. `CLAUDE_EDIT_FINAL_CANDIDATE=0` always joins. That is also the default on macOS and Linux, where `--candidate` only draws the 4K slices and `1` turns the join on. It has never run there. On an 18-minute video the time from approval to the 4K file fell from 6.3 min to 8 s with a candidate ready.

The software fallback `render_slices_x264.py` uses the same join, consent and delivery checks. It has its own slice cache. Both master the approved voice track with two-pass loudnorm. Target −14 LUFS with an encoded ceiling of −1 dBTP. The internal limiter leaves room for AAC overshoot at −1.8 dBTP. The joined file must decode and measure within 1 LU of target and below or at the peak ceiling. At 30 fps the V3 preview and master end on the exact 48 kHz picture sample. Interrupted or shortened voice fails the clock check. Check the printed measurement, play through joins and inspect a frame from every chapter as the card calls for. A verified receipt cannot judge those frames by eye.

A successful run writes `work/my-video/out/my-video-final.mp4` and `my-video-final-chapters.txt`. If that target is occupied, preserve it. An explicitly requested new delivery uses `--rev final_r2 --res 4k`, then `final_r3`, etc. Every such delivery requires the current full approval. Earlier receipts for that picture are preserved in `beat/approvals/archive` before the current job record changes. Nothing is published.

Then run `python -B tools/timesheet.py work/my-video`. It shows where the minutes went, from the times each command wrote to `work/my-video/times.jsonl`. Put its first line and its three largest rows in `RUN.md`, and name anything clearly slower than in the last video. That list, not a guess, decides what to speed up next.

## What is checked

- A non-final slice render creates `<id>-<rev>-render.json` next to the MP4. The loader checks the actual picture hash, track shape, duration, scope, sources and frame count. Keep this receipt with the matching review.
- `v2/editorial/longform.json` binds the review to its source digest, footage and asset hashes, beat map, spoken plan, scope and frame geometry. An identical MP4 with a different review identity gets a local metadata tag only when needed. Compressed video and audio stream hashes must remain identical. The immutable decision on the older container stays put.
- Status checks chapter and timing files, clip recipes, voice, words and the current beat map. For large footage, quick checks reuse hashes by size and modification time. Deep verification and a final ask for the SHA-256 of the media bytes. Each file is read in full once. That read is reused only while the Windows change journal shows no write to the file, under any name, and no program has it open for writing (`tools/file_proof.py`). Restoring a file's size and time does not hide a change. Add `--reread` to `status --verify` to read every byte again, for example after a disk fault or before archiving. `CLAUDE_EDIT_HASH_PROOFS=0` turns the reuse off for every command. Temporary generated clips may change resolution during a 4K warm-up.
- New V3 projects include actual source bytes in visual cache keys. Chapter text changes keep unrelated footage reusable. Replacing shared art under the same name refreshes designed pages. A changed recording refreshes the affected cutouts. Cache probes check size, frame rate and count. A cut rendered by the current `rawcut.py` also names its pieces, so a shot that only moved keeps its slice. Continue using `--refresh-media --keep` on recuts: it keeps the moments of unchanged words exact, which keeps their pages. Old projects retain their original slice keys.
- A final checks the approval before building, after building and at publication. A private join must pass frame count, audio/video duration, dimensions, frame rate and decoding before it can claim the target filename. `beat/approvals/final-<picture-prefix>.json` records the approval and source identities, input slice hashes, output hash, measured loudness, chapter hash, dimensions, frames, stage and process. A stopped or failed job cannot be reported as a completed final. A final published from a candidate writes the same record from the same measurements. The decode check stays in software: the graphics card's decoder accepted damaged copies of real slices without an error.
