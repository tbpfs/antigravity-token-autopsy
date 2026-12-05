---
name: token-audit
description: Diagnose why your Google Antigravity weekly token quota is draining fast. Uses the bundled Token Autopsy MCP tool to quantify the 4 hidden culprits (Marathon Context Snowball, Model-Swap Cache Tax, Runaway Subagent Media Leaks, Hidden Config & Thinking Overhead) plus Effort Tier burn breakdown and deliver an actionable, prioritized token-saving prescription.
---

# Antigravity Token Audit (`token-audit`)

Use this skill whenever the user asks:
- "Why am I burning so many tokens?" / "分析我為什麼耗這麼多 token"
- "Audit my Antigravity token usage / quota"
- "Which session or subagent ate my weekly limit?"

## Procedure

1. **Run the local autopsy tool**
   - Call `open_autopsy` on the `antigravity-token-autopsy_autopsy` MCP server (default `days: 7`).
   - This opens/updates the interactive **Token Autopsy** side pane AND returns a compact structured summary without dumping raw logs into the chat context.

2. **Handle Empty or Demo States Clearly**
   - If `demo` is `true`, explicitly state that the numbers shown are **100% synthetic demo telemetry** (safe for previews/screenshots), and advise toggling off `Demo` mode if the user meant to inspect real logs.
   - If `total_conversations == 0` (and `health_score` is `None`), inform the user cleanly that no local Antigravity transcripts were found in the selected window rather than inventing diagnoses.

3. **Deliver a 4-Culprit + Effort Tier Diagnostic Report**
   Present the real numbers returned by `open_autopsy` in a concise table, ranking culprits by impact:
   - **Culprit 1 — Marathon Context Snowball**: Sessions with `>= 150` steps or `>= 200K` peak context and the % of window new tokens they consumed.
   - **Culprit 2 — Model-Swap Cache Tax**: High-context (`>= 100K`) mid-session model switches and total uncached input tokens burned by KV cache misses.
   - **Culprit 3 — Subagent & Media Leaks**: Total screenshots/media attached, number of anomaly sessions, and the worst low-cache subagent ID.
   - **Culprit 4 — Hidden Config & Thinking Overhead**: Estimated fixed per-turn system prompt overhead (`GEMINI.md` + installed plugins + skills) and `thinking` vs `output` expansion ratio.
   - **Effort Tier Breakdown**: Summarize `effort_breakdown` (e.g., `%` share from `Extra High` / `High` vs `Medium` / `Low`).

4. **Prescribe Top 3 Immediate Fixes (Prioritized)**
   Only recommend fixes backed by the user's actual numbers:
   - If Marathon share `>= 30%`: Instruct the user to click **Smart Handoff (New Session)** inside the Token Autopsy side pane or run `/compact` before hitting 100 steps.
   - If Model-Swap waste `>= 300K`: Advise locking one model per long session and starting a fresh session when switching reasoning tiers.
   - If Media `>= 100` or `leak_count >= 1`: Recommend setting explicit step/completion caps on browser/vision subagents.
   - If Thinking ratio `>= 2.5x`, fixed overhead `>= 6K/turn`, or `High`/`Extra High` tier share `>= 50%`: Suggest switching to Medium/Low effort for routine edits and disabling unused MCP plugins.
