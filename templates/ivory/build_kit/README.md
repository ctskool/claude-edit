# Ivory build kit

A new raw's project starts here. Its first build writes `beats.lock.json`, `ownership.json` and `events.json`, so `tools/beat_render/run.py` accepts it. A project with none of those is refused, and nothing falls back to all-shared.

`new_project.py` initializes a kit project. Start from [the creative direction](../../../.claude/skills/claude-edit/creative/direction.md) and real footage before searching examples. Previous project folders are optional. Use the selected look and the verified project controls in `run.json`.

## Start

```
python templates/ivory/build_kit/new_project.py <id> [--from-plan] [--full-face, only with allow_full_face true]
```

For a fresh V3 kit, write just `v2/editorial/plan.json` first. With `--from-plan`, setup creates `beats.json` from that same plan, leaving out `captions` and `composition_files`. It refuses existing work. If the beat file already exists, including after an interrupted setup, omit the flag. Setup fills missing files and preserves authored ones. Keep each edit's original beat contract on revision and update its copy and binds together.

Ordinary setup needs `work/<id>/` to hold `metadata.json`, `beats.json`, `words.json`, `assets/face_half.mp4` and `assets/voice.m4a`. It makes `work/<id>/v2/editorial`: a copy of `tools_local/`, `hyperframes.json`, `package.json`, `meta.json`, `CLAUDE.md`, the kit's fonts and GSAP, every look's fonts and images, and hard links to `shared/*` and the face and voice files. `--full-face` also links `face_full.mp4`, only when the run has `allow_full_face` true. A repeat run keeps existing sources and assets and links newly added shared files. Replaced assets need an explicit replacement; Setup never silently overwrites one.

HyperFrames stays 0.9.13. `run.py` fails closed on anything else.

## What you write

| File | You write |
|---|---|
| `plan.json` | Everything below. The planning step writes it (`short-build.md`, section 3) |
| `tools_local/owners.py` | Windows, HUD rows, binds |
| `tools_local/scenes.py` | Scenes in `build()`, where `# @SCENES` sits |
| `tools_local/timeline.js` | One block per scene, where `// @BLOCKS` sits |
| `tools_local/style.css` | Only what a new component needs |

Leave `build.py` and the shell of `timeline.js` alone. A change to either touches every beat. `index.html`, `beats.lock.json`, `ownership.json` and `events.json` are generated: never edit them.

## plan.json

Use zero-based positions in the supplied `words.json` array for `word_i` and caption `words`. Preserve the original `i` values. After a cut, the 26th word can have `i = 26` while its position is `25`. When generating a plan in Python, use `enumerate(words)` to keep the two separate.

Required, and `build.py` stops in words if one is missing:

- `duration`: a finite number equal to `metadata.json` duration. The build stops before a render if missing or different.
- `beats[]`: `id`, `start`, `end`, `say` (its transcript text), `layout` (`split`, `full-graphic`, or `full-face` when `allow_full_face` is true), `anchor`, `sub_anchors` (a list), `actions` (a list), `proof_span` (`[start, end]` or null), plus its `assets` and `crops`.
- Every anchor, sub-anchor and action is an object with its own `event_id`, `b12.e1`, `t` in seconds, `what`, and `word_i` when it lands on a word. An event id is never renumbered.
- `captions.chunks[]`: `beat`, `text`, `words` (word indexes), `on`, `off`, `position` (`seam`, `takeover`, `fullface`), `accent`, `accent_words`. A chip opens at most 5 frames ahead of its first word, or the source check reads FAIL. Near a layout switch the build moves it onto the switch, and if that is too far ahead the chip waits and the seam stays empty until it opens.
- `cta_start`, `allow_full_face` (a JSON Boolean), `allow_full_face_source`.
- `composition_files`: exactly `["tools_local/build.py","tools_local/scenes.py","tools_local/timeline.js","tools_local/style.css","tools_local/owners.py"]`.

Beats touch end to start, the first starts at 0, the last ends on `metadata.json` duration exactly, and none is empty at 30 fps. Layout runs come from the beats, so there is no table of them to keep in step.

