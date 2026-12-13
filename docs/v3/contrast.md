# Text contrast in a look variant

When a palette changes, use this optional check on the built kit page before spending time on a render. It reads the page and beat lock locally in an offline browser. It needs a locally installed Chrome or Edge, the existing project packages and the portrait kit timeline. It writes no project files.

```powershell
node tools/beat_check/contrast.mjs work/<id>/v2/editorial
node tools/beat_check/contrast.mjs work/<id>/v2/editorial --frames 982,1490 --json
```

The default scan samples two moments per beat. Use zero-based frame numbers to revisit a specific shot. The result names each label and the solid element beneath it, even if that element is a sibling. Inspect each finding in the source CSS and in the actual picture. A fixed fill on a project-only class may need a look variable such as `var(--bd)`. Preserve intentional brand colors.

## What a result means

The check flags very low contrast below 2 to 1 using the computed text and background colors. It samples three points across each line and compares the adjacent frames. It scores only stable text with a consistent opaque plate. Footage, gradients, masks, partial opacity, overlays and motion can leave samples uncertain. The browser does not decode video. Check these areas and any newly introduced text visually.

`checked` and `uncertain` count text samples. Repeated findings on the same label share a list of frames. Zero findings covers only the tested samples. This is an advisory check with no approval step. A completed scan exits 0, including when it flags a label. An unavailable scan exits 2 and reports the problem.
