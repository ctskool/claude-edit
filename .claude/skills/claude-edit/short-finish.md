# Finish the short

Use [project operations](application.md) for the listener and live state. Keep the accepted picture stable while designing sound. Chase makes the listening decision in the same player.

## 8. Approval

Only the actual human decision authorizes the next operation. An approval checks the newest exact picture, its composition, beat revision, findings and notes. The immutable `beat/approvals/<file_sha16>.json` records that decision. `active.json` identifies the current one. A picture edit or a new picture note can clear it. Reuse a valid historical record only through the player's actual decision on that same revision. Never simulate an approval or write a waiver.

Follow the event and current `status`. A kit picture with sound ready can go straight to a final. A silent Sky, Blueprint or Prism **Approve picture** authorizes the cue pass, while **Final without sound** is an explicit separate choice. Do not use that second action as a shortcut. If a cache is genuinely suspect, the existing manual deep check compares each beat fresh. A reconcile case belongs to Chase.

## 9. Sound

Use [sound direction](creative/sound-design.md), `templates/ivory/sound.md` and the [exact commands and fields](../../../docs/v3/sound.md). Work with the picture he accepted and the approved local palette. No music. Respect protected evidence audio, CTA and stressed words, including tails. Choose only moments where the sound adds something. Preserve intentional silence.

On a new pass, use [the listening guide](../../../docs/v3/sound-by-ear.md) and [a private listen](../../../docs/v3/sound-study.md#after-picture-approval) at the hardest action. Compare the word, the contact and the tail with the voice alone. Check the whole mix, using [the word check](../../../docs/v3/sound-study.md#check-the-words) to find soft syllables worth replaying. Keep hand edits and prior decisions. Disclose any unheard checks. Use [blind comparisons](../../../docs/v3/sound-study.md#blind-comparisons) when the user wants a sound study. Keep ordinary edits in the usual player.

On a new Short, let the action read on first listen. Start other gestures at the measured level for their job. Use `"trim_db":-1` for a timed typing or counting run in new choices or `SOUNDS`. [Pin the setting](../../../docs/v3/sound-study.md#start-a-new-brief) before composition. Preserve explicit levels and listen for speech conflicts.

The [Shorts SFX index](../../../docs/v3/shorts-sfx.md) lists 74 bundled recordings by action and duration. Use their IDs directly in the kit brief or `SOUNDS` for Sky, Blueprint and Prism. For a discrete count, supply the number of visible changes with `sound_spot.py runs count START END --ticks N`. Check the intermediate steps as well as the ending.

### Editorial kit

1. Read the accepted events and previously approved choices. `python -B tools/sound_design.py inspect $P` identifies the current sheet. Select sounds by ear when available. Use `palette` to inspect an intended slice. Choose a job and the reason for each cue. The software measures the voice and fits the attack. It never invents a cue to meet a count.
2. For a new kit or any newly chosen slices, pipe the selected JSON into `python -B tools/sound_design.py stage $P` first. It stages only the selected vetted files. Resolve any collision without overwriting local edits. Pipe the same brief into `python -B tools/sound_design.py compose $P --write`. Read the sheet and mix checks it performs before saving against the approved picture. Omit `--write` only for a dry run. Use the current digest for revisions so untouched hand edits survive. The same editor can do this directly in both hosts. The Claude adapter `tools/workflows/next/sound-cues.js` is optional. Use the current root when calling it.
3. Verify `python -B tools/sound_mix.py stale $P`. Run `check-sheet` and `check-mix` separately for hand edits or an existing sheet whose checks you have not verified. Resolve stale events and failed checks, report meaningful warnings. A deliberate empty sheet needs `empty_reason`. A missing sheet cannot stand in for silence. House ranges and density warnings live in the sound card.
4. The player streams the same picture with the new mix. A new sheet enables its cue lane and sound preview. S switches playback. Keep the listener armed. State what changed and what remains unheard. The meter cannot confirm that a consonant survived or the cue feels right. On his go-ahead use `review.sound_notes(project)` and `review.close_sound(project, done=[ids], not_done={id: "reason"})`. No picture freeze or render for a kit sound note. An unresolved sound note holds the final.

**Sound is good** starts the final if all checks are current. If Chase explicitly approves the current mix in chat instead, check the current decision and job, then use `python -B tools/beat_review/autofinal.py start $P`. Never repeat his answer. Do not convert a general compliment into a sound approval.

### Sky, Blueprint or Prism

For new V3 specs initialize `SOUND_V3 = True` and `SOUNDS = []` before the silent picture. After his picture approval add `SOUNDS`, then run `python -B "$P/short.py" sound`. It checks the retained picture and source identity, stream-copies video with the new sound and reloads the player. Return the sounded picture for his **Approve**. Repeat for a listening note before approval. If the picture changed use the engine's full `player` route. Older specs retain their existing path. No kit sheet here.

For a requested change after delivery, or to remove the last cue, read `picture.file_sha256` from verified status before editing. Use `python -B "$P/short.py" sound --from <full-current-review-sha256>`. For removal, set `SOUNDS = []`. Keep prior files and give him the new player decision. A voice-only review still needs his choice. See [sound revisions](../../../docs/v3/sound.md).

## 10. Final

**1080p30 is the default final.** When he requests 4K30 on this short set `work/<id>/final.json` to `{"spec":"4k30"}` before his click and ensure the 4K face source is ready. For an explicit 60 fps request or manual recovery use [manual final](final-by-hand.md).

A kit can prepare a checked candidate privately while he listens. The player can promote it only on the exact accepted inputs. Sky, Blueprint and Prism can promote their retained render when the source, picture and sound identities still match. Changed inputs or a missing binding require the normal build. Neither path promotes a 4K30 draft. After a round that drew only what changed the retained render is the joined one: kept frames are the same packets as before, so the final is encoded no more often than after a whole render. `CLAUDE_EDIT_PREFINAL=0`, `LOOK_PROMOTE=0`, `LOOK_PARTIAL=0` and `LOOK_DIRECT_PICTURE=0` disable the respective optimizations for diagnosis.

Track `beat/approvals/final-<sha16>.json`, `work/<id>/final-<sha16>.log` and `clicks.py wait ... --final`. On error inspect why before retrying. Reuse a live job. Keep delivered files. A new approved revision uses an available suffix such as `_r2`. The current receipt points to the actual path. A legacy record can lack a hash. Perform `python -B tools/project.py status <id> --verify` and `python -B tools/sound_mix.py check-media <actual-final>`. Check dimensions, duration, picture, joins, CTA and local phone copy. Link the files. Wait for final acceptance. No posting or sending is implicit.

### Aftercare without delaying delivery

Record project-level feedback and unresolved items. When useful on a confirmed kit edit, `python -B tools/library.py harvest $P` preserves examples. `python -B tools/taste_from_notes.py digest work/<id>` can collect explicit feedback for Chase. Keep possible rules in CANDIDATES.md until he explicitly accepts them. Never auto-promote or score by popularity. Use `tools/run_state.py metrics <id>` for timing diagnostics only. This work has no separate agent and creates no approval stage for a video.
