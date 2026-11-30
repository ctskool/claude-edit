# Speed switches from 2026-11-29

Each was built and measured on a copy of a real project, on Windows 11 with an NVIDIA card. The rule for every one: same picture, same sound, no check dropped. A switch is an environment variable read once per process.

**Which system.** The switches below that are on by default are on by default **only on Windows**, where they were measured. On macOS and Linux each is off unless its variable is set to `1`, and none of them has run there (`status.md`). The `build.mjs` change has no switch and applies everywhere.

**On by default on Windows** [Chase, 2026-11-29: "Yes, turn them on"]. Set the variable to `0` to get the old path back.

| Switch | What it does | Measured |
|---|---|---|
| (none: in the kit's `build.mjs`) | Long-form: a face cut written a hair before a scene start no longer marks the scene before it as moving-window; removes a one-frame early face flash. New projects only | design-god first 1080p render 1802 s -> 1177 s |
| `RENDER_SLICES_JOIN_FIRST` | Long-form: one reel's ffmpeg cuts finish before the browser draws the next | -> 993 s |
| `RENDER_SLICES_HF_ENV` | Long-form: four HyperFrames settings read from its code, not its documented options. Check them after a HyperFrames update | -> 859 s |
| `RENDER_SLICES_MOVE_REEL` | Long-form: slices whose window truly moves are drawn in one call | -> 529 s; 1128-motion 1652 s -> 817 s |
| `CLAUDE_EDIT_DELIVER_DEDUP` | Shorts delivery: the gates share one decode, the output check reuses deliver's gates report when sha256 and arguments match, the loudness measuring pass reads audio only | delivered MP4 byte-identical; decodes of the final 17 -> 5 |
| `RAWCUT_FAST_SESSION`, `RAWCUT_OVERLAP_RENDER` | Cut: one probe per file; camera pieces queue behind the cut pieces | 67 s -> 40 s and 115 s -> 95 s, outputs hash the same |
| `CLAUDE_EDIT_RENDER_OVERLAP` | Kit review render: audit beside the plan, voice bed during capture, output check beside the source check | lock held 175 s -> about 140 s |
| `CLAUDE_EDIT_LOCK_TAIL` | Kit review render: the GPU lock is given back after the source check | note round, lock held 54 s -> about 38 s |
| `CLAUDE_EDIT_PREFINAL` | Kit shorts at 1080p30: the checked final is built once the sound sheet exists, and his word delivers it. On since his second go-ahead the same day ("Yes, turn both on"), before any real run: read the first real final's log | 5.2 s against 239 s on a copy, same bytes |
| `LOOK_PROMOTE` | Sky and blueprint 1080p30: the final is `finish.py` on the kept whole render the approved picture was cut from. On since the same go-ahead, before any real run; blueprint never run | 28 s on a copy; sha256 equal to a normal final |

**Built, off, each needs one watched real run before it becomes default.** Turn one on for that run by setting it to `1` in the environment of the player server AND of the command, then say in the handoff that it was on.

| Switch | What it does | Why it waits |
|---|---|---|
| `CLAUDE_EDIT_LOCK_TAIL=1` (the `bp.py` part) | Sky and blueprint player: the lock is held only while HyperFrames runs | Not run in a real player session |
| `FACE_RETIME_SHARED_DECODE` | Shorts prep: the camera file is decoded once for all crops (381 to 509 s -> 304 to 348 s, same hashes) | New mechanism (named pipes on Windows; the fifo branch for macOS and Linux has never run) |
| `LOOK_DIRECT_PICTURE` | Sky and blueprint review: the picture he reviews is the finished whole render, no per-beat re-encode (about 115 s less) | Never run on a real render, and it changes which file he reviews |

**Leave off:** `CLAUDE_EDIT_RENDER_LPT` (4 to 6 s, pixels cannot be proven), `ASR_LIGHT_PROBE` (3 to 4 s).

**Tried and dropped:** sky recolours drawn top-part only (the extra encode fails the picture bar); splicing the long-form face track after cut approval (not frame-identical); a 4K route for full-frame clips through ffmpeg (the scaler match could not be proven); skipping `face_half_4k` (every sky and blueprint build reads it). Open for him: `face_wide.mp4` has no reader in code and costs about 79 s per short.

Two things to know when judging a render against an older one: NVENC is not repeatable frame for frame (two plain renders differ by 44.65 dB at worst on type and graphics, about 32 dB on detailed full-frame clips), and on a re-timed long-form the old browser route showed full-face camera shots one frame late against the camera file; the footage route they now take is frame-accurate.
