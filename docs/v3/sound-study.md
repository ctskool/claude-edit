# Rehearse one action

Keep rehearsals local. These tools do not choose events, change a sheet or grant approval. The [ordinary player and final checks](sound.md) still apply. The [listening guide](sound-by-ear.md) describes the approved textures.

## While building a new kit

Use the normal build and `python -B tools/sound_spot.py map "$P"`. Read the event, time, selector and expectation together. “Check actual action” flags possible headings and elements already present. A correct title may be a poor sound anchor. A missing flag proves nothing. Match the picture before committing to a cue.

For instance, a 45.193 s title said “Model swap.” The old model only started leaving at 46.263 s. The replacement settled around 46.57 s. A title-aligned pop satisfied the sheet and missed the event. In a **new build**, retain the original anchor and give the movement an action at its own time. This example shows a visible change within an existing beat.

```json
{"event_id":"b13.e2","t":46.566667,"what":"The replacement seats in the model slot."}
```

Bind the actual object in `tools_local/owners.py` with its real owner and selector. In the literal `EVENT_BINDS` dictionary an entry might read `"b13.e2": ("scene.sc-b13", "#b13-second", "change", None, 15)`. Some kits start with an empty dictionary and assign it again below. Put the entry with the other live bindings. If another script generates this table, fix its source. Rebuild and check the frames with the usual conformance checks. Give a word index only when genuinely word-bound. Never edit event tables after acceptance. A missing event in a locked kit is a gap to report. Sky and Blueprint already take action times directly.

This example measured a change on frame 1397. In another kit, bars fell from right to left. The last element in the markup was the first to move. Binding that element gave frames 38 and 1668 at the opening and return. The action start fits the first tick. For the end, inspect the opposite edge of the chart, where the last moving bar settles. A source check on one element cannot certify the whole run.

**When the layout beats the title.** An instant switch from split to a full graphic may precede the spoken word. In a new kit, put the first visible change in the beat's `anchor`. For example, use `{"event_id":"b07.enter","t":29.5,"what":"The gateway fills the screen."}` and bind it with `"b07.enter": ("scene.sc-b07", "#sc-b07", "appear", None, 15)`. Keep the later title with its own ID, word index and binding in `sub_anchors`. Verify the incoming scene. An animated entrance can start later.

Here the cut was at 29.500 s, “But” at 29.572 s. The old mark plus a 65 ms offset put the sound 137 ms after the cut. `map` shows that only 0–8 ms on the old mark could fit both windows. The new scene anchor let the same recording start in the breath. On an accepted picture check the real movement and use only valid offsets on existing events. If none fits, report the gap and follow the existing layout rules. Never invent an exception.

## After picture approval

For a difficult moment, try the dry voice and a small number of plausible choices under that exact line. Set `$P` to the built look folder. Set `$Picture` to the actual 30 fps review identified by verified status. A new destination outside the project keeps comparisons away from the build. Use a fresh name on repeat.

```powershell
$Listen = Join-Path $env:TEMP ("ce-spot-" + [guid]::NewGuid())
$Trial = @'
{"event_id":"b13.e2","job":"main","why":"Seat the replacement, then get out of the way.",
 "options":{"offset_ms":5,"stressed_word":"swap"},
 "choices":["es-knock-plastic","es-knock-snap",{"name":"es-knock-snap","trim_db":-3}]}
'@
$Trial | python -B tools/sound_spot.py listen "$P" "$Listen" --picture "$Picture"
```

Use real IDs and words from this edit. For a Sky or Blueprint look replace `event_id` with `"t": 3.26` at the verified action in seconds. The tool reads the adjacent source timeline without running the spec. Omit `--picture` for WAV-only. Shared `options` follow the ordinary cue contract and a choice can override them. Any invalid choice stops the test without publishing partial results.

**Which moment deserves more weight?** A choice can override `job` and `why`, keeping the source and timing fixed. For a label pair, compare `"choices":[{"name":"es-knock-snap","job":"main"},{"name":"es-knock-snap","job":"detail"}]` on the first. Then check the whole sequence. A quieter setup can make the answer clearer. Use the job that describes the action and `trim_db` to go quieter within that role.

**A longer gesture.** Watch it first. To find frames worth replaying, isolate the moving object with `python -B tools/sound_spot.py trace "$Picture" .9 1.4 --box .10 .115 .89 .398`. Give up to eight seconds and left, top, right and bottom as fractions of the picture. It measures change from the preceding frame. A cut, passing hand or change of light can dominate. Inspect the movement itself.

