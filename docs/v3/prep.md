# Optional short-form prep

The plain command still prepares every camera derivative. Keep draft preparation and the kit build running during the cut listen. Keep the normal priority, visual framing check, and the existing cut and picture approvals. The V3 switch is available when the current work needs a smaller set. Long form keeps its own media pipeline.

## Select the required files

| `--needed` | Face files prepared | When to use |
|---|---|---|
| `half` | `face_half.mp4` | Standard split kit review and 1080p30 delivery |
| `4k` | Half and `face_half_4k.mp4` | Sky or Blueprint, including 1080p review, or a requested 4K face swap |
| `full` | Half and `face_full.mp4` | Kit with full-face beats |
| `wide` | Half and `face_wide.mp4` | A wide camera layout with a clean camera |
| `4k,full` | Half, 4K half and full | Full-face kit with a 4K request |
| `all` or omitted | Every available face file | Default, including wide when the clean camera exists |

Selections can be combined with commas. Every path prepares metadata, voice and the normal transcript unless transcription is explicitly disabled. The source frame selection, crop, output size, encoder and quality are unchanged.

```powershell
# In the background as soon as the cut page is open
python -B tools/prep_source.py "$R/cut.mp4" "$W" --face-top 0.52 --needed half --wait-draft

# Wait only for what this kit reads
python -B tools/prep_source.py --wait half "$W"

# After cut approval, repeat the same choice against the approved media
python -B tools/prep_source.py "$R/cut.mp4" "$W" --face-top 0.52 --needed half

# If a 4K derivative is needed later, extend before using it
python -B tools/prep_source.py "$R/cut.mp4" "$W" --face-top 0.52 --needed 4k
python -B tools/prep_source.py --wait 4k "$W"
```

Here `$R` is the raw folder, `$W` is the work folder and 0.52 is the raw OBS split setting. Preserve the actual camera and crop arguments of the take on every invocation. The normal face framing inspection still matters, especially when the screen take contains no camera. A weak split match uses the same face-detection fallback as before.

## Integrity and recovery

- `--wait` accepts the same selections. Exit 0 means the requested set matches the current cut. Exit 2 means unavailable or incomplete and exit 3 means the cut or its binding changed. `--wait all` never means just the last partial request.
- The current cut, clean camera, spine words, crop and retime settings form the input identity. `assets/prep.json` stores output and support hashes, the full plan, the requested subset and outstanding project links. A ready check covers the voice, metadata, applicable transcript and frame map as well as the face files.
- A per-project OS lock serializes writers. A changed cut stops publication at a stage boundary. The encoder writes private files, and the tool restores project hardlinks or exact fallback copies. A separately edited copy is left alone. An interrupted stage can be retried with the same command. No old PID is killed.
- A later request reuses the verified crop geometry, words, clean voice, map and faces. A different input invalidates the old generation. Deferred old derivatives move to a local `previous-prep-*` folder so a stale 4K swap cannot be selected by filename. Their internal project links are restored when the new versions are ready. A prior complete legacy prep still takes its old same-cut shortcut with the plain command. An explicit V3 request starts recording per-file proofs and may regenerate an earlier size-only result once.
- A changed cut still requires new words and beat timing. An unchanged draft can be reused after approval. Draft readiness alone grants no editorial or delivery approval.
- On Windows the face files of one run share one decode of the camera file (since 2026-12-23), with the half released first when `--needed` is left out. The files are the same bytes. `FACE_RETIME_SHARED_DECODE=0` makes them one after another. Other systems do that by default, and `1` tries the shared decode, which has never run there.
- After a small cut change every face file is still made again. Keeping the untouched stretches was tried: the encoder changes frames up to 200 away from the edit, so the result would not be the file a full run makes.

## Draft assembly before face prep

For a new V3 session, `rawcut.py session` saves the format it already probes. During `render --draft`, eligible progressive H.264 4:2:0 pieces pass decoded frames directly to the existing NVIDIA encoder. Padding, a different format or an old session without format information keeps the ordinary path. A failed handoff can fall back to normal hardware or software decoding. The Windows fast path prefers NVENC. If hardware encoding fails, the public editor retries in software with libx264. For diagnosis on a different driver, `$env:RAWCUT_DIRECT_FRAMES='0'` disables the direct handoff in this shell. Reset with `Remove-Item Env:RAWCUT_DIRECT_FRAMES`. A verified completed pair can still be reused.

The queue starts longer pieces first, uses one encoder job for repeated requests for the same piece and joins files in timeline order. The worker limits are still four in the foreground and two with `--low` while Chase listens. When a joined stream is short, check its pieces, discard broken journal entries and retry those once through the regular decoder. A second failure leaves no completed pair. An unrelated mux failure keeps the intact pieces. An accepted unchanged draft can be promoted only after verifying the current cut, the human decision and both full output hashes where a camera is present.

For quick revision detection on large recordings the editor reads size, modification time, file identity, filesystem change time where available and five 16 KiB windows across the file. This is a bounded change detector. It cannot prove every byte of a long source is identical. Retain the original recordings. Preserve two-field sessions as they were. An identical refresh keeps the active transcript and review. The prepared voice, reusable pieces and completed media have full SHA-256 checks at the relevant handoffs.
