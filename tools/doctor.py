"""Check a claude-edit installation without installing, downloading, or rendering."""
import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True

try:
    from .paths import project_root, runtime_python
except ImportError:
    from paths import project_root, runtime_python

MIN_PYTHON = (3, 10)
MIN_NODE = 22
HF_PIN = "0.9.13"  # tools/beat_render/{run.py,hf.mjs}
GIB = 1024 ** 3
# Derived from imports throughout tools/, including imports inside functions.
# Optional means the normal split edit can run without that feature after audit edits.
PACKAGES = {
    "numpy": ("numpy", False),
    "scipy": ("scipy", False),  # alignment to the preferred OBS main recording
    "PIL": ("Pillow", False),
    "cv2": ("opencv-python", False),
    "playwright": ("playwright", False),
    "faster_whisper": ("faster-whisper", False),
    "av": ("faster-whisper", False),  # installed with faster-whisper; look_partial.py joins drawn parts with it
    "ctranslate2": ("faster-whisper", False),  # installed with faster-whisper; asr.py counts CUDA devices with it
    "torch": ("torch", True),
    "transformers": ('"transformers>=5.13,<6"', True),
    "soundfile": ("soundfile", True),
    "psutil": ("psutil", True),  # keeps a render off the Windows efficiency cores and stops one cleanly; only rendering ahead (long_warm.py) needs it, and on Windows note_drafts.py lowers its priority with it
    "pytest": ("pytest", True),  # only tools/tests needs it; no edit does
    "demucs": ("-e _ext/demucs-lib", True),
    "earshot": ("-e _ext/earshot", True),
}
IMPORT_PROBES = {
    "scipy": "from scipy.signal import correlate",
    "PIL": "from PIL import Image, ImageDraw, ImageFont",
    "playwright": "from playwright.sync_api import sync_playwright",
    "faster_whisper": "from faster_whisper import WhisperModel",
    "transformers": "from transformers import AutoModelForTokenClassification, AutoProcessor",
    "demucs": "from demucs.hf import get_hf_model; from demucs.apply import apply_model",
    "earshot": "from earshot.forge import bank",
}
FIX = {
    "python": ("winget install --exact --id Python.Python.3.12", "brew install python@3.12"),
    "node": ("winget install --exact --id OpenJS.NodeJS.LTS", "brew install node"),
    "ffmpeg": ("winget install --exact --id Gyan.FFmpeg", "brew install ffmpeg-full && brew unlink ffmpeg; brew link --force ffmpeg-full"),
    "browser": ("winget install --exact --id Google.Chrome", "brew install --cask google-chrome"),
    "disk": ('Start-Process "ms-settings:storagesense"', 'open "x-apple.systempreferences:com.apple.settings.Storage"'),
}


@dataclass
class Check:
    status: str
    name: str
    detail: str
    windows: str
    macos: str
    hint: str = ""


def result(status, name, detail, commands, hint=""):
    return Check(status, name, detail, commands[0], commands[1], hint)


def same(command):
    return command, command


def run(command, root, timeout=20):
    """No shell; bound every probe, and never write Python bytecode."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1")
    try:
        p = subprocess.run([str(x) for x in command], cwd=root, env=env,
                           capture_output=True, text=True, errors="replace", timeout=timeout)
        return p.returncode, (p.stdout + "\n" + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def npm_command(name, *args):
    """Use npm's JS entry on Windows, avoiding shell quoting and .cmd launch issues."""
    exe = shutil.which(name)
    if not exe:
        return None
    if Path(exe).suffix.lower() in (".cmd", ".bat"):
        script = Path(exe).parent / "node_modules" / "npm" / "bin" / (name + "-cli.js")
        node = shutil.which("node")
        return [node, str(script), *args] if node and script.is_file() else None
    return [exe, *args]


def inventory(root):
    """Read imports, excluding stdlib, relative imports and modules shipped in tools/."""
    files = sorted((root / "tools").rglob("*.py"))
    # Modules the repo ships elsewhere (the build kit's new_project.py, for one) are local too.
    local = {p.stem for p in files} | {p.stem for p in (root / "templates").rglob("*.py")} | {"tools", "model"}
    local |= {p.name for p in (root / "tools").iterdir() if p.is_dir()}
    found, errors = {}, []
    for path in files:
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        except (OSError, SyntaxError, UnicodeError) as e:
            errors.append(str(e))
            continue
        for item in ast.walk(tree):
            names = []
            if isinstance(item, ast.Import):
                names = [a.name.split(".")[0] for a in item.names]
            elif isinstance(item, ast.ImportFrom) and not item.level and item.module:
                names = [item.module.split(".")[0]]
            for name in names:
                if name not in sys.stdlib_module_names and name not in local:
                    found.setdefault(name, []).append(f"{path.relative_to(root)}:{item.lineno}")
    return found, errors


