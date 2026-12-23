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
| v1 renders | one cold viewer reads the whole episode |
| He watches the pilot | the other chapters go on |
| He watches the review | the 4K file is drawn and joined, unpublished |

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

**Eight writers** [Chase, 2026-12-23: "Use eight writers"]. On an 18-minute video, 204 scenes, eight writers and the faster tools together brought the first version from about 95 to 63 minutes. That is one run, on Windows with an NVIDIA card. Blind judges comparing stills preferred it 21 to 5, with 4 ties. So plan at least eight sections, each a complete thought. Use fewer only when the episode has fewer than eight, when a writer would get under about ten designed scenes, or when the machine or the account's usage limits cannot carry eight, and note that in `RUN.md`. With eight there are more seams: write both sides of each into the plan. Split by designed scenes plus material still to be made, not by minutes. The opening's writer gets the shortest stretch. A pitch or sponsor read goes whole to one writer. Where a chapter has thin material, tell him before building.

Give direction, not staging. A crop, layout or shot order written here becomes law for every writer, and one wrong crop is then wrong in every chapter. Name the evidence and the goal, and let the writer choose.

Also ready before the split: `facts.json` with sources, `MEDIA.md` (one line per clip or still: file, what it shows, size, length, seconds without a cursor, what is private in it, used by), and `full/tools/segments.json` (`[[start, "name"], ...]` on sentence starts, one idea each). Segments are part of a render's identity: writing them after the render costs a re-join.

## 3. Writers

```bash
python -B templates/charcoal/build_kit/writers.py work/<id> A=00-hook B=01-tour,02-setup C=03-build D=04-compare E=05-example F=06-limits G=07-cost H=08-close
```

One agent per copy, agent type `scene-writer`, on Opus high. Its file is `.claude/agents/scene-writer.md` in the editor root, and Claude Code lists it only when the session was started inside that folder. Not listed: use a general-purpose agent on Opus high and put the text of that file before the same prompt. In Codex use the available parallel slots, with the same text and prompt. One builder only if he asks. A chapter starts when its own material is final: the ready ones start together and nobody waits for the slowest. Captures and clip work go to one media agent, who also takes the writers' requests during the draft. Their still server makes a picture in seconds, so they look often. Clips are looked at and cut with `footage.py`, never with hand-written ffmpeg; when captures arrive, run `python -B templates/charcoal/build_kit/footage.py work/<id> --prepare` in the background. The whole prompt:

> Write chapter X. Editor root `<abs>`, project `work/<id>`, your copy `full-X`, files `NN-name`, prefix `x-`. Read `templates/charcoal/build_kit/BUILD-BRIEF.md`, then `work/<id>/BUILD-BRIEF.md`.

```bash
python -B templates/charcoal/build_kit/writers.py work/<id> --sync A B C D E F G H  # new cut or media into all copies; writers rebuild and go on
python -B templates/charcoal/build_kit/writers.py work/<id> --integrate A C         # collect finished chapters, any number, when no render is running
```

Note in `RUN.md` when each group started and passed.

## 4. Review, once

One outside reviewer per chapter, agent type `stills-reviewer` (not listed: a general-purpose agent on Opus high with the text of `.claude/agents/stills-reviewer.md` before the prompt). A writer's first finished section goes to review while the next is written, the rest at hand-back, with the [review brief](../../../templates/charcoal/build_kit/REVIEW-BRIEF.md) and: project, scene range, `work/<id>/review/X`, the meant overlaps and unjudged layers, this episode's limits. The reviewer covers every designed scene, three stills each, from the writer's own set.

**Send the report to its writer whole.** Add your view; do not thin it out: a finding left off the list comes back as his note. The writer fixes every MUST; a SHOULD only in a scene that is being opened anyway; NITs are dropped. The reviewer sees the MUST scenes again, once.

You do not read every still as well. You look at what no one else sees:
- the opening, whole, in motion, against his words for this video;
- both sides of every seam between two writers;
- the promise at the start against its payoff, and the same shot used in two chapters;
- anything a reviewer marked as needing motion or sound.

When all chapters are joined and v1 renders, one fresh agent sees the whole episode cold: no script, no brief, only the sheets and strips (last section of the review brief). Take at most three changes from it, or none. It never delays his first look.

## 5. Assemble

```bash
cd work/<id>/full && node tools/build.mjs        # --partial for the pilot
python -B templates/charcoal/build_kit/preflight.py work/<id>            # --partial the same way
```

Exit 0 before a storyboard, pilot or review render reaches him: fix each finding, or mark that one element as meant after looking at it. Exit 4 means a check did not finish. The page check runs in parts and remembers scenes that have not changed, so run it whenever you like. Preflight also prints a short list, never a failure, of what he usually notes: his face alone for too long, a demo with full-face cuts in it, the window moving about, a reveal that lands too late. Fix or leave each line.

After every render that is not the final, `picture_check.py` looks at each frame for what stills cannot show: a stray picture at a cut, an empty first frame, sudden black, stepped motion. Read its sheet before he gets the link. Then play the opening, the seams and any moving page.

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

Stop the 4K run if it holds the GPU. Change only what he noted, and the same fault wherever else it occurs. Split the notes by section owner. Run `preflight.py work/<id>`: it measures only what changed, so it takes seconds. Then look at **the changed scenes and the cut on each side of them**, not the video: their stills (`stills.py work/<id>/full --scenes a,b`), their motion (`--strip a`). Only a change to a shared helper, a style or the cut needs every scene looked at again. A replaced picture goes in as its own small file (`scene_still.py`), so nothing else is drawn again; that and a quick look at one scene in the page check (`layout_gate.py --preview-scenes a,b`) are in [fast feedback](../../../docs/v3/long.md#fast-feedback-during-revisions). Render the next `--rev`, send it, restart the 4K run. A review render after two changed scenes took 66 s on an 18-minute video. "Do we really need to do full checks when I'm the one who's going to look at it?"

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
