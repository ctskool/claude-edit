# Charcoal review and delivery

Use this with [the long-form card](../../templates/charcoal/CARD.md). Keep the creator's storyboard, pilot, layout check, still review, segment notes and single sound decision at the storyboard. Voice only is the default. Keep the recorded response when sound is part of a demonstration. After a media refresh, check the new timing and listen through any such passages before sharing. A player click records the answer. The player never starts a charcoal final. No extra human checkpoint is added.

## Parallel chapters

Use the [shared first-edit commands](first-edit.md) for the cut. While the creator listens, connect each stable passage to its source material and start the pilot. Keep dependencies such as a later payoff with the chapter notes. After approval, sync the actual media, revisit every affected passage and its connections, then check the assembled episode. The full layout gate can overlap the two browser checks on separate copies. It still checks the same times and reports unresolved findings.

Read [episode direction](../../.claude/skills/claude-edit/creative/episode.md) before references or scene inventory. The session leads the whole story and gives the [chapter writers](../../templates/charcoal/build_kit/BUILD-BRIEF.md) its short direction, real material and spoken edges. Preserve the four answers in `RUN.md`. One copy owns each section. A new idea can cross any number of cuts. Keep the shared commitments small enough for everyone to start together.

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

The local join check covers only selected frames, including disjoint sections, and identifies changed timing or a competing edit in `full`. Stills and layout use actual retimed frames. A changed project brief is a reason to read the new direction. It has no power to invalidate a render or grant approval. Pass current stills directly to the existing [independent reviewer](../../templates/charcoal/build_kit/REVIEW-BRIEF.md) for that group. Keep unreviewed work and feedback flowing in parallel.

When the render is idle the lead can collect the ready selections with one command. In this example A and B are ready. Files directly referenced by the selected pages in `assets/stills/` and `assets/media/` come along automatically. Use `--asset` only for extra dependencies such as a filename constructed by a script. Repeat it as needed.

```powershell
python -B templates/charcoal/build_kit/writers.py work/my-video --integrate A B --asset A:stills/hk-source.webp
```

This imports the chapters in each named writer’s current build and the artwork they need. It leaves unfinished sections, tool copies, preview files and experiments alone. It checks all selected groups for stale builds and competing edits before copying. Previous sections go in a local `before-chapters-*` folder outside `full`. An existing asset with different contents stays intact. Choose a new filename and update that section. After collection, rebuild and check the assembled scope as usual. A writer can make corrections in the same copy. Use fresh suffixes for a new split.

When draft footage arrives or the spoken cut changes, finish the usual media refresh in `full`. Then bring the current timing, lead helper, face and voice tracks to all active copies at once.

```powershell
python -B templates/charcoal/build_kit/writers.py work/my-video --sync A B C
```

Sync leaves chapter files and artwork alone. It checks for conflicting local edits first. Rebuild changed slots with the same `--sections` command. Keep writing through the media refresh. Run these checks after it settles. On older projects retain their existing tools. If they predate the selection map, use their established manual copies and check joins and layout on the assembled timeline.

## Assembly checks

After integrating the chapters, build the current scope from `work/my-video/full`. Use `node tools/build.mjs --partial` for the pilot, then `node tools/build.mjs` for the complete episode. After each build run the corresponding command from the editor root.

```powershell
python -B templates/charcoal/build_kit/preflight.py work/my-video --partial
python -B templates/charcoal/build_kit/preflight.py work/my-video
```

Add `--serial` on a busy machine. Read the individual logs, `layout.json` and timings in the printed `checks/preflight-*/` directory. Exit 1 reports findings, including missing cues. Exit 4 indicates incomplete measurements, changed inputs or a failed command. Investigate all warnings, including distant cues, even on exit 0. Rebuild after changes. The optional `--scenes` preview cannot clear the assembled episode. If an episode has a separate ending after speech, the existing `dialogueEnd0` and `end0` must map to the end of the cut and the end of the build respectively. Start a separate scene on that boundary. Ordinary episodes need only their existing end time.

For individual diagnostics, run `node tools/cuecheck.mjs` and `python -B tools/make_clips.py --all` in the relevant copy. From the editor root, run `python -B templates/charcoal/build_kit/joins_check.py work/my-video` with the same scope and `python -B templates/charcoal/build_kit/layout_gate.py work/my-video/full` on the built folder. Use `full-B` for writer B. While awaiting footage, you can already check the cues. The full preflight includes these checks.

The stock preview and render commands use the same verified cut identity. A reusable chapter clip needs the same source, crop, dimensions, mapped time range, scale and frame count. The builder hashes a private copy before using it. Missing or damaged copies are rebuilt. Render-only footage can still come straight from the cut. A project with a customized clip builder keeps its own tool.

On standard static pages the renderer tracks the stills and videos used in that scene. New artwork elsewhere can leave the opening untouched. Changes to the page, its dependencies, footage or camera still invalidate the affected work. Shared resources such as fonts stay in every page's key. Unrecognized pages and dynamic asset choices retain the full artwork check. An older pilot can supply matching frames only with verified cache records. The complete input list still governs approval. Keep all creative reviews and check the finished episode.