def check_python(version=None):
    version = sys.version_info[:3] if version is None else version
    ok = tuple(version[:2]) >= MIN_PYTHON
    return result("PASS" if ok else "FAIL", "Python", ".".join(map(str, version)) + "; need 3.10+",
                  FIX["python"], "Use the same active virtual environment for pip, doctor and Claude Code.")


def check_packages(root):
    found, errors = inventory(root)
    rows = [result("FAIL" if errors else "PASS", "import inventory",
                   "; ".join(errors) if errors else f"read all tools/**/*.py; {len(found)} external imports",
                   same("python -m compileall -q tools"), "A parse/read failure must be repaired before trusting this inventory.")]
    # The fixed map also checks packages if a student received only the core tools.
    for name in sorted(set(PACKAGES) | set(found)):
        if name not in PACKAGES:
            rows.append(result("FAIL", "package " + name, "unmapped external import: " + ", ".join(found[name]),
                               same("python -m pip install -r requirements.txt"),
                               "Identify the owning distribution and update the doctor map and requirements; do not guess a PyPI name."))
            continue
        package, optional = PACKAGES[name]
        code = IMPORT_PROBES.get(name, "import " + name)
        if name in ("demucs", "earshot"):
            folder = "demucs-lib" if name == "demucs" else "earshot"
            code = "import sys; sys.path.insert(0, " + repr(str(root / "_ext" / folder)) + "); " + code
        role = ("matte" if name in ("torch", "transformers", "demucs") else
                "earshot" if name in ("soundfile", "earshot") else None)
        interpreter = runtime_python(root, role) if role else sys.executable
        # Loading the model classes can exceed 20 s on a cold Windows machine, even entirely offline.
        rc, out = run([interpreter, "-B", "-c", code], root, timeout=60 if name == "transformers" else 20)
        if rc and "timed out after" in out:
            rows.append(result("WARN" if optional else "FAIL", "package " + name, out[-400:],
                               same("python -B tools/doctor.py"),
                               "The import timed out. Retry with the machine idle before changing packages."))
            continue
        rows.append(result("PASS" if rc == 0 else "WARN" if optional else "FAIL", "package " + name,
                           f"import works ({interpreter})" if rc == 0 else out[-400:], same("python -m pip install " + package),
                           ("Optional: alignment/popout (torch/transformers), reference stems (demucs.hf), or sound-bank development (soundfile/earshot). "
                            "The Demucs checkout must expose demucs.hf; installing arbitrary PyPI demucs is insufficient.") if optional else ""))
    return rows


TRANSCRIPTION_PROBE = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from asr import cuda_dll_dirs
cuda_dll_dirs()
import ctranslate2
import numpy as np
from faster_whisper import WhisperModel
if sys.argv[2] == "cuda":
    try:
        types = ctranslate2.get_supported_compute_types("cuda")
        if "float16" not in types:
            raise RuntimeError("CUDA float16 unavailable")
        m = WhisperModel("large-v3", device="cuda", compute_type="float16", local_files_only=True)
        list(m.transcribe(np.zeros(16000, dtype=np.float32))[0])
        print(json.dumps({"status": "PASS", "detail": "large-v3 CUDA float16: cached model encoded one second of silence"}))
    except Exception as e:
        print(json.dumps({"status": "WARN", "detail": str(e)[:240]}))
    sys.exit(0)
try:
    types = ctranslate2.get_supported_compute_types("cpu")
    if "int8" not in types:
        raise RuntimeError("CPU int8 unavailable")
    try:
        m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", local_files_only=True)
        list(m.transcribe(np.zeros(16000, dtype=np.float32))[0])
        detail = "CPU large-v3-turbo int8 encoded silence"
    except Exception as e:
        detail = "CPU int8 runtime available; cached turbo model not verified: " + str(e)[:180]
    print(json.dumps({"status": "WARN", "detail": detail}))
