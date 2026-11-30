# sky

The **pixel Claude guide** acting the short out on a bright pixel sky. Chase built it up with us on 2026-11-19 on the rea short: the guide itself (five motion rounds, `work/1119-pixel-guide-test/RUN.md`), then picked this look from the stills ("sky", title in a pixel cloud, headline font Jersey 15). It was ported to HyperFrames on 2026-11-20; the HyperFrames frames match the approved test video (`work/1119-pixel-guide-test/out/pixel-guide-sky.mp4`) to within compression noise (about 1-3/255 per pixel across 20 sampled frames).

**This is not a `build.py` look.** There is no `look.css`, so `"look": "sky"` in an ivory `plan.json` stops the kit build. A sky short is hand-built on this folder's engine after the cut is approved, like blueprint. It is still reviewed in the player and approved by his click: "Review in the player" below. Record `look: sky` and his words in `RUN.md`. His real face and voice sit underneath in the normal split; the top half (1080 x 998) is the sky stage.

## What is in this folder

| File | What it is |
|---|---|
| `sky.py` | The engine's Python side: the guide's SVG poses, pixel props (`blk`), image sequences (`frames`), edge clouds, caption chunks, the HyperFrames project it writes, and `check` / `stills` / `render` through HyperFrames 0.9.13. The sound mix and the HyperFrames runner come from `../blueprint/bp.py` (same house levels) |
| `engine.js` | The timeline helpers (`pose`, `walk`, `moveX`, `hop`/`hopTo`, `blink`, `puffs`, `scene`, `typeInto`, `pose2`), captions, the cloud drift; the short's choreography is pasted in at `/*__SHORT__*/`. Registered on `window.__timelines["sky"]` after the fonts load. Every `tl.set/to/from/fromTo` time within 1/100 frame of a frame start is moved 0.1 ms before it (`AT`), so a time written to 6 decimals never fires one frame late |
| `sprites.py` | The guide: pose grids (one character a pixel, 15 px), props (blade, hammer, video block, book, keyboard), the palette |
| `sky.css` | The stage and the theme: stepped sky gradient, cream-framed cards with a navy outline, grass-and-brick floor, titles in a pixel cloud |
| `fonts/` | Jersey 15, Hanken Grotesk 600/700/800, JetBrains Mono 500/700/800 (SIL OFL 1.1, licences beside them) |
| `plus.py` | **sky+, the side-scroller engine** (2026-11-28): a layer over `sky.py` that adds a camera (`cam`), a contact shadow that follows him (`ground`), squash and landing (`squash`, `land`), screen shake (`shake`), a big guide with 2x-res expressive eyes (`BIG`, `big`/`bigoff`), clones, ghost trails, speed lines, sky moods (slate, bp, gold as see-through tints, so `skies.py` recolours them), rain, sun beams, parallax (`data-depth`), and ten new poses (strain, skid, lookdn, wave, sit, wide, shut, flat, dash, carry), and `full(t0, t1, capY)` for full-screen stretches. A short imports `plus` and calls `plus.main` instead of `sky.main` |
| `examples/fast.py` | **The default starting point** (Chase picked it 2026-11-28): fast-anything as a one-shot side-scroller, 7 zones on one 7,700 px level. Copy it to start a new one |
| `examples/rea.py` | The approved rea short, complete, on the original hard-cut engine |
| `skies.py` | Sky recolours of a finished short: 20 skies (a default set of five), stills, renders, and a distance-from-original ranking. See "Skies" below |

Run a short (from the repo root):

- `python templates/ivory/build_kit/looks/sky/examples/<id>.py check`: the HyperFrames check. Lint and runtime must be clean. The rea short also gets `line_unread` warnings (word-paced captions and fast beats, the approved pacing), a clipped-text note on the hook's big counter, and contrast flags on orange text on cream. Those are the approved design.
- `... stills 3.9,18.8`: HyperFrames snapshots in `<OUT>/checks`.
- `... render 4k`: `hyperframes render --resolution portrait-4k`, then `tools/finish.py` to -14 LUFS: `<OUT>/<NAME>_4k30.mp4`. The rea short took 3 minutes at 4K on the RTX 5090. Run it in the background.

## The side-scroller (the default since 2026-11-28)

Overnight 2026-11-27/28 four past sky shorts were remade in four different takes. Chase picked the side-scroller; for now every new sky short is one [Chase, 2026-11-28: "I'd like the scroller to be the default for the next couple"].

