#!/usr/bin/env python3
"""Tiny label print server: one HTML page + a JSON API that prints through CUPS.

Standard library only. Run:  python3 server.py
Config (environment variables):
  PORT=8080  BIND=0.0.0.0
  ZEBRA_ZPL_QUEUE=zebra_zpl   raw queue, receives ZPL
  ZEBRA_PDF_QUEUE=zebra       driver queue, receives PDF
  EPSON_QUEUE=epson           Epson L120 queue, receives PDF (A4)
  DRY_RUN=1                   don't call lp; write jobs to ./out/ instead
No authentication: keep it on a trusted LAN.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import labels

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8080"))
BIND = os.environ.get("BIND", "0.0.0.0")
DRY_RUN = os.environ.get("DRY_RUN", "0") not in ("", "0", "false", "no")
OUT_DIR = HERE / "out"

QUEUES = {
    "zebra_zpl": os.environ.get("ZEBRA_ZPL_QUEUE", "zebra_zpl"),
    "zebra_pdf": os.environ.get("ZEBRA_PDF_QUEUE", "zebra"),
    "epson": os.environ.get("EPSON_QUEUE", "epson"),
}
# Extra lp options per target (space-separated "-o" values).
LP_OPTS = {
    "zebra_zpl": ["raw"],
    "zebra_pdf": os.environ.get("ZEBRA_PDF_OPTS", "fit-to-page").split(),
    "epson": os.environ.get("EPSON_OPTS", "media=A4").split(),
}
# Whitelisted raw commands for the Zebra (never pass user text through here).
ZEBRA_COMMANDS = {
    "config": b"~WC",      # print configuration label
    "calibrate": b"~JC",   # media/gap calibration
    "feed": b"^XA^XZ",     # one blank label (checks gap sensing)
}
MAX_BODY = 64 * 1024


def _run(cmd: list[str], data: bytes | None = None, timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=data, capture_output=True, timeout=timeout)


def submit(target: str, payload: bytes, title: str, copies: int = 1) -> dict:
    """Send bytes to a CUPS queue with lp. Returns {"job": "...", "queue": "..."}."""
    queue = QUEUES[target]
    raw = target == "zebra_zpl"
    if DRY_RUN:
        OUT_DIR.mkdir(exist_ok=True)
        ext = "zpl" if raw else "pdf"
        name = f"{dt.datetime.now():%Y%m%d-%H%M%S-%f}_{target}.{ext}"
        (OUT_DIR / name).write_bytes(payload)
        return {"job": f"dry-run:{name}", "queue": queue, "dry_run": True}

    cmd = ["lp", "-d", queue, "-t", title[:60]]
    for opt in LP_OPTS[target]:
        cmd += ["-o", opt]
    if not raw and copies > 1:
        cmd += ["-n", str(copies)]  # ZPL carries its own ^PQ copy count
    try:
        res = _run(cmd, payload)
    except FileNotFoundError:
        raise RuntimeError("lp not found: install cups-client (apt install cups-client)")
    except subprocess.TimeoutExpired:
        raise RuntimeError("lp timed out: is cupsd running? (systemctl status cups)")
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout).decode(errors="replace").strip() or "lp failed")
    out = res.stdout.decode(errors="replace")
    m = re.search(r"request id is (\S+)", out)
    return {"job": m.group(1) if m else out.strip(), "queue": queue}


def printer_status() -> dict:
    status = {}
    for target, queue in QUEUES.items():
        if DRY_RUN:
            status[target] = {"queue": queue, "ok": True, "text": "dry run (not printing)"}
            continue
        try:
            res = _run(["lpstat", "-p", queue], timeout=5)
            text = (res.stdout or res.stderr).decode(errors="replace").strip()
            ok = res.returncode == 0 and "disabled" not in text
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            text, ok = f"lpstat unavailable: {e}", False
        status[target] = {"queue": queue, "ok": ok, "text": text}
    return status


def job_list() -> dict:
    if DRY_RUN:
        files = sorted(OUT_DIR.glob("*"), reverse=True)[:10] if OUT_DIR.exists() else []
        return {"active": [], "completed": [f.name for f in files]}
    def lines(args):
        try:
            res = _run(["lpstat", *args], timeout=5)
            return [l for l in res.stdout.decode(errors="replace").splitlines() if l.strip()]
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return []
    queues = list(QUEUES.values())
    return {
        "active": lines(["-o", ",".join(queues)]),
        "completed": lines(["-W", "completed", "-o", ",".join(queues)])[-10:][::-1],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "LabelServer/1.0"

    # ---- helpers ----------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("request too large")
        data = self.rfile.read(n) if n else b"{}"
        obj = json.loads(data or b"{}")
        if not isinstance(obj, dict):
            raise ValueError("expected a JSON object")
        return obj

    def log_message(self, fmt, *args):
        sys.stderr.write(f"{self.address_string()} [{self.log_date_time_string()}] {fmt % args}\n")

    # ---- routes -----------------------------------------------------------
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._send(200, (HERE / "static" / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/health":
            return self._json({"ok": True, "dry_run": DRY_RUN, "queues": QUEUES})
        if path == "/api/samples":
            return self._json(labels.SAMPLES)
        if path == "/api/status":
            return self._json({"printers": printer_status(), "jobs": job_list(), "dry_run": DRY_RUN})
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/preview":
                fmt = body.get("format", "pdf")
                label = body.get("label") or {}
                if fmt == "zpl":
                    return self._send(200, labels.render_zpl(label), "text/plain; charset=utf-8")
                page = "a4" if fmt == "pdf-a4" else "label"
                return self._send(200, labels.render_pdf(label, page), "application/pdf",
                                  {"Content-Disposition": 'inline; filename="label.pdf"'})

            if path == "/api/print":
                target = body.get("target")
                if target not in QUEUES:
                    raise ValueError(f"target must be one of {sorted(QUEUES)}")
                copies = max(1, min(int(body.get("copies", 1)), 10))
                label = labels.normalize(body.get("label") or {})
                if target == "zebra_zpl":
                    payload = labels.render_zpl(label, copies)
                elif target == "zebra_pdf":
                    payload = labels.render_pdf(label, "label")
                else:
                    payload = labels.render_pdf(label, "a4")
                title = f"label {label['order_sn'] or label['tracking']}"
                result = submit(target, payload, title, copies)
                return self._json({"ok": True, **result, "bytes": len(payload)})

            if path == "/api/zebra-command":
                cmd = body.get("command")
                if cmd not in ZEBRA_COMMANDS:
                    raise ValueError(f"command must be one of {sorted(ZEBRA_COMMANDS)}")
                result = submit("zebra_zpl", ZEBRA_COMMANDS[cmd], f"zebra {cmd}")
                return self._json({"ok": True, **result})

            return self._json({"error": "not found"}, 404)
        except (ValueError, json.JSONDecodeError) as e:
            return self._json({"ok": False, "error": str(e)}, HTTPStatus.BAD_REQUEST)
        except RuntimeError as e:
            return self._json({"ok": False, "error": str(e)}, HTTPStatus.BAD_GATEWAY)


def main():
    httpd = ThreadingHTTPServer((BIND, PORT), Handler)
    mode = "DRY RUN (writing to ./out)" if DRY_RUN else "printing via CUPS"
    print(f"Label server on http://{BIND}:{PORT}  [{mode}]  queues={QUEUES}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