**A contact under fast speech.** Add `--voice "$P"` to that trace. The clean voice must match the narration around the action. The extra column measures the voice in narrow mono over 20 ms centered on each frame time. More negative values mean less energy. Read the whole line. The transcript can span both a syllable and a breath.

In a Sky edit, Send started to compress near 35.70 s. The box changed fastest at 35.73 s. At 35.77–35.80 s it was fully down. Voice level fell from about −33 dBFS to below −60 before the next consonant. The transcript marked the same syllable throughout. A click at the bottom of that press and one at the start make a useful comparison. Stick to a visible action. Keep the contact on the press even if a pause falls just outside it.

For a sheet that starts feeding at 0.933 s and catches at 1.15 s, compare `"choices":[{"name":"es-page-next","offset_ms":15},{"name":"es-page-next","focus_s":1.15}]` with no shared offset. `focus_s` is a rehearsal shortcut for a single gesture. It tries to center the strongest 10 ms on that absolute time while keeping the attack 0–80 ms after the event. The first take's center was near 1.105 s. A 60 ms offset put the second near 1.15 s. Compare the word as well. A small `miss_ms` is no reason to choose a take. A large miss suggests a different recording or silence. The returned choice contains only the ordinary offset. Never move an event to fit a recording.

**A count or a typed phrase.** Run `python -B tools/sound_spot.py runs count 12.033333 13` or `python -B tools/sound_spot.py runs typing 32.46 34.48` with the actual first and last visible change. In the first example only `es-count-key-12` fits. For that event use `"options":{"until":13},"choices":["es-count-key-12",{"name":"es-count-key-12","trim_db":-3}]`. No count offset. The tick positions in milliseconds include the trim and delay. See `shape.ticks_ms` on each count rehearsal. For typing, try at least the indicated minimum offset. The quiet end estimate assumes that offset and the raw crop. Check the actual last key and fade with `listen`. Never use `focus_s` for either run.

Match the rhythm too. Four individual checkboxes appeared 200 ms apart. All three recordings that fit the interval had 8 to 11 ticks. They rattled through separate steps. Try one confirmation as the fourth box settles or let the speaker count alone. On a continuously growing bar, a run can describe its speed without counting every pixel.

**When the sound starts on time but still feels late.** Give `listen` the end of the visible movement in `motion_end_s`, next to `choices`. It measures the audio without changing the cue. Only `until` trims it. For a 160 ms mark that begins at 1.50 s, try this fragment.

```json
{"motion_end_s":1.66,"choices":[
  {"name":"marker","offset_ms":20},
  {"name":"marker","offset_ms":0,"until":1.66},
  {"name":"highlighter","offset_ms":0,"until":1.66}
]}
```

In a test with the bundled sounds, 68% of the first stroke’s energy arrived after the visible mark. The other strokes put 95% of their energy at least 13 ms before the end. Listen for an abrupt cutoff or a buried consonant. Choose a material that matches the mark. `shape.energy_after_pct` and `shape.energy_95_from_end_ms` describe the rendered effect. A natural ring can outlast a touch. A late burst of friction after an object has stopped can suggest a second, invisible movement.

**When a mechanism returns.** Listen to the first change and its payoff in sequence. In one edit the price bars fell at 1.27 s and 55.60 s. The same recording fit both, with two other sounds in between. It yielded 11 ticks in 867 ms and 12 in 900 ms. Both kept a 270 ms gap before the final tick. A shorter run on a price table in the middle diluted the connection. Remove that middle cue and check whether the second fall now recalls the first. Honor the usual rotation limits.

**When nothing fits.** Seven tokens disappeared evenly over 1.13 s. The last tick in an old rattle fell about a third of a second early. The approved runs all ended too soon. Compare one falling tone when the meter reaches empty with no added sound. If the tone vanishes under the word or turns the loss into a notification, leave it out. Keep the full visible interval. Never shorten the measured action to make a run fit.

