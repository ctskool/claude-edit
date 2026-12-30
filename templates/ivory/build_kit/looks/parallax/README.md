# Render with Parallax

Parallax is an opt-in Claude Edit V3 look for short vertical tutorials. Read [the direction notes](LOOK.md) before planning shots. The look defines the colors, live elements and caption styling. A cue sheet drives the 3D camera, lights, objects, labels and timing. Selecting the look alone does not generate the shots.

## Make the first pass

Use Python 3.10 or later, Blender 5 and FFmpeg with `ffprobe`, `libx264` and `libass` on PATH. Tested with Blender 5.0.1. No Python packages are required outside Blender. Work in a fresh project directory. Either set `$look` to the unpacked `parallax` folder or use the installed copy.

```powershell
$look = Join-Path $env:CLAUDE_EDIT_ROOT 'templates/ivory/build_kit/looks/parallax'
python -B "$look/parallax.py" "$look/examples/timer.json" --check
python -B "$look/parallax.py" "$look/examples/timer.json" --out revisions/watch-01 --seconds 60 --labels "Setup|Rough cut|Storyboard|Editor|Save skill" --selected 1 --save
```

The second command makes `upper.mp4` at 1080 × 960, 30 fps, with no audio. It also writes `frames` with the PNG sequence and packed Blender scenes, a resolved copy of the cues and a render log. The default is 64 Cycles samples. The finished MP4 has a checksum in `receipt.json`.

| Task | Option |
|---|---|
| Test quickly | `--draft` gives 540 × 480 at 12 samples. Add `--frames 10,68,110-117,160` for only those PNGs. |
| Change the watch | `--seconds 45 --labels "Find|Build|Review" --selected 2` |
| Stop at the selected title | `--hold` removes the follow-up download. |
| Adjust the materials | `--blue 1248ed --accent ff5927`. Set `style.background` to five six-digit colors from center to edge. |
| Use another mark | `--brand Acme --product Studio --mark initial` on an editor sequence |
| Edit natively | `--scenes-only` writes packed .blend files without rendering. The saved frame range matches each shot. |
| Choose hardware | Set `BLENDER_EXE` or pass `--blender`. Use `--cpu` for a CPU render and `--samples 32` to change quality. |

Use a new output directory for changed inputs, code, samples or resolution. Repeat an interrupted command unchanged to reuse complete frames. For a clean pause, create an empty `STOP` file in the output's `frames` directory, or in the output root for the page renderer. Remove it before resuming. If an interrupted encode left a partial movie, keep the original directory and start a new version.

## Write a cue sheet

Copy an example and its inputs into the new project. All paths inside a JSON file are relative to that file. The first frame is zero. `in` is included, `out` is the start of the next shot. Use whole frames at 30 fps. Set each visible contact or change to the corresponding spoken word. A cue is a frame on the sheet's clock. The CLI frame range `110-117` includes both endpoints.

- **[Timer](examples/timer.json)** pairs `timer` with `steps`. The watch takes the duration in `seconds`. A step list can have 2–7 names of up to 15 characters. `selected` starts at 1. `hit` is the landing frame. `overview` adds up to six frames to the overview. To allow a longer read, increase the step shot's duration and adjust the landing. Only promise 60 seconds when the take does.
- **[Editor](examples/editor.json)** starts on the product. `edit` also leads straight to `steps`. The remaining shots demonstrate `download`, `folders`, `tools`, `splice` and `animate`. Define four tools with `name`, `icon`, `colour`, optional `purpose` and a `cue` for the list. Available icons are `motion`, `voice`, `cut`, `check`, `film` and `folder`. Use three folder labels. A six-digit `folder_tint` changes the main folder. Keep labels short and check the rendered line spacing.
- **[Lesson](examples/lesson.json)** covers a rough cut, a repeated phrase, a variable pause, five steps turning into a reusable skill and a closing summary. Edit `term`, `phrases`, `title`, `index`, `skill` and `cta` where used. `bundle` and `recap` expect exactly five steps. These demonstration scenes contain editor-specific copy. For a new topic review every label, including the text in `studio/course.py` and `studio/shots.py`.
- **[Storyboard](examples/story.json)** follows a file tree, three shots, a typed note and a color change. The installed example expects your own `raw.jpg`, `tools.png`, `folders.png`, `cut.png`, `motion.png`, `mint.png` and `violet.png`. Put them next to the JSON or point `media` to the corresponding files. The private archive includes a runnable `Source/Editor/story.json`. The `note` should describe the actual change in the center image.
- **[Two screens](examples/web.json)** uses a close detail from each real screen. Supply `--before orig.webp --after new.webp` or edit their paths. For each screenshot, set `match` to [center x, center y, diameter] and `detail` to [center x, center y, width] in original pixels. Set the shot's `match` to the frame of the switch. Follow the same visual feature across it. The command and pointer are illustrative.

### Track a recording

