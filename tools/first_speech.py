"""One command, at most two disposable speech workers. No service or open port.

Only an installed CUDA model can start speculatively. The child that proves CUDA
works also runs inference. A fault cannot kill the editor. On any uncertainty
the caller runs the ordinary loader over *all* windows, including any cache hits.
"""
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np

from edit_files import media_revision, write_json

TOOLS = Path(__file__).resolve().parent
SOURCE = "large-v3"
CHECK = "large-v3-turbo"
REPOS = {SOURCE: "Systran/faster-whisper-large-v3", CHECK: "mobiuslabsgmbh/faster-whisper-large-v3-turbo"}
CACHE = ".verify-speech.json"


def _note(message):
    print("[speech] " + message, file=sys.stderr, flush=True)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def _gpu():
    if sys.platform != "win32" or os.environ.get("CLAUDE_EDIT_PRELOAD") == "0":
        return None
    if os.environ.get("CLAUDE_EDIT_ASR", "").lower() == "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES", "0") != "0":
        return None
    result = subprocess.run(["nvidia-smi", "--query-gpu=uuid,driver_version,memory.free",
                             "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True, timeout=4)
    # Multiple adapters or an ambiguous mapping: leave selection to the usual loader.
    device, driver, free = map(str.strip, result.stdout.strip().split(","))
    return device, driver, int(free)


def _snapshot(name):
    """Identify the installed default snapshot without importing the GPU stack in this process."""
    if name not in REPOS or Path(name).is_dir():
        return None
    home = Path(os.environ.get("HF_HOME", Path(os.environ.get("XDG_CACHE_HOME", "~/.cache")) / "huggingface"))
    hub = Path(os.environ.get("HF_HUB_CACHE", os.environ.get("HUGGINGFACE_HUB_CACHE", home / "hub"))).expanduser()
    repo = hub / ("models--" + REPOS[name].replace("/", "--"))
    rev = (repo / "refs/main").read_text(encoding="ascii").strip()
    if not re.fullmatch("[0-9a-f]{40}", rev):
        return None
    path = (repo / "snapshots" / rev).resolve(strict=True)
    files = ("model.bin", "config.json", "tokenizer.json", "vocabulary.json", "preprocessor_config.json")
    if all((path / f).is_file() for f in files):
        return path


def _identity(path, gpu, options):
    """Bind reuse to this exact local engine, model files, prompts, device and implementation."""
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    pkg = Path(importlib.util.find_spec("faster_whisper").origin).parent
    sources = [TOOLS / s for s in ("asr.py", "rawcut.py", "first_speech.py", "prep_source.py")]
    sources += sorted(pkg.glob("*.py")) + sorted((pkg / "assets").glob("*.onnx"))
    versions = {}
    for dist in ("ctranslate2", "faster-whisper", "numpy", "onnxruntime", "tokenizers", "huggingface-hub",
                 "nvidia-cudnn-cu12", "nvidia-cublas-cu12", "torch"):
        try:
            versions[dist] = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            versions[dist] = None
    # The model is a content-addressed, immutable HF blob. Also check its file
    # identity, actual change clock and sampled bytes, even if mtime is restored.
    blob = (path / "model.bin").resolve(strict=True)
    if not re.fullmatch("[0-9a-f]{64}", blob.name):
        return None
    model = {f.name: sha(f) for f in path.iterdir() if f.is_file() and f.name != "model.bin"}
    settings = {k: v for k, v in os.environ.items() if k.startswith(("CT2_", "CUDA_", "CUBLAS_", "CUDNN_"))}
    return _digest([1, CHECK, str(path), str(blob), media_revision(blob), model, versions, sys.version, sys.executable,
                    gpu[:2], "cuda/float16", options, settings, [sha(p) for p in sources]])


def _valid(words):
    return isinstance(words, list) and all(
        isinstance(w, list) and len(w) == 3 and isinstance(w[0], str)
        and all(type(t) in (int, float) and math.isfinite(t) for t in w[1:]) and 0 <= w[1] <= w[2]
        for w in words)


def _read_cache(file):
    try:
        data = json.loads(file.read_bytes())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def _lookup(cache, key):
    row = cache.get(key)
    try:
        if isinstance(row, dict) and _valid(row.get("words")) and row.get("digest") == _digest([key, row["words"]]):
            return row["words"]
    except (OverflowError, ValueError, RecursionError):
        pass
    return None


def recognize(model, audio, windows, options):
    """Run independent windows in their original order. No batched decoding or changed options."""
    result = []
    for start, end in windows:
        segments, _ = model.transcribe(audio[start:end], **options)
        words, deterministic = [], True
        for segment in segments:
            deterministic &= getattr(segment, "temperature", None) == 0
            words.extend([w.word, float(w.start), float(w.end)] for w in segment.words or [])
        result.append([words, deterministic])
    return result


def _worker(name, path):
    from asr import cuda_dll_dirs
    cuda_dll_dirs()
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model

    if Path(download_model(name, local_files_only=True)).resolve() != Path(path):
        raise ValueError("model revision changed")
    model = WhisperModel(path, device="cuda", compute_type="float16", local_files_only=True)
    list(model.transcribe(np.zeros(16000, dtype=np.float32))[0])
    if model.model.device != "cuda" or model.model.compute_type != "float16":
        raise ValueError("unexpected speech backend")
    request = sys.stdin.buffer.readline()
    if not request:
        return
    audio_file, windows, options = json.loads(request)
    audio = np.load(audio_file, mmap_mode="c", allow_pickle=False)
    json.dump(recognize(model, audio, windows, options), sys.stdout, allow_nan=False)


def _start(cmd, *, capture=True):
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE if capture else None)


def _stop(process):
    if process is not None:
        if process.poll() is None:
            process.kill()
        process.wait()
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()


def _send(process, data, timeout):
    try:
        output, _ = process.communicate(json.dumps(data).encode("ascii") + b"\n", timeout=timeout)
        if process.returncode:
            raise RuntimeError(f"worker exited with code {process.returncode}")
        return output
    finally:
        _stop(process)


class SpeechPass:
    def __init__(self, directory, name, *, align_python=None):
        self.name = name
        self.align_python = align_python
        self.cache = Path(directory) / CACHE if name == CHECK and not align_python else None
        self.path = self.speech = self.aligner = None

    def __enter__(self):
        try:
            self.gpu = _gpu()
            if not self.gpu or self.gpu[2] < (12288 if self.align_python else 6144):
                return self
            self.path = _snapshot(self.name)
            if self.path:
                if not self.cache or not self.cache.is_file():
                    self._load()
                if self.align_python:
                    self.aligner = _start([self.align_python, "-B", str(TOOLS / "align_words.py"), "--preload"],
                                          capture=False)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.__exit__()
            self.path = None
            _note(f"preload unavailable ({exc}). Using normal speech setup.")
        return self

    def __exit__(self, *exc):
        _stop(self.speech)
        _stop(self.aligner)
        self.speech = self.aligner = None

    def _load(self):
        self.speech = _start([sys.executable, "-B", str(Path(__file__).resolve()), self.name, str(self.path)])

    def align(self, wav, words):
        if self.aligner is None:
            return False
        try:
            _send(self.aligner, [str(wav), str(words)], 1800)
            return True
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            _note(f"alignment preload failed ({exc}). Retrying normal alignment.")
            return False
        finally:
            self.aligner = None

    def run(self, audio, windows, options):
        if self.path is None:
            return None
        try:
            return self._recognize(audio, windows, options)
        except Exception as exc:
            # Do not mix cached CUDA results with a fallback engine or retry a subset on CPU.
            self.__exit__()
            _note(f"accelerated speech unavailable ({exc}). Retrying all windows normally.")
            return None

    def _recognize(self, audio, windows, options):
        use_cache = self.cache and os.environ.get("CLAUDE_EDIT_VERIFY_CACHE") != "0"
        identity = _identity(self.path, self.gpu, options) if use_cache else None
        if _snapshot(self.name) != self.path:
            raise ValueError("model changed before recognition")
        cache = _read_cache(self.cache) if identity else {}
        # These are the post-fade, pre-WAV-quantization float samples, not the source intervals.
        keys = [_digest([identity, end - start, hashlib.sha256(audio[start:end].tobytes()).hexdigest()])
                for start, end in windows] if identity else [None] * len(windows)
        results = [_lookup(cache, key) for key in keys]
        missing = [i for i, row in enumerate(results) if row is None]
        if missing:
            if self.speech is None:
                self._load()
            with tempfile.TemporaryDirectory(prefix="edit-speech-") as tmp:
                file = Path(tmp) / "audio.npy"
                np.save(file, audio, allow_pickle=False)
                request = [str(file), [windows[i] for i in missing], options]
                received = json.loads(_send(self.speech, request, 300 + 90 * len(missing)))
                self.speech = None
            if len(received) != len(missing):
                raise ValueError("incomplete recognition")
            for i, (words, deterministic) in zip(missing, received):
                if not _valid(words):
                    raise ValueError("invalid word timings")
                results[i] = words
                if deterministic is not True:
                    keys[i] = None
        if identity:
            if _snapshot(self.name) != self.path or _identity(self.path, self.gpu, options) != identity:
                raise ValueError("speech engine changed during verification")
            # One bounded file per project. It contains no verdicts, merges, timing decisions or approvals.
            if missing:
                try:
                    write_json(self.cache, {k: {"words": v, "digest": _digest([k, v])}
                                            for k, v in zip(keys, results) if k})
                except OSError as exc:
                    _note(f"unable to store verification windows ({exc})")
            _note(f"reused {len(windows) - len(missing)}/{len(windows)} verification windows")
        return results


if __name__ == "__main__":
    _worker(*sys.argv[1:])
