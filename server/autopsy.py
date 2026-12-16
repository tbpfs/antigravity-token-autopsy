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

# In-memory parsed transcript cache: (path_str, tz_key) -> (mtime_ns, size, parsed_dict)
_CACHE: dict[tuple[str, str], tuple[int, int, dict[str, Any]]] = {}

_SAFE_CID_RE = re.compile(r"\A[A-Za-z0-9_-]{6,64}\Z")
_ISO_FRAC_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})\.(\d+)(.*)$")

_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"[A-Za-z]:[/\\]Users[/\\][^/\\\s\"'<>|)\]]+", re.IGNORECASE),
    re.compile(r"/(?:Users|home)/[^/\s\"'<>|)\]]+"),
)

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


def _redact_secrets(text: str) -> str:
    cleaned = text
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


def _extract_text_len(val: Any) -> int:
    """Measure character length of text/thinking fields without counting JSON dict keys."""
    if not val:
        return 0
    if isinstance(val, str):
        return len(val)
    if isinstance(val, list):
        return sum(_extract_text_len(item) for item in val)
    if isinstance(val, dict):
        total = 0
        for key in ("text", "thinking", "content", "value"):
            if key in val:
                total += _extract_text_len(val[key])
        return total
    return len(str(val))


def _parse_iso_day(ts_str: str, tz: timezone, fallback_day: str) -> str:
    """Parse ISO-8601 / RFC3339Nano timestamps safely on Python 3.10+."""
    s = str(ts_str or "").strip()
    if not s:
        return fallback_day
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    m = _ISO_FRAC_RE.match(s)
    if m:
        base, frac, rest = m.group(1), m.group(2), m.group(3)
        frac6 = (frac + "000000")[:6]
        s = f"{base}.{frac6}{rest}"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(tz).strftime("%Y-%m-%d")
    except Exception:
        return fallback_day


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


def _extract_effort_tier(model_label: str) -> str:
    for tier in ("Extra High", "High", "Medium", "Low"):
        if model_label.endswith(f"({tier})"):
            return tier
    return "Standard"


def _compute_effort_breakdown(models_map: dict[str, dict[str, int]]) -> list[dict[str, Any]]:
    tiers: dict[str, dict[str, int]] = defaultdict(lambda: {"in": 0, "out": 0, "net": 0, "steps": 0})
    grand_net = 0
    for model_label, stats in models_map.items():
        tier = _extract_effort_tier(model_label)
        t_in = int(stats.get("in") or 0)
        t_out = int(stats.get("out") or 0)
        t_net = t_in + t_out
        tiers[tier]["in"] += t_in
        tiers[tier]["out"] += t_out
        tiers[tier]["net"] += t_net
        tiers[tier]["steps"] += int(stats.get("steps") or 0)
        grand_net += t_net

    denom = grand_net or 1
    out_list = []
    for tier, st in tiers.items():
        out_list.append(
            {
                "tier": tier,
                "in": st["in"],
                "out": st["out"],
                "net": st["net"],
                "steps": st["steps"],
                "share_pct": round((st["net"] / denom) * 100.0, 1) if grand_net > 0 else 0.0,
            }
        )
    out_list.sort(key=lambda x: x["net"], reverse=True)
    return out_list


def _clean_user_text(raw: Any, limit: int = 48) -> str:
    txt = str(raw or "").replace("<USER_REQUEST>", "").replace("</USER_REQUEST>", "")
    cleaned = _redact_secrets(" ".join(txt.split()).strip())
    return cleaned[:limit]


def _has_exit_plan_call(tool_calls: Any) -> bool:
    return isinstance(tool_calls, list) and any(
        isinstance(tc, dict) and tc.get("name") == "exit_plan_mode" for tc in tool_calls
    )


