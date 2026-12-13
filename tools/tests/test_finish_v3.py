"""The delivery master keeps every sample and the encoded picture on the same clock."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import finish
import sound_audition as audition


def audio_bytes(path):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0",
                           "-f", "f32le", "-"], check=True, capture_output=True).stdout


@pytest.mark.parametrize("dynamic", [True, False], ids=["peak-limited", "linear"])
def test_master_preserves_pcm_and_video_with_an_exact_226_frame_clock(tmp_path, dynamic):
    raw, master, reference = (tmp_path / name for name in ("raw.mov", "master.mp4", "prior.mp4"))
    # A tall, narrow transient forces dynamic limiting. A slow, small level change
    # exercises the linear path. The duration is neither whole milliseconds nor tenths.
    amp = r"(0.055+0.75*exp(-pow((t-1.5)/0.005\,2)))" if dynamic else "(0.06+0.015*sin(2*PI*t/7))"
    audition.ff("-f", "lavfi", "-i", "testsrc2=size=96x160:rate=30:duration=7.533333",
                "-f", "lavfi", "-i", f"aevalsrc={amp}*sin(2*PI*497*t):s=48000:d=7.533333",
                "-ac", 2, "-c:v", "libx264", "-threads", 1, "-preset", "ultrafast", "-c:a", "pcm_s24le", raw)
    m = finish.loudnorm(raw, master)
    prior = (f"loudnorm=I=-14:TP=-2.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
             f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    audition.ff("-i", raw, "-c:v", "copy", "-af", prior, "-ar", 48000, "-c:a", "aac", "-b:a", "256k",
                "-movflags", "+faststart", reference)
    video = audition.video_fingerprint(master)
    assert video["packets"] == 226 and video == audition.video_fingerprint(raw)
    assert audio_bytes(master) == audio_bytes(reference)
    timing = finish.check_timing(master)
    assert timing["start_samples"] == 0
    assert timing["duration_samples"] == timing["end_samples"] == 226 * 1600
    levels = audition.measures(master)
    assert abs(levels["integrated_lufs"] + 14) <= 1 and levels["true_peak_dbtp"] <= -1.5


def test_diagnostic_detects_a_stretched_packet_without_writing(tmp_path):
    path = tmp_path / "old.m4a"
    audition.ff("-f", "lavfi", "-i", "sine=duration=2:r=48000", "-af",
                r"asetpts=N+3200*gte(N\,48000)", "-c:a", "aac", path)
    original = path.read_bytes()
    proc = subprocess.run([sys.executable, "-B", TOOLS / "finish.py", "--check-timing", path],
                          capture_output=True, text=True)
    assert proc.returncode == 1 and "irregular AAC packet" in proc.stderr
    assert path.read_bytes() == original and list(tmp_path.iterdir()) == [path]


def test_diagnostic_accepts_the_last_partial_packet(tmp_path):
    path = tmp_path / "test.m4a"
    audition.ff("-f", "lavfi", "-i", "sine=duration=1.1:r=48000", "-c:a", "aac", path)
    report = subprocess.run([sys.executable, "-B", TOOLS / "finish.py", "--check-timing", path],
                            capture_output=True, text=True, check=True)
    assert json.loads(report.stdout)["end_samples"] == 52800
    assert audition.verify_audio(path, 1.1) == 52800
    with pytest.raises(ValueError, match="audio samples"):
        audition.verify_audio(path, 1.101)
