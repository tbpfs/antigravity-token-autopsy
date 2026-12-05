#!/usr/bin/env python3
"""Antigravity Token Autopsy — Zero-dependency local MCP App server.

Implements MCP stdio JSON-RPC 2.0 + MCP Apps (SEP-1865 / ui://):
  - open_autopsy (model + app, entrypoints: aux_pane & global)
  - refresh_autopsy (app-only, zero prompt cost)
  - generate_handoff_prompt (app-only, builds compact handoff text for Smart Handoff)

Supports `--demo` CLI flag (or `demo: true` argument) for 100% synthetic privacy-safe data.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from autopsy import build_handoff_prompt, load_autopsy_report  # noqa: E402

APP_URI = "ui://antigravity-token-autopsy/app.html"
SERVER_INFO = {"name": "antigravity-token-autopsy", "version": "1.0.0"}
PROTOCOL_VERSION = "2025-06-18"

_DEFAULT_DEMO = False


TOOLS = [
    {
        "name": "open_autopsy",
        "title": "Token Autopsy",
        "description": (
            "Open the local Token Autopsy dashboard and return a 7-day diagnostic summary of "
            "the 4 hidden culprits draining Antigravity quota (Marathon Context Snowball, "
            "Model-Swap Cache Tax, Runaway Subagent Media Leaks, Hidden Config & Thinking Overhead)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "minimum": 1, "maximum": 30},
                "demo": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Token Autopsy"},
                    {"type": "global", "title": "Token Autopsy"},
                ]
            },
        },
    },
    {
        "name": "refresh_autopsy",
        "title": "Refresh Token Autopsy",
        "description": "App-only: refresh local transcript autopsy with zero LLM prompt overhead.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "minimum": 1, "maximum": 30},
                "demo": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "generate_handoff_prompt",
        "title": "Generate Smart Handoff Prompt",
        "description": "App-only: build a compact handoff prompt from a heavy conversation for a clean new session.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cid": {"type": "string"},
                "demo": {"type": "boolean"},
                "lang": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["cid"],
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
]


def _fmt_short(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _format_text_summary(report: dict[str, Any]) -> str:
    c = report["culprits"]
    p = report["period"]
    mode_tag = " [DEMO]" if report.get("demo") else ""
    return (
        f"Token Autopsy ({report['days']}d{mode_tag}) | Health Score: {report['health_score']}/100\n"
        f"- Period New Tokens: {_fmt_short(p['in'] + p['out'])} (In {_fmt_short(p['in'])}, Out {_fmt_short(p['out'])}, Cache {_fmt_short(p['cache'])}, {p['steps']} steps)\n"
        f"- Culprit 1 (Marathon Snowball): {c['marathon']['count']}/{c['marathon']['total_convs']} sessions ate {c['marathon']['share_pct']}% ({_fmt_short(c['marathon']['net_tokens'])})\n"
        f"- Culprit 2 (Model-Swap Cache Tax): {c['model_swap']['swaps']} high-ctx swaps wasted {_fmt_short(c['model_swap']['wasted_input_tokens'])} uncached input\n"
        f"- Culprit 3 (Media / Subagent Leaks): {c['media_subagent']['total_media']} media items, {c['media_subagent']['leak_count']} anomalies\n"
        f"- Culprit 4 (Config & Thinking): ~{_fmt_short(c['config_thinking']['estimated_turn_overhead'])}/turn fixed overhead ({c['config_thinking']['plugin_count']} plugins, {c['config_thinking']['skill_count']} skills), thinking/output {c['config_thinking']['thinking_ratio']}x"
    )


def handle_request(req: dict[str, Any], default_demo: bool = False) -> dict[str, Any] | None:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "resources": [
                    {
                        "uri": APP_URI,
                        "name": "Token Autopsy Dashboard",
                        "description": "Interactive bilingual Token Autopsy MCP App panel",
                        "mimeType": "text/html;profile=mcp-app",
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            },
        }

    if method == "resources/read":
        uri = params.get("uri")
        if uri != APP_URI:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": f"Unknown resource: {uri}"},
            }
        html_text = (HERE / "app.html").read_text(encoding="utf-8")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "contents": [
                    {
                        "uri": APP_URI,
                        "mimeType": "text/html;profile=mcp-app",
                        "text": html_text,
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            },
        }

    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        if name in ("open_autopsy", "refresh_autopsy"):
            days = int(args.get("days") or 7)
            use_demo = bool(args["demo"]) if "demo" in args else default_demo
            report = load_autopsy_report(days=days, demo=use_demo)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": _format_text_summary(report)}],
                    "structuredContent": report,
                },
            }
        if name == "generate_handoff_prompt":
            cid = str(args.get("cid") or "").strip()
            use_demo = bool(args["demo"]) if "demo" in args else default_demo
            lang = "zh" if str(args.get("lang", "en")).startswith("zh") else "en"
            res = build_handoff_prompt(cid=cid, demo=use_demo, lang=lang)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": res.get("prompt") or res.get("error", "")}],
                    "structuredContent": res,
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unknown tool: {name}"},
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Antigravity Token Autopsy MCP Server")
    parser.add_argument("--demo", action="store_true", help="Serve synthetic privacy-safe demo telemetry")
    ns = parser.parse_args(argv)
    default_demo = bool(ns.demo or os.environ.get("TOKEN_AUTOPSY_DEMO") == "1")

    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    while True:
        line = stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line.decode("utf-8"))
        except Exception:
            continue
        resp = handle_request(req, default_demo=default_demo)
        if resp is not None:
            payload = (json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8")
            stdout.write(payload)
            stdout.flush()


if __name__ == "__main__":
    import os
    main()
