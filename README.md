<p align="center">
  <img src="assets/logo.svg" width="84" alt="Antigravity Token Autopsy Logo" />
</p>

<h1 align="center">Antigravity Token Autopsy</h1>

<p align="center">
  <b>English</b> · <a href="README.zh-TW.md">繁體中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/dependencies-0%20(Python%20stdlib)-22c55e?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/network-0%20calls%20(100%25%20local)-0ea5e9?style=flat-square" alt="100% Offline" />
  <img src="https://img.shields.io/badge/Antigravity-MCP%20App%20%2B%20Skill-a855f7?style=flat-square" alt="MCP App + Skill" />
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="MIT License" />
</p>

> **Your Antigravity weekly quota didn't vanish randomly.**  
> **Find the 4 hidden culprits burning 60%+ of your tokens — in 10 seconds, 100% offline, with zero dependencies.**

<p align="center">
  <img src="assets/preview-demo.svg" width="100%" alt="Antigravity Token Autopsy — 4 Culprits, 7-Day Combo Chart, and One-Click Smart Handoff Preview (Synthetic Demo Data)" />
</p>

---

## Why Not Another Token Dashboard?

There are already dozens of dashboards that show *how many* tokens you burned. Knowing you spent 150M tokens doesn't tell you **what caused the bleed** or **how to stop it**.

**Antigravity Token Autopsy** is a forensic **MCP App (`aux_pane` + `global`) + Skill (`token-audit`)** built strictly with **Python 3.10+ standard library** (no `node_modules`, no Node 22 requirement, no background daemons, no external network calls).

It inspects your local `transcript.jsonl` logs and surfaces the **4 hidden quota killers**:

| Culprit | What It Catches | Actionable Cure |
| :--- | :--- | :--- |
| **1. Marathon Context Snowball** | Long sessions (`>= 150` steps or `>= 200K` context) silently eating 50–70% of your weekly new tokens | Red-alert tagging + **One-click Smart Handoff** (`target: "new"`) |
| **2. Model-Swap Cache Tax** | Switching models mid-conversation at `>= 100K` context, invalidating KV cache and burning millions of uncached input tokens | Exact count of high-context swaps & wasted input tokens |
| **3. Subagent & Media Leaks** | Invisible background/browser subagents looping screenshots with terrible cache hit rates (`< 60%`) | Pinpoints the exact leaking subagent ID & media count |
| **4. Hidden Config & Thinking Tax** | Fixed per-turn overhead from `GEMINI.md`, enabled plugins, and skills + `thinking` vs `output` bloat ratio | Shows fixed per-turn tax and reasoning expansion multiplier |

---

## Key Features

- **🔬 4-Culprit Forensic Cards + Health Score (0–100)** — Instantly see which habit is costing you the most quota.
- **📈 Interactive 7-Day Combo Chart (Pure SVG)** — Daily new tokens (`In + Out`) as bars overlaid with a toggleable `Steps` / `Cache Hit %` line.
- **✂️ One-Click Smart Handoff (`target: "new"`)** — Stop marathon snowballing with one click: distills the tail of a heavy session and opens a fresh Antigravity conversation (with clipboard fallback in global view).
- **🧪 Instant `--demo` Privacy Mode** — Toggle synthetic data directly from the top bar (or run with `--demo`) to record safe screenshots and demo videos without exposing real project titles.
- **🌐 Bilingual UI (`EN` / `繁中`)** — Auto-detects host locale with one-click toggle.
- **🧠 Bundled `token-audit` Skill** — Just ask *"Why am I burning so many tokens?"* in chat and Antigravity runs the full forensic prescription automatically.

---

## Security & Privacy Model (`🟢 Read-Only Local`)

- **Zero external network calls**: No `urllib`, `requests`, `http.client`, or `socket` imports anywhere in the codebase (enforced by automated unit tests).
- **Zero third-party dependencies**: Pure Python 3.10+ standard library + self-contained single-file HTML/SVG UI running inside Antigravity's sandboxed `default-src 'none'` iframe.
- **Read-only local inspection**: Reads only token metadata from `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` and directory counts under `~/.gemini/config/`. Never reads credentials, `.env` files, or API keys.

---

## Quick Install (30 Seconds)

Clone or copy this repository into your Antigravity plugins folder:

```bash
git clone https://github.com/tbpfs/antigravity-token-autopsy.git ~/.gemini/config/plugins/antigravity-token-autopsy
```

On Windows PowerShell:

```powershell
git clone https://github.com/tbpfs/antigravity-token-autopsy.git "$env:USERPROFILE\.gemini\config\plugins\antigravity-token-autopsy"
```

Then open Antigravity:
1. Click **`+`** in the right auxiliary pane and pick **Token Autopsy** (or open **Token Autopsy** full-page from the left sidebar).
2. Or ask in chat: **`Audit why I'm burning so many tokens`** (triggers the bundled `token-audit` skill).

### Preview Safely With `--demo`
Click the **`Demo`** button in the top-right corner of the panel at any time, or launch the server directly in demo mode:

```bash
python server/server.py --demo
```

---

## Run Tests

```bash
python -m unittest discover -s tests -v
```

Includes unit tests for all 4 culprit detectors, Smart Handoff path-traversal protection, full MCP stdio JSON-RPC protocol checks, and a static security scan verifying zero network imports or hardcoded user paths.

---

## Author & Related Resources

Created by **Purple Maple (紫楓)** — exploring practical AI engineering, local LLM pipelines, and Antigravity MCP Apps:
- Official Site: [ai-purplemaple.com](https://ai-purplemaple.com)
- AI Engineering Guides & Case Studies: [learn.ai-purplemaple.com](https://learn.ai-purplemaple.com)
- X: [@tbpfs1](https://x.com/tbpfs1)
