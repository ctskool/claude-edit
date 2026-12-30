# Manual kit final

Use [short finish](short-finish.md) for normal 1080p30 and requested 4K30 delivery, including a new sound mix after delivery. Review the changed mix in the player. A matching V3 receipt lets `autofinal.py` detect the change, preserve the prior receipt and deliver the new version after his sound decision.

Use the commands below for an editorial kit when automatic delivery cannot run or he specifically requests 60 fps. Sky, Blueprint and Prism use their own engines. Verify the current picture, sound decision, findings and job state first. Run one render at a time from the checkout root. Replace angle brackets with actual values, choose an unused `<base>` and quote paths containing spaces. Preserve all prior deliveries.

## 1080p30 and 4K30

**1080p30 is the default.** For requested 4K30, check `work/<id>/assets/face_half_4k.mp4` against the approved frame map. If missing, extend [source prep](../../../docs/v3/prep.md) with `--needed 4k` using the original source and framing arguments. Verify the prepared media and current approval again. A plain `fps=30` conversion can select different frames.

For automatic 4K30 set `work/<id>/final.json` to `{"spec":"4k30"}` before his decision. For an authorized later 4K30 output, check for an existing job before `python -B tools/beat_review/autofinal.py start "$P" --spec 4k30`. For manual 4K30 recovery only, write `<work>/swaps-4k30.json` (`<work>` means `work/<id>`) using his exact approval words in `authorized_by`.
```bash
# {"swaps": [{"path": "assets/face_half.mp4", "file": "<work>/assets/face_half_4k.mp4", "source": "prep_source.py face_half_4k (same frame map)", "why": "4K30 final", "authorized_by": "<his approval, verbatim>"}]}
python tools/beat_review/final.py build $P --spec 4k30 --workers 6 --swaps <work>/swaps-4k30.json
python tools/deliver.py $P <base>_4k30 --mode final --stitched <file that build printed> --source-swap assets/face_half.mp4
python tools/sound_mix.py check-media out/<base>_4k30.mp4
```
Keep embedded effects clips at their preview size. A 2160×3840 replacement for a 1080×1920 `/vfx` clip has produced repeated frames. For manual **1080p30** recovery use the following commands.
```bash
python tools/beat_review/final.py build $P --spec 1080p30 --workers 4
python tools/deliver.py $P <base> --mode final --stitched <file that build printed>
python tools/sound_mix.py check-media out/<base>.mp4
```
Use the live `$P` for `build` and `deliver.py`. The build freezes the approved composition and verifies it rebuilds byte for byte. Delivery requires the stitched file, a current sound sheet and matching approvals. Its manifest binds the checks, picture and sound. `check-media` checks the mastered output.

**Manual recovery after a sound change.** Only after the new listening decision, run `build` again. A 1080p30 sound revision can reuse the intact picture in `work/<id>-final-<rev16>-sound-<hash8>/`. Deliver the newly printed path under an unused `<base>`. Never edit a frozen bundle.

Verify both files, give Chase local links to the final and phone copy and await his acceptance. External sending requires a separate request.

## 4K60

**4K60 only on request.** Tell Chase this path has yet to be proven on a whole short from raw footage. The derivative has its own bundle. `derivative.json` records the changes. Preserve the approved cut, audio and plan.
```bash
# Rebuild face_half at 60 fps with ffmpeg from raw/cam_cut.mp4 (metadata.json camera_crops half) or,
# with no CAMERA file, raw/cut.mp4 (face_top_px, face_region). Real pixels only.
# Only when RUN.md has allow_full_face true: rebuild face_full the same way (camera_crops full), scaled to 2160x3840.
# With bottom popout: python tools/popout.py make $P --final writes both popout clips at 2x and work/<id>/swaps-popout.json.
#   Merge its rows into swaps.json and use them instead of face_half (popout pages don't use face_half).
# List each in swaps.json: {"swaps": [{path, file, source, why, authorized_by}]}. A swap needs his words in authorized_by.
python tools/beat_review/final.py build $P --spec 4k60 --workers 6 --swaps swaps.json
python tools/deliver.py $P <base>_4k60 --mode final --stitched <file that build printed> --source-swap <each swapped path, e.g. assets/face_half.mp4>
python tools/sound_mix.py check-media out/<base>_4k60.mp4
```
`--source-swap` lists the same paths as `swaps.json`. Omit it only when that file lists none. Only his words authorize the swap. A sound change at 4K60 requires a fresh derivative render.
- Screen clips and plates keep their preview size. With `allow_full_face` true, full-face punch-ins are real camera pixels scaled up about 1.9x. Tell him what applies.
- **If the render fails or a check does not pass**, tell him “the 4K60 final cannot be done yet”. Preserve the existing approved file.
