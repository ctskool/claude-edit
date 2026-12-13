# Compare two edits locally

Use this when you have two or more versions of the same 1080p shot or sequence. Each group needs the same frame count, duration and orientation, and every file needs audio. Landscape and portrait comparisons can coexist as separate groups.

Save a JSON file such as `work/example/pair.json`. File paths inside it are relative to the editor checkout.

```json
[
  {
    "name": "Opening",
    "question": "Which opening reads faster?",
    "desc": "Switch at the same frame to compare the two versions.",
    "clips": [
      {"file": "work/example/first.mp4", "title": "Wide", "detail": "The full scene"},
      {"file": "work/example/second.mp4", "title": "Close", "detail": "The subject first"}
    ]
  }
]
```

After `npm ci`, run the following from the checkout with FFmpeg and FFprobe available.

```sh
python tools/compare/build.py work/example/pair.json --out out/opening-check
```

Open `out/opening-check/index.html` locally. Space plays or pauses. A and B switch clips. The left and right arrows step by frame. Add `"regions": [["First line", 0, 2]]` to a group for a named loop in seconds. Include `"fx"` with a local M4A path in every option to hear an alternate track.

Choose a new folder under `out/` for each comparison. The folder contains complete media copies, the local player, labels, font notices and a manifest. Keep it private unless all included material can be shared. This tool does not record approvals or change a project.
