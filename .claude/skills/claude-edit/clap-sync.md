# Clap sync

**Why** [Chase, 2026-11-24]: viewers said a video's audio was off. The camera path's delay changes between recording days even with OBS's fixed mic Sync Offset: one day's take had the voice about 180 ms late, the next day's was in sync.

**What he does:** right after pressing record in OBS, he looks at the camera, claps three times about a second apart with his hands at chest height in shot, then starts. This happens once per recording file, not per retake.

On a new session `rawcut.py prepare` runs the following measurement before starting proxies. Inspect the strips either way. For manual setup run it after `rawcut.py session` and before `tools/cut_review/core.py $R --video`.

```bash
python tools/clap_sync.py measure $R --apply
```
- It prints each clap's offset and the median, then writes the median as each take's `pic_delay` (positive means the picture runs behind the voice). It writes nothing when the claps disagree by more than 40 ms.
- Read every strip in `$R/clap/` before trusting the number. Each strip shows the frames where his hands meet, labelled in ms from the sound, so the meeting frame's label is the offset. If the strips disagree with the printout, set the value you read with `rawcut.py sync $R --pic-delay <s>`.
- A re-run of `session` drops `pic_delay`, so run this again after it.
- **"0 clap(s)" is not proof he didn't clap.** Before saying so, read the transcript's first words and look at the first 8 s of audio for spikes. A clap must reach `--floor` dBFS (default -8): on a quieter mic, lower it (`--floor -14`) and run again.
- **No clap**, because he forgot or the noise suppression ate it: run `python tools/clap_sync.py lips $R --n 8` and read the strips. The first frame with the lips apart, in ms, is the offset. Use the words that start loud ("But", "Because"): the noise gate can cut a soft word start. A voiced b sounds before the lips part, so `lips` reads late on it. Its default mouth crop assumes a 16:9 face shot; on any other framing pass `--crop W:H:X:Y` at the mouth. Then set it with `rawcut.py sync`.
- Report the offset in RUN.md and to him in one line. Anything past ±45 ms would have been visible.

**State (2026-11-30):**
- **Finding the claps works on real recordings.** Through an OBS mic with noise suppression, a compressor and a noise gate, a real clap loses its highs and the gate shuts at once: 4-11 ms wide, falling 47-69 dB, peaking at -1 to -4 dBFS. `find_claps` finds all 7 claps in the two real clap recordings (2026-11-25), with 0 false claps in about 4 hours of speech across 7 recordings. Speech has both clap shapes (sibilants, gated word starts) but never came within 12 dB of full scale, which is what the floor relies on.
- **Finding the hands meeting is not reliable yet.** On the first real recording it picked the hands parting on two of four claps. So **read the strips by eye**. Both real recordings had the picture ahead of the voice: 165 ms and 210 ms.
- Synthetic clips with planted offsets of +120, −180, 0 and +45 ms read back within 4 ms.
- **Still owed, the OBS test**: record a short clip with three claps, then a few sentences with b/p words. Change the OBS Mic/Aux Sync Offset by +100 ms, record the same clip again, then set it back. Run `measure` on both clips. The two readings should differ by about 100 ms, and each should agree with a `lips` reading on the same clip within about 20 ms.
