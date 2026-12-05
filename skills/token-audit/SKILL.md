---
name: token-audit
description: Diagnose why your Google Antigravity weekly token quota is draining fast. Uses the bundled Token Autopsy MCP tool to quantify the 4 hidden culprits (Marathon Context Snowball, Model-Swap Cache Tax, Runaway Subagent Media Leaks, Hidden Config & Thinking Overhead) and deliver an actionable, prioritized token-saving prescription.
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

2. **Deliver a 4-Culprit Diagnostic Report**
   Present the real numbers returned by `open_autopsy` in a concise table, ranking culprits by impact:
   - **Culprit 1 — Marathon Context Snowball**: Sessions with `>= 150` steps or `>= 200K` peak context and the % of weekly new tokens they consumed.
   - **Culprit 2 — Model-Swap Cache Tax**: High-context (`>= 100K`) mid-session model switches and total uncached input tokens burned by KV cache misses.
   - **Culprit 3 — Subagent & Media Leaks**: Total screenshots/media attached and the worst low-cache anomaly session.
   - **Culprit 4 — Hidden Config & Thinking Overhead**: Estimated fixed per-turn system prompt overhead (`GEMINI.md` + installed plugins + skills) and `thinking` vs `output` expansion ratio.

3. **Prescribe Top 3 Immediate Fixes (Prioritized)**
   Only recommend fixes backed by the user's actual numbers:
   - If Marathon share `>= 30%`: Instruct the user to click **Smart Handoff (New Session)** inside the Token Autopsy side pane or run `/compact` before hitting 100 steps.
   - If Model-Swap waste `>= 300K`: Advise locking one model per long session and starting a fresh session when switching reasoning tiers.
   - If Media `>= 100`: Recommend setting explicit completion caps on browser/vision subagents.
   - If Thinking ratio `>= 2.5x` or fixed overhead `>= 6K/turn`: Suggest switching to Medium/Low effort for routine edits and disabling unused MCP plugins.
