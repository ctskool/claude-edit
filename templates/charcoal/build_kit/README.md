# Charcoal build kit: reference

`templates/charcoal/CARD.md` is the page a builder works from: the rules, the flow, the commands. This file says what each script in the kit does and what is worth knowing about it. Read a section here when the card does not answer the question.

HyperFrames stays 0.9.13. Every Python and `capture_docs.mjs` line runs from the project root; every `node tools/...` and `npx hyperframes` line runs from `work/<id>/full`.

## What is in the kit

| File | Does |
|---|---|
| `new_project.py` | Scaffolds `work/<id>/full` from the spine's output; `--check-face`; `--refresh-media` after a re-cut |
| `writers.py` | [Prepare parallel chapter copies](../../../docs/v3/long.md#parallel-chapters) and sync updated timing with `--sync A B C`. The lead can collect checked chapters with `--integrate A B` |
| `after_cut.py` | [One command after his Approve](../../../docs/v3/first-edit.md#long-form-in-one-command): waits for the render, verifies beside it, moves words and times, syncs and rebuilds every copy, face and voice, preflight, and names the scenes that changed |
| `tools/kit.mjs`, `tools/build.mjs` | The look, the scene helpers, the build. Copied into each project |
| `tools/local.mjs` | Empty: a project's own one-off helpers go in its copy |
| `preflight.py` | Run cues, joins and preview preparation on the current build. Check layout as soon as the clips are ready. |
| `tools/make_clips.py` | Prepares clips for fresh browser captures. Cached joins leave prepared clips alone |
| `stills.py` | [Stills of built scenes](#stillspy) in a second or two: labelled sheets, `--changed`, `--strip`. `stills_server.mjs` and `stills_engine.mjs` are its background browsers |
| `review_set.py` | Everything a reviewer looks at, in one command in the background: stills, motion strips, both sides of every cut, frozen in `work/<id>/review/X/set-NN/` with the exact files it shows. `--check` finds it and says whether the chapter moved on |
| `changed.py` | After a repair of the finished film: finds every scene whose picture changed between two renders and shows it before and after, with the cuts beside it |
| `answers.py` | The preflight lines that need an answer, each with its picture. `--review` shows the reviewer what was called fine |
| `chapter_check.py` | `picture_check.py` for one chapter that is already drawn ahead (needs an NVIDIA card), before the whole video is |
| `edge_check.py`, `edge_line.py` | Stray frames beside a cut, and a browser's white scrollbar at the edge of a crop, read from the clips. The preflight runs both |
| `split_load.py` | How even a split between writers is, before anybody starts. It estimates and warns, the lead decides |
| `job.py` | Start a long command beside your work and wait for it. The wait ends when the job does: finished, failed, cancelled or killed |
| `footage.py` | [Look at source clips and cut from them](#footagepy): labelled sheets, `--cut` for clips, `--prepare` for the small copies it reads |
| `scene_still.py` | [Package a small replacement image](../../../docs/v3/long.md#fast-feedback-during-revisions) for the scenes that display it. Leave shared artwork intact |
| `capture_docs.mjs` | Real docs-page captures with measured sentences |
| `chapter_scope.py`, `assemble_chapters.py` | Check a partial build against its own page and bring the selected work into the episode |
| `storyboard.py`, `storyboard.html` | A self-contained numbered storyboard with optional comparisons of distant moments |
| `render_slices.py` | The renderer: slices on the GPU, joined by stream copy |
| `render_slices_x264.py` | The same in software. For a machine with no NVIDIA card, and for projects with x264 slices already rendered (`work/1110-slop`'s final) |
| `facewin_assets.mjs` | Draws the face window's ring and mask stills the renderers lay on with ffmpeg |
| `face_track.py` | Builds `assets/face.mp4` on the GPU and repairs it by splice |
| `to_player.py` | Loads a render into the review player |
| `BUILD-BRIEF.md`, `REVIEW-BRIEF.md` | The standing brief for whoever builds (one agent, or a chapter writer), and the outside reviewer's task. Both from 1128-motion |
| `layout_gate.py`, `layout_audit.mjs` | The layout check, a fixed step before the still review [Chase, 2026-11-29]: text out of its box, things on text, lines through text, text against a card edge. Exit 1 on a failing finding. Use `--preview-scenes a,b` for isolated feedback while writing. See `CARD.md` for the required assembled checks |
| `layout_shards.py`, `layout_shards.mjs` | How `layout_gate.py` measures: small groups of scenes in several browsers, and only scenes that changed since they were last measured (`checks/.layout-seen/`, shared by the chapter copies and the assembly). The assembled page itself is read for names that two scenes use differently. Anything it cannot split goes to the ordinary whole-page check by itself, and the gate says why. `CLAUDE_EDIT_LAYOUT_SPLIT=0` always uses the whole page, `CLAUDE_EDIT_LAYOUT_SEEN=0` measures every scene again, `CLAUDE_EDIT_LAYOUT_LANES=n` caps the number of browsers. Which are on by default where: [switches](../../../.claude/skills/claude-edit/switches.md) |
| `capture_page.mjs` | Any public or localhost page as a dense still (3x at 1440 wide by default) |
| `examples/` | Two approved section files from 1109-fable (another video's facts: read, never copy) |

## new_project.py

The spine has run (`templates/story.md`), so `work/<id>/raw` holds `cut.mp4`, `cut_words.json`, `edl.json`, `edit.txt` and, with a clean CAMERA file, `cam_cut.mp4`.

```bash
python templates/charcoal/build_kit/new_project.py <id> --check-face --crop W:H:X:Y
python templates/charcoal/build_kit/new_project.py <id> --crop W:H:X:Y --series step:4 [--docs-site platform.claude.com/docs]
```

- `--check-face` writes `work/<id>/face-check.jpg`, the window as the video will show it, and stops. Black in the corners means the camera file has a mask baked in, and the crop cannot go wider than that mask; say so to Chase before building. The crop is a 4:5 rectangle of his real pixels: `1440:1800:1200:173` on 1109-fable (masked camera), `1728:2160:1056:0` on 1110-slop (clean camera, full height).
New V3 projects load the local GSAP runtime copied from the pinned HyperFrames installation. Chapter previews use the same version offline.

- The real run makes `work/<id>/full`: a copy of `tools/`, `hyperframes.json`, `package.json`, the fonts, `assets/face.mp4` (960x1200, 30 fps), `assets/voice.m4a` (the cut's audio, copied), `assets/words.json`, and `tools/video.json`, this video's settings. A ten-minute face clip takes a few minutes. It refuses to run on a project that already exists.
- `--series label:count` feeds `ruleTitle`'s kicker (`// step 02 of 4`).
- `--quick` [Chase, 2026-11-13] is the first run for a video whose cut he is still listening to: it needs only `cut_words.json` and `edl.json` (no rendered picture), takes about half a minute (a stand-in voice track is encoded from `edit.wav`), and leaves out the face track. Sections can be written and built at once. `--refresh-media` then makes the face track when `raw/cut.mp4` exists (no `--keep` needed the first time), and again with `--keep draft` on his approved cut.
- The face track is built on the GPU (`face_track.build_base`) when NVENC is there: 2 min 48 s for a 12.5-minute cut, against about 7 in software. The file is larger (1.0 GB against 0.3). Without NVENC, or if the GPU route fails, it falls back to x264 by itself.
- `joins_check.py work/<id>` (after a full build) lists every BIG join no scene change covers and exits 1 if there is one. `tools/cuecheck.mjs` (from `full/`) checks every `cue()` and `at()` phrase in the sections against the cut's words and prints the words near a miss.
- `video.json` `face.ring` (optional) is the face window's box-shadow, for a video with its own look (1113-nod: a pink edge). The build, the slice keys and both renderers read it; the default is unchanged.

## Captures

```bash
node templates/charcoal/build_kit/capture_docs.mjs work/<id>            # every pull in work/<id>/pulls.json
node templates/charcoal/build_kit/capture_docs.mjs work/<id> r03-half   # only these ids
```

Each pull gets the article column at 3x with every sentence's line boxes, and the lifted excerpt at 5x for the 4K final. A sentence the page does not have is reported MISSING and the run exits 1: fix `pulls.json`. Proven on platform.claude.com/docs only. Other pages (a site he shows, a local page) were captured per video so far; stills of his own screen are frames of `raw/cut.mp4`.

## The build

```bash
node tools/build.mjs --sections=00,01     # while working on a part
node tools/build.mjs --partial            # a pilot: the sections written so far
node tools/build.mjs                      # the whole video: stops on a gap, an overlap, or a last scene that misses the cut's end
# From the editor root after building, choose the matching scope
python -B templates/charcoal/build_kit/preflight.py work/<id> --writer A
python -B templates/charcoal/build_kit/preflight.py work/<id> --partial
python -B templates/charcoal/build_kit/preflight.py work/<id>

# Look at the current scenes, in seconds. Run from the editor root on full or full-X
python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --changed
```

Read [assembly checks](../../../docs/v3/long.md#assembly-checks) for early feedback, individual diagnostics and reuse. The preflight includes the normal `layout_gate.py` on the whole built scope unless you request isolated scenes. Use `npx hyperframes check --json > check.json` in the relevant copy for separate runtime diagnostics.

A selected build (`--sections`) creates `tools/selection.json` for the writer’s joins, preview clips, layout and stills checks. The page and the map belong together. Use `frame0` and `frames` at 30 fps. The `start` and `end` fields are on the authoring clock. A full build writes, besides the page: `tools/sections.json` (the chapters), `tools/slices.json` (one slice per scene: `key`, `frame0`, `frames`, and `ff` for a footage slice or `pg` for a designed one), `tools/clips.json` and `faces.json`. `--range=a,b`, `--reel=id,id` and `--no-voice` are what the renderer calls; you do not.

One frame rule everywhere: a scene that starts at t is first seen on frame ceil(t x 30).

A slice's key is made from its scene page, the window place it uses (by value), its length, `video.json` `media_rev` and `STAGE_REV` in `build.mjs`. In a V3 project `tools/long_keys.py` replaces that key with the content of what the scene uses, so an unrelated edit to `build.mjs`, `kit.mjs` or `assets/` renders nothing again and `media_rev` needs no bump. Older projects: bump `media_rev` when the footage under existing scenes changed; bump `STAGE_REV` only when `build.mjs` changes what every frame looks like.

## stills.py

```bash
python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --changed            # scenes that changed since their last still
python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --scenes hk-title,hk-demo
python -B templates/charcoal/build_kit/stills.py work/<id>/full --all                  # a whole review
python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --strip hk-title       # 12 even frames of one scene: its motion
python -B templates/charcoal/build_kit/stills.py work/<id>/full --at 12.5,31           # exact seconds
```

Scenes are shown at 25%, 60% and 95% unless you give `--at-pct`. The folder it prints holds full-size PNGs and sheets of four stills at 1100 px, each with its scene, place, second and his words (the current one in brackets). The default folder is `<project>/.hyperframes/stills/<run>/`, the last 40 runs are kept.

- The pictures are HyperFrames' own: the same bundler, seek, clip frames and screenshot as `hyperframes snapshot`, compared pixel by pixel. The time goes away because the browser stays open, only the scenes asked for are on the page (with the whole video's clock, ground and face window) and decoded clip frames are kept.
- Every call opens the page fresh from disk. A picture, clip or scene that changes while a still is taken is taken again.
- A scene that reaches outside its own box (`document.body`, `:root`, a global, the same id or animation name as another scene) brings those scenes along. A script error is checked on the whole page.
- `--changed` compares with the scenes already shown by `--changed`, `--scenes`, `--all` or `--strip` in the default folder. Single moments (`--at`) and runs with `--out`, such as a reviewer's, do not count as shown.
- It refuses a chapter copy whose sources changed since the build, as the layout check does. On a whole build it names the newer sources.
- The browsers start on the first call and close after ten idle minutes. Several writers can call at once. `--warm` opens them early, `--stop` closes them now.
- Without the pinned HyperFrames, or when a browser cannot give a still, the ordinary command runs and the output says so. `CLAUDE_EDIT_FAST_STILLS=0` always uses the ordinary command. On macOS and Linux that is the default. `1` tries the fast route, which has never run there. `storyboard.py` takes its stills the same way.

## footage.py

```bash
python -B templates/charcoal/build_kit/footage.py work/<id>/full-A demo_app shared/timelapse.mp4      # 12 even pictures of each
python -B templates/charcoal/build_kit/footage.py work/<id>/full-A raw/cut.mp4 --from 56 --to 154 --every 2 --words
python -B templates/charcoal/build_kit/footage.py work/<id>/full-A demo_app --at 4.3,5.7 --full        # from the source, also as PNGs
python -B templates/charcoal/build_kit/footage.py work/<id>/full-A --cut hk-demo=demo_app:6.3:13.9 hk-end=demo_app:11.3:end:hold=2
python -B templates/charcoal/build_kit/footage.py work/<id> --prepare                                  # after new captures
```

- Sheets are read from a small copy of the clip: 960 px wide, a keyframe every 10 frames, every frame of the source at its own time. It is made once per project, whoever asks, and kept in `work/<id>/.footage/small/` by size, write time and samples of the bytes, so a changed clip gets a new one. That folder ignores itself in git, and no render, key or approval reads it. It can be deleted at any time.
- Second t shows the last frame that starts at or before t. That is the picture HyperFrames shows for `data-media-start` = t and the picture `--cut` starts with.
- `after_cut.py` starts `--prepare` when it is done, in the background: `raw/cut.mp4`, `raw/cam_cut.mp4`, `capture/`, `shared/` and the clips `MEDIA.md` names. It stops at once for a render, a transcription or a recording and goes on later. Its log is `after-cut/footage.log`.
- A clip up to about a minute of 4K without a small copy gets one while you wait. A longer one is read from the source this time and its copy is made in the background. A crop finer than the small copy can show is read from the source too.
- `--cut` settings: 30 fps, `h264_nvenc` p5 constqp 16, a keyframe every 15 frames, no B-frames, bt709, no sound. Written aside and put in place whole. Asked again with nothing changed, it leaves the file alone.
- `CLAUDE_EDIT_FOOTAGE_PROXY=0` reads the sources directly and prepares nothing. On macOS and Linux that is the default. `tools/footage.py` is another tool: it searches recordings by words or by picture.

## storyboard.py

Use the existing row list. If seeing two or more moments together helps, add `threads` to the same JSON. Each entry names existing row numbers, starting at 1. Rows can belong to several groups. Use the filter to view them in story order and click a still to enlarge it. The full list retains its numbering. A comparison reuses the embedded images. No second snapshot pass or video render is needed.

```json
{
  "title": "The demonstration",
  "direction": "A clue in the opening gets its meaning when the real file opens.",
  "sound": "Let the recorded voice carry the demonstration.",
  "threads": [{"name": "The detail in the file", "rows": [1, 3]}],
  "rows": [
    {"title": "First glimpse", "at": [1.5]},
    {"title": "The demonstration", "at": [42.8]},
    {"title": "The discovery", "at": [90.2]}
  ]
}
```

`direction` and `sound` are optional viewer-facing copy. The private project brief stays out of the page. Include the spoken line, picture description and added wording for each row as usual. For existing stills, use `"stills": ["../stills/example.png"]` within this project. A timed capture uses the pinned local runtime and its own empty directory so an earlier still cannot mask a missing one.

```bash
python templates/charcoal/build_kit/storyboard.py work/<id> --name storyboard-v1
```

Reads `work/<id>/storyboard/storyboard-v1.json` (format at the top of the script: per row a title, the seconds to take stills at, what he says, what is on screen, which words are not his) and writes one self-contained `storyboard-v1.html`. The stills are snapshots of the built page, not a render, so a row costs seconds. Number the rows; he answers by number.

## render_slices.py

```bash
python templates/charcoal/build_kit/render_slices.py work/<id> --rev v1                  # 1080p review render
python templates/charcoal/build_kit/render_slices.py work/<id> --rev pilot --partial     # only the first sections exist
python templates/charcoal/build_kit/render_slices.py work/<id> --rev final --res 4k
```

- It runs a full build, cuts any clips designed scenes need, renders every slice whose key has no file in `work/<id>/slices/nv-1080` (or `nv-4k`), and joins all slices by stream copy under the voice into `work/<id>/out/<id>-<rev>.mp4`, with `-chapters.txt` beside it.
- Three routes. **Footage** (his camera or screen, window still): decoded and encoded on the GPU, no browser. A footage slice with a `card` (`cardFootage` in `kit.mjs`) is the same route with one more layer: `card_assets.mjs` draws the scene's page and the card's rounded mask once (`slices/_cards`), and ffmpeg lays his cropped footage into the card and the face window on top. **Reel**: every designed slice whose window does not move, rendered back to back in one HyperFrames call without the window, then cut per slice by ffmpeg, which lays the window on. **Page**: a slice whose window moves or fades during it, through the browser whole.
- Measured on a copy of 1110-slop (16:18, 62 slices, 2026-11-11): everything from nothing in 5 min at 1080p and under 9 min at 4K; one changed graphic 46 s. `reports/2026-11-11-render-speed/part-2-gpu.md` has the method and the encoder choices. Do not edit the ffmpeg or NVENC arguments: every slice must carry the same header or the join breaks.
- **Measured again 2026-11-29 on copies of the videos made since** (Windows 11, NVIDIA card): the recent camera-only videos took 20 to 30 min at 1080p because most designed scenes rendered alone. Four changes, on by default since then [Chase: "Yes, turn them on"]: (1) `build.mjs` moves a hard face cut written a hair before a scene start (`face(nextStart - 0.01, place, 0)`) to that start, so the scene before it is no longer marked as a moving-window slice, and drops entries naming the place the window is already in; (2) the ffmpeg cuts of one reel finish before the browser draws the next (`RENDER_SLICES_JOIN_FIRST`); (3) HyperFrames gets four settings read from its own code, not its documented options (`RENDER_SLICES_HF_ENV`: streamed capture, no dead scan, no memory sampler, a 16 GB extract cache; a HyperFrames update may drop them, and a value already in the environment is kept); (4) the slices whose window truly moves are drawn back to back in one HyperFrames call per 9,000 frames with the window drawn by the browser as before (`RENDER_SLICES_MOVE_REEL`, `build.mjs --move-reel=`; a project whose `build.mjs` is older, or a call that fails, renders them one by one). Each variable set to `0` turns its change off. Changes (2) to (4) are on by default only on Windows, where they were measured; on another system set the variable to `1` to try one. 1128-design-god's first 1080p render went 1802 s -> 529 s; 1128-motion's 1652 s (change 1 only) -> 817 s. The picture differs from the old route no more than two renders of the same thing differ from each other, with one exception: during a face-window glide the batched window sits a fraction of a pixel from the old route's. NVENC is not repeatable frame for frame: two plain renders differ by 44.65 dB at worst on type and graphics, down to about 32 dB on full-frame clips with fine detail.
- **Kept browser renders** [Chase, 2026-11-20]. Each reel's browser render is kept in `slices/nv-<res>/reels/` and indexed in `pages.json` by the scene's `pkey` (its page and length only: no face window, no `media_rev` unless the scene shows clips of the cut). A designed slice whose full key is new but whose page is kept skips the browser: ffmpeg cuts it from the kept reel and lays the window on ("from kept browser renders" in the first line). So a re-cut, a moved window or a new ring re-renders only the scenes whose page changed. Proven on a copy of 1119-neon: `media_rev` raised, the whole video rendered again in 134 s instead of 771 s, every frame identical. Kept reels no scene of the current build uses are deleted at the end of a full run (a 4K reel is several GB).
- **`--warm [A B] [--res 4k|both] [--watch]`** draws finished chapter copies ahead, in the background, and gives way to any other work (`tools/long_warm.py`). It needs an NVIDIA card. A chapter is finished when `tools/chapter_done.py work/<id> A` was run on it ([when and why](../../../docs/v3/long.md)). Its frames match a normal render as closely as two normal renders match each other (2026-12-23).
- **No full render while the cut is open.** His approved cut needs the same GPU. Write and check the scenes on the draft, and draw finished chapters ahead.
- `--dry` lists what would render. `--background` only when he says he is recording (never by default, [Chase] 2026-11-20): idle priority and one ffmpeg job (a normal render cost a 60 fps capture 13% of its frames). `--no-reel` renders designed slices one by one. `--no-gpu-decode` forces software decode.
- It takes `tools/gpu_lock.py` (a second render or a transcription waits its turn) and starts `tools/qos_watch.py` (Windows otherwise parks Chrome's workers on the efficiency cores, 2-3x slower).
- A GPU decode that stalls is killed after 25 s and the slice is built with software decode; the output format is the same.
- **Never write a file under `full/assets` in place while it runs.** Its working copy (`work/<id>/w1`) hard-links them. Write `x.new`, then replace, after the render.

`render_slices_x264.py` takes the same `--rev`, `--res`, `--dry`; its slices live in `slices/1080` and `slices/4k` and do not join with the GPU ones.

## to_player.py

```bash
python templates/charcoal/build_kit/to_player.py work/<id> work/<id>/out/<id>-v1.mp4 --rev v1 [--until 128.72]
```

Follow [render and review](../../../docs/v3/long.md#render-and-review) and [the listener](../../../.claude/skills/claude-edit/application.md). Serve `work/<id>/v2/editorial` with `tools/beat_review_v2/server.py` and use its printed session URL with `?skin=wide`. Segment titles come from `full/tools/segments.json`. Use `--sentences` for sentence-level beats. Notes stay attached to the word under the playhead. `--until` narrows the beat list and limits acceptance to a pilot. A click records the decision for the current scope. Only [approval of the complete picture](../../../docs/v3/long.md#the-decision) can authorize a final. A valid click needs no chat repeat.

## face_track.py and timing repairs

- `face_track.py base` builds the face track once per cut on the GPU (`assets/face.cut.mp4`, about 3 min for 16 min). `splice` makes `assets/face.mp4` from it and a list of repairs in seconds: whole seconds the repairs do not touch are copied, the rest is encoded again from the camera footage itself.
- A repair after the build (frames put back or trimmed at a join) must change `assets/face.mp4`, `voice.m4a`, `words.json`, add a row to `tools/retime.json` (`[atSecond, addedSeconds]` on the timeline the sections were written against, in whole frames) and the same in `tools/holds.json` in `raw/cut.mp4` times. This is still a per-video script: `work/1110-slop/tools/apply_pauses.py` is the one to start from, with its face block replaced by:

```python
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "templates" / "charcoal" / "build_kit"))
import face_track
base = A / "face.cut.mp4"
if not base.exists() or "--rebuild-face" in sys.argv:
    face_track.build_base("../raw/cam_cut.mp4", crop, base)
face_track.splice(base, "../raw/cam_cut.mp4", crop, [dict(at=o["at"], n=o["n"], src=o.get("src"), cam=CAM) for o in OPS], A / "face.mp4")
```

- Known gap: the splice's put-back frames have been checked against the base track, not yet against the recording. The old full rebuild in that script shows the camera 1/60 s late on every third frame.
- A re-cut instead (`rawcut.py cut`, `verify`, `render`): `new_project.py <id> --refresh-media --keep <label>` re-makes face, voice and words and keeps the old ones. With `tools/cut0.json` in the project (written by a first run since 2026-11-12) it also writes `retime.json` from the two cuts and raises `media_rev`; without it, add the `retime.json` row and bump `media_rev` by hand. The same command brings a project started on the cut review page's draft onto his approved cut. A new cut loses any repairs made by script.

## Final

```bash
python templates/charcoal/build_kit/render_slices.py work/<id> --rev final --res 4k
```

**Draw the 4K slices during his review** [Chase, 2026-11-20: "we should always do that"]. When the review opens, start `render_slices.py work/<id> --res 4k --candidate` at normal priority. It also makes and measures the finished join and keeps it aside. For a pilot use `--rev 4k-<rev> --res 4k --partial`. Add `--background` only when Chase is recording. Reuse slices by key.
- a scene he leaves alone is drawn at 4K once and re-used by the final;
- a scene he changes gets a new key; only its 4K drawing is wasted;
- a note round comes first: if the 4K run still holds `gpu_lock` when his notes are ready, stop it, render his review version, then start the 4K run again (it skips every slice already in `slices/nv-4k`);
- On his approval of this complete review, run the final command above. It publishes the matching candidate, or draws what changed since the last 4K pass and joins. On an 18-minute video the time from approval to the 4K file fell from 6.3 min to 8 s when the 4K had been prepared during the review. Keep candidates and speculative `4k-<rev>` files private.
**One final, at -14 LUFS** [Chase, 2026-11-27: "the only copy that gets made is this like properly tuned volume copy"]. A `--rev final*` join masters the voice with two-pass loudnorm. It targets -14 LUFS and checks the encoded file against a -1 dBTP ceiling. The internal -1.8 dBTP limit leaves room for AAC overshoot. Review renders keep the voice as recorded. No separate louder copy is made or offered.

Why: 1119-neon's final drew 25,000 designed frames at 4K in the browser, 31 min after his approval (browser capture 1,708 s of 1,831 s).

The same page at twice the density, 3840x2160 at 30 fps. Before sending: the joined frame count matches, `ffmpeg -v error -i <file> -f null -` decodes the whole file with no output, and a frame from every chapter has been looked at. Any image shown larger than its source needs a denser source first, or it is soft at 4K.

## Proven, and not

- 2026-11-09, on a throwaway project holding 1109-fable's 13 sections: all 72 scene files, `index.html` and `faces.json` byte for byte the same as that video's own build; `face.mp4` frame-identical; `capture_docs.mjs` re-captured two pulls with identical geometry; `--check-face` showed the circle mask and refused a crop that is not 4:5.
- 2026-11-11, on `work/kit-proof` (scaffolded from this kit, holding 1110-slop's sections and media, its one video-only helper moved to `tools/local.mjs`): all 62 scene pages, `index.html`, `faces.json`, `sections.json` and all 62 slice keys identical to the approved video's. One footage slice and two designed slices rendered through `render_slices.py`: the footage slice bit-identical to the earlier GPU render, the designed ones at 49 dB; joined to 29,359 frames. `--partial` with only the intro present: the plain build refused, the pilot joined 3,472 frames. `storyboard.py` wrote a page from a two-row file and took its own stills.
- The GPU route's 4K output against the approved 4K final, ten designed slices at full size: same picture (face box, ring, shadow, text).

- 2026-11-13, on `work/kit-check-1113` (1113-nod's approved cut and sections, on the kit's own `at()`, `joinNear()`, `cardPage()` and `cardFootage()`): `--quick` with no rendered picture in 33 s; build, `cuecheck.mjs` and `joins_check.py` clean with all 72 scenes on the same frames as the delivered video; `--refresh-media` made the first face track on the GPU in 2 min 48 s (22,621 frames); a full 1080p render from nothing in 193 s, and every one of its 22,621 frames against the delivered v3: 57.2 dB average, 50.8 dB lowest. 1113-nod itself was the first video started from this kit and the first final delivered by the GPU route (4K, 287 s), with the card route.

Never yet: `--quick` during a real cut listen; a draft render re-used after a real cut approval; `--refresh-media --keep draft` after he moves joins on a quick project; the card route in `render_slices_x264.py` (it does not have it); a card over the charcoal stage (the ASCII strip drifts, so the page is not a still); a real final delivered by the GPU route; `--refresh-media` on a real changed cut; a page other than platform.claude.com/docs through `capture_docs.mjs`; sound; the splice's put-back frames against the recording; a render beside a real OBS recording; a designed scene that shows a clip (`clipTag`) rendered at 4K through the reel.
