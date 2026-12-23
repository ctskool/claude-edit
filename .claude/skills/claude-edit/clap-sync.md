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
- **It finds quiet claps too since 2026-12-23.** A noise gate can leave his claps at -9 to -16 dBFS. Those count when at least two come 0.3 to 1.5 s apart out of a closed gate. One offset is fitted to all claps of a take, so one clap where the hands part cannot pull it off. If it still prints 0, read the transcript's first words and look at the first 8 s of audio before saying he didn't clap.
- **No clap**, because he forgot or the noise suppression ate it: run `python tools/clap_sync.py lips $R --n 8` and read the strips. The first frame with the lips apart, in ms, is the offset. Use the words that start loud ("But", "Because"): the noise gate can cut a soft word start. A voiced b sounds before the lips part, so `lips` reads late on it. Its default mouth crop assumes a 16:9 face shot; on any other framing pass `--crop W:H:X:Y` at the mouth. Then set it with `rawcut.py sync`.
- Report the offset in RUN.md and to him in one line. Anything past ±45 ms would have been visible.

**State (2026-12-23):**
- **Finding the claps** works on all 8 clapped recordings we have, with 0 false claps in 5.8 hours over 38 takes. The older fixed floor found 2 of the 8.
- **Finding the hands meeting** now agrees with the strips read by eye: within about 20 ms on six recordings, and within 35 ms where the earlier value had been read from lips. Still read one strip per take. A take with duplicated camera frames is declined, not guessed.
- Synthetic clips with planted offsets of +120, −180, 0 and +45 ms read back within 4 ms.
- **Still owed, the OBS test**: record a short clip with three claps, then a few sentences with b/p words. Change the OBS Mic/Aux Sync Offset by +100 ms, record the same clip again, then set it back. Run `measure` on both clips. The two readings should differ by about 100 ms, and each should agree with a `lips` reading on the same clip within about 20 ms.
