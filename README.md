<p align="center">
  <img src="assets/logo.svg" width="84" alt="Antigravity Token Autopsy Logo" />
</p>

<h1 align="center">Antigravity Token Autopsy</h1>

<p align="center">
  <b>English</b> · <a href="README.zh-TW.md">繁體中文</a> · <a href="https://tbpfs.github.io/antigravity-token-autopsy/">Docs Site</a> · <a href="https://tbpfs.github.io/antigravity-token-autopsy/zh-hant.html">中文說明頁</a>
</p>

<p align="center">
  <img src="docs/images/hero.webp" width="760" alt="Antigravity Token Autopsy mascot inspecting token quota diagnostics" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/dependencies-0%20(Python%20stdlib)-22c55e?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/network-0%20calls%20(100%25%20local)-0ea5e9?style=flat-square" alt="100% Offline" />
  <img src="https://img.shields.io/badge/Antigravity-MCP%20App%20%2B%20Skill-a855f7?style=flat-square" alt="MCP App + Skill" />
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="MIT License" />
</p>

> **Your Antigravity weekly quota didn't vanish randomly.**  
> **Find the 4 hidden culprits burning 60%+ of your tokens — in seconds, 100% offline, with zero dependencies.**

<p align="center">
  <img src="assets/preview-demo.svg" width="100%" alt="Antigravity Token Autopsy — 4 Culprits, Effort Tier Breakdown, 7-Day Combo Chart, and One-Click Smart Handoff Preview (Synthetic Demo Data)" />
</p>

<p align="center">
  🎬 <b>Watch Live Demo:</b> <a href="https://youtu.be/Jyfxb6MwXzA">16:9 Full Walkthrough (2m 12s)</a> · <a href="https://youtube.com/shorts/OIXdrpJNdRE">9:16 Quick Shorts (49s)</a>
</p>

---

## Why Not Another Token Dashboard?

There are already dozens of dashboards that show *how many* tokens you burned. Knowing you spent 150M tokens doesn't tell you **what caused the bleed** or **how to stop it**.

**Antigravity Token Autopsy** is a forensic **MCP App (`aux_pane` + `global`) + Skill (`token-audit`)** powered by **Python 3.10+ standard library** (no `node_modules`, no `npm install`, no background daemons, no external network calls).

It inspects your local `transcript.jsonl` logs strictly within the selected window (`days`, default `7`) and surfaces the **4 hidden quota killers + Effort Tier burn**:

| Culprit | What It Catches | Actionable Cure |
| :--- | :--- | :--- |
| **1. Marathon Context Snowball** | Long sessions (`>= 150` steps or `>= 200K` ctx) silently eating 50–70% of your weekly new tokens | Red-alert tagging + **One-click Smart Handoff** (`target: "new"`) |
| **2. Model-Swap Cache Tax** | Switching models manually mid-conversation at `>= 100K` context, invalidating KV cache (cost-saving **Plan-Execute** `exit_plan_mode` handoffs are excluded from the penalty and tracked with true TTL/cold miss) | Exact count of manual swaps & Plan-Exec TTL miss |
| **3. Subagent & Media Leaks** | Invisible background/browser subagents looping screenshots or hitting poor cache hit rates (`< 60%`) | Pinpoints the exact leaking subagent ID, media count & cache % |
| **4. Hidden Config & Thinking Tax** | Fixed per-turn overhead from `GEMINI.md`, enabled plugins, and skills + `thinking` vs `output` bloat + **Effort Tier share (`Extra High` / `High` / `Medium` / `Low`)** | Shows fixed per-turn tax & which effort tier drains your weekly cap |

---

## Key Features

- **🔬 4-Culprit Forensic Cards + Health Score (0–100)** — Instantly see which habit is costing you the most quota (shows `--` when no recent transcripts exist).
- **⚡ Effort Tier Burn Breakdown** — See how much of your weekly burn came from `Extra High` / `High` vs `Medium` / `Low` settings.
- **📈 Interactive Trend Chart (Pure SVG)** — Daily new tokens (`In + Out`) overlaid with toggleable `Steps` / `Cache Hit %` (keyboard, touch & light/dark theme friendly).
- **✂️ One-Click Smart Handoff (`target: "new"`)** — Stop marathon snowballing with one click: distills a redacted tail handoff and launches a clean Antigravity session (with honest clipboard/manual fallback).
- **📤 One-Click Anonymized Share Card** — Copy a zero-privacy forensic summary (no titles, IDs, or paths) to share on Reddit or X.
- **🧪 Instant `--demo` Privacy Mode** — Toggle synthetic data directly from the top bar (or launch with `--demo`) for safe screenshots and demo videos.
- **🌐 Bilingual UI (`EN` / 繁中)** + **Bundled `token-audit` Skill** — Just ask *"Why am I burning so many tokens?"* in chat.

---

## Security & Privacy Model (`🟢 Read-Only Local`)

