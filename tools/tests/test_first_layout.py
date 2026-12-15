"""The full episode check must retain its sample coverage and color decisions."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from threading import Event
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import layout_gate as gate


def report(times):
    return {"browserSkipped": False, "runtime": {"findings": []}, "layout": {
        "samples": list(times), "truncated": False, "findings": [{"code": "text_box_overflow"}]}}


@pytest.mark.parametrize("corrupt", ["missing", "truncated", "skipped", "invalid", "empty", "failure"])
def test_incomplete_fast_check_retries_regular_cli(tmp_path, monkeypatch, corrupt):
    times = list(range(100))
    calls = []
    monkeypatch.delenv("CLAUDE_EDIT_FAST_LAYOUT", raising=False)

    def run(cmd, **kw):
        calls.append(cmd)
        row = report(times)
        if "--import" in cmd:
            if corrupt == "missing":
                row["layout"]["samples"].pop()
            if corrupt == "truncated":
                row["layout"]["truncated"] = True
            if corrupt == "skipped":
                row["browserSkipped"] = True
            if corrupt == "invalid":
                row["runtime"]["findings"] = None
            if corrupt == "empty":
                row = {}
            if corrupt == "failure":
                return subprocess.CompletedProcess(cmd, 2, b"", b"failed")
        # An actual reported defect must survive a nonzero CLI exit.
        return subprocess.CompletedProcess(cmd, 1, json.dumps(row).encode(), b"")

    monkeypatch.setattr(gate.subprocess, "run", run)
    assert gate.run_check(tmp_path, times, 102) == report(times)
    assert len(calls) == 2 and "--import" in calls[0] and "--import" not in calls[1]
    assert calls[0][3:] == calls[1][1:]


def test_no_complete_scan_is_never_a_pass(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_EDIT_FAST_LAYOUT", "0")
    assert not gate.fast_layout(range(3000))
    monkeypatch.setattr(gate.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 0, b"{}", b""))
    with pytest.raises(SystemExit, match="complete report"):
        gate.run_check(tmp_path, [0, 1], 2)


@pytest.mark.parametrize("mode", ["failed", "malformed", "missing", "partial", "always"])
def test_retry_measures_the_full_audit_without_stale_rows(monkeypatch, tmp_path, mode):
    monkeypatch.delenv("CLAUDE_EDIT_FAST_LAYOUT", raising=False)
    monkeypatch.delenv("CLAUDE_EDIT_BATCH_MEASURE", raising=False)
    target = tmp_path / "_layout_audit.json"
    expected = {"samples": 2, "errors": [], "failed_requests": [], "findings": [{"host": "late"}]}
    target.write_text(json.dumps(dict(expected, findings=[])))
    attempts = []

    def run(command, env, **kw):
        attempts.append(env.get("CLAUDE_EDIT_BATCH_MEASURE"))
        assert not target.exists()
        assert json.loads(Path(command[-1]).read_bytes())["times"] == [1, 2]
        if attempts[-1] == "0" and mode != "always":
            target.write_text(json.dumps(expected))
        elif mode == "partial":
            target.write_text(json.dumps(dict(expected, samples=1)))
        elif mode == "malformed":
            target.write_text("{")
        elif mode == "failed":
            return subprocess.CompletedProcess(command, 2, b"", b"error")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(gate.subprocess, "run", run)
    if mode == "always":
        with pytest.raises(SystemExit, match="incomplete scan"):
            gate.run_audit(tmp_path, [1, 2])
    else:
        assert gate.run_audit(tmp_path, [1, 2]) == expected
    assert attempts == [None, "0"]


def test_parallel_checks_use_independent_copies_and_preserve_findings(monkeypatch, tmp_path):
    source = tmp_path / "index.html"
    source.write_bytes(b"test")
    started, finished = Event(), Event()
    seen = []

    def check(folder, times, end, start):
        assert folder == tmp_path and started.wait(5)
        source.write_bytes(b"changed in main copy")
        finished.set()
        return report(times)

    def audit(folder, times):
        assert folder != tmp_path and (folder / "index.html").read_bytes() == b"test"
        seen.append(folder)
        started.set()
        assert finished.wait(5) and (folder / "index.html").read_bytes() == b"test"
        (folder / "_layout_audit.json").write_bytes(b"archived")
        (folder / "_layout_audit.job.json").write_bytes(b"temporary job")
        return {"findings": [{"code": "text_cut"}]}

    monkeypatch.setattr(gate, "run_audit", audit)
    monkeypatch.setattr(gate, "run_check", check)
    full, extra = gate.parallel_checks(tmp_path, [0, 1], 2, keep=True)
    assert full == report([0, 1]) and extra["findings"][0]["code"] == "text_cut"
    assert not seen[0].exists() and (tmp_path / "_layout_audit.json").read_bytes() == b"archived"
    assert json.loads((tmp_path / "_layout_audit.job.json").read_bytes()) == {
        "project": str(tmp_path), "times": [0, 1], "out": str(tmp_path / "_layout_audit.json")}


def test_sequential_audit_under_memory_pressure(monkeypatch):
    monkeypatch.setattr(gate.os, "cpu_count", lambda: 12)
    monkeypatch.setattr(gate.subprocess, "check_output", lambda *a, **kw: b"unknown")
    assert not gate.room_for_audit()
    monkeypatch.setattr(gate.subprocess, "check_output", lambda *a, **kw: str(2 * 1024**3).encode())
    assert not gate.room_for_audit()
    monkeypatch.setattr(gate.subprocess, "check_output", lambda *a, **kw: str(8 * 1024**3).encode())
    assert gate.room_for_audit()
    monkeypatch.setattr(gate.os, "cpu_count", lambda: 2)
    assert not gate.room_for_audit()


@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "node_modules/hyperframes").is_dir(),
                    reason="pinned HyperFrames installation")
def test_grouped_browser_samples_use_each_exact_seek_and_wait():
    code = """
    import {runInThisContext} from 'node:vm';
    import {strict as assert} from 'node:assert';
    import {measureRows} from './tools/beat_render/measure.mjs';

    async function example(batched) {
      const log = [];
      let calls = 0, disposed = 0;
      globalThis.window = {
        __player: {renderSeek(t,opts){log.push(['seek',t,opts]);}},
        async __hfWaitForSeekCompletion(options){
          await Promise.resolve();
          log.push(['wait',options]);
        }
      };
      const page={
        async evaluateHandle(source){
          const functions=runInThisContext(source);
          return {...functions,dispose(){disposed++}};
        },
        async evaluate(fn,...args){calls++;return fn(...args)}
      };
      const times=Array.from({length:50},(_,i)=>i/30);
      const sample=async (time,opts,seek,read)=>{
        await seek(time);
        return read('check',time);
      };
      const check=t=>t*2;
      process.env.CLAUDE_EDIT_BATCH_MEASURE=batched?'1':'0';
      const reads=await measureRows(page,times,{},sample,{check});
      assert.equal(disposed,batched?1:0);
      assert.equal(calls,batched?3:150);
      assert.equal(log.length,100);
      return {log,reads};
    }
    assert.deepEqual(await example(true),await example(false));
    """
    subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, check=True, timeout=60)


def png(cicp=False):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
    if cicp:
        data += chunk(b"cICP", bytes([9, 16, 0, 1]))
    return data + chunk(b"IDAT", zlib.compress(bytes(13 * 4))) + chunk(b"IEND", b"")


@pytest.mark.skipif(not importlib.util.find_spec("av"), reason="optional PyAV batch reader")
def test_embedded_local_and_unknown_colors(tmp_path):
    import layout_color
    file = tmp_path / "one.png"
    file.write_bytes(png())
    uri = "data:image/png;base64," + base64.b64encode(png()).decode()
    tags = layout_color.color(str(file))
    assert tags is not False and tags == layout_color.color(uri)
    file.write_bytes(png(cicp=True))
    assert layout_color.color(str(file)) is False
    assert layout_color.color("data:image/png;base64,!!!") is False
    assert layout_color.color(str(tmp_path / "missing.mov")) is False


@pytest.mark.parametrize("trc", ["smpte2084", "arib-std-b67", "bt709"])
@pytest.mark.skipif(not importlib.util.find_spec("av") or not shutil.which("ffmpeg"), reason="FFmpeg and PyAV")
def test_hdr_transfer_matches_ffprobe(tmp_path, trc):
    import layout_color
    file = tmp_path / "sample.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x96:duration=0.1",
                    "-vf", f"setparams=range=tv:color_primaries=bt2020:color_trc={trc}:colorspace=bt2020nc",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(file)], check=True)
    data = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(file)]))
    stream = data["streams"][0]
    assert stream["color_transfer"] == trc
    assert layout_color.color(str(file)) == {"colorSpace": stream["color_space"],
                                             "colorTransfer": trc, "colorPrimaries": stream["color_primaries"]}


@pytest.mark.skipif(not shutil.which("node"), reason="Node required")
def test_unknown_dependency_and_untrusted_file_are_left_to_stock_reader(tmp_path):
    deps = tmp_path / "module"
    deps.mkdir()
    (deps / "package.json").write_text('{"version":"older"}')
    outside = tmp_path / "outside.png"
    outside.write_bytes(png())
    code = """
    import {qualified,colors} from './templates/charcoal/build_kit/layout_fast.mjs';
    import {strict as assert} from 'node:assert';
    import fs from 'node:fs';
    const [folder,other]=process.argv.slice(1);
    assert.equal(qualified(folder,true),null);
    assert.equal(colors(folder,[other,'https://example.invalid/test.png']).size,0);
    fs.writeFileSync(folder+'/package.json','{"version":"0.9.13"}');
    fs.mkdirSync(folder+'/dist');
    fs.writeFileSync(folder+'/dist/chunk-N2SXD5EG.js','changed');
    assert.equal(qualified(folder,true),null);
    """
    subprocess.run(["node", "--input-type=module", "-e", code, str(deps), str(outside)],
                   env=dict(os.environ, CLAUDE_EDIT_LAYOUT_PYTHON=sys.executable), cwd=ROOT, check=True)