except Exception as e:
    print(json.dumps({"status": "FAIL", "detail": "No usable CPU/CUDA runtime: " + str(e)[:240]}))
'''


def transcription_probe(root, mode):
    # Each device gets its own process: a GPU driver fault kills the process outright, and must not take the CPU check with it.
    rc, out = run([sys.executable, "-B", "-c", TRANSCRIPTION_PROBE, str(root / "tools"), mode], root, timeout=60)
    for line in reversed(out.splitlines()):
        try:
            candidate = json.loads(line)
            if isinstance(candidate, dict) and candidate.get("status") in ("PASS", "WARN", "FAIL"):
                return rc, candidate
        except ValueError:
            pass
    return rc, None


def check_transcription(root):
    rc, data = transcription_probe(root, "cuda")
    if rc == 0 and data and data["status"] == "PASS":
        gpu = None
    elif data is None:
        gpu = (f"CUDA large-v3 probe crashed (exit code {rc}); often another app is using the GPU (a video export, a game). "
               "Transcription will fall back to the CPU; rerun this check when the GPU is free")
    else:
        gpu = "CUDA large-v3 not verified: " + data["detail"]
    if gpu is not None:
        rc, cpu_data = transcription_probe(root, "cpu")
        if rc == 0 and cpu_data and cpu_data["status"] == "WARN":
            data = {"status": "WARN", "detail": cpu_data["detail"] + "; much slower (about 20x in testing); " + gpu}
        else:
            detail = cpu_data["detail"] if cpu_data else f"CPU probe did not finish (exit code {rc})"
            data = {"status": "FAIL", "detail": detail + "; " + gpu}
    cpu = 'python -c "from faster_whisper import WhisperModel; WhisperModel(\'large-v3-turbo\', device=\'cpu\', compute_type=\'int8\')"'
    cuda = 'python -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12>=9,<10"'
    if data["status"] == "PASS":
        win_fix = 'python -c "import sys; sys.path.insert(0,\'tools\'); from asr import load_whisper; load_whisper(\'large-v3\')"'
    elif "cublas" in data["detail"].lower() or "cudnn" in data["detail"].lower():
        win_fix = cuda
    elif data["status"] == "FAIL":
        win_fix = "python -m pip install --upgrade faster-whisper"
        cpu = win_fix
    elif "crashed" in data["detail"]:
        win_fix = "Close apps using the GPU (video exports, games), then rerun: python tools/doctor.py"
    else:
        win_fix = cpu
    import importlib.util
    import platform
    if sys.platform == "darwin" and platform.machine() == "arm64":      # an Apple Silicon Mac has its own fast route
        mlx = "python -m pip install mlx-whisper"
        if importlib.util.find_spec("mlx_whisper"):
            return result("PASS", "transcription", "Apple GPU route installed (mlx-whisper); not run here, the first edit loads its model. "
                          "CPU fallback: " + data["detail"], (win_fix, mlx), "tools/asr.py uses it by itself and falls back to the CPU if a call fails. CLAUDE_EDIT_ASR=cpu turns it off.")
        data = dict(data, detail=data["detail"] + "; this Mac can transcribe on its own GPU instead: " + mlx)
        cpu = mlx
    return result(data["status"], "transcription", data["detail"], (win_fix, cpu),
                  "No model downloads here. The normal loader probes large-v3 on CUDA in a throwaway process, then falls back to turbo int8 on CPU "
                  "(also on Apple Silicon), so a GPU driver crash slows a run down instead of stopping it. "
                  "Windows needs cuBLAS 12/cuDNN 9 DLL folders on PATH before lazy first encode: tools/asr.py already adds nvidia/*/bin and torch/lib. "
                  "See reports/transcription-2026-10-30/REPORT.md. GPU cache warmup is documented in INSTALL.md; never treat nvidia-smi alone as proof.")


def check_command(name, root, minimum=None, optional=False):
    command = npm_command(name, "--version") if name in ("npm", "npx") else ([shutil.which(name), "--version"] if shutil.which(name) else None)
    if name in ("ffmpeg", "ffprobe") and command:
        command[-1] = "-version"
    # npm-installed Codex has a .cmd shim; Node runs its JS entry directly.
    if name == "codex" and command and Path(command[0]).suffix.lower() == ".cmd":
        script = Path(command[0]).parent / "node_modules/@openai/codex/bin/codex.js"
        command = [shutil.which("node") or "node", str(script), "--version"]
    rc, out = run(command, root) if command else (1, name + " not found on PATH")
    ok = rc == 0
    if minimum and ok:
        match = re.search(r"v?(\d+)\.", out)
        ok = bool(match and int(match[1]) >= minimum)
    fixes = FIX["node"] if name in ("node", "npm") else FIX.get(name, FIX["ffmpeg"])
    if name == "codex":
        fixes = same("npm install -g @openai/codex")
    if name == "claude":
        fixes = ('irm https://claude.ai/install.ps1 | iex', 'curl -fsSL https://claude.ai/install.sh | bash')
    return result("PASS" if ok else "WARN" if optional else "FAIL", name,
                  (out.splitlines()[0] if out else "no version output") + (f"; need {minimum}+" if minimum else ""), fixes,
                  "Use the local Codex adapter for Codex. Claude Code still needs Codex for the image workflow." if name == "codex" else "")


def check_hyperframes(root):
    fixes = same("npm install --save-dev --save-exact hyperframes@" + HF_PIN)
    command = npm_command("npx", "--no-install", "hyperframes", "--version")
    rc, out = run(command, root) if command else (1, "npx not reachable")
    try:
        version = json.loads((root / "node_modules/hyperframes/package.json").read_text(encoding="utf8"))["version"]
    except (OSError, ValueError, KeyError):
        version = "missing"
    ok = rc == 0 and version == HF_PIN
    return result("PASS" if ok else "FAIL", "HyperFrames", f"local {version}, required {HF_PIN}; npx exit {rc}; {out[:160]}", fixes,
                  "The renderer imports pinned internal APIs. A reachable newer global CLI is insufficient. No render or automatic npx install is attempted.")


def check_node_packages(root):
    code = "for (const p of ['gsap','@fontsource/newsreader','@fontsource/inter','@fontsource/jetbrains-mono']) require.resolve(p+'/package.json');"
    rc, out = run([shutil.which("node") or "node", "-e", code], root)
    runtime = root / "node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js"
    if rc == 0 and not runtime.is_file():
        return result("FAIL", "Node assets", "Missing HyperFrames GSAP 3.15.0 for Charcoal projects", same("npm ci"))
    return result("PASS" if rc == 0 else "FAIL", "Node assets",
                  "GSAP, Charcoal runtime and ivory fonts resolve" if rc == 0 else out[-300:], same("npm ci"))


def browser_candidates(system=None, env=None, home=None):
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    system = sys.platform if system is None else system
    candidates = [env[k] for k in ("CHROME_PATH", "CHROME_BIN", "PUPPETEER_EXECUTABLE_PATH", "HYPERFRAMES_BROWSER_PATH") if env.get(k)]
    if system == "win32":
        for prefix in (env.get("PROGRAMFILES", "C:/Program Files"), env.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"), env.get("LOCALAPPDATA", str(home / "AppData/Local"))):
            candidates.extend(str(Path(prefix) / rel) for rel in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"))
    elif system == "darwin":
        # macOS paths stay POSIX even when this runs (or is tested) on Windows.
        for prefix in (PurePosixPath("/Applications"), PurePosixPath(home.as_posix()) / "Applications"):
            candidates.extend(str(prefix / rel) for rel in ("Google Chrome.app/Contents/MacOS/Google Chrome", "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"))
    candidates.extend(p for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome", "msedge") if (p := shutil.which(name)))
    return candidates


def check_browsers(root):
    found = next((p for p in browser_candidates() if Path(p).is_file() and os.access(p, os.X_OK)), None)
    rows = [result("PASS" if found else "FAIL", "Chrome/Edge", found or "no browser executable found", FIX["browser"],
                   "Discovery only; no browser is launched. CHROME_PATH can name a custom executable.")]
    code = "from pathlib import Path; from playwright.sync_api import sync_playwright; p=sync_playwright().start(); e=p.chromium.executable_path; p.stop(); assert Path(e).is_file(), e; print(e)"
    rc, out = run([sys.executable, "-B", "-c", code], root)
    rows.append(result("PASS" if rc == 0 else "FAIL", "Playwright Chromium", out if rc == 0 else out[-300:], same("python -m playwright install chromium"),
                       "capture_shots.py and post_card.py launch the Playwright-managed Chromium, independent of system Chrome/Edge."))
    # Both browser path and findBrowser can download; only findSystemBrowser is read-only.
    override = os.environ.get("HYPERFRAMES_BROWSER_PATH") or os.environ.get("PUPPETEER_EXECUTABLE_PATH")
    if override and Path(override).is_file():
        rows.append(result("PASS", "HyperFrames browser", override, same("npx hyperframes browser ensure")))
        return rows
    code = ("const fs=require('fs'),path=require('path'); const {pathToFileURL}=require('url'); "
            "const d=path.join(path.dirname(require.resolve('hyperframes/package.json')),'dist'); "
            "const f=fs.readdirSync(d).find(f=>f.endsWith('.js')&&fs.readFileSync(path.join(d,f),'utf8').includes('async function findBrowser(')); "
            "if(!f)throw Error('browser finder not found'); import(pathToFileURL(path.join(d,f)).href).then(async m=>{const b=m.findSystemBrowser();if(!b)throw Error('no system browser; set HYPERFRAMES_BROWSER_PATH');console.log(b.executablePath)}).catch(e=>{console.error(e.message);process.exitCode=1});")
    rc, out = run([shutil.which("node") or "node", "-e", code], root)
    rows.append(result("PASS" if rc == 0 else "FAIL", "HyperFrames browser", out if rc == 0 else out[-300:], same("npx hyperframes browser ensure"),
                       "Checks pinned HyperFrames' system finder without launching Chrome or downloading. A managed-cache-only installation needs HYPERFRAMES_BROWSER_PATH."))
    return rows


def check_disk(root, free=None):
    try:
        free = shutil.disk_usage(root).free if free is None else free
        status = "FAIL" if free < 5 * GIB else "WARN" if free < 25 * GIB else "PASS"
        detail = f"{free / GIB:.1f} GiB free on project volume; 5 GiB minimum, 25 GiB recommended"
    except OSError as e:
        status, detail = "FAIL", str(e)
    return result(status, "disk space", detail, FIX["disk"],
                  "Opens storage settings; manually free space, then rerun doctor. Raw footage, browser/model caches and finals can need much more. Nothing is deleted.")


def check_layout(root):
    # A deleted private example project cannot make a clean install incomplete.
    needed = (".claude/skills/claude-edit/SKILL.md", ".agents/skills/claude-edit-v3/SKILL.md",
              ".claude/skills/claude-edit/creative/episode.md", "templates/charcoal/CARD.md",
              "templates/charcoal/build_kit/writers.py", "templates/charcoal/build_kit/chapter_scope.py",
              "templates/charcoal/build_kit/assemble_chapters.py", "templates/charcoal/build_kit/preflight.py", "templates/charcoal/build_kit/answers.py",
              "templates/charcoal/build_kit/joins_check.py", "templates/charcoal/build_kit/layout_gate.py",
              "templates/charcoal/build_kit/layout_audit.mjs", "templates/charcoal/build_kit/layout_shards.py",
              "templates/charcoal/build_kit/layout_shards.mjs", "templates/charcoal/build_kit/tools/make_clips.py",
              "tools/long_art.py", "tools/long_clips.py", "tools/long_keys.py", "tools/long_build.py", "tools/long_warm.py", "tools/chapter_done.py", "tools/browser_budget.py", "tools/ahead.py", "tools/note_drafts.py", "tools/final_set.py", "tools/edit_checks.py", "tools/page_check.py", "tools/page_check.mjs", "tools/beat_render/preflight.py",
              "templates/charcoal/build_kit/storyboard.html", "templates/charcoal/build_kit/tools/build.mjs",
              "templates/HOUSE.md", "templates/ivory/TEMPLATE.md", "templates/ivory/build_kit",
              "templates/ivory/build_kit/assets/fonts", "templates/ivory/build_kit/assets/vendor/gsap.min.js",
              "templates/ivory/sfx/sfx.json", "tools/asr.py", "tools/project.py", "tools/editor_defaults.json",
              "tools/sound_design.py", "tools/first_speech.py", "tools/beat_render/capture_checks.py",
              "tools/beat_render/measure.mjs", "docs/v3/first-edit.md", "package.json", "package-lock.json")
    missing = [p for p in needed if not (root / p).exists()]
    return result("FAIL" if missing else "PASS", "project files", "missing: " + ", ".join(missing) if missing else str(root),
                  same("git clone https://github.com/ctskool/claude-edit.git"),
                  "Clone the whole repository (including the hidden .claude folder), not just SKILL.md.")



def check_ffmpeg_features(root):
    rc, out = run([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-encoders"], root)
    missing = [name for name in ("libx264", "aac", "libvpx-vp9") if not re.search(r"\b" + re.escape(name) + r"\b", out)]
    return result("PASS" if rc == 0 and not missing else "FAIL", "ffmpeg encoders",
                  "libx264, aac, libvpx-vp9 available (listed only; no encoding)" if rc == 0 and not missing else "missing/unreadable: " + ", ".join(missing),
                  FIX["ffmpeg"], "Software encoding is available without NVIDIA hardware.")


def check_ffmpeg_filters(root):
    """Homebrew's plain ffmpeg has no drawtext, which finish.py's contact sheet needs; ffmpeg-full has it."""
    rc, out = run([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-filters"], root)
    ok = rc == 0 and re.search(r"\bdrawtext\b", out)
    return result("PASS" if ok else "FAIL", "ffmpeg filters",
                  "drawtext available (listed only)" if ok else "drawtext missing: the final delivery's contact sheet will fail",
                  FIX["ffmpeg"], "On a Mac, Homebrew's ffmpeg lacks drawtext; use ffmpeg-full.")


def check_optional_assets(root):
    missing = [p for p in ("vendor/RobustVideoMatting/model", "vendor/rvm-weights/rvm_resnet50.pth") if not (root / p).exists()]
    rows = [result("WARN" if missing else "PASS", "popout assets (optional)",
                   "missing: " + ", ".join(missing) if missing else "RVM code and default weights present; CUDA execution not checked",
                   same("see INSTALL.md, Optional: popout"),
                   "Split is the default and needs none of this. Popout needs an NVIDIA GPU and Robust Video Matting (GPL-3.0), which you install yourself from its own GitHub.")]
    try:
        palette = json.loads((root / "templates/ivory/sfx/sfx.json").read_text(encoding="utf8"))
        manifest = root / "templates/ivory/sfx/fetch.json"
        fetched = ({name for row in json.loads(manifest.read_text(encoding="utf8"))["files"]
                    for name in row["sounds"]} if manifest.is_file() else set())
        # Editing uses the vetted local slices. Original masters are needed only to re-slice.
        import wave
        missing = []
        for name in palette["sounds"]:
            clip = root / "templates/ivory/sfx" / f"{name}.wav"
            try:
                with wave.open(str(clip), "rb") as audio:
                    if (audio.getframerate() != 48000 or audio.getsampwidth() != 2 or audio.getnframes() <= 0
                            or audio.getnchannels() not in {1, 2}):
                        missing.append(name)
            except (OSError, wave.Error, EOFError):
                missing.append(name)
        detail = ("missing or invalid slices: " + ", ".join(missing[:12]) if missing else
                  f"{len(palette['sounds'])} local slices present at 48 kHz PCM16")
    except (OSError, ValueError, KeyError, TypeError) as e:
        fetched, missing, detail = set(), ["palette"], str(e)
    only_fetch = bool(missing) and set(missing) <= fetched
    rows.append(result("WARN" if missing else "PASS", "sound palette", detail,
                       same("python tools/fetch_sounds.py") if only_fetch else same("git checkout -- templates/ivory/sfx"),
                       "Some sounds may be used in videos but not passed on, so they never ship: fetch_sounds.py downloads them on this machine and cuts their slices. "
                       "Until then the sound step plans without them." if only_fetch else "A shipped slice is missing: restore templates/ivory/sfx from git."))
    return rows



PERSONAL_PATH = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+" + "Chase" + r"\b|/Users/" + "Chase" + r"\b|/home/" + "chase" + r"\b", re.I)  # split so this line does not match itself
SCANNED = (".agents", "docs/v3", ".claude", "templates", "tools", "styles", "examples", "references", "scripts")
TEXT = {".py", ".js", ".mjs", ".md", ".json", ".html", ".css", ".txt", ".sh"}


def check_portability(root):
    """Absolute paths from the author's machine left in shipped files. Each one breaks on any other computer."""
    hits = []
    for top in SCANNED:
        for file in sorted((root / top).rglob("*")):
            if file.suffix not in TEXT or not file.is_file() or "__pycache__" in file.parts or "node_modules" in file.parts:
                continue
            try:
                if PERSONAL_PATH.search(file.read_text(encoding="utf8", errors="ignore")):
                    hits.append(file.relative_to(root).as_posix())
            except OSError:
                continue
    return result("WARN" if hits else "PASS", "portable paths",
                  f"{len(hits)} file(s) still name the author's folders: " + ", ".join(hits[:12]) if hits else "no absolute paths from the author's machine",
                  same("python tools/doctor.py --fix-hints"),
                  "Tools find the project with tools/paths.py (CLAUDE_EDIT_ROOT overrides it). Replace each absolute path with one relative to the project root.")


INSTALLERS = ("irm https://raw.githubusercontent.com/ctskool/claude-edit/main/install.ps1 | iex",
              "curl -fsSL https://raw.githubusercontent.com/ctskool/claude-edit/main/install.sh | bash")


def check_global_skill(root, home=None):
    """Whether /claude-edit works from every folder: the installer copies the skill into ~/.claude/skills with a root.txt
    that names this checkout. Without it the skill only loads when Claude Code is opened inside the checkout."""
    skill = Path(home or Path.home()) / ".claude/skills/claude-edit"
    marker, hint = skill / "root.txt", "The installer is safe to run again: it updates the checkout and copies the skill afresh."
    if not marker.is_file():
        return result("WARN", "skill in every folder", f"not installed: /claude-edit only works when Claude Code is opened in {root}", INSTALLERS, hint)
    points = Path(marker.read_text(encoding="utf8").strip())
    if points.resolve() != Path(root).resolve():
        return result("WARN", "skill in every folder", f"the installed skill runs another checkout: {points}", INSTALLERS, hint)
    here = root / ".claude/skills/claude-edit"
    pages = [p.relative_to(here) for p in sorted(here.rglob("*.md"))]
    stale = [f.as_posix() for f in pages if not (skill / f).is_file() or (skill / f).read_bytes() != (here / f).read_bytes()]
    if stale:
        return result("WARN", "skill in every folder", "the installed skill is older than this checkout (" + ", ".join(stale[:4]) + "): run the installer again", INSTALLERS, hint)
    return result("PASS", "skill in every folder", f"{skill} runs this checkout", INSTALLERS, hint)


def collect(root):
    rows = [check_python(), check_layout(root)]
    if sys.version_info < MIN_PYTHON:
        return rows  # inventory needs sys.stdlib_module_names (3.10).
    rows += check_packages(root)
    rows += [check_command("node", root, MIN_NODE), check_command("npm", root), check_hyperframes(root), check_node_packages(root)]
    rows += [check_command("ffmpeg", root), check_command("ffprobe", root), check_ffmpeg_features(root), check_ffmpeg_filters(root), check_transcription(root)]
    rows += check_optional_assets(root)
    rows += check_browsers(root)
    rows += [check_command("claude", root), check_command("codex", root, optional=True), check_disk(root)]
    rows.append(check_portability(root))
    rows.append(check_global_skill(root))
    return rows


def show(rows, fix_hints=False, brief=False):
    for row in rows:
        if brief and row.status == "PASS":
            continue
        detail = " ".join(str(row.detail).split())
        print(f"{row.status} {row.name}: {detail}")
        print(f"  Windows: {row.windows}")
        print(f"  macOS:   {row.macos}")
        if fix_hints and row.hint:
            print("  Hint: " + row.hint)
    counts = {s: sum(r.status == s for r in rows) for s in ("PASS", "WARN", "FAIL")}
    print("\n" + ", ".join(f"{counts[s]} {s}" for s in counts))
    return 1 if counts["FAIL"] else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fix-hints", action="store_true", help="explain fixes; never installs or changes anything")
    ap.add_argument("--brief", action="store_true", help="print only the WARN and FAIL lines and the count")
    a = ap.parse_args(argv)
    try:
        rows = collect(project_root())
    except (OSError, ValueError) as e:
        rows = [result("FAIL", "doctor", str(e), same("python tools/doctor.py --fix-hints"), "Check CLAUDE_EDIT_ROOT and project read permissions.")]
    return show(rows, a.fix_hints, a.brief)


if __name__ == "__main__":
    raise SystemExit(main())
