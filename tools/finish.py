"""Finish a rendered style: loudness-normalise for social and make a review contact sheet.

Usage: python finish.py <render.mp4> <out.mp4> [--sheet sheet.jpg]
       python finish.py --check-timing <existing.mp4>
Two-pass EBU R128 to -14 LUFS / -2.5 dBTP limiter (-2.0 landed at -1.4 dBTP after AAC on 1112-ps2, 2026-11-12; the gate is -1.5) (Instagram/TikTok/Shorts target); video stream is copied untouched.
"""
import argparse
import json
import os
import subprocess
import sys

# CLAUDE_EDIT_DELIVER_DEDUP, read once: the measuring pass reads only the audio (-vn). The old pass also decoded every video frame
# into a null output, which loudnorm never sees, so the measurement and the file it leads to are the same. =0 is the old command.
# On by default only on Windows, where it was measured (2026-11-29); elsewhere it is off unless the variable is 1.
AUDIO_ONLY_MEASURE = os.environ.get("CLAUDE_EDIT_DELIVER_DEDUP", "1" if sys.platform == "win32" else "0") != "0"


# Dynamic loudnorm can stretch one packet at the short block before its lookahead tail.
# Keep the start offset and count actual 48 kHz output samples for both editor paths.
SAMPLE_CLOCK = "aresample=48000,asettb=1/48000,asetpts=STARTPTS+N"


def loudnorm(src, dst, *, picture=None):
    """Master once. An optional silent picture can accompany a PCM mix directly."""
    probe = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, *(["-vn"] if AUDIO_ONLY_MEASURE else []), "-af", "loudnorm=I=-14:TP=-2.5:LRA=11:print_format=json",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(probe[probe.rindex("{"):probe.rindex("}") + 1])
    af = (f"loudnorm=I=-14:TP=-2.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    af += "," + SAMPLE_CLOCK
    # A millisecond MP4 edit list rounds a 30 fps cut to the wrong number of samples.
    clock = ["-movie_timescale", "48000"] if str(dst).lower().endswith((".mp4", ".m4a", ".mov", ".m4v")) else []
    images = ["-i", picture, "-map", "1:v:0", "-map", "0:a:0"] if picture is not None else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, *images, "-c:v", "copy", "-af", af, "-ar", "48000", "-c:a", "aac",
                    "-b:a", "256k", "-movflags", "+faststart", *clock, dst], check=True)
    return m


def check_timing(src):
    """Read-only diagnostic for this editor's 48 kHz AAC-LC masters, including older outputs."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                            "stream=codec_name,profile,time_base,start_pts,duration_ts:packet=pts,duration",
                            "-of", "json", src], check=True, capture_output=True)
    data = json.loads(probe.stdout)
    streams, packets = data.get("streams", []), data.get("packets", [])
    if not streams or not packets:
        raise ValueError("no audio packets")
    s = streams[0]
    if (s.get("codec_name"), s.get("profile"), s.get("time_base")) != ("aac", "LC", "1/48000"):
        raise ValueError("expected a 48 kHz AAC-LC master")
    # The first packet can include encoder priming. Only the last can be shortened by
    # the edit list. Checking PTS against *duration* alone misses a stretched packet.
    for i, (a, b) in enumerate(zip(packets, packets[1:])):
        if a.get("duration") != 1024 or "pts" not in a or b.get("pts") != a["pts"] + 1024:
            raise ValueError(f"irregular AAC packet {i} at PTS {a.get('pts')}, "
                             f"duration {a.get('duration')}, next PTS {b.get('pts')} (expected 1024 samples)")
    last = packets[-1]
    if "pts" not in last or not 0 < last.get("duration", 0) <= 1024:
        raise ValueError("invalid final AAC packet")
    return {"packets": len(packets), "sample_rate": 48000, "start_samples": s.get("start_pts"),
            "duration_samples": s.get("duration_ts"), "end_samples": last["pts"] + last["duration"]}


def picture_clock(src, frames, fps):
    """Verify the AAC packets and the MP4 edit list against the same picture clock."""
    clock = check_timing(src)
    samples = round(frames * 48000 / fps)
    if (clock["start_samples"] != 0 or clock["duration_samples"] != samples
            or clock["end_samples"] != samples):
        raise ValueError(f"voice must cover the picture from sample 0 to {samples}, got {clock}. "
                         "Check the cut and refresh the length-matched voice track.")
    return clock


def sheet(src, dst, fps=2, cols=8):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf",
                    f"fps={fps},scale=216:-2,drawtext=text='%{{pts\\:hms}}':x=4:y=4:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.6,"
                    f"tile={cols}x12", "-frames:v", "1", dst], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst", nargs="?")
    ap.add_argument("--sheet")
    ap.add_argument("--check-timing", action="store_true", help="inspect an existing 48 kHz AAC master without writing")
    a = ap.parse_args()
    if a.check_timing:
        if a.dst or a.sheet:
            ap.error("--check-timing takes just the existing master")
        try:
            print(json.dumps(check_timing(a.src)))
        except (ValueError, subprocess.CalledProcessError) as e:
            ap.exit(1, f"FAIL {e}\n")
        ap.exit()
    if not a.dst:
        ap.error("a destination is required to master audio")
    m = loudnorm(a.src, a.dst)
    print(f"input {m['input_i']} LUFS / {m['input_tp']} dBTP -> -14 LUFS")
    if a.sheet:
        sheet(a.dst, a.sheet)
