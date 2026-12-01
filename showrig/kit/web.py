"""Small broker-aware HTTP server for the Showrig kit gallery.

The gallery reads the same ``catalog.json`` as ``showrig mcp``. It has no third-party
dependencies, exposes ``GET /whoami``, and serves only files named by catalog rows.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .. import __version__

KIT = Path(__file__).resolve().parent
OUT = KIT / "out"
SERVICE = "showrig-kit-gallery"

KIND_FIELDS = {
    "poster": "poster",
    "preview": "preview",
    "info": "info",
    "template": "template",
    "project": "project",
}
KIND_TYPES = {
    "poster": "image/png",
    "preview": "video/mp4",
    "info": "application/json; charset=utf-8",
    "template": "application/octet-stream",
    "project": "application/octet-stream",
}
ID_RE = re.compile(r"[A-Za-z0-9_-]{1,100}")
PATH_RE = re.compile(r"/api/template/([A-Za-z0-9_-]{1,100})/(poster|preview|info|template|project)")


def load_catalog(out: Path = OUT) -> dict[str, Any]:
    """Read the generated catalog; return an empty shape when it is absent."""
    try:
        data = json.loads((out / "catalog.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {"templates": [], "meta": {}}
    return data if isinstance(data, dict) else {"templates": [], "meta": {}}


def template_target(
    catalog: dict[str, Any], tid: str, kind: str, out: Path = OUT
) -> Path | None:
    """Resolve a catalog-named artifact, refusing escapes and missing files."""
    field = KIND_FIELDS.get(kind)
    if not field or not ID_RE.fullmatch(tid):
        return None
    rows = catalog.get("templates", [])
    if not isinstance(rows, list):
        return None
    row = next((r for r in rows if isinstance(r, dict) and r.get("id") == tid), None)
    if not row:
        return None
    relative = row.get(field)
    if not isinstance(relative, str) or not relative:
        return None
    base = out.resolve()
    target = (base / relative).resolve()
    return target if target.is_relative_to(base) and target.is_file() else None


class KitHandler(BaseHTTPRequestHandler):
    """Serve the gallery page, catalog API and catalog-named artifacts."""

    server_version = SERVICE
    protocol_version = "HTTP/1.1"
    started_at = ""
    host = "0.0.0.0"
    port = 0

    def log_message(self, fmt: str, *args: Any) -> None:
        """Keep the terminal quiet unless the request failed."""
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def do_HEAD(self) -> None:
        """Support HEAD for the same routes as GET."""
        self._dispatch(head=True)

    def do_GET(self) -> None:
        """Handle one read-only gallery request."""
        self._dispatch(head=False)

    def _dispatch(self, head: bool) -> None:
        path = urlparse(self.path).path
        if path == "/whoami":
            self._json(
                {
                    "service": SERVICE,
                    "version": __version__,
                    "pid": os.getpid(),
                    "startedAt": self.started_at,
                    "host": self.host,
                    "port": self.port,
                },
                head=head,
            )
            return
        if path == "/":
            self._file(KIT / "gallery.html", "text/html; charset=utf-8", head=head)
            return
        if path in ("/gallery.css", "/gallery.js"):
            ctype = "text/css" if path.endswith(".css") else "text/javascript"
            self._file(KIT / path.lstrip("/"), ctype, head=head)
            return
        if path == "/api/catalog":
            self._json(load_catalog(), head=head)
            return
        match = PATH_RE.fullmatch(path)
        if match:
            target = template_target(load_catalog(), match.group(1), match.group(2))
            if target:
                kind = match.group(2)
                extra = {}
                if kind in ("template", "project"):
                    extra["Content-Disposition"] = f'attachment; filename="{target.name}"'
                self._file(target, KIND_TYPES[kind], head=head, extra=extra)
                return
        self._error(HTTPStatus.NOT_FOUND, "Not found.", head=head)

    def _headers(
        self, status: HTTPStatus, ctype: str, length: int, extra: dict[str, str] | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; media-src 'self'; connect-src 'self'; "
            "font-src 'self'; frame-ancestors 'none'; object-src 'none'",
        )
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()

    def _json(self, data: dict[str, Any], head: bool) -> None:
        payload = (json.dumps(data, indent=2) + "\n").encode()
        self._headers(HTTPStatus.OK, "application/json; charset=utf-8", len(payload))
        if not head:
            self.wfile.write(payload)

    def _file(
        self,
        path: Path,
        ctype: str,
        head: bool,
        extra: dict[str, str] | None = None,
    ) -> None:
        try:
            payload = path.read_bytes()
        except OSError:
            self._error(HTTPStatus.NOT_FOUND, "File missing.", head=head)
            return
        self._headers(HTTPStatus.OK, ctype, len(payload), extra)
        if not head:
            self.wfile.write(payload)

    def _error(self, status: HTTPStatus, message: str, head: bool) -> None:
        payload = message.encode()
        self._headers(status, "text/plain; charset=utf-8", len(payload))
        if not head:
            self.wfile.write(payload)


def serve(host: str, port: int, open_browser: bool = True) -> int:
    """Run the gallery on a port already reserved through portbroker."""
    if not 1 <= port <= 65535:
        raise SystemExit("Pass a port reserved through portbroker: showrig kit-gallery --port PORT")
    handler = type(
        "ConfiguredKitHandler",
        (KitHandler,),
        {
            "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "host": host,
            "port": port,
        },
    )
    server = ThreadingHTTPServer((host, port), handler)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"{SERVICE}: {url} (portbroker port {port}); Ctrl+C to stop", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for ``showrig kit-gallery``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, required=True, help="port reserved through portbroker")
    parser.add_argument("--no-open", action="store_true", help="do not open a browser")
    args = parser.parse_args(argv)
    return serve(args.host, args.port, not args.no_open)


if __name__ == "__main__":
    raise SystemExit(main())