[The pointer example](examples/pointer.json) places the same porcelain cursor used on the 3D dial over a separate, real 9:8 screen capture. Put a constant 30 fps MP4 beside your JSON, set the relative `capture` path and measure the target in a 1080 × 960 view. Use a separate `follow` sheet with one shot. Each `points` row holds [frame, tip x from left, tip y from top, height, rotation in degrees]. The pointer travels linearly between rows. Add points through a curve, key a small height dip on contact and set the exit position to match the next shot. Render with `parallax.py` as above. A rendered PNG contains the cursor on alpha. The MP4 adds the recording and the soft shadow. Keep the original capture and identify the cursor as an annotation.

### Use real input

For `edit` and `splice`, pass `--waveform voice.m4a` to measure the aligned recording at the specified frame ranges. The included `voice-peaks.json` holds 100 amplitude values for each of two sample intervals. Replace these for new takes. Other examples can reference a new peaks file with `opening` and `reprise` arrays. `signalPeaks` can contain additional named 100-point envelopes for the longer sequence.

For a measured gap, point `proof` at a JSON file with `duration` in seconds and three normalized amplitude arrays named `before`, `pause` and `after`. An optional `frames` list contains eight real image paths in order, four either side of the edit. See `Source/Editor/pause.json` in the private example archive. Omit `proof` to use a generic pause. Keep the difference between a measured interval, a diagram and a screen capture clear.

### Give viewers time to copy

```powershell
python -B "$look/pages.py" "$look/examples/prompts.json" --out revisions/read --proof --save
python -B "$look/pages.py" "$look/examples/prompts.json" --out revisions/read --save
```

The first pass renders the middle frame of each full page. Inspect the text and the `copy.json` report in each numbered directory. The second command renders the clips to `01/page.mp4`, `02/page.mp4` and so on at 1080 × 1920. Pages use 48 samples by default. Each item needs `title`, one to six plain paragraphs in `paras`, a short `example` and the `start` and `end` frames. Brackets mark replaceable words. Begin another group with `--first 3` or a different step number. A long prompt needs a pause cue and a copyable version.

## Use the V3 build kit

1. Select `--look parallax` at intake for a new Short. Use the editorial kit and a split camera. Let V3 record the selected look in the plan. Keep the usual intake, transcript, approvals, timing, review, sound and delivery stages.
2. Plan the events against the actual take. Place a rendered upper clip in the project's shared clips directory so the editorial build resolves it as `assets/clips/watch.mp4`.
3. Print the definitions for the actual scene name, asset and event.

```powershell
python -B "$look/v3.py" revisions/watch-01/upper.mp4 --asset clips/watch.mp4 --name px-watch --event b01.e1 --start 0
```

The helper prints three blocks and leaves the project alone. Put the first inside `build()` in `scenes.py`, the second in scene order at `@BLOCKS` in `timeline.js` and the third after the existing declarations in `owners.py`. Bind the event to the project's actual planned beat. Use `--offset` and `--frames` to reuse part of a clip. All three CLI timing inputs are whole frames. Give separate planned actions their own bindings as needed. Full pages use the kit's full-graphic layout. The helper is for upper plates only.

## Local vertical checks

The same 30 fps camera and continuous voice should start at frame zero. Use a split-ready horizontal source at least 9:8 wide. The preview keeps its full height, crops the sides evenly and takes the lower half. End the caption list on the final exclusive frame. Each text line should fit on a phone, preferably 22 characters or fewer, with 26 as the limit. For a 30-frame clip the following list covers every frame once.

```json
[{"in":0,"out":15,"text":"STEP ONE"},{"in":15,"out":30,"text":"SETUP"}]
```

```powershell
python -B "$look/stage.py" --plate revisions/watch-01/upper.mp4 --camera face_half_4k.mp4 --voice voice.m4a --captions captions.json --out revisions/watch-preview.mp4
python -B "$look/timeline.py" timeline.json --camera face_half_4k.mp4 --voice voice.m4a --check
python -B "$look/timeline.py" timeline.json --camera face_half_4k.mp4 --voice voice.m4a --out revisions/full-review.mp4
```

The `timeline.json` in the archive demonstrates a multishot cut. Its `clips` use a relative `file`, `layout` of `upper` or `page`, `in`, `out` and optional source `offset` in frames. Keep ranges contiguous. Split a caption at every change to or from a full page. Caption `center` defaults to y 960 in the split and y 1514 over a page. With `timeline.py`, `--draft` gives a 540 × 960 review. `stage.py --draft` keeps full dimensions with faster encoding. These tools make local reviews with the source voice only.

## Credits and inputs

The bundled Parallax Sans and Parallax Mono are outline conversions for Blender from Inter Tight and JetBrains Mono. The original [Inter Tight](studio/type/inter-tight-LICENSE.txt) and [JetBrains Mono](studio/type/jetbrains-mono-LICENSE.txt) font licenses are included. The Claude mark was converted to geometry from the [LobeHub SVG](https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@latest/icons/claude-color.svg) in the existing project. Use it for the corresponding product. The internal FRONTEND example uses [Impeccable's project](https://github.com/pbakaus/impeccable) and its published [before](https://raw.githubusercontent.com/pbakaus/impeccable/main/docs/images/readme-without.webp) and [after](https://raw.githubusercontent.com/pbakaus/impeccable/main/docs/images/readme-with.webp) pages. Use your own verified material for the next demonstration.