Use the ordinary numbered storyboard. When a distant return is worth seeing together, the [optional linked view](../../templates/charcoal/build_kit/README.md#storyboardpy) reuses those rows. The lead checks the handoffs between chapter writers, the promise against its payoff and the sound across cuts in the existing pilot and review. Send only concrete fixes back, in parallel. No second overall still review for unchanged scenes.

## Fast feedback during revisions

While a cut is still open, keep the GPU available for corrected footage. A full speculative render takes the same GPU lock as the accepted cut. Build the chapter pages and inspect the pilot while the edit is moving. Once the current picture is in review, the ordinary 4K warm-up below is useful.

For a local layout change, rebuild the page in the working copy. Prepare any needed preview media as usual. From the editor root, run the following with the actual scene IDs.

```powershell
python -B templates/charcoal/build_kit/layout_gate.py work/my-video --preview-scenes title,quote
```

This keeps the full clock, camera and sample times, and runs both checks with only the selected scene hosts mounted. Its JSON says `isolated-preview`. It can miss interactions with another scene or global CSS. Use `--scenes title,quote` for those interactions, custom markup or dynamic video paths. Always run the ordinary assembled layout gate and visual review before sharing.

For a small static PNG, JPEG or WebP used in a few scenes, put the replacement outside `full/assets`. Have the lead package it before staging writers or after assembly. Leave the old file in place. Adding, removing or replacing any file in `full/assets/stills` can invalidate every designed background and footage card.

```powershell
python -B templates/charcoal/build_kit/scene_still.py work/my-video work/my-video/replacement.webp
```

Copy the printed import into the consuming chapter under `full/tools/sections/`. Use the imported URL in the scene, for example `<img src="${still}" alt="">` inside a JavaScript template literal. Rebuild and inspect the result. The content-addressed JSON under `full/tools/scene-stills/` is an authored project input. Each scene that renders the image contains its bytes in the generated HTML. This makes the ordinary slice and browser caches track exactly those uses. A new replacement gets a new import. Give each import its own variable name if the chapter uses several stills. Keep shared styles, fonts, large media and animation in the existing shared asset workflow. Writer integration collects chapter files and shared artwork only.

To see how much work remains after a change, run `python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev check1 --dry` on the lead copy when no writer is building there. This runs the builder and reports the planned work without rendering a movie. Cached joins now leave prepared clips at their current resolution. The full preflight prepares browser previews.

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

Read the current picture hash, scope and event cursor before handing off. Use the normal player listener. Warm 4K while Chase watches by launching the next command in the background at normal priority. Add `--background` only if he is recording. For an unfinished pilot add `--partial`. Stop the speculative pass for a note round if it holds the GPU. Cache hits remain available on the next pass.

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev 4k-v1 --res 4k
```

Draft, pilot, ordinary review, dry run and speculative 4K passes can run before full approval. Never send the speculative movie or treat it as the approved export.

## The decision

A normal player click needs no chat repeat. Read status when the listener fires. Check for **scope full**, the exact approved revision and no open findings. Only if Chase actually approved this full picture **in chat** instead, enter his exact words and the current 64-character picture hash.

```powershell
python -B tools/long_evidence.py approve-chat work/my-video --picture <sha256> --quote "<his exact words approving this cut>"
```

The chat command records a human transcription. It cannot authenticate a conversation. Do not run it from an inferred yes, a draft note, a previous pilot, a timing row, a file's existence or a different picture. A missing or changed approval blocks a new final. For a V3 OBS session, the current cut also needs its own matching reviewed render. Older unscoped reviews and existing approvals remain historical. To deliver a new version from such a project, make a fresh bound review and get the decision on that picture. Do not replay the old decision.

## Final

```powershell
python -B templates/charcoal/build_kit/render_slices.py work/my-video --rev final --res 4k
python -B tools/project.py status my-video --verify
```

The software fallback `render_slices_x264.py` uses the same join, consent and delivery checks. It has its own slice cache. Both master the approved voice track with two-pass loudnorm. Target −14 LUFS with an encoded ceiling of −1 dBTP. The internal limiter leaves room for AAC overshoot at −1.8 dBTP. The joined file must decode and measure within 1 LU of target and below or at the peak ceiling. At 30 fps the V3 preview and master end on the exact 48 kHz picture sample. Interrupted or shortened voice fails the clock check. Check the printed measurement, play through joins and inspect a frame from every chapter as the card calls for. A verified receipt cannot judge those frames by eye.

A successful run writes `work/my-video/out/my-video-final.mp4` and `my-video-final-chapters.txt`. If that target is occupied, preserve it. An explicitly requested new delivery uses `--rev final_r2 --res 4k`, then `final_r3`, etc. Every such delivery requires the current full approval. Earlier receipts for that picture are preserved in `beat/approvals/archive` before the current job record changes. Nothing is published.

## What is checked

- A non-final slice render creates `<id>-<rev>-render.json` next to the MP4. The loader checks the actual picture hash, track shape, duration, scope, sources and frame count. Keep this receipt with the matching review.
- `v2/editorial/longform.json` binds the review to its source digest, footage and asset hashes, beat map, spoken plan, scope and frame geometry. An identical MP4 with a different review identity gets a local metadata tag only when needed. Compressed video and audio stream hashes must remain identical. The immutable decision on the older container stays put.
- Status checks chapter and timing files, clip recipes, voice, words and the current beat map. For large footage, quick checks reuse hashes by size and modification time. Deep verification and the start of a final re-read media bytes. Temporary generated clips may change resolution during a 4K warm-up.
- New V3 projects include actual source bytes in visual cache keys. Chapter text changes keep unrelated footage reusable. Replacing shared art under the same name refreshes designed pages. A changed recording refreshes the affected cutouts. Cache probes check size, frame rate and count. Continue using `--refresh-media --keep` on recuts. Old projects retain their original slice keys.
- A final checks the approval before building, after building and at publication. A private join must pass frame count, audio/video duration, dimensions, frame rate and decoding before it can claim the target filename. `beat/approvals/final-<picture-prefix>.json` records the approval and source identities, input slice hashes, output hash, measured loudness, chapter hash, dimensions, frames, stage and process. A stopped or failed job cannot be reported as a completed final.
