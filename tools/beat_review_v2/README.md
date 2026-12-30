# Beat review player

For a revision round, [add named highlights to the current picture](../../docs/v3/highlights.md). They show up as bars on the timeline and links in the beat list. Use **Play changes** to watch only those ranges.

Start the server in the checkout that owns the edit. Substitute the project ID and use the complete URL printed by the server.

```powershell
python -B tools/beat_review_v2/server.py work/<id>/v2/editorial
```

For Sky, Blueprint or Prism, replace `editorial` with the look folder. For long form, append `?skin=wide` to the verified URL. The project and picture are visible in the page header. To retrieve an existing link, run `python -B tools/review_server.py status player work/<id>/v2/editorial`. See [review sessions](../../docs/v3/review-servers.md) for reconnection and troubleshooting.

The page shares the handler from `tools/beat_review/server.py`. V2 has its own theme, approval controls, opening show and sound behavior. Preserve these when applying a fix to both front ends. Keep browser requests relative to the current project URL.

`test_server.py` checks the underlying HTTP contracts with a fake API. `tools/tests/test_review_sessions.py` exercises scoped live servers and Chrome. `shoot_skins.mjs` takes the verified local URL as its first argument, followed by optional skin names.

## Edit Replay

The existing player poll observes a newly finished short or a full-length delivery. A separate read-only worker verifies the current approval, receipt, sound inputs and master. It samples the file with local FFmpeg and OpenCV, builds a short 60 fps montage from the project's own beats, then streams the original file through the scoped range handler. The cursor animation and code are simulated. It keeps one preview in memory per player and removes temporary media after encoding. No output is added to the project or final.

Once the tab is free the replay opens over it. The normal review position is preserved. **Edit Replay** or **Shift+R** opens on an empty timeline for retakes. Add `?replay` or `&replay` to an existing player link for this mode. Use **F**, **Space**, **R** and **Esc** for fullscreen, playback, reset and return. The first-open show remains available with **Shift+P**. Use `?noshow` to suppress both automatic openings. Set `CLAUDE_EDIT_REPLAY=0` before launch to disable replay routes. A running server needs the new handler on its next launch.

The older baked-look exception only allows manual playback of a verified byte-identical picture if the intermediate cue WAV alone is absent. Revision changes invalidate cached links. A failed replay never retries approval or the final. See the [operator guide](../../.claude/skills/claude-edit/application.md#edit-replay).

Run `python -B tools/beat_review_v2/test_replay.py` for isolated eligibility, invalidation, byte integrity, media range and project scoping checks. Run `python -B tools/beat_review_v2/test_server.py` for the review contracts.

The intro sound is a mix from the [bundled effects](../../docs/v3/shorts-sfx.md). The animation represents the completed edit. The cursors, layer activity and code are simulated.