- **One continuous level.** The short is one wide world (about 1,100-1,300 px per zone, a zone per beat) that the camera travels through with `cam()`. Each idea is a place with a mechanic: a race track, a plaza with a lever, a workbench, a trapdoor down to an underground room and a spring back up. Travel between zones is fast (0.22-0.3 s whip-pans or drops, ghosts and speed lines on him), never a slow walk; a hard cut is still fine where it's the best tool.
- **The guide causes the change to the real material**, on the key word: he is the fast thing in a race, pulls the lever that raises the real page, stomps the record button, kicks the slow block out. When the line needs proof he steps back or leaves; the real thing reads on its own.
- **Weight and scale.** He has a contact shadow (`ground` when he stands on a card or ledge), lands with a squash, crouches before a jump. The big guide comes 1-3 times a short, on the emotional beats (awe at a number, a proud payoff), never covering a title or the proof.
- **Moods per zone** tell the story: overcast before the win, the blueprint grid for "how it works", a dark room for "under the hood", gold sun beams on the payoff.
- **Shake sparingly** [Chase, 2026-11-28: "I like it but I don't need it SO much"]: one or two hero hits per short, small (`shake(t, 6-7, 4)`). Other impacts get the squash and dust only.
- **When his product is the star, keep it whole and readable** [Chase, 2026-11-28, on the Jarvis reality-bleed pilot: "difficult to follow as jarvis (and the interface itself) is the star of the show"]. Don't tear it up or crowd it with the guide.
- **The hook reads at frame 0**: the first frame shows the idea whole (both racers, both logos); camera moves come after the first read.
- **Full screen here and there** [Chase, 2026-11-30: "shouldn't there be instances where it's also going to like full screen? ... give it the full screen before going back to the split screen"]. `full(t0, t1, capY)` (plus.py) gives the stage the whole 1080 x 1920 frame from t0 to t1. His face is hidden under it, and captions that start inside move to frame y `capY` (default 1520, like charcoal's takeover chip; use a clear band such as a ground line when the lower frame is busy). Use charcoal's takeover triggers: a reveal, A vs B, a big number, a drop or climb the level is built around, a demo. Aim 1-2 per short, 2-4 s each, both switches hard cuts on a stressed word or sentence start, and cover a jump cut with one when you can. Set `cam()` at t0 so the world fills 1920 px of height (design that zone tall: a cross-section of surface and vault, a tower, a long fall), and set it again at t1 for the split. Mood divs must be 2,000+ px tall to cover the frame. The first one: the fast-anything vault drop shown in cross-section, surface above and vault below (14.37-17.44).

## The system

- **Act it out / step back** [Chase, 2026-11-19]. When the line names something he can physically do, he does it, on the key word (cuts the video with a blade, catches the video he is handed, smashes it into its parts, ground-pounds it, types the code, holds up the guide). When the line needs proof on screen, he steps back: a peek over a card's edge, a lean in from the frame edge, or off screen while the real capture carries it.
- **On the hard-cut engine (rea), every join is a hard cut** (`scene(t, '#id')`). Not every transition is him pulling a screen; Chase disliked the iris and the tow (v4 notes). The side-scroller replaces most joins with fast camera travel, which isn't a "transition" in that sense.
- **The guide moves like a sprite**: stepped eases (`S(n)`) for him and his props, smooth eases for graphics. Poses swap by `display`. He stands on the floor line `FL = 950`.
- **Real material only**: the case video plays in a card as an image sequence (`frames()`), real screenshots, the report's real text typed in (`typeInto`).
- **Sky**: a four-band stepped blue gradient, white pixel clouds at the frame edges drifting sideways in steps, a different set per scene. **Titles** sit in a white pixel cloud (stepped corners, light-blue underside), Jersey 15 in navy `#1d2b53`, the key word in orange `#e8531e`. **Cards**: cream `#fffaf0` with a 6 px cream frame, a 4 px navy outline and a hard navy shadow; text on cards is navy, soft text `#5b6890`. **Captions**: cream chips on the seam, JetBrains Mono 700, 1-3 words.

## Writing a new short

1. Copy `examples/fast.py` to `work/<id>/v2/sky/short.py` (the side-scroller; `examples/rea.py` only when he asks for the classic hard-cut sky). Lay out the level: one zone per beat (`Z`, `zone()`), the floor and its holes in `scenery()`, the camera key per beat. Set `NAME`, `OUT`, `BEATS`, `IMG`, `WORDS`, `FACE`/`FACE4K`, `VOICE`, `END`, `SOUNDS`, and `CHUNKS` if some captions need hand-set breaks.
2. `SCENES`: one `<div class="scn" id="...">` per beat (the first visible, the rest `visibility:hidden`), each with a `<div class="floor">`. Start the titles at y 150, which `h1` does by default, so they clear the phone's status bar and Dynamic Island [Chase, 2026-11-20]. Drop rea's `H1_TOP = 66`: that keeps the rea test as it was approved. Lay cards out under a title that starts at 150.
3. `JS`: the choreography, beat by beat, with the engine helpers. Put the start state of anything GSAP will transform in the timeline (`tl.set(sel, {scaleY:0}, 0)`), not in CSS.
4. `STAGE`: props that live above the scenes (rea's keyboard). `POSES2` only if his copy appears.
5. Sounds: few, on his actions only (rea has six), vetted slices from `templates/ivory/sfx` at the house levels.
6. `stills` across the whole timeline, look at them, then `player`.

## Review in the player

A sky short is reviewed like a kit short [Chase, 2026-11-22]: the beat review player, notes at exact seconds, rounds, and his Approve click starting the 4K final. `tools/look_player.py` is the bridge; both hand-built looks use it.

- **Where the short lives.** `work/<id>/v2/sky/short.py`, with `OUT` = that folder (`HERE` in the worked copy `work/1118-rea-sky/v2/sky/short.py`). The player needs that layout, and a spec inside the project is snapshotted by every round, so Go back restores it. `BEATS` (the second each beat of his cut starts, the first 0) is what the player shows as beats.
- **First picture.** `python work/<id>/v2/sky/short.py player`: the 1080 review render (waits its turn on `gpu_lock`), then loaded into the player. Serve it with `python -B tools/beat_review_v2/server.py work/<id>/v2/sky` and give him the handoff as SKILL.md section 6 says.
- **A note round** (he says go in chat): `review.freeze(project)`, the smallest change in `short.py`, `player` again, `review.close_round(project, done=[...], not_done={...})`. The whole short re-renders each round (about 2 minutes for the 49 s rea short on a quiet machine, up to three times that when it is busy); beats whose frames changed are marked in the player.
- **Approval.** His click in the player. It runs `short.py final <rev>` through `autofinal.py`: rebuild, refuse unless that is the composition he approved, 1080p30 at -14 LUFS, delivered as `out/<id>_sky_final.mp4` (4K30 only when he asks: `final.json` `{"spec": "4k30"}` or `autofinal.py start $P --spec 4k30`, which runs `final <rev> 4k` and delivers `_final_4k30.mp4`). The few cues are already in the review picture, so there is no separate sound stop. A picture rendered with no cues gets **Approve picture** in the player: his click approves the picture and asks for the cues instead of starting the final (a second click, **Final without sound**, finals it as it is), and the picture with cues gets **Approve** [Chase, 2026-11-30]. Keep `clicks.py wait` running while he is in the player (`.claude/skills/claude-edit/short-review.md` section 6) and answer each click at once.
- **What it does not have.** No per-beat render in use: `player --partial b04` films only the named beats and checks the rest with stills, but measured on 2026-11-22 it is slower than the whole render (HyperFrames' ranged render pays about 1 min 50 s of start-up per stretch, in software capture), so rounds use the whole render until that is solved. Also no native-size beat button, and none of the kit's automatic checks (motion lint, flashes, copy, geometry): the only automatic check is the render's length and that it has sound. Look at stills across the whole timeline yourself before the handoff.

## Skies: one sky short, many skies

`skies.py` recolours a finished sky short without rebuilding it, for posting one video several times as trial reels. It swaps the page's colours by role (sky bands, clouds, title clouds, card frame, navy outline and text, soft text, card shadow, grass, brick), and some skies add a texture or props over the bands: rain, snow, stars, palm trees, an outrun sun, a perspective grid. The guide, Claude's orange, logos, captions, motion and sound stay as they are. Each sky is its own HyperFrames project in `<OUT>/skies/<name>/`.

- `python templates/ivory/build_kit/looks/sky/skies.py list`: the default set (noir, storm, snow, sunset, vicepastel) and all 20 skies.
- `... <OUT> set stills 2.2,6.5,25` (or `noir,storm`, or `all`): snapshots in each sky's `checks/`. Look at them before rendering.
- `... <OUT> set render` (`render 4k` for 4K30): 1080p30 at -14 LUFS, one at a time on `gpu_lock`, delivered as `<OUT>/skies/<id>_sky-<name>_1080p30.mp4` with a contact sheet. A recolour costs only its render.
- `... <OUT> distance`: after `stills` at the same times on the original and the skies, ranks each sky by how far it sits from the original (mean per-pixel colour difference, OKLab x100). Further is better for the duplicate filter; on the Skill Distill short the set ranged from noir 33.0 to snow 13.9, with dawn (6.9) and aqua (8.6) too close to bother.
- `<OUT>` is the built project, the folder `short.py` writes (`work/<id>/v2/sky`). The review player ignores `skies/`: rounds don't snapshot it and the approved composition is `index.html` alone.

What to watch for in a new sky: an orange sky swallows the orange guide and Claude's mark (a golden-hour sky was dropped for that; sunset keeps purple at the top). On a dark sky, labels written straight on the sky in the navy must go light (`light=True` rewrites them in the page, since HyperFrames refuses `[style*=...]` selectors); tint the cloud pixels and the title-cloud fill too, or white clouds read as daytime.

## Rules learned porting it

- HyperFrames refuses CSS selectors that read the inline `style` attribute (`[style*=...]`) and tweens on `left`/`top`: write the sky colours inline, and move with `x`/`y`.
- No CSS transform under a GSAP tween on the same element: the clouds scale on an inner div and drift on the outer one.
- A `.serif` or any font family the page names needs an `@font-face` here, or HyperFrames fetches it from Google at compile time.

## Known gaps

- The rea titles sit at y 66, under the phone's island (as blueprint's did before 2026-11-20). Chase had it posted that way as a trial on 2026-11-20. New sky shorts start titles at 150.
- The worked example's images live in `work/1119-pixel-guide-test/img`, which is local only.