- `listen.wav` plays the clean voice, then that same phrase with each isolated choice in order. Gain is shared across all takes. All files are local. The optional `compare.mp4` repeats the same review frames. A voice match is a timing check only. Confirm actual picture identity separately.
- `narrow.wav` repeats the whole sequence in mono through a 250–6500 Hz bandpass. It can expose detail that depends on bass, very high frequencies or stereo width. It cannot stand in for a real phone listen.
- `report.json` gives the source window, reel positions, choices, slice placement and measured shape. The first attack can differ from the strongest 10 ms. Compare that window's `strongest_s` (start) and `center_s` with the movement. `rise_db` compares the loudest rolling window to the first window after attack, up to 250 ms. Positive values point to a later or earlier burst the opening level can miss. `tail_below_minus20_ms` estimates the quiet end relative to the strongest 10 ms. Check audible typing, ring and count endings by ear.
- `relative_db` locates the highest cue-to-voice ratio in short windows where both tracks have energy. Near-word labels are approximate. `narrow_change_db` compares the cue energy after the mono bandpass with the original. These are replay hints. Neither indicates a perceptual threshold, a quality score or a reason to turn up a sound.

Use the file and controls you actually prefer. For a kit the individual `takes[].choice` object can go into the normal brief. For Sky or Blueprint carry the chosen name, job and options into the real `SOUNDS` tuple with the original time. If the voice wins, omit the optional action. Always check the complete sheet or look through the normal path. A single-event listen cannot establish spacing, rotation, integrated level or how the full sequence plays.

## Start a new brief

For a **new Short** use `"trim_db":-1` in timed typing and count options, with `until` at the last visible change. Keep the job that fits the picture. The mixer still measures the actual slice against the local voice and handles stress and peaks. A single key, click or latch is a separate gesture.

