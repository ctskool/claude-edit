# 16:9 long form

For the lead: the session that plans, hands out chapters, assembles and talks to Chase. Use `--format long`. Your reading is this page, the [chapter brief](../../../templates/charcoal/build_kit/BUILD-BRIEF.md) (his standing rules and the stage are there, once), and `templates/story.md` for the cut. [Operations](../../../docs/v3/long.md) is a lookup for unusual cases (a replacement still without re-rendering everything, a stuck cache, a separate ending); [recording search and motion tools](../../../docs/v3/creative-tools.md) is another, when the kit cannot do what the idea needs.

Run from the editor root. `<id>` is the project. HyperFrames stays 0.9.13.

## What runs at the same time

| While | You also |
|---|---|
| The recording is prepared and transcribed | check the camera; list captures and assets his words will need |
| **He listens to the cut** | set up the project, write the episode brief, make captures, **start all writers** |
| Writers write | make shared captures, answer writers, start each reviewer the moment a chapter is handed back |
| Reviewers read | collect finished chapters into `full`, build the storyboard rows |
| Chapters are corrected | one cold viewer reads the finished sets, in the order of the video; the finished chapters are drawn ahead, and each drawn one gets its picture check |
| The whole film renders | `final_set.py --wait` stands ready: the two last checkers start the moment the film is there, beside the machine's own check |
| He watches the pilot | the other chapters go on |
| He watches the review | the 4K file is drawn and joined, unpublished; his saved notes are corrected in [separate copies](#7-his-notes) |

A check and a render can run side by side: the render builds in a copy of its own. Never start a full render while the cut is still open: his approved cut needs the same GPU.

## Where he is asked

Cut listen. Storyboard, with the one question about sound. Pilot. Full review. Nothing else stops for him, and nothing with graphics is shown before the cut is approved. If he has not opened the cut page, ask for that first, not for a review of the picture.

## 1. The cut

1. At about 10 s of the original camera pick a clean, unmasked 4:5 crop in camera pixels. If the face is already masked, stop and tell him. The cut page starts a scan for dropped camera frames by itself; read `raw/camera-drops.json` and plan a picture over any freeze inside the kept ranges. By hand: `python -B templates/charcoal/build_kit/camera_check.py work/<id>`.
2. Follow [the spine](spine.md) and `templates/story.md`. Listen to short removed gaps for clipped speech. Open the cut page and give him the link.
3. The moment the listen opens:

```bash
python -B templates/charcoal/build_kit/new_project.py <id> --quick --crop W:H:X:Y --series step:4
python -B templates/charcoal/build_kit/new_project.py <id> --check-face --crop W:H:X:Y     # when the draft camera exists; look at face-check.jpg
python -B templates/charcoal/build_kit/new_project.py <id> --refresh-media                 # face track, before anyone needs his face in stills
```

4. On his approval, one command takes everything to the new cut: his face, voice, faces, every writer's copy, the check. Start it at once, in the background; it resumes where it stopped.

```bash
python -B templates/charcoal/build_kit/after_cut.py work/<id>
```

Exit 0: carry on. Exit 3: somebody must decide, usually a cue on words he cut; `after-cut/scenes.json` names the scene and its writer, and nobody else waits. Scene times are phrases, so the rest move by themselves.

## 2. The episode brief

`work/<id>/BUILD-BRIEF.md`, one page, about 1,000 tokens. How to find the story and the strongest pictures: [episode direction](creative/episode.md). Only what is true of this video; the standing rules are in the chapter brief already. Fill this in:

> **Episode.** Who watches: ___. By second 5 a stranger understands ___. The real moving thing that shows it is ___.
> **Payoff.** The picture that answers the video's question is ___. It gets the most screen and the longest build. ("None, because ..." is allowed.)
> **His words** for this video, exact: ___
> **Limits** only this video has: secrets and private windows, spellings, units, a sponsor's rules: ___
> **Owners.** Writer, files, first and last boundary as the exact `at()` used on both sides, what the audience knows coming in.
> **Seams.** For each: the last picture of one chapter, the first of the next.
> **Shared.** Who owns each plate, still and big number; one format for numbers, titles, labels. Pieces several writers draw the same way go in `full/tools/local.mjs` before the split.
> **Camera drops** (his face is off or covered here): ___
> **Four questions**, a line each, also in `RUN.md`: what would a top editor do with this take that nobody asked for; the rawest real material and where; which methods; what other than you or him will show it is right.

**Eight writers** [Chase, 2026-12-23: "Use eight writers"]. Take more only when a chapter would otherwise run longer than about three minutes, never just for speed: in one run (Windows, NVIDIA card) twelve had their first drafts no sooner and lost the blind comparison to eight, 7 pairs to 14. With a small piece a writer sees less of what lies beside it and compares less. Fewer only when the episode has fewer than eight complete thoughts, when a writer would get under about ten designed scenes, or when the machine or the account's usage limits cannot carry eight; note that in `RUN.md`. Write both sides of each seam into the plan. Split by load, not by minutes: `split_load.py` (section 3) names a writer more than a quarter above the mean and offers other seams; count the material still to be made yourself. What he compares goes to one writer. Where that makes him the slowest by far, the tool shows the price and you decide. The opening's writer gets the shortest stretch. A pitch or sponsor read goes whole to one writer. Where a chapter has thin material, tell him before building.

Give direction, not staging. A crop, layout or shot order written here becomes law for every writer, and one wrong crop is then wrong in every chapter. Name the evidence and the goal, and let the writer choose.

Also ready before the split:
- `facts.json` with sources. Every claim read from a page is in it with its proof (the sentence, and where it stands), not only the figures: a claim without one costs every checker time. Moments when something is given away go in as `"reveals": [{"at": "words he says there", "what": "the names of part 1"}]`.
- `MEDIA.md`, one line per clip or still: file, what it shows, size, length, seconds without a cursor, what is private in it (the address a browser shows at the lower left counts, like tabs and the taskbar), used by.
- `full/tools/segments.json` (`[[start, "name"], ...]` on sentence starts, one idea each). Segments are part of a render's identity: writing them after the render costs a re-join.

## 3. Writers

```bash
python -B templates/charcoal/build_kit/split_load.py work/<id> A=00-hook B=01-tour@0:56,02-setup@1:33 C=03-build@2:15   # first, the whole split with every start
python -B templates/charcoal/build_kit/writers.py work/<id> A=00-hook B=01-tour,02-setup C=03-build D=04-compare E=05-example F=06-limits G=07-cost H=08-close
```

One agent per copy, agent type `scene-writer`, on Opus high. Its file is `.claude/agents/scene-writer.md` in the editor root, and Claude Code lists it only when the session was started inside that folder. Not listed: use a general-purpose agent on Opus high with the same prompt, which starts with that file. In Codex use the available parallel slots, with the same prompt. One builder only if he asks. A chapter starts when its own material is final: the ready ones start together. A writer who is settled early may get a separate later stretch only while nobody owns it: what he compares stays with the writer who began it. Captures and clip work go to one media agent, who also takes the writers' requests. Clips are looked at and cut with `footage.py`, never with hand-written ffmpeg; when captures arrive, run `python -B templates/charcoal/build_kit/footage.py work/<id> --prepare` in the background. The whole prompt:

> Read `<abs>/.claude/agents/scene-writer.md` first; where your starting text differs, that file counts. Write chapter X. Editor root `<abs>`, project `work/<id>`, your copy `full-X`, files `NN-name`, prefix `x-`. Read `templates/charcoal/build_kit/BUILD-BRIEF.md`, then `work/<id>/BUILD-BRIEF.md`.

```bash
python -B templates/charcoal/build_kit/writers.py work/<id> --sync A B C D E F G H  # new cut or media into all copies; writers rebuild and go on
python -B templates/charcoal/build_kit/writers.py work/<id> --integrate A C         # collect finished chapters, any number, when no render is running
```

Note in `RUN.md` when each group started and passed.

## 4. Review, once

One standard for writer, reviewer and last checkers: [the seven rows](../../../templates/charcoal/build_kit/REVIEW-BRIEF.md#the-seven-rows). Every report has three lists: **FAULT** (one of the rows), **HIS** (one of his own past complaints that he would notice again) and **BETTER** (a stronger scene).

The agent types load their starting text from the folder this session began in, which can hold an older copy. So every task for a writer or reviewer starts with: read `.claude/agents/scene-writer.md` (or `stills-reviewer.md`) under the editor root first; where your starting text differs, that file counts. The two last checkers' prompts and the note jobs go out as they are.

One outside reviewer per chapter, agent type `stills-reviewer` (not listed: a general-purpose agent on Opus high with the same task). A writer's first finished section goes to review while the next is written, the rest at hand-back, with the [review brief](../../../templates/charcoal/build_kit/REVIEW-BRIEF.md) and: project, scene range, `work/<id>/review/X`, the meant overlaps and unjudged layers, this episode's limits. The writer made all its pictures with one command (`review_set.py`): three stills and a motion strip for every designed scene, and both sides of every cut. A set never changes once it is finished, so the reviewer starts at once, makes nothing and waits for nobody.

**Send the report to its writer whole.** Add your view; do not thin it out: a finding left off the list comes back as his note. Mark at most three BETTER points, those that change most of what a viewer sees: a writer defends his scene and would answer the ambitious ones away. The writer repairs every FAULT and every HIS and does these in the same round. The others are the writer's free choice and hold nothing up. After that round a BETTER alone opens no new one. The reviewer sees the repaired scenes and their neighbours again, once. A later repair touches only the scenes with the fault.

**Refusing a FAULT or a HIS** is yours alone, and in writing, in `work/<id>/review/for-checkers.md`. The last checkers read it. The same file tells them what was changed late; LOOK says what was changed, never why it is fine:

```
REFUSED | d-price | 1:20 | "billed yearly" is not in facts.json | the sentence stands on the page he shows, recording 2:30
LOOK | e-demo | 8:09 | clip cut again after the review
```

**Say when a chapter is done, one by one.** When the writers start, leave `python -B templates/charcoal/build_kit/render_slices.py work/<id> --warm --watch` running in the background (needs an NVIDIA card; without one nothing is drawn ahead). The moment a chapter's last fixes are in, its preflight has passed and no line of it is without an answer, run `python -B tools/chapter_done.py work/<id> A`: it is drawn while the others still work, and a later change to it takes the word back by itself.

You do not read every still as well. You look at what no one else sees:
- the opening, whole, in motion, against his words for this video;
- both sides of every seam between two writers;
- the promise at the start against its payoff, and the same shot used in two chapters;
- anything a reviewer marked as needing motion or sound.

**Do not wait for the whole video to look at it.**
- The cold viewer is one fresh agent who sees the whole episode without script or brief, only the sheets, strips and cuts of the chapters' sets (last section of the review brief). Start it when the opening and most chapters have a finished set, while the reviewers' faults are being fixed. Send it the last chapters when they are there.
- The background drawing above draws each chapter you called done ([operations](../../../docs/v3/long.md)). As soon as one is drawn, look at every frame of it: `python -B templates/charcoal/build_kit/chapter_check.py work/<id> X`. `NOT YET` means there is nothing to look at: go on, ask again later. Without an NVIDIA card skip this: the check after the render sees every frame.

**Serious faults are fixed before he gets the link.** Serious is a FAULT of the seven rows, and nothing else: a wrong or black picture, a wrong number or a false claim, an early reveal, private data, something covered or cut off, his face vanishing, broken sound or a broken cut.

It does not matter who found it: a reviewer, the cold viewer, a picture check, you. It goes to the chapter's writer the moment it is found. All writers concerned work at the same time, each in their own copy; do not save faults up for a round. A fault in the sound or the cut is yours (section 7 has the way; a changed cut goes back through the cut page). Then check **only the changed scenes and the cut on each side of them**: the writer's next set draws just those (`changed-*.jpg` and their strips), the preflight measures just those (on Windows, see section 5), `picture_check.py --scenes a,b` reads just those. If only he can settle it, such as his number against the source's, send the link and name it.

A HIS, whoever finds it and whenever, is also repaired before he gets the link, or refused in writing. Everything else is taste. Take at most three changes from the cold viewer, or none. Taste never delays his first look.

## 5. Assemble

```bash
cd work/<id>/full && node tools/build.mjs        # --partial for the pilot
python -B templates/charcoal/build_kit/preflight.py work/<id>            # --partial the same way
```

Exit 0 before a storyboard, pilot or review render reaches him: fix each finding, or mark that one element as meant after looking at it. Exit 4 means a check did not finish. On Windows the page check runs in parts and remembers scenes that have not changed, so run it whenever you like. On macOS and Linux it measures the whole page every time, which takes minutes, unless `CLAUDE_EDIT_LAYOUT_SPLIT=1` and `CLAUDE_EDIT_LAYOUT_SEEN=1` are set; neither has run there. Preflight also lists what he usually notes: his face alone for too long, a demo with full-face cuts in it, the window moving about, a reveal that lands too late. A `STOP` and a `HOLD` are always repaired (one exception, for a video he has already seen: section 7). A line with an id is repaired or answered in `answers.txt` after looking at its picture; the chapters' answers count here too, so on the whole film only the few at the chapter joins are new. Those are yours: `python -B templates/charcoal/build_kit/answers.py work/<id>` must exit 0 before the render.

After every render that is not the final, `picture_check.py` looks at each frame for what stills cannot show: a stray picture at a cut, an empty first frame, sudden black, stepped motion. Read its sheet before he gets the link: by then it is mostly the cuts between chapters.

**The last check of the whole film: two strict checkers, side by side, before he gets the link of a full review.** Start this in the background with the render. It takes everything they need out of the finished film, while the machine still looks at its frames. It gives up after 60 minutes, 360 without an NVIDIA card; `--wait 600` waits longer:

```bash
python -B tools/final_set.py work/<id> v1 --wait
```

The moment it is ready, give `review/final-v1/checker-1.txt` and `checker-2.txt`, word for word, to two fresh agents (`stills-reviewer`; not listed: general-purpose agents on Opus high) that saw nothing of this video. Neither waits for the other or for the machine. Meanwhile you play the opening, the reveals, the seams and any moving page, with sound: nobody else can hear. Then:
- `FAULT` and `HIS`: to the chapter's writer, or refused in writing. `UNSURE` and every machine line called a fault: you look and decide.
- After a repair, collect, render `v2` and let the program show what changed, the scenes and the cuts beside them, before and after: `python -B templates/charcoal/build_kit/changed.py work/<id> v1 v2`. Run it when the picture check of `v2` has ended, or once more after it: the moments that check doubts are marked on `motion-*.jpg`. Both checkers get only its sheets (`review/changed-v1-v2/`: `changed-*`, `cuts-*`, `motion-*`) and their own report, and answer: is the fault gone, did the repair make a new one? `changed.json` also names what was drawn again without looking different.
- Ready means both say `ready`, every HIS is repaired or refused in writing, nothing is left unsure, and you heard nothing wrong.

## 6. Show him

**Storyboard first:** every graphic, numbered, with the on-screen words that are not his. Stills reach him before any moving picture. The opening's rows can go ahead of the rest. Ask here, once: voice only, or sound too? No answer means voice only. A demonstration's own sound always stays. If he asks for more: [sound](../../../docs/v3/sound.md); the join reads `full/assets/voice.m4a`, and a media refresh overwrites it, so keep the mix's sources.

**Pilot:** opening plus first chapter, rendered while he looks at the stills. The other writers keep going. His click covers the pilot only.

```bash
python -B templates/charcoal/build_kit/storyboard.py work/<id> --name storyboard-v1
python -B templates/charcoal/build_kit/render_slices.py work/<id> --rev v1            # pilot: --rev pilot --partial
python -B templates/charcoal/build_kit/to_player.py work/<id> work/<id>/out/<id>-v1.mp4 --rev v1
python -B tools/beat_review_v2/server.py work/<id>/v2/editorial          # his link: the printed URL plus ?skin=wide
python -B tools/project.py status <id> --json                 # cursor and picture hash, before you send it
python -B templates/charcoal/build_kit/render_slices.py work/<id> --res 4k --candidate    # in the background while he watches
```

Without an NVIDIA card use `render_slices_x264.py` with the same `--rev`, `--res`, `--partial` and `--candidate`. It has no `--warm`. Off Windows `--candidate` only draws the 4K slices unless `CLAUDE_EDIT_FINAL_CANDIDATE=1`: the [speed switches](switches.md) are on by default only on Windows, and nothing here has run on a Mac or Linux.

Wait with [the player listener](application.md). Renders run at full priority; `--background` only when he says he is recording. Never write under `full/assets` in place during a render.

## 7. His notes

**While he watches**, keep this running in the background from the moment you send him the review:

```bash
python -B tools/note_drafts.py wait work/<id>          # ends when there is something to do: do what it prints, start it again
```

- `DRAFT`: give one agent the job file it names, word for word. It works in a copy of one section; the video he watches, its project, its notes and its approvals stay as they are. No agent gets two notes of one section at once: the tool hands out the next when the first is done.
- `STOP`: he changed the note or took it back. Tell that agent to stop. When it has ended, run the `note_drafts.py stopped` line that is printed with it: until then nothing starts in that section and nothing from it goes in. New words come as a new `DRAFT`.
- `LATER`: the note can be read two ways. Keep the question. `BY HAND`: nothing safe to prepare.
- A saved note is not his go-ahead. Do not tell him a note is being worked on or done, do not render, do not load the player, and do not ask him anything while he is watching.

**When he says he is finished** (for example "go, I left some notes"), and not before:

```bash
python -B tools/note_drafts.py collect work/<id> --go "<his words>"
```

It brings in the drafts whose note still stands with the same words, and lists what was used, thrown away, still being drafted and left for you, with the questions to ask him in one message. `Undo it in full/` names a note he took back or changed after its draft went in: take that change out yourself. `Held` wants the `stopped` line, then the same `collect` again. Then the rest of this section applies to all his notes, drafted or not. A draft that is wrong is changed like any other work. Once the next version is in the player, `note_drafts.py clean work/<id>` removes the copies. `CLAUDE_EDIT_NOTE_DRAFTS=0` turns drafts off. Shorts do not have them.

Stop the 4K run if it holds the GPU. Change only what he noted, and the same fault wherever else it occurs. Split the notes by section owner. Run `preflight.py work/<id>`: on Windows it measures only what changed, so it takes seconds. In a video he has already seen or approved, a STOP or an open line outside the changed scenes and the cuts beside them is left alone, and the exit code it causes is accepted: do not change what he accepted. A project made before this version of the kit has its own older `full/tools/kit.mjs` and `build.mjs`: no `swap`, `onFrame` or `cornerUp` there. Then look at **the changed scenes and the cut on each side of them**, not the video: their stills (`stills.py work/<id>/full --scenes a,b`), their motion (`--strip a`). Only a change to a shared helper, a style or the cut needs every scene looked at again. A replaced picture goes in as its own small file (`scene_still.py`), so nothing else is drawn again; that and a quick look at one scene in the page check (`layout_gate.py --preview-scenes a,b`) are in [fast feedback](../../../docs/v3/long.md#fast-feedback-during-revisions). Render the next `--rev`, send it, restart the 4K run. A review render after two changed scenes took 66 s on an 18-minute video. "Do we really need to do full checks when I'm the one who's going to look at it?"

### Showing revisions

If he wants to find the edits on the timeline, [mark the revised ranges](../../../docs/v3/highlights.md) against the exact picture after the round. Use the new frame positions and short labels that describe what changed. Verify the bars in the player and share its full link. A highlight carries no approval.

### Timing notes

A rushed join, stutter or missing word: measure the source audio in the gap that was removed and restore real footage. Never a frozen frame or muted sound. A re-cut goes back through the cut page.

## 8. Final

His click on the full review is the approval. A click on the pilot covers the pilot only. Go straight to the final; do not ask again in chat. If he approved in chat instead, record his exact words once against that picture. Never make up a quote or infer an approval from a file:

```bash
python -B tools/long_evidence.py approve-chat work/<id> --picture <sha256> --quote "<his words>"
python -B templates/charcoal/build_kit/render_slices.py work/<id> --rev final --res 4k     # a later version: final_r2; never overwrite one
python -B tools/project.py status <id> --verify
```

One file: 3840×2160, 30 fps, -14 LUFS, peak at or under -1 dBTP. It must decode whole with the right frame count. Look at a frame from every chapter. Give him the local link, the chapters, and captions if he asked for them. Nothing is published without his word.

A helper or check a second video would need goes into the kit before you close the run.