`cta_start` comes from the first CTA word's start in `words.json`. Record the word index and quote in `cta_start_source`, or explain why there is no CTA. A beat's `proof_span` protects audible product or demo evidence. Name the clip and composition interval in `proof_span_source`. For muted screen footage under narration use null and give that reason. Verify both sources in `beats.json` and carry them into `plan.json`. Derive any missing legacy fields from the transcript and media.

If the idea calls for a generated illustration, follow [intake](../../../.claude/skills/claude-edit/intake.md). In Codex use the built-in image tool. In Claude Code use the specified `codex exec` command. Without Codex use real assets or original graphics. Record each generated image's exact prompt, path and dimensions in `ASSETS.md`. Setup links `shared/scenes/<beat>.png` into `assets/scenes/`. Rerun `new_project.py <id>` to link a later arrival.

## Looks

New V3 plans copy `look`, `bottom` and `allow_full_face` with their sources from `run.json` at intake. Charcoal is the default look. An explicit revision may override the intake as described in [short build](../../../.claude/skills/claude-edit/short-build.md). Historical plans without a look keep their original Ivory fallback. With it, `build.py` reads `looks/<name>/`: it appends `look.css` after `style.css`, and swaps each literal in `look.json`'s `remap` wherever a scene or the timeline wrote it (the kit's own helpers carry ivory's clay as a literal). `new_project.py` copies every look's fonts into the project, so the look can change later with no second setup. A look that needs its own element brings a helper: charcoal's ground band is `ground()` in `scenes.py`, described in `looks/charcoal/LOOK.md`.

A new look is a new folder with `look.css`, `look.json`, `fonts/` and a one-page `LOOK.md`. It must not change a layout, a time or a helper's behaviour: those belong to the kit.

A look may also bring two optional things (the collage look does, `looks/collage/LOOK.md`):

- `assets/`: its own images. `new_project.py` copies every look's `assets/` tree into the project's `assets/` (so `looks/collage/assets/vox/x.png` is `assets/vox/x.png` in the page), never over a file the project already has. If the chosen look has a file the project lacks, the build stops and says to rerun `new_project.py`.
- `motion.js`: a script `build.py` appends at the end of the timeline's function, after every scene block and the shell, just before the two `window.__timelines` lines. It can read `END`, `RUNS`, `WINDOWS`, `tl` and the shell's helpers. It is shell code: it must not name a scene's element id, every position it passes is a number, and a change to it re-renders every beat.

A look with neither builds exactly as before. On an older project, preserve its `tools_local/build.py`. If a requested look needs newer asset or script support, compare the local builder with the kit, merge only the required changes and rerun `new_project.py <id>`. Recheck the full composition.

## A scene, end to end

`scenes.py`, one call per scene group. One balanced element, its id the scene's root, class `scene`, or `scene full` on a full-graphic layout. The root's style holds nothing but opacity.

```python
S.append(own("sc-price", f'''<div id="sc-price" class="scene">
  {card("pr-card", (72, 120, 936, 620))}
  {plate("pr-pl", "shots/pricing.png", (0, 0, 1600, 900), (90, 138, 900, 506))}
  {lbl("pr-w", 90, 680, "Half the cost", 44, "opacity:0")}
</div>'''))
```

`timeline.js`, one block per scene, in window order. Its marker sits alone on a line, and the shell's closing marker stays after the last block. Never write the marker in a comment.

```js
own("scene.sc-price");
// ---- b13 pricing
cutIn("#pr-pl", 23.85, 26.62);
on("#pr-w", 24.4);
```

`owners.py`:

```python
WINDOWS = [["#sc-price", 23.85, 26.62]]             # one row per time the scene is up. A scene can have several
EVENT_BINDS = {"b13.e1": ("scene.sc-price", "#pr-w", "appear", "Half the cost", None)}   # event_id: (owner, target, expect, copy, hold_frames)
COPY_BINDS = [("b13", "Half the cost", "scene.sc-price", "#pr-w", 26.5)]                 # every line of beats.json copy: (beat, line, owner, target, t)
```

