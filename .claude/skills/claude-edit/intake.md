# Intake for a new edit

Use the checkout containing this skill. Keep a project's decisions, media, code, status and outputs together. `tools/doctor.py` and `INSTALL.md` diagnose an unfamiliar machine. Resolve dependencies that affect this request. A folder of research, graphics or demo footage from the originating thread is source material. A new edit gets a fresh project ID. Keep the origin intact, copy needed assets with provenance and carry the current outline and latest decisions into CONTEXT.md. Record the absolute editor root and project path in RUN.md for later handoffs. Don't launch or install services as a side effect of checking status.

## Establish what he asked for

Find the actual raw OBS takes in the folder supplied by the user or their Videos directory. Confirm by timestamp, frame grabs and speech. Keep matching SCREEN, CAMERA and DELETE-ME recordings together. A finished captioned export needs a different ingest path. Identify it before using any raw-take assumptions. Confirm the wanted take only if the evidence leaves real ambiguity. Check the mic early.

A named reference or supplied example calls for [reference guidance](reference-look.md). If the request leaves it unclear, ask once whether to match the whole look or specific details. When he asks for several actual hook edits, read [variants](hook-variants.md). Vary the opener, the requested looks and the caption font on the same body. Extra edits follow the first approval.

Prism requires the separate camera recording and half prep. Use Original unless the user requests [other finishes](hook-variants.md#prism-on-the-same-recording). In “Prism, Paper, Paste”, Paper is the finish and Paste is the opening action. Keep the opening fixed when comparing finishes.

Parallax uses the editorial kit. Check Blender 5 and [plan the 3D shots](../../../templates/ivory/build_kit/looks/parallax/README.md) before rendering. Both looks use a split camera.

## Resolve once

Run from the checkout root. Replace angle-bracketed values. In Claude Code check `codex --version` once and use `--codex` on success. In Codex use `--codex`. Record the actual model if known. A V3 run stores its decisions in `run.json`.

```text
python -B tools/project.py init <id> --model "<model>" --codex
python -B tools/project.py init <id> --format long --model "<model>" --codex
```

Use one command, choosing the appropriate format. For Shorts add `--look <name>` only when requested, `--bottom popout` for the requested clean-camera popout, `--full-face "<his exact words>"` for a short that explicitly permits it, and `--reference <slug>` when applicable. `init -h` lists available looks. Distinguish the template from the look. Keep the default Charcoal and split when he gives no other direction. Never infer full-screen permission from skipping a pilot. Record both `allow_full_face` and `allow_full_face_source` (template or his words) in RUN, beats and plan. If either changes before the build, re-run the plan.

Create `work/<id>/RUN.md` with the raw paths, intake notes in his exact words, resolved settings and sources, Codex availability, applicable constraints, open items and next step. Keep this short and current. Put relevant prior decisions, provenance, source files and origin workspace in `CONTEXT.md` when the conversation began elsewhere. Put actual citations for graphics in `facts.json`. When a reference matters, preserve its specifics. Keep technical timing in `run.json`.

Preserve each recording under `work/<id>/keep/`. For normal work use a local hard link to preserve the original bytes or copy if links are unavailable. Use independent copies for development and tests. Do not modify the source or its linked bytes. Never delete a DELETE-ME take during editing. Verify each local source, including the audio. In PowerShell use `New-Item -ItemType HardLink` with absolute paths and check the result.

## Scene art when requested

In Codex use the built-in image tool. In Claude Code, if Codex is available, use the following workspace route and check the returned file, including `~/.codex/generated_images/`. Keep asset provenance. If a generated asset is unavailable, work with real images, footage or original graphics. External service costs require permission.

```text
codex exec --skip-git-repo-check -s workspace-write -c service_tier="ultrafast" -c model_reasoning_effort="high" "<what to make>. Save it as <path>."
```