def _parse_transcript(path: Path, tz: timezone) -> dict[str, Any]:
    st = path.stat()
    cache_key = (str(path), str(tz))
    cached = _CACHE.get(cache_key)
    if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]

    cid = path.parent.parent.parent.name
    mtime = datetime.fromtimestamp(st.st_mtime, tz)
    fallback_day = mtime.strftime("%Y-%m-%d")

    lifetime_steps = 0
    max_ctx = 0
    first_user = ""
    prev_model = ""
    prev_ctx = 0
    prev_had_exit_plan = False
    pe_pairs: set[tuple[str, str]] = set()
    last_ctx_by_model: dict[str, int] = {}

    # 12-int daily buckets:
    # [in, cache, out, steps, media, manual_swaps, manual_swap_waste, thinking_chars, output_chars, pe_handoffs, pe_handoff_input, pe_prefix_miss]
    by_day: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    by_model_day: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0, 0])

    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                try:
                    obj = json.loads(ln)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue

                if not first_user and obj.get("type") == "USER_INPUT" and obj.get("content"):
                    first_user = _clean_user_text(obj["content"], 48)

                day_str = _parse_iso_day(obj.get("created_at", ""), tz, fallback_day)
                d_arr = by_day[day_str]

                media = obj.get("media")
                if isinstance(media, list) and media:
                    d_arr[4] += len(media)

                t_len = _extract_text_len(obj.get("thinking"))
                if t_len:
                    d_arr[7] += t_len
                if obj.get("type") == "PLANNER_RESPONSE":
                    o_len = _extract_text_len(obj.get("content"))
                    if o_len:
                        d_arr[8] += o_len

                it = int(obj.get("input_tokens") or 0)
                ct = int(obj.get("cache_read_tokens") or 0)
                ot = int(obj.get("output_tokens") or 0)
                if not (it or ct or ot):
                    continue

                lifetime_steps += 1
                ctx = it + ct
                if ctx > max_ctx:
                    max_ctx = ctx

                d_arr[0] += it
                d_arr[1] += ct
                d_arr[2] += ot
                d_arr[3] += 1

                raw_model = str(obj.get("model") or "")
                has_exit_plan = _has_exit_plan_call(obj.get("tool_calls"))
                if prev_model and raw_model and raw_model != prev_model:
                    is_pe_forward = prev_had_exit_plan
                    if is_pe_forward:
                        pe_pairs.add((prev_model, raw_model))
                    is_pe_return = (raw_model, prev_model) in pe_pairs
                    if prev_ctx >= SWAP_CTX_THRESHOLD and it >= SWAP_INPUT_SPIKE:
                        if is_pe_forward or is_pe_return:
                            d_arr[9] += 1
                            d_arr[10] += it
                            if is_pe_forward:
                                gen_delta = max(0, ctx - prev_ctx)
                                true_miss = max(0, it - gen_delta)
                            else:
                                prev_same_ctx = last_ctx_by_model.get(raw_model, 0)
                                unread_exec = max(0, ctx - prev_same_ctx)
                                true_miss = max(0, it - unread_exec)
                            d_arr[11] += true_miss
                        else:
                            d_arr[5] += 1
                            d_arr[6] += it
                if raw_model:
                    prev_model = raw_model
                    last_ctx_by_model[raw_model] = ctx
                    prev_had_exit_plan = has_exit_plan
                else:
                    prev_had_exit_plan = False
                prev_ctx = ctx

                m_label = pretty_model(raw_model or "unknown")
                m_arr = by_model_day[(day_str, m_label)]
                m_arr[0] += it
                m_arr[1] += ct
                m_arr[2] += ot
                m_arr[3] += 1
    except Exception:
        pass

    result = {
        "cid": cid,
        "short_id": cid[:8],
        "mtime": mtime.strftime("%m-%d %H:%M"),
        "mtime_ts": st.st_mtime,
        "title": first_user or f"Subagent / Background ({cid[:8]})",
        "is_subagent": not bool(first_user),
        "lifetime_steps": lifetime_steps,
        "max_ctx": max_ctx,
        "by_day": dict(by_day),
        "by_model_day": {f"{k[0]}||{k[1]}": v for k, v in by_model_day.items()},
    }
    _CACHE[cache_key] = (st.st_mtime_ns, st.st_size, result)
    return result


