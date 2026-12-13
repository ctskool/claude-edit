## Mark changes for review

When the user wants to check revisions quickly, add named highlights after publishing the revised picture to the player. Use the active style directory from `python -B tools/project.py status <id> --json` as `$P`. Get frame numbers from the actual reviewed cut. For a long video use its `work/<id>/v2/editorial` player directory. A highlight is a navigation aid. Notes, open issues and approval still follow the ordinary review process.

```powershell
python -B tools/beat_review/review_marks.py "$P" --mark 90 135 "New opening" --mark 240 300 "Wider shot" --focus 255
```

Frames start at zero. Each end is exclusive. Use the full `--picture <sha256>` to require a specific picture. Pass all ranges together, since each write replaces that picture's previous highlights. For a quick overview of complete revised beats use `--changed-beats` instead of `--mark`. Use `--clear` to hide the current highlights.

The page picks up changes on its next poll. Click a bar or use `[` and `]` to jump. **Play changes** plays just the marked ranges. A different movie gets its own sheet.