- **Zero external network calls**: No `urllib`, `requests`, `http.client`, `socket`, `node:http`/`node:https`/`node:net`, `fetch`, or `WebSocket` anywhere in the launcher, backend, or UI (enforced by automated static security tests).
- **Zero third-party dependencies**: Pure Python 3.10+ standard library + a zero-dependency Node.js launcher (`scripts/launch.mjs` using built-ins only — 0 `node_modules`, 0 network calls) + self-contained single-file HTML/SVG UI running inside Antigravity's default `default-src 'none'` sandboxed iframe with zero external domains opened.
- **Transparent local inspection & redaction**: Reads local `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` token counters, plus truncated local session titles/tail messages solely for UI display and optional Smart Handoff (with automatic API key/token/user-path redaction), alongside directory counts under `~/.gemini/config/`. Never reads `.env` files, credentials, or external directories, and never transmits data outside your machine.

---

## Quick Install (30 Seconds)

**Prerequisites:**
- **Python 3.10+** installed (the cross-platform launcher automatically probes `python`, `py -3`, `python3`, and standard Homebrew/system paths — or set `TOKEN_AUTOPSY_PYTHON` to pin an exact Python executable).
- **Node.js** available on `PATH` (used solely by the zero-dependency `scripts/launch.mjs` wrapper to detect Python across Windows, macOS, and Linux without `sed` — still 0 `node_modules`, 0 `npm install`, 0 network calls).

### Recommended: Official 1-Liner (`agy plugin install`, macOS / Linux / Windows)

```bash
agy plugin install https://github.com/tbpfs/antigravity-token-autopsy
```

Works cleanly across Windows, macOS, and Linux with zero `sed` hacks, and syncs across Antigravity App, CLI, and IDE.

> **Upgrading from v1.1.x manual `git clone`?**  
> v1.2.0 renames the plugin namespace from `antigravity-token-autopsy` to `token-autopsy` to comply with Antigravity Marketplace rules. Remove the legacy folder first so both versions aren't loaded side-by-side:
> - **macOS / Linux:** `rm -rf ~/.gemini/config/plugins/antigravity-token-autopsy`
> - **Windows PowerShell:** `Remove-Item -Recurse -Force "$env:USERPROFILE\.gemini\config\plugins\antigravity-token-autopsy"`

<details>
<summary>Alternative: Manual <code>git clone</code> or Python-only setup (without Node.js)</summary>

#### Option A — Manual `git clone` (no `sed` needed)

**macOS / Linux:**
```bash
git clone https://github.com/tbpfs/antigravity-token-autopsy.git ~/.gemini/config/plugins/token-autopsy
```

**Windows PowerShell:**
```powershell
git clone https://github.com/tbpfs/antigravity-token-autopsy.git "$env:USERPROFILE\.gemini\config\plugins\token-autopsy"
```

#### Option B — Without Node.js (call Python directly)

If you prefer not to have Node.js on `PATH`, clone the repo as shown above and edit `mcp_config.json` inside the plugin folder to call Python directly:

```json
{
  "mcpServers": {
    "autopsy": {
      "command": "python3",
      "args": ["-B", "${PLUGIN_ROOT}/server/server.py"]
    }
  }
}
```
*(Use `"command": "python"` on Windows if `python3` is not aliased.)*

</details>

Then open (or reload/restart) Antigravity:
1. Click **`+`** in the right auxiliary pane and pick **Token Autopsy** (or open **Token Autopsy** full-page from the left sidebar).
2. Or ask in chat: **`Audit why I'm burning so many tokens`** (triggers the bundled `token-audit` skill).

### Preview Safely With `--demo`
Click the **`Demo`** button in the top bar at any time, or launch the server directly in demo mode:

```bash
node scripts/launch.mjs --demo         # Cross-platform via zero-dep launcher
python3 -B server/server.py --demo     # Direct Python (use `python` on Windows)
```

---

## Run Tests

```bash
python3 -B -m unittest discover -s tests -v   # macOS / Linux (use `python` on Windows)
agy plugin validate --strict .
```

Includes unit, Marketplace compliance, and security tests for cross-week time-window isolation, Python 3.10 RFC3339Nano timestamps, all 4 culprit detectors, Effort Tier breakdown, secret redaction & symlink path-traversal protection, `--demo` preservation, MCP stdio JSON-RPC round-trips (including end-to-end `node scripts/launch.mjs --demo`), `plugin.json` / `logo.svg` / `SKILL.md` / `100755` validation, and a static zero-network security scan across `.py`, `.mjs`/`.js`, and `app.html`.

---

## Go Deeper & Support

Created by **Purple Maple (紫楓)** — practical AI engineering, local LLM pipelines, and self-evolving coding workflows:
- **Estimate Equivalent Direct API Bill (USD)**: [TokenBench Lab (radar.ai-purplemaple.com/en/)](https://radar.ai-purplemaple.com/en/) — live LiteLLM pricing calculator with Cache Read support
- **Save 60% Quota Guide & Case Studies**: [learn.ai-purplemaple.com](https://learn.ai-purplemaple.com)
- **Official Site & Tools**: [ai-purplemaple.com](https://ai-purplemaple.com)
- **X / Updates**: [@tbpfs1](https://x.com/tbpfs1)
- **Saved your weekly quota?** Star the repo, share your anonymized card, or reach out at `commission@ai-purplemaple.com` for team AI workflow & token audit setups.
