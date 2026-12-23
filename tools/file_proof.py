"""Read a large file once, then reuse its SHA-256 for as long as Windows can show nobody wrote to it.

A proof is one full read of the file, stored with what NTFS keeps about that file: volume and 128-bit file id, size, saved
time, change time, and the update sequence number (USN) the file system gives every change. The USN only goes up and no
program can set it back, so a replaced, edited, restored-timestamp or same-size file never matches an old proof.
The file is opened for each question in a mode that refuses to share with a writer: if any program has it open for
writing, or mapped writable, Windows refuses the open and there is no proof. What a closed program changed through a
memory map is written out before the USN is read. Hard links are one file and share a proof.

  sha(path)      the SHA-256, from a valid proof or else from every byte
  warm(paths)    read those that have no valid proof, several at once
  Carry()        keep a proof across our own renames and hard links, which change the USN and no byte

No proof is written or used on other file systems, without a change journal, for files under MIN bytes, or with
CLAUDE_EDIT_HASH_PROOFS=0 (project.py status --verify --reread sets that). Every byte is then read, as before.
What a proof cannot see: a disk that returns different bytes without a write. --reread is for that.
Proofs live in <editor>/work/.hash-proofs, one small file each. Deleting the folder only costs one more read.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import time

MIN = 256 * 1024
KEEP_DAYS = 30
SWITCH = "CLAUDE_EDIT_HASH_PROOFS"      # 0 = always read every byte; a folder = keep the proofs there
_LAYOUT = "1"

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _k.CreateFileW.restype = wintypes.HANDLE
    _k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                               wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    _k.DeviceIoControl.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID,
                                   wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID)
    _k.GetFileInformationByHandleEx.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    _k.CloseHandle.argtypes = (wintypes.HANDLE,)
    _k.OpenFileById.restype = wintypes.HANDLE
    _k.OpenFileById.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD)
    _k.CreateFileMappingW.restype = wintypes.HANDLE
    _k.CreateFileMappingW.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR)
    _k.MapViewOfFile.restype = wintypes.LPVOID
    _k.MapViewOfFile.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t)
    _k.FlushViewOfFile.argtypes = (wintypes.LPCVOID, ctypes.c_size_t)
    _k.UnmapViewOfFile.argtypes = (wintypes.LPCVOID,)
    _GENERIC_READ, _SHARE_READ_DELETE, _OPEN_EXISTING = 0x80000000, 0x1 | 0x4, 3
    _READ_FILE_USN, _WRITE_USN_CLOSE = 0x900eb, 0x900ef


class _Quiet:
    """The file, opened so that nobody can write to it while this is open. Raises OSError when somebody already can."""

    def __init__(self, path):
        self.handle = _k.CreateFileW(str(path), _GENERIC_READ, _SHARE_READ_DELETE, None, _OPEN_EXISTING, 0x80, None)
        if self.handle in (None, wintypes.HANDLE(-1).value):
            self.handle = None
            raise ctypes.WinError(ctypes.get_last_error())

    def _info(self, kind, size):
        buf = ctypes.create_string_buffer(size)
        if not _k.GetFileInformationByHandleEx(self.handle, kind, buf, size):
            raise ctypes.WinError(ctypes.get_last_error())
        return buf.raw

    def _settle_mapped(self):
        """Write out what a program changed through a memory map. Windows counts such a write only when it reaches the
        disk, up to 15 s after the program has closed the file (measured 2026-12-23), so without this an old proof would
        still look valid. Nothing changed: nothing is written."""
        section = _k.CreateFileMappingW(self.handle, None, 0x2, 0, 0, None)                   # PAGE_READONLY
        if not section:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            view = _k.MapViewOfFile(section, 0x4, 0, 0, 0)                                    # FILE_MAP_READ, the whole file
            if not view:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not _k.FlushViewOfFile(view, 0):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                _k.UnmapViewOfFile(view)
        finally:
            _k.CloseHandle(section)

    def state(self):
        """(name of the proof, everything that must still be the same). None where the file system keeps no USN."""
        _, _, written, changed, _ = struct.unpack("<qqqqq", self._info(0, 40))              # FileBasicInfo
        _, size = struct.unpack_from("<qq", self._info(1, 24))                               # FileStandardInfo
        if size:
            self._settle_mapped()
            _, _, written, changed, _ = struct.unpack("<qqqqq", self._info(0, 40))
        ident = self._info(18, 24)                                                           # FileIdInfo: volume, file id
        out, got = ctypes.create_string_buffer(2048), wintypes.DWORD()
        if not _k.DeviceIoControl(self.handle, _READ_FILE_USN, struct.pack("<HH", 2, 3), 4, out, 2048,
                                  ctypes.byref(got), None):
            return None
        major, = struct.unpack_from("<H", out, 4)
        usn, = struct.unpack_from("<q", out, {2: 24, 3: 40}.get(major, 40))
        if major not in (2, 3) or usn <= 0:
            return None
        return ident.hex(), [size, written, changed, usn]

    def settle(self):
        """Have Windows finish its journal entry for our rename or link now, while every writer is still refused.
        Otherwise it is written when the last handle closes and the proof is already out of date."""
        out, got = ctypes.create_string_buffer(8), wintypes.DWORD()
        if not _k.DeviceIoControl(self.handle, _WRITE_USN_CLOSE, None, 0, out, 8, ctypes.byref(got), None):
            raise ctypes.WinError(ctypes.get_last_error())

    def again(self):
        """The same file by its id, not by the name this was opened with, still refusing every writer."""
        ident = struct.pack("<II16s", 24, 2, self._info(18, 24)[8:])                          # ExtendedFileIdType
        other = object.__new__(_Quiet)
        other.handle = _k.OpenFileById(self.handle, ident, _GENERIC_READ, _SHARE_READ_DELETE, None, 0x80)
        if other.handle in (None, wintypes.HANDLE(-1).value):
            other.handle = None
            raise ctypes.WinError(ctypes.get_last_error())
        return other

    def close(self):
        if self.handle is not None:
            _k.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def store():
    """Where the proofs are, or None when they are off."""
    value = os.environ.get(SWITCH, "")
    if os.name != "nt" or value == "0":
        return None
    return Path(value) if value not in ("", "1") else Path(__file__).resolve().parents[1] / "work/.hash-proofs"


def read_all(path):
    h = hashlib.sha256()
    with Path(path).open("rb", buffering=0) as f:
        block = memoryview(bytearray(1024 * 1024))
        while n := f.readinto(block):
            h.update(block[:n])
    return h.hexdigest()


def _sealed(state, value):
    row = {"layout": _LAYOUT, "state": state, "sha256": value}
    return row | {"seal": hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()}


def _state(path):
    try:
        with _Quiet(path) as f:
            return f.state()
    except OSError:                 # open for writing somewhere, or no such file: no proof either way
        return None


def _look(folder, state):
    try:
        row = json.loads((folder / f"{state[0]}.json").read_text(encoding="utf8"))
        value = row["sha256"]
        return value if row == _sealed(state[1], value) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _keep(folder, state, value):
    """A proof that cannot be saved costs a later read. It never stops the work that needed the hash."""
    from edit_files import write_text
    try:
        write_text(folder / f"{state[0]}.json", json.dumps(_sealed(state[1], value)))
        if random.random() < .005:
            old = time.time() - KEEP_DAYS * 86400
            for f in folder.glob("*.json"):
                if f.stat().st_mtime < old:
                    f.unlink(missing_ok=True)
    except OSError:
        pass


def known(path):
    """The SHA-256 if a valid proof exists, else None. Never reads the file."""
    folder = store()
    state = _state(path) if folder else None
    return _look(folder, state) if state and state[1][0] >= MIN else None


def sha(path):
    folder = store()
    if folder is None or os.stat(path).st_size < MIN:
        return read_all(path)
    before = _state(path)
    if before is None:
        return read_all(path)
    value = _look(folder, before)
    if value:
        return value
    # Nobody is kept waiting while this reads. A write in between needs a writer: still open, it blocks the second
    # question; closed again, it moved the USN. Either way the hash is returned for the bytes read and not kept.
    value = read_all(path)
    if _state(path) == before:
        _keep(folder, before, value)
    return value


def warm(paths, workers=6):
    """Read files without a valid proof side by side. The checks that follow then ask one by one as they always did."""
    if store() is None:
        return
    todo = {}
    for path in paths:
        try:
            if os.stat(path).st_size >= MIN and not known(path):
                todo[os.path.normcase(os.path.abspath(path))] = path
        except OSError:
            pass                    # the check that needs this file reports it
    if len(todo) < 2:
        return
    with ThreadPoolExecutor(workers) as pool:
        for job in [pool.submit(sha, p) for p in sorted(todo.values(), key=lambda p: -os.stat(p).st_size)]:
            try:
                job.result()
            except OSError:
                pass


class Carry:
    """Proofs across our own renames and links. From add() to close() Windows refuses every writer on the file,
    so the bytes at the end are the bytes that were proven, whatever its names are by then."""

    def __init__(self):
        self.held = []

    def add(self, path):
        folder = store()
        if folder is None:
            return
        f = None
        try:
            f = _Quiet(path)
            state = f.state()
            value = _look(folder, state) if state and state[1][0] >= MIN else None
            if value:
                self.held.append((folder, f, value))
                f = None
        except OSError:
            pass
        finally:
            if f is not None:
                f.close()

    def stamp(self):
        """Renew the proofs now, so the next check already finds them. The files stay held."""
        for folder, f, value in self.held:
            try:
                f.settle()
                state = f.state()
                if state:
                    _keep(folder, state, value)
            except OSError:
                pass            # one more full read later, nothing else

    def close(self):
        """Removing the name a file was opened with is finished, and counted, only when that handle closes.
        So take a second handle by file id, close the first, and stamp what is then the settled state."""
        settled = []
        for folder, f, value in self.held:
            try:
                settled.append((folder, f.again(), value))
            except OSError:
                pass
        for _, f, _ in self.held:
            f.close()
        self.held = settled
        self.stamp()
        for _, f, _ in self.held:
            f.close()
        self.held = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
