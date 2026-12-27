# Project operations

Run from the editor root in this checkout. In Powershell set `$R` to `work/<id>/raw` and `$P` to the style directory reported by status on each shell call. Check exit codes before continuing. Keep long tasks in tracked processes and collect their results. Use one heavy video render at a time. Keep the GPU lock. Work that needs no render can continue in parallel.

## Check status first

```text
python -B tools/project.py status <id>
python -B tools/project.py status <id> --json
python -B tools/project.py status <id> --verify
```

Use the quick view on resume. The JSON includes the review path, active URL if any, exact picture hash, scope for long form, latest event, cursor and note IDs. The verified view checks local bytes and inputs before a handoff, rerun or delivery. It can take longer on long footage. Picture identity and render findings are separate. A matching hash proves which file exists. It cannot prove it looks right. Never report a pre-V3 file without a matching receipt as verified.

`run.json` records the initial settings and timing intervals. Use `python -B tools/run_state.py start <id> <stage>` at a real stage boundary and `done <id> <stage> --note "<checked result>"` after it, `wait` for a human wait, `fail` for a failure. Stages in use are intake, spine, cut_listen, facts_assets_beats, direction, build, review_render, defects, player, note_round_N, approval, sound and final. Do not invent work for old research or plan_check rows. Keep decisions, sources, outstanding work and a concise current handoff in RUN.md. Technical timings are for improving the software only.

If the status is uncertain, read the issue, inspect the current files and use the recovery path. A copied project may be missing media. Restore the corresponding files within this checkout. Keep old approvals as history and look for a live matching record. Compare the current build with the prior review before starting another job. Use `impact <id>` after a kit rebuild. Use `variants <id>` or `variants <id> --look <look>` before copying kit sources to identify literal colors that will not follow a theme. These commands are read-only.

## Review session

```text
python -B tools/cut_review/server.py $R
python -B tools/beat_review_v2/server.py $P
```

Start only the appropriate local server. Use its full printed loopback URL, including the project, session token and trailing slash. Confirm the URL in status. Keep it private. Add `?skin=wide` for long form. A still-live server can be reused for the same project. A stale tab must be reopened from the verified URL. Never guess a port or stop another project. The cut page has its own `cut_review.json` and `render.log`.

For a picture or sound handoff, read the numeric `cursor` and `picture.file_sha256` from status **before sharing**. Start the following listener in the background with those values and share the verified player link. This catches a fast click between preparing the handoff and starting the wait.

```text
python -B tools/beat_review/clicks.py wait $P --since <cursor> --picture <sha>
python -B tools/beat_review/clicks.py wait $P --since <cursor> --picture <sha> --final
```

Use the second command only while a final is running. Check status when each event arrives, acknowledge it once, and continue from the event's returned cursor. A final can finish before the wait starts. Check the job record first. A timeout means no new answer. Only an active turn can report an event. On reconnect use status and `clicks.py last $P --picture <sha>`, then verify the actual decision and job before waiting or acting again. Never ask him to repeat a click.

- `picture_ok` accepts a silent custom picture. Add sound on that picture and return the sounded version.
- `approved` accepts the current picture. If the final is waiting for sound, follow [short finish](short-finish.md). Otherwise track the running final.
- `sound_ok` or `no_sound` is the listening decision. Verify whether a job already started. No duplicate launch.
- `longform_ok` needs the current scope. Pilot means continue the build. Full means use [long form](long.md).
- `final_error` needs inspection of the job log. `final_done` needs a verified file and local handoff.

After a click, update the desktop next-step box when available. Replace the old question with what actually happened and the next real decision, if any. Keep chat and the visible status consistent.

A saved note is separate from permission to implement it. Keep the visible picture stable while Chase reviews. Approved background cache work may continue. On a long-form review, corrections may be prepared in separate copies while he watches ([his notes](long.md#7-his-notes)): that changes nothing he sees, is never reported to him as done, and goes into the project only after his go-ahead. Use [short notes](short-notes.md) only after his go-ahead. Resume a frozen round from the actual ledger. Do not waive findings, discard a note or approve on his behalf.

## Recovery and delivery

Inspect `beat/last_attempt.json` before relying on `beat/current.json`. Check `beat/approvals/active.json` and the matching immutable decision, then the current `final-<sha16>.json` and log. Preserve output and history on any mismatch, missing receipt or changed inputs. Resolve the source problem before retrying. A file from another checkout or a frozen snapshot is never a target. A click on one picture cannot authorize another.

Check the current media and receipts with `status <id> --verify`. Verify the sound and picture separately. Report any unresolved check and provide local links. No upload, post, message, purchase or production switch follows from editing permission.
