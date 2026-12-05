"""Automated unit, MCP protocol, and static security tests for Antigravity Token Autopsy."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import autopsy  # noqa: E402


class TestAutopsyEngine(unittest.TestCase):
    def setUp(self) -> None:
        autopsy._CACHE.clear()

    def test_demo_report_structure(self) -> None:
        r = autopsy.load_autopsy_report(days=7, demo=True)
        self.assertTrue(r["demo"])
        self.assertEqual(len(r["daily"]), 7)
        self.assertIn("marathon", r["culprits"])
        self.assertIn("model_swap", r["culprits"])
        self.assertIn("media_subagent", r["culprits"])
        self.assertIn("config_thinking", r["culprits"])
        self.assertTrue(any(s["is_red"] for s in r["recent"]))

    def test_four_culprits_detection_on_synthetic_transcripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            # Create config overhead fixtures
            (gdir / "GEMINI.md").write_text("x" * 6000, encoding="utf-8")
            (gdir / "config" / "plugins" / "p1").mkdir(parents=True)
            (gdir / "config" / "plugins" / "p2").mkdir(parents=True)
            (gdir / "config" / "skills" / "s1").mkdir(parents=True)

            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

            # Conv 1: Marathon (>=200K ctx) + mid-session model swap waste
            c1_log = gdir / "antigravity" / "brain" / "conv1111-aaaa" / ".system_generated" / "logs" / "transcript.jsonl"
            c1_log.parent.mkdir(parents=True)
            c1_rows = [
                {"type": "USER_INPUT", "content": "<USER_REQUEST>Refactor billing service</USER_REQUEST>", "created_at": now_iso},
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 120000, "cache_read_tokens": 110000, "output_tokens": 2000, "thinking": "t" * 4000, "content": "ok" * 500, "created_at": now_iso},
                # Swap model at >=100K ctx -> uncached input spike
                {"type": "PLANNER_RESPONSE", "model": "claude-opus-high", "input_tokens": 90000, "cache_read_tokens": 10000, "output_tokens": 1500, "thinking": "t" * 2000, "content": "done", "created_at": now_iso},
            ]
            c1_log.write_text("\n".join(json.dumps(x) for x in c1_rows), encoding="utf-8")

            # Conv 2: Runaway subagent with 250 media and low cache hit rate
            c2_log = gdir / "antigravity" / "brain" / "sub2222-bbbb" / ".system_generated" / "logs" / "transcript.jsonl"
            c2_log.parent.mkdir(parents=True)
            c2_rows = [
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-hydrogen-high",
                    "input_tokens": 40000,
                    "cache_read_tokens": 10000,
                    "output_tokens": 500,
                    "media": [{"mime_type": "image/png"}] * 250,
                    "created_at": now_iso,
                }
            ]
            c2_log.write_text("\n".join(json.dumps(x) for x in c2_rows), encoding="utf-8")

            rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            self.assertFalse(rep["demo"])
            self.assertEqual(rep["culprits"]["marathon"]["count"], 1)
            self.assertEqual(rep["culprits"]["model_swap"]["swaps"], 1)
            self.assertEqual(rep["culprits"]["model_swap"]["wasted_input_tokens"], 90000)
            self.assertEqual(rep["culprits"]["media_subagent"]["total_media"], 250)
            self.assertEqual(rep["culprits"]["media_subagent"]["top_leak_media"], 250)
            self.assertEqual(rep["culprits"]["config_thinking"]["plugin_count"], 2)
            self.assertEqual(rep["culprits"]["config_thinking"]["skill_count"], 1)
            self.assertGreater(rep["culprits"]["config_thinking"]["thinking_ratio"], 1.0)

            # Handoff prompt generation & path traversal guard
            ok_ho = autopsy.build_handoff_prompt("conv1111-aaaa", gemini_dir=gdir, lang="en")
            self.assertTrue(ok_ho["ok"])
            self.assertIn("Refactor billing service", ok_ho["prompt"])

            bad_ho = autopsy.build_handoff_prompt("../../etc/passwd", gemini_dir=gdir, lang="en")
            self.assertFalse(bad_ho["ok"])


class TestMcpProtocolAndSecurity(unittest.TestCase):
    def test_mcp_stdio_demo_roundtrip(self) -> None:
        srv = ROOT / "server" / "server.py"
        reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}},
            {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "ui://antigravity-token-autopsy/app.html"}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_autopsy", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "generate_handoff_prompt", "arguments": {"cid": "demo-001", "lang": "zh"}}},
        ]
        inp = ("\n".join(json.dumps(r) for r in reqs) + "\n").encode("utf-8")
        proc = subprocess.run([sys.executable, str(srv), "--demo"], input=inp, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(proc.stderr.strip(), b"")

        by_id = {json.loads(ln)["id"]: json.loads(ln) for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()}
        self.assertEqual([t["name"] for t in by_id[2]["result"]["tools"]], ["open_autopsy", "refresh_autopsy", "generate_handoff_prompt"])
        self.assertEqual(by_id[3]["result"]["resources"][0]["mimeType"], "text/html;profile=mcp-app")
        html_text = by_id[4]["result"]["contents"][0]["text"]
        self.assertGreater(len(html_text), 5000)
        self.assertLess(len(html_text), 10 * 1024 * 1024)
        self.assertTrue(by_id[5]["result"]["structuredContent"]["demo"])
        self.assertTrue(by_id[6]["result"]["structuredContent"]["ok"])

    def test_static_security_zero_network_and_no_local_paths(self) -> None:
        forbidden_net = re.compile(r"\b(urllib|requests|httpx|aiohttp|http\.client|socket)\b")
        forbidden_paths = re.compile(r"(C:\\Users\\|/home/antigravity/|/workspace/|gen-lang-client-)")
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.name == "test_autopsy.py":
                continue
            txt = path.read_text(encoding="utf-8", errors="replace")
            if path.suffix == ".py":
                self.assertIsNone(forbidden_net.search(txt), f"Network import found in {path}")
            self.assertIsNone(forbidden_paths.search(txt), f"Hardcoded private path/ID found in {path}")


if __name__ == "__main__":
    unittest.main()
