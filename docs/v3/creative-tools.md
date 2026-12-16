# Optional tools for an original edit

Choose the idea from the take first. What should the viewer notice, and what would make them care? Keep the concept and the existing planning questions in the usual brief. Use only the parts below that suit that idea. There is no required opening, rhythm, effect, number of layers or visual style.

- [Find a recorded action](#find-a-recorded-action)
- [Prepare independent work](#prepare-independent-work)
- [Place and animate an object](#place-and-animate-an-object)
- [Connect a Short](#connect-a-short)
- [Connect a long chapter](#connect-a-long-chapter)
- [Check the result](#check-the-result)

All examples use an editor checkout with the normal dependencies. Run commands from its root. Replace `work/ID`, filenames, words and numbers with the actual project data. Keep the same HyperFrames, FFmpeg, GPU queue, render profiles and approval path. New authoring is optional. Existing projects can keep their original builders unchanged.

## Find a recorded action

For a particular line in a long take, try a short passage first.

```sh
python tools/footage.py find work/ID "when I release" --quick --context 3 --limit 2 --sheet
```

Open the local HTML path in `sheet`. Look at the original frames on either side and play through the action in the source. A speaker might describe a result while the screen shows notes. Keep unsupported claims off graphics. Use the existing fact and source checks.

- `--quick` decodes the passages around the spoken matches without waiting for the complete index. Use a distinctive phrase. A frequent word can require many seeks.
- `--speech-only` uses just the transcript to pick candidates. Add `--frames` for actual PNGs or `--sheet` for PNGs with an offline contact sheet. `--also "another phrase"` shares one search across several questions.
- `--uncut` works on the original session including discarded takes. Otherwise a present `raw/edl.json` restricts results to retained spans. With no EDL the clock is raw. Read the reported clock each time.
- `--context` sets the radius in seconds on either side, clipped to the same take and keep. `--near` limits hits to within that radius of a time in **seconds** on the active clock. `--limit` applies per phrase. Unmatched phrases are listed.

For repeated visual searches, run a single index job in the background once `raw/session.json` and the source media exist. Use `--uncut` during an evolving cut and search again against the current cut. Skip a full scan if the screen is static or irrelevant.

```sh
python tools/footage.py prepare work/ID --uncut --workers 2
python tools/footage.py find work/ID --near 61.5 --context 8 --sheet
python tools/footage.py find work/ID --like still.png --limit 3 --frames
python tools/footage.py find work/ID "when I release" --also "opens again" --sheet
python tools/footage.py find work/ID --video demo.mp4 --like still.png --sheet
```

With no phrase or reference, the results are screen changes. The index compares whole frames and areas within a 16 by 9 grid, using 128 by 72 images sampled twice per second. It can miss quick or subtle actions. The strongest tile and the following second of stability are hints for inspection. Reference matching compares downsampled color and composition. Similarity is not a probability. There is no OCR, semantic identification or claim validation. A separate `--video` uses milliseconds as its clock and has no linked transcript.

Read `results` in the JSON output. `speech` distinguishes consecutive words from weaker matches with intervening words. `action` holds the spoken range or sampled visual moment. `screen.at` identifies a nearby screen candidate. `context` gives the surrounding retained footage. The recording address includes the take number (zero-based), raw session frame, local file frame, cut frame where applicable, video time and FFmpeg seek time. The last includes the recording's stream offset. A sampled frame can differ from the spoken instant. Use the frame addresses in each job for the actual extractions.

A still can match many moments in a recording. For a visual search without a phrase, `context.words` includes up to 20 nearby transcript words fully inside the retained context when available. For a still, `screen.near_tie` points to another candidate in the search scope scoring within 0.001, at least two seconds away in the raw session or on a different take. This warning works even with `--limit 1`. A unique score still needs inspection. For a repeated screen, combine the still with a distinctive line or a time hint.

```sh
python tools/footage.py find work/ID "when I release" --like still.png --quick --sheet
python tools/footage.py find work/ID --like still.png --near 61.5 --context 6 --sheet
```

### After a cut changes

```sh
python tools/footage.py recut work/ID previous-edl.json 120 175
python tools/footage.py joins work/ID
```

Save the previous EDL before a recut if you need a proposal. Intervals include the first frame and exclude the last. A proposal requires matching cut input identities and one contiguous retained span of one take in both cuts. The command never moves scenes, approves a cut or changes files. Check the new context, word timings, holds and downstream dependencies. Revisit the idea if a join splits the selection, a take moved in the session or the source changed.

For a kit Short, `joins` reads the prepared face map and the cut. Its `frame` is the first retained **camera output** frame at 30 fps. A new composed beat one frame off a BIG join stops the build. Inspect both sides before correcting the edge. If the offset is deliberate, record the actual join frame and a reason with `board.intentional_join(frame, reason)` and keep the normal checks. Larger differences are called out for judgment. Missing join data stays unverified.

## Prepare independent work

One editor owns a Short. One lead directs a long episode and divides chapter work as usual. Start independent extraction and measurement while writing. Separate tasks by input readiness. Use `--only-jobs` to get crops and measurements without waiting for any full scan. Two CPU workers are the default. Choose one on a busy machine or up to four when justified. The tool runs no GPU render or arbitrary shell jobs.

```sh
python tools/footage.py prepare work/ID --jobs jobs.json --only-jobs --workers 2
```

Supply a JSON array. Replace the sample absolute paths with valid local files.

```json
[
  {"name":"detail", "frame":184, "crop":[112,48,780,412]},
  {"name":"crop", "still":"/absolute/path/plate.png", "crop":[60,16,660,320]},
  {"name":"type", "font":"/absolute/path/face.woff2", "text":"Chosen words", "size":74, "width":700, "leading":1.12, "tracking":-1}
]
```

`frame` uses the active clock. Crops are source pixels in x, y, width, height order. Check orientation and actual output. The browser loads the given font file and returns natural width, height, overflow and wrapping at the chosen width. Leading is a multiplier. Size, tracking and width are pixels. Check the real composition too, especially fallback glyphs, variable fonts and transforms. No text is rewritten or shrunk.

Results include per-job errors, cache hits, hashes and elapsed time. Use total elapsed time to compare concurrent runs. Exit 1 means a job failed, exit 4 means the request or measurement could not complete. Inspect the individual errors. Keep valid outputs and rerun failed work after fixing its inputs.

The private cache under `work/_creative/` can contain source pixels, file paths, text and evidence sheets. Keep it out of releases. A full scan uses about 190 MiB per recorded hour before any PNGs. It saves the sampled pictures and a compact record of screen changes. A damaged change index can be rebuilt from verified samples without decoding the recording again. The tool checks source content and existing products, coordinates concurrent producers by key and publishes complete products atomically. It rereads large sources to verify identity, even on a cache hit. Font measurements are fresh. The project and originals are read-only to this command. Copy only the verified assets you choose into the normal project locations.

## Place and animate an object

The Python and JavaScript entry points share [one build-time compiler](../../tools/creative/motion.mjs). It emits ordinary markup, literal GSAP calls and local check data. Nothing chooses a palette, composition, easing, sound or cadence. You can use any HTML, SVG, CSS, native kit helpers or original timeline code. You can also leave a shot alone.

A layer contains an escaped `label` or trusted `html`, an optional box in parent pixels, and any style. `parent` is another key in this scene. Order siblings in paint order. IDs start with a letter and contain letters, digits, hyphens or underscores. A layer key becomes `#sceneId-key`. Choose stable names, and style differently for each idea.

| Operation | Meaning |
| --- | --- |
| `set(at, …)` | Set properties on the named frame. Python takes keywords and JS takes an object. |
| `move(at, frames, from, to, ease)` | Start the given number of frames earlier and **arrive** at the cue. Supply both states and the ease. |
| `follow(at, frames, path)` | Move by x/y translations along four cubic control points or a function of progress from 0 to 1. |
| `track(at, frames, sample)` | Use your own function returning a consistent set of GSAP properties at each sample. Useful for coupled or nonstandard motion. |
| `watch(at, hold, …)` | Measure the declared hold, including intermediate frames. Python takes keywords and JS takes an options object. |

Moves use `immediateRender:false`. Set starting CSS or a prior state explicitly for the time before motion. Sampled paths and tracks emit one segment per frame. Keep functions deterministic. For long or intricate motion, write native code when that is clearer or more compact. Keep each property's writes separate in time. Use custom timeline code for callbacks, repeats, special plugins and orchestration.

Time inputs are whole **local frames** from the scene's first frame. Zero is the first visible frame. An object can instead address a phrase, a plan event in a kit Short, an absolute output frame, or the exclusive scene end. `offset` is always in frames.

```python
word("release the handle", offset=-2)
word("release the handle", edge="end")
{"event": "b02.e1"}
{"frame": 131}
{"edge": "end", "offset": -1}
```

Use a unique phrase within the window. Disambiguate with more words or `index` at a verified array position. A Short's word `i` may skip numbers. A long chapter also supports `{word:"release", source:82}` for a verified raw transcript ID. The compiler stops on ambiguous, missing or cross-boundary phrases. Keep the working Short on the 30 fps source grid. The usual derivative builder handles final delivery rates.

To tie a drawing to a measured location, use Python `Registration` or JS `registration`. Supply source dimensions, viewport, CSS fit and optional fractional object position. `.image`, `.point(xy)` and `.box(rect)` return placed coordinates. A cover fit may put details outside the viewport. Check the actual crop.

```python
from creative.author import Registration
placed = Registration([1920, 1080], [40, 120, 960, 540], "contain")
x, y = placed.point([measured_x, measured_y])
```

## Connect a Short

Keep the normal plan, facts, captions and beat decisions. With a new Ivory-based kit, add `compose(board)` in `tools_local/scenes.py`. Leave the existing `build()` for any manual scenes and keep exactly one `// @BLOCKS` insertion point in `tools_local/timeline.js`. The fragment below assumes the plan has the named split beat, event, copy and phrase, with room for the move and holds. Replace those assumptions with the actual take.

```python
def compose(board):
    from creative.author import Layer, word
    mark = Layer("mark", [95, 320, 22, 22], style="background:currentColor")
    mark.follow(word("release the handle"), 12, route).watch(
        word("release the handle"), 16, safe=viewport, avoid=["note"])
    note = Layer("note", note_box, label=planned_copy, style=type_css)
    note.copy(0, hold=36).bind("b02.e1", "present", 20)
    board.scene("b02", mark, note)
```

Here `route`, `viewport`, `note_box`, `planned_copy` and `type_css` are your own values. Use `.copy` for an actual planned line in this kit and `.bind` for its actual event target. Expectations are `appear`, `present` or `change`. Optional `lead` counts frames before the event, included in the hold. These declare checks and do not create reveals by themselves. The kit generates the scene window, owner block, copy and event rows from the declaration. Keep only one source for each. Continue using manual owner tables for native scenes, persistent HUD, extra roots and special assets.

`board.scene` accepts `name`, `style` and extra native GSAP in `raw`. Its default name is `sc-` followed by the beat ID. Keep custom writes confined to their owners. Run the normal `python tools_local/build.py` in the editorial folder and inspect its output. Projects whose copied builder predates this hook can keep using the manual path. Never assume an older builder calls `compose`.

### Sky and Blueprint

Use the existing `short.py` with the editor's `tools` directory on the Python import path. `overlay` returns a timed layer fragment and timeline statements. It takes the engine name, local ID, current words, start and end **seconds**, then any layers.

```python
from creative.author import overlay
markup, moves = overlay("sky", "detail", words, start, end, mark)
HUD += markup
JS += "\n" + moves
```

Use the scene, moving stage or HUD according to the intended coordinate system. The camera can hide a stage element. For `"blueprint"`, put markup inside the chosen region and add the statements inside the existing `window.BP_KEYED = function(tl){ … }` hook. Preserve its other actions, the engine's host clock and sound route. Use `.watch` in these two engines.

## Connect a long chapter

Use the kit's original clock for chapter boundaries. From a regular `work/ID/full/tools/sections/` or sibling writer copy, import the helper alongside the kit.

```js
import * as K from "../kit.mjs";
import {chapter, layer} from "../../../../../tools/creative/motion.mjs";

const detail = layer("detail", {box: measuredBox, html: markup, style: css})
  .track({word:"release the handle"}, durationFrames, sampleByProgress)
  .watch({word:"release the handle"}, holdFrames, {safe: viewport});
chapter(K, sceneId, from, until, [detail], {wrap: chosenWrap});
```

Supply the measured box, art, timing and your own motion function. Choose face placement explicitly with the normal kit calls. `chapter` uses the current mapped words, records cues through the kit and keeps motion local to the scene. It reserves the kit's automatic exit unless you set `exit:false`. You can pass `css`, `wrap` and a `raw: ({at, selector}) => ...` callback that returns native timeline statements. Inside the callback `at(cue)` gives local seconds. Use native `K.scene` directly for any other technique. Keep real clip declarations in the usual media path.

## Check the result

Use the existing project preflight. The motion check runs only for built pages carrying declared holds. It seeks the real timeline at each frame of each hold. Inspect `motion.log` with the other reports. Chapter frame numbers are local. For a focused diagnostic, run one of the following against an already built project.

```sh
python tools/creative/watch.py work/ID/v2/editorial --beats b02
python tools/creative/watch.py work/ID/full --scenes sceneId
```

`safe` is a stage rectangle. Kit scenes default to the panel or full graphic. `avoid` lists other layer keys. `change:true` asks for a difference from the previous frame at the cue. For a deliberate geometric exception, include a specific `why` on that hold. It stays in the report. Missing visibility, a wrong label or a lost change still fails. No exception overrides native checks.

Browser geometry can detect clipped boxes, text overflow, collisions between labels and invisible holds. It cannot establish legibility, full pixel visibility through masks or foreground media, attention, audio sync or truth. Custom scripts and unmarked intervals still require inspection. Check real footage and transitions in motion, listen, retain independent reviews, and use the existing pilot, approval, sound, final render and delivery checks. A passing diagnostic never approves a cut or picture.
