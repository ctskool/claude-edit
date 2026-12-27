# Charcoal, one page (long-form)

Use this page for Chase’s hard rules and production steps on a 16:9 YouTube episode. The design canvas is 1920×1080 and the final is 3840×2160 at 30 fps. Chase wins every conflict. Start with [episode direction](../../.claude/skills/claude-edit/creative/episode.md). Open the scene kit and examples only after the idea is clear.

Run the template commands from the selected editor root. In each assigned copy of `full`, run `node tools/...`, `npx hyperframes` and `python -B tools/make_clips.py` in that copy. HyperFrames stays 0.9.13.

## Hard rules (Chase)

1. **Real footage only.** Crop, scale and cut his real pixels. Nothing generated, stretched or extended.
2. **The base is his face and his screen.** [Chase, 2026-11-11: "a lot of this should just be like my face and then the screen"] Two shots with hard cuts: his camera full frame when he talks, his screen full frame with his face in a corner when he shows something.
3. **The thing he is talking about is the main picture, his face small beside it.** [Chase, 2026-12-22] In the middle of an explanation his face alone stays under about 8 s: "people want to see something". His closing opinion and a pitch to camera may run longer. If there is nothing real to show, his camera full frame beats a card or weak footage. Find the clearest way to show the idea.
4. **Never put text over his full-frame face.** [Chase: "That looks terrible"]
5. **No dead space.** [Chase: "so much dead space"] No floating card on an empty stage. No slow push on a screen recording while nothing else changes; a zoom or a soft transition is fine when it has a reason.
6. **A graphic shows something real.** His own screen, a capture, a still of the thing he names. A panel that only repeats his sentence is banned. If his take shows a shot list or a script on screen, build to it.
7. **Verified facts only.** Every figure and quote on screen is in `work/<id>/facts.json` with a source, or in a capture. On-screen words that are not his are listed for him at the storyboard.
8. **No label on his face, no banner, no brand bar, no emoji.** Readable first: headlines 84 px or more, nothing under 24 px.
9. **Images.** Follow the [workspace image route](../../.claude/skills/claude-edit/intake.md). Codex uses its built-in image tool. Claude Code delegates image work to Codex.
10. **Build while he listens to the cut, show no graphics until he has approved it,** and never start a full render while the cut is open. He sees stills before anything renders.
11. **The first 30 seconds get the most effort.** [Chase, 2026-11-16, “This first like 30 seconds really needs to kind of like hit them and wow them”] Invent an opening for these particular words with designed graphics. Avoid screen b-roll as a hook. Keep type large and clean. Stamp words and tilted or thrown cut-outs read as corny.

## The flow, and where he is asked

| # | Step | Stop |
|---|---|---|
| 1 | **Intake.** Before a new recording, check a 10-second sample from both originals for a clean, unmasked camera. On previously recorded material inspect the original camera before cutting. After the draft camera file exists, use `new_project.py <id> --check-face --crop W:H:X:Y` to inspect the real crop. | Show him `face-check.jpg` |
| 2 | **Cut** (`templates/story.md`, unchanged). Read every RUN-ON line. Then scan every short gap the cut removed for speech-level sound with no word label: that is a dropped word the aligner mislabelled | **He listens in the cut review page (`tools/cut_review`), moves joins by ear and approves; Approve renders `cut.mp4` and `cam_cut.mp4`.** **Rows 3 to 5 are done while he listens** [Chase, 2026-11-12 and 2026-11-13]: the scenes need only the script, so start them the moment the page opens, not when the draft is rendered (`story.md` step 8 has the order) |
| 3 | **Project.** `new_project.py <id> --quick --crop W:H:X:Y --series step:4` as soon as `rawcut.py cut` has run: about half a minute, no face track, and the sections can be written and built. It writes `tools/cut0.json` (the cut the sections are written against). When the draft is rendered: `new_project.py <id> --refresh-media` makes the face track (GPU, about 3 min) for the stills. No full render while the cut is open: his approved cut needs the same GPU. After his approval one command does the rest, writers' copies included: `after_cut.py work/<id>` (it renders and verifies the cut, runs `new_project.py <id> --refresh-media --keep draft`, builds and checks). Scene times stay as written; a cue on words he cut stops it with exit 3 and names the phrase | |
| 4 | **Facts and captures.** `facts.json`; `pulls.json` + `capture_docs.mjs` for docs pages; stills of his own screen are frames of `raw/cut.mp4` | |
| 5 | **Plan.** Give the episode a direction. Keep `full/tools/segments.json` on sentence starts with useful names. Let the idea and evidence determine the lengths. Share what each group needs, then build and run `storyboard.py`. | He approves the numbered storyboard. Ask once here about sound. Default to voice only. Preserve the actual sound of a demo. |
| 6 | **Pilot.** The intro and first chapter, rendered and in the player first [Chase agreed] | His notes |
| 7 | **The rest**, one section file per chapter | |
| 8 | **Review render** (a first full render is about 9 to 14 min for a 10 to 13 min video since 2026-11-29, measured on two copies; it had grown to 30), player, notes. Change only what he noted; only the slices a note touched render again (under a minute for one graphic) | His notes, by segment |
| 9 | **Final** after his Approve click in the player (or his word in chat): `--res 4k`. It is drawn, joined and measured during his review (`--res 4k --candidate`, the join ahead on Windows only by default), so his approval mostly has to publish it. Frame count, a full decode, a frame from every chapter, the loudness line. The final's voice is mastered to -14 LUFS (true peak -1 dB) by the join itself, and that is the only final [Chase, 2026-11-27: he always used the louder copy] | Send him the one file |