def _scan_config_overhead(gemini_dir: Path) -> dict[str, Any]:
    """Read-only metadata count of local GEMINI.md, plugins, and skills (never reads secrets)."""
    gemini_md = gemini_dir / "GEMINI.md"
    gemini_bytes = gemini_md.stat().st_size if gemini_md.is_file() else 0

    def _count_clean_subdirs(parent: Path) -> int:
        if not parent.is_dir():
            return 0
        try:
            return sum(
                1
                for d in parent.iterdir()
                if d.is_dir() and not d.name.startswith(".") and d.name != "__pycache__"
            )
        except OSError:
            return 0

    plugin_count = _count_clean_subdirs(gemini_dir / "config" / "plugins")
    skill_count = _count_clean_subdirs(gemini_dir / "config" / "skills")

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


def _compute_health_score(
    *,
    marathon_share_pct: float,
    total_swaps: int,
    total_media: int,
    leak_count: int,
    turn_overhead: int,
    thinking_ratio: float,
    total_convs: int,
) -> int | None:
    """Compute true 0..100 Health Score (returns None when no conversations exist in window)."""
    if total_convs == 0:
        return None
    score = 100
    score -= min(35, int(marathon_share_pct * 0.5))
    score -= min(25, total_swaps * 2)
    media_pen = 15 if total_media >= 500 else (8 if total_media >= 100 else 0)
    leak_pen = 5 if leak_count >= 2 else (3 if leak_count >= 1 and total_media < 100 else 0)
    score -= min(20, media_pen + leak_pen)
    cfg_pen = 10 if turn_overhead >= 10_000 else (5 if turn_overhead >= 5_000 else 0)
    think_pen = 10 if thinking_ratio >= 4.0 else (5 if thinking_ratio >= 2.5 else 0)
    score -= min(20, cfg_pen + think_pen)
    return max(0, min(100, score))


