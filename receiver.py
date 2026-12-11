#!/usr/bin/env python3
"""
Local receiver for Claude Code hook events coming from remote machines.

A remote Claude Code (e.g. VS Code Remote-SSH) cannot reach this Mac's USB
keyboard, so its hooks POST the hook JSON to localhost:PORT on the server;
an SSH `RemoteForward PORT localhost:PORT` carries that back here, and this
receiver feeds it to nuphy_light.handle_event (same per-session combining).

Listens on 127.0.0.1 only. Every request must carry the shared token from
state/token in the X-Nuphy-Token header; it only accepts hook events, never
commands.

  receiver.py serve          run the server (launchd runs this); also applies
                             session expiry once a minute
  receiver.py token          print the token (create it if missing)
"""
from __future__ import annotations

import importlib.util
import json
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 47575
MAX_BODY = 1 << 20

spec = importlib.util.spec_from_file_location("nuphy_light", HERE / "nuphy_light.py")
nl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nl)


def token() -> str:
    p = nl.STATE / "token"
    nl.STATE.mkdir(exist_ok=True)
    if not p.exists():
        p.write_text(secrets.token_hex(16))
        p.chmod(0o600)
    return p.read_text().strip()


def expiry_loop() -> None:
    """Once a minute, let finished sessions time out even when no events come,
    so the lights go dark on an idle machine. Reads one small JSON file;
    writes the keyboard only when the combined state changes."""
    while True:
        time.sleep(60)
        try:
            nl.tick()
        except Exception as e:
            nl.log(f"expiry ERROR: {e!r}")


class Handler(BaseHTTPRequestHandler):
    def _reply(self, code: int, body: bytes = b"{}") -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/hook":
            return self._reply(404)
        if not secrets.compare_digest(self.headers.get("X-Nuphy-Token", ""), TOKEN):
            return self._reply(403)
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._reply(400)
        try:
            ev = json.loads(self.rfile.read(n))
            if not isinstance(ev, dict) or "hook_event_name" not in ev:
                raise ValueError
        except ValueError:
            return self._reply(400)
        # Answer first so the remote hook never waits on the keyboard write.
        self._reply(200)
        ev["session_id"] = "remote:" + str(ev.get("session_id") or "unknown")
        try:
            nl.handle_event(ev)
        except Exception as e:  # keep serving
            nl.log(f"receiver ERROR: {e!r}")

    def do_GET(self):
        self._reply(200 if self.path == "/health" else 404,
                    b'{"ok":true}' if self.path == "/health" else b"{}")

    def log_message(self, *args):  # quiet
        pass


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    TOKEN = token()
    if cmd == "token":
        print(TOKEN)
    else:
        nl.log(f"receiver listening on 127.0.0.1:{PORT}")
        threading.Thread(target=expiry_loop, daemon=True).start()
        HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