**Before the plan (row 5): four questions, answered in `RUN.md`** [Chase, 2026-11-28: "I like the idea of putting the 4 questions in the plan no matter what"; from Felix Rieseberg's "How to be more ambitious"]. One or two lines each: (a) what would a top editor or motion designer do with this take that the request does not ask for; (b) what is the rawest real material for it (his own footage, the real page, the real code, the real numbers) and where it is; (c) which methods and tools they would use; (d) what, other than you or Chase, will show the result is right (a measurement, a check, a reviewer that did not build it). The segments and the scenes have to use the answers; where the real material for a chapter is thin, say so to him before building. First used on 1128-motion.

**Who builds, and the review** [Chase, 2026-11-28].
- **Parallel chapter writers by default.** [Chase, 2026-12-09, “go parallel and make it the default”] The planning session directs the episode, prepares evidence and splits ownership once. Pass the [chapter brief](build_kit/BUILD-BRIEF.md) and the relevant parts of the plan. In Claude Code use eight Opus high writers for a full episode [Chase, 2026-12-23: "Use eight writers"], fewer when the episode, the machine or the usage limits cannot carry eight ([long form](../../.claude/skills/claude-edit/long.md)). In Codex use available parallel slots, grouping chapters as needed. Start ready groups together. One builder when he asks for it. Keep each writer in `full-A`, `full-B`, etc. Only the lead integrates their section files into `full`. Route changes to the same owners in parallel.
- **Write down the build time**: when each section file was started and when its stills passed, in `RUN.md`, so the next "how many writers" question has a number.
- **The layout check is a fixed step** [Chase, 2026-11-29: "Yes, fixed step"]. After the build passes (`build.mjs`, `cuecheck.mjs`, `joins_check.py`) and before the still review: `python templates/charcoal/build_kit/layout_gate.py work/<id>`. It reads every scene about once a second for text out of its box, things on text, lines through text and text against a card edge. Only scenes that changed since they were last measured are opened, so run it after every edit. It works on a temp copy and cannot disturb a render. A pilot build (`--partial`) is checked the same way. **It must exit 0 before a storyboard, a pilot or a review render reaches him.** For each finding, look at a still of that scene at that time, then either fix the scene or, when the layering is meant (a code window that crops its lines, a strike-through, a label on a plate over a bar), mark that one element in the scene source with `data-layout-allow-overflow`, `data-layout-allow-overlap`, `data-layout-allow-occlusion` or `data-layout-ignore`. A repeated pattern that is meant takes one marker on its container. Never switch a class off in the gate, and never mark an element you have not looked at. While iterating on a local fix, use [`--preview-scenes a,b`](../../docs/v3/long.md#fast-feedback-during-revisions) for isolated feedback. Recheck the affected scenes in the assembled page with `--scenes a,b` before rendering. Keep the full check before sharing. It reads the page, not the picture: a `layered_scene` line (not judged), words inside a captured image, uneven cards and misalignment are still the reviewer's. Give the still reviewer the marked elements and the layered scenes, and say in the handoff how many findings were fixed and how many were marked as meant.
- **Start a still reviewer for each group as it finishes.** [Chase, 2026-12-09] Once its build, cue, selected join and layout checks pass, give an independent reviewer that group’s stills and the [review brief](build_kit/REVIEW-BRIEF.md). Return findings directly to its writer while other groups continue. Recheck every FAULT and every HIS before sharing. Keep the reviewer on a copy, away from the active build.
- **Cover every designed scene.** [Chase, 2026-11-28] Ensure an independent reviewer has seen three stills of each current design. With one builder, do that after the clean build. With parallel writers, the reviews above count. After assembly run the full checks, inspect the seams, compare linked moments and cover any changed or previously unseen scenes. Preserve good work. Report the scene and still counts, fixes and outstanding issues.

## Commands

```bash
# From the editor root
python -B templates/charcoal/build_kit/new_project.py <id> --quick --crop W:H:X:Y --series step:4   # while he listens
python -B templates/charcoal/build_kit/new_project.py <id> --check-face --crop W:H:X:Y              # after draft camera is ready
python -B templates/charcoal/build_kit/new_project.py <id> --refresh-media [--keep draft]           # --keep after his approval

# From work/<id>/full, build the current scope
node tools/build.mjs --partial         # omit --partial for the complete cut

# From the editor root once footage is ready. Omit --partial on a complete build.
python -B templates/charcoal/build_kit/preflight.py work/<id> --partial
# This runs cuecheck.mjs, joins_check.py and make_clips.py --all, then layout_gate.py.
# Use --writer X for a chapter build. Add --scenes a,b for isolated feedback, then repeat on the whole scope.

# From the editor root: look at every scene you wrote (seconds, not minutes), then storyboard and renders
python -B templates/charcoal/build_kit/stills.py work/<id>/full --changed      # or --scenes a,b | --all | --strip a | --at 12.5,31
python templates/charcoal/build_kit/storyboard.py work/<id> --name storyboard-v1
python templates/charcoal/build_kit/render_slices.py work/<id> --rev pilot --partial
python templates/charcoal/build_kit/render_slices.py work/<id> --rev v1 [--dry] [--background]
python templates/charcoal/build_kit/to_player.py work/<id> work/<id>/out/<id>-v1.mp4 --rev v1 [--until <s>]
python templates/charcoal/build_kit/render_slices.py work/<id> --res 4k --candidate      # in the background while he watches v1
python templates/charcoal/build_kit/render_slices.py work/<id> --rev final --res 4k
```

Use [the V3 player and delivery commands](../../docs/v3/long.md). Start `python -B tools/beat_review_v2/server.py work/<id>/v2/editorial`, verify its printed session URL in status and append `?skin=wide`. Capture the event cursor and picture hash before sharing. Use [the listener](../../.claude/skills/claude-edit/application.md). A `longform_ok` event records a decision without starting a job. Check whether it accepts the pilot or the complete cut. Only the full current picture can authorize the final. His exact words in chat count for the same scope. Keep warming 4K slices while he watches. Shift+P replays the opening show.

## What you write

| File | What it is |
|---|---|
| `work/<id>/facts.json`, `pulls.json` | Figures with sources; pages to capture |
| `full/tools/sections/NN-name.mjs` | The scenes of one chapter, with `export const title` (the YouTube chapter name) |
| `full/tools/segments.json` | `[[start, "name"], ...]`, starts on sentence starts of `raw/edit.txt` |
| `work/<id>/storyboard/<name>.json` | The storyboard's rows (format at the top of `storyboard.py`) |
| `full/tools/local.mjs` | A helper only this video needs. Never edit `kit.mjs` or `build.mjs` for one video |
| `work/<id>/RUN.md` | What was decided, his words, what is not his wording |
| `work/<id>/BUILD-BRIEF.md` | Shared direction when kept in a file. The existing handoff can carry the same few sentences. |

Build outputs include `index.html`, `compositions/`, `faces.json`, `tools/sections.json`, `tools/slices.json` and `tools/clips.json`. A chapter-only build produces `tools/selection.json` for local checks. Leave generated files untouched.

## The scene kit (`full/tools/kit.mjs`)

Read this inventory after choosing the creative direction. A writer can invent a device that fits the chapter. Keep the layout and evidence checks.

| Helper | Gives |
|---|---|
| `shots(prefix, end, [[start, "face"], [start, "screen", {face: "pip", crop}], [start, "skip"], ...])` | The base: tiles a stretch with his camera full frame and his screen full frame, hard cuts, and sets the face window for each. `"skip"` leaves a stretch for a graphic scene. Long shots are divided into slices of 22 s at most |
| `fullFace(id, a, b)`, `screenFull(id, a, b, {crop})` | One base shot by hand |
| `scene(id, a, b, {wrap, css, html, tl})` + `face(t, place, dur)` | A designed scene and where the window is. `dur` 0 is a hard cut |
| `screenCard`, `clipTag` | His real screen in a card, or any piece of the cut's footage inside a scene |
| `ruleTitle`, `docs`, `promptCard`, `selector`, the timeline helpers | Chapter card, real docs pull, prompt card, small diagrams (`sections.md`) |

Face window places (x, y, size): `pip` 1512, 582, 360x450 (bottom right, the default over a screen); `pipL` 48, 582 (bottom left); `pipT` 1512, 48 (top right); `right` 1344, 206, 480x600 and `left` 96, 206 (beside a designed scene); `corner` 1566, 538, 258x322; `stag` 1400, 372, 472x590 (large and raised, overlapping a footage card's right edge); `"off"` for full-frame face.

- Every reveal lands on a spoken phrase through `cue("...")`. Every BIG join sits on a scene change within 0.3 s.
- **A scene starts on the join, not on the word** [Chase, 2026-11-13]: write boundaries with `at("phrase", after)`. `joins_check.py` lists any scene that starts a few frames after a join.
- Stills for a graphic go in `full/assets/stills/`. Any image shown larger than its source needs a denser source, or it is soft at 4K.
- A scene that shows his footage inside a graphic uses `clipTag`; the renderer cuts those clips itself.

## Rendering

- **A slice is one scene.** `slices.json` gives each a key from its page, the window place, its length and `video.json` `media_rev`. A slice with a matching file in `work/<id>/slices/nv-1080` or `nv-4k` is re-used, so a timing change earlier in the video re-renders nothing after it. In a V3 project the key holds the content of what the scene uses, so there is nothing to bump (`media_rev` is for older projects). Finished chapters are drawn while others are still being written: `render_slices.py work/<id> --warm --watch` in the background (needs an NVIDIA card), and `tools/chapter_done.py work/<id> A` for each one that is done.
- Footage slices never open a browser (GPU decode and encode). **So does a still layout with his footage in it** (`cardPage` + `cardFootage`, `sections.md`): the page is drawn once, the GPU does the rest. On 1113-nod that took the app beats from about 6 min to 1. Every designed slice renders in one HyperFrames call, without the face window; ffmpeg lays the window on. A slice whose window moves during it goes through the browser whole.
- The renderer takes `tools/gpu_lock.py`, so a second render waits. **Full priority by default. `--background` only when he says he is recording** [Chase, 2026-11-20: "I will tell you if I'm recording ... If I don't tell you that, it should never be low priority"]; never tell him recording is safe during a normal render.
- **Never write a file under `full/assets` in place while a render runs.** The render's copy hard-links them.
- No NVIDIA card, or an older project with x264 slices already rendered: `render_slices_x264.py` (same options, `slices/1080` and `4k`; the two stores do not join).

## A timing note after the build

- First, when he reports a rushed join, a stutter or a missing word: measure the source audio in the gap the cut removed at that join (`raw/edl.json` keeps against the source). Restore real footage if it is there. Do not make a pause from a frozen frame or muted sound.
- A change of whole frames at a join: the media (`assets/face.mp4`, `voice.m4a`, `words.json`) are repaired in place of a re-cut, `full/tools/retime.json` gets `[atSecond, addedSeconds]` so later scenes keep their written times, and `full/tools/holds.json` the same in `raw/cut.mp4` times. `build_kit/face_track.py` rebuilds the face track by splice in seconds. This is still a per-video script: start from `work/1110-slop/tools/apply_pauses.py`. A new `rawcut.py cut` loses these repairs.
- A re-cut (`rawcut.py cut`, `verify`, then reopen the cut page to carry his hand-set joins and get his acceptance on the new timing, wait for the approved `render`, which re-uses the pieces that did not change): then `new_project.py <id> --refresh-media --keep <label>`. It writes `retime.json` itself when the project has `tools/cut0.json`; a project made before 2026-11-12 needs the row by hand.

## Where things belong

- The look and the helpers: this kit. A change the next video would want is made here, not only in the project's copy.
- One video's content and its one-off helpers: `work/<id>` (`local.mjs`, sections, `RUN.md`).
- A script written in a run folder that a second video would need moves into the kit or `tools/` before the run is closed.

## Test history

Proven 2026-11-11 on `work/kit-proof`, a project scaffolded from this kit holding `work/1110-slop`'s sections and media: all 62 scene pages, `index.html` and all 62 slice keys identical to the approved video's; one footage slice and two designed slices rendered through `render_slices.py` (footage bit-identical to the earlier GPU render, designed slices 49 dB) and joined to 29,359 frames; the pilot path (`--partial`) joined the intro alone; `storyboard.py` took its own stills. The GPU route's 4K output was compared with the approved final at ten designed slices at full size: same picture.

The original kit test preceded a fresh episode, a GPU delivery, frame checks of restored camera footage, a render alongside OBS and a requested long-form sound pass. V3 has since exercised the parallel builds on copies, including a 15-minute private comparison and a second episode with recorded demonstration audio. Chase has generally chosen voice only. Keep the one sound decision at storyboard time.
