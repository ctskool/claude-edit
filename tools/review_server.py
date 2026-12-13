"""Loopback review sessions for cut and beat players.

Launch with each player's server.py. Resolve an existing link without opening
pages or triggering preparation:

    python -B tools/review_server.py status cut work/<id>/raw
    python -B tools/review_server.py status player work/<id>/v2/editorial

A process owns a project + stage for its lifetime. The browser addresses that
exact session on every request, including media, even if another server later
gets the same port. A stale link must never redirect to a different picture.
"""
import argparse
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import threading
import time
from urllib.parse import quote

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.edit_files import exclusive, write_json


HOST = "127.0.0.1"
EXPIRED = "This review link has expired. Open the latest link for your project."


def _record(kind, directory):
    """One player per edit (all its styles share the beat store), plus its cut."""
    directory = Path(directory).resolve()
    if kind == "cut":
        home = directory.parent
    elif kind == "player" and directory.parent.name == "v2":
        home = directory.parents[1]
    else:
        raise ValueError("Expected cut <raw-dir> or player <run-dir>/v2/<style>.")
    return home / ".review-servers" / f"{kind}.json"


def _prefix(info):
    return f"/review/{quote(info['project'], safe='')}/{info['session']}/"


def _url(info):
    return f"http://{HOST}:{info['port']}{_prefix(info)}"


def _identity(info):
    # A copied project can keep the same ID. Verify the resolved workspace
    # without exposing its absolute path in the browser.
    location = hashlib.sha256(os.path.normcase(info["directory"]).encode("utf-8")).hexdigest()
    return {"location": location, **{k: info[k] for k in ("kind", "project", "session", "pid", "options")}}


def _answers(info, timeout):
    # Never follow redirects or a proxy, and never dial a host from the file.
    conn = http.client.HTTPConnection(HOST, info["port"], timeout=timeout)
    try:
        conn.request("GET", _prefix(info) + "identity")
        with conn.getresponse() as response:
            return response.status == 200 and json.loads(response.read(2048)) == _identity(info)
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()


def active_review(kind, directory, timeout=0.45):
    """Return a verified local endpoint, or None. Does not create or change files."""
    try:
        directory = Path(directory).resolve()
        record = _record(kind, directory)
        info = json.loads(record.read_text(encoding="utf-8"))
        if (not isinstance(info, dict) or info["kind"] != kind or info["project"] != record.parent.parent.name
                or info["directory"] != str(directory) or not re.fullmatch("[0-9a-f]{24}", info["session"])
                or type(info["port"]) is not int or not 0 < info["port"] <= 65535
                or not isinstance(info["options"], dict) or type(info["pid"]) is not int or info["pid"] <= 0 or info["url"] != _url(info)):
            return None
    except (KeyError, OSError, ValueError, TypeError):
        return None
    return info if _answers(info, timeout) else None


@contextmanager
def _claim(record):
    """Process-owned lock. No stale PID cleanup or time-based lock stealing."""
    with ExitStack() as resources:
        try:
            resources.enter_context(exclusive(record.with_suffix(".lock"), timeout=0))
        except TimeoutError:
            yield False
        else:
            yield True


class _LocalServer(ThreadingHTTPServer):
    # HTTPServer defaults to SO_REUSEADDR, which can allow two Windows listeners.
    allow_reuse_address = False
    allow_reuse_port = False
    request_queue_size = 32

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def discard_rejected_post(handler):
    # An early refusal with unread request bytes can reset the TCP
    # connection on Windows before the browser receives the response.
    # Match both review handlers' 1 MiB cap. Never parse the rejected
    # data or let a missing/slow body hold a request thread indefinitely.
    handler.close_connection = True
    try:
        remaining = min(1024 * 1024, int(handler.headers.get("Content-Length", 0)))
    except ValueError:
        return
    previous = handler.connection.gettimeout()
    deadline = time.monotonic() + 1
    try:
        while remaining > 0:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            handler.connection.settimeout(left)
            chunk = handler.rfile.read1(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)
    except OSError:
        pass  # The error response is still useful if the client is listening.
    finally:
        handler.connection.settimeout(previous)

