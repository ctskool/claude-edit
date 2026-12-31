# Prism

Prism is a vertical Short with rotating screens, dimensional cards and captions timed to speech. Use the recorded presenter beneath the animation. The camera continues running during full-screen demonstrations.

Ask for “Prism with my camera below the animation. Go full screen for the demo.” For five finishes of one approved edit, see [Make Prism versions](#make-prism-versions). For alternate openings on the same recording, see [Compare opening actions](#compare-opening-actions). Charcoal remains the default.

The kit includes the starter and three example stories. Try [a prompt transfer](examples/prompt-story.json) for a two-shot example. Bring your own recording, screenshots and clips. The example filenames are placeholders.

## Start a new edit

Run these in the V3 checkout, once per new project. Replace the example ID. Keep the source take, editor root, word timings, decisions, dated facts and actual captures in the project. Follow V3 intake and prep as usual with a separate, synced camera and `--needed half`. If the project already exists, resume it.

```powershell
$env:CLAUDE_EDIT_ROOT = (Get-Location).Path
$id = 'example-prism'
$kit = 'templates/ivory/build_kit/looks/prism'
python -B tools/project.py init $id --codex --look prism --bottom split
# Finish the cut, speech alignment and half-camera prep before continuing.
python -B "$kit/new.py" $id --words
python -B "$kit/new.py" $id --dry-run
python -B "$kit/new.py" $id
$P = "work/$id/v2/prism"
python -B "$P/short.py" inspect 0 --name opening
```

The timed starter contains a rough series of spoken excerpts. It is an editable timing pass. Replace those excerpts with verified actions before picture review. Run `--dry-run` again with an existing ID to compare a proposed story against the current cut. This prints a fresh timing plan from the aligned words and the optional story. It leaves every local edit alone. Creating a project still requires a new destination. Every project gets its own `runtime/` copy of the visual code.

- **edit.json** holds the frame and caption plan. Each scene begins on a 30 fps frame. Its end is the next scene’s start or the end of the cut.
- **scenes.js** draws the action. Override `showPlate` or write `scene(t)` directly. Use multiple files via `SOURCES` when the demonstrations are complex.
- **short.py** binds the prepared cut and the checked sound list. It can also define a bespoke project without the starter plan. The Content OS example uses the story importer.
- **media/** holds local input images and demo clips. Keep the original capture, its provenance and sensitive desktop material outside the delivered composition. Put only the selected, reviewed material in this directory.
- **assets/**, **index.html**, **sound.txt** and the rendering caches are generated. Make changes in the source files.


## Build on the spoken words

For a new edit, map specific spoken moments to captures before building. Save a story JSON and put a `media` directory beside it with the selected captures. This is an alternative to starting with the timing-only draft. The [worked example](examples/yogurt-story.json) uses a December 28 transcript and local filenames. It contains no recording or Instagram media.

```powershell
$story = "work/$id/keep/story.json"
python -B "$kit/new.py" $id --story $story --dry-run
python -B "$kit/new.py" $id --story $story
```

The opening starts at frame zero. Set `on` on every later scene to either an exact, unique phrase or the first word’s zero-based position from `--words`. The importer ignores punctuation and case when matching a phrase. A change of scene starts a new caption. Set `"full": true` on a scene that earns the full height. Adjacent full shots share one range. Every other scene returns to the split. Set `select` to one word from that scene or its absolute index for a blue handle treatment. Text is always taken from the supplied recording. An ambiguous cue reports the matching indices. Only the listed local assets are copied.

```json
{
  "images": {"plan": "business.png", "repo": "about.png"},
  "scenes": [
    {"kind": "extract", "media": "plan", "mark": [153, 586, 935, 229], "select": "Granola"},
    {"kind": "demo", "on": "because there is", "media": "repo", "transition": "scatter", "select": "open"},
    {"kind": "compare", "on": "in under two months", "title": "Days on GitHub", "left": "Nov 10", "right": "Dec 28", "cols": 7, "count": 49, "before": 0, "after": 48, "full": true},
    {"kind": "terminal", "on": "record meetings", "title": "Meeting notes", "body": "Launch planning.md", "select": "meetings"}
  ]
}
```

Use the cue file once. Fine-tune the resulting `edit.json` and `scenes.js` in the project. Rebuilding that project never imports the story again. Cue alignment is an editable first pass. Check for any single-word flashes, awkward phrase endings, split dates or units, and lingering captions over transitions.

To change the layout during an action, use `fullFrom` or `fullUntil` on a scene in the story. These cues accept an unambiguous phrase or a zero-based word index in that scene. Use them in place of `full: true`. The first cue is included and the second starts the split again. Omitting either cue uses the corresponding end of the scene. An explicit `phrases` list must start a new phrase at each change. For example, in Content OS the ranking uses `"fullFrom": "at all"` and the next scene uses `"fullUntil": "and then gets"`. The presenter stays on camera while the clock turns, then the figures and winning video take the full screen. The cut returns to the presenter on the distribution cue. Both scenes keep their own animation clocks.

The optional `phrases` array fixes the caption rhythm of one shot. Use the exact consecutive transcript, with case and punctuation intact. The importer checks every word. A full shot or a closing guide with `point` can include one explicit line break within each phrase. Indices in `chosen` and `lead` start at zero. The story's `trim` values are seconds into the pictured media. A clip that runs out holds its last frame. Preview the last second of every clip.

## Compose for this look

The canvas is 1080 × 1920. The split is at y = 1120. The wide camera occupies the last 800 pixels. The stage mask keeps artwork above y = 978. A single line of speech sits on the dark seam, baseline y = 1066. On a full-height shot its baselines are y = 384 and 466. Keep that band dark at every frame of a handoff. Leave the camera running under the artwork so it returns at the correct syllable.

Design graphics around (540, 960). In split view this is projected to (540, 500) at 96.5% scale. Keep important content in the central roughly 980 × 880. Custom `framing(t,full)` returns `{scale,x,y,focus}`. The first three values are screen scale and center. The last is the artboard y coordinate at that center. Use `foreground(t)` sparingly for persistent labels in screen space. Keep it above captions.

1. Start on the actual problem or result. Bring the object that matters close enough to identify on a phone.
2. Give the viewer a single thing to follow through every transition. A price lifts out of the capture, a cursor acts on it, a meter releases tiles or a file crosses the lip of a folder. Favor motion from a real source to an identifiable target. Keep the object’s words intact.
3. Treat motion as evidence. Let a counter follow completed actions. Use stagger, changing depth, shadows that tighten on contact, a short reflection during a turn, then time to read. An object can settle as the next one begins. Avoid sending every panel through the same preset.
4. Stay in split while the presenter explains. Spend full height on a dense comparison, a real capture or an important transformation. Return when that action resolves. Full-height graphics require no full-face beat.
5. Use the guide only when the spoken close offers one. Let its inserts replay the work the viewer just saw. Keep the link instruction and the presenter visible.
6. Keep verified claims distinct from illustrations. Use a real page or a clearly labeled sample. Keep units, dates, counts and qualifications visible. Do not introduce a speedup, result, price or privacy promise the evidence cannot support.

Use a #101010 stage, Figtree Regular and Bold in captions, Figtree Text at 500 or 600 for documents, JetBrains Mono on technical surfaces, clear neutral windows, vivid red tiles, one blue selection with two handles, and a restrained single accent for the product. Fonts and licenses are local. The measured approximation uses [Figtree](https://fontsource.org/fonts/figtree). The original typeface is unconfirmed. In a call to `text`, pass `'Figtree Text'` as the family when you need the document weights. The caption family stays `'Figtree'`.

## Time captions on the recorded words

A new Prism cut starts in `reel`. To keep the word-by-word reveal and the blue selection box but drop the two dots, set `"captionMode": "reel", "handles": false` at the top level of the story. For a second version, keep the approved source intact and use these settings in a separate copy. For steady full phrases with bold emphasis and no selection, run `python -B "$kit/new.py" $id --captions phone` after prep. An explicit `captionMode` in the story wins. Existing projects retain their settings.

`python -B "$kit/new.py" $id --words` lists zero-based word positions, start frames, seconds and text. The approved wording stays in `words.json`. Change line breaks and emphasis independently.

Set `captionMode` in the story or the local `edit.json`. For a hand-coded project set `CAPTION_MODE` in `short.py`. The modes below use the same word times and layout cuts, including phrase offsets. Rebuild before comparing them.

| Value | When to use it |
|---|---|
| `"reel"` | Default for a new Prism edit. Center the line as each spoken word enters. Soften words already heard. Keep the two selection handles until the phrase changes. |
| `"phrase"` | Display the full thought immediately, with a blue box on a selected keyword. The two handles fade after the first few frames. |
| `"phone"` | Keep the complete phrase, all spacing and bold emphasis. Omit the box and handles. This was the preferred treatment in the muted phone tests. |
| `"reserve"` | Reveal each word at its spoken time, keeping space for the rest of the phrase from the beginning. |

The earlier `"kinetic"` option follows the unadjusted word clock and fades on longer pauses. Use it on edits without phrase offsets. Older projects pin their own `runtime/stage.js`. Back up any custom changes and merge the newer `selection` and `caption` functions before switching those projects to a new mode.

- `stops` gives the last word index of every phrase, including the final word. Omit to use the automatic first pass. Keep names, units and short clauses together.
- `accents` selects at most one word per phrase. The blue box writes on from its center. Set `"handles": false` to retain the box without dots. An empty `accents` list removes the boxes.
- `breaks` gives a second-line start in a full-height shot. At most one per phrase. In split, fit a single line in the 910 px working width.
- In a custom `short.py`, use `PUNCTUATION = {98: "things", 99: "it"}` to fix case and punctuation only. These indices are from the PC study. Substitute positions from the actual recording. The loader rejects word substitutions.
- In a story, add `"captionOffsets": {"101": -3}` for a phrase that begins at zero-based word 101. The importer moves the caption and any scene starting on that word three frames earlier. It also updates any full-screen boundary on that scene. Use small shifts to give short, fast clauses enough reading time. If you change the offset in an already imported `edit.json`, that file has explicit scene frames and full ranges. Adjust those separately.
- For all four modes above, `CAPTION_OFFSETS = {101: -3}` moves the cue for a phrase that starts at word 101 three frames earlier. Only use it on phrase starts after the opener. Check the nearby audio and phrase hold after an offset. Keep full-height changes aligned with any new cue times.
- `full` is an ordered list of nonoverlapping 30 fps frame ranges. `[[75,165]]` covers frame 75 through 164. Outside these ranges the audience sees the presenter. Titles and words use the same clock.

### Separate line breaks for the Reel

Put an optional `reel.json` beside `short.py`. This is useful when the full-screen demo can take two shorter lines while the split needs a steady single line above the speaker. Keep the other treatments intact. Each string holds one phrase. Include the whole transcript in order, with the capitalization and punctuation used by the build. Here is a complete example for a short recording.

```json
[
  "It found the *clip.*",
  "I checked the\n*result* myself."
]
```

Enclose one complete timed word in asterisks for the moving blue box. A name transcribed as a single unit stays together. Omit the asterisks when the picture already marks the action. A line break is available on the full canvas and at the final two-line pointer. In the split the words stay on one baseline.

Give each phrase at least 19 frames at 30 fps. Keep a phrase boundary at every change of layout and at each start with a timing offset. The build checks these against the approved times. The original phrase plan drives the other caption modes. If you remove the optional plan, the Reel uses the original groups and accents too. Rebuild after editing it. Inspect the rendered words at normal phone size. A single short clause can be clearer than a forced break on a connector.

## Storyboard recipes

This fragment shows the shape of the data. Replace the local filenames, timings and text with the evidence for this recording. The example assumes a cut longer than 12 seconds. Add `stops`, `accents` and `breaks` from the real transcript.

```json
{
  "captionMode": "phrase",
  "handles": true,
  "full": [[90, 198]],
  "images": {"source": "page.png", "note": "note.png", "result": "saved.png"},
  "clips": {"call": ["demo.mp4", 30, 1280]},
  "scenes": [
    {"frame": 0, "kind": "demo", "media": "source", "zoom": 1.06},
    {"frame": 90, "kind": "laptop", "media": "call", "transition": "cut"},
    {"frame": 198, "kind": "note", "title": "Meeting notes", "body": "Launch planning\nPublish Tuesday.", "focus": 1, "transition": "push"},
    {"frame": 270, "kind": "guide", "title": "Yogurt Setup", "sub": "Meeting notes", "side": "SETUP GUIDE", "call": "Guide in the description", "images": ["source", "note", "result"]}
  ]
}
```

| Kind | What to supply | Behavior |
| --- | --- | --- |
| `demo` | `media`, optional `crop`, `mark`, `zoom`, `trim` | Perspective close-up from a real still or clip |
| `extract` | `media`, required `mark`, optional `crop`, `trim`, `zoom`, `landOn`, `rejoin` | Lift the original pixels while the page recedes. Return the strip to the same place on a running clip with `"rejoin": true` |
| `laptop` | Same as demo, optional `finish` of `graphite` or `alloy` | Hinged screen, keyboard and ground shadow. Keep one finish throughout a story |
| `badge` | A square transparent `icon` from `images`, `title`, optional `sub`, six-digit `accent`, `treatment` and `landOn` | Keep the symbol on the tile with `"treatment": "tile"` or let it lift out and return with `"raised"`. Time the high point and the complete name to the same word. |
| `prompt` | `title`, `excerpt`, optional `body`, `file`, `sub`, `status`, `icon`, `action`, `modifier`, `accent` and `landOn` | Drag highlighted text into a terminal, fold a document into the input or press paste. See [prompt actions](#drag-fold-or-paste-a-prompt). |
| `terminal` | `title`, `body` and either a zero-based `focus` line or an array of `results` | Type a command or advance one response at a time on spoken cues. |
| `note` | Same as terminal | Light paper with a running highlighter |
| `count` | `title`, integer `count`, `cols`, optional `unit`, `one` | A tile for every unit. Use at least two rows and two columns |
| `handoff` | `title` for the sender, `file` for one attachment, `receivers` with one or two names, optional short `context` such as a date, `result`, `hinge` or `pieces` | A selected item travels from the writing window to a precise slot in each receiving window |
| `swarm` | `title`, integer `count` and `cols`, optional `chip`, `unit`, `one` and `result` | A field of individual units builds around one count, then clears. Use `pair` for two foreground units at the start with even columns and an odd number of rows. With `pair` enabled, set `firstChip` to name the first ticket separately. The others say `chip`. |
| `compare` | `title`, `cols`, `count`, `before`, `after`, optional `left`, `right` and `unit` | One field opens into two with a shared count and tile clock |
| `pin` | `title`, `result`, one of `media` or `body`, optional `sub` and `accent` | The source curls into a gold star. Set a six-digit color such as `"accent": "#892fec"` to carry the source color through the moving particles until they meet the star. The result appears underneath. Use a maximum of five lines |
| `reveal` | A local `media` capture, `title` and `body`, optional `sub`, `focus`, `result` and `crop` | The cursor pulls the real capture aside. The finding appears underneath. Allow up to six short lines |
| `save` | `title`, `file`, optional `result`, `finish` and `lock` | A file enters a folder on a laptop. Set `lock` only when the evidence supports that visual |
| `guide` | `title`, `sub`, `side`, `call`, three image keys in `images`, optional hex `accent` and three still or clip keys in `reveals` and three matching `labels` | Folding sleeve with live inserts on the reverse. `rush` swings a flat jacket into position in about 0.4 seconds. Set `symbols` for colored icon backs. With `rush`, use `pockets: true` for a dark recess under each sample, a narrow blue reflection on the jacket and upright printed inserts. With `rush` and three `reveals`, time the turn with `landOn`. Keep all three visible for a workflow. The first reveal goes left, the third in the center, and the second on the right. For a single takeaway, set `focusCenter` to bring the third reveal forward while the others dim. This makes `landOn` time the arrival of that one card. With `focusCenter: true`, add `carryFan: true` to let the two side examples tilt and settle in sequence. Leave it off for a link the viewer needs to read. Allow 33 frames from the end of the transition and 19 more for reading. Without a cue, a focused card lands 77.7% through the shot. Live footage runs at its original speed. A closing `point` adds an arrow to the caption and hides duplicate call text. With `rush` and `point`, add `"description": "Content OS workflow"` for a preview of what viewers should look for below the post. Keep the label to one line of up to 28 characters. Use `descriptionOn` to time it separately. |
| `total` | `title`, two to four `items` of [icon key, whole count], optional `sub`, `promise`, `covers`, `trim` | Spinning keys land under an adding counter. Use `promise` for a short opening line that clears before the total appears. Label combined audiences clearly. To start with real edits, give `covers` two to five local media keys, at least one per count. Set `trim` in seconds for moving covers. |
| `scan` | `title`, `items` of local still keys, `chosen`, `label`, `amount`, `result`. Optional `icon`, `sub`, `cols`, `comparison`, `matches` | Show the source sheet, then lift one real example from the exact cell. Use two to five columns and up to five rows. For a measured outlier, set `comparison` to a baseline label, sample label and ratio in an array, e.g. `["Channel median", "This video", 19.2]`. To count a theme in the grid, add `matches` with `topic` and a list of distinct zero-based `indices`, including the chosen cell. Both bars use the same scale. The blue baseline rises first. The red sample stands out from the page as it tips toward the viewer. Its ratio replaces the `result` line. Distinguish a median from a mean when choosing the label. |
| `bars` | `title`, two to eight `items` of [label, value], optional `chosen`, `values`, `sub`, `limit`, `landOn` | A white chart tips forward. Each bar lifts off the paper before the camera levels. Input order stays fixed. The top bar grows last. |
| `rank` | `title`, two to five `items` of [label, whole value]. Optional `badges`, `limit`, `unit`, `chosen`, `result`, `sub`, `parts`, `checkAfter` | Counters rise on the rows. Each bar travels with its label during the sort. Use badges in original order and the same time window for every entry. With two or three rows and no `result`, add `parts` for a score breakdown. Give two or three [label, value] pairs that add up to the chosen score. With three rows, use `landOn` at 54–68% of a two-second or longer shot to reveal place numbers after the scores fill in. |
| `draft` | `title`, two or three text `items`, `chosen`, `result`, `body` up to three lines, optional `examples` | Swing a chosen row forward to open a short outline. To illustrate it, add one object to `examples` for each line, e.g. `{"media":"clip","trim":3.5,"crop":[0,0,1,0.5]}`. The optional trim uses seconds. Crop values are fractions for left, top, width and height, in that order. With two illustrations, set `fullFrom` to a phrase beginning 39–49% into the scene to keep the chosen line in place as the outline opens underneath it. |
| `timeline` | `title`, `media`, `wave` of 16 to 8192 measured samples from 0 to 1. To show an edit, add `output` and three short `steps`. In a shot lasting 5.2 seconds or more, set `captionY` to the caption center measured from the top of the finished clip (0.06 to 0.94). Use `monitor` to show a separate local image or clip above the presenter. | Show a recording. On an unedited input, you can set `landOn` for the red recording light, after the entrance and within the first 37% of the shot. The highlighted section lifts out of the waveform, then the two ends close. The graphic illustrates the cut. The source voice stays intact. |
| `fan` | `title`, two to five `items` of [media key, label], `result`. Optional `lead`, `trim`. | One clip opens into real synchronized alternatives. Use full height and the moment that best shows the difference. |
| `publish` | `title`, `media`, `icon`, `body`, `trigger`, `result`, `file` and optional `label`, `trim` and `landOn` | Select the exact trigger in a sample caption and show its rule. No outbound action. |
| `spread` | `title`, `media`, three `icons` and three `names`. Optional `label`, `trim`, `network` and `outcome`. | A single short fans into three destination badges. Set `network` to `true` to send a pulse to each badge over a moving graph. After a timed trial result with a matched video and a verified share, this also pulls back from the winning phone into the three routes in the split. Use `outcome` only for a verified event, such as a documented past share. |
| `write` | `title`, `media`, two [name, excerpt] pairs in `items`. Optional `icon`. | Fold one source into two short excerpts and reveal one at a time. Use full height. On shots of at least 3 seconds you can set `landOn` to a phrase 47–73% through the scene. The second post faces forward on that word. When the speaker later names a destination, its card comes forward and catches the light. |
| `speech` | Inclusive positions `first` and `last` | Draft timing only |

### Drag, fold or paste a prompt

Use a `prompt` scene if the recording shows someone moving real text into an app. “Start with the prompt folding into Claude” selects `fold`. “Show me dragging that text” selects `drag`. “Do the keyboard one” selects `paste`. If a speaker simply names a tool, use its own shot. The rest of Prism works independently of this scene.

Open [the example story](examples/prompt-story.json). The first cue names Claude and the second mentions “the notes”. Replace both with spoken phrases in this recording. In the first shot, `title` is the receiving app and `excerpt` is the exact opening line to highlight. Keep that selection to three readable lines, up to 70 characters. The complete approved prompt can go in `body`. Its first characters must match `excerpt`. If you leave out `body`, only the excerpt goes in. The count always comes from the words that go into the app.

- Use the first scene with `"full": true` to give the transfer the whole frame. Set the next scene to `"full": false` to bring the presenter back. A prompt inside an existing split works too. The camera clock continues in both layouts.
- Use `landOn` for the word that reveals the receiver. For example, on “This prompt right here, plus Claude,” highlight the prompt through “here”, make contact on “plus” and let Claude appear as the presenter says the name. The generator times the transfer to the caption cue. Start with a cut, leave at least 21 frames from the start to the cue and nine more through the end of the shot. Without a cue, the reveal is 35 frames from the start. All these times use the 30 fps edit clock.
- `file`, `sub` and `status` are optional. Use real labels visible in the recording. For a verified app mark set `icon` to a transparent still in `images`. The fallback is a small terminal key. Use `"modifier": "Cmd"` to show Command and V on a Mac. The default is Ctrl and V.
- The app name, text, sizes, word count and timing come from this edit. Review all the text on screen. Keep private prompts and paths out of the story and exported pages. For an unusually long command, choose a shorter exact passage or author a longer scene and check it on a phone.

### Compare like quantities

Use `bars` for a fixed order. Keep the presenter in view while comparing a few short numbers. Use the full canvas for a dense plot when its scale helps. Use `rank` for a sort or a selection. On both, use a common time window and unit.

This cue reproduces the launch comparison from 12 Months. The numbers come from that project's dated evidence. Replace them and the source line for your recording.

```json
{
  "kind": "bars",
  "title": "ECI score",
  "sub": "Epoch AI · Dec 11, 2025",
  "items": [["GPT-5.2 Pro",157],["Gemini 3 Pro",153],["Opus 4.5",151]],
  "chosen": 0,
  "limit": 164
}
```

Choose the zero-based row in red with `chosen`. It defaults to the first row. The bars share a zero and scale to the maximum value or the supplied limit. Use a distinctive short name per row and nonnegative numbers of up to six characters and two decimal places. At least one number must be positive. Put units in the title. Set `"values": false` when only relative lengths matter. Give the chart at least 1.8 seconds after the transition. `landOn` times the completed values to a word. Leave 20 frames after the transition before that word and 30 frames after it. The final 19 frames stay level.

### Advance a terminal with the narration

Use a plain terminal for a command that someone types. Use a terminal with `results` for a list of verified output. The heading is red stepped type. The window title goes in `body`. A response appears as a whole line on its cue. On that same frame the previous spinner becomes a bullet. The last spinner settles after 14 frames.

Here is the second shot of an optional Content OS variation. It follows a shot about the combined audience. Give the first result at least the length of the transition. Pick phrases in the actual recording. As elsewhere in a story, an unambiguous phrase or zero-based word position can serve as the cue. After import each result contains `frame` and `text`.

```json
{
  "on": "Every morning",
  "kind": "terminal",
  "title": "Outliers",
  "body": "Morning scan",
  "transition": "scatter",
  "billow": true,
  "results": [
    {"on": "scans", "text": "Scanning social media"},
    {"on": "outliers", "text": "16 Anime Fights"},
    {"on": "videos", "text": "37K views"},
    {"on": "above", "text": "19.2× channel median"}
  ]
}
```

Use a title of up to 13 characters, a window label of up to 28 and one to four single-line responses of up to 33 characters each. An optional `icon` uses a local still from `images`. For a quick pull through the type into the logo, combine `transition: "scatter"` and `billow: true`. The upper lettering breaks into the stream along its right edge while the lower response stays readable. The bright streaks travel sideways and gather on the badge. Preview the end of the old response before the new one appears. Keep a status like “Checking” visible through its word.

### Time the reveal to a word

Use `landOn` inside a story scene to time a reveal to the narration without starting another caption. It takes an exact phrase or a zero-based word position. The phrase must be unique within the scene. The importer turns it into an absolute 30 fps `landFrame` in `edit.json`, even for the 60 fps animation proof.

- In an `extract`, mark a line or control in the original source pixels. For example, `{"kind":"extract","media":"call","mark":[40,320,760,110],"landOn":"no bot","rejoin":true}` enlarges a line on “no bot,” then seats it back on the moving image. Use the actual coordinates from the prepared clip. Leave at least 1.6 seconds. With a return, use a word 31–66% of the way through the shot. Without a return, 31–82% works. For the clearest motion, keep the camera layout fixed during the lift and check both the pickup and the landing.
- In a `fan`, show one recording through the setup. Have the alternatives separate just before the count and settle across that word. For example, in Content OS the title says “1 recording” and `"landOn": "five"` times the five edits. The result label names the final set. The cue works between 30% and 72% of the shot, with at least 1.5 seconds for pickup and exit.
- In a trial `rank` with `checkAfter`, the blue selection can lead the word. Set `"landOn": "winner"` for the green confirmation. Set it after the ranking has formed, between 73% and 96% of the shot. Earlier and later points need a different reveal animation.
- In a `rank` with exactly two rows, use `"landOn": "track"` to select the chosen row on that word after both numbers are legible. The cue belongs 68–90% into a shot of at least 1.6 seconds. Leave at least nine frames after it at 30 fps.
- Omitting `landOn` keeps the standard timing. Keep the picture clock in the sources running through these reveals. In the proof, check the single cover, the exact number of alternatives on the spoken count and the moment the winner is confirmed.

A guide can include two separate beats. For example, in the Content OS story, `"landOn": "workflow"` settles three live examples on “workflow.” Then `"descriptionOn": "description"` brings in the name of the guide over **Check the description**. The link is readable just before the word, and the underline starts with the word. Keep the name specific. A phrase like “Content OS workflow” fits the smaller line. Set `point` to true to add a down arrow. When the last word is “below” and at least 0.36 seconds remain, the arrow enters on that word. For shorter endings the arrow starts with the link. Use a phrase unique within this scene or the word index. The importer stores the link cue as `descriptionFrame` at 30 fps. It needs at least 17 frames of lead and 19 frames after landing. Keep the guide already visible during the lead.

### Carry one edit across the split

To show five edits becoming Trial Reels **inside the video**, use this sequence from the [Content OS story](examples/content-os-story.json). It draws the queue on screen. For five separate exports, see [Make Prism versions](#make-prism-versions).

1. End the editing `timeline` with at least 14 frames of the split layout. Set its `output` to the lead clip. Omit `landOn` on this editing timeline.
2. Follow with a full-height `fan` of five clips. Put the same lead in the middle, at `"lead": 2`. In the example it is Collage. Give the fan at least three seconds and set its `landOn` to the spoken count, such as “five.”
3. Return to the split with `publish`. Match `media`, `label` and the running clip time to the lead. Set a separate `landOn` on this shot for the destination. Give it at least 3.2 seconds.

The five covers continue playing through the cut, line up above the presenter and turn into named rows as the post caption appears. The camera runs underneath the full-height shot. Save the winner reveal for the results. This scene never contacts a platform or submits a draft.

Set the same `monitor` key on the recording and editing scenes to keep the example on screen at the cut. In the split layout the project preview replaces the recording monitor, so there is one live presenter. Pair `fullUntil` on the recording scene with the first word of the phrase where the lower camera returns. The sample waveform illustrates the edit and the selected piece jumps forward in the preview.

To keep the full recording visible while the command is typed, set `full` on the first timeline, then set `command`, `file`, `monitor`, `output`, three `steps` and `fullUntil` on the editing timeline. Use `fullUntil` for the phrase where the monitor takes over the upper half. The filename and command are display text. The renderer never runs them. In Content OS the displayed `/claude-edit` takes the file just before “It cuts out my mistakes.”

For a closer look at the timed words, set `"captionY": 0.79` if the captions in your edited example appear 79% down the image. The camera approaches the actual footage before it leaves the monitor. Omit that setting for a straight transfer.

In the split publishing shot after a full-height fan, try `"landOn": "Trial Reels"` to count the cards on “pushes” and finish on the named destination. Choose a phrase 44.1% to 51.1% into a shot of at least 3.2 seconds. The label, time and lead clip must match across the cut. This option only draws the queue.

The timeline starts its edited clip 2.971 seconds into the scene. Subtract 2.971 from the duration of that scene to get the fan’s `trim`. Add the duration of the fan to get the publishing scene’s `trim`. Use the final cue frames divided by 30. Keep all variants long enough for their time on screen. All versions play through 54.1% of `publish`, then hold the same last video frame as the covers turn into thumbnails. The worked example needs 11.64 seconds of footage from each clip and includes 13 seconds on each alternative and 15 on the lead. The template checks both joins independently and allows a timing difference of less than 0.043 seconds. An unmatched incoming timeline gives the fan its own entrance. A timed `publish` requires a matching lead, label and trim. If the handoff is unrelated, omit the counter cue and give the next scene its own entrance.

For the two posts in a `write` shot, use the names the presenter actually says as the first entry in each pair. For instance, in Content OS, both posts are readable on “written content”. The first comes forward on “X” and the second on “LinkedIn”. The match uses whole words, ignoring case and punctuation. It starts listening after the two posts land. An unspoken name, a repeated label or a name outside the scene adds no extra motion. For custom copy, check the phone preview on both names and the word between them.

For a comparison, supply four or five `badges` in a `rank` scene. Each appears in the order of its original label, then lands in the correct row before the sort. To keep the order fixed during an inspection, give the hour interval in `checkAfter`, from 1 to 99 whole hours. Choose the highest row. The clock shows when to check. Put the actual measurement age in `sub` if different. Use footage with a meaningful frame between 1.116 and 1.756 seconds. To expand the winning thumbnail into a live post, follow immediately with a `spread` using the same media key and label. Keep the layout the same on both sides of that transition. Set `trim` on the spread to 1.756 and use a cut. For a larger result, use `fullFrom` in the ranking and `fullUntil` in the spread. The example returns to split on the phrase about distributing the post. This link only activates for the chosen first-place row. A transfer from a `write` source to two posts splits the same frame in two, then turns each half separately.

With `"network": true` on a `spread`, three bright paths connect the post to its named destinations. The other marks describe movement. Never present their number as a statistic. The network does not depend on a previous ranking. A one-recipient `handoff` can also show a rewind when its `context` follows a later `sub` date from the same month. Use short labels like `Dec 18` and `Dec 10` for a difference of 1–24 days. Set the title to the actual interval or a clear description. Omit `pieces` and `hinge` to enable the calendar treatment. Dates from different months keep a fixed caption.

Transitions are `cut`, `push` or `scatter`, set on the incoming scene. Optional `seconds` sets transition time. A scatter samples visible source and target colors. Use it when one object turns into another. It uses `"folds": true` by default. Letter fragments ride two rolling currents for up to 1.09 seconds. For the dense PC Cleanup version, set `"billow": true` on the incoming scatter. Use `"folds": false` for a simpler, shorter curl. Transition length is capped at 48.1% of the incoming shot. After the effect the new scene takes over at its actual local time. Allow enough time to see its payoff. Specify `crop` and `mark` as [x, y, width, height] in the decoded source. For clips, use the local file, sampling rate and even extraction width. `trim` skips seconds from the start. The last frame holds after the clip ends.

For a pin, give the reader time to see the excerpt before it breaks up. Use the local capture's original proportions. To zoom into an area set `crop`. The animation occupies most of the picture for the middle 41% of the shot. Use at least three seconds for a pin or reveal. A save works well with four seconds.

```json
{"kind":"pin","title":"FrigadeHQ / yogurt","sub":"GitHub","media":"repo","result":"Open source"}
```

```json
{"kind":"reveal","title":"Call details","media":"call","body":"Two people on the call.\nZero meeting bots.","focus":1,"result":"Local recording"}
```

```json
{"kind":"save","title":"Meeting notes","file":"Launch planning.md","result":"Saved on this computer","lock":true,"finish":"graphite","full":true}
```

For a file handoff, keep the file name or a short descriptor visible during travel. Set `hinge` to `true` for the curved transfer in Five Plugins. The 12 sections bend together and the filename remains readable. To send separate fragments, omit `hinge` and set `pieces` to `[4,3]`. The first value is columns and the second is rows. The range is 2 to 64 pieces in total. Leave both options out for a flat slip. For a large number, give each chip one counted unit, then put the spoken equivalent in `result`. Use a measured value that belongs to your recording. The final cards need two or three beats of reading time.

```json
{"kind":"handoff","title":"Opus 1","file":"plan.md","receivers":["Opus 2"],"hinge":true,"full":true}
{"kind":"handoff","title":"Claude","file":"plan.md","receivers":["Codex","Antigravity"],"result":"Two independent reviews","full":true}
```

```json
{"kind":"swarm","title":"Uptime","count":1320,"cols":24,"chip":"1 min","unit":"minutes","one":"minute","result":"22 hours"}
```

These are individual scene entries for a story. Give each scene after the first an `on` cue from that project's words. Use `frame` and the separate `full` ranges when writing `edit.json` directly. The first frame in an edit is always zero.

## Author a custom moment

Use deterministic time functions. A render can seek backward or start in the middle. All coordinates below are in the artboard space.

For one new action, choose a distinct kind such as `"researchNote"` and use a separate script in your project. Add `"motion.js"` after `"scenes.js"` in the `SOURCES` list in `short.py`. Files in that list are local code you have reviewed. The story importer only reads JSON and the listed media. It will never load scripts from the story.

```js
// motion.js
function customShot(row, i, t, u, start, stop) {
  if (row.kind !== 'researchNote') throw Error('Missing action for ' + row.kind)
  const arrive = cubic(norm(t - start, 0, .42))
  const paper = fixed('page-' + i, 900, 650, () => {
    note(900, 650, row.title, row.lines)
  })
  const pose = rig(0, 206 * (1 - arrive), 0, .96, -12 * (1 - arrive), 14 - 16 * arrive, -2)
  solid([[paper, plane3(900, 650, pose), 1, -.4 + 2 * arrive, .7]])
}
function customExposure(t, age, i, row) {
  if (row.kind === 'researchNote' && age < .42) return [9, 118]
  return null
}
```

The arguments include absolute seconds `t` and local progress `u` from zero to one. Built-in kinds keep their standard behavior. Returning `null` for exposure keeps the normal settings. The first frame of a scene uses one sample. An explicit scene exposure takes precedence over the custom function. The Dec 23 game comparison in the archive uses the same pattern to change from a ranking to a working desktop, play two clips back to back, show their common edge during a turn and follow an image into a prompt.

For complete control over a project, replace the starter's `scene(t)` function. Keep the reading band on full-height shots.

```js
function scene(t) {
  const p = eased(t, 0, .42, bump);
  const paper = fixed('local-note', 900, 650, () => {
    note(900, 650, 'Launch notes', [['Launch planning', true], 'Publish Tuesday.']);
  });
  floorShade(540, 1310, 368, 29, p);
  const pose = rig(0, 206 * (1 - p), 0, .96, -12 * (1 - p), 14 - 16 * p, -2);
  solid([[paper, plane3(900, 650, pose), 1, -.4 + 2 * p, .7]]);
}
```

Use `pic(key)` and `film(key,seconds)` for local evidence. `buffer` draws a dynamic surface. `fixed` caches immutable art by key. Use a unique cache key for each distinct surface. A cached callback must describe one fixed instant. Never cache a live clock on its first seek. `machineRig` returns projected corners for precise handoffs. `paperFolder` returns the projected `front` and `back` corners while visible. Clip the shadow of a passing object to those corners. `paperFolder`, `padlock`, `flipCell`, `cellQueue`, `scatterTo` and `bundle` are in the project runtime. The studio uses WebGL2 with a perspective canvas fallback. Use the type and stage helpers from `runtime/stage.js`. Avoid wall-clock motion, random values without a seed, remote assets and free-running embedded video.

### Show an app on its name

Use the supplied symbol on a square transparent plate with some padding. Reserve the app tile, the complete name and the underlying product screen as separate elements. Keep the mark on the moving tile when the name passes quickly. Three of three phone reviewers preferred this in the Yogurt example. For a longer reveal, use `"treatment": "raised"` or omit the setting. The mark comes forward, casts a shadow on the tile and seats again before the next action.

For a ready-made shot use `badge` in the story. Add the transparent file under `images`. The opening below could use `"mark": "yogurt-mark.svg"`. The first cue starts the scene. The second places its high point. Choose both in your own recording.

```json
{"kind": "badge", "on": "It's called", "icon": "mark", "treatment": "tile", "landOn": "Yogurt", "title": "Yogurt", "sub": "Meeting notes"}
```

Leave at least 1.2 seconds after any incoming transition and at least 10 frames before the high point and 18 after at 30 fps. Omit `landOn` to use a point 38% into that time. Choose a square PNG, WebP or SVG with transparency. Leave off `accent` for original colors. If a supplied one-color mark uses black by default, use a contrasting color approved for that mark. A name of up to 24 characters and an optional supporting line of up to 34 fit the shot. Check both on a phone.

Inside a custom shot, a single square PNG registered as `symbol` can supply the outline, side colors, holes and front face. Use a still source. The contour is cached by image identity. Narrow strokes need a smaller bevel. A fully opaque plate makes a square.

```js
const up = smooth(norm(u, .04, .31)) * (1 - smooth(norm(u, .65, .91)))
const turn = Math.sin(Math.PI * u * 2) * 32 * up
const pose = rig(0, 62 - 163 * up, 152 * up, 285 + 83 * up, -8 * up, turn, -4 * up)
const faces = []
raisedBadge(faces, pic('symbol'), pose, {depth: .133, bevel: .015, light: 2.7 * u - .8})
solid(faces)
```

The pose maps a unit square to the scene and needs uniform scale. The back of the extrusion shows the reverse of the symbol. This action works best when the audience can still recognize its face. Yogurt gives a complete example with a moving tile and contact shadow.

### Reveals, counters and closing instructions

Keep the outgoing shape visible until the next view starts. If a moving edge clears part of the stage, paint the next view behind it first. Delay the heading to its spoken name. Check the bottom row against the caption band.

Keep a count tied to the same unit until its last piece arrives. Ease down the background as the viewer starts reading the number. For a file transfer, hold the empty receiving window through the word describing it. Move the cursor to the button, click, then dispatch the file. Change the status on arrival.

At the close, use the work from this edit. On a tight action button, let the prompt name give way to a single large direction on the spoken cue. Make the label change at full contrast in one frame and carry the movement in the button. Check for overlaps, clipped type and blank frames at both 30 and 60 fps.

### Light pages and small controls

When a large white page comes forward, keep its fine controls visible. On the Original finish a broad white panel in the reference sits near RGB 239. The brighter white of a reflection, a caret or a selection can still read above it. Preserve the difference between an empty field and its border.

Inside a separate `fixed` or `buffer` drawing, end the page artwork with `lightPage()`. Draw the cursor and marker after that step. For a pale captured insert with small blue labels, try `lightPage('fine')` inside a `fixed` texture. This gives the small controls stronger contrast and keeps the dark steps. It reads pixels once, so keep it off the per-frame path. Check the result beside the source on a phone. Leave brand colors, photographic evidence and color comparisons untouched.

```js
// Use a unique cache name for each crop and finish.
const page = texture('review-page', pic('review'), 0, 0, 948, 569,
                     948, 569, 12, null, 'fine');
```

The final argument to `texture` is optional. Omit it to preserve a capture. Use `'paper'` for the ordinary treatment. Apply lighting once to the separate sheet, before projection. Keep the stage, captions, camera and other windows outside that buffer.

### Movement, depth and timing

Use `tileWave(cols, rows, count, step, clock, x, y)` when one unit arrives per tile. Its `items` array supplies each cell’s center, width, angle and seat number. Its `parked` count is the number of completed landings. `cellQueue` is an alternate curved flight path. For a before-and-after comparison, share one time sample for all labels and use the unrounded value for bars. Let secondary surfaces react a few frames after the main one. Keep the target moving after it catches the handoff, then settle small type long enough to read.

- `machineHull(x, y, size, degrees, yaw, tilt, roll, dark)` predicts the computer's top, bottom, left and right edges in `bounds` before drawing. Use `dark=true` for the graphite chassis. Keep attached labels against those edges. Project a 3D point with `projected(point)`. The corner arrays are in 3D. `machineRig` also returns the drawn corners in screen coordinates.
- In split screen, a deep object near the top can tilt out of frame if you project through the center of the whole phone. For a `paperFolder` at a fixed screen position use `stageSpace: true` to use its own center. When two objects share a hinge, compute all corners in the same space. A local projection centered at display y = 500 can be made by adding `(960 - 500) * z / eye` to the world y coordinate before calling `project3`.
- A quick guide with `rush: true` can use `liftTitle` from 0 to 96 print pixels. Check for cards covering the title as they flip. Lift the print instead of shrinking the cards.
- `roundedEdge` and `surfaceMesh` make a real shaded rim under a projected face. Reuse the face transform to keep the edge and highlights attached at every angle.
- `splitStrip(cols, rows, count, progress)` sets the departure of every tile in a bar. `comparisonTiles(cx, cy, step, cols, rows, count, progress, entry)` draws it. Use one shared maximum for comparisons. Keep the empty cells visible so the scale stays clear.
- `countVolume(t, start, finish, clearStart, clearEnd, {cols, rows, count, label, rate, tickEvery, majorEvery})` returns the number of seated pieces at the frame center. Let the field expand around fixed evidence. For a 22-hour illustration use 40 columns and 99 rows of 20-second cells. Show whole minutes with `Math.floor(n/3)`. Use `tickEvery: 10, majorEvery: 180` for white ticks and one marker per hour. The exponential growth `rate` defaults to 4.591 and can range from 0.01 to 14. Animate `volumeStamp(label)` out of the original panel, then use `gate: [x, y, seconds]` at its final center, no later than the field's start. Keep the source position close to the center of the field. `pair: true` uses that gate to stage two foreground chips. Use even columns and an odd number of rows so they can take the center seats. These intervals are explanatory units. Use actual records to verify the total.
- `paperTransfer(key, sheet, from, to, progress, {nx, ny, seed, lift, drift, axis, hinge, curl})` returns `faces` and `docked`. With `hinge` each touching edge uses the same two vertices and all sections dock as a unit. `curl` controls the amount of bend in the connected sheet. Start at 0.85 for a stiff document. The two functions map a local point to the sending and receiving surfaces in 3D. Draw the returned faces with `solid`. Use one source texture so that the lettering lines up at both ends.
- `scatterTo` samples two local callbacks. The starter uses `folds: true` for a rolling cloud, with `glyphs`, `curl`, `churn` and `fine` enabled together. Its outer flakes change direction across the stage while the inner layer holds fine detail. For a small inset such as the center card in PC Cleanup, use `billow: true` and `surge: 0.327`. The main terminal uses 176,735 particles. The grain field compresses into the outside of each curl. For a distinct destination badge use `register: [centerX, centerY, width, height]` in design pixels to seat the type first, then return the last fragments to the badge. Set `folds: false, churn: true, fine: true` for a softer wipe. Use `feather` near 0.1 to break up the edge. With `mixFlow: true` and `converge: [x,y]` in design pixels, both neutral and saturated strands travel toward a specific target. With `glyphs: true`, small blocks of the source lettering and color travel briefly with the wave. Keep the finished word or mark sharp as the last fragments settle.
- `streamTo(key, t, start, end, paint, {origin, goal, n, flip, starRadius, launchInk})` carries the bright parts of a drawn panel up and into a small icon. Optional `launchInk` takes four six-digit hex colors, darkest to lightest. They change to the destination color in flight. Supply `[left, top, width, height]` in the original 1080 × 1920 canvas, a `[x, y]` landing point and a distinctive key. `paint()` draws the original panel at the exact moment of release on a transparent canvas. Draw the destination scene underneath and its incoming icon yourself. Try `n: 54000` over 20 frames. Reverse the path with `flip: -1`. Set `starRadius` to the five-point star’s radius in design pixels. The final arriving particles fill each tip. Use `cornerWind: true` and the star together for a folded sheet of particles. The three layers have independent stroke widths and focus. For example, use `origin: [72,856,945,580], goal: [934,769], starRadius: 48, pigmentEdge: .031, n: 85563, cornerWind: true` and set `seeds: [[.939,.321,-.037],[.657,.52,.044],[.204,.317,.169]]`. Match the first four `ink` colors to the edges of the source, `launchInk` to its body and the last four `ink` colors to the goal. Keep the resulting mark on screen after the sweep.
- `bundle` accepts `clearSides: true`, `layered: true` and `quick: true` to bring the cover in early and lift two side pieces together. `compact: true, rush: true` uses the PC Cleanup fold. The spine and lids close before the back wing. `live(index, t, q)` returns a 414 × 624 insert. Indices are left, right, center. Use the real work again in miniature. With a centered prompt, try `carryFan: true` for a final pass of the side cards as the prompt lands. In a custom scene a number from 0 to 1 drives the same move on a separate clock at reduced amplitude. The middle card stays on its own path. Check both edges while the cards swing out. Leave the move out if it competes with a link or a spoken instruction.
- Add `"exposure": [7, 135]` on a starter scene for seven samples over 135 degrees. The default is selective. For custom scenes, use the hook below around fast 3D moves. Pick an odd sample count from 1 through 23, and a shutter angle from 0 through 360 degrees. Use `motion.time` for counters, labels and other discrete values. The renderer samples only the artwork. Speech, captions, live camera and layout stay on the actual frame.

```js
function shutter(t) {
  if (t >= 1.11 && t < 1.61) return [11, 132]
  if (t >= 4.08 && t < 4.90) return [5, 58]
  return [1, 0]
}
```

The first example smooths a fast flip. The second keeps individual tile edges distinct. Start an exposure after a hard cut to keep the previous shot out. If you see a comb of separated letter strokes, use more samples or a shorter exposure for that motion.

## Verify and review

```powershell
$id = 'example-prism'
$P = "work/$id/v2/prism"
$kit = 'templates/ivory/build_kit/looks/prism'
python -B "$kit/test_prism.py"
python -B "$kit/test_editions.py"
python -B "$kit/test_openings.py"
python -B "$kit/test_trial_drafts.py"
python -B "$P/short.py" inspect 0 1.2 3.8 --name framing --width 540
python -B "$P/short.py" proof --name pass1
$check = "work/$id/qa/pass1"
python -B "$kit/check_render.py" "$P/short.py" "$check/pass1.mp4" --motion "$check/motion.json" --output "$check/report.json"
python -B tools/gpu_lock.py run --who "Prism preflight" -- python -B "$P/short.py" preflight 0 1.2 3.8
python -B "$P/short.py" player
```

Use sample times within the cut. The review examples use software rendering. On a stable Windows GPU, `--graphics d3d11` can accelerate `inspect` and `proof`. Keep the same renderer across caption variants. After a driver timeout or reset, switch to software and render to a fresh review name. Run the first build or inspect before wrapping preflight in the shared GPU queue. The initial camera crop takes that lock itself. The other commands in this example handle their own render locks. On a busy machine use `$env:CLAUDE_EDIT_CHECK_BROWSERS='2'` and append `--serial` to the preflight command.

For the reference cadence, use a separate review name. The picture is rendered at 60 fps with a new animation sample every 1/60 s. The 30 fps host camera, recorded word times and full-height frame ranges keep their original clock. A hold in the source stays a hold. Both commands need the frame rate.

```powershell
python -B "$P/short.py" proof --name pass1-reel60 --captions reel --fps 60
$check = "work/$id/qa/pass1-reel60"
python -B "$kit/check_render.py" "$P/short.py" "$check/pass1-reel60.mp4" --fps 60 --motion "$check/motion.json" --output "$check/report.json"
```

For a stable full phrase without the box or dots, use `--captions phone` with `new.py` or `editions.py`. For the same moving box without its two dots, keep `reel` and set `"handles": false` in the story or a separate copy of `edit.json` before building. To keep the selection with full phrases, choose `--captions phrase`. All three modes keep the presenter at the bottom of the split. The ordinary Claude Edit review still follows the 30 fps cut. If a new phrase starts on a change between split and full screen, its first exposure is exactly on that cut in both versions. Individual words elsewhere can begin on an intermediate frame.

A custom shot can define `captionBaseline(t)` for full screen. Return a vertical baseline in the range 106 to 1750 to hold one line there, or `null` for the usual layout. For example, use 1066 to keep the caption in the split position while the two halves of a page move apart. Leave clear space behind both sides of that line for the entire move. Always run `proof` and the frame check. The starter handles standard split and full screen on its own.

The fast proof writes a local visual study with the original voice. Check the real start, end and every full-height entry and exit. Listen for sync. A long generated page and an empty cue stem can appear as warnings in the native check. Read the other findings. The checker samples image content, camera timing, caption bounds and voice alignment. It does not establish editorial quality. Add `--against path/to/previous.mp4` only for a previous version of this voice cut.

The native `player` command prepares the ordinary Claude Edit review. Keep `SOUND_V3 = True` and `SOUNDS = []` for picture review. Follow V3 review and approval for sound and final delivery. The full proof, automated checks and outside opinions do not record approval. The validated design is 1080 × 1920 at 30 fps. Check any other output separately.

## Make Prism versions

When the user asks for “Prism”, build Original. “Prism in Frost” selects one finish. “Give me the five Prism skins for trials” selects the whole set. These are finishes of the same Prism edit. Use the same `--look prism --bottom split` for all five.

| Finish | ID | What changes |
| --- | --- | --- |
| Original | `original` | Charcoal, white type, brushed silver, red markers and blue selection handles |
| Frost | `frost` | Icy glass, cobalt edges, cool cast shadows and navy type |
| Arcade | `arcade` | Violet stage, cyan glow, fine moving grid and colored edge lights |
| Dusk | `dusk` | Concentric copper reflections, embossed edges, amber highlights and cream type |
| Paper | `paper` | Ruled cream stock, ink borders and a hand-drawn vermilion underline for selected words |

Use the same recorded opening, captions, evidence, CTA, cut points, camera crop and approved sound across a look comparison. A finish changes drawing materials, lettering and light. It leaves source photos, videos and app captures intact. Keep authored visuals in the shared drawing helpers where possible. Custom pixels and hardcoded colors can stay unchanged. Check their legibility against each stage.

Run in the V3 root after building the original with `python -B "$P/short.py" build`. Pick an unused set name for each revision. Start with stills from the hook, full-screen action, split return and CTA. Omit `--times` for six samples spread across the duration.

```powershell
$kit = 'templates/ivory/build_kit/looks/prism'
$P = "work/$id/v2/prism"
$set = 'look01'
python -B "$kit/editions.py" list
python -B "$kit/editions.py" stills $P --name $set --width 360
```

Review `work/<id>/qa/prism-editions/<set>/<finish>/`. On a light stage check the labels, fine edges, selections and proof. On a dark stage check that the light and particles leave the caption area clear. Keep the approved caption mode and one frame rate across the set. All five modes work in editions, including `reserve` and the earlier `kinetic` for projects without phrase offsets. The default follows the built caption plan at 1080p30. Specify the matching mode if a player override was approved. Use `--fps 60` for a private motion study or a requested 60 fps output. Start with the agreed 30 fps final for normal V3 versions.

```powershell
# Point this at the approved audio and picture master for this exact cut.
$master = 'path/to/approved-master.mp4'
python -B "$kit/editions.py" make $P --name $set --master $master --workers 3
python -B "$kit/gallery.py" $P --name $set --title 'Prism' --stem 'Prism' --out "out/$id-$set" --check-art
```

- With Original and another finish selected, `--check-art` compares every frame of the encoded masters at 270 × 480. It saves `artwork-movies.json` under the named QA set. Open each `view` link from the gallery folder, then check the entire range while listening. The frame numbers start at zero and the end is inclusive. New comparisons play and step at the master rate, either 30 or 60 fps. Use a new output folder for an older comparison that sampled 60 fps masters at 30. The existing movies can stay in their named QA set. The boxes use the same 1080 × 1920 coordinates as the stills pass. A flag may mark a softened edge or a reflection. Fix any unreadable heading or symbol and render that revision under a new name. If the requested subset omits Original, leave off `--check-art` and review the selected versions directly.
- For an approved edit, keep `--master` on every make command for that set. It copies the complete encoded AAC audio. Before rendering, it checks the selected audio against the project's prepared voice. If the AAC differs, it compares speech timing at up to seven points across the recording. This catches the wrong take or a shifted mix. Confirm the selected mix by filename and listen to the actual track, since another mix of the same speech can align. For a private voice-only proof, leave that option out and use a different set name. Confirm the actual mix, including approved effects. For a checked original from this exact project, add `--reuse` with `--master` and keep its `graphics.json`, `motion.json` and `report.json` together. If the requested clock or render differs, make a fresh control.
- The command renders locally with software Chromium and takes the shared lock itself. Each finished movie gets a camera, caption, voice and duration check. A repeat with unchanged inputs verifies and reuses completed files. For changed work, choose a fresh set and gallery folder. Keep the previous ones intact.
- For one version append `--set frost` to `stills` or `make`. Open its `movie.mp4` directly. For two to five, pass the same comma-separated list without spaces to both `make` and `gallery.py`. For example, `--set original,frost,paper`. The default is all five. To compare captions separately, use a new set in `editions.py` with `--captions phone` or `--captions phrase`.
- To add shortcuts in the viewer, pass `--cues <file.json>` to `gallery.py`. Use increasing times within this cut such as `[[0,"Opening"],[1.5,"First action"]]`. Check the original spoken words before placing those marks.
- Open `out/<id>-<set>/index.html`. All views share one playback clock. Check individual, pair and full-set views on a phone. Choose Solo, Pair or All, then **Use Prism**. **Next video** prepares a request with the visible finishes. **Test openings** names the original project and set, keeps those finishes and requests two different opening actions against a matching control. **Copy prompt** copies text locally. New Together comparisons use the same frame rate as the masters. Use the individual 1080 × 1920 files for review of fine motion. Inspect the reports, including any frames flagged in `dim_text_reviews`. Watch the cuts with audio and verify the real presenter, CTA and every factual claim. Follow the usual Claude Edit approval and delivery steps. The gallery is a local comparison. Identify the exact set and filenames alongside the link. Ask the user which versions to keep. Record the selection against those specific files. The original player decision applies to the original. Neither viewing nor choosing a version authorizes publishing.
- A different opening is a separate revision. Keep the chosen finish, voice and approved body, and change the action up front. Compare the new hook with its matched control. Keep trial plans local. Publishing requires separate approval.

### Compare opening actions

Use this step after the original cut is approved and the user has picked a finish to test. The opening action can change while the words, first frame of the shared body, presenter, caption positions and mix stay locked. If two finishes advance, make a separate comparison for each one. Keep the original action in each comparison. Keep all choices local.

#### Shortcut for a built-in prompt

If the first shot uses the [prompt recipe](#drag-fold-or-paste-a-prompt), keep the control build in place. `editions.py --opening` generates new versions directly from it. The renderer uses the choice only on the first scene and checks all existing finishes in the set. Use a fresh name per action. Keep the comparison and the original in separate folders.

For example, suppose the approved `look01` set uses Drag and the chosen finishes are Dusk and Paper. Start by checking the two new actions on the actual cue. Use the same frame rate, caption mode and mix as the approved set. Here the master is 30 fps and the first shot ends at frame 44.

```powershell
$kit = 'templates/ivory/build_kit/looks/prism'
$P = "work/$id/v2/prism"
$finishes = 'dusk,paper'
foreach ($action in 'fold','paste') {
    python -B "$kit/editions.py" stills $P --name "take-$action" --opening $action --set $finishes --times 0 0.43 0.83 1.16 1.47
    if ($LASTEXITCODE) { throw "Check the $action preview" }
}
```

Read the `reading-*.json` file next to the sampled stills. Any `check_active` and `check_secondary` entries give frame numbers to inspect for contrast on that finish. The stills clock is 60 frames per second. The files list detected problems. Check the actual words by eye too.

Include Original in the stills pass when checking custom artwork across finishes. `check_art` flags strokes visible in Original that nearly disappear on another finish. `art_regions` gives the frame and rectangles as `[left, top, right, bottom]` in 1080 by 1920 coordinates. At 360 pixels wide, divide all four values by three. Inspect those regions on the phone proof. A disappearing reflection may be fine. A lost word or logo needs a fix. Check nearby frames as the artwork moves across different surfaces. This comparison skips the presenter and caption band. It can miss fine lettering, low contrast shared with Original and issues between the sampled times.

For a one-color mark printed directly over the background, use the finish’s foreground color. For lettering on a moving laptop or physical card, keep the ink and its surface together. A small backing behind the letters can protect them as they move from light paper onto a dark screen.

```js
const ground = typeof PRISM_FINISH === 'undefined' ? null : PRISM_FINISH.p
const markInk = ground?.light ? ground.ink : '#f5f4fa'
// Draw the mark with markInk. On a dark device surface, a CSS color
// such as rgb(250,250,250) keeps a white label on that device.
```

Check that the whole prompt is readable, the cursor stays attached through the drop, the fold lands before the pasted line appears and the app responds after contact. After reviewing the frames, run the renders and compare the complete movies.

```powershell
foreach ($action in 'fold','paste') {
    python -B "$kit/editions.py" make $P --name "take-$action" --opening $action --set $finishes --master $master --workers 3
    if ($LASTEXITCODE) { throw "Check the $action movie" }
}
foreach ($finish in $finishes.Split(',')) {
    python -B "$kit/openings.py" $P --control look01 --label Drag --alt take-fold Fold "Fold the document" --alt take-paste Paste "Press the paste shortcut" --finish $finish --join-frame 44 --title "Opening actions" --out "out/$id-$finish-actions01"
    if ($LASTEXITCODE) { throw "Check the $finish comparison" }
}
python -B "$kit/openings.py" --compare "out/$id-dusk-actions01" "out/$id-paper-actions01" --out "out/$id-actions01"
```

Adjust the sample times and join frame to the approved edit. The built-in actions converge eight edit frames after `landFrame`. Use the actual first shared frame after the camera settles. For a 60 fps comparison, double a frame number measured at 30 fps and pass `--fps 60` to each render. If Fold or Paste is already the control, use its name and test the other two.

#### Custom openings

1. Use the approved Prism set as the control. Identify the authored file in the project's `SOURCES` that draws the first action. Record the first frame of the unchanged section at the master frame rate, counting from zero. For example, 44 frames at 30 fps is about 1.47 seconds. Include any shadow, motion blur or camera settling in the opening.
2. Make a separate copy of that entire scene file for each alternative. Here the file is `scenes.js` and the approved action is Fold. Save the alternatives as `work/<id>/keep/drag01.js` and `work/<id>/keep/keys01.js`. Edit each copy in place. Change just the first action, such as dragging the selection or pressing the shortcut. Keep the original source, timing plan, assets, camera, captions, CTA and approved mix intact. Keep each copy with its set.
3. Use `--opening-source` with the original filename and the separate copy. It substitutes the complete file only in the new set's pages. The approved source must match its built page. A mismatch, ambiguous match, unchanged copy or existing set with a different action stops the comparison. Review the stills before rendering. Use the approved frame rate and caption mode for every version.

```powershell
$alt = 'drag01'
$sourceCopy = "work/$id/keep/$alt.js"
python -B "$kit/editions.py" stills $P --name $alt --opening-source scenes.js $sourceCopy --set frost,paper --times 0 0.4 1.2 1.48
if ($LASTEXITCODE) { throw "Check the $alt preview" }
```

After checking the return to the shared body, make the full videos. Repeat both steps for `keys01` with its own file and set name.

```powershell
python -B "$kit/editions.py" make $P --name $alt --opening-source scenes.js $sourceCopy --set frost,paper --master $master --workers 3
```

4. With the control `look01` and both revised sets `drag01` and `keys01` finished, compare the selected finish. Each `--alt` gives the set, a short filename label and a description to display under the video. Replace the example values before use. The comparison accepts one to four alternatives. Use an unused folder for a different set.

```powershell
$finish = 'frost'
python -B "$kit/openings.py" $P --control look01 --label Fold --alt drag01 Drag "Drag the selected text" --alt keys01 Paste "Press Ctrl and V" --finish $finish --join-frame 44 --title "Opening actions" --out "out/$id-$finish-actions01"
```

The tool verifies the movie and its record, matches the AAC payload and checks the caption and camera plan. It reads every movie frame at 360 × 640 and compares the shared part in 40-pixel blocks. It also checks the presenter below the split during the opening and flags openings that look unchanged. These checks allow compression differences. Review the actual words against the action. Play the transition with sound, both at normal speed and one frame at a time. A changed body calls for a return to the control source. Do not move the boundary just to make a check pass. The synchronized player and `opening-check.json` go to the new folder. Use **Use Prism** inside the player to draft a request with just the visible actions.

5. If two or more finishes advance, run the command in step 4 once per finish. Keep the action names, order, controls, alternate sets, join frame, preview size, title, caption clock and audio identical. Combine those checked folders into a new local viewer. For the Frost and Paper example, run step 4 with `$finish = 'frost'` and again with `$finish = 'paper'`, then run this command.

```powershell
python -B "$kit/openings.py" --compare "out/$id-frost-actions01" "out/$id-paper-actions01" --out "out/$id-actions01"
```

The viewer supports two to five selected finishes. Pause near the first action and change the finish. Check the same instant in Solo, Pair and All. The buttons under each preview open the individual video for the current finish. **Use Prism** includes the visible actions and current finish. In Pair, choosing a new item replaces the one on the right. Use **Swap left and right** to move a favorite to the left while testing other options. A local review note can link directly to two openings at a cue, for example `index.html#pair=Drag,Paste&finish=Paper&at=0.83`. The names have to match the checked folders. A standard looks comparison accepts `index.html#pair=Paper,Dusk&at=1.25` or `index.html#solo=Paper`. Set `at` in seconds inside the clip. The player pauses at the requested point. Keep the new folder intact so the local video paths work. Preserve the individual comparison folders as records. Wait for the user to choose the exact edits before scheduling anything.

### Draft Trial Reels locally

For a Trial Reel set, compare the finishes first. Write one proposed caption for the recording. Check every claim, stamp and comment keyword against the actual cut. Save the proposed copy beside the project. If a reply sends a prompt, verify the reply and destination before release.

Use the checked full-length looks gallery from `gallery.py`. This command creates a local folder with one entry per finish.

```powershell
$copy = "work/$id/draft-caption.txt"
python -B "$kit/trial_drafts.py" "out/$id-look01" --caption $copy --out "out/$id-trial01"
python -B "$kit/trial_drafts.py" --verify "out/$id-trial01"
```

Once the user chooses the finishes to take forward, compare their new opening actions. For example, if Paper and Dusk advance, use the corresponding full opening comparison from the preceding section.

```powershell
python -B "$kit/trial_drafts.py" "out/$id-look01" --caption $copy --openings "out/$id-actions01" --advance Paper,Dusk --out "out/$id-trial02"
python -B "$kit/trial_drafts.py" --verify "out/$id-trial02"
```

Both folders include `Draft-caption.txt`, `Checks.json` and a `Trial-draft.json` with the control set. The second folder also includes `Trial-openings-draft.json` with only the new actions. If the first set has already run, use just the follow-ups. Five finishes with Drag followed by Paste and Fold in two finishes gives five controls and four new edits. All nine use the same recording and caption. The draft alternates the opening order across finishes.

The command checks the selected files, timing, audio, resolution, shared frame and control matches. Short excerpts, substituted movies or a stale comparison fail the check. The draft contains local absolute paths. Keep the source galleries and recheck the chosen folder after moving or changing files. Rebuild the local draft in a fresh folder for a new selection.

Show the user the exact files and caption. These commands create local drafts and never contact Instagram. Get explicit approval before publishing through a separate posting workflow. Measure results at equivalent times after release. Keep the original control dates and record reach, watch time, opening retention, shares and relevant comments where available. Test the strongest finishes on another recording before changing the default.

## Required source

The project must contain `words.json`, `metadata.json`, `assets/face_half.mp4`, `assets/voice.m4a` and the synchronized separate camera cut. The camera helper respects the half-crop center and recorded face-retime map. It compares the shared region to every prepared face frame. If an archive already has a synchronized 1080 × 800 camera plate, place it at `assets/prism-wide.mp4` before building. The starter uses it and the original crop metadata to check alignment. If the prepared crop differs from the metadata, put the matching even-pixel region in `assets/prism-wide.json`. For instance, `{"crop":[936,800,72,0]}` is width, height, left, top in pixels of the saved wide plate. Check the shared region for your own recording. Verify against the actual face. Keep every original take unchanged.

This look depends on the V3 checkout, its local HyperFrames installation, GSAP, the shared Blueprint player adapter, Python with NumPy and Playwright Chromium, Node and FFmpeg with ffprobe. The reference video is not a runtime dependency.