def load_autopsy_report(
    days: int = 7,
    gemini_dir: Path | None = None,
    demo: bool = False,
) -> dict[str, Any]:
    days = max(1, min(int(days or 7), 30))
    if demo:
        return build_demo_report(days=days)

    tz = datetime.now().astimezone().tzinfo or timezone.utc
    now = datetime.now(tz)
    today_str = now.strftime("%Y-%m-%d")
    day_keys = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    valid_days = set(day_keys)
    start_day = datetime(now.year, now.month, now.day, tzinfo=tz) - timedelta(days=days - 1)
    cutoff_ts = start_day.timestamp()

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
    seen_cache_keys: set[tuple[str, str]] = set()
    total_swaps = 0
    total_swap_waste = 0
    total_pe_handoffs = 0
    total_pe_input = 0
    total_pe_miss = 0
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
            seen_cache_keys.add((str(p), str(tz)))
            parsed = _parse_transcript(p, tz)

            win_in = win_cache = win_out = win_steps = 0
            win_media = win_swaps = win_swap_waste = 0
            win_pe_handoffs = win_pe_input = win_pe_miss = 0
            win_thinking = win_output = 0

            for day_str, arr in parsed["by_day"].items():
                if day_str not in valid_days:
                    continue
                win_in += arr[0]
                win_cache += arr[1]
                win_out += arr[2]
                win_steps += arr[3]
                win_media += arr[4]
                win_swaps += arr[5]
                win_swap_waste += arr[6]
                win_thinking += arr[7]
                win_output += arr[8]
                win_pe_handoffs += arr[9]
                win_pe_input += arr[10]
                win_pe_miss += arr[11]

                if day_str == today_str:
                    today["in"] += arr[0]
                    today["cache"] += arr[1]
                    today["out"] += arr[2]
                    today["steps"] += arr[3]

                period["in"] += arr[0]
                period["cache"] += arr[1]
                period["out"] += arr[2]
                period["steps"] += arr[3]
                dm = daily_map[day_str]
                dm["in"] += arr[0]
                dm["cache"] += arr[1]
                dm["out"] += arr[2]
                dm["steps"] += arr[3]

            # Exclude conversations with 0 steps inside the requested time window (prevents cross-week leak)
            if win_steps <= 0:
                continue

            for mk, arr in parsed["by_model_day"].items():
                day_str, mname = mk.split("||", 1)
                if day_str in valid_days:
                    m = models_map[mname]
                    m["in"] += arr[0]
                    m["cache"] += arr[1]
                    m["out"] += arr[2]
                    m["steps"] += arr[3]

            denom = win_in + win_cache
            win_hit_rate = round((win_cache / denom) * 100.0, 1) if denom > 0 else 0.0
            win_net = win_in + win_out
            is_marathon = (
                parsed["lifetime_steps"] >= MARATHON_STEPS_THRESHOLD
                or parsed["max_ctx"] >= MARATHON_CTX_THRESHOLD
            )
            is_leak = (
                win_media >= 50
                or (parsed["is_subagent"] and win_hit_rate < 60.0 and win_steps >= 10)
            )

            all_convs.append(
                {
                    "cid": parsed["cid"],
                    "short_id": parsed["short_id"],
                    "mtime": parsed["mtime"],
                    "mtime_ts": parsed["mtime_ts"],
                    "title": parsed["title"],
                    "is_subagent": parsed["is_subagent"],
                    "lifetime_steps": parsed["lifetime_steps"],
                    "in": win_in,
                    "cache": win_cache,
                    "out": win_out,
                    "net": win_net,
                    "steps": win_steps,
                    "max_ctx": parsed["max_ctx"],
                    "media": win_media,
                    "hit_rate": win_hit_rate,
                    "swap_count": win_swaps,
                    "swap_waste": win_swap_waste,
                    "plan_exec_handoffs": win_pe_handoffs,
                    "is_marathon": is_marathon,
                    "is_leak": is_leak,
                    "is_red": (
                        is_marathon
                        or win_media >= MEDIA_ALERT_THRESHOLD
                        or (parsed["is_subagent"] and win_hit_rate < 60.0 and win_steps >= 10)
                    ),
                }
            )
            total_swaps += win_swaps
            total_swap_waste += win_swap_waste
            total_pe_handoffs += win_pe_handoffs
            total_pe_input += win_pe_input
            total_pe_miss += win_pe_miss
            total_media += win_media
            total_thinking_chars += win_thinking
            total_output_chars += win_output

    # Prune stale _CACHE entries that are no longer active
    for stale_key in [k for k in _CACHE if k[1] == str(tz) and k not in seen_cache_keys]:
        _CACHE.pop(stale_key, None)

    # Culprit 1: Marathon context snowball (window-scoped net tokens)
    period_net = (period["in"] + period["out"]) or 1
    marathons = [c for c in all_convs if c["is_marathon"]]
    marathon_net = sum(c["net"] for c in marathons)
    marathon_share_pct = round(min(100.0, (marathon_net / period_net) * 100.0), 1) if all_convs else 0.0

    # Culprit 3: Media / Subagent leaks
    media_leaks = sorted(
        [c for c in all_convs if c["is_leak"]],
        key=lambda x: (x["media"], x["net"]),
        reverse=True,
    )
    top_leak = media_leaks[0] if media_leaks else None
    media_severity = (
        "high"
        if (total_media >= 500 or len(media_leaks) >= 3)
        else ("med" if (total_media >= 100 or len(media_leaks) >= 1) else "low")
    )

    # Culprit 4: Hidden config overhead & thinking ratio (guard zero/tiny output denominator)
    cfg = _scan_config_overhead(gdir)
    thinking_ratio = (
        round(total_thinking_chars / total_output_chars, 1)
        if total_thinking_chars > 0 and total_output_chars >= 50
        else 0.0
    )

    # Heavy Sessions: prioritize red-alert & highest window net burn so culprits are never hidden
    recent_sorted = sorted(
        all_convs,
        key=lambda x: (1 if x["is_red"] else 0, x["net"], x["mtime_ts"]),
        reverse=True,
    )[:12]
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
            "lifetime_steps": c["lifetime_steps"],
            "max_ctx": c["max_ctx"],
            "media": c["media"],
            "hit_rate": c["hit_rate"],
            "swap_count": c["swap_count"],
            "plan_exec_handoffs": c["plan_exec_handoffs"],
            "is_red": c["is_red"],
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
    effort_breakdown = _compute_effort_breakdown(models_map)

    score = _compute_health_score(
        marathon_share_pct=marathon_share_pct,
        total_swaps=total_swaps,
        total_media=total_media,
        leak_count=len(media_leaks),
        turn_overhead=cfg["estimated_turn_overhead"],
        thinking_ratio=thinking_ratio,
        total_convs=len(all_convs),
    )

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
                "plan_exec_handoffs": total_pe_handoffs,
                "plan_exec_input_tokens": total_pe_input,
                "plan_exec_prefix_miss_tokens": total_pe_miss,
                "severity": _severity(total_swap_waste, 2_000_000, 300_000),
            },
            "media_subagent": {
                "total_media": total_media,
                "leak_count": len(media_leaks),
                "top_leak_id": top_leak["short_id"] if top_leak else "",
                "top_leak_media": top_leak["media"] if top_leak else 0,
                "top_leak_hit_rate": top_leak["hit_rate"] if top_leak else 0.0,
                "severity": media_severity,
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
        "effort_breakdown": effort_breakdown,
    }


