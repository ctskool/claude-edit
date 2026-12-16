# From a recording to the first review

Shorts and long form share the same [cut workflow](../../.claude/skills/claude-edit/spine.md). Work from the editor root. In these examples `$R` is the project's raw folder. Keep the original takes and their companion recordings.

## New recording

Check the voice, camera and recording first. Pass the kept takes in order. For example, in PowerShell with one take, run the following.

```powershell
$R = "work/my-video/raw"
python -B tools/rawcut.py prepare $R "path/to/take.mkv"
```

This runs session setup and clap measurement, then prepares camera previews alongside transcription. On eligible Windows machines it starts loading the installed speech models during setup. Each model uses the original windows and settings. The workers exit with the command.

Listen to the real audio. Check the camera match and inspect every [clap strip](../../.claude/skills/claude-edit/clap-sync.md). Resolve missing claps or uncertain sync using plosives after transcription. Review the indexed transcript, choose takes and record the matching transcript ID and decisions in `drops.json`. Then run the cut and its independent speech check together.

```powershell
python -B tools/rawcut.py cut $R --verify
```

Review all findings against the sound, complete the independent read and use the normal cut player for the listen. After the approved cut renders, verify that cut again and inspect its joins.

```powershell
python -B tools/rawcut.py verify $R
python -B tools/rawcut.py times $R
```

Verification always checks the current edit, reconstructs the edited audio and compares the resulting words. On eligible systems, identical post-fade samples can reuse a previous independent reading from `raw/.verify-speech.json`. The key includes the local model, prompt, settings, software and device. Changed or damaged entries run again. Reuse never supplies a verdict or approval. The file contains local transcript fragments. Keep it with the private project or remove it when no check is running.

## Resume a session

Check `python -B tools/project.py status my-video --json` and the last completed step. Use the individual commands below only where needed. Recreating a session or transcript can retire earlier decisions. Preserve existing work. Resolve a weak camera match before continuing.

| Work needed | Command |
| --- | --- |
| Set up a new recording manually | `python -B tools/rawcut.py session $R "path/to/take.mkv"` |
| Measure claps after setup | `python -B tools/clap_sync.py measure $R --apply` |
| Finish camera proxies | `python -B tools/cut_review/core.py $R --video` |
| Transcribe and align | `python -B tools/rawcut.py transcribe $R` |
| Inspect lip timing when claps are missing | `python -B tools/clap_sync.py lips $R --n 8` |
| Recheck an existing cut | `python -B tools/rawcut.py verify $R` |

If verification stops after writing a cut, check that the saved cut is current and retry verification alone. A move or replacement requires a fresh reading of the indexed transcript and a new listen.

## While the creator listens

Start with the actual words and evidence. Keep draft work private. Reconcile timing, notes and source changes against the accepted cut before showing timed work.

- **Shorts.** Start the [requested framing](prep.md) on draft footage. An eligible 30 fps camera crop can create its timing map and half-face video with a single decode. Inspect the real framing. The [kit review](../../tools/beat_render/README.md#checks-during-capture) can flag a suspect join during capture. Check the complete stitched review, including sound and the surrounding motion.
- **Long form.** Gather original examples and start [independent chapters](long.md#parallel-chapters) as passages settle. Run each chapter's checks and stills review as soon as it is ready. Keep the GPU available for the accepted cut. Sync changed inputs, check connections across chapters, and run the full checks on the assembled scope before each handoff. Preserve the storyboard, pilot and full review.

## After the cut listen

Keep the approved timing and creative direction. Check a finished group as soon as it builds. On the stable build run the full preflight before starting the separate review render.

| Project | First feedback | Complete pass |
| --- | --- | --- |
| [Kit Short](../../tools/beat_render/README.md#before-capture) | `python -B tools/beat_render/preflight.py "$P" --beats b01,b02` | `python -B tools/beat_render/preflight.py "$P" --all --at 0.2,1.3,3.5` |
| Sky or Blueprint | Choose real times for important reveals in the localized spec | `python -B "$P/short.py" preflight 0.2 1.3 3.5` |
| [Long form](long.md#parallel-chapters) | `python -B templates/charcoal/build_kit/preflight.py work/my-video --writer A` | `python -B templates/charcoal/build_kit/preflight.py work/my-video` |

Run from the editor root. Substitute actual beat IDs, project paths and times. Use `--partial` on the lead copy for the built long pilot. Inspect every still and finding, keep the independent reviews and review the actual motion and sound. After changes rebuild and check again. Each command accepts `--serial` to run its jobs one at a time.

In the existing handoff note when the take arrived, the listen was ready, the cut was accepted, each group was ready, rendering began and the first checked picture was playable. Use `preflight.json` for the start time, elapsed seconds and each check's start offset and duration. Separate authoring and fixes, review, checks, rendering, GPU queue time and waits for decisions. Count overlapping work once. A faster check measures only that part of the edit.

## Controls

Shortcuts are automatic when eligible. Set one of these environment variables to `0` for the relevant command to diagnose a problem. Leave it unset for normal operation.

| Variable | Effect of setting it to zero |
| --- | --- |
| `CLAUDE_EDIT_PRELOAD` | Use ordinary speech loading and recognition, including the normal CPU or Mac route. |
| `CLAUDE_EDIT_VERIFY_CACHE` | Recompute every verification window. |
| `CLAUDE_EDIT_FACE_SINGLE_PASS` | Build the timing map and video separately. |
| `CLAUDE_EDIT_EARLY_JOINS` | Inspect the segments after capture. |
| `CLAUDE_EDIT_BATCH_MEASURE` | Send individual browser requests for the same measurement points. |
| `CLAUDE_EDIT_FAST_LAYOUT` | Use the regular HyperFrames command and sequential full layout audit. |

Speech preloading needs a supported local snapshot, one eligible NVIDIA GPU on Windows and enough free memory. A failed preload retries the ordinary loader. Verification reuse also requires a recognized model blob. The fast layout adapter operates inside one pinned HyperFrames 0.9.13 check on a working copy. It checks the dependency files before use and leaves installed packages untouched. Unsupported media go to the original reader. Incomplete checks cannot pass. Set `CLAUDE_EDIT_LAYOUT_TRACE=1` for diagnostic counts.
