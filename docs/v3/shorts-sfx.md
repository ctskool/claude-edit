# Shorts SFX · Volume 01

All 74 effects ship with Claude Edit as stereo, 48 kHz, 16-bit PCM WAVs. They work across every Shorts look. Each title below links to the actual recording. Copy its `iv1-` ID into the sound pass. The folder name `ivory` is where the shared palette lives.

[Landings](#landings) · [Presses](#presses) · [Switches](#switches) · [Keys](#keys) · [Typing](#typing) · [Counts](#counts) · [Movement](#movement) · [Paper](#paper) · [Marks](#marks) · [Camera](#camera) · [Pops](#pops) · [Feedback](#feedback) · [Money](#money)

## Find a sound

Choose a recording for a visible action. For a small button, compare [Mouse and Trackpad](#presses) and listen for whether the release should be audible. For a longer action, check the timing against the picture. The tables list each file's full length, including the tail.

Run these from the checkout after [installation](../../INSTALL.md).

```sh
python -B tools/sound_bank.py verify
python -B tools/sound_bank.py find --query connector
python -B tools/sound_bank.py find count --span-ms 967 --ticks 7
python -B tools/sound_bank.py find type --span-ms 1500
python -B tools/sound_bank.py find move --peak-ms 500
```

- **Counts.** Measure from the first visible change to the last. With `--span-ms` the tick filter checks the actual crop. A search for seven clicks over 967 ms finds `iv1-carbon`. Check `ticks_ms` against each change. The first click starts 72 ms into this example. For four evenly spaced steps over 600 ms, `iv1-four` starts on the first frame.
- **Typing.** Match the length of the visible phrase. Command suits about 1.5 seconds. Listen through the last letter and the next spoken word.
- **Movement.** `--peak-ms` ranks recordings by the time from attack to the peak of the full recording. Arc swells for about half a second before it crests.

Search for counts across the entire palette with `python -B tools/sound_spot.py runs count 3 3.6 --ticks 4`. If nothing matches, try a single sound on the result or leave the voice alone. Keep the picture timing intact.

## Place a cue

Use the [sound workflow](sound.md) after picture approval. In a kit brief, replace `b02.e2` with the actual plan event for the connector.

```json
{"cues":[{"event_id":"b02.e2","name":"iv1-socket","job":"main","why":"The plug clicks home."}]}
```

For Sky or Blueprint, add a row to `SOUNDS` using the time in seconds of that same action.

```python
(3.26, "iv1-socket", "main", "The plug clicks home.")
```

For a new timed count or typing run, include `"until"` in absolute seconds and start at `"trim_db": -1`. A single key uses its ordinary job level. Preserve hand-set levels on revisions. [Compare with the voice](sound-study.md#after-picture-approval) before choosing a take.

[Source credits and licenses](../../licenses/shorts-sfx/README.md) · [Machine-readable catalog](../../templates/ivory/sfx/sfx.json)

## Landings

`python -B tools/sound_bank.py find knock`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Socket](../../templates/ivory/sfx/iv1-socket.wav) | `iv1-socket` | 142 ms | A small connector catches in a plug. | Two close edges. Put the second on contact. |
| [Cartridge](../../templates/ivory/sfx/iv1-cartridge.wav) | `iv1-cartridge` | 190 ms | A cartridge or thick part locks into place. | A deeper mechanical latch with a metal edge. |
| [Rail](../../templates/ivory/sfx/iv1-rail.wav) | `iv1-rail` | 150 ms | A part stops at the end of a track. | The little slide before the stop needs visible travel. |
| [Walnut](../../templates/ivory/sfx/iv1-walnut.wav) | `iv1-walnut` | 147 ms | A wooden label or heavy block comes to rest. | The faint rebound gives weight to a rigid object. |
| [Desk mat](../../templates/ivory/sfx/iv1-desk.wav) | `iv1-desk` | 122 ms | A broad card lands on a soft surface. | Dry and weighted. Useful beside a stronger latch. |
| [Glass tile](../../templates/ivory/sfx/iv1-glass-seat.wav) | `iv1-glass-seat` | 146 ms | A thin tile seats in a frame. | A short ceramic ring leaves a little shine. |
| [Suede](../../templates/ivory/sfx/iv1-suede.wav) | `iv1-suede` | 118 ms | A soft card lands lightly. | A muffled touch for a quieter supporting object. |

## Presses

`python -B tools/sound_bank.py find click`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Mouse](../../templates/ivory/sfx/iv1-mouse.wav) | `iv1-mouse` | 174 ms | A mouse button presses down and returns. | A real switch with a lighter release. |
| [Pointer](../../templates/ivory/sfx/iv1-pointer.wav) | `iv1-pointer` | 135 ms | A small target is clicked once. | A dry spring. Keep cursor travel and dragging quiet. |
| [Trackpad](../../templates/ivory/sfx/iv1-haptic.wav) | `iv1-haptic` | 116 ms | A trackpad depresses under a finger. | One contact with no separate upstroke. |
| [Send](../../templates/ivory/sfx/iv1-send.wav) | `iv1-send` | 160 ms | A large button compresses and rebounds. | The press and release belong to one visible push. |
| [Pin](../../templates/ivory/sfx/iv1-pin.wav) | `iv1-pin` | 61 ms | A tiny button depresses. | A very short point that can hide inside a consonant. |

## Switches

`python -B tools/sound_bank.py find switch`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Lever up](../../templates/ivory/sfx/iv1-lever-up.wav) | `iv1-lever-up` | 133 ms | A small switch clicks on. | Brighter of the two lever positions. |
| [Lever down](../../templates/ivory/sfx/iv1-lever-down.wav) | `iv1-lever-down` | 113 ms | The same switch clicks off. | A lower return for the same control. |
| [Metal switch](../../templates/ivory/sfx/iv1-throw.wav) | `iv1-throw` | 132 ms | A physical lever trips over center. | A metal spring, followed by a deeper stop. |
| [Micro switch](../../templates/ivory/sfx/iv1-micro-switch.wav) | `iv1-micro-switch` | 72 ms | A very small rocker snaps forward. | A short stroke for a tight space. |

