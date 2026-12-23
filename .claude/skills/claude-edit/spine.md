# Shared spine

Use `templates/story.md` for the story rules and independent read. `$R` means `work/<id>/raw`. Confirm the voice on the actual take before spending time on a recording with no usable speech. For long form also check the clean, unmasked camera using [long form](long.md). Preserve the corresponding recording files under `keep`.

## Session and sync

For a **new session** run this once with the kept takes in order. Omit the second path for a single take.

```text
python -B tools/rawcut.py prepare $R "<kept take>" "<optional next kept take>"
```

This runs session setup, clap measurement with `--apply`, camera proxies and the usual transcription and alignment. Read the warnings as they arrive. If setup stops or a session exists, inspect what finished and [resume at the missing step](../../../docs/v3/first-edit.md#resume-a-session). Preserve edits and decisions.

- `session` uses the matching DELETE-ME audio when available. Look for `voice from DELETE-ME-…`. If that line is missing, there is a warning, or you hear crackle, tell Chase before the listen. Preserve the DELETE-ME file until delivery is final. Play the actual audio. Screen and camera exports have had crackle that meters missed.
- With the camera hidden in the main take, expect a strong mic match, usually 0.9+. With no face on the screen and a motion match below 0.5, stop and tell Chase to check OBS Source Record’s Different Audio (Mic/Aux) setting. A camera with no microphone audio cannot be aligned reliably on that take. Match the camera frame rate to the canvas.
- Read every clap strip. If no clap survives, use `clap_sync.py lips` **after transcription** and inspect plosives. Apply a measured delay using `rawcut.py sync`. Use [clap sync](clap-sync.md) for limits. If you change sync, confirm the proxy still represents the camera and delay you measured. Revisit any uncertain lip sync in motion.
- Read the actual indexed transcript after transcription and any move. Keep the `transcript` ID at the top of `words.txt` with the chosen ranges and reasons in `drops.json`. If the ID changes, reread and remap. Replacing an old ID blindly could cut the wrong take. Correct names in `corrections.json` and pass each pair to `make_words.py --fix`.

```text
python -B tools/rawcut.py cut $R --verify
```

Wait for the independent transcript and its findings. Inspect every flagged join against the sound, including RUN-ON, NUMBER and removed gaps with missing words. The reader can work while verification runs. Keep actual speech. Report ambiguous calls and verified spelling corrections.

## Listen and prepare in parallel

Launch `python -B tools/cut_review/server.py $R` in a tracked background process. Send the verified session URL from [project status](application.md) with the cut report. Chase can hear, trim, split, delete and approve. His click applies the cut and starts the real screen and camera render. Leave this server in charge. No second manual render.

If he explicitly approves **in chat** with no player click, confirm the saved cut is the one he reviewed. Use the `cut_revision` captured at handoff from `project.py status <id> --json`. If he made further edits, verify exactly which saved changes he accepted. Use `python -B tools/cut_review/core.py $R --approve-chat --revision <digest> --quote "<his exact words>"` once. After any draft exits, `python -B tools/rawcut.py render $R` renders that approved cut. A stale session needs a fresh URL. Never do this on a timeout, vague reaction or request for more changes.

- Short. Immediately start `python tools/prep_source.py $R/cut.mp4 work/<id> --face-top 0.52 --needed half --wait-draft` in the background. Use [source prep](short-build.md) for other framing and for Sky, Blueprint, full face or 4K. Begin direction on the actual take before the kit. Prepare evidence while waiting. At `--wait half` run `python tools/make_words.py work/<id>/transcript.json work/<id>/words.json --fix "wrong=right"` as needed, then build and inspect draft stills. His screen can fill the source when the camera was hidden. Inspect face framing after any weak match. Keep draft work private.
- Long. Follow [long form](long.md) and start `new_project.py --quick` on the draft. Prepare scenes and storyboard during the listen. Skip the Shorts prep commands.
- Delay optional lengthy research until he answers. Resolve only facts required for the current edit.

Watch `cut_review.json`, `render.log` and `project.py status`. After `rawcut.py move`, read the new index and reselect the takes even if two lines sound identical. The trims and frame notes follow their source pieces. Run the fresh cut and listen. Replacing a recording moves the old transcript and decisions into `raw/_history`. If the original machine cut is missing, run `rawcut.py cut` and verify it before reopening the player. For long form, run `after_cut.py` the moment he approves ([long form](long.md)): it waits for the render, verifies beside it and does the rest of the chain. For Shorts run `rawcut.py verify` as soon as he approves, beside the render, since it reads the sound and not the picture. Then run `rawcut.py times`, even if every audio window was reused. Read the new report against the approved cut. For Shorts repeat the same prep on the approved cut without `--wait-draft`. If the cut changed, regenerate words, retime the plan and scenes, inspect all moved joins, and rebuild. If identical, retain the work. Carry forward the accepted timing and address his notes before showing the pilot or picture.