- `expect` is `appear`, `change` or `present`. The target is what the plan says happens on the word, not whichever element tweens then. A clip's content cannot be measured, so an anchor inside a clip binds its plate as `present`.
- An event with no bind is `UNVERIFIED`, never skipped and never a pass. Bind every anchor.
- `WORD_FRAMES = 2`: a word-bound anchor may be at most 2 frames early or late. A chip may open at most 5 frames early and at most 2 frames late. An `appear` target must not already be readable on the frame before its word, so the source check fails one that is up a frame early. When that is by design (the element is up on a layout switch that lands a frame ahead of the word), give the bind a sixth field, `lead_frames` 1. Otherwise use `present` only when the plan truly calls for something already on screen. Text's default hold is 30 frames (clipped to its owner's actual window); design that readable hold, or give an explicit justified `hold_frames`. An extra-root owner reaches the end, so its binds need an explicit hold within the real scene window.
- A copy line must match `beats.json` character for character. A sixth field `{"symbol": "logo-x"}` marks a mark rather than text. `{"image": "assets/shots/x.png"}` marks text inside a real capture, which stays `UNVERIFIED`.
- A word changed in a graphic must also change `beats.json` copy and its `COPY_BINDS` row, or the source check reads FAIL.

## A clip that ends before its scene

Keep a clip window within the source length remaining after `media_start`, or hold its last real frame underneath with `vplate`'s `stills` argument. From the project folder:

```bash
mkdir assets/held
ffmpeg -sseof -0.04 -i assets/clips/demo.mp4 -frames:v 1 -update 1 assets/held/demo.png
```

```python
vplate("demo-pl", [("demo-held", "held/demo.png", "")], "clips/demo.mp4",
       (0, 0, 960, 540), (90, 138, 900, 506), 12.0, 3.0, 0)
```

The video plays for its real 3 seconds; the still remains through the scene window. The still uses its own PNG path and dimensions. Snapshot after the video ends as well as during it. A black panel is a defect.

## HUD

HUD rows in `owners.py` turn on the strip: `["strip", t]`, then `["seat0", t]` up to `seat4`, and `ring0` to flash a socket. Set `HUD_LABEL`, `HUD_PLUGS` (one `[symbol id, "ic" or "mk"]` per seat) and `HUD_BINDS`:

```python
HUD = [["strip", 6.8], ["seat0", 7.36], ["seat1", 32.2]]
HUD_LABEL = "THREE TOOLS"
HUD_PLUGS = [["i-grid", "ic"], ["logo-claude", "mk"]]
HUD_BINDS = {"strip": "#strip", "seat0": "#plugs .plug:nth-child(1)", "seat1": "#plugs .plug:nth-child(2)"}
```

Every link runs to the last frame, so a note on one touches everything after it. What the HUD counts on a new short is an open decision in `layout.md`. If the plan has nothing to count, leave `HUD` empty and flag it.

## Bottom-half punch-in

Use `EXTRA_ROOTS` for a split beat marked as a jump-cover punch-in. Put an action in `plan.json` with its stable `event_id`, join time `t`, `what: "bottom-half punch-in"`, `scale: 1.08` and `end` (normally 1-2.5 seconds later). Keep it inside that scene's split window. This changes only the real `face_half.mp4` pixels inside the clipped `#face-wrap`; no synthesized person, bottom fade or full-screen layout.

In `owners.py`, add `EXTRA_ROOTS = {"scene.sc-cover": ["#face"]}`. In that scene's existing timeline block, for a join at 12.0 and a window covering 12.0-14.0:

```js
tl.set("#face", { scale: 1.08, transformOrigin: "50% 50%" }, A(12.0));
tl.to("#face", { scale: 1, duration: 0.16, ease: "power2.out" }, 13.34);
tl.set("#face", { scale: 1 }, A(13.5));
```