## Keys

`python -B tools/sound_bank.py find key`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Keycap](../../templates/ivory/sfx/iv1-keycap.wav) | `iv1-keycap` | 149 ms | One padded mechanical key goes down. | A full key with a soft return. |
| [Laptop key](../../templates/ivory/sfx/iv1-chiclet.wav) | `iv1-chiclet` | 133 ms | One shallow laptop key goes down. | A lighter, higher edge than a mechanical key. |
| [Space bar](../../templates/ivory/sfx/iv1-space.wav) | `iv1-space` | 158 ms | The broad space bar visibly depresses. | A low plastic knock with two springs. |
| [Return](../../templates/ivory/sfx/iv1-enter.wav) | `iv1-enter` | 188 ms | A physical Return key commits a command. | A firm end to a single deliberate action. |

## Typing

`python -B tools/sound_bank.py find type`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Command](../../templates/ivory/sfx/iv1-command.wav) | `iv1-command` | 1637 ms | A short terminal command types in three groups. | Fifteen strokes, including two spaces. Best around 1.5 s. |
| [Slim keys](../../templates/ivory/sfx/iv1-laptop.wav) | `iv1-laptop` | 1639 ms | A command types on a shallow keyboard. | A brighter board with two spaces in a 1.5 s phrase. |
| [Prompt](../../templates/ivory/sfx/iv1-prompt.wav) | `iv1-prompt` | 2117 ms | A long prompt fills a text box quickly. | A close mechanical board. The last key suits a 2 s phrase. |
| [Edit field](../../templates/ivory/sfx/iv1-editor.wav) | `iv1-editor` | 2182 ms | A typed line fills a search or editing field. | Brighter springs for a 2 s burst. |
| [Five keys](../../templates/ivory/sfx/iv1-code.wav) | `iv1-code` | 631 ms | A short code is entered. | Five distinct taps over about half a second. |
| [Query](../../templates/ivory/sfx/iv1-query.wav) | `iv1-query` | 1084 ms | A short filename or search types in. | One brief cluster with a light space bar. |
| [Notes](../../templates/ivory/sfx/iv1-notes.wav) | `iv1-notes` | 4086 ms | A longer sentence types at reading speed. | A slower, weighted board. Listen through the end after cropping. |
| [Flow](../../templates/ivory/sfx/iv1-flow.wav) | `iv1-flow` | 4647 ms | A fast sentence continues across a field. | A long line of brisk laptop strokes with small pauses. |

## Counts