def build_handoff_prompt(
    cid: str,
    gemini_dir: Path | None = None,
    demo: bool = False,
    lang: str = "en",
) -> dict[str, Any]:
    """Generate a clean, compact handoff prompt from the tail of a heavy conversation."""
    if demo:
        if cid == "demo-sub":
            if lang == "zh":
                prompt = (
                    "【精簡交接｜隔離失控子代理（demo-sub）】\n"
                    "- 原任務：Browser E2E Loop（已累積 318 步 / 2,840 張截圖，快取命中率僅 43.2%）\n"
                    "- 止血處方：關閉全頁循環截圖，改為「僅檢查失敗斷言 + 最多 10 步硬上限」。\n"
                    "- 待接續：用單一步驟確認結帳表單送出狀態後立即結束子代理。"
                )
            else:
                prompt = (
                    "[Smart Handoff | Isolated Runaway Subagent (demo-sub)]\n"
                    "- Previous Subagent: Browser E2E Loop (318 steps / 2,840 screenshots / 43.2% cache hit)\n"
                    "- Fix Applied: Disable continuous screenshot loops and cap verification to <=10 steps.\n"
                    "- Next Action: Run a single DOM assertion on checkout submit state and exit immediately."
                )
        else:
            if lang == "zh":
                prompt = (
                    "【精簡交接｜自超長對話切分】\n"
                    "- 原對話：demo-001（SaaS Billing Refactor，已達 482 步 / 524K 上下文）\n"
                    "- 已完成：完成 Stripe Webhook 冪等重試機制與單元測試。\n"
                    "- 待接續：檢查 checkout timeout 邊界條件並執行部署前驗證。\n"
                    "- 規則：請勿重讀整個舊紀錄，只讀與上述待辦直接相關的檔案即可。"
                )
            else:
                prompt = (
                    "[Smart Handoff from Long Session]\n"
                    "- Previous Session: demo-001 (SaaS Billing Refactor — 482 steps / 524K ctx)\n"
                    "- Completed: Implemented idempotent Stripe webhook retries and unit tests.\n"
                    "- Next Action: Verify checkout timeout edge cases and run pre-release checks.\n"
                    "- Guardrail: Do NOT re-read full historical logs; inspect only files required for the next action."
                )
        return {"ok": True, "cid": cid, "prompt": prompt}

    if not _SAFE_CID_RE.match(cid or ""):
        return {"ok": False, "cid": cid, "error": "Invalid conversation ID format."}

    gdir = get_gemini_dir(gemini_dir)
    brain_root = (gdir / "antigravity" / "brain").resolve()
    transcript = brain_root / cid / ".system_generated" / "logs" / "transcript.jsonl"
    try:
        resolved = transcript.resolve()
        if not resolved.is_relative_to(brain_root) or not resolved.is_file():
            return {"ok": False, "cid": cid, "error": "Transcript not found for this conversation ID."}
    except OSError:
        return {"ok": False, "cid": cid, "error": "Unable to resolve transcript path safely."}

    user_msgs: list[str] = []
    last_assistant = ""
    steps = 0
    try:
        with resolved.open("r", encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                try:
                    obj = json.loads(ln)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("input_tokens") or obj.get("output_tokens") or obj.get("cache_read_tokens"):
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
    except OSError as exc:
        return {"ok": False, "cid": cid, "error": f"Failed to read transcript: {exc}"}

    goal = _redact_secrets(user_msgs[0]) if user_msgs else f"Session {cid[:8]}"
    recent_asks = [_redact_secrets(m) for m in user_msgs[1:][-3:]] if len(user_msgs) > 1 else []
    safe_assistant = _redact_secrets(last_assistant) if last_assistant else ""

    if lang == "zh":
        lines = [
            f"【精簡交接｜從舊對話 {cid[:8]} 另開乾淨工作階段（原 {steps} 步）】",
            f"- 初始目標：{goal}",
        ]
        if recent_asks:
            lines.append("- 最近指令：")
            for msg in recent_asks:
                lines.append(f"  * {msg}")
        if safe_assistant:
            lines.append(f"- 上次最後結論摘要：{safe_assistant}")
        lines.append("- 請從這個乾淨的上下文直接接續下一步，不需要重讀過往長紀錄。")
    else:
        lines = [
            f"[Smart Handoff | Continuing from session {cid[:8]} ({steps} steps)]",
            f"- Original Goal: {goal}",
        ]
        if recent_asks:
            lines.append("- Latest User Requests:")
            for msg in recent_asks:
                lines.append(f"  * {msg}")
        if safe_assistant:
            lines.append(f"- Last Assistant Summary: {safe_assistant}")
        lines.append("- Continue directly from this clean context without re-reading historical logs.")

    return {"ok": True, "cid": cid, "prompt": "\n".join(lines)}


def build_demo_report(days: int = 7) -> dict[str, Any]:
    """100% synthetic, privacy-safe dataset for screenshots, demo videos, and instant previews."""
    days = max(1, min(int(days or 7), 30))
    now = datetime.now().astimezone()
    day_keys = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    base_pattern = [
        (14_200_000, 148_000_000, 1_120_000, 920, 91.2),
        (9_800_000, 94_500_000, 740_000, 540, 90.6),
        (4_100_000, 48_200_000, 310_000, 260, 92.2),
        (11_400_000, 132_000_000, 920_000, 680, 92.1),
        (42_800_000, 498_000_000, 3_650_000, 2_890, 92.1),
        (31_500_000, 310_000_000, 2_480_000, 1_940, 90.8),
        (1_380_000, 9_420_000, 118_000, 94, 87.2),
    ]
    daily = []
    for idx, d in enumerate(day_keys):
        if idx == len(day_keys) - 1:
            it, ct, ot, st, hr = base_pattern[-1]
        else:
            it, ct, ot, st, hr = base_pattern[idx % (len(base_pattern) - 1)]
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

    p_in = sum(d["in"] for d in daily)
    p_cache = sum(d["cache"] for d in daily)
    p_out = sum(d["out"] for d in daily)
    p_steps = sum(d["steps"] for d in daily)
    p_net = p_in + p_out
    marathon_net = round(p_net * 0.614)
    marathon_share_pct = round((marathon_net / max(p_net, 1)) * 100.0, 1)

    models_list = [
        {"model": "Gemini 4 Neon (Extra High)", "in": round(p_in * 0.49), "cache": round(p_cache * 0.55), "out": round(p_out * 0.55), "steps": round(p_steps * 0.44)},
        {"model": "Gemini 4 Hydrogen Tiered (High)", "in": round(p_in * 0.42), "cache": round(p_cache * 0.37), "out": round(p_out * 0.39), "steps": round(p_steps * 0.47)},
        {"model": "Gemini 4 Neon (Medium)", "in": round(p_in * 0.06), "cache": round(p_cache * 0.05), "out": round(p_out * 0.04), "steps": round(p_steps * 0.06)},
        {"model": "Claude Opus (High)", "in": round(p_in * 0.03), "cache": round(p_cache * 0.03), "out": round(p_out * 0.02), "steps": round(p_steps * 0.03)},
    ]
    demo_models_map = {m["model"]: m for m in models_list}
    effort_breakdown = _compute_effort_breakdown(demo_models_map)

    turn_overhead = 11_436
    thinking_ratio = 3.4
    total_swaps = 14
    total_media = 3_420
    leak_count = 3
    score = _compute_health_score(
        marathon_share_pct=marathon_share_pct,
        total_swaps=total_swaps,
        total_media=total_media,
        leak_count=leak_count,
        turn_overhead=turn_overhead,
        thinking_ratio=thinking_ratio,
        total_convs=148,
    )

    last_d = daily[-1]
    return {
        "demo": True,
        "days": days,
        "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "health_score": score,
        "total_conversations": 148,
        "today": {"in": last_d["in"], "cache": last_d["cache"], "out": last_d["out"], "steps": last_d["steps"]},
        "period": {"in": p_in, "cache": p_cache, "out": p_out, "steps": p_steps},
        "daily": daily,
        "culprits": {
            "marathon": {
                "count": 8,
                "total_convs": 148,
                "net_tokens": marathon_net,
                "share_pct": marathon_share_pct,
                "severity": "high",
            },
            "model_swap": {
                "swaps": total_swaps,
                "wasted_input_tokens": 4_850_000,
                "plan_exec_handoffs": 28,
                "plan_exec_input_tokens": 3_420_000,
                "plan_exec_prefix_miss_tokens": 1_180_000,
                "severity": "high",
            },
            "media_subagent": {
                "total_media": total_media,
                "leak_count": leak_count,
                "top_leak_id": "demo-sub",
                "top_leak_media": 2_840,
                "top_leak_hit_rate": 43.2,
                "severity": "high",
            },
            "config_thinking": {
                "gemini_md_bytes": 9_200,
                "plugin_count": 16,
                "skill_count": 18,
                "estimated_turn_overhead": turn_overhead,
                "thinking_ratio": thinking_ratio,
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
                "lifetime_steps": 482,
                "max_ctx": 524_000,
                "media": 24,
                "hit_rate": 91.9,
                "swap_count": 4,
                "plan_exec_handoffs": 18,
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
                "lifetime_steps": 318,
                "max_ctx": 88_000,
                "media": 2_840,
                "hit_rate": 43.2,
                "swap_count": 0,
                "plan_exec_handoffs": 0,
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
                "lifetime_steps": 26,
                "max_ctx": 74_000,
                "media": 4,
                "hit_rate": 87.5,
                "swap_count": 0,
                "plan_exec_handoffs": 0,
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
                "lifetime_steps": 18,
                "max_ctx": 58_000,
                "media": 2,
                "hit_rate": 89.9,
                "swap_count": 0,
                "plan_exec_handoffs": 0,
                "is_red": False,
            },
        ],
        "models": models_list,
        "effort_breakdown": effort_breakdown,
    }
