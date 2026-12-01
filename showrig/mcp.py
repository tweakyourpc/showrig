"""`showrig mcp`: a small, self-contained MCP server over stdio (JSON-RPC 2.0).

No third-party dependencies. Exposes the same Showrig kit catalog a person uses,
so an AI agent (MCP) and a human share one deterministic interface. Additive:
reads kit catalog, builds only under showrig/kit/out; no network; no publishing.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__

KIT = Path(__file__).resolve().parent / "kit"
CATALOG = KIT / "out" / "catalog.json"

PROTOCOL = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "catalog.search",
        "description": "Search kit templates by id/family/role/mood/best_for.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "template.describe",
        "description": "Catalog row + meta + templateInfo for a template id.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "template.preview",
        "description": "Return poster image (PNG, base64) + path for a template id.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "kit.build",
        "description": "Rebuild kit templates (writes only under showrig/kit/out).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "family": {"type": "string", "default": "chrome80s"},
                "roles": {"type": "string", "default": "title,end,lower"},
                "formats": {"type": "string", "default": "16:9,9:16,1:1"},
                "render": {"type": "boolean", "default": False},
            },
        },
    },
]


def _catalog() -> dict[str, Any]:
    """Load kit catalog.json if present."""
    try:
        return json.loads(CATALOG.read_text())
    except (OSError, json.JSONDecodeError):
        return {"templates": [], "meta": {}}


def _rows() -> list[dict[str, Any]]:
    return list(_catalog().get("templates", []))


def _find(tid: str) -> dict[str, Any] | None:
    for row in _rows():
        if row.get("id") == tid:
            return row
    return None


def _text(obj: Any) -> list[dict[str, Any]]:
    return [{"type": "text", "text": json.dumps(obj, indent=2)}]


def _search(query: str) -> list[dict[str, Any]]:
    q = query.strip().lower()
    meta = _catalog().get("meta", {})
    out = []
    for row in _rows():
        hay = " ".join(
            [
                str(row.get("id", "")),
                str(row.get("family", "")),
                str(row.get("role", "")),
                str(row.get("format", "")),
                " ".join(meta.get("mood", [])),
                " ".join(meta.get("best_for", [])),
                str(meta.get("name", "")),
            ]
        ).lower()
        if not q or q in hay:
            out.append(row)
    return out


def _describe(tid: str) -> dict[str, Any]:
    row = _find(tid) or {"error": f"no template {tid}"}
    info_path = (CATALOG.parent / row["info"]) if row.get("info") else None
    info = {}
    if info_path and info_path.is_file():
        try:
            info = json.loads(info_path.read_text())
        except (OSError, json.JSONDecodeError):
            info = {}
    return {**row, "meta": _catalog().get("meta", {}), "templateInfo": info}


def _preview(tid: str) -> list[dict[str, Any]]:
    row = _find(tid)
    if not row or not row.get("poster"):
        return _text({"error": f"no poster for {tid}"})
    poster = CATALOG.parent / row["poster"]
    try:
        data = base64.b64encode(poster.read_bytes()).decode()
    except OSError:
        return _text({"error": f"poster missing: {poster}", "path": str(poster)})
    return [
        {"type": "image", "data": data, "mimeType": "image/png"},
        {"type": "text", "text": json.dumps({"id": tid, "path": str(poster)})},
    ]


def _build(args: dict[str, Any]) -> list[dict[str, Any]]:
    from .kit import build as kit_build

    argv = [
        "--family",
        str(args.get("family", "chrome80s")),
        "--roles",
        str(args.get("roles", "title,end,lower")),
        "--formats",
        str(args.get("formats", "16:9,9:16,1:1")),
    ]
    if not args.get("render", False):
        argv.append("--no-render")
    rc = kit_build.main(argv)
    return _text({"ok": rc == 0, "catalog": str(CATALOG)})


def call_tool(name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Dispatch one MCP tool call; return MCP content blocks."""
    if name == "catalog.search":
        return _text(_search(str(args.get("query", ""))))
    if name == "template.describe":
        return _text(_describe(str(args.get("id", ""))))
    if name == "template.preview":
        return _preview(str(args.get("id", "")))
    if name == "kit.build":
        return _build(args)
    raise ValueError(f"unknown tool {name}")


def _reply(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC message; return a response or None for notifications."""
    method = msg.get("method")
    req_id = msg.get("id")
    if method == "initialize":
        return _reply(
            req_id,
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "showrig", "version": __version__},
            },
        )
    if method in (
        "notifications/initialized",
        "initialized",
        "notifications/cancelled",
    ):
        return None
    if method == "ping":
        return _reply(req_id, {})
    if method == "tools/list":
        return _reply(req_id, {"tools": TOOLS})
    if method == "tools/call":
        params = msg.get("params", {})
        try:
            content = call_tool(
                str(params.get("name", "")), params.get("arguments", {}) or {}
            )
            return _reply(req_id, {"content": content, "isError": False})
        except Exception as exc:  # noqa: BLE001 - MCP returns tool errors in-band
            return _reply(
                req_id,
                {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            )
    if req_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"method not found: {method}"},
        }
    return None


def serve() -> None:
    """Read newline-delimited JSON-RPC on stdin, write responses on stdout."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


def main() -> None:
    """Entry point for `showrig mcp`."""
    serve()