`python -B tools/sound_bank.py find count`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Four stops](../../templates/ivory/sfx/iv1-four.wav) | `iv1-four` | 688 ms | Four values fill at equal intervals. | Four contacts at 200 ms intervals. |
| [Quick rise](../../templates/ivory/sfx/iv1-spark.wav) | `iv1-spark` | 363 ms | Small bars reach a value in about 300 ms. | Five quick contacts that open up at the end. |
| [Carbon copy](../../templates/ivory/sfx/iv1-carbon.wav) | `iv1-carbon` | 983 ms | Seven printed rows fill from top to bottom. | A paper edge on each step. The last catches when the line finishes. |
| [Even rows](../../templates/ivory/sfx/iv1-strip.wav) | `iv1-strip` | 888 ms | Seven rows change four frames apart. | Even steps at 30 fps. Listen for the last visible change. |
| [Cascade](../../templates/ivory/sfx/iv1-cascade.wav) | `iv1-cascade` | 933 ms | Twelve bars fall and a result settles. | A descending run, then a distinct final lock. |
| [Downshift](../../templates/ivory/sfx/iv1-steps.wav) | `iv1-steps` | 938 ms | A falling amount slows down toward the end. | Twelve dry steps. Check the local speech level at the first click. |
| [Meter](../../templates/ivory/sfx/iv1-meter.wav) | `iv1-meter` | 1026 ms | A rising count resolves in about a second. | Twelve small, bright key contacts. |
| [Number wheel](../../templates/ivory/sfx/iv1-ramp.wav) | `iv1-ramp` | 998 ms | A mechanical number wheel winds upward. | A quick start followed by a longer gap before the last tooth. |
| [Reading pace](../../templates/ivory/sfx/iv1-decimal.wav) | `iv1-decimal` | 1568 ms | A number climbs over roughly 1.5 s. | Thirteen individually audible contacts. |
| [Rolling total](../../templates/ivory/sfx/iv1-rolling.wav) | `iv1-rolling` | 1678 ms | A dense sequence of digits slows down. | Closely spaced teeth over roughly 1.6 s. |
| [Long climb](../../templates/ivory/sfx/iv1-carry.wav) | `iv1-carry` | 2283 ms | A total builds for longer than two seconds. | Twenty dry ticks with increasing space between them. |

## Movement

`python -B tools/sound_bank.py find move`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Flick](../../templates/ivory/sfx/iv1-flick.wav) | `iv1-flick` | 147 ms | A small rigid corner flicks into view. | A very short, bright pass. |
| [Lift](../../templates/ivory/sfx/iv1-lift.wav) | `iv1-lift` | 230 ms | The top item in a stack lifts up. | A quick intake of air with a clean stop. |
| [Straight edge](../../templates/ivory/sfx/iv1-draw.wav) | `iv1-draw` | 200 ms | A straight edge crosses the screen quickly. | A focused stroke with little tail. |
| [Linen](../../templates/ivory/sfx/iv1-tailor.wav) | `iv1-tailor` | 244 ms | A textured panel enters quickly. | A close cloth pass with weight behind it. |
| [Iris](../../templates/ivory/sfx/iv1-iris.wav) | `iv1-iris` | 355 ms | A compact object opens into a wider field. | A round pull back with a short exit. |
| [Fan out](../../templates/ivory/sfx/iv1-fan.wav) | `iv1-fan` | 511 ms | One object spreads out into many. | Air opens around the center of the group. |
| [Focus](../../templates/ivory/sfx/iv1-focus.wav) | `iv1-focus` | 322 ms | Attention jumps to a different plane. | Short and smooth. Listen for the word after the move. |
| [Eclipse](../../templates/ivory/sfx/iv1-eclipse.wav) | `iv1-eclipse` | 451 ms | A darker panel covers the frame. | Rounded air with minimal rumble. |
| [Glide](../../templates/ivory/sfx/iv1-glide.wav) | `iv1-glide` | 547 ms | A broad comparison panel slides in. | Half a second of motion, soft at the edges. |
| [Arc](../../templates/ivory/sfx/iv1-arc.wav) | `iv1-arc` | 858 ms | A wide divider reveals the shot from right to left. | The swell peaks about half a second after onset. Test a lower trim. |
| [Slider](../../templates/ivory/sfx/iv1-slider.wav) | `iv1-slider` | 890 ms | A large rigid pane rides on a track. | Sustained friction, then a release. Check the middle of the move. |

## Paper

`python -B tools/sound_bank.py find paper`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Paper feed](../../templates/ivory/sfx/iv1-feed.wav) | `iv1-feed` | 320 ms | A physical sheet bites into rollers. | A fast paper rattle with a distinct mechanical catch. |
| [Press roll](../../templates/ivory/sfx/iv1-press-roll.wav) | `iv1-press-roll` | 333 ms | A sheet slides through a printing press. | A cleaner slide and one short stop. |
| [Rewind](../../templates/ivory/sfx/iv1-carriage.wav) | `iv1-carriage` | 318 ms | A strip of paper pulls backwards. | A light rustle leads into a firmer catch. |
| [Folio](../../templates/ivory/sfx/iv1-folio.wav) | `iv1-folio` | 640 ms | A full page bends and falls into place. | A broad paper turn with two surfaces touching. |
| [Loose sheet](../../templates/ivory/sfx/iv1-sheet.wav) | `iv1-sheet` | 260 ms | A single thin sheet skims a desk. | A dry, short pull with no heavy stop. |

