# Speed switches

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

**Added 2026-12-23.** Same rule for the system: on by default on Windows, off elsewhere unless set to `1`. `0` is the old path. Long-form numbers come from copies of real videos, one run each unless it says otherwise, often with other jobs on the same machine. No brand-new long video has gone from raw take to final through all of them yet.

| Switch | What it does | Measured |
|---|---|---|
| `RENDER_SLICES_FAST` | Long-form: HyperFrames starts through `render_fast.mjs`, each reel copies only the clips its page names, and the next reel is made ready while this one draws. A reel it cannot finish is drawn the old way | one reel of 1,639 frames 109 s -> 47 s |
| `CLAUDE_EDIT_FINAL_CANDIDATE` | Long-form: the final publishes the 4K join prepared during the review when review, sources, slices and tools are the same. The approval is asked for as always | approval to 4K file 6.3 min -> 8 s; the join itself moves into the review, 5.6 min |
| `CLAUDE_EDIT_FAST_STILLS` | Long-form stills from browsers that stay open | 34 stills of a 42-scene chapter 98 s -> 45 s, 13 s when asked again |
| `CLAUDE_EDIT_LAYOUT_SPLIT` | Long-form layout check in several browsers at once. A page that cannot be split goes the ordinary way | 188 scenes: about 11 min, then a crash -> 65 s |
| `CLAUDE_EDIT_LAYOUT_SEEN` | The layout check skips scenes that have not changed since they were measured | the same page unchanged 1.3 s, one scene edited 5 s |
| `CLAUDE_EDIT_FOOTAGE_PROXY` | `footage.py` reads its sheets from small copies of the clips | five real looks, one after the other: 117 s by hand, 50 s with nothing prepared, about 10 s with the copies made |
| `RAWCUT_FAST_JOIN` | Cut render: sound encoded beside the pieces, both files joined and checked at once | with `RAWCUT_AHEAD`, approval to both cut files of a 192 s cut 94 s -> 62 s |
| `RAWCUT_AHEAD` | Cut page: the pieces of the joins he moves are made while he listens | see above |
| `FACE_REUSE` | Long-form: after a new cut the face track is encoded again only where it changed | 191 s -> 48 s, not run back to back |
| `CLIP_REUSE` | Long-form: preview clips whose footage did not change are kept after a new cut | not timed alone |
| `FACE_RETIME_SHARED_DECODE` | Shorts prep: the camera file is decoded once for all crops, same bytes. The branch for macOS and Linux has never run | 311 s -> 185 s for two Sky face files |
| `CLAUDE_EDIT_PAGE_CHECK` | Sky and blueprint: the HyperFrames check in several browsers at once | with the stills beside it 11.5 min -> 2.7 min, where the old run had fallen back to software drawing. In normal runs from no gain to about half the time |
| `CLAUDE_EDIT_PAGE_CHECK_MEMORY` | An unchanged Sky or blueprint page answers from its last check | 9 s |
| `LOOK_PARTIAL` | Sky and blueprint note round: only the frames that changed are drawn and joined into the kept render. It draws the whole short when it is not certain, and says why | one card changed: 196 of 1,993 frames drawn, the whole `player` step 548 s -> 309 s on a busy machine (its first run against the note round) |
| `LOOK_DIRECT_PICTURE` | Sky and blueprint review: the picture he reviews is the finished whole render, encoded once | 93 s less on an 84 s short |

`CLAUDE_EDIT_STILLS_LEAN` belongs to `CLAUDE_EDIT_FAST_STILLS` and acts only where that is on: a clip frame for a still is read with two decoder threads and saved with fast compression, 1,189 ms -> 394 ms of processor time a frame, same pixels. `0` is the old way.

**Settings, not on or off.** `RENDER_SLICES_WORKERS` (6) is the number of browsers per reel. `CLAUDE_EDIT_LAYOUT_LANES` caps the browsers of one layout check, otherwise chosen by cores and free memory, at most 8. `CLAUDE_EDIT_EDITIONS_JOBS` (2) is how many versions `editions.py` renders at once. `CUT_COPY_JOBS` (3) and `FACE_JOBS` (4) are how many stretches of the camera copy and the face track are made at once, 1 outside Windows. `CLAUDE_EDIT_STILLS_STORE_GB` (8) is how much disk the fast stills may use in the system's temporary folder for clip frames they have already read. Frames older than three days go by themselves.

