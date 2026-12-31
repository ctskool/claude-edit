<p align="center">
  <a href="https://ctskool.github.io/claude-edit/"><img src="media/banner.webp" width="100%" alt="Claude Edit: raw take in, your notes at the exact second, any look out. Five phones play the same five seconds of one short in five looks: charcoal, neo-brutalist, collage, blueprint and sky."></a>
</p>

<p align="center">
  <b>A Claude Code skill that edits your talking-head videos beat by beat.</b><br>
  You watch your own edit, pause on a frame and leave a note. Claude changes only what you noted.<br>
  Shorts in eight featured looks, and 16:9 long-form.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/skill-%2Fclaude--edit-24272d?style=flat-square" alt="Skill: /claude-edit">
  <img src="https://img.shields.io/badge/runs%20in-Claude%20Code-d77757?style=flat-square" alt="Runs in Claude Code">
  <img src="https://img.shields.io/badge/built%20with-HyperFrames-24272d?style=flat-square" alt="Built with HyperFrames">
  <img src="https://img.shields.io/badge/looks-8-ff6a3d?style=flat-square" alt="Eight featured looks">
  <img src="https://img.shields.io/badge/final-1080p30%20%7C%204K-24272d?style=flat-square" alt="1080p30 finals, 4K when you ask">
  <img src="https://img.shields.io/badge/GPU-optional-24272d?style=flat-square" alt="An NVIDIA GPU is optional">
  <img src="https://img.shields.io/badge/tested%20on-Windows%20%7C%20Mac%20(partly)-ff6a3d?style=flat-square" alt="Tested on Windows; Mac partly tested">
</p>

<p align="center">
  <a href="https://ctskool.github.io/claude-edit/"><b>Watch the gallery</b></a>
  &nbsp;·&nbsp;
  <a href="#one-take-any-look">Looks</a>
  &nbsp;·&nbsp;
  <a href="#how-an-edit-goes">How an edit goes</a>
  &nbsp;·&nbsp;
  <a href="#the-review-player">The player</a>
  &nbsp;·&nbsp;
  <a href="#long-form">Long-form</a>
  &nbsp;·&nbsp;
  <a href="#start-here">Start here</a>
  &nbsp;·&nbsp;
  <a href="INSTALL.md">Install</a>
</p>

## Claude Edit V3

Start with [the installer](INSTALL.md) or update an existing installation by rerunning it. Keep your project folder and finish older edits in their original checkout when possible. Use `/claude-edit` in Claude Code. For Codex, open this checkout and use the [local V3 skill](.agents/skills/claude-edit-v3/SKILL.md).

