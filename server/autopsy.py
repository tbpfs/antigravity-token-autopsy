"""Core local Token Autopsy engine for Google Antigravity.

Zero external dependencies, zero network calls, read-only local telemetry.
Diagnoses the 4 hidden culprits draining weekly Antigravity quotas:
  1. Marathon Context Snowball (long sessions >= 150 steps or >= 200K ctx)
  2. Model-Swap Cache Tax (switching models at >= 100K ctx -> KV cache miss)
  3. Runaway Subagent & Media Leaks (excessive screenshots / low cache hit)
  4. Hidden Config Overhead & Thinking Bloat (GEMINI.md + plugins + skills + thinking ratio)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

# In-memory parsed transcript cache: path_str -> (mtime_ns, size, parsed_dict)
_CACHE: dict[str, tuple[int, int, dict[str, Any]]] = {}

_SAFE_CID_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")

MARATHON_STEPS_THRESHOLD = 150
MARATHON_CTX_THRESHOLD = 200_000
MEDIA_ALERT_THRESHOLD = 200
SWAP_CTX_THRESHOLD = 100_000
SWAP_INPUT_SPIKE = 50_000


def get_gemini_dir(override: Path | None = None) -> Path:
    if override is not None:
        return override
    env = os.environ.get("GEMINI_DIR")
    return Path(env).expanduser() if env else (Path.home() / ".gemini")


def pretty_model(raw: str) -> str:
    if not raw or raw == "unknown":
        return "Unknown"
    parts = raw.split("-")
    effort_map = {
        "xhigh": "(Extra High)",
        "high": "(High)",
        "medium": "(Medium)",
        "low": "(Low)",
    }
    suffix = ""
    if parts and parts[-1].lower() in effort_map:
        suffix = " " + effort_map[parts.pop().lower()]
    return " ".join(p.capitalize() for p in parts) + suffix


def _clean_user_text(raw: Any, limit: int = 48) -> str:
    txt = str(raw or "").replace("<USER_REQUEST>", "").replace("</USER_REQUEST>", "")
    cleaned = " ".join(txt.split()).strip()
    return cleaned[:limit]


def _parse_transcript(path: Path, tz: timezone) -> dict[str, Any]:
    st = path.stat()
    key = str(path)
    cached = _CACHE.get(key)
    if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]

    cid = path.parent.parent.parent.name
    mtime = datetime.fromtimestamp(st.st_mtime, tz)

    c_in = c_cache = c_out = c_steps = c_media = max_ctx = 0
    swap_count = 0
    swap_waste = 0
    thinking_chars = 0
    output_chars = 0
    first_user = ""
    prev_model = ""
    prev_ctx = 0

    by_day: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # in, cache, out, steps
    by_model_day: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0, 0])

    try:
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                obj = json.loads(ln)
            except Exception:
                continue

            if not first_user and obj.get("type") == "USER_INPUT" and obj.get("content"):
                first_user = _clean_user_text(obj["content"], 48)

            media = obj.get("media")
            if isinstance(media, list) and media:
                c_media += len(media)

            thinking = obj.get("thinking")
            if thinking:
                thinking_chars += len(str(thinking))
            if obj.get("type") == "PLANNER_RESPONSE" and obj.get("content"):
                output_chars += len(str(obj["content"]))

            it = int(obj.get("input_tokens") or 0)
            ct = int(obj.get("cache_read_tokens") or 0)
            ot = int(obj.get("output_tokens") or 0)
            if not (it or ct or ot):
                continue

            c_in += it
            c_cache += ct
            c_out += ot
            c_steps += 1
            ctx = it + ct
            if ctx > max_ctx:
                max_ctx = ctx

            raw_model = str(obj.get("model") or "")
            if (
                prev_model
                and raw_model
                and raw_model != prev_model
                and prev_ctx >= SWAP_CTX_THRESHOLD
                and it >= SWAP_INPUT_SPIKE
            ):
                swap_count += 1
                swap_waste += it
            if raw_model:
                prev_model = raw_model
            prev_ctx = ctx

            m_label = pretty_model(raw_model or "unknown")
            day_str = mtime.strftime("%Y-%m-%d")
            ts_str = obj.get("created_at", "")
            if ts_str:
                try:
                    dt = datetime.fromisoformat(str(ts_str).replace("Z", "+00:00")).astimezone(tz)
                    day_str = dt.strftime("%Y-%m-%d")
                except Exception:
                    pass

            d_arr = by_day[day_str]
            d_arr[0] += it
            d_arr[1] += ct
            d_arr[2] += ot
            d_arr[3] += 1

            m_arr = by_model_day[(day_str, m_label)]
            m_arr[0] += it
            m_arr[1] += ct
            m_arr[2] += ot
            m_arr[3] += 1
    except Exception:
        pass

    denom = c_in + c_cache
    hit_rate = round((c_cache / denom) * 100.0, 1) if denom > 0 else 0.0

    result = {
        "cid": cid,
        "short_id": cid[:8],
        "mtime": mtime.strftime("%m-%d %H:%M"),
        "mtime_ts": st.st_mtime,
        "title": first_user or f"Subagent / Background ({cid[:8]})",
        "is_subagent": not bool(first_user),
        "in": c_in,
        "cache": c_cache,
        "out": c_out,
        "net": c_in + c_out,
        "steps": c_steps,
        "max_ctx": max_ctx,
        "media": c_media,
        "hit_rate": hit_rate,
        "swap_count": swap_count,
        "swap_waste": swap_waste,
        "thinking_chars": thinking_chars,
        "output_chars": output_chars,
        "by_day": dict(by_day),
        "by_model_day": {f"{k[0]}||{k[1]}": v for k, v in by_model_day.items()},
    }
    _CACHE[key] = (st.st_mtime_ns, st.st_size, result)
    return result


def _scan_config_overhead(gemini_dir: Path) -> dict[str, Any]:
    """Read-only metadata count of local GEMINI.md, plugins, and skills (never reads secrets)."""
    gemini_md = gemini_dir / "GEMINI.md"
    gemini_bytes = gemini_md.stat().st_size if gemini_md.is_file() else 0

    plugins_dir = gemini_dir / "config" / "plugins"
    plugin_count = 0
    if plugins_dir.is_dir():
        try:
            plugin_count = sum(1 for d in plugins_dir.iterdir() if d.is_dir())
        except OSError:
            plugin_count = 0

    skills_dir = gemini_dir / "config" / "skills"
    skill_count = 0
    if skills_dir.is_dir():
        try:
            skill_count = sum(1 for d in skills_dir.iterdir() if d.is_dir())
        except OSError:
            skill_count = 0

    # Conservative estimate of fixed per-turn system prompt overhead:
    # ~1 token per 3 bytes of multilingual GEMINI.md + ~450 tokens/plugin tool schemas + ~65 tokens/skill desc
    est_tokens = int(gemini_bytes / 3) + (plugin_count * 450) + (skill_count * 65)
    return {
        "gemini_md_bytes": gemini_bytes,
        "plugin_count": plugin_count,
        "skill_count": skill_count,
        "estimated_turn_overhead": est_tokens,
    }


def _severity(val: float, high: float, med: float) -> str:
    if val >= high:
        return "high"
    if val >= med:
        return "med"
    return "low"


def load_autopsy_report(
    days: int = 7,
    gemini_dir: Path | None = None,
    demo: bool = False,
) -> dict[str, Any]:
    if demo:
        return build_demo_report(days=days)

    days = max(1, min(int(days or 7), 30))
    tz = datetime.now().astimezone().tzinfo or timezone.utc
    now = datetime.now(tz)
    today_str = now.strftime("%Y-%m-%d")
    day_keys = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    valid_days = set(day_keys)
    cutoff_ts = (now - timedelta(days=days)).timestamp()

    gdir = get_gemini_dir(gemini_dir)
    brain = gdir / "antigravity" / "brain"

    today = {"in": 0, "cache": 0, "out": 0, "steps": 0}
    period = {"in": 0, "cache": 0, "out": 0, "steps": 0}
    daily_map: dict[str, dict[str, int]] = {
        d: {"in": 0, "cache": 0, "out": 0, "steps": 0} for d in day_keys
    }
    models_map: dict[str, dict[str, int]] = defaultdict(
        lambda: {"in": 0, "cache": 0, "out": 0, "steps": 0}
    )

    all_convs: list[dict[str, Any]] = []
    total_swaps = 0
    total_swap_waste = 0
    total_media = 0
    total_thinking_chars = 0
    total_output_chars = 0

    if brain.is_dir():
        for p in brain.glob("*/.system_generated/logs/transcript.jsonl"):
            try:
                if p.stat().st_mtime < cutoff_ts:
                    continue
            except OSError:
                continue
            info = _parse_transcript(p, tz)
            if info["steps"] <= 0:
                continue

            all_convs.append(info)
            total_swaps += info["swap_count"]
            total_swap_waste += info["swap_waste"]
            total_media += info["media"]
            total_thinking_chars += info["thinking_chars"]
            total_output_chars += info["output_chars"]

            for day_str, arr in info["by_day"].items():
                if day_str == today_str:
                    today["in"] += arr[0]
                    today["cache"] += arr[1]
                    today["out"] += arr[2]
                    today["steps"] += arr[3]
                if day_str in valid_days:
                    period["in"] += arr[0]
                    period["cache"] += arr[1]
                    period["out"] += arr[2]
                    period["steps"] += arr[3]
                    dm = daily_map[day_str]
                    dm["in"] += arr[0]
                    dm["cache"] += arr[1]
                    dm["out"] += arr[2]
                    dm["steps"] += arr[3]

            for mk, arr in info["by_model_day"].items():
                day_str, mname = mk.split("||", 1)
                if day_str in valid_days:
                    m = models_map[mname]
                    m["in"] += arr[0]
                    m["cache"] += arr[1]
                    m["out"] += arr[2]
                    m["steps"] += arr[3]

    # Culprit 1: Marathon context snowball
    total_conv_net = sum(c["net"] for c in all_convs) or 1
    marathons = [
        c
        for c in all_convs
        if c["steps"] >= MARATHON_STEPS_THRESHOLD or c["max_ctx"] >= MARATHON_CTX_THRESHOLD
    ]
    marathon_net = sum(c["net"] for c in marathons)
    marathon_share_pct = round((marathon_net / total_conv_net) * 100.0, 1) if all_convs else 0.0

    # Culprit 3: Media / Subagent leaks
    media_leaks = sorted(
        [
            c
            for c in all_convs
            if c["media"] >= 50 or (c["is_subagent"] and c["hit_rate"] < 60.0 and c["steps"] >= 10)
        ],
        key=lambda x: (x["media"], x["net"]),
        reverse=True,
    )
    top_leak = media_leaks[0] if media_leaks else None

    # Culprit 4: Hidden config overhead & thinking ratio
    cfg = _scan_config_overhead(gdir)
    thinking_ratio = (
        round(total_thinking_chars / max(total_output_chars, 1), 1)
        if total_thinking_chars > 0
        else 0.0
    )

    # Sort recent conversations by mtime desc
    recent_sorted = sorted(all_convs, key=lambda x: x["mtime_ts"], reverse=True)[:10]
    recent = [
        {
            "cid": c["cid"],
            "short_id": c["short_id"],
            "mtime": c["mtime"],
            "title": c["title"],
            "is_subagent": c["is_subagent"],
            "in": c["in"],
            "cache": c["cache"],
            "out": c["out"],
            "net": c["net"],
            "steps": c["steps"],
            "max_ctx": c["max_ctx"],
            "media": c["media"],
            "hit_rate": c["hit_rate"],
            "swap_count": c["swap_count"],
            "is_red": (
                c["steps"] >= MARATHON_STEPS_THRESHOLD
                or c["max_ctx"] >= MARATHON_CTX_THRESHOLD
                or c["media"] >= MEDIA_ALERT_THRESHOLD
            ),
        }
        for c in recent_sorted
    ]

    daily_list = []
    for d in day_keys:
        dm = daily_map[d]
        denom = dm["in"] + dm["cache"]
        daily_list.append(
            {
                "date": d[5:],
                "full_date": d,
                "in": dm["in"],
                "cache": dm["cache"],
                "out": dm["out"],
                "net": dm["in"] + dm["out"],
                "steps": dm["steps"],
                "hit_rate": round((dm["cache"] / denom) * 100.0, 1) if denom > 0 else 0.0,
            }
        )

    model_list = [
        {"model": k, **v}
        for k, v in sorted(
            models_map.items(),
            key=lambda kv: kv[1]["in"] + kv[1]["out"],
            reverse=True,
        )[:6]
    ]

    # Health score (0-100): penalize marathon share, model swaps, media leaks, high thinking ratio
    score = 100
    score -= min(35, int(marathon_share_pct * 0.5))
    score -= min(25, total_swaps * 2)
    score -= min(20, 15 if total_media >= 500 else (8 if total_media >= 100 else 0))
    score -= min(20, 12 if cfg["estimated_turn_overhead"] >= 10000 else (6 if cfg["estimated_turn_overhead"] >= 5000 else 0))
    score = max(10, min(100, score))

    return {
        "demo": False,
        "days": days,
        "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "health_score": score,
        "total_conversations": len(all_convs),
        "today": today,
        "period": period,
        "daily": daily_list,
        "culprits": {
            "marathon": {
                "count": len(marathons),
                "total_convs": len(all_convs),
                "net_tokens": marathon_net,
                "share_pct": marathon_share_pct,
                "severity": _severity(marathon_share_pct, 45.0, 20.0),
            },
            "model_swap": {
                "swaps": total_swaps,
                "wasted_input_tokens": total_swap_waste,
                "severity": _severity(total_swap_waste, 2_000_000, 300_000),
            },
            "media_subagent": {
                "total_media": total_media,
                "leak_count": len(media_leaks),
                "top_leak_id": top_leak["short_id"] if top_leak else "",
                "top_leak_media": top_leak["media"] if top_leak else 0,
                "top_leak_hit_rate": top_leak["hit_rate"] if top_leak else 0.0,
                "severity": _severity(total_media, 500, 100),
            },
            "config_thinking": {
                **cfg,
                "thinking_ratio": thinking_ratio,
                "severity": _severity(
                    cfg["estimated_turn_overhead"] + (thinking_ratio * 1500),
                    12_000,
                    6_000,
                ),
            },
        },
        "recent": recent,
        "models": model_list,
    }


def build_handoff_prompt(
    cid: str,
    gemini_dir: Path | None = None,
    demo: bool = False,
    lang: str = "en",
) -> dict[str, Any]:
    """Generate a clean, compact handoff prompt from the tail of a heavy conversation."""
    if demo or cid.startswith("demo-"):
        if lang == "zh":
            prompt = (
                "【精簡交接｜自超長對話切分】\n"
                "- 原對話：demo-001（SaaS Billing Refactor，已達 482 步 / 520K 上下文）\n"
                "- 已完成：完成 Stripe Webhook 冪等重試機制與單元測試。\n"
                "- 待接續：檢查 checkout timeout 邊界條件並執行部署前驗證。\n"
                "- 規則：請勿重讀整個舊紀錄，只讀與上述待辦直接相關的檔案即可。"
            )
        else:
            prompt = (
                "[Smart Handoff from Long Session]\n"
                "- Previous Session: demo-001 (SaaS Billing Refactor — 482 steps / 520K ctx)\n"
                "- Completed: Implemented idempotent Stripe webhook retries and unit tests.\n"
                "- Next Action: Verify checkout timeout edge cases and run pre-release checks.\n"
                "- Guardrail: Do NOT re-read full historical logs; inspect only files required for the next action."
            )
        return {"ok": True, "cid": cid, "prompt": prompt}

    if not _SAFE_CID_RE.match(cid or ""):
        return {"ok": False, "cid": cid, "error": "Invalid conversation ID format."}

    gdir = get_gemini_dir(gemini_dir)
    transcript = gdir / "antigravity" / "brain" / cid / ".system_generated" / "logs" / "transcript.jsonl"
    if not transcript.is_file():
        return {"ok": False, "cid": cid, "error": "Transcript not found for this conversation ID."}

    user_msgs: list[str] = []
    last_assistant = ""
    steps = 0
    for ln in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if obj.get("input_tokens") or obj.get("output_tokens"):
            steps += 1
        t = obj.get("type")
        if t == "USER_INPUT" and obj.get("content"):
            cleaned = _clean_user_text(obj["content"], 160)
            if cleaned:
                user_msgs.append(cleaned)
        elif t == "PLANNER_RESPONSE" and obj.get("content"):
            cleaned = _clean_user_text(obj["content"], 260)
            if cleaned:
                last_assistant = cleaned

    goal = user_msgs[0] if user_msgs else f"Session {cid[:8]}"
    recent_asks = user_msgs[-3:] if len(user_msgs) > 1 else user_msgs

    if lang == "zh":
        lines = [
            f"【精簡交接｜從舊對話 {cid[:8]} 另開乾淨工作階段（原 {steps} 步）】",
            f"- 初始目標：{goal}",
            "- 最近指令：",
        ]
        for msg in recent_asks:
            lines.append(f"  * {msg}")
        if last_assistant:
            lines.append(f"- 上次最後結論摘要：{last_assistant}")
        lines.append("- 請從這個乾淨的上下文直接接續下一步，不需要重讀過往長紀錄。")
    else:
        lines = [
            f"[Smart Handoff | Continuing from session {cid[:8]} ({steps} steps)]",
            f"- Original Goal: {goal}",
            "- Latest User Requests:",
        ]
        for msg in recent_asks:
            lines.append(f"  * {msg}")
        if last_assistant:
            lines.append(f"- Last Assistant Summary: {last_assistant}")
        lines.append("- Continue directly from this clean context without re-reading historical logs.")

    return {"ok": True, "cid": cid, "prompt": "\n".join(lines)}


def build_demo_report(days: int = 7) -> dict[str, Any]:
    """100% synthetic, privacy-safe dataset for screenshots, demo videos, and instant previews."""
    now = datetime.now().astimezone()
    day_keys = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    sample_daily = [
        (14_200_000, 148_000_000, 1_120_000, 920, 91.2),
        (9_800_000, 94_500_000, 740_000, 540, 90.6),
        (4_100_000, 48_200_000, 310_000, 260, 92.2),
        (11_400_000, 132_000_000, 920_000, 680, 92.1),
        (42_800_000, 498_000_000, 3_650_000, 2_890, 92.1),
        (31_500_000, 310_000_000, 2_480_000, 1_940, 90.8),
        (1_380_000, 9_420_000, 118_000, 94, 87.2),
    ]
    daily = []
    for d, (it, ct, ot, st, hr) in zip(day_keys, sample_daily):
        daily.append(
            {
                "date": d[5:],
                "full_date": d,
                "in": it,
                "cache": ct,
                "out": ot,
                "net": it + ot,
                "steps": st,
                "hit_rate": hr,
            }
        )

    return {
        "demo": True,
        "days": days,
        "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "health_score": 42,
        "total_conversations": 148,
        "today": {"in": 1_380_000, "cache": 9_420_000, "out": 118_000, "steps": 94},
        "period": {"in": 115_180_000, "cache": 1_240_120_000, "out": 9_338_000, "steps": 7_324},
        "daily": daily,
        "culprits": {
            "marathon": {
                "count": 8,
                "total_convs": 148,
                "net_tokens": 76_400_000,
                "share_pct": 61.4,
                "severity": "high",
            },
            "model_swap": {
                "swaps": 14,
                "wasted_input_tokens": 4_850_000,
                "severity": "high",
            },
            "media_subagent": {
                "total_media": 3_420,
                "leak_count": 3,
                "top_leak_id": "demo-sub",
                "top_leak_media": 2_840,
                "top_leak_hit_rate": 43.2,
                "severity": "high",
            },
            "config_thinking": {
                "gemini_md_bytes": 9_200,
                "plugin_count": 16,
                "skill_count": 18,
                "estimated_turn_overhead": 11_436,
                "thinking_ratio": 3.4,
                "severity": "high",
            },
        },
        "recent": [
            {
                "cid": "demo-001",
                "short_id": "demo-001",
                "mtime": now.strftime("%m-%d %H:%M"),
                "title": "Refactor SaaS Billing & Stripe Webhooks",
                "is_subagent": False,
                "in": 12_400_000,
                "cache": 141_200_000,
                "out": 980_000,
                "net": 13_380_000,
                "steps": 482,
                "max_ctx": 524_000,
                "media": 24,
                "hit_rate": 91.9,
                "swap_count": 4,
                "is_red": True,
            },
            {
                "cid": "demo-sub",
                "short_id": "demo-sub",
                "mtime": now.strftime("%m-%d %H:%M"),
                "title": "Subagent / Browser E2E Loop (demo-sub)",
                "is_subagent": True,
                "in": 8_920_000,
                "cache": 6_790_000,
                "out": 410_000,
                "net": 9_330_000,
                "steps": 318,
                "max_ctx": 88_000,
                "media": 2_840,
                "hit_rate": 43.2,
                "swap_count": 0,
                "is_red": True,
            },
            {
                "cid": "demo-003",
                "short_id": "demo-003",
                "mtime": now.strftime("%m-%d %H:%M"),
                "title": "Build Landing Page Pricing Table",
                "is_subagent": False,
                "in": 312_000,
                "cache": 2_180_000,
                "out": 28_000,
                "net": 340_000,
                "steps": 26,
                "max_ctx": 74_000,
                "media": 4,
                "hit_rate": 87.5,
                "swap_count": 0,
                "is_red": False,
            },
            {
                "cid": "demo-004",
                "short_id": "demo-004",
                "mtime": now.strftime("%m-%d %H:%M"),
                "title": "Fix Next.js SSR Hydration Warning",
                "is_subagent": False,
                "in": 185_000,
                "cache": 1_640_000,
                "out": 19_000,
                "net": 204_000,
                "steps": 18,
                "max_ctx": 58_000,
                "media": 2,
                "hit_rate": 89.9,
                "swap_count": 0,
                "is_red": False,
            },
        ],
        "models": [
            {"model": "Gemini 4 Neon (Extra High)", "in": 56_400_000, "cache": 680_000_000, "out": 5_120_000, "steps": 3_240},
            {"model": "Gemini 4 Hydrogen Tiered (High)", "in": 48_100_000, "cache": 462_000_000, "out": 3_620_000, "steps": 3_410},
            {"model": "Gemini 4 Neon (Medium)", "in": 6_800_000, "cache": 59_000_000, "out": 410_000, "steps": 420},
            {"model": "Claude Opus (High)", "in": 3_880_000, "cache": 39_120_000, "out": 188_000, "steps": 254},
        ],
    }