`listen` sets that trim when omitted on a timed run. Use the returned `choice` for a kit or `action` for a look, including its settings. To pin it throughout a **fresh** JSON brief, pipe a `cues` object for a kit or an `actions` object for Sky or Blueprint into `draft`. For example, given a new kit brief in `$Choices` on disk, inspect the returned JSON before using it in the [usual sound pass](sound.md#editorial-kit).

```powershell
$First = Get-Content -LiteralPath $Choices -Raw -Encoding utf8 | python -B tools/sound_spot.py draft
if ($LASTEXITCODE -ne 0) { throw 'Check the new choices.' }
$First
```

The command writes only to stdout. It fills missing run trims and preserves explicit values, including zero. It does not check the picture or replace composition checks. For hand-authored `SOUNDS` include the same setting in the fifth item, for example `{"until":34.5,"offset_ms":38,"trim_db":-1}`. To rehearse an older untrimmed run exactly, specify `"trim_db":0`. Leave existing briefs, sheets, revisions and accepted mixes alone. They keep their original behavior.

## Find an export peak

If `check-media` reports a high peak, run `python -B tools/sound_spot.py peak "$Master"` on the actual exported file. On a private pair a peak failure includes the side and a replay time if available. This is the strongest sample after resampling to 192 kHz, in seconds from the start of decoded audio. It is a place to listen. The existing meter and export checks decide whether the file passes.

Replay the whole word around that point. Compare the clean voice and the isolated cues. A peak next to a tick can also come from speech or from mastering. If the cue contributes, test a small local adjustment, encode the complete mix again and rerun all checks. In one 0.3 s count the first export peaked at −0.2 dBTP. Trimming the count another 0.25 dB gave −2.4 dBTP. A different mix of the same passage failed at a lower count level. Check each encode. Keep the other actions at their chosen levels.

## Hear one change at a time

Moving an effect changes which part of the voice the mixer measures. Shortening it can change the average level of the slice. The same trim setting can yield different gains. To compare **timing** use one recording at different offsets with the entire slice unchanged. To compare **length** pin the offset and change just the end.

```powershell
$Test = Join-Path $env:TEMP ("ce-timing-" + [guid]::NewGuid())
$Trial = @'
{"event_id":"b02.e1","job":"structure","why":"Let the next line start clearly.",
 "options":{"trim_db":-2},"choices":[
  {"name":"es-whoosh-fast-reverse","offset_ms":76},
  {"name":"es-whoosh-fast-reverse","offset_ms":0}]}
'@
$Trial | python -B tools/sound_spot.py listen "$P" "$Test" --fixed-gain --picture "$Picture"
```

Use the actual event in your picture. For a page that catches at 1.50 s, set a shared `"offset_ms":0` and try `"choices":["es-page-next",{"name":"es-page-next","until":1.60}]`. The shorter version gained about 2.1 dB in a test. With `--fixed-gain`, both takes play at the lower gain. The normal composer supplies the exact `trim_db` adjustments. See `fixed_gain` in the report. These are ordinary choices that you can reproduce. A shared gain preserves the common sound. A longer ring may still feel louder. Recheck the actual chosen level with the neighboring sounds.

Keep the same role, recording, starting trim and word hint. Mixed changes or identical trials cannot isolate timing or length. If you move a trimmed gesture, the same absolute `until` can change its duration too. For a timing study either leave the whole sound intact or move both ends by the same amount within the actual gesture. Keep count and typing ends on their visible events. For different materials use the usual voice-relative level and compare under the same words.

**When you cannot pick the sound out of the line**, add `--guide` to a normal or fixed-gain listen. Each `guide-01.wav`, `guide-02.wav` and so on plays the exact edited effect alone, then that take with the voice. The solo gets up to 6 dB extra, equal across choices. Return to the full mix to judge weight. `--blind` works with fixed gain. Use a fresh, separate listen for a guide so it cannot give away a blind order.

## When the improvement is hard to hear

For a private test, use one or two choices and add `--blind` to `listen`. It shuffles the voice and all choices, including an identical repeat. The order matches across both WAVs and the optional video. The console gives only positions. Short listening windows are easier with the separate `01.wav`, `02.wav` and so on. They contain the exact same samples. Play each once at a fixed level. Note which positions made the action clearer, or call a tie. Then open `report.json`. Each `blind` entry gives a file, start time and `take` number. Zero is clean voice. One is the first input choice. Each entry in `takes` points at its first occurrence.

If an identical sound got opposite verdicts, treat the comparison as inconclusive. If the action matters, try a more distinctive material or shorten a competing tail. Use visible contact to set fine timing. On a healthy revision keep the existing choice when the difference is doubtful. For a new optional cue, favor silence on a tie. Keep this check inside the rehearsal.

## Check the words

Use `python -B tools/sound_spot.py words "$P"` on the current kit sheet or the built Sky or Blueprint cue stem. For a private kit comparison add `--sheet "$Sheet"` for a checked alternative on this picture. It measures the effects against the original voice before mastering. It prints up to six words to replay, strongest relative effects first. The same measurements are in `shape.words` on each local take.

The check uses identical 20 ms blocks of voiced material inside each timed word, in narrow mono. A reading of −4 dB means the effect measured 4 dB below speech in those blocks. Pause gaps, inaccurate transcript times, short words and frequency content can change what a number suggests. This is a way to find a word, never a pass line. Verify what it sounds like in the full mix. If the audio cannot be heard, say what was measured, what was inferred and what still needs a listen.

It can also give two extra contacts to replay. A short click in a long name can disappear in the whole-word average. The second pass compares the strongest 20 ms of the effect during voiced blocks with the average voiced level of the word. It lists only additions to the first shortlist. A contact in the gap between syllables may be exactly right. Check the whole name in context before changing it.

For a kit takeover, `words` also estimates the attack from the cropped recording. It flags an unclear attack or one outside 0–80 ms from the planned layout. A single `listen` reports `shape.from_layout_ms`. Check the visible entrance before acting on either hint. The usual event and placement checks still apply.

Sometimes words such as “from” and “to” have identical start and end times. When no block center falls inside a word near an effect, the tool lists it separately for replay, without assigning a level. Check the marked time and the surrounding phrase. `shape.untimed` contains these hints for individual choices.

Here are two reasons to replay a line.

- A sweep into a field of stars measured 3.8 dB under the soft “in.” Moving its attack from 76 ms after the cut to the cut itself moved most of the sweep into the breath. The new reading was 14.1 dB below the word with the same trim. The mixer had increased gain by 0.64 dB. With identical gain the new reading was 14.8 dB below. Check the preceding word too.
- A 2.02 s typing action fit several recordings. One had 966 ms of quiet at the end. Another grew 8.4 dB after its opening quarter-second. Shortlist by length, then check the last visible letter, the loudest group of keys and the small words between them.

## Keep improving from real feedback

On a new mix, listen to the beginning, the strongest change, and the return to speech in one continuous pass. If the effect distracts, identify the precise failure and vary one thing on the same picture. Keep the revision only when the action is clearer and the words remain as easy to follow. A tie favors the accepted version on a revision. For a new optional cue a tie favors silence. Use the ordinary player for edits.

When the user **requests a sound study**, choose a representative excerpt and a second, different one to test whether the idea transfers. Match narration level and video, conceal order, include the clean voice, allow a tie and reveal choices after the listen. Keep any answer scoped to those examples. Save what changed, the failure to listen for and any explicit preference in the existing notes. An A/B vote does not approve a project or establish a permanent house rule. A new standing direction needs the user's explicit agreement.

## Keep the demonstration audible

Listen for what the viewer came to hear. Can they hear the system reply under the explanation? Is the final film still in stereo? A fresh render can preserve every word and lose the demonstration.

For a difficult passage, compare the intended mix with the review or export. Use a local PCM WAV or a V3 AAC file with one audio track at 48 kHz, starting at zero. Use the actual frame numbers at 30 fps. These examples use two excerpts from one episode.

```powershell
# The 413 frames beginning at frame 18490. Same timeline in all three files.
python -B tools/sound_handoff.py "$PreparedMix" "$Review" 18490 413 --voice "$CleanNarration"

# The 25-second screening begins at frame 24644. The standalone film starts at zero.
python -B tools/sound_handoff.py "$Film" "$Export" 24644 750 --source-frame 0
```

Use the original clean voice on the **reference** timeline, preferably WAV. The extra column estimates what remains after subtracting that narration at a fitted level each frame. Without it, only the whole mix is compared. In one test a copy with the demonstration completely removed still scored 0.98 similarity on the whole passage.

Read each channel separately. Replay the indicated second in context. A positive delay means later in the output. At 48 kHz, 1,600 samples is one frame. A change of −6 dB versus the voice is roughly half the previous amplitude. Global mastering can change the level of the whole mix. A weak match gives no reliable timing. Verify the source version, clean track and time range first. Compression, moving gain, repeated tones and very quiet or short sounds can fool this check. It cannot tell what the viewer can hear or isolate a specific sound among several. It has no role in approval.

## Blind comparisons

Prepare a [checked pair](sound.md#compare-two-mixes) on private copies with `--effects`. Set `$P` to that composition and `$Pair` to the new pair folder. Avoid old masters with irregular audio timestamps. Choose windows with some clean words on each side. Ask a question someone can answer without knowing sound terminology. Keep the question neutral. Describe the actual A and B treatments in `before` and `after`. Replace these example frames with a complete phrase in your edit.

```powershell
$Page = Join-Path $env:TEMP ("ce-listen-" + [guid]::NewGuid() + ".html")
$Windows = @'
[
 {"first":855,"end":977,"title":"The last bar",
  "question":"Which sound finishes when the number stops moving?",
  "before":"The tick run ends after the number settles.",
  "after":"The last tick lands on the final value."}
]
'@
$Windows | python -B tools/sound_compare.py "$P" "$Pair" "$Page"
```

Frame numbers start at zero, `end` is exclusive. Use more rows for different excerpts. Add `--also "$P2" "$Pair2"` and mark those rows `"source":2` to include another private cut. On Windows use UTF-8 for non-ASCII descriptions. Use a fresh HTML path outside the edits and pairs. This file embeds private media. Keep it local.

**To compare a return**, put the first change and the payoff in one row. For example, use `"first":0,"end":108,"then":[[1645,1764]]` for two appearances of the same cost bars. Use later, separate frame ranges from the same source in chronological order. A ten-frame silent hold separates them. A stays A across the gap. Choose one version for the whole sequence. Include clean speech in every phrase. Levels are checked on each phrase as well as the sequence. Listen in the uninterrupted cut too. A quick comparison can exaggerate repetition.

The page varies which version goes first, keeps a single hidden order per page, and plays the same encoded frames for both mixes, the voice alone and both solos. Solo playback already has the pair's +6 dB. Never judge weight from it. Checks verify the inputs and clocks, compare clean speech, and keep the two excerpts within 0.3 LU and unaccompanied speech within 0.3 dB. Those are comparison controls only. On a mismatch check the masters and expand the excerpt to include a whole phrase. Do not normalize individual takes or adjust the edit to force a test.

**See picks** reveals the treatments for answered clips. **Copy picks** includes what changed, what won and an optional reason. No automatic submission. For a follow-up, use the preferred take as the next baseline. If two things changed, isolate one on the next trial. Test the idea on a different moment before generalizing. Stop when the differences tie, clarity gets worse or the remaining question needs the user to listen.