The scale is cut in on the join, held, and reset before the window ends. All extra-root tweens, including the reset, must start and end within one of this scene's windows (`--audit` checks that). Bind its action as `change` on `#face`, with an explicit `hold_frames` ending before the reset. Give other text binds explicit holds within the actual scene window too: ownership's conservative interval reaches the last frame.

New kit builds can print `PUNCH-IN` when a confined scene writes to `#face` and its own children independently. Use double-quoted IDs and one literal `tl.set`, `tl.to`, `tl.fromTo`, `show` or `hide` per line with a numeric position or `A(number)`. The builder recognizes a small set of motion properties. It keeps the full owner interval for auditing. A graphic, still or local animation change affects the beats overlapping `visible_frames` when the ordered camera writes remain identical. Camera changes still reach the end.

Older project builders, popout, extra roots beyond `#face` and code outside this subset keep the broader dependency. Respect each `WHOLE RENDER` warning. Use `python -B tools/project.py impact <id>` from the editor root to see the actual scope and record it in `RUN.md`. Use `WINDOWS` when locating a note. This recipe was rendered on real footage at the review profile (540x960, 30 fps) in `work/beat-first-real-punch-20261101`; `python tools/tests/test_kit_media.py work/beat-first-real-punch-20261101` checks the decoded punch-in and held-frame pixels. A source audit alone does not prove a rendered punch-in.

## Popout bottom

`plan.json` may carry `"bottom": "popout"` and `"bottom_source"`. Without it, or with `"split"`, the page is byte for byte what it was before popout existed. With popout, `build.py` reads `assets/popout.json` (written by `python tools/popout.py make <project>`) and swaps in the shared card, cut-out and styles from `tools/popout.py`. It doubles every `"#face"` tween onto `#face-fg` and adds `#face-fg` to any `EXTRA_ROOTS` entry that names `#face`, so a punch-in still works. Write punch-ins on `#face` as before. Rules: `templates/HOUSE.md` "Popout bottom".

## A beat that holds the last beat's picture

If a beat shows the same card or capture in the same place as the beat before it, give it no entrance. `cutIn` drops the card 33 px and snaps it back, so on an unchanged picture it reads as a hitch. [Chase] heard this on 1030-2, b28 into b29.

Open with the slow push only, and start its scale where the last beat's push ended, so the join holds still:

```js
tl.fromTo("#b-g", { scale: 1.01508, transformOrigin: "50% 50%" }, { scale: 1.03085, duration: 3.033, ease: "none", immediateRender: false }, A(21.267));
```

Fade anything that won't carry over, such as an outline, before the join.

## One frame early

`show(sel, t)` fires at `A(t)`, 4 ms before `t`, so it lands on the frame at `t`. A tween that starts the same thing at plain `t` starts after it, and a frame that falls in those 4 ms shows the thing finished for one frame. Most times have no 30 fps frame there, so review never sees it, and a 60 fps final does. Any tween paired with a `show` takes the same time: `show("#x", 2.32)` with `tl.fromTo("#x", ..., A(2.32))`, as `popFirst` and `slotPop` do. The build prints `FRAME GAP` for a pair that misses. It does not stop the build.

## Beat join lines

`BEAT JOIN: #sc-x is up across the join at 23.43` is not a stop. Each beat renders as its own segment. A scene whose window crosses a beat edge can come out in two slightly different states, and the card jumps on that one frame: on the first light-path test a card moved 14 px, because `cutIn`'s push took a different transform origin in the segment that started mid-scene. No source check sees it. Make the two beats one, or give the scene one window per beat as the section above describes. After a render, `python tools/beat_check/jumps.py <project>` names any such frame as `JOIN`.

## Build stops

`python tools_local/build.py` prints `BUILD STOPPED`, writes no `ownership.json`, and exits 1. Fix the source it names and build again. These rules come from `tools/beat_render/confine.py` and `ownership.py`, because no hash of one block can cover what they allow.

