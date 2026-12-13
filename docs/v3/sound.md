# Directing and checking sound in V3

Read [sound direction](../../.claude/skills/claude-edit/creative/sound-design.md) with the concept and [the short-form rules](../../templates/ivory/sound.md) when you place cues. Keep a useful sound idea in the concept in `RUN.md`. Choose the actual files after picture approval. Claude Code and Codex can run the same commands locally from this checkout. No second editor, service call or fresh picture render is needed for ordinary sound changes.

## Editorial kit

Run `python -B tools/sound_design.py palette` to list available sounds. Two optional pencil recordings are downloaded locally with `python tools/fetch_sounds.py`. An explicit request for a missing sound will fail.

Set `$P` to the approved `work/<id>/v2/editorial` and use its actual `plan.json` event IDs. A first pass takes UTF-8 JSON on stdin. This example illustrates the fields. Choose the actions for the approved picture.

```json
{"cues":[
  {"event_id":"b02.e2","name":"es-knock-plastic","job":"main","why":"The latch takes the full weight."},
  {"event_id":"b05.e3","name":"typing-es-laptop","job":"detail","why":"The last key completes the query.","until":13.23}
]}
```

```powershell
python -B tools/sound_design.py palette es-knock-plastic typing-es-laptop
Get-Content -Raw -Encoding utf8 $choices | python -B tools/sound_design.py stage "$P"
if ($LASTEXITCODE -ne 0) { throw "Check the selected sounds before continuing." }
Get-Content -Raw -Encoding utf8 $choices | python -B tools/sound_design.py compose "$P" --write
```

`$choices` can be a scratch JSON file outside the composition. Piping directly also works. Set the shell's pipe encoding to UTF-8. After picture approval, use `stage` on a new kit or when selecting a new sound. It copies only the chosen vetted WAVs into `assets/sfx/` and leaves an existing match alone. It refuses linked paths and preserves any differing file for inspection. No sound sheet is written by staging. Reuse the same brief for `compose`. Omit `--write` for a read-only candidate.

`compose --write` verifies the local approval and the live picture before and after placement, runs `check-sheet` and `check-mix`, then saves `sound.json` atomically. Report warnings, keep the player listening step and leave final delivery to the normal approval path.

- Use the exact vetted `name` without the extension, a `job` of `main`, `structure` or `detail`, and a short `why`. The composer will neither select extra moments nor substitute files. Identify Chase's explicit request in `requested_by` for any special sound.
- Set `until` in absolute composition seconds at the last letter for typing or final value for a count. Elsewhere it can shorten a tail. Count runs use consecutive recorded ticks with no time stretch. An impossible fit fails. Other optional controls are `offset_ms` from 0 to 80, `trim_db` at or below zero, and `stressed_word`. Count timing uses `until` alone.
- For a revision first read `python -B tools/sound_design.py inspect "$P"`. Pipe `{"base_sha256":"<current digest>","edits":[{"event_id":"b02.e2","drop":true}]}` or complete replacement choices under `edits`. Omitted cues retain their exact settings. A whole replacement also needs the current digest. Resolve staleness against the picture before touching a prior sheet. Never erase a hand edit to make a check pass.
- When a graphic comes in, use an approved move. A switch inside a proof span stays silent and appears in the listening panel. Spacing omissions appear there too. Audible overlaps, including tails, fail the check. If a quieter move still obscures a stressed word, add `"protect_speech":{"b02.e1":"The swipe masks the start of the product name."}` alongside the other choices. On a revision, drop an existing cue for that event in the same brief. Unrelated edits retain the explanation. A new cue there replaces it.
- A missing sheet still needs attention. Use `{"cues":[],"empty_reason":"<specific reason>"}` for deliberate silence. Keep an existing checked sheet on resume. Resolve sound notes in the player without a picture round.

## Listening in the kit player

Click a cue to pause on the exact event frame for a note. Play starts a quarter second before the sound so that a tick or consonant cannot vanish into the seek. Stepping or scrubbing cancels this lead-in. A quiet switch has a reason and can be auditioned the same way. Flag conflicts with protected evidence for Chase during this listen.

A new sheet loads with cues. Give it a moment to prepare. **Final mix** means the player has the mastered track. Press **S** to switch to the same picture and voice alone at delivery level. Position and play state carry across. A replacement sheet starts with cues again. If the browser or a build failed, use the retry on the Sound control. The current mix must load before the existing sound decision is available. There is no listening timer or separate acceptance for the comparison.

A sheet with `cues: []` and an explicit reason gets the same mastered voice preview. If the voice or picture changes, check the new timing and refresh the sheet against those inputs before listening. The player falls back to picture audio while the sheet is stale. Wait for any local sound note to finish saving. Retry the existing Sound control if the media is unavailable. Each preview is built from private copies of the exact picture, voice and effect files. A temporary change during the mix cannot leak into the next listen.

The selected mix identity reaches the delivery queue. If the cue bytes, narration, timing or mastering code change, listen again. An early render made with the wrong mix cannot be promoted, even when the picture still matches.

The early picture review can still have an unmastered recording. In the V3 kit, both listening choices after sound use the same two-pass treatment as delivery. A normal final can reuse verified encoded audio only when the reviewed picture, sheet and source identities and the newly mixed PCM match. A missing receipt, damaged cache, changed mix or different derivative uses fresh mastering. Approval, output, timing and delivery checks still run. Sky and Blueprint have sound baked into their own picture paths.

## Sky and Blueprint

For a new V3 short, keep `short.py` in its own `work/<id>/v2/<look>`, set `OUT` to that folder and set `SOUND_V3 = True` and `SOUNDS = []` **before** the first `player`. Use the cut's `words.json` and adjacent `beats.json`, with `cta_start` in seconds or null if there is no CTA and any proof spans on their beats.

**Approve picture** authorizes the cue pass. **Final without sound** explicitly finishes the silent review. For cues set `SOUNDS` to tuples such as `(3.26, "es-knock-plastic", "main", "The cartridge locks in.", {"offset_ms": 0})`. The last options object is optional. Run `python -B "$P/short.py" sound` with `$P` set to the look folder. The new review contains the mix and requires its own **Approve**. Use the same sound command for a listening note. Never repeat an approval to make progress.

For a requested revision **after delivery**, first read `picture.file_sha256` from `tools/project.py status <id> --verify --json`. Keep the previous export. Change only `SOUNDS` and run `python -B "$P/short.py" sound --from <full-current-review-sha256>`. Use that same command with `SOUNDS = []` to remove the last cue, even during a listening round. It requires the current picture, a matching source and, for an approved mix, the verified completed V3 delivery. A busy worker, changed source, unsupported old binding or different picture blocks the shortcut. Resolve the reported issue before resuming. When returning to a voice-only picture Chase can choose **Final without sound** or **Approve picture** for another sound pass. Returning to an older mix still needs his decision. Status can list verified older exports separately in `prior_files`.

The command stages a build, checks that only the cue stem changed in the render inputs, then copies the encoded review and retained master video separately. It verifies packets and timing on both, retains beat keys and publishes the review pointer last. It requires the original whole-render binding and current approval. Stop on changed sources or blocked review. A changed picture needs the usual `player` route. Existing specs without the opt-in keep the original player route. No custom look uses kit `sound.json`. Long-form edits keep their separate per-video sound decision and chapter workflow.