- **Start a new edit.** [Prepare a Short or long-form cut](docs/v3/first-edit.md) with speech setup, camera work and checks running side by side where possible. Claude still selects takes from the transcript, and you hear and approve the cut before the picture review.
- **Build from your own idea.** [Find recorded evidence and author motion](docs/v3/creative-tools.md) around the words in your take. Combine custom layers or keep writing native scenes. Prepare crops and measure type in parallel, then check the actual frames.
- **Check the first build.** [Run timing, layout and media checks together](docs/v3/first-edit.md#after-the-cut-listen). Inspect the stills before starting a review render. Long projects can reuse verified chapter clips and keep an unchanged pilot when later artwork arrives.
- **Resume an edit.** Run `python -B tools/project.py status <id> --json` from the checkout to see the current cut, outstanding notes and next decision.
- **Review exactly what changed.** Ask for [timeline highlights](docs/v3/highlights.md) and use **Play changes** to watch the revised sections in order. Highlights belong to one exact movie.
- **Revise a Short.** In a new kit project, [graphics and camera punch-ins](tools/beat_render/README.md#punch-in-revisions) can be tracked separately. A small graphic change can reuse later beats while the stitched video still gets checked.
- **Build longer videos.** Start with the storyboard and a short pilot, then review the full episode. The [long-form guide](docs/v3/long.md) covers chapter handoffs, partial renders and the approved master.
- **Check sound separately.** [Stage and mix cues locally](docs/v3/sound.md) against the approved picture. A sound revision keeps the existing picture. [Rehearse a movement](docs/v3/sound-study.md) under the actual words, check a recorded demonstration or compare two versions in a private listening page.
- **Browse [Shorts SFX · Volume 01](docs/v3/shorts-sfx.md).** This collection adds 74 stereo effects to the shared Shorts palette. Match a numbered sequence to its visible steps, time a burst of typing or choose the feel of a button press.
- **Compare alternatives.** [Build an offline A/B player](tools/compare/README.md) from matched clips, then switch shots on the same frame.
- **Reconnect safely.** [Find a running review](docs/v3/review-servers.md) when you have more than one project open.

## Prism, Parallax and Edit Replay

- **[Prism](templates/ivory/build_kit/looks/prism/LOOK.md)** puts animated product demos above a live presenter. Try “Edit this in Prism. Keep me below the demo, then go full screen for the result.” Use a separate camera recording. Compare Original, Frost, Arcade, Dusk and Paper on the same cut with the [five-finish workflow](templates/ivory/build_kit/looks/prism/LOOK.md#make-prism-versions). Then [compare Drag, Fold and Paste openings](templates/ivory/build_kit/looks/prism/LOOK.md#compare-opening-actions) or [prepare local Trial Reel drafts](templates/ivory/build_kit/looks/prism/LOOK.md#draft-trial-reels-locally).
- **[Parallax](templates/ivory/build_kit/looks/parallax/README.md)** adds 3D shots timed to your voice. Try “Use Parallax. Set a watch to 60 seconds when I say one minute.” The optional 3D renderer needs Blender 5, FFmpeg and ffprobe. The kit includes example cue sheets.
- **[Edit Replay](tools/beat_review_v2/README.md#edit-replay)** (LARP mode) recreates your timeline in about six seconds after a verified delivery, then plays the approved video. The timing and clips come from your project. The cursors and code are simulated. In the review player press **Shift+R**, **F** for fullscreen and **Space** to play. **Esc** returns to review. Use `?noshow` to skip automatic playback.

## At a glance

| | |
|---|---|
| **You give it** | A raw talking-head take (or several). Your screen on top, your face cam below, or just your face |
| **You get** | A finished MP4: a vertical short in one of several looks (ivory, charcoal, neo-brutalist, collage, blueprint, sky, prism, parallax), or a 16:9 long-form video. Cut tight, every beat edited, captioned and mastered |
| **Your part** | Listen to the cut in the cut review page and fix any join by ear, leave notes in the player wherever you want a change, then approve |
| **It stops for you** | After the cut, after every render, before sound, before the final. It never moves the picture while you're reviewing |
| **It never** | Invents a number, generates your body or face, or changes something you didn't note |

## One take, any look

The banner above is one real take: the same five seconds, edited five ways. The words, the cut and the timing are identical; only the look changes. Say the look when you hand over the take ("in collage", "the blueprint one"), or ask for a finished edit to be remade in another.

| Look | What it is | How it's built |
|---|---|---|
| **Ivory** | Warm paper cards, serif numbers, real screenshots rebuilt sharp | Kit look |
| **Charcoal** | The default. Near-black with one orange accent | Kit look |
| **Neo-brutalist** | Cream dot grid, outlined white cards with hard shadows, yellow highlights | Kit look |
| **Collage** | Torn paper, newsprint, halftone cut-outs | Kit look, with its own images and motion |
| **Blueprint** | The whole short as one engineering drawing a camera travels across | Written by hand per video |
| **Sky** | A 16-bit Claude acts the short out on a pixel sky; a finished one recolours into 20 skies (noir, storm, snow, sunset, Miami...) for posting variants | Written by hand per video; recolours with `looks/sky/skies.py` |
| [Prism](templates/ivory/build_kit/looks/prism/LOOK.md) | Rotating screens, synchronized captions and a live presenter, with five finishes | Dedicated engine |
| [Parallax](templates/ivory/build_kit/looks/parallax/LOOK.md) | 3D product tutorials with timed camera moves | Kit look with Blender 5 shots |

Kit looks share a common project structure. Sky, Blueprint and Prism have their own engines. All eight use the same cut review, player and approval workflow.

## Raw take in, edited video out

<table>
<tr>
<td width="44%" valign="top"><a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/before-after-max-ultra.webp" width="100%" alt="Left, the raw take: a screen recording above a face cam. Right, the same seconds edited: rebuilt cards, struck-through plan names and captions over the face cam."></a></td>
<td valign="top">

```text
/claude-edit "C:/Users/you/Videos/take.mkv"
```

Left is the raw take. Right is the edit Claude made from it, on the same seconds with the same voice. This is a real short: 57 seconds, 29 beats, four rounds of notes, then approval, sound and the final. [Watch it with sound in the gallery](https://ctskool.github.io/claude-edit/).

- **It edits your real footage.** Your screen recording, your face cam, real screenshots of the pages you mention. It never invents a body, a face or a number.
- **Every number on screen has a source.** Claude checks each claim before it can appear, and anything it can't verify stays off the picture.
- **You react to a finished edit.** No picking styles or moves up front. You see the whole video edited, then say what to change.

</td>
</tr>
</table>

## How an edit goes

1. **Raw in.** Hand it one or more raw takes. Claude transcribes them on your computer, drops the failed takes, false starts and long pauses, and checks the cut by transcribing it again.
2. **The cut review.** A page opens that looks like a simple timeline: your camera on top, one row of clips below. You hear the tight cut, drag any join that sounds wrong, and approve. Nothing visual is final until you do. While you listen, Claude already checks the facts and captures the pages you mention.
3. **The first edit.** One agent checks the facts, plans every beat (which words land on what, which real screenshot or clip shows it, where the layout switches) and checks its own plan against a short list. It shows you stills of the hook and first step so you can steer early, then builds the whole video in your look and renders it at review quality. While you look at that pilot it goes on in a separate provisional copy, which is thrown away if you change the look or direction.
4. **Its own defects round.** A fresh reviewer that never saw the plan looks at the rendered frames for broken frames, clipped text and anything that hides your face, and a script checks for one-frame jumps. Claude fixes what they find before you see it.
5. **Your notes, at exact seconds.** The review player opens in your browser. Pause where you want a change, press **N**, type. Each note is saved with the exact frame and the picture it was left on.
6. **The note round.** Say "go" in the chat. Claude maps each note to the one piece of source that drew that frame, changes only that, and re-renders only the beats it touched. Then you look again. Repeat as often as you like.
7. **Approval.** Approve the exact picture in the player. The editor checks which cut you watched before finishing it.
8. **Sound.** Claude places sound effects by what each moment does, levelled against your voice. You listen in the player and leave sound notes the same way.
9. **The final.** Built fresh from a frozen copy of the approved edit at 1080p30 (4K30 when you ask for it and your camera file is 4K), mastered, checked again, and handed to you as an MP4.

Claude also turns your notes into candidate rules for next time. Nothing becomes a rule until you mark it keep.

One agent plans and builds the whole edit, and one fresh reviewer checks the frames. On the author's test video that took 40 minutes from the raw take. You can also hand over a reference video and say whether you want its whole look or specific things.

See [current support](.claude/skills/claude-edit/status.md) for platform and version notes.

## The review player

<p align="center">
  <img src="media/player.png" width="100%" alt="The review player in its default light grey look: the edit playing on the left, the list of beats with their words in the middle, notes on the right, and a timeline of beats and sound cues along the bottom.">
</p>

<table>
<tr>
<td width="56%" valign="top"><a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/player-note.webp" width="100%" alt="A note being left: the player pauses on the Ultra card, N opens the note box, the note is typed and lands in the notes list."></a></td>
<td valign="top">

- **The edit on the left, every beat in the middle, your notes on the right.** Click a beat to jump to it. The beats Claude changed last round are marked.
- **Notes stay attached to their frame.** If you go back to an earlier round, notes left on a later picture come back to you as questions, never applied silently.
- **Checks you can see.** Anything the automatic checks failed shows in the player. Only you can waive it, with a click.
- **A page can't wake Claude,** so you say "go" in the chat when your notes are ready.

The default look is the light grey above. Optional looks live in [`tools/beat_review_v2/skins/`](tools/beat_review_v2/skins): add `?skin=<name>` to the address.

</td>
</tr>
</table>

## Long-form

<p align="center">
  <img src="media/longform.webp" width="100%" alt="Three frames from a 16:9 long-form video: a big number with a bar under it, a versus card, and a results card, each with the speaker's face in a rounded window.">
</p>

The `charcoal` template edits a widescreen YouTube video: your screen recording plus your camera, minutes long.

1. **Same cut, same review page**, with your timing notes before any graphic exists.
2. **A stills storyboard** of the whole video, approved before anything renders.
3. **A pilot** of the intro and first chapter in the player.
4. **The build:** your screen full frame with your face in a corner, or your camera full frame, and a designed graphic for each idea.
5. **Two independent checkers** look at the finished film before you get the link. A wrong picture or number, an early reveal, private data or a broken cut is fixed first.
6. **Notes by segment** in the player. While you watch, Claude can prepare corrections to your saved notes in separate copies. The video you are watching stays as it is, and nothing goes in until you say go. [Preview a few scenes or replace a still](docs/v3/long.md#fast-feedback-during-revisions) without rebuilding unrelated scenes. Run the assembled layout check before sharing the revision.
7. **The 4K final**, with chapters and captions for the upload.

Eight chapter writers now work in parallel by default, each in its own copy of the project, with quicker stills and layout checks. On one 18-minute video, 204 scenes, that and the faster tools brought the first version from about 95 to 63 minutes on the author's Windows PC with an NVIDIA card. The 4K can be prepared while you watch the review, so your approval mostly has to publish it. Most of the [speed switches](.claude/skills/claude-edit/switches.md) are on only on Windows. None of this has run on a Mac or Linux, and no brand-new long video has gone from raw take to final through all of it yet.

The [Charcoal card](templates/charcoal/CARD.md) covers scene direction. The [V3 guide](docs/v3/long.md) explains the production steps and approval checks.

## What it reuses

Every approved edit adds the components it proved to a library, so the next edit can start from them. These came out of the edit above.

<!-- gallery:start -->

### Proven components

Each one came out of an approved edit, so the next edit can start from it. They live in templates/ivory/library/.

<table>
<tr>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/post-card.webp" width="100%" alt="Post card: The real post, rebuilt sharp on an ivory card, with the old name struck out"></a>
<br><b>Post card</b><br><sub>The real post, rebuilt sharp on an ivory card, with the old name struck out</sub>
</td>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/clip-card.webp" width="100%" alt="Clip card: A piece of his own screen recording on a card, with the running strip popping in"></a>
<br><b>Clip card</b><br><sub>A piece of his own screen recording on a card, with the running strip popping in</sub>
</td>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/before-after.webp" width="100%" alt="Before and after: Two built pills for the old names, struck through as the new ones land"></a>
<br><b>Before and after</b><br><sub>Two built pills for the old names, struck through as the new ones land</sub>
</td>
</tr>
<tr>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/stacked-capture.webp" width="100%" alt="Stacked capture: One real plan card from the pricing page, zoomed, with a drawn outline"></a>
<br><b>Stacked capture</b><br><sub>One real plan card from the pricing page, zoomed, with a drawn outline</sub>
</td>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/docs-card.webp" width="100%" alt="Docs card: The real help page on a white card, one phrase outlined as he says it"></a>
<br><b>Docs card</b><br><sub>The real help page on a white card, one phrase outlined as he says it</sub>
</td>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/list-card.webp" width="100%" alt="List card: Rows that check off one by one, each with a crop of the real post"></a>
<br><b>List card</b><br><sub>Rows that check off one by one, each with a crop of the real post</sub>
</td>
</tr>
<tr>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/number-card.webp" width="100%" alt="Number card: An equation in pills and a big serif figure, struck when he corrects it"></a>
<br><b>Number card</b><br><sub>An equation in pills and a big serif figure, struck when he corrects it</sub>
</td>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/compare-table.webp" width="100%" alt="Compare table: The real pricing table with pill outlines, a drawn bracket and its footnote"></a>
<br><b>Compare table</b><br><sub>The real pricing table with pill outlines, a drawn bracket and its footnote</sub>
</td>
<td width="33%" align="center" valign="top">
<a href="https://ctskool.github.io/claude-edit/"><img src="media/cards/art-card.webp" width="100%" alt="Art card: The post's own art, pushing in on the new plan as he names it"></a>
<br><b>Art card</b><br><sub>The post's own art, pushing in on the new plan as he names it</sub>
</td>
</tr>
</table>

### Coming next

<table>
<tr>
<td width="33%" align="center" valign="top">
<sub><i>In note rounds now</i></sub>
<br><b>Top five skills</b><br><sub>The second edit through the whole flow, added once it's approved</sub>
</td>
</tr>
</table>

<!-- gallery:end -->

## Start here

One command installs it for every folder on your machine. It puts the editor in `~/claude-edit`, builds its Python and Node environments there, and adds the `/claude-edit` skill to your Claude Code, so you can open Claude Code anywhere.

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/ctskool/claude-edit/main/install.ps1 | iex
```

macOS (Terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/ctskool/claude-edit/main/install.sh | bash
```

It needs Claude Code, Python 3.10+, Node.js 22+, git and ffmpeg already installed, and tells you the install command for any that are missing. Run it again to update. Then, in Claude Code, in any folder:

```text
/claude-edit "C:/path/to/your/take.mkv"
```

Your edits and finals are kept in `~/claude-edit`, and each final is also copied next to your take. [INSTALL.md](INSTALL.md) has the system software, the manual steps and the optional extras.

**What to record.** For today's vertical template, a vertical take with your screen in the top half and your face cam in the bottom half, the way Chase records in OBS. A separate full-quality camera file beside it is optional. A plain face-only take works too: say so at the start.

**Effects from Chase Animations.** `/animate` and `/vfx` come from the separate [Chase Animations](https://github.com/ctskool/chase-animations) pack, installed with its `npm run setup`. With it installed, a note in the player can call one, like "put the orbit here", and Claude drops its real render into that beat.

**Codex is optional.** With [Codex](https://github.com/openai/codex) installed, Claude can generate scene images and a second model joins the defects round. Without it, every beat uses real captures and built cards, and two Claude reviewers run instead.

## How it's built

```mermaid
flowchart LR
  raw["Raw take"] --> cut["Cut, verified by a second transcription"]
  cut --> listen["You fix joins by ear"]
  listen --> plan["Beat plan"]
  plan --> build["Build in your look, rendered beat by beat"]
  build --> player["Review player"]
  player -->|"notes"| round["Change only what you noted"]
  round --> player
  player -->|"approve"| sound["Sound"] --> final["Final MP4"]
```

| Folder | What's in it |
|---|---|
| [`.claude/skills/claude-edit/`](.claude/skills/claude-edit/SKILL.md) | The skill: every stage, its checks and its stop points |
| [`templates/`](templates) | The house rules, the story rules for cutting, the ivory template with its build kit, looks, sound palette and component library, and the charcoal long-form template |
| [`tools/`](tools) | The cutter, transcription, the cut review page, beat renderer, checks, review player, sound mixer and delivery |
| [`tools/workflows/next/`](tools/workflows/next) | Optional Claude Code workflow adapter for the local sound tools |
| [`examples/ivory-edit/`](examples/ivory-edit) | The text files of the approved edit above: how a plan becomes an edit |
| [`styles/editorial/`](styles/editorial) | The measured look behind ivory |
| [`references/`](references) | How to measure a reel you like, so its ideas (not its look) can reach your edit |
| [`docs/`](docs) | The gallery and [V3 workflow guides](docs/v3/long.md) |
| [`scripts/`](scripts) | Builders for the gallery, banner and player capture. Not needed to edit |

## What works where

| | Status |
|---|---|
| Windows 11 | Tested. One raw take has gone the whole way, to an approved, sounded final |
| Mac | Earlier versions had Apple Silicon checks for install, CPU transcription, the cut and source prep. V3 has not had a full macOS run. Install Homebrew `ffmpeg-full` for drawtext. |
| Linux | Untested |
| Widescreen (16:9 long-form) | [Charcoal](templates/charcoal/CARD.md) supports parallel chapters, a pilot and a full-length review. The software fallback uses `render_slices_x264.py` when NVENC is unavailable. |
| No NVIDIA card | Shorts: everything runs (transcription on the CPU with a smaller model, renders in the browser, encodes with libx264); only the popout bottom needs NVIDIA. Long-form: the software renderer. Expect renders several times slower than the author's times |
| Mac speed | On an Apple Silicon Mac the installer adds `mlx-whisper`, so transcription runs on the Mac's own GPU instead of the CPU; the cutter decodes your camera file on Apple's hardware decoder and the cut review page's preview uses Apple's hardware encoder. Each falls back to the CPU route by itself if it fails. **Written on Windows and not yet run on a Mac.** Finals and long-form still encode in software on a Mac |
| Final size | Shorts: 1080p30 by default, since no platform plays a short above 1080p. Ask for 4K30 when you want a master to keep and your camera recording is 4K; a 4K final of a one-minute short took 3 to 16 minutes on the author's RTX 5090. Long-form finals are 4K |
| Looks | `charcoal`, `neo-brutalist` and `collage` are kit looks: several delivered shorts each, and a finished edit can be remade in another. `blueprint` and `sky` are written by hand per video (one short each so far) and, outside Windows, re-render whole after a note. On Windows a note round draws only the frames that changed when it can |
| A first run by someone else | Not done yet. Expect rough edges, and run `python tools/doctor.py --fix-hints` first |

For development, see the [disposable review fixtures and render tests](tools/tests/fixtures/README.md).

## License

MIT, see [LICENSE](LICENSE). The notices for the bundled fonts and GSAP are in [`licenses/`](licenses). The palette includes 25 new effects rendered with [Earshot 1.0](https://github.com/Leonxlnx/earshot) ([MIT notice](licenses/Earshot-MIT.txt)). See the [Shorts SFX credits and source licenses](licenses/shorts-sfx/README.md) for Volume 01. Two optional pencil recordings are downloaded separately. Claude and Claude Code are Anthropic's, and this project isn't affiliated with or endorsed by Anthropic.