## Marks

`python -B tools/sound_bank.py find mark`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Graphite](../../templates/ivory/sfx/iv1-lead.wav) | `iv1-lead` | 237 ms | A short pencil line is drawn. | A single dry stroke. Keep the approved pencil rotation in edits. |
| [Long stroke](../../templates/ivory/sfx/iv1-underline.wav) | `iv1-underline` | 352 ms | A longer pencil mark crosses a line. | Check the end of the visible stroke before trimming. |
| [Felt tip](../../templates/ivory/sfx/iv1-felt-tip.wav) | `iv1-felt-tip` | 263 ms | A highlighter wipes across printed text. | A single thin pass, with no repeated scribble. |

## Camera

`python -B tools/sound_bank.py find camera`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Shutter](../../templates/ivory/sfx/iv1-mirror.wav) | `iv1-mirror` | 196 ms | A camera takes one photo. | Two quick edges from a moving mirror. |
| [Exposure](../../templates/ivory/sfx/iv1-exposure.wav) | `iv1-exposure` | 262 ms | A physical shutter opens and closes. | A slower pair of curtains and a low case. |
| [Focus ring](../../templates/ivory/sfx/iv1-lens.wav) | `iv1-lens` | 148 ms | A lens catches focus. | One fine catch from a moving lens. |
| [Film advance](../../templates/ivory/sfx/iv1-contact-sheet.wav) | `iv1-contact-sheet` | 602 ms | A strip of film visibly advances. | Several mechanical frames winding down as one gesture. |

## Pops

`python -B tools/sound_bank.py find pop`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Soft rubber](../../templates/ivory/sfx/iv1-rubber.wav) | `iv1-rubber` | 120 ms | A springy shape compresses and bounces back. | A rounded, low elastic pop. |
| [Spring tag](../../templates/ivory/sfx/iv1-spring.wav) | `iv1-spring` | 148 ms | A small label springs up. | A tiny inhale before the tag arrives. |
| [Badge](../../templates/ivory/sfx/iv1-badge.wav) | `iv1-badge` | 126 ms | A rigid badge snaps to a surface. | A short pop with the body of a key. |
| [Glint](../../templates/ivory/sfx/iv1-glint.wav) | `iv1-glint` | 134 ms | A glossy dot or star jumps up. | A bright rim with a short glass tail. |
| [Seal](../../templates/ivory/sfx/iv1-stamp.wav) | `iv1-stamp` | 112 ms | A broad seal lands in one motion. | Heavier than a small pop, with a flexible edge. |

## Feedback

`python -B tools/sound_bank.py find ui`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Online](../../templates/ivory/sfx/iv1-on.wav) | `iv1-on` | 237 ms | A control becomes ready after a wait. | A soft rising reflection, heard once. |
| [Confirm](../../templates/ivory/sfx/iv1-confirm.wav) | `iv1-confirm` | 234 ms | A completed action gets a visible check. | A dry contact followed by a small glass ring. |
| [Porcelain](../../templates/ivory/sfx/iv1-porcelain-key.wav) | `iv1-porcelain-key` | 148 ms | The active state changes in a compact control. | A single glassy point with a soft underside. |
| [Select](../../templates/ivory/sfx/iv1-select.wav) | `iv1-select` | 168 ms | One selected option replaces another. | A soft double catch, with no long ring. |

## Money

`python -B tools/sound_bank.py find amount`

| WAV | ID | Length | Visible action | Listen for |
|---|---|---:|---|---|
| [Nickel](../../templates/ivory/sfx/iv1-nickel.wav) | `iv1-nickel` | 376 ms | A small payment lands. | Two real coins close together. |
| [Cash drawer](../../templates/ivory/sfx/iv1-tender.wav) | `iv1-tender` | 556 ms | A cash amount locks into place. | A drawer, loose change and a short bell. |
| [Credit](../../templates/ivory/sfx/iv1-credit.wav) | `iv1-credit` | 394 ms | A headline figure arrives with a bounce. | A compact clear ring. Check the spoken amount. |
