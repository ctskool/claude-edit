---
name: claude-edit-v3
description: Use the local Claude Edit V3 checkout for OBS edits, short and long-form reviews, sound revisions, recovery and local exports when V3 is requested.
---

# Claude Edit V3 for Codex

Use the root three directories above this file's containing folder. It must contain both `tools/project.py` and the [shared V3 skill](../../../.claude/skills/claude-edit/SKILL.md). Read that skill and follow the current route. Treat the user's request as its arguments. If either file is missing, identify the mismatch before editing. Keep the global production launcher and other workspaces untouched.

Run every shell command in this checkout using an explicit working directory. Set `CLAUDE_EDIT_ROOT` to that directory and put its virtual environment first on PATH. Adapt the PowerShell examples to your shell. For project commands that use `$P` or `$R`, set them in that call. A creative brief or question needs no run initialization. Collect long jobs in tracked sessions. Use the verified URL and listener from [project operations](../../../.claude/skills/claude-edit/application.md). A link can accept a decision while a turn is active. A completed turn cannot wake itself.

Use Codex's built-in image tool directly for scene art. Never launch a second Codex instance for images here. Use the existing independent story read and visual check with only the review inputs. If the specified reviewer is unavailable, use a fresh read-only Codex reviewer without inherited context and disclose the substitution. Keep one builder for Shorts. For long form use the existing parallel chapter route unless directed otherwise. Use the same local Python sound commands as Claude Code. Give local absolute links to checked files. External sending, publishing and paid services require separate permission.

For [Prism](../../../templates/ivory/build_kit/looks/prism/LOOK.md) use `--look prism --bottom split` and a separate camera recording. Keep the presenter below the animation and use full height for a demo when needed. To show five edits becoming Trial Reels within the video, use [the on-screen sequence](../../../templates/ivory/build_kit/looks/prism/LOOK.md#carry-one-edit-across-the-split). For separate exports, see [five finishes](../../../templates/ivory/build_kit/looks/prism/LOOK.md#make-prism-versions), [opening actions](../../../templates/ivory/build_kit/looks/prism/LOOK.md#compare-opening-actions) and [local Trial Reel drafts](../../../templates/ivory/build_kit/looks/prism/LOOK.md#draft-trial-reels-locally).

For [Parallax](../../../templates/ivory/build_kit/looks/parallax/LOOK.md) use `--look parallax --bottom split` and the Blender 5 rendering guide. For Edit Replay (LARP mode) see [project operations](../../../.claude/skills/claude-edit/application.md#edit-replay).
