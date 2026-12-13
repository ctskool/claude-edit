# Disposable review tests

The tests build disposable projects. Only numeric cut boundaries, generic beat identifiers and expected hashes are stored here. No source footage is required.

- `beat_fixture.py` reads the 56 cut times from the committed `ivory-metadata.json` render evidence. The lock tests compare all 56 beat boundaries across 3,214 frames with a separate historical manifest, `ivory-beats.json`. Real Chrome plays moving H.264 test patterns, and FFmpeg decodes the shown frame and its four neighbors by frame number.
- `ivory_fixture.py` populates a copy of the current Ivory kit. It contains 28 scene groups, 156 caption intervals, 11 carried states and a repeated scene window. The source tests rebuild that project after one deliberate edit at a time. The output tests render a moving gradient and a test tone, then corrupt a separate copy of the render store.
- `ivory-review-keys.json` records the review profile, composition, lock and per-beat input keys of the synthetic legacy builder. That test hashes stable media placeholders. Its fixed engine identifier is SHA-256 of `Ivory input key regression fixture, version 1`. Investigate the affected beats before accepting an intentional change to the builder or key format.

## Running the checks

From the repo root, use the local Python and Node installations, FFmpeg, FFprobe and the repo's pinned HyperFrames. The browser player tests also need Chrome and Python Playwright.

```powershell
python -B tools/tests/test_beat_player.py --quick
python -B tools/tests/test_beat_player.py
python -B tools/tests/test_beat_ownership.py
python -B tools/tests/test_beat_check.py --quick
python -B tools/tests/test_beat_check.py
python -B tools/tests/test_review2_regressions.py SourceGrid
python -B tools/tests/test_geometry.py --browser --fixture BrowserMeasurements RealFixture.test_real_project_read_only
```

For the nine render faults, run `python -B tools/tests/test_beat_check.py --render` or opt in for one pytest process. This takes several minutes and uses the local render queue.

```powershell
python -B -c "import os,pytest; os.environ['CLAUDE_EDIT_TEST_RENDER']='1'; raise SystemExit(pytest.main(['-q','tools/tests/test_beat_check.py::OutputFaults']))"
```

An explicit `--report=<path>` on `test_beat_check.py` writes a separate results file. It refuses to overwrite an existing one.
