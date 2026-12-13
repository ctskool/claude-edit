# Sharing a local review

Start from the checkout that owns the edit. Use the appropriate command and keep its terminal session alive. Replace `<id>` with the project ID.

| Stage | Command |
| --- | --- |
| Cut | `python -B tools/cut_review/server.py work/<id>/raw` |
| Shorts in the kit | `python -B tools/beat_review_v2/server.py work/<id>/v2/editorial` |
| Sky or Blueprint | `python -B tools/beat_review_v2/server.py work/<id>/v2/<look>` |
| Long form after loading the player | `python -B tools/beat_review_v2/server.py work/<id>/v2/editorial` and append `?skin=wide` |

Share the complete URL. It starts with `http://127.0.0.1:<port>/review/<id>/<session>/`. Keep the final slash and append any options after it. A naked port, an old tab and a URL copied from another project cannot reach this player.

## Reconnecting

The project status tool includes live links. To verify just one stage, run the corresponding lookup.

```powershell
python -B tools/review_server.py status cut work/<id>/raw
python -B tools/review_server.py status player work/<id>/v2/editorial
```

The lookup returns a JSON object with `url` and exit 0 after a live identity check, or exit 1 when there is no verified link. It reads local records and probes only `127.0.0.1`. It neither starts the editor nor requests a preview.

- Launching the same folder and options twice returns its verified URL. The second command exits. Keep the original session running.
- Leave `PORT` unset for automatic selection. Pass `--port 0` to override a fixed environment value. An occupied explicit port fails before draft preparation. No other process is stopped.
- Stop the owning terminal after review. For a cut, wait for any approved render to finish first. OS ownership is released automatically when the process exits. An orphaned lock file does not own the session.
- If a new machine cut replaces the EDL, stop the old cut session and launch a fresh one. The page refuses saves against changed inputs. The new session carries forward previous trims using the existing cut reconciliation logic.
- The cut and player can run side by side. Each run has one player owner across looks because its history and current picture share a store.

## What an action applies to

A cut save sends the current revision `v` from `GET state`. The browser queues edits in order. `POST save` and `POST approve` reject an old revision with HTTP 409. The page reports a conflict instead of silently overwriting another tab. The approval sends the same keeps the viewer heard. A click in chat still requires an explicit user decision before any approval is recorded.

Player decisions check the loaded picture, the sound sheet when relevant, and the approval button that the user actually clicked. For example, two simultaneous clicks on **Approve picture** cannot become an approval of a silent final. The existing click-origin and open-note checks still apply. Continue to honor the user's choice of picture and sound independently.

Each submitted player note has a stable `request_id`. A retry returns its existing note, including its current closed or dropped state. Reusing that ID for different content is refused. Two intentionally separate notes can say the same thing. Older callers can omit the field. Unsent notes remain in the original browser's local storage on that origin. When disconnected, keep that tab open and check for **Saved** before closing. A different port has separate browser storage.

`work/<id>/.review-servers/` contains machine-local session metadata and locks. Do not transfer it with an edit. All HTTP routes, including media, are relative to the verified URL. For direct integrations use the status tool or `tools.review_server.active_review(kind, directory)`. An expired URL returns HTTP 410. The server consumes rejected uploads up to 1 MiB for at most one second so Windows can deliver the error even when the body arrives in chunks.
