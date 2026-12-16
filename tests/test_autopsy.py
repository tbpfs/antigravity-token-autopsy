"""Automated unit, MCP protocol, and static security tests for Antigravity Token Autopsy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import autopsy  # noqa: E402
import server  # noqa: E402


class TestAutopsyEngine(unittest.TestCase):
    def setUp(self) -> None:
        autopsy._CACHE.clear()

    def test_01_demo_report_structure_and_dynamic_days(self) -> None:
        r = autopsy.load_autopsy_report(days=14, demo=True)
        self.assertTrue(r["demo"])
        self.assertEqual(r["days"], 14)
        self.assertEqual(len(r["daily"]), 14)
        self.assertIsNotNone(r["health_score"])
        self.assertGreaterEqual(r["health_score"], 0)
        self.assertLessEqual(r["health_score"], 100)
        self.assertIn("marathon", r["culprits"])
        self.assertIn("model_swap", r["culprits"])
        self.assertIn("media_subagent", r["culprits"])
        self.assertIn("config_thinking", r["culprits"])
        self.assertTrue(r["effort_breakdown"])
        self.assertEqual(r["effort_breakdown"][0]["tier"], "Extra High")
        self.assertTrue(any(s["is_red"] for s in r["recent"]))

        ho_main = autopsy.build_handoff_prompt("demo-001", demo=True, lang="en")
        ho_sub = autopsy.build_handoff_prompt("demo-sub", demo=True, lang="en")
        self.assertTrue(ho_main["ok"] and ho_sub["ok"])
        self.assertIn("524K ctx", ho_main["prompt"])
        self.assertIn("demo-sub", ho_sub["prompt"])
        self.assertNotEqual(ho_main["prompt"], ho_sub["prompt"])

    def test_02_four_culprits_and_effort_breakdown_on_synthetic_transcripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            (gdir / "GEMINI.md").write_text("x" * 6000, encoding="utf-8")
            (gdir / "config" / "plugins" / "p1").mkdir(parents=True)
            (gdir / "config" / "plugins" / ".hidden").mkdir(parents=True)
            (gdir / "config" / "skills" / "s1").mkdir(parents=True)

            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

            c1_log = gdir / "antigravity" / "brain" / "conv1111-aaaa" / ".system_generated" / "logs" / "transcript.jsonl"
            c1_log.parent.mkdir(parents=True)
            c1_rows = [
                {"type": "USER_INPUT", "content": "<USER_REQUEST>Refactor billing service</USER_REQUEST>", "created_at": now_iso},
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 120000, "cache_read_tokens": 110000, "output_tokens": 2000, "thinking": "t" * 4000, "content": "ok" * 500, "created_at": now_iso},
                {"type": "PLANNER_RESPONSE", "model": "claude-opus-high", "input_tokens": 90000, "cache_read_tokens": 10000, "output_tokens": 1500, "thinking": "t" * 2000, "content": "done", "created_at": now_iso},
            ]
            c1_log.write_text("\n".join(json.dumps(x) for x in c1_rows), encoding="utf-8")

            c2_log = gdir / "antigravity" / "brain" / "sub2222-bbbb" / ".system_generated" / "logs" / "transcript.jsonl"
            c2_log.parent.mkdir(parents=True)
            c2_rows = [
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-hydrogen-medium",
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
            self.assertEqual(rep["culprits"]["config_thinking"]["plugin_count"], 1)
            self.assertEqual(rep["culprits"]["config_thinking"]["skill_count"], 1)
            self.assertGreater(rep["culprits"]["config_thinking"]["thinking_ratio"], 1.0)
            self.assertEqual(rep["effort_breakdown"][0]["tier"], "Extra High")
            self.assertEqual(rep["recent"][0]["swap_count"], 1)

    def test_03_b4_cross_week_isolation_and_day_plus_one_exclusion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            tz = datetime.now().astimezone().tzinfo or timezone.utc
            now = datetime.now(tz)
            now_iso = now.isoformat()
            old_iso = (now - timedelta(days=20)).isoformat()
            day_plus_one = now - timedelta(days=7)

            # 20-day-old 80M marathon touched today with just 5,000 tokens
            c_old_mar = gdir / "antigravity" / "brain" / "marold-1111" / ".system_generated" / "logs" / "transcript.jsonl"
            c_old_mar.parent.mkdir(parents=True)
            rows = [
                {"type": "USER_INPUT", "content": "Old huge task", "created_at": old_iso},
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 79_000_000, "cache_read_tokens": 1_000_000, "output_tokens": 1_000_000, "media": [{"m": 1}] * 100, "created_at": old_iso},
                {"type": "PLANNER_RESPONSE", "model": "claude-opus-high", "input_tokens": 4_500, "cache_read_tokens": 500, "output_tokens": 500, "created_at": now_iso},
            ]
            c_old_mar.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8")

            # Conversation exclusively on day+(days) (outside 7-day calendar window)
            c_day8 = gdir / "antigravity" / "brain" / "day8old-2222" / ".system_generated" / "logs" / "transcript.jsonl"
            c_day8.parent.mkdir(parents=True)
            c_day8.write_text(
                json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-high", "input_tokens": 999_000, "output_tokens": 1_000, "created_at": day_plus_one.isoformat()}),
                encoding="utf-8",
            )
            os.utime(c_day8, (day_plus_one.timestamp(), day_plus_one.timestamp()))

            rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            period_net = rep["period"]["in"] + rep["period"]["out"]
            self.assertEqual(period_net, 5_000)
            self.assertEqual(rep["culprits"]["marathon"]["net_tokens"], 5_000)
            self.assertEqual(rep["culprits"]["marathon"]["share_pct"], 100.0)
            self.assertEqual(rep["culprits"]["model_swap"]["swaps"], 0)
            self.assertEqual(rep["culprits"]["media_subagent"]["total_media"], 0)
            self.assertEqual(rep["total_conversations"], 1)

    def test_04_m2_rfc3339nano_timestamps_parsed_to_exact_day(self) -> None:
        tz = timezone.utc
        day = autopsy._parse_iso_day("2026-12-05T10:15:30.123456789Z", tz, "1999-01-01")
        self.assertEqual(day, "2026-12-05")
        day2 = autopsy._parse_iso_day("2026-12-04T23:59:59.1Z", tz, "1999-01-01")
        self.assertEqual(day2, "2026-12-04")

    def test_05_b3_secret_redaction_and_handoff_no_goal_duplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            now_iso = datetime.now(timezone.utc).isoformat()
            log = gdir / "antigravity" / "brain" / "sec123-aaaa" / ".system_generated" / "logs" / "transcript.jsonl"
            log.parent.mkdir(parents=True)
            leaked_sk = "sk-" + "1234567890abcdef123456"
            leaked_gh = "ghp_" + "AbCdEfGhIjKlMnOpQrStUvWx"
            leaked_user = "C:\\" + "Users\\alice\\secret.env"
            rows = [
                {"type": "USER_INPUT", "content": f"Check key {leaked_sk} at {leaked_user}", "created_at": now_iso},
                {"type": "USER_INPUT", "content": f"Also rotate {leaked_gh}", "created_at": now_iso},
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-medium", "input_tokens": 500, "output_tokens": 100, "content": f"Bearer tok_{'x' * 20} rotated", "created_at": now_iso},
            ]
            log.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8")

            rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            self.assertNotIn(leaked_sk, rep["recent"][0]["title"])
            self.assertIn("[REDACTED]", rep["recent"][0]["title"])

            ho = autopsy.build_handoff_prompt("sec123-aaaa", gemini_dir=gdir, lang="en")
            self.assertTrue(ho["ok"])
            self.assertNotIn(leaked_sk, ho["prompt"])
            self.assertNotIn(leaked_gh, ho["prompt"])
            self.assertNotIn("alice", ho["prompt"])
            self.assertEqual(ho["prompt"].count("Check key [REDACTED]"), 1)

    def test_06_m7_traversal_newline_and_symlink_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            brain = gdir / "antigravity" / "brain"
            brain.mkdir(parents=True)
            outside = Path(tmp) / "outside_secret.jsonl"
            outside.write_text(json.dumps({"type": "USER_INPUT", "content": "TOP_SECRET"}), encoding="utf-8")

            self.assertFalse(autopsy.build_handoff_prompt("../../etc/passwd", gemini_dir=gdir)["ok"])
            self.assertFalse(autopsy.build_handoff_prompt("validid1\n", gemini_dir=gdir)["ok"])
            # Live mode must NOT serve demo data even if cid starts with demo-
            self.assertFalse(autopsy.build_handoff_prompt("demo-001", gemini_dir=gdir, demo=False)["ok"])

            sym_dir = brain / "symconv1" / ".system_generated" / "logs"
            sym_dir.mkdir(parents=True)
            sym_log = sym_dir / "transcript.jsonl"
            try:
                sym_log.symlink_to(outside)
            except OSError:
                self.skipTest("OS/user lacks symlink privilege")
            res = autopsy.build_handoff_prompt("symconv1", gemini_dir=gdir)
            self.assertFalse(res["ok"])

    def test_07_m4_empty_brain_and_zero_output_thinking_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            empty_rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            self.assertIsNone(empty_rep["health_score"])
            self.assertEqual(empty_rep["total_conversations"], 0)

            now_iso = datetime.now(timezone.utc).isoformat()
            t_log = gdir / "antigravity" / "brain" / "think0-aaaa" / ".system_generated" / "logs" / "transcript.jsonl"
            t_log.parent.mkdir(parents=True)
            t_log.write_text(
                json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-high", "input_tokens": 1000, "output_tokens": 50, "thinking": "x" * 10000, "content": "", "created_at": now_iso}),
                encoding="utf-8",
            )
            rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            self.assertEqual(rep["culprits"]["config_thinking"]["thinking_ratio"], 0.0)

    def test_08_m5_m3_zero_media_subagent_leak_and_heavy_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            now = datetime.now(timezone.utc)
            now_iso = now.isoformat()

            # Older heavy red subagent (0 media, 15 steps, <60% cache)
            sub_log = gdir / "antigravity" / "brain" / "leaksub1" / ".system_generated" / "logs" / "transcript.jsonl"
            sub_log.parent.mkdir(parents=True)
            sub_rows = [
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-high", "input_tokens": 20000, "cache_read_tokens": 5000, "output_tokens": 200, "created_at": now_iso}
                for _ in range(12)
            ]
            sub_log.write_text("\n".join(json.dumps(x) for x in sub_rows), encoding="utf-8")
            old_ts = (now - timedelta(hours=10)).timestamp()
            os.utime(sub_log, (old_ts, old_ts))

            # 12 newer tiny sessions
            for i in range(12):
                s_log = gdir / "antigravity" / "brain" / f"tinysess-{i:02d}" / ".system_generated" / "logs" / "transcript.jsonl"
                s_log.parent.mkdir(parents=True)
                s_log.write_text(
                    json.dumps({"type": "USER_INPUT", "content": f"Tiny {i}", "created_at": now_iso}) + "\n"
                    + json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-medium", "input_tokens": 100, "output_tokens": 20, "created_at": now_iso}),
                    encoding="utf-8",
                )

            rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            self.assertEqual(rep["culprits"]["media_subagent"]["severity"], "med")
            self.assertEqual(rep["culprits"]["media_subagent"]["leak_count"], 1)
            self.assertEqual(rep["culprits"]["media_subagent"]["top_leak_id"], "leaksub1")
            self.assertEqual(rep["recent"][0]["cid"], "leaksub1")


class TestMcpProtocolAndSecurity(unittest.TestCase):
    def test_09_b2_demo_preserved_when_omitted_or_none_and_cli_roundtrip(self) -> None:
        srv = ROOT / "server" / "server.py"
        reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}},
            {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "ui://token-autopsy/app.html"}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_autopsy", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "refresh_autopsy", "arguments": {"days": 7}}},
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "generate_handoff_prompt", "arguments": {"cid": "demo-sub", "lang": "zh"}}},
        ]
        inp = ("\n".join(json.dumps(r) for r in reqs) + "\n").encode("utf-8")
        proc = subprocess.run([sys.executable, str(srv), "--demo"], input=inp, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(proc.stderr.strip(), b"")

        by_id = {json.loads(ln)["id"]: json.loads(ln) for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()}
        self.assertEqual(by_id[1]["result"]["serverInfo"], {"name": "token-autopsy", "version": "1.3.0"})
        self.assertEqual([t["name"] for t in by_id[2]["result"]["tools"]], ["open_autopsy", "refresh_autopsy", "generate_handoff_prompt"])
        self.assertEqual(by_id[3]["result"]["resources"][0]["uri"], "ui://token-autopsy/app.html")
        self.assertEqual(by_id[3]["result"]["resources"][0]["mimeType"], "text/html;profile=mcp-app")
        html_text = by_id[4]["result"]["contents"][0]["text"]
        self.assertGreater(len(html_text), 5000)
        self.assertLess(len(html_text), 10 * 1024 * 1024)
        self.assertTrue(by_id[5]["result"]["structuredContent"]["demo"])
        self.assertTrue(by_id[6]["result"]["structuredContent"]["demo"])
        self.assertTrue(by_id[7]["result"]["structuredContent"]["ok"])
        self.assertIn("demo-sub", by_id[7]["result"]["structuredContent"]["prompt"])

        # Explicit None must preserve default_demo=True
        res_none = server.handle_request({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "refresh_autopsy", "arguments": {"days": 7, "demo": None}}}, default_demo=True)
        self.assertTrue(res_none["result"]["structuredContent"]["demo"])

    def test_10_b5_server_main_callable_and_jsonrpc_error_resilience(self) -> None:
        raw_in = b"".join([
            b"{bad json\n",
            b"[]\n",
            json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/list", "params": "bad"}).encode("utf-8") + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "open_autopsy", "arguments": {"days": "7d"}}}).encode("utf-8") + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": 12, "method": "ping", "params": {}}).encode("utf-8") + b"\n",
        ])

        class FakeStd:
            def __init__(self, data: bytes = b"") -> None:
                self.buffer = io.BytesIO(data)

        fake_out = FakeStd()
        with mock.patch.object(sys, "stdin", FakeStd(raw_in)), mock.patch.object(sys, "stdout", fake_out):
            server.main(["--demo"])

        lines = [json.loads(ln) for ln in fake_out.buffer.getvalue().decode("utf-8").splitlines() if ln.strip()]
        self.assertEqual(lines[0]["error"]["code"], -32700)
        self.assertEqual(lines[1]["error"]["code"], -32600)
        self.assertEqual(lines[2]["error"]["code"], -32602)
        self.assertEqual(lines[3]["error"]["code"], -32602)
        self.assertEqual(lines[4], {"jsonrpc": "2.0", "id": 12, "result": {}})

    def test_11_b6_m7_static_security_zero_network_and_no_local_paths(self) -> None:
        forbidden_net = re.compile(r"\b(urllib|requests|httpx|aiohttp|http\.client|socket|subprocess|webbrowser)\b")
        forbidden_ui_net = re.compile(r"(?:\bfetch\s*\(|\bXMLHttpRequest\b|\bWebSocket\b|https?://)", re.IGNORECASE)
        forbidden_js_net = re.compile(
            r"(?:node:(?:http|https|net|tls|dgram|dns)\b|['\"](?:http|https|net|tls|dgram|dns)['\"]|\bfetch\s*\(|\bXMLHttpRequest\b|\bWebSocket\b|https?://)",
            re.IGNORECASE,
        )
        forbidden_js_exec = re.compile(
            r"(?:\bshell\s*:\s*true\b|\bexec(?:Sync|File|FileSync)?\s*\(|\beval\s*\(|\bnew\s+Function\b)",
            re.IGNORECASE,
        )
        forbidden_paths = re.compile(r"(C:\\Users\\|/home/antigravity/|/workspace/|gen-lang-client-)")
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.name == "test_autopsy.py":
                continue
            txt = path.read_text(encoding="utf-8", errors="replace")
            if path.suffix == ".py":
                self.assertIsNone(forbidden_net.search(txt), f"Network/shell import found in {path}")
            if path.suffix in (".mjs", ".js"):
                self.assertIsNone(forbidden_js_net.search(txt), f"Network API/URL found in {path}")
                self.assertIsNone(forbidden_js_exec.search(txt), f"Dangerous exec/shell found in {path}")
            if path.name == "app.html":
                self.assertIsNone(forbidden_ui_net.search(txt), f"External/network call found in {path}")
            self.assertIsNone(forbidden_paths.search(txt), f"Hardcoded private path/ID found in {path}")

    def test_12_marketplace_manifest_and_launcher_compliance(self) -> None:
        # 1. plugin.json schema & naming rules
        manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        allowed_keys = {
            "$schema",
            "name",
            "displayName",
            "version",
            "description",
            "logo",
            "suggestedPrompts",
            "author",
            "homepage",
            "repository",
            "license",
            "keywords",
        }
        self.assertEqual(set(manifest.keys()), allowed_keys)
        self.assertEqual(manifest["$schema"], "https://antigravity.google/schemas/v1/plugin.json")
        self.assertEqual(manifest["name"], "token-autopsy")
        self.assertRegex(manifest["name"], r"^[a-z0-9][a-z0-9-]*$")
        banned_prefixes = ("antigravity", "gemini", "claude", "cursor")
        self.assertFalse(manifest["name"].lower().startswith(banned_prefixes))
        self.assertEqual(manifest["displayName"], "Token Autopsy")
        self.assertFalse(manifest["displayName"].lower().startswith(banned_prefixes))
        self.assertFalse(manifest["displayName"].lower().endswith(("plugin", "mcp")))

        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(manifest["version"], server.SERVER_INFO["version"])
        self.assertEqual(server.SERVER_INFO["name"], manifest["name"])
        self.assertEqual(server.APP_URI, f"ui://{manifest['name']}/app.html")
        app_html = (ROOT / "server" / "app.html").read_text(encoding="utf-8")
        self.assertIn(f'appInfo: {{ name: "{manifest["name"]}", version: "{manifest["version"]}" }}', app_html)

        self.assertGreaterEqual(len(manifest["description"]), 120)
        self.assertLessEqual(len(manifest["description"]), 160)
        self.assertTrue((ROOT / manifest["logo"]).is_file())

        prompts = manifest["suggestedPrompts"]
        self.assertIsInstance(prompts, list)
        self.assertGreater(len(prompts), 0)
        self.assertTrue(all(isinstance(p, str) and p.strip() for p in prompts))

        author = manifest["author"]
        self.assertIsInstance(author, dict)
        self.assertTrue(isinstance(author.get("name"), str) and author["name"].strip())
        self.assertTrue(isinstance(author.get("url"), str) and author["url"].startswith("https://"))
        self.assertTrue(manifest["homepage"].startswith("https://"))
        self.assertTrue(manifest["repository"].startswith("https://"))
        self.assertEqual(manifest["license"], "MIT")

        keywords = manifest["keywords"]
        self.assertIsInstance(keywords, list)
        self.assertTrue(1 <= len(keywords) <= 10)
        self.assertTrue(all(isinstance(k, str) and k.strip() and k == k.lower() for k in keywords))

        # 2. assets/logo.svg 128x128 + transparent margin + dual-theme border
        svg_root = ET.fromstring((ROOT / "assets" / "logo.svg").read_text(encoding="utf-8"))
        self.assertEqual(svg_root.attrib.get("width"), "128")
        self.assertEqual(svg_root.attrib.get("height"), "128")
        self.assertEqual(svg_root.attrib.get("viewBox"), "0 0 128 128")
        g_nodes = [el for el in svg_root.iter() if el.tag.endswith("}g") or el.tag == "g"]
        self.assertTrue(any(g.attrib.get("transform") == "translate(12, 12) scale(1.625)" for g in g_nodes))
        rect_nodes = [el for el in svg_root.iter() if el.tag.endswith("}rect") or el.tag == "rect"]
        self.assertTrue(any(r.attrib.get("stroke") == "#A855F7" for r in rect_nodes))

        # 3. skills/token-audit/SKILL.md frontmatter + new MCP namespace
        skill_txt = (ROOT / "skills" / "token-audit" / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_txt.startswith("---\n"))
        fm = skill_txt.split("\n---\n", 1)[0]
        self.assertIn("name: token-audit", fm)
        self.assertRegex(fm, r"(?m)^description:\s+\S+")
        self.assertIn("token-autopsy_autopsy", skill_txt)
        self.assertNotIn("antigravity-token-autopsy_autopsy", skill_txt)

        # 4. mcp_config.json + scripts/launch.mjs structure & executable bit
        mcp_cfg = json.loads((ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        autopsy_srv = mcp_cfg["mcpServers"]["autopsy"]
        self.assertEqual(autopsy_srv["command"], "node")
        self.assertEqual(autopsy_srv["args"], ["${PLUGIN_ROOT}/scripts/launch.mjs"])

        launcher = ROOT / "scripts" / "launch.mjs"
        self.assertTrue(launcher.is_file())
        raw_launcher = launcher.read_bytes()
        self.assertTrue(raw_launcher.startswith(b"#!/usr/bin/env node\n"))
        self.assertIn(b'"-B"', raw_launcher)
        if os.name == "posix":
            self.assertNotEqual(launcher.stat().st_mode & 0o111, 0)
        git_bin = shutil.which("git")
        if (ROOT / ".git").exists() and git_bin:
            git_mode = subprocess.run(
                [git_bin, "-C", str(ROOT), "ls-files", "--stage", "scripts/launch.mjs"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(git_mode.returncode, 0, msg=git_mode.stderr)
            self.assertTrue(
                git_mode.stdout.strip().startswith("100755 "),
                msg=f"Expected 100755 mode for scripts/launch.mjs, got: {git_mode.stdout!r}",
            )

        # 5. End-to-end MCP JSON-RPC round-trip via node scripts/launch.mjs --demo
        node_bin = shutil.which("node")
        if node_bin:
            clean_env = dict(os.environ)
            clean_env.pop("TOKEN_AUTOPSY_PYTHON", None)
            reqs = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}},
                {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "ui://token-autopsy/app.html"}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_autopsy", "arguments": {}}},
            ]
            inp = ("\n".join(json.dumps(r) for r in reqs) + "\n").encode("utf-8")
            proc = subprocess.run(
                [node_bin, str(launcher), "--demo"],
                input=inp,
                env=clean_env,
                capture_output=True,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8", "replace"))
            self.assertEqual(proc.stderr.strip(), b"")
            by_id = {json.loads(ln)["id"]: json.loads(ln) for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()}
            self.assertEqual(by_id[1]["result"]["serverInfo"], {"name": "token-autopsy", "version": "1.3.0"})
            self.assertIn("open_autopsy", [t["name"] for t in by_id[2]["result"]["tools"]])
            self.assertEqual(by_id[3]["result"]["resources"][0]["uri"], "ui://token-autopsy/app.html")
            html_text = by_id[4]["result"]["contents"][0]["text"]
            self.assertIn("token-autopsy", html_text)
            self.assertIn("1.3.0", html_text)
            self.assertTrue(by_id[5]["result"]["structuredContent"]["demo"])

    def test_13_plan_execute_handoffs_excluded_from_manual_swap_tax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            pe_log = gdir / "antigravity" / "brain" / "peconv-1111" / ".system_generated" / "logs" / "transcript.jsonl"
            pe_log.parent.mkdir(parents=True)
            rows = [
                {"type": "USER_INPUT", "content": "<USER_REQUEST>Build feature X</USER_REQUEST>", "created_at": now_iso},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 10_000,
                    "cache_read_tokens": 210_000,
                    "output_tokens": 2_000,
                    "tool_calls": [{"name": "exit_plan_mode", "arguments": {}}],
                    "created_at": now_iso,
                },
                {"type": "GENERIC", "content": "approved", "created_at": now_iso},
                # Forward PE handoff: ctx 220K -> 225K (gen_delta=5K, true_miss=115K)
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 120_000, "cache_read_tokens": 105_000, "output_tokens": 1_000, "created_at": now_iso},
                # Executor grows ctx to 265K
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 20_000, "cache_read_tokens": 245_000, "output_tokens": 1_000, "created_at": now_iso},
                # Return PE handoff: ctx 270K, Neon last seen at 220K -> unread_exec=50K, true_miss=0; also triggers exit_plan_mode
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 50_000,
                    "cache_read_tokens": 220_000,
                    "output_tokens": 1_200,
                    "tool_calls": [{"name": "exit_plan_mode", "arguments": {}}],
                    "created_at": now_iso,
                },
                # Next forward PE handoff has in=10K (< SWAP_INPUT_SPIKE=50K), not counted
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 10_000, "cache_read_tokens": 265_000, "output_tokens": 800, "created_at": now_iso},
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 20_000, "cache_read_tokens": 275_000, "output_tokens": 800, "created_at": now_iso},
                # Return PE handoff after TTL expiry: ctx 300K, Neon last seen at 270K -> unread_exec=30K, true_miss=170K
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 200_000, "cache_read_tokens": 100_000, "output_tokens": 1_000, "created_at": now_iso},
                # Manual swap at ctx=300K without exit_plan_mode -> MUST count as manual swap
                {"type": "PLANNER_RESPONSE", "model": "claude-opus-5-5-high", "input_tokens": 150_000, "cache_read_tokens": 150_000, "output_tokens": 1_000, "created_at": now_iso},
            ]
            pe_log.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8")

            rep = autopsy.load_autopsy_report(days=7, gemini_dir=gdir, demo=False)
            ms = rep["culprits"]["model_swap"]
            self.assertEqual(ms["swaps"], 1)
            self.assertEqual(ms["wasted_input_tokens"], 150_000)
            self.assertEqual(ms["plan_exec_handoffs"], 3)
            self.assertEqual(ms["plan_exec_input_tokens"], 370_000)
            self.assertEqual(ms["plan_exec_prefix_miss_tokens"], 285_000)
            self.assertEqual(rep["recent"][0]["swap_count"], 1)
            self.assertEqual(rep["recent"][0]["plan_exec_handoffs"], 3)

            summary = server._format_text_summary(rep)
            self.assertIn("1 manual high-ctx swaps", summary)
            self.assertIn("3 cost-saving Plan-Exec handoffs excluded", summary)

            # Pure Plan-Execute session (0 manual swaps) must receive 0 swap penalty in health_score
            gdir2 = Path(tmp) / "pure_pe"
            pure_log = gdir2 / "antigravity" / "brain" / "purepe-2222" / ".system_generated" / "logs" / "transcript.jsonl"
            pure_log.parent.mkdir(parents=True)
            pure_log.write_text("\n".join(json.dumps(x) for x in rows[:-1]), encoding="utf-8")
            rep_pure = autopsy.load_autopsy_report(days=7, gemini_dir=gdir2, demo=False)
            self.assertEqual(rep_pure["culprits"]["model_swap"]["swaps"], 0)
            self.assertEqual(rep_pure["culprits"]["model_swap"]["plan_exec_handoffs"], 3)
            self.assertGreater(rep_pure["health_score"], rep["health_score"])

            # Low-ctx (<100K) forward exit_plan_mode handoff, followed by compaction shrinkage & >=100K return
            gdir3 = Path(tmp) / "low_then_compact"
            low_log = gdir3 / "antigravity" / "brain" / "lowpe-3333" / ".system_generated" / "logs" / "transcript.jsonl"
            low_log.parent.mkdir(parents=True)
            low_rows = [
                {"type": "USER_INPUT", "content": "Low ctx start", "created_at": now_iso},
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 20_000,
                    "cache_read_tokens": 30_000,
                    "output_tokens": 500,
                    "tool_calls": [{"name": "exit_plan_mode", "arguments": {}}],
                    "created_at": now_iso,
                },
                # Forward at ctx=50K (<100K): records pair, not counted as swap
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 55_000, "cache_read_tokens": 10_000, "output_tokens": 500, "created_at": now_iso},
                # Executor hits 150K, then compaction/return shrinks Neon ctx from 50K? Wait: grows to 150K -> return at 120K? Wait: let's test return at 150K after Neon saw 180K (compacted ctx < prev_same_ctx)
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 20_000, "cache_read_tokens": 130_000, "output_tokens": 500, "created_at": now_iso},
                # Return PE at ctx=160K (>=100K prev_ctx=150K, it=60K>=50K) -> unread_exec=110K, true_miss=0
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 60_000, "cache_read_tokens": 100_000, "output_tokens": 500, "created_at": now_iso},
                # Switch to hydrogen at 160K via manual or PE, then compact down to 110K
                {
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 20_000,
                    "cache_read_tokens": 160_000,
                    "output_tokens": 500,
                    "tool_calls": [{"name": "exit_plan_mode", "arguments": {}}],
                    "created_at": now_iso,
                },
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-xhigh", "input_tokens": 5_000, "cache_read_tokens": 180_000, "output_tokens": 500, "created_at": now_iso},
                # Compacted return: ctx=110K < prev_same_ctx(180K) -> unread_exec clamped to 0, true_miss=60K
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 60_000, "cache_read_tokens": 50_000, "output_tokens": 500, "created_at": now_iso},
            ]
            low_log.write_text("\n".join(json.dumps(x) for x in low_rows), encoding="utf-8")
            rep_low = autopsy.load_autopsy_report(days=7, gemini_dir=gdir3, demo=False)
            self.assertEqual(rep_low["culprits"]["model_swap"]["swaps"], 0)
            self.assertEqual(rep_low["culprits"]["model_swap"]["plan_exec_handoffs"], 2)
            self.assertEqual(rep_low["culprits"]["model_swap"]["plan_exec_prefix_miss_tokens"], 60_000)


if __name__ == "__main__":
    unittest.main()