**The same on every system:**

- `CLAUDE_EDIT_HASH_PROOFS=0` reads every byte of large files each time. The reuse needs the change journal of a Windows NTFS disk. Everywhere else every byte is read anyway.
- `CLAUDE_EDIT_WIDE_KEYS=1` goes back to long-form slice keys that hold whole files, so a small edit to a shared file draws every designed scene again.
- `CLAUDE_EDIT_TIMES=0` stops the commands from writing their start and end to `work/<id>/times.jsonl`, which `tools/timesheet.py` reads. The file stays on your disk.

**Added 2026-12-27, on by default on every system.** These change the order of the work or what is prepared, never what is approved. None has run on a Mac or Linux. `0` turns each off.

| Switch | What it does | With `0` |
|---|---|---|
| `CLAUDE_EDIT_NOTE_DRAFTS` | Long-form: corrections to his saved notes are prepared in separate copies while he watches (`tools/note_drafts.py`). They go in only after his go-ahead. It makes no copy that would leave less than 20 GB of disk free | Notes are worked on after he submits |
| `CLAUDE_EDIT_AHEAD` | Shorts: the rest is built in a provisional copy while he looks at the pilot (`tools/ahead.py`). It makes no copy that would leave less than 20 GB of disk free | Wait for his answer, then build the rest |
| `CLAUDE_EDIT_REVIEW_SET` | Long-form: `review_set.py` makes numbered sets that never change, with motion strips, both sides of every cut, and before and after | The plain stills of `stills.py --all` |
| `CLAUDE_EDIT_JOBS` | `job.py start` comes back at once and the command runs beside your work | The command runs right there |
| `CLAUDE_EDIT_HEAVY_NOTE` | `stills.py` names a scene that is slow to draw. Advice only | No such line |
| `CLAUDE_EDIT_BROWSER_BUDGET` | Stills, page checks and drawing ahead share one number of browsers. Stills come first, drawing ahead goes slower beside them | Nobody looks at the others |
| `CLAUDE_EDIT_WARM_DONE` | Drawing ahead (NVIDIA card only) takes only chapters `tools/chapter_done.py` was run on | It draws every chapter that passed its preflight |

`CLAUDE_EDIT_BROWSERS` sets that number of browsers (half the processors, at least 4). `CLAUDE_EDIT_WARM_SHARE` (2) is how many browsers' worth of drawing goes on while others work, `0` lets it stand still.

**Off by default.** Set to `1` to try one.

| Switch | What it does | Why it is off |
|---|---|---|
| `CLAUDE_EDIT_LOCK_TAIL=1` (the `bp.py` part) | Sky and blueprint player: the lock is held only while HyperFrames runs | Not run in a real player session |
| `CLAUDE_EDIT_WARM_EARLY` | Drawing ahead also takes chapters that passed their preflight and still wait for a review, while no finished one waits | Estimated on one run: about 35 s less at the end for a third more frames drawn |
| `RENDER_SLICES_DRAW_4K` | Long-form: the review is cut from slices drawn once at 4K. Needs `RENDER_SLICES_FAST` | Less work in all, but the first review of an 18-minute video took 23 minutes |

**Leave off:** `CLAUDE_EDIT_RENDER_LPT` (4 to 6 s, pixels cannot be proven), `ASR_LIGHT_PROBE` (3 to 4 s).

**Tried and dropped:** sky recolours drawn top-part only (the extra encode fails the picture bar); splicing the long-form face track after cut approval (not frame-identical; `FACE_REUSE` above is a later, different method); a 4K route for full-frame clips through ffmpeg (the scaler match could not be proven); skipping `face_half_4k` (every sky and blueprint build reads it). Open for him: `face_wide.mp4` has no reader in code and costs about 79 s per short.

Two things to know when judging a render against an older one: NVENC is not repeatable frame for frame (two plain renders differ by 44.65 dB at worst on type and graphics, about 32 dB on detailed full-frame clips), and on a re-timed long-form the old browser route showed full-face camera shots one frame late against the camera file; the footage route they now take is frame-accurate.
