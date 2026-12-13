# Beat review player

For a revision round, [add named highlights to the current picture](../../docs/v3/highlights.md). They show up as bars on the timeline and links in the beat list. Use **Play changes** to watch only those ranges.

Start the server in the checkout that owns the edit. Substitute the project ID and use the complete URL printed by the server.

```powershell
python -B tools/beat_review_v2/server.py work/<id>/v2/editorial
```

For Sky or Blueprint, replace `editorial` with the look folder. For long form, append `?skin=wide` to the verified URL. The project and picture are visible in the page header. To retrieve an existing link, run `python -B tools/review_server.py status player work/<id>/v2/editorial`. See [review sessions](../../docs/v3/review-servers.md) for reconnection and troubleshooting.

The page shares the handler from `tools/beat_review/server.py`. V2 has its own theme, approval controls, opening show and sound behavior. Preserve these when applying a fix to both front ends. Keep browser requests relative to the current project URL.

`test_server.py` checks the underlying HTTP contracts with a fake API. `tools/tests/test_review_sessions.py` exercises scoped live servers and Chrome. `shoot_skins.mjs` takes the verified local URL as its first argument, followed by optional skin names.