def _scoped(handler, info):
    prefix = _prefix(info)
    hosts = {f"{host}:{info['port']}" for host in (HOST, "localhost")}

    class Scoped(handler):
        review_session = info
        review_prefix = prefix.rstrip("/")
        review_workspace = _identity(info)["location"]

        def _reply(self, value, status=200, mime="application/json"):
            if self.command == "POST":
                discard_rejected_post(self)
            payload = json.dumps(value) if mime == "application/json" else value
            body = payload.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def end_headers(self):
            self.send_header("Referrer-Policy", "no-referrer")
            super().end_headers()

        def _matches(self):
            if self.headers.get("Host") not in hosts:
                self._reply({"error": "Local requests only."}, 403)
                return False
            if self.command == "GET" and self.path.partition("?")[0] == prefix[:-1]:
                # Some chat clients trim the trailing slash. Only repair it
                # for the exact live session, never for a bare port or old URL.
                self.send_response(307)
                self.send_header("Location", prefix + self.path[len(prefix)-1:])
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            if not self.path.startswith(prefix):
                if self.headers.get("Sec-Fetch-Mode") == "navigate":
                    self._reply(EXPIRED, 410, "text/plain")
                else:
                    self._reply({"error": EXPIRED}, 410)
                return False
            self.path = "/" + self.path[len(prefix):]
            return True

        def do_GET(self):
            if not self._matches():
                return
            if self.path == "/identity":
                if hasattr(self, "review_error"):
                    message = self.review_error()
                    if message:
                        return self._reply({"error": message}, 409)
                return self._reply(_identity(info))
            return super().do_GET()

        def do_POST(self):
            if not self._matches():
                return
            origin = self.headers.get("Origin")
            if origin is not None and origin != "http://" + self.headers["Host"]:
                return self._reply({"error": "Reload the local review page."}, 403)
            return super().do_POST()

    return Scoped


@dataclass
class Session:
    info: dict
    worker: threading.Thread | None = None

    @property
    def url(self):
        return self.info["url"]

    def wait(self):
        if self.worker is None:
            return  # the existing owner keeps serving
        try:
            while self.worker.is_alive():
                self.worker.join(0.25)
        except KeyboardInterrupt:
            pass


@contextmanager
def launch(kind, directory, make_handler, port=None, options=None, *, release=None):
    """Claim and bind *before* any handler-side effects, e.g. starting a draft.

    Yield only after checking the live identity. A duplicate process receives
    the verified existing URL and exits without launching any preparation.
    """
    directory = Path(directory).resolve()
    if not directory.is_dir():
        raise ValueError(f"No such review folder: {directory}")
    record = _record(kind, directory)
    options = options or {}
    port = int(os.environ.get("PORT", "0")) if port is None else port
    if not 0 <= port <= 65535:
        raise ValueError("Choose a valid review port, or use 0 for automatic selection.")
    with _claim(record) as claimed:
        if not claimed:
            for _ in range(20):
                active = active_review(kind, directory)
                if active:
                    if active.get("options") != options:
                        raise RuntimeError(f"The active {kind} review has different settings. "
                                           "Stop its original session before changing them.")
                    yield Session(active)
                    return
                time.sleep(0.1)
            raise RuntimeError(f"Another {kind} server owns {record.parent.parent.name}. "
                               "Its link is not verified for this folder. Check the original session.")
        try:
            server = _LocalServer((HOST, port), BaseHTTPRequestHandler)
        except OSError as exc:
            raise RuntimeError(f"Could not reserve review port {port}. Try --port 0. {exc}") from exc
        with server, ExitStack() as cleanup:
            if release:
                cleanup.callback(release)  # finish this session before releasing the project
            info = dict(kind=kind, project=record.parent.parent.name, directory=str(directory),
                        port=server.server_port, session=secrets.token_hex(12), pid=os.getpid(), options=options)
            info["url"] = _url(info)
            server.RequestHandlerClass = _scoped(make_handler(), info)
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                if not _answers(info, 2):
                    raise RuntimeError("Live review identity did not match this project. No link shared.")
                write_json(record, info)
                yield Session(info, worker)
            finally:
                server.shutdown()
                worker.join(timeout=2)
                record.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status"])
    parser.add_argument("kind", choices=["cut", "player"])
    parser.add_argument("directory")
    args = parser.parse_args()
    endpoint = active_review(args.kind, args.directory)
    print(json.dumps(endpoint or {"error": "No verified active review for this project and stage."}))
    raise SystemExit(0 if endpoint else 1)