| The message says | It means | Fix |
|---|---|---|
| `tl.to() with no position`, `with a label or relative position`, `with a position that is not a number` | A tween would land relative to whatever came last, in another block | Pass a number: a literal, arithmetic on literals, or a name in the block that only ever holds those |
| `show() with no time`, `with a time that is not a number` | The same, through a helper | The same |
| `.to() chained after another call` | The chained tween has no position of its own | One call per tween |
| `tl used other than by a call`, `<helper> used other than by a call` | Something holds `tl` or a helper where it cannot be read | Call them directly |
| `N top-level elements, not 1`, `its one element is not #sc-x`, `<x> is not closed` | A region must be one balanced element, its scene's root, because a window controls that root's opacity | Wrap the scene in its root, and close what is open |
| `defines #x, and the shell uses that id` | A selector in the shell would find the scene's element | Rename it. Scene ids carry a scene prefix |
| `declares X, and code outside the block uses it` | A constant crossed blocks, and block hashes cover their own text only | Keep it inside one block |
| `id x is in both` | Two regions share an id | Rename one |
| `windows and owners differ`, `DOM regions and JS blocks differ` | A scene has no window, no block or no region | Add what is missing. An empty block still needs its marker |
| `binds unknown owner`, `binds for events the plan does not have`, `copy binds that match no line` | A bind points at nothing | Fix the row, or `beats.json` copy if a word changed on purpose |
| anything naming `plan.json` or a beat | `plan.json` lacks what the build reads | The field list above |

`conform.py --audit` is the same idea, in the page. It runs before anything renders, and anything but PASS stops the run. It catches a block tweening outside its own root, a window opened from inside, and any position that was not a number when the page built.

## Whole render lines

`WHOLE RENDER: scene.sc-x stays in the shell` is not a stop. The scene is treated as shared, so any later change to it re-renders every beat. It costs time, never a wrong picture. The first whole-render figure on a shared machine was 346 s for 107 s of video. A five-note round was 173 s.

A block stays local only if all it does is on the short list: `tl.to`, `tl.set`, `tl.from`, `tl.fromTo` with numeric positions, the helpers in `BLOCK_HELPERS`, a few pure methods (`forEach`, `map`, `filter`, `slice`, `Math.*` and the like), and arithmetic on its own names. It reads nothing else and writes no member. A template literal, a regular expression, `.style`, an `onUpdate`, or any shell name sends it to the shell.

A region stays local only with tags and attributes on `confine.py`'s short list. Tags: `div`, `span`, `p`, `b`, `i`, `em`, `strong`, `br`, `img`, `video`, and plain SVG shapes. `<canvas>`, `<iframe>`, `<style>`, a `data-` attribute of your own, or an id another owner points at sends it to the shell.

Fix each line unless the plan truly needs it, and list what is left in the build's result.

## QA, in this order

Use the current style directory `$P` from [project status](../../../.claude/skills/claude-edit/application.md).

1. In `$P` run `python tools_local/build.py`. After each stable group, use `python -B tools/beat_render/preflight.py "$P" --beats b01,b02` from the checkout root for early feedback on those beats.
2. On the complete build run `python -B tools/beat_render/preflight.py "$P" --all --at 0.2,1.3,3.5` from the root. Choose real times from this cut. It runs the checks below together while preparing review media. Read the logs and inspect every still. Fix problems and rebuild before [short review](../../../.claude/skills/claude-edit/short-review.md).

For individual diagnostics use the following commands. A successful full pass on unchanged inputs already includes them.

- From the checkout root run `python -B tools/beat_check/conform.py "$P" --all`. Require PASS on `owner_audit` and inspect `motionlint`. The renderer checks ownership again before capture. Pre-render exit 3 can mean missing render references. Resolve every FAIL. Exit 4 stops QA.
- From `$P` run `npx hyperframes lint`. For a separate motion report, run `python -B tools/motionlint.py "$P/index.html" --pack editorial` from the root.
- From the root run `python -B tools/beat_check/geometry.py "$P"`. Inspect warnings. From `$P` run `npx hyperframes snapshot --at <times>` and inspect at least one frame per scene. See [preflight details](../../../tools/beat_render/README.md#before-capture).
