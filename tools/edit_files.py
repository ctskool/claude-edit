"""Small cross-process primitives for the editor. No lock is held across a human decision."""
import contextlib
import errno
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

if os.name == "nt":
    import msvcrt
    import ctypes
    from ctypes import wintypes

    _file_info = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
    _file_info.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    _file_info.restype = wintypes.BOOL
else:
    import fcntl


def media_revision(path):
    """Bounded change detector for large live inputs. Finished outputs still use full SHA-256."""
    with Path(path).open("rb") as stream:
        stat = os.fstat(stream.fileno())
        changed = stat.st_ctime_ns
        if os.name == "nt":
            # Python's ctime on Windows is creation time. FILE_BASIC_INFO also
            # includes the last actual change, independent of saved write time.
            info = (ctypes.c_longlong * 5)()
            if _file_info(msvcrt.get_osfhandle(stream.fileno()), 0, ctypes.byref(info), ctypes.sizeof(info)):
                changed = info[3]
        h = hashlib.sha256(f"{stat.st_dev}/{stat.st_ino}/{changed}".encode())
        size = stat.st_size
        # Cover the whole of small files and sample across large recordings.
        # Nearby writes can share a tick even on a local drive.
        span = 16384
        for offset in sorted({max(0, size - span) * i // 4 for i in range(5)}):
            stream.seek(offset)
            h.update(stream.read(span))
        return [size, stat.st_mtime_ns, h.hexdigest()]


@contextlib.contextmanager
def exclusive(path, timeout=10.0):
    """An OS lock survives neither a process crash nor a kill. Never unlink the lock inode."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    with path.open("a+b") as lock:
        while True:
            try:
                if os.name == "nt":
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"another editor is updating {path}") from e
                time.sleep(.035)
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def write_text(path, text, *, durable=False):
    """One private sibling per writer. Retry transient Windows sharing violations."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         prefix=".edit-", suffix=".tmp", dir=path.parent,
                                         delete=False) as f:
            tmp = Path(f.name)
            f.write(text)
            if durable:
                f.flush()
                os.fsync(f.fileno())
        for delay in (0, .01, .03, .08, .16):
            try:
                if delay:
                    time.sleep(delay)
                os.replace(tmp, path)
                tmp = None
                return
            except PermissionError:
                if delay == .16:
                    raise
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def write_json(path, data):
    write_text(path, json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def process_alive(pid):
    """True if still running, False if gone, None if permission prevents a decision.
    On Windows even a signal of zero can terminate the target, so only ask for a wait handle.
    """
    if type(pid) is not int or not 0 < pid <= 0xffffffff:
        return False
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.restype = wintypes.HANDLE
            k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            k.WaitForSingleObject.restype = wintypes.DWORD
            k.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = k.OpenProcess(0x100000, False, pid)
            if not handle:
                return None if ctypes.get_last_error() == 5 else False
            try:
                return {0: False, 258: True}.get(k.WaitForSingleObject(handle, 0))
            finally:
                k.CloseHandle(wintypes.HANDLE(handle))
        os.kill(pid, 0)
        return True
    except PermissionError:
        return None
    except (OSError, OverflowError):
        return False
