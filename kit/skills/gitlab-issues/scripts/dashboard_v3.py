#!/usr/bin/env python3
"""ShuhariSpec Standard Dashboard v4 — Executive 3-Tab KPIs, Small Multiples & Audit Database.

Computes and renders the 7 canonical delivery capacity indicators (Totals + Daily Average
across active workload days):
  1. Lead Time (Refin -> Done)
  2. Story Points (SP)
  3. Deliverables (Business Rules + Screens + Tables)
  4. Tokens
  5. Token Cost (Prorated plan cost, fallback API USD)
  6. Total Active Hours
  7. Total Closed Bugs

Plus:
  - Interactive Historical View (multiselect Small Multiples: 10d / 30d / Weekly)
  - Daily Throughput (/ day: 10d / 30d stacked by issue type + avg line)
  - Active Hours by Canonical Role & by Process Stage
  - Auditable Base de Dados tab with search, type filters, formulas, and CSV export
"""

from __future__ import annotations

import html
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from dashboard_v2 import extract_story_points
from gitlab_env import load_cost_config
from worklog import CANONICAL_ROLES, compute_overlap_minutes, load_subscription_config, parse_iso


STAGE_DISPLAY_ORDER: tuple[str, ...] = (
    "Open",
    "RefinBacklog",
    "Refin",
    "ProtBacklog",
    "Prototype",
    "DevBacklog",
    "Development",
    "QABacklog",
    "QA",
    "Done",
    "StagingBacklog",
    "StagingValidation",
    "StagingValidated",
    "PreProdBacklog",
    "PreProdValidation",
    "PreProdValidated",
    "Closed",
)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def _rate(total: float, lt_minutes: float, unit_minutes: float) -> float | None:
    if lt_minutes <= 0:
        return None
    return round(total / (lt_minutes / unit_minutes), 4)


def _per_day(total: float, days: int) -> float | None:
    if days <= 0:
        return None
    return round(total / days, 2)


def _iso_week(dt: datetime) -> str:
    iso = dt.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def generate_mock_v3_extras(
    issues: list[dict[str, Any]],
    now: datetime,
) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    """Generate deterministic mock worklog (with tokens/cost) and delivery artifacts for `--mock`."""
    rng = random.Random(104)
    worklog_entries: list[dict[str, Any]] = []
    delivery_by_iid: dict[int, dict[str, Any]] = {}

    models = [
        ("gemini-4-neon-medium", 2.00, 12.00, 0.50),
        ("gemini-2.5-pro", 1.25, 10.00, 0.31),
        ("gemini-2.5-flash", 0.15, 0.60, 0.0375),
    ]

    for iss in issues:
        iid = int(iss["iid"])
        if iss.get("state") != "closed":
            continue
        labels = iss.get("labels") or []
        is_feature = "type:feature" in labels
        is_bug = "type:bug" in labels

        sc = rng.randint(1, 2) if is_feature else 0
        sm = rng.randint(0, 2) if (is_feature or is_bug) else 0
        tc = rng.randint(0, 2) if is_feature else 0
        tm = rng.randint(0, 1) if (is_feature or is_bug) else 0
        ba = rng.randint(2, 6) if is_feature else rng.randint(0, 2)
        bm = rng.randint(0, 3)
        tc_tests = rng.randint(2, 8) if is_feature else rng.randint(1, 3)
        delivery_by_iid[iid] = {
            "issue_iid": iid,
            "screens_created": sc,
            "screens_modified": sm,
            "screens_total": sc + sm,
            "tables_created": tc,
            "tables_modified": tm,
            "tables_total": tc + tm,
            "business_rules_added": ba,
            "business_rules_modified": bm,
            "business_rules_total": ba + bm,
            "tests_created": tc_tests,
            "tests_total": tc_tests,
            "source": "confirmed" if iid % 4 != 0 else "git_estimated",
        }

        model_name, r_in, r_out, r_cache = models[iid % len(models)]
        stage_specs = [
            ("PO/Refin", "Refin", 12, 35),
            ("Dev", "Development", 35, 140),
            ("QA", "QA", 15, 45),
        ]
        if is_feature and iid % 2 == 0:
            stage_specs.insert(1, ("UX/Proto", "Prototype", 15, 40))
        if iid % 3 == 0:
            stage_specs.append(("Release/DevOps", "StagingValidation", 10, 25))

        for role, stage, min_lo, min_hi in stage_specs:
            mins = round(rng.uniform(min_lo, min_hi), 1)
            in_tok = rng.randint(18_000, 95_000)
            out_tok = rng.randint(4_000, 28_000)
            cache_tok = rng.randint(80_000, 420_000)
            cost = round((in_tok * r_in + out_tok * r_out + cache_tok * r_cache) / 1_000_000.0, 6)
            worklog_entries.append(
                {
                    "timestamp": iss.get("closed_at") or now.isoformat(),
                    "issue_iid": iid,
                    "role": role,
                    "stage": stage,
                    "member": "wladimir_l_com",
                    "active_minutes": mins,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "cache_read_tokens": cache_tok,
                    "total_tokens": in_tok + out_tok + cache_tok,
                    "model": model_name,
                    "cost_usd": cost,
                    "source": "antigravity_transcript",
                    "session_id": f"mock-sess-{iid}-{role}-{stage}",
                }
            )

    return worklog_entries, delivery_by_iid


def compute_economic_metrics(
    issue_rows: list[dict[str, Any]],
    worklog_summary: dict[str, Any],
    cost_config: dict[str, Any] | None,
    sub_cfg: dict[str, Any] | None = None,
    profile: str = "toolkit",
) -> dict[str, Any] | None:
    """Compute TCO / SP Done, decomposition, Lean Inception isolation, SP tier curve & segmentation.

    Returns `None` when `cost_config` is absent so `/kpi` falls back gracefully to
    operational USD token cost and active hours only.
    """
    if not cost_config:
        return None

    currency = str(cost_config.get("currency") or "BRL").upper()
    sym = str(cost_config.get("currency_symbol") or "R$")
    fx = float(cost_config.get("usd_to_local") or 1.0)
    default_rate = float(cost_config.get("hourly_default") or 0.0)
    role_rates: dict[str, float] = {
        str(k): float(v) for k, v in (cost_config.get("role_rates") or {}).items()
    }
    ai_mode = str(cost_config.get("ai_mode") or "api").lower()
    if ai_mode not in ("api", "subscription"):
        ai_mode = "api"
    overhead_pct = max(0.0, float(cost_config.get("overhead_pct") or 0.0))
    overhead_mult = 1.0 + (overhead_pct / 100.0)
    cost_per_sp_raw = cost_config.get("cost_per_sp")
    cost_per_sp = float(cost_per_sp_raw) if cost_per_sp_raw is not None and float(cost_per_sp_raw) > 0 else None
    target_per_sp_raw = cost_config.get("target_per_sp")
    target_per_sp = float(target_per_sp_raw) if target_per_sp_raw is not None and float(target_per_sp_raw) > 0 else None
    sub_hourly = float(sub_cfg["hourly_rate"]) if (sub_cfg and sub_cfg.get("hourly_rate")) else None

    def _ai_local(cost_usd: float, active_hrs: float) -> float:
        if ai_mode == "subscription" and sub_hourly is not None:
            return round(active_hrs * sub_hourly, 4)
        return round(cost_usd * fx, 4)

    def _human_local(role_mins_map: dict[str, float] | None, fallback_hrs: float) -> float:
        if role_mins_map:
            total = 0.0
            for role, mins in role_mins_map.items():
                if mins > 0:
                    total += (float(mins) / 60.0) * role_rates.get(role, default_rate)
            return round(total, 4)
        return round(fallback_hrs * default_rate, 4)

    by_issue_role_min = worklog_summary.get("by_issue_role_minutes") or {}
    by_issue_deliv_min = worklog_summary.get("by_issue_delivery_minutes") or {}
    by_issue_deliv_cost = worklog_summary.get("by_issue_delivery_cost_usd") or {}

    total_delivery_tco = 0.0
    total_delivery_human = 0.0
    total_delivery_ai = 0.0
    total_delivery_hours = 0.0
    total_sp_done = 0

    bug_rework_tco = 0.0
    bug_rework_hours = 0.0
    bug_count = 0
    fallback_sp_issues = 0

    sp_bearing_tco_per_sp: list[float] = []
    tier_buckets: dict[int, dict[str, float]] = {}
    type_buckets: dict[str, dict[str, float]] = {}

    for row in issue_rows:
        iid_key = str(row["iid"])
        role_mins = by_issue_role_min.get(iid_key)
        raw_deliv_min = by_issue_deliv_min.get(iid_key)
        deliv_hrs = (
            round(float(raw_deliv_min) / 60.0, 4)
            if raw_deliv_min is not None
            else float(row.get("active_hours") or 0.0)
        )
        raw_deliv_cost = by_issue_deliv_cost.get(iid_key)
        eff_cost_usd = (
            float(raw_deliv_cost)
            if raw_deliv_cost is not None
            else float(row.get("cost_usd") or 0.0)
        )

        issue_type = str(row.get("issue_type") or "other")
        is_bug = issue_type == "bug"
        effective_sp = 0 if is_bug else max(0, int(row.get("sp") or 0))

        human_cost = _human_local(role_mins, deliv_hrs)
        has_hourly_rates = default_rate > 0 or any(v > 0 for v in role_rates.values())
        ai_cost = _ai_local(eff_cost_usd, deliv_hrs) if has_hourly_rates else 0.0
        has_real_telemetry = bool(role_mins) or deliv_hrs > 0 or eff_cost_usd > 0
        if has_hourly_rates and has_real_telemetry and (human_cost > 0 or ai_cost > 0):
            tco = round((human_cost + ai_cost) * overhead_mult, 2)
        elif cost_per_sp is not None and effective_sp > 0:
            tco = round(effective_sp * cost_per_sp, 2)
            fallback_sp_issues += 1
        else:
            tco = round((human_cost + ai_cost) * overhead_mult, 2)

        total_delivery_tco += tco
        total_delivery_human += human_cost
        total_delivery_ai += ai_cost
        total_delivery_hours += deliv_hrs
        total_sp_done += effective_sp

        if is_bug:
            bug_rework_tco += tco
            bug_rework_hours += deliv_hrs
            bug_count += 1

        if effective_sp > 0:
            sp_bearing_tco_per_sp.append(round(tco / effective_sp, 2))
            tb = tier_buckets.setdefault(
                effective_sp,
                {"issues": 0, "total_sp": 0, "tco_total": 0.0, "hours_total": 0.0, "ai_total": 0.0},
            )
            tb["issues"] += 1
            tb["total_sp"] += effective_sp
            tb["tco_total"] += tco
            tb["hours_total"] += deliv_hrs
            tb["ai_total"] += ai_cost

        seg = type_buckets.setdefault(
            issue_type,
            {"issues": 0, "total_sp": 0, "tco_total": 0.0, "hours_total": 0.0, "ai_total": 0.0},
        )
        seg["issues"] += 1
        seg["total_sp"] += effective_sp
        seg["tco_total"] += tco
        seg["hours_total"] += deliv_hrs
        seg["ai_total"] += ai_cost

    tco_per_sp_mean = round(total_delivery_tco / total_sp_done, 2) if total_sp_done > 0 else None
    tco_per_sp_p50 = round(_percentile(sp_bearing_tco_per_sp, 50) or 0.0, 2) if sp_bearing_tco_per_sp else None
    tco_per_sp_p85 = round(_percentile(sp_bearing_tco_per_sp, 85) or 0.0, 2) if sp_bearing_tco_per_sp else None
    ai_cost_per_sp = round(total_delivery_ai / total_sp_done, 2) if total_sp_done > 0 else None
    human_cost_per_sp = round(total_delivery_human / total_sp_done, 2) if total_sp_done > 0 else None
    hours_per_sp = round(total_delivery_hours / total_sp_done, 2) if total_sp_done > 0 else None
    rework_pct = round((bug_rework_tco / total_delivery_tco) * 100.0, 1) if total_delivery_tco > 0 else 0.0

    margin_per_sp: float | None = None
    margin_pct: float | None = None
    if target_per_sp is not None and tco_per_sp_mean is not None:
        margin_per_sp = round(target_per_sp - tco_per_sp_mean, 2)
        margin_pct = round(((target_per_sp - tco_per_sp_mean) / target_per_sp) * 100.0, 1)

    inc_raw = worklog_summary.get("inception") or {}
    inc_hours = float(inc_raw.get("total_hours") or 0.0)
    inc_role_mins = inc_raw.get("by_role_minutes") or {}
    inc_cost_usd = float(inc_raw.get("total_cost_usd") or 0.0)
    inc_human = _human_local(inc_role_mins, inc_hours)
    inc_ai = _ai_local(inc_cost_usd, inc_hours)
    inc_tco = round((inc_human + inc_ai) * overhead_mult, 2)

    non_linearity_curve: list[dict[str, Any]] = []
    for sp_tier in sorted(tier_buckets.keys()):
        b = tier_buckets[sp_tier]
        t_sp = int(b["total_sp"])
        non_linearity_curve.append(
            {
                "sp_tier": sp_tier,
                "issues": int(b["issues"]),
                "total_sp": t_sp,
                "tco_total": round(b["tco_total"], 2),
                "tco_per_sp": round(b["tco_total"] / t_sp, 2) if t_sp > 0 else None,
                "hours_per_sp": round(b["hours_total"] / t_sp, 2) if t_sp > 0 else None,
                "ai_per_sp": round(b["ai_total"] / t_sp, 2) if t_sp > 0 else None,
            }
        )

    segmentation_by_type: list[dict[str, Any]] = []
    for itype in sorted(type_buckets.keys(), key=lambda k: (-type_buckets[k]["tco_total"], k)):
        b = type_buckets[itype]
        t_sp = int(b["total_sp"])
        segmentation_by_type.append(
            {
                "issue_type": itype,
                "issues": int(b["issues"]),
                "total_sp": t_sp,
                "tco_total": round(b["tco_total"], 2),
                "tco_per_sp": round(b["tco_total"] / t_sp, 2) if t_sp > 0 else None,
                "hours_total": round(b["hours_total"], 2),
                "ai_total": round(b["ai_total"], 2),
            }
        )

    return {
        "currency": currency,
        "currency_symbol": sym,
        "ai_mode": ai_mode,
        "overhead_pct": overhead_pct,
        "profile": profile,
        "cost_per_sp_fallback": cost_per_sp,
        "fallback_sp_issues": fallback_sp_issues,
        "target_per_sp": target_per_sp,
        "total_sp_done": total_sp_done,
        "sp_bearing_issues": len(sp_bearing_tco_per_sp),
        "total_delivery_tco": round(total_delivery_tco, 2),
        "total_delivery_human": round(total_delivery_human, 2),
        "total_delivery_ai": round(total_delivery_ai, 2),
        "total_delivery_hours": round(total_delivery_hours, 2),
        "tco_per_sp_mean": tco_per_sp_mean,
        "tco_per_sp_p50": tco_per_sp_p50,
        "tco_per_sp_p85": tco_per_sp_p85,
        "ai_cost_per_sp": ai_cost_per_sp,
        "human_cost_per_sp": human_cost_per_sp,
        "hours_per_sp": hours_per_sp,
        "bug_count": bug_count,
        "bug_rework_tco": round(bug_rework_tco, 2),
        "bug_rework_hours": round(bug_rework_hours, 2),
        "rework_pct": rework_pct,
        "margin_per_sp": margin_per_sp,
        "margin_pct": margin_pct,
        "lean_inception": {
            "entries_count": int(inc_raw.get("entries_count") or 0),
            "hours": round(inc_hours, 2),
            "tokens": int(inc_raw.get("total_tokens") or 0),
            "human_cost": round(inc_human, 2),
            "ai_cost": round(inc_ai, 2),
            "tco_total": inc_tco,
        },
        "non_linearity_curve": non_linearity_curve,
        "segmentation": {
            "profile": profile,
            "by_type": segmentation_by_type,
        },
    }


def redact_economic_summary(economics: dict[str, Any] | None) -> dict[str, Any] | None:
    """Strip all commercial currency values, rates, and margins for `--redact-costs` / `--public`."""
    if not economics:
        return None
    return {
        "redacted": True,
        "profile": economics.get("profile"),
        "total_sp_done": economics.get("total_sp_done"),
        "hours_per_sp": economics.get("hours_per_sp"),
        "rework_pct": economics.get("rework_pct"),
        "lean_inception_hours": (economics.get("lean_inception") or {}).get("hours", 0.0),
    }


def compute_v3_efficiency_metrics(
    issues: list[dict[str, Any]],
    kpis: dict[str, Any],
    worklog_summary: dict[str, Any],
    delivery_by_iid: dict[int, dict[str, Any]],
    now: datetime,
    workday_minutes: float = 480.0,
    start_date: str | None = None,
    cost_config: dict[str, Any] | None = None,
    auto_load_cost_config: bool = True,
    profile: str = "toolkit",
) -> dict[str, Any]:
    """Compute Cumulative and Historical efficiency metrics (v4 7-indicator model + v3 compatibility)."""
    issues_by_iid = {int(i["iid"]): i for i in issues}
    per_issue = kpis.get("per_issue_metrics") or []
    wl_minutes_by_iid = worklog_summary.get("by_issue_minutes") or {}
    wl_tokens_by_iid = worklog_summary.get("by_issue_tokens") or {}
    wl_cost_by_iid = worklog_summary.get("by_issue_cost_usd") or {}

    sub_cfg = load_subscription_config()
    hourly_rate = float(sub_cfg["hourly_rate"]) if sub_cfg else None
    currency_symbol = str(sub_cfg["currency_symbol"]) if sub_cfg else "$"
    currency_code = str(sub_cfg["currency"]) if sub_cfg else "USD"

    parsed_active_windows: list[tuple[datetime, datetime]] = []
    for raw_iv in worklog_summary.get("active_windows") or []:
        if isinstance(raw_iv, (list, tuple)) and len(raw_iv) == 2:
            s_dt = parse_iso(str(raw_iv[0]))
            e_dt = parse_iso(str(raw_iv[1]))
            if s_dt and e_dt and e_dt > s_dt:
                parsed_active_windows.append((s_dt, e_dt))

    issue_rows: list[dict[str, Any]] = []
    confirmed_count = 0
    estimated_count = 0
    lt_window_count = 0

    for m in per_issue:
        if m.get("is_cancelled"):
            continue
        raw_lt_min = m.get("refin_to_done_minutes")
        refin_start = m.get("refin_start")
        done_at = m.get("done_at") or m.get("closed_at")
        if raw_lt_min is None:
            if m.get("state") == "closed" and m.get("lead_days") is not None:
                raw_lt_min = round(float(m["lead_days"]) * 1440.0, 2)
                if refin_start is None:
                    refin_start = m.get("created_at")
            else:
                continue
        if raw_lt_min <= 0 or done_at is None:
            continue

        iid = int(m["iid"])
        raw_iss = issues_by_iid.get(iid) or {}
        sp = extract_story_points(raw_iss.get("labels") or []) or 0
        issue_type = str(m.get("issue_type") or "other")
        is_bug_closed = issue_type == "bug" and m.get("state") == "closed"

        deliv = delivery_by_iid.get(iid)
        if deliv:
            screens = int(deliv.get("screens_total") or 0)
            tables = int(deliv.get("tables_total") or 0)
            rules = int(deliv.get("business_rules_total") or 0)
            tests = int(deliv.get("tests_total") or deliv.get("tests_created") or 0)
            d_source = str(deliv.get("source") or "confirmed")
            if d_source == "confirmed":
                confirmed_count += 1
            else:
                estimated_count += 1
        else:
            screens = 0
            tables = 0
            rules = 0
            tests = 0
            d_source = "none"

        deliverables = rules + screens + tables + tests
        active_min = float(wl_minutes_by_iid.get(str(iid), 0.0))
        active_hrs = round(active_min / 60.0, 2)
        tokens = int(wl_tokens_by_iid.get(str(iid), 0))
        cost_usd = float(wl_cost_by_iid.get(str(iid), 0.0))
        cost_prorated = (
            round(active_hrs * hourly_rate, 2)
            if hourly_rate is not None
            else round(cost_usd, 4)
        )

        # Option B: Lead Time measured inside real Active Project Workload Windows
        lt_wall_min = round(float(raw_lt_min), 1)
        lt_source = "wall_clock"
        lt_min = lt_wall_min
        if parsed_active_windows and refin_start and done_at and done_at > refin_start:
            ov = compute_overlap_minutes(refin_start, done_at, parsed_active_windows)
            if ov > 0:
                lt_min = round(ov, 1)
                lt_source = "workload_window"
                lt_window_count += 1
            elif active_min > 0:
                lt_min = round(active_min, 1)
                lt_source = "worklog_issue"
                lt_window_count += 1
        elif active_min > 0:
            lt_min = round(active_min, 1)
            lt_source = "worklog_issue"
            lt_window_count += 1

        work_eff_pct = round((active_min / lt_min) * 100.0, 1) if (lt_min > 0 and active_min > 0) else 0.0

        issue_rows.append(
            {
                "iid": iid,
                "title": m.get("title") or f"Issue #{iid}",
                "web_url": m.get("web_url") or raw_iss.get("web_url") or "",
                "issue_type": issue_type,
                "is_bug": is_bug_closed,
                "done_at": done_at.isoformat(),
                "done_date": done_at.strftime("%Y-%m-%d"),
                "week": _iso_week(done_at),
                "lt_minutes": lt_min,
                "lt_wall_minutes": lt_wall_min,
                "lt_source": lt_source,
                "sp": sp,
                "screens": screens,
                "tables": tables,
                "business_rules": rules,
                "tests": tests,
                "deliverables": deliverables,
                "active_minutes": round(active_min, 1),
                "active_hours": active_hrs,
                "work_efficiency_pct": work_eff_pct,
                "tokens": tokens,
                "cost_usd": round(cost_usd, 4),
                "cost_prorated": cost_prorated,
                "delivery_source": d_source,
                "rates_workday": {
                    "sp": _rate(sp, lt_min, workday_minutes),
                    "screens": _rate(screens, lt_min, workday_minutes),
                    "tables": _rate(tables, lt_min, workday_minutes),
                    "business_rules": _rate(rules, lt_min, workday_minutes),
                    "deliverables": _rate(deliverables, lt_min, workday_minutes),
                    "active_hours": _rate(active_hrs, lt_min, workday_minutes),
                    "tokens": _rate(tokens, lt_min, workday_minutes),
                    "cost_usd": _rate(cost_usd, lt_min, workday_minutes),
                },
                "rates_calendar": {
                    "sp": _rate(sp, lt_min, 1440.0),
                    "screens": _rate(screens, lt_min, 1440.0),
                    "tables": _rate(tables, lt_min, 1440.0),
                    "business_rules": _rate(rules, lt_min, 1440.0),
                    "deliverables": _rate(deliverables, lt_min, 1440.0),
                    "active_hours": _rate(active_hrs, lt_min, 1440.0),
                    "tokens": _rate(tokens, lt_min, 1440.0),
                    "cost_usd": _rate(cost_usd, lt_min, 1440.0),
                },
            }
        )

    issue_rows.sort(key=lambda r: r["done_at"])

    # --- Active Workload Days (strictly days that had recorded workload) ---
    wl_dates = sorted(set(worklog_summary.get("workload_dates") or []))
    if not wl_dates:
        wl_dates = sorted({r["done_date"] for r in issue_rows if r.get("done_date")})
    workload_days = len(wl_dates)

    # --- Cumulative Aggregation ---
    lt_list = [r["lt_minutes"] for r in issue_rows]
    lt_wall_list = [r["lt_wall_minutes"] for r in issue_rows]
    total_lt_min = round(sum(lt_list), 1)
    total_lt_wall_min = round(sum(lt_wall_list), 1)
    total_sp = sum(r["sp"] for r in issue_rows)
    total_screens = sum(r["screens"] for r in issue_rows)
    total_tables = sum(r["tables"] for r in issue_rows)
    total_rules = sum(r["business_rules"] for r in issue_rows)
    total_tests = sum(r["tests"] for r in issue_rows)
    total_deliverables = total_rules + total_screens + total_tables + total_tests

    # Prefer full worklog totals when worklog covers open/additional sessions
    issue_active_min = round(sum(r["active_minutes"] for r in issue_rows), 1)
    wl_total_min = float(worklog_summary.get("total_minutes", 0.0))
    total_active_min = round(max(issue_active_min, wl_total_min), 1)
    total_active_hrs = round(total_active_min / 60.0, 2)
    fte_days = round(total_active_hrs / 8.0, 4) if total_active_hrs > 0 else 0.0

    issue_tokens = sum(r["tokens"] for r in issue_rows)
    wl_total_tokens = int(worklog_summary.get("total_tokens", 0))
    total_tokens = max(issue_tokens, wl_total_tokens)

    issue_cost_usd = round(sum(r["cost_usd"] for r in issue_rows), 4)
    wl_total_cost_usd = float(worklog_summary.get("total_cost_usd", 0.0))
    total_cost_usd = round(max(issue_cost_usd, wl_total_cost_usd), 4)

    # Closed bugs count (all closed non-cancelled type:bug issues)
    total_bugs_closed = int(kpis.get("bugs_closed", sum(1 for r in issue_rows if r["is_bug"])))

    def _pack_metric(total_val: float) -> dict[str, Any]:
        return {
            "total": round(total_val, 4) if isinstance(total_val, float) else total_val,
            "per_workload_day": _per_day(float(total_val), workload_days),
            "per_fte_day": round(float(total_val) / fte_days, 2) if fte_days > 0 else None,
            "per_workday": _rate(total_val, total_lt_min, workday_minutes),
            "per_calendar_day": _rate(total_val, total_lt_min, 1440.0),
            "per_lt_minute": round(total_val / total_lt_min, 6) if total_lt_min > 0 else None,
        }

    sub_summary: dict[str, Any] | None = None
    if sub_cfg:
        prorated_local = round(total_active_hrs * sub_cfg["hourly_rate"], 2)
        api_local = round(total_cost_usd * sub_cfg["usd_to_local_rate"], 2)
        sub_summary = {
            "monthly_cost": sub_cfg["monthly_cost"],
            "currency": sub_cfg["currency"],
            "currency_symbol": sub_cfg["currency_symbol"],
            "hourly_rate": sub_cfg["hourly_rate"],
            "usd_to_local_rate": sub_cfg["usd_to_local_rate"],
            "prorated_cost": prorated_local,
            "per_workload_day": _per_day(prorated_local, workload_days),
            "per_fte_day": round(prorated_local / fte_days, 2) if fte_days > 0 else None,
            "per_workday": _rate(prorated_local, total_lt_min, workday_minutes),
            "per_calendar_day": _rate(prorated_local, total_lt_min, 1440.0),
            "cost_per_sp": round(prorated_local / total_sp, 4) if total_sp > 0 else None,
            "api_equivalent_local": api_local,
            "roi_vs_prorated": round(api_local / prorated_local, 1) if prorated_local > 0 else None,
            "roi_vs_monthly": round(api_local / sub_cfg["monthly_cost"], 1) if sub_cfg["monthly_cost"] > 0 else None,
        }
        total_cost_prorated = prorated_local
    else:
        total_cost_prorated = total_cost_usd

    cumulative = {
        "delivered_issues": len(issue_rows),
        "confirmed_count": confirmed_count,
        "estimated_count": estimated_count,
        "workday_minutes": workday_minutes,
        "workload_days": workload_days,
        "workload_dates": wl_dates,
        "fte_days": fte_days,
        "lt_window_count": lt_window_count,
        "lt_minutes_total": total_lt_min,
        "lt_minutes_avg": round(total_lt_min / len(lt_list), 1) if lt_list else None,
        "lt_minutes_p50": round(_percentile(lt_list, 50) or 0.0, 1) if lt_list else None,
        "lt_minutes_p85": round(_percentile(lt_list, 85) or 0.0, 1) if lt_list else None,
        "lt_wall_minutes_avg": round(total_lt_wall_min / len(lt_wall_list), 1) if lt_wall_list else None,
        "lt_wall_minutes_p50": round(_percentile(lt_wall_list, 50) or 0.0, 1) if lt_wall_list else None,
        "lt_minutes_per_workload_day": _per_day(total_lt_min, workload_days),
        "lt_workdays_total": round(total_lt_min / workday_minutes, 2) if total_lt_min > 0 else 0.0,
        "lt_calendar_days_total": round(total_lt_min / 1440.0, 2) if total_lt_min > 0 else 0.0,
        "work_efficiency_pct": round((total_active_min / total_lt_min) * 100.0, 1) if total_lt_min > 0 else None,
        "cost_per_sp": round(total_cost_usd / total_sp, 4) if total_sp > 0 else None,
        "prorated_cost_symbol": currency_symbol,
        "prorated_cost_currency": currency_code,
        "is_prorated_plan": sub_cfg is not None,
        "subscription": sub_summary,
        "unpriced_models": worklog_summary.get("unpriced_models") or [],
        "metrics": {
            "issues": _pack_metric(len(issue_rows)),
            "sp": _pack_metric(total_sp),
            "screens": _pack_metric(total_screens),
            "tables": _pack_metric(total_tables),
            "business_rules": _pack_metric(total_rules),
            "tests": _pack_metric(total_tests),
            "deliverables": _pack_metric(total_deliverables),
            "active_hours": _pack_metric(total_active_hrs),
            "tokens": _pack_metric(total_tokens),
            "cost_usd": _pack_metric(total_cost_usd),
            "cost_prorated": _pack_metric(total_cost_prorated),
            "bugs_closed": _pack_metric(total_bugs_closed),
        },
    }

    # --- Historical Aggregation (By Day: anchored to project start_date or earliest activity, max 30d) ---
    today_date = now.date()
    min_30d = today_date - timedelta(days=29)
    effective_start = min_30d
    if start_date:
        try:
            parsed_start = datetime.strptime(start_date, "%Y-%m-%d").date()
            effective_start = max(min_30d, min(parsed_start, today_date))
        except ValueError:
            pass
    else:
        candidate_dates: list[str] = list(wl_dates) + [r["done_date"] for r in issue_rows if r.get("done_date")]
        if candidate_dates:
            try:
                earliest = datetime.strptime(min(candidate_dates), "%Y-%m-%d").date()
                effective_start = max(min_30d, min(earliest, today_date))
            except ValueError:
                pass

    cumulative["project_start_date"] = effective_start.strftime("%Y-%m-%d")
    num_days = (today_date - effective_start).days + 1
    day_keys = [(effective_start + timedelta(days=offset)).strftime("%Y-%m-%d") for offset in range(num_days)]

    rows_by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in issue_rows:
        rows_by_day[row["done_date"]].append(row)

    # Closed bugs by closed_at date (includes bugs even if they lacked Refin->Done LT)
    closed_bugs_by_day: dict[str, int] = defaultdict(int)
    closed_bugs_by_week: dict[str, int] = defaultdict(int)
    for m in per_issue:
        if m.get("is_cancelled") or m.get("state") != "closed" or m.get("issue_type") != "bug":
            continue
        ts_ref = m.get("closed_at") or m.get("done_at")
        if ts_ref:
            closed_bugs_by_day[ts_ref.strftime("%Y-%m-%d")] += 1
            closed_bugs_by_week[_iso_week(ts_ref)] += 1

    wl_by_date_hrs = worklog_summary.get("by_date_hours") or {}
    wl_by_date_tok = worklog_summary.get("by_date_tokens") or {}
    wl_by_date_cost_usd = worklog_summary.get("by_date_cost_usd") or {}

    historical_by_day: list[dict[str, Any]] = []
    for dk in day_keys:
        rows = rows_by_day.get(dk, [])
        d_lt_total = round(sum(r["lt_minutes"] for r in rows), 1)
        d_lt_avg = round(d_lt_total / len(rows), 1) if rows else 0.0
        d_sp = sum(r["sp"] for r in rows)
        d_sc = sum(r["screens"] for r in rows)
        d_tb = sum(r["tables"] for r in rows)
        d_br = sum(r["business_rules"] for r in rows)
        d_ts = sum(r["tests"] for r in rows)
        d_deliv = d_sc + d_tb + d_br + d_ts

        d_ah = float(wl_by_date_hrs.get(dk, 0.0))
        if d_ah == 0.0 and rows:
            d_ah = round(sum(r["active_hours"] for r in rows), 2)
        d_tok = int(wl_by_date_tok.get(dk, 0))
        if d_tok == 0 and rows:
            d_tok = sum(r["tokens"] for r in rows)
        d_cost_usd = float(wl_by_date_cost_usd.get(dk, 0.0))
        if d_cost_usd == 0.0 and rows:
            d_cost_usd = round(sum(r["cost_usd"] for r in rows), 4)
        d_cost_prorated = (
            round(d_ah * hourly_rate, 2)
            if hourly_rate is not None
            else round(d_cost_usd, 4)
        )
        d_bugs = closed_bugs_by_day.get(dk, 0)

        historical_by_day.append(
            {
                "date": dk,
                "label": f"{dk[8:10]}/{dk[5:7]}",
                "issues_count": len(rows),
                "lt_minutes": d_lt_avg,
                "lt_minutes_total": d_lt_total,
                "sp": d_sp,
                "screens": d_sc,
                "tables": d_tb,
                "business_rules": d_br,
                "tests": d_ts,
                "deliverables": d_deliv,
                "active_hours": round(d_ah, 2),
                "tokens": d_tok,
                "cost_usd": round(d_cost_usd, 4),
                "cost_prorated": d_cost_prorated,
                "bugs": d_bugs,
            }
        )

    # --- Historical Aggregation (By ISO Week) ---
    week_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in issue_rows:
        week_buckets[row["week"]].append(row)

    all_weeks = sorted(set(week_buckets.keys()) | set(closed_bugs_by_week.keys()))
    historical_by_week: list[dict[str, Any]] = []
    for wk in all_weeks:
        rows = week_buckets.get(wk, [])
        w_lt = round(sum(r["lt_minutes"] for r in rows), 1)
        w_lt_avg = round(w_lt / len(rows), 1) if rows else 0.0
        w_sp = sum(r["sp"] for r in rows)
        w_sc = sum(r["screens"] for r in rows)
        w_tb = sum(r["tables"] for r in rows)
        w_br = sum(r["business_rules"] for r in rows)
        w_ts = sum(r["tests"] for r in rows)
        w_deliv = w_sc + w_tb + w_br + w_ts
        w_am = sum(r["active_minutes"] for r in rows)
        w_ah = round(w_am / 60.0, 2)
        w_tok = sum(r["tokens"] for r in rows)
        w_cost_usd = round(sum(r["cost_usd"] for r in rows), 4)
        w_cost_prorated = (
            round(w_ah * hourly_rate, 2)
            if hourly_rate is not None
            else w_cost_usd
        )
        w_bugs = closed_bugs_by_week.get(wk, 0)
        historical_by_week.append(
            {
                "week": wk,
                "label": wk[-3:],
                "issues_count": len(rows),
                "lt_minutes": w_lt_avg,
                "lt_minutes_total": w_lt,
                "lt_minutes_avg": w_lt_avg,
                "sp": w_sp,
                "screens": w_sc,
                "tables": w_tb,
                "business_rules": w_br,
                "tests": w_ts,
                "deliverables": w_deliv,
                "active_hours": w_ah,
                "work_efficiency_pct": round((w_am / w_lt) * 100.0, 1) if w_lt > 0 else 0.0,
                "tokens": w_tok,
                "cost_usd": w_cost_usd,
                "cost_prorated": w_cost_prorated,
                "bugs": w_bugs,
                "rates_workday": {
                    "sp": _rate(w_sp, w_lt, workday_minutes) or 0.0,
                    "screens": _rate(w_sc, w_lt, workday_minutes) or 0.0,
                    "tables": _rate(w_tb, w_lt, workday_minutes) or 0.0,
                    "business_rules": _rate(w_br, w_lt, workday_minutes) or 0.0,
                    "deliverables": _rate(w_deliv, w_lt, workday_minutes) or 0.0,
                    "active_hours": _rate(w_ah, w_lt, workday_minutes) or 0.0,
                    "tokens": _rate(w_tok, w_lt, workday_minutes) or 0.0,
                    "cost_usd": _rate(w_cost_usd, w_lt, workday_minutes) or 0.0,
                },
                "rates_calendar": {
                    "sp": _rate(w_sp, w_lt, 1440.0) or 0.0,
                    "screens": _rate(w_sc, w_lt, 1440.0) or 0.0,
                    "tables": _rate(w_tb, w_lt, 1440.0) or 0.0,
                    "business_rules": _rate(w_br, w_lt, 1440.0) or 0.0,
                    "deliverables": _rate(w_deliv, w_lt, 1440.0) or 0.0,
                    "active_hours": _rate(w_ah, w_lt, 1440.0) or 0.0,
                    "tokens": _rate(w_tok, w_lt, 1440.0) or 0.0,
                    "cost_usd": _rate(w_cost_usd, w_lt, 1440.0) or 0.0,
                },
            }
        )

    resolved_cost_cfg = cost_config if cost_config is not None else (load_cost_config() if auto_load_cost_config else None)
    economics = compute_economic_metrics(
        issue_rows=issue_rows,
        worklog_summary=worklog_summary,
        cost_config=resolved_cost_cfg,
        sub_cfg=sub_cfg,
        profile=profile,
    )
    cumulative["economics"] = economics

    return {
        "cumulative": cumulative,
        "historical_by_day": historical_by_day,
        "historical_by_week": historical_by_week,
        "historical_by_issue": issue_rows,
        "economics": economics,
    }


def _fmt_min(val: float | None) -> str:
    if val is None:
        return "—"
    if val >= 60:
        return f"{val:,.0f}m"
    return f"{val:.1f}m"


def _fmt_compact(val: float | None, prefix: str = "", suffix: str = "", digits: int = 1) -> str:
    if val is None:
        return "—"
    if abs(val) >= 1_000_000:
        return f"{prefix}{val / 1_000_000:.2f}M{suffix}"
    if abs(val) >= 1_000:
        return f"{prefix}{val / 1_000:.1f}k{suffix}"
    if digits == 0:
        return f"{prefix}{int(round(val))}{suffix}"
    return f"{prefix}{val:.{digits}f}{suffix}"


def _render_role_bars(by_role_hours: dict[str, float]) -> str:
    total_h = sum(by_role_hours.values())
    max_h = max(by_role_hours.values(), default=0.0) or 1.0
    colors = {
        "PO/Refin": "#0EA5E9",
        "UX/Proto": "#14B8A6",
        "Dev": "#2563EB",
        "QA": "#D97706",
        "Release/DevOps": "#10B981",
    }
    rows: list[str] = []
    for role in CANONICAL_ROLES:
        hrs = by_role_hours.get(role, 0.0)
        bar_pct = min(100.0, (hrs / max_h) * 100.0) if hrs > 0 else 0.0
        share_pct = (hrs / total_h * 100.0) if total_h > 0 else 0.0
        color = colors.get(role, "#38BDF8")
        rows.append(
            f"<tr>"
            f"<td><strong>{html.escape(role)}</strong></td>"
            f"<td class='bar-cell'><div class='bar-track'><div class='bar-fill' style='width:{bar_pct:.1f}%;background:{color};'></div></div></td>"
            f"<td class='num'>{hrs:.2f}h</td>"
            f"<td class='num muted'>{hrs * 60:.0f}m</td>"
            f"<td class='num muted'>{share_pct:.0f}%</td>"
            f"</tr>"
        )
    return "\n".join(rows)


def _render_stage_bars(by_stage_hours: dict[str, float]) -> str:
    non_zero = {st: h for st, h in by_stage_hours.items() if h > 0}
    if not non_zero:
        return (
            "<tr><td colspan='5' class='muted' style='text-align:center;padding:18px;'>"
            "Sem registros de horas por etapa no worklog.</td></tr>"
        )
    total_h = sum(non_zero.values())
    max_h = max(non_zero.values(), default=0.0) or 1.0

    ordered_stages: list[str] = [s for s in STAGE_DISPLAY_ORDER if s in non_zero]
    for st in sorted(non_zero.keys()):
        if st not in ordered_stages:
            ordered_stages.append(st)

    stage_colors = {
        "Refin": "#0EA5E9",
        "RefinBacklog": "#0284C7",
        "Prototype": "#14B8A6",
        "ProtBacklog": "#0D9488",
        "Development": "#2563EB",
        "DevBacklog": "#3B82F6",
        "QA": "#D97706",
        "QABacklog": "#F59E0B",
        "Done": "#10B981",
        "StagingValidation": "#059669",
        "PreProdValidation": "#047857",
    }

    rows: list[str] = []
    for stage in ordered_stages:
        hrs = non_zero[stage]
        bar_pct = min(100.0, (hrs / max_h) * 100.0)
        share_pct = (hrs / total_h * 100.0) if total_h > 0 else 0.0
        color = stage_colors.get(stage, "#38BDF8")
        rows.append(
            f"<tr>"
            f"<td class='mono'><strong>{html.escape(stage)}</strong></td>"
            f"<td class='bar-cell'><div class='bar-track'><div class='bar-fill' style='width:{bar_pct:.1f}%;background:{color};'></div></div></td>"
            f"<td class='num'>{hrs:.2f}h</td>"
            f"<td class='num muted'>{hrs * 60:.0f}m</td>"
            f"<td class='num muted'>{share_pct:.0f}%</td>"
            f"</tr>"
        )
    return "\n".join(rows)


def _render_non_linearity_svg(curve: list[dict[str, Any]], sym: str) -> str:
    """Render an inline SVG bar chart showing TCO / SP across observed open-ended Fibonacci tiers."""
    if not curve:
        return '<div class="muted" style="padding:12px 0;">Sem issues com SP concluídas para plotar a curva por tier.</div>'

    W, H = 560, 170
    pL, pR, pT, pB = 64, 18, 22, 32
    plotW = W - pL - pR
    plotH = H - pT - pB
    vals = [float(pt.get("tco_per_sp") or 0.0) for pt in curve]
    max_v = max(vals) if vals and max(vals) > 0 else 1.0
    slot = plotW / max(len(curve), 1)
    bar_w = max(18.0, min(52.0, slot * 0.56))

    parts = [f'<svg viewBox="0 0 {W} {H}" class="chart-svg" role="img" aria-label="Curva de Não-Linearidade TCO por SP">']
    for frac in (0.0, 0.5, 1.0):
        y = pT + plotH * (1.0 - frac)
        parts.append(f'<line x1="{pL}" y1="{y:.1f}" x2="{W - pR}" y2="{y:.1f}" stroke="#1E293B" stroke-width="1"/>')
        parts.append(
            f'<text x="{pL - 8}" y="{y + 3:.1f}" text-anchor="end" fill="#94A3B8" font-size="10">{html.escape(sym)} {max_v * frac:,.0f}</text>'
        )

    line_pts: list[str] = []
    for idx, pt in enumerate(curve):
        v = float(pt.get("tco_per_sp") or 0.0)
        cx = pL + idx * slot + slot / 2.0
        bh = (v / max_v) * plotH if v > 0 else 0.0
        by = pT + plotH - bh
        line_pts.append(f"{cx:.1f},{by:.1f}")
        parts.append(
            f'<rect x="{cx - bar_w / 2.0:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="#10B981" fill-opacity="0.72">'
            f'<title>sp:{pt["sp_tier"]} ({pt["issues"]} US) — {html.escape(sym)} {v:,.2f}/SP</title></rect>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{max(pT - 4, by - 5):.1f}" text-anchor="middle" fill="#E2E8F0" font-size="10" font-weight="600">{html.escape(sym)} {v:,.0f}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{H - 10}" text-anchor="middle" fill="#94A3B8" font-size="10">sp:{pt["sp_tier"]}</text>'
        )

    if len(line_pts) >= 2:
        parts.append(
            f'<polyline points="{" ".join(line_pts)}" fill="none" stroke="#38BDF8" stroke-width="2" stroke-dasharray="4 3"/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def render_economic_section(
    economics: dict[str, Any] | None,
    redact_costs: bool = False,
) -> str:
    """Render the Economic & Pricing (TCO / SP Done) section, or privacy notice when redacted."""
    if redact_costs:
        return (
            '<section class="card" style="margin-bottom:18px;border-color:rgba(56,189,248,0.35);">'
            '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">'
            '<div><strong>Modo Público Ativo (<code>--redact-costs</code>)</strong>'
            '<div class="muted" style="font-size:12px;margin-top:2px;">Taxas horárias, valores comerciais de TCO / SP Done e margens foram omitidos deste relatório para compartilhamento seguro.</div></div>'
            '<span class="badge">Commercial Costs Redacted</span></div></section>'
        )
    if not economics:
        return ""

    sym = html.escape(str(economics["currency_symbol"]))
    cur = html.escape(str(economics["currency"]))
    profile = html.escape(str(economics["profile"]))
    ai_mode_lbl = "API Token × FX" if economics["ai_mode"] == "api" else "Subscription Prorated"
    overhead_pct = float(economics["overhead_pct"])

    def _money(val: float | None) -> str:
        if val is None:
            return "—"
        return f"{sym} {val:,.2f}"

    mean_str = _money(economics["tco_per_sp_mean"])
    p50_str = _money(economics["tco_per_sp_p50"])
    p85_str = _money(economics["tco_per_sp_p85"])
    ai_sp_str = _money(economics["ai_cost_per_sp"])
    hrs_sp_str = f"{economics['hours_per_sp']:.2f}h" if economics["hours_per_sp"] is not None else "—"
    rework_str = f"{economics['rework_pct']:.1f}%"

    target_sp = economics.get("target_per_sp")
    margin_sp = economics.get("margin_per_sp")
    margin_pct = economics.get("margin_pct")
    if target_sp is not None and margin_sp is not None and margin_pct is not None:
        margin_val = f"{sym} {margin_sp:+,.2f} ({margin_pct:+.1f}%)"
        margin_sub = f"Target: {sym} {target_sp:,.2f}/SP"
        margin_accent = "accent-emerald" if margin_sp >= 0 else "accent-red"
    elif target_sp is not None:
        margin_val = "—"
        margin_sub = f"Target: {sym} {target_sp:,.2f}/SP"
        margin_accent = "accent-sky"
    else:
        margin_val = "—"
        margin_sub = "Configure COST_TARGET_PER_SP no .env"
        margin_accent = "accent-sky"

    inc = economics["lean_inception"]
    curve = economics["non_linearity_curve"]
    curve_svg = _render_non_linearity_svg(curve, economics["currency_symbol"])

    seg_rows: list[str] = []
    for seg in economics["segmentation"]["by_type"]:
        seg_rows.append(
            f"<tr><td><strong>{html.escape(seg['issue_type'])}</strong></td>"
            f"<td class='num'>{seg['issues']}</td>"
            f"<td class='num'>{seg['total_sp']}</td>"
            f"<td class='num'>{seg['hours_total']:.2f}h</td>"
            f"<td class='num'>{_money(seg['tco_total'])}</td>"
            f"<td class='num'>{_money(seg['tco_per_sp'])}</td></tr>"
        )
    seg_rows_html = "\n".join(seg_rows) or '<tr><td colspan="6" class="muted">Sem entregas no período.</td></tr>'

    return f"""
    <section class="card" id="v4-economic-engine" style="margin-bottom:20px;">
      <div class="v3-chart-header" style="margin-bottom:14px;">
        <div>
          <h2 class="panel-title" style="margin:0;">Economic &amp; Pricing Engine &mdash; TCO / SP Done ({cur})</h2>
          <p class="panel-sub" style="margin:2px 0 0;">
            Perfil: <strong>{profile}</strong> &middot; Modo IA: <strong>{ai_mode_lbl}</strong> &middot; Overhead: <strong>{overhead_pct:.1f}%</strong> sobre (Humano + IA) &middot; Base: <strong>{economics['total_sp_done']} SP</strong> entregues
          </p>
        </div>
        <span class="badge">Protected .env Pricing</span>
      </div>

      <div class="kpi-grid-7" style="grid-template-columns:repeat(auto-fit,minmax(180px,1fr));margin-bottom:16px;">
        <div class="kpi-card accent-emerald">
          <div class="kpi-label">TCO / SP Done (Média)</div>
          <div class="kpi-value">{mean_str}</div>
          <div class="kpi-sub">P50: {p50_str} &middot; P85: {p85_str}</div>
        </div>
        <div class="kpi-card {margin_accent}">
          <div class="kpi-label">Margem vs. Target</div>
          <div class="kpi-value">{margin_val}</div>
          <div class="kpi-sub">{margin_sub}</div>
        </div>
        <div class="kpi-card accent-amber">
          <div class="kpi-label">AI Cost / SP</div>
          <div class="kpi-value">{ai_sp_str}</div>
          <div class="kpi-sub">Total IA: {_money(economics['total_delivery_ai'])}</div>
        </div>
        <div class="kpi-card accent-sky">
          <div class="kpi-label">Active Hours / SP</div>
          <div class="kpi-value">{hrs_sp_str}</div>
          <div class="kpi-sub">Humano/SP: {_money(economics['human_cost_per_sp'])}</div>
        </div>
        <div class="kpi-card accent-red">
          <div class="kpi-label">Rework % (Bugs)</div>
          <div class="kpi-value">{rework_str}</div>
          <div class="kpi-sub">{economics['bug_count']} bugs &middot; {_money(economics['bug_rework_tco'])} ({economics['bug_rework_hours']:.2f}h)</div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-bottom:16px;">
        <div style="background:var(--surface-2);border:1px solid var(--border);border-radius:10px;padding:14px;">
          <h3 style="margin:0 0 4px;font-size:13px;">Curva de Não-Linearidade por Tier de SP</h3>
          <p class="muted" style="margin:0 0 10px;font-size:11px;">Fibonacci aberto (sp:1..89+) &mdash; TCO médio por SP em cada faixa</p>
          {curve_svg}
        </div>
        <div style="background:var(--surface-2);border:1px solid var(--border);border-radius:10px;padding:14px;">
          <h3 style="margin:0 0 4px;font-size:13px;">Segmentação ({profile}) por Tipo de Demanda</h3>
          <p class="muted" style="margin:0 0 10px;font-size:11px;">Features vs. Chores vs. Bugs (Bugs = 0 SP no denominador)</p>
          <table>
            <thead><tr><th>Tipo</th><th class="num">US</th><th class="num">SP</th><th class="num">Horas</th><th class="num">TCO Total</th><th class="num">TCO/SP</th></tr></thead>
            <tbody>{seg_rows_html}</tbody>
          </table>
        </div>
      </div>

      <div style="background:rgba(56,189,248,0.06);border:1px solid rgba(56,189,248,0.25);border-radius:10px;padding:12px 14px;display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;">
        <div>
          <strong style="font-size:13px;">Lean Inception (Bloco Isolado &mdash; Excluído do TCO / SP Done)</strong>
          <div class="muted" style="font-size:12px;margin-top:2px;">
            {inc['entries_count']} sessões (<code>phase=inception</code>) &middot; {inc['hours']:.2f}h ativas &middot; {_fmt_compact(inc['tokens'], digits=1)} tokens
          </div>
        </div>
        <div style="display:flex;gap:16px;font-size:12px;flex-wrap:wrap;">
          <span>Humano: <strong>{_money(inc['human_cost'])}</strong></span>
          <span>IA: <strong>{_money(inc['ai_cost'])}</strong></span>
          <span>TCO Inception: <strong style="color:#38BDF8;">{_money(inc['tco_total'])}</strong></span>
        </div>
      </div>
    </section>
    """


def render_v4_kpis_tab(
    v3: dict[str, Any],
    kpis: dict[str, Any],
    worklog_summary: dict[str, Any],
    redact_costs: bool = False,
) -> str:
    """Render Tab 1 (KPIs): 7 Hero Cards + Multiselect Small Multiples + Daily Throughput + Active Hours."""
    c = v3["cumulative"]
    m = c["metrics"]
    wd = c["workload_days"]
    wd_label = f"{wd} dia{'s' if wd != 1 else ''} com workload"

    unpriced = c.get("unpriced_models") or []
    unpriced_banner = (
        f"<div class='v3-alert'>Modelos sem tabela de preço: {html.escape(', '.join(unpriced))} — "
        f"tokens contabilizados; adicione tarifas em <code>model_pricing.json</code>.</div>"
        if unpriced
        else ""
    )

    sym = html.escape(c["prorated_cost_symbol"])
    sub = c.get("subscription")
    fte_days = c.get("fte_days", 0.0)
    fte_label = f"{fte_days:.2f} dias eq. (8h)"

    if sub:
        cost_total_str = f"{sym} {sub['prorated_cost']:.2f}"
        cost_daily_real = f"{sym} {sub['per_workload_day']:.2f} / dia" if sub["per_workload_day"] is not None else "—"
        cost_daily_fte = f"{sym} {sub['per_fte_day']:.2f} / dia 8h" if sub.get("per_fte_day") is not None else "—"
        cost_sub_extra = f"Plano {sym} {sub['monthly_cost']:.0f}/mês &middot; API ref: ${m['cost_usd']['total']:.2f}"
        cost_label = "6. Custo Tokens"
    else:
        cost_total_str = f"${m['cost_usd']['total']:.2f}"
        cost_daily_real = f"${m['cost_usd']['per_workload_day']:.2f} / dia" if m["cost_usd"]["per_workload_day"] is not None else "—"
        cost_daily_fte = f"${m['cost_usd']['per_fte_day']:.2f} / dia 8h" if m["cost_usd"].get("per_fte_day") is not None else "—"
        cost_sub_extra = f"${c['cost_per_sp']:.2f}/SP" if c["cost_per_sp"] is not None else "API USD"
        cost_label = "6. Custo Tokens"

    def _hero_card(
        label: str,
        total_str: str,
        daily_real: str,
        daily_fte: str,
        accent: str,
        detail: str,
        show_daily: bool = True,
    ) -> str:
        daily_block = (
            f'\n        <div class="kpi-daily">Média: <strong class="kpi-daily-val" data-real="{html.escape(daily_real)}" data-fte="{html.escape(daily_fte)}">{html.escape(daily_fte)}</strong></div>'
            if show_daily
            else ""
        )
        return f"""
      <div class="card kpi-hero">
        <div class="kpi-label">{label}</div>
        <div class="kpi-value {accent}">{total_str}</div>{daily_block}
        <div class="kpi-sub">{detail}</div>
      </div>"""

    lt_total_str = _fmt_min(c["lt_minutes_total"]) if c["lt_minutes_total"] > 0 else "—"
    lt_avg_main = _fmt_min(c["lt_minutes_avg"]) if c["lt_minutes_avg"] is not None else "—"
    wall_p50_str = _fmt_min(c.get("lt_wall_minutes_p50"))
    lt_detail = f"P50: {_fmt_min(c['lt_minutes_p50'])} &middot; P85: {_fmt_min(c['lt_minutes_p85'])} &middot; Corrido P50: {wall_p50_str}"

    iss_real = f"{m['issues']['per_workload_day']:.1f} / dia" if m["issues"]["per_workload_day"] is not None else "—"
    iss_fte = f"{m['issues']['per_fte_day']:.1f} / dia 8h" if m["issues"].get("per_fte_day") is not None else "—"
    sp_real = f"{m['sp']['per_workload_day']:.1f} SP / dia" if m["sp"]["per_workload_day"] is not None else "—"
    sp_fte = f"{m['sp']['per_fte_day']:.1f} SP / dia 8h" if m["sp"].get("per_fte_day") is not None else "—"
    deliv_real = (
        f"{m['deliverables']['per_workload_day']:.1f} itens / dia"
        if m["deliverables"]["per_workload_day"] is not None
        else "—"
    )
    deliv_fte = (
        f"{m['deliverables']['per_fte_day']:.1f} itens / dia 8h"
        if m["deliverables"].get("per_fte_day") is not None
        else "—"
    )
    tok_real = (
        f"{_fmt_compact(m['tokens']['per_workload_day'], digits=1)} / dia"
        if m["tokens"]["per_workload_day"] is not None
        else "—"
    )
    tok_fte = (
        f"{_fmt_compact(m['tokens']['per_fte_day'], digits=1)} / dia 8h"
        if m["tokens"].get("per_fte_day") is not None
        else "—"
    )
    hrs_real = (
        f"{m['active_hours']['per_workload_day']:.2f}h / dia"
        if m["active_hours"]["per_workload_day"] is not None
        else "—"
    )
    hrs_fte = f"8.00h / dia ({fte_label})" if fte_days > 0 else "—"
    bugs_real = (
        f"{m['bugs_closed']['per_workload_day']:.2f} / dia"
        if m["bugs_closed"]["per_workload_day"] is not None
        else "—"
    )
    bugs_fte = (
        f"{m['bugs_closed']['per_fte_day']:.2f} / dia 8h"
        if m["bugs_closed"].get("per_fte_day") is not None
        else "—"
    )

    cards_html = "\n".join(
        [
            _hero_card(
                "1. Lead Time (Média / US)",
                lt_avg_main,
                "",
                "",
                "accent-sky",
                lt_detail,
                show_daily=False,
            ),
            _hero_card(
                "2. US Entregues",
                f"{m['issues']['total']}",
                iss_real,
                iss_fte,
                "accent-sky",
                f"{kpis.get('closed_issues', 0)} fechadas &middot; {kpis.get('open_issues', 0)} abertas",
            ),
            _hero_card(
                "3. Story Points (SP)",
                f"{m['sp']['total']} SP",
                sp_real,
                sp_fte,
                "accent-emerald",
                f"{c['delivered_issues']} US entregues",
            ),
            _hero_card(
                "4. BR + Telas + Tabelas + Testes",
                f"{m['deliverables']['total']}",
                deliv_real,
                deliv_fte,
                "accent-teal",
                f"{m['business_rules']['total']} BR &middot; {m['screens']['total']} Telas &middot; {m['tables']['total']} Tabelas &middot; {m['tests']['total']} Testes",
            ),
            _hero_card(
                "5. Tokens",
                _fmt_compact(m["tokens"]["total"], digits=1),
                tok_real,
                tok_fte,
                "accent-amber",
                f"Base: {wd_label}",
            ),
            _hero_card(
                cost_label,
                cost_total_str,
                cost_daily_real,
                cost_daily_fte,
                "accent-emerald",
                cost_sub_extra,
            ),
            _hero_card(
                "7. Total Hours (Esforço)",
                f"{m['active_hours']['total']:.2f}h",
                hrs_real,
                hrs_fte,
                "accent-sky",
                f"{worklog_summary.get('entries_count', 0)} sessões (corte 15m)",
            ),
            _hero_card(
                "8. Total Bugs (Fechados)",
                f"{m['bugs_closed']['total']}",
                bugs_real,
                bugs_fte,
                "accent-red",
                f"{kpis.get('bug_ratio_pct', 0.0):.1f}% das US fechadas",
            ),
        ]
    )

    stage_rows = _render_stage_bars(worklog_summary.get("by_stage_hours") or {})

    # Align daily throughput buckets strictly to the exact same day_keys as historical_by_day
    tp_by_date = {d["date"]: d for d in (kpis.get("daily_throughput_30d") or [])}
    aligned_tp = [
        tp_by_date.get(
            d["date"],
            {"date": d["date"], "label": d["label"], "feature": 0, "bug": 0, "chore": 0, "docs": 0, "other": 0, "total": 0},
        )
        for d in v3["historical_by_day"]
    ]

    embedded_json = json.dumps(
        {
            "currency_symbol": c["prorated_cost_symbol"],
            "project_start_date": c.get("project_start_date", ""),
            "by_day": v3["historical_by_day"],
            "by_week": v3["historical_by_week"],
            "daily_throughput": aligned_tp,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    start_br = ""
    if c.get("project_start_date"):
        ps = c["project_start_date"]
        start_br = f" &middot; Início: <strong>{ps[8:10]}/{ps[5:7]}/{ps[0:4]}</strong>"

    economic_section_html = render_economic_section(c.get("economics"), redact_costs=redact_costs)

    return f"""
    {unpriced_banner}
    <section class="v4-section-head" style="flex-wrap:wrap;gap:12px;">
      <div>
        <h2 class="panel-title" style="margin:0;">Capacidade de Entrega da Esteira</h2>
        <p class="panel-sub" id="v4-rate-subtitle" style="margin:2px 0 0;" data-real="Totais acumulados e média diária sobre {wd_label}{start_br} &middot; LT calculado em janelas reais de workload" data-fte="Totais acumulados e capacidade projetada para jornada cheia de 8h ({fte_label}){start_br} &middot; LT em janelas reais de workload">Totais acumulados e capacidade projetada para jornada cheia de 8h (<strong>{fte_label}</strong>){start_br} &middot; LT em janelas reais de workload</p>
      </div>
      <div class="v3-controls" role="group" aria-label="Base da Média Diária">
        <button type="button" class="v3-pill-btn active" data-rate-mode="fte">Capacidade 8h (/ dia útil)</button>
        <button type="button" class="v3-pill-btn" data-rate-mode="real">Ritmo Real (/ dia ativo)</button>
      </div>
    </section>

    <section class="kpi-grid-7" aria-label="Principais Indicadores">
      {cards_html}
    </section>

    {economic_section_html}

    <section class="stack">
      <div class="card">
        <div class="v3-chart-header">
          <div>
            <h2 class="panel-title">Historical View &mdash; Evolução Diária dos Indicadores</h2>
            <p class="panel-sub" style="margin-bottom:0;">Colunas diárias alinhadas verticalmente no formato de barras com média de referência</p>
          </div>
          <div class="v3-controls">
            <button type="button" class="v3-pill-btn" data-hist-range="10d">Últimos 10 dias</button>
            <button type="button" class="v3-pill-btn active" data-hist-range="30d">Desde o início (30d)</button>
            <button type="button" class="v3-pill-btn" data-hist-range="week">Por Semana</button>
          </div>
        </div>
        <div class="chip-bar" id="v4-metric-chips" role="group" aria-label="Selecionar indicadores históricos">
          <button type="button" class="metric-chip active" data-metric="lt_minutes" data-color="#38BDF8"><span class="dot" style="background:#38BDF8"></span>Lead Time</button>
          <button type="button" class="metric-chip active" data-metric="issues_count" data-color="#0EA5E9"><span class="dot" style="background:#0EA5E9"></span>US Entregues</button>
          <button type="button" class="metric-chip active" data-metric="sp" data-color="#10B981"><span class="dot" style="background:#10B981"></span>Story Points</button>
          <button type="button" class="metric-chip active" data-metric="deliverables" data-color="#14B8A6"><span class="dot" style="background:#14B8A6"></span>BR + Telas + Tabelas + Testes</button>
          <button type="button" class="metric-chip" data-metric="tokens" data-color="#F59E0B"><span class="dot" style="background:#F59E0B"></span>Tokens</button>
          <button type="button" class="metric-chip" data-metric="cost_prorated" data-color="#22C55E"><span class="dot" style="background:#22C55E"></span>Custo Tokens</button>
          <button type="button" class="metric-chip active" data-metric="active_hours" data-color="#2563EB"><span class="dot" style="background:#2563EB"></span>Total Hours (Esforço)</button>
          <button type="button" class="metric-chip" data-metric="bugs" data-color="#EF4444"><span class="dot" style="background:#EF4444"></span>Bugs Fechados</button>
          <button type="button" class="v3-pill-btn" id="v4-select-all" style="margin-left:auto;">Todos</button>
        </div>
        <div id="v4-historical-multiples" class="multiples-stack"></div>
      </div>

      <div class="card">
        <div class="v3-chart-header">
          <div>
            <h2 class="panel-title">Daily Throughput (Entregas / Dia)</h2>
            <p class="panel-sub" style="margin-bottom:0;">Issues fechadas por dia, alinhadas ao mesmo eixo diário do Historical View + linha de média</p>
          </div>
          <div class="v3-controls">
            <button type="button" class="v3-pill-btn" data-tp-window="10">Últimos 10 dias</button>
            <button type="button" class="v3-pill-btn active" data-tp-window="30">Desde o início (30d)</button>
          </div>
        </div>
        <div id="v4-daily-throughput" style="margin-top:14px;"></div>
        <div class="legend">
          <span><span class="dot" style="background:#2563EB"></span>Feature</span>
          <span><span class="dot" style="background:#EF4444"></span>Bug</span>
          <span><span class="dot" style="background:#64748B"></span>Chore</span>
          <span><span class="dot" style="background:#10B981"></span>Docs</span>
          <span><span class="dot" style="background:#F59E0B"></span>Média Diária</span>
        </div>
      </div>

      <div class="card">
        <h2 class="panel-title">Total Hours (Esforço) por Etapa do Processo</h2>
        <p class="panel-sub">Distribuição de horas ativas por etapa do fluxo Kanban (pausas &gt; 15m excluídas)</p>
        <table>
          <thead><tr><th>Etapa</th><th>Distribuição</th><th class="num">Horas</th><th class="num">Min</th><th class="num">%</th></tr></thead>
          <tbody>{stage_rows}</tbody>
        </table>
      </div>
    </section>

    <script id="v4-kpi-data" type="application/json">{embedded_json}</script>
    <script>
      (function() {{
        const el = document.getElementById('v4-kpi-data');
        if (!el) return;
        const data = JSON.parse(el.textContent || '{{}}');
        const sym = data.currency_symbol || '$';
        let histRange = '30d';
        let tpWindow = 30;

        // Shared SVG geometry so every daily column aligns vertically across all charts
        const CHART_W = 940;
        const PAD_L = 64;
        const PAD_R = 16;

        const METRIC_META = {{
          lt_minutes: {{ label: 'Lead Time (Refin → Done)', color: '#38BDF8', agg: 'avg' }},
          issues_count: {{ label: 'US Entregues', color: '#0EA5E9', agg: 'sum' }},
          sp: {{ label: 'Story Points (SP)', color: '#10B981', agg: 'sum' }},
          deliverables: {{ label: 'BR + Telas + Tabelas + Testes', color: '#14B8A6', agg: 'sum' }},
          tokens: {{ label: 'Tokens', color: '#F59E0B', agg: 'sum' }},
          cost_prorated: {{ label: 'Custo Tokens (' + sym + ')', color: '#22C55E', agg: 'sum' }},
          active_hours: {{ label: 'Total Hours (Esforço)', color: '#2563EB', agg: 'sum' }},
          bugs: {{ label: 'Bugs Fechados', color: '#EF4444', agg: 'sum' }},
        }};

        function fmtMetric(key, val) {{
          const v = Number(val) || 0;
          if (key === 'lt_minutes') return v >= 60 ? Math.round(v) + 'm' : v.toFixed(1) + 'm';
          if (key === 'cost_prorated') return sym + ' ' + v.toFixed(2);
          if (key === 'active_hours') return v.toFixed(2) + 'h';
          if (key === 'tokens') {{
            if (v >= 1000000) return (v / 1000000).toFixed(2) + 'M';
            if (v >= 1000) return (v / 1000).toFixed(1) + 'k';
            return String(Math.round(v));
          }}
          return Number.isInteger(v) ? String(v) : v.toFixed(1);
        }}

        function getSelectedMetrics() {{
          return Array.from(document.querySelectorAll('#v4-metric-chips .metric-chip.active'))
            .map((btn) => btn.getAttribute('data-metric'));
        }}

        function renderHistorical() {{
          const host = document.getElementById('v4-historical-multiples');
          if (!host) return;
          const selected = getSelectedMetrics();
          const series = histRange === 'week'
            ? (data.by_week || [])
            : (histRange === '10d' ? (data.by_day || []).slice(-10) : (data.by_day || []));

          if (!selected.length) {{
            host.innerHTML = '<div class="muted" style="padding:20px;text-align:center;">Selecione ao menos um indicador acima.</div>';
            return;
          }}
          if (!series.length) {{
            host.innerHTML = '<div class="muted" style="padding:20px;text-align:center;">Sem dados históricos no período selecionado.</div>';
            return;
          }}

          const W = CHART_W, H = 114, pL = PAD_L, pR = PAD_R, pT = 18, pB = 24;
          const plotW = W - pL - pR, plotH = H - pT - pB;
          const slot = plotW / series.length;
          const barW = Math.max(8, Math.min(36, slot * 0.58));
          const labelStep = series.length > 18 ? Math.ceil(series.length / 12) : 1;

          const strips = selected.map((key) => {{
            const meta = METRIC_META[key] || {{ label: key, color: '#38BDF8', agg: 'sum' }};
            const vals = series.map((pt) => Number(pt[key]) || 0);
            const maxV = Math.max(...vals, 1);
            const nonZero = vals.filter((v) => v > 0);
            let avgActive = nonZero.length ? nonZero.reduce((a, b) => a + b, 0) / nonZero.length : 0;
            if (key === 'lt_minutes') {{
              const sumLt = series.reduce((a, pt) => a + (Number(pt.lt_minutes_total) || 0), 0);
              const sumIss = series.reduce((a, pt) => a + (Number(pt.issues_count) || 0), 0);
              if (sumIss > 0) avgActive = sumLt / sumIss;
            }}
            const totalSum = vals.reduce((a, b) => a + b, 0);
            const headerSummary = meta.agg === 'avg'
              ? `Média: <strong style="color:var(--text)">${{fmtMetric(key, avgActive)}}</strong> &middot; Pico: ${{fmtMetric(key, Math.max(...vals, 0))}}`
              : `Total: <strong style="color:var(--text)">${{fmtMetric(key, totalSum)}}</strong> &middot; Média/dia ativo: ${{fmtMetric(key, avgActive)}} &middot; Pico: ${{fmtMetric(key, Math.max(...vals, 0))}}`;

            let svg = `<svg viewBox="0 0 ${{W}} ${{H}}" class="chart-svg" role="img" aria-label="${{meta.label}}">`;
            // Horizontal gridlines
            [0, 0.5, 1].forEach((f) => {{
              const y = pT + plotH * (1 - f);
              svg += `<line x1="${{pL}}" y1="${{y.toFixed(1)}}" x2="${{W - pR}}" y2="${{y.toFixed(1)}}" stroke="#1E293B" stroke-width="1"/>`;
              if (f !== 0.5) {{
                svg += `<text x="${{pL - 8}}" y="${{(y + 3).toFixed(1)}}" text-anchor="end" fill="#94A3B8" font-size="9">${{fmtMetric(key, maxV * f)}}</text>`;
              }}
            }});

            // Vertical column alignment guides + bars (same cx across every strip)
            series.forEach((pt, idx) => {{
              const v = vals[idx];
              const cx = pL + idx * slot + slot / 2;
              svg += `<line x1="${{cx.toFixed(1)}}" y1="${{pT}}" x2="${{cx.toFixed(1)}}" y2="${{(pT + plotH).toFixed(1)}}" stroke="#1E293B" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="2 3"/>`;
              const bh = v > 0 ? Math.max(3, (v / maxV) * plotH) : 0;
              const by = pT + plotH - bh;
              const titleTxt = `${{pt.label || pt.date || pt.week}}: ${{fmtMetric(key, v)}}`;
              if (bh > 0) {{
                svg += `<rect x="${{(cx - barW / 2).toFixed(1)}}" y="${{by.toFixed(1)}}" width="${{barW.toFixed(1)}}" height="${{bh.toFixed(1)}}" rx="3" fill="${{meta.color}}" fill-opacity="0.88"><title>${{titleTxt}}</title></rect>`;
                if (series.length <= 20) {{
                  svg += `<text x="${{cx.toFixed(1)}}" y="${{Math.max(11, by - 4).toFixed(1)}}" text-anchor="middle" fill="#E2E8F0" font-size="9" font-weight="600">${{fmtMetric(key, v)}}</text>`;
                }}
              }} else {{
                svg += `<rect x="${{(cx - barW / 2).toFixed(1)}}" y="${{(pT + plotH - 1).toFixed(1)}}" width="${{barW.toFixed(1)}}" height="1" fill="#1E293B"><title>${{titleTxt}}</title></rect>`;
              }}
              if (idx % labelStep === 0 || idx === series.length - 1) {{
                svg += `<text x="${{cx.toFixed(1)}}" y="${{H - 6}}" text-anchor="middle" fill="#94A3B8" font-size="9">${{pt.label || ''}}</text>`;
              }}
            }});

            if (avgActive > 0) {{
              const avgY = pT + plotH - (avgActive / maxV) * plotH;
              svg += `<line x1="${{pL}}" y1="${{avgY.toFixed(1)}}" x2="${{W - pR}}" y2="${{avgY.toFixed(1)}}" stroke="#F59E0B" stroke-width="1.2" stroke-dasharray="4 3" stroke-opacity="0.8"/>`;
            }}

            svg += '</svg>';
            return `
              <div class="multiple-strip">
                <div class="multiple-head">
                  <span><span class="dot" style="background:${{meta.color}}"></span><strong>${{meta.label}}</strong></span>
                  <span class="muted">${{headerSummary}}</span>
                </div>
                ${{svg}}
              </div>`;
          }});

          host.innerHTML = strips.join('');
        }}

        function renderDailyThroughput() {{
          const host = document.getElementById('v4-daily-throughput');
          if (!host) return;
          const allDays = data.daily_throughput || [];
          const series = allDays.slice(-tpWindow);
          if (!series.length) {{
            host.innerHTML = '<div class="muted" style="padding:20px;text-align:center;">Sem entregas registradas no período.</div>';
            return;
          }}

          const W = CHART_W, H = 200, pL = PAD_L, pR = PAD_R, pT = 20, pB = 30;
          const plotW = W - pL - pR, plotH = H - pT - pB;
          const maxTotal = Math.max(...series.map((d) => d.total || 0), 3);
          const avg = series.reduce((acc, d) => acc + (d.total || 0), 0) / series.length;
          const slot = plotW / series.length;
          const barW = Math.max(8, Math.min(36, slot * 0.58));
          const labelStep = series.length > 18 ? Math.ceil(series.length / 12) : 1;

          const colors = [
            ['feature', '#2563EB'],
            ['bug', '#EF4444'],
            ['chore', '#64748B'],
            ['docs', '#10B981'],
            ['other', '#94A3B8'],
          ];

          let svg = `<svg viewBox="0 0 ${{W}} ${{H}}" class="chart-svg" role="img" aria-label="Daily Throughput">`;
          [0, 0.5, 1].forEach((f) => {{
            const y = pT + plotH * (1 - f);
            svg += `<line x1="${{pL}}" y1="${{y.toFixed(1)}}" x2="${{W - pR}}" y2="${{y.toFixed(1)}}" stroke="#1E293B" stroke-width="1"/>`;
            svg += `<text x="${{pL - 8}}" y="${{(y + 4).toFixed(1)}}" text-anchor="end" fill="#94A3B8" font-size="10">${{Math.round(maxTotal * f)}}</text>`;
          }});

          series.forEach((d, idx) => {{
            const cx = pL + idx * slot + slot / 2;
            svg += `<line x1="${{cx.toFixed(1)}}" y1="${{pT}}" x2="${{cx.toFixed(1)}}" y2="${{(pT + plotH).toFixed(1)}}" stroke="#1E293B" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="2 3"/>`;
            const x = cx - barW / 2;
            let curY = pT + plotH;
            colors.forEach(([key, col]) => {{
              const cnt = d[key] || 0;
              if (cnt <= 0) return;
              const h = (cnt / maxTotal) * plotH;
              curY -= h;
              svg += `<rect x="${{x.toFixed(1)}}" y="${{curY.toFixed(1)}}" width="${{barW.toFixed(1)}}" height="${{h.toFixed(1)}}" fill="${{col}}"><title>${{d.date}} (${{key}}): ${{cnt}}</title></rect>`;
            }});
            if (d.total > 0 && series.length <= 20) {{
              svg += `<text x="${{cx.toFixed(1)}}" y="${{Math.max(12, curY - 4).toFixed(1)}}" text-anchor="middle" fill="#E2E8F0" font-size="10" font-weight="600">${{d.total}}</text>`;
            }}
            if (idx % labelStep === 0 || idx === series.length - 1) {{
              svg += `<text x="${{cx.toFixed(1)}}" y="${{H - 8}}" text-anchor="middle" fill="#94A3B8" font-size="10">${{d.label}}</text>`;
            }}
          }});

          const avgY = pT + plotH - (avg / maxTotal) * plotH;
          svg += `<line x1="${{pL}}" y1="${{avgY.toFixed(1)}}" x2="${{W - pR}}" y2="${{avgY.toFixed(1)}}" stroke="#F59E0B" stroke-width="1.5" stroke-dasharray="5 4"/>`;
          svg += `<text x="${{W - pR - 4}}" y="${{Math.max(14, avgY - 5).toFixed(1)}}" text-anchor="end" fill="#F59E0B" font-size="10" font-weight="600">Média: ${{avg.toFixed(2)}} / dia</text>`;
          svg += '</svg>';
          host.innerHTML = svg;
        }}

        document.querySelectorAll('#v4-metric-chips .metric-chip').forEach((btn) => {{
          btn.addEventListener('click', () => {{
            btn.classList.toggle('active');
            renderHistorical();
          }});
        }});

        const allBtn = document.getElementById('v4-select-all');
        if (allBtn) {{
          allBtn.addEventListener('click', () => {{
            const chips = Array.from(document.querySelectorAll('#v4-metric-chips .metric-chip'));
            const allActive = chips.every((c) => c.classList.contains('active'));
            chips.forEach((c, i) => c.classList.toggle('active', allActive ? i < 3 : true));
            renderHistorical();
          }});
        }}

        document.querySelectorAll('[data-hist-range]').forEach((btn) => {{
          btn.addEventListener('click', () => {{
            histRange = btn.getAttribute('data-hist-range');
            document.querySelectorAll('[data-hist-range]').forEach((b) => b.classList.toggle('active', b === btn));
            renderHistorical();
          }});
        }});

        document.querySelectorAll('[data-tp-window]').forEach((btn) => {{
          btn.addEventListener('click', () => {{
            tpWindow = Number(btn.getAttribute('data-tp-window')) || 10;
            document.querySelectorAll('[data-tp-window]').forEach((b) => b.classList.toggle('active', b === btn));
            renderDailyThroughput();
          }});
        }});

        document.querySelectorAll('[data-rate-mode]').forEach((btn) => {{
          btn.addEventListener('click', () => {{
            const mode = btn.getAttribute('data-rate-mode');
            document.querySelectorAll('[data-rate-mode]').forEach((b) => b.classList.toggle('active', b === btn));
            document.querySelectorAll('.kpi-daily-val').forEach((elVal) => {{
              elVal.textContent = mode === 'fte' ? elVal.getAttribute('data-fte') : elVal.getAttribute('data-real');
            }});
            const subEl = document.getElementById('v4-rate-subtitle');
            if (subEl) {{
              subEl.textContent = mode === 'fte'
                ? (subEl.getAttribute('data-fte') || '').replace(/<[^>]+>/g, '')
                : (subEl.getAttribute('data-real') || '').replace(/<[^>]+>/g, '');
            }}
          }});
        }});

        renderHistorical();
        renderDailyThroughput();
      }})();
    </script>
    """


def render_v4_database_tab(
    v3: dict[str, Any],
    kpis: dict[str, Any],
    worklog_summary: dict[str, Any],
) -> str:
    """Render Tab 3 (Base de Dados): calculation parameters, filterable issue ledger, and CSV export."""
    c = v3["cumulative"]
    issues = v3["historical_by_issue"]
    sym = html.escape(c["prorated_cost_symbol"])
    sub = c.get("subscription")

    plan_info = (
        f"Plano Rateado: <strong>{sym} {sub['monthly_cost']:.2f}/mês</strong> ({sym} {sub['hourly_rate']:.2f}/h)"
        if sub
        else "Custo de API (USD)"
    )

    table_rows: list[str] = []
    for row in reversed(issues):
        src = row["delivery_source"]
        badge_cls = "pill-active" if src == "confirmed" else ("pill-warn" if src == "git_estimated" else "pill-queue")
        badge_lbl = "confirmed" if src == "confirmed" else ("estimated" if src == "git_estimated" else "none")
        itype = row["issue_type"]
        type_cls = "badge-red" if itype == "bug" else ("badge-sky" if itype == "feature" else "badge-slate")
        title_esc = html.escape(row["title"])
        url_esc = html.escape(row.get("web_url") or "")
        link = (
            f"<a href='{url_esc}' target='_blank' rel='noopener'><strong>#{row['iid']}</strong> {title_esc}</a>"
            if url_esc
            else f"<strong>#{row['iid']}</strong> {title_esc}"
        )
        cost_cell = f"{sym} {row['cost_prorated']:.2f}" if sub else f"${row['cost_usd']:.2f}"
        search_key = html.escape(f"#{row['iid']} {row['title']} {itype}".lower())
        table_rows.append(
            f"<tr data-type='{html.escape(itype)}' data-search='{search_key}'>"
            f"<td>{link}</td>"
            f"<td><span class='badge {type_cls}'>{html.escape(itype)}</span></td>"
            f"<td class='mono'>{html.escape(row['done_date'])}</td>"
            f"<td class='num mono'>{row['lt_minutes']:,.0f}m</td>"
            f"<td class='num mono muted'>{row['lt_wall_minutes']:,.0f}m</td>"
            f"<td class='num'>{row['sp'] or '—'}</td>"
            f"<td class='num'>{row['business_rules']}</td>"
            f"<td class='num'>{row['screens']}</td>"
            f"<td class='num'>{row['tables']}</td>"
            f"<td class='num'>{row['tests']}</td>"
            f"<td class='num'><strong>{row['deliverables']}</strong></td>"
            f"<td class='num'>{row['active_hours']:.2f}h</td>"
            f"<td class='num mono'>{_fmt_compact(row['tokens'], digits=1)}</td>"
            f"<td class='num mono'>{cost_cell}</td>"
            f"<td><span class='pill {badge_cls}'>{badge_lbl}</span></td>"
            f"</tr>"
        )

    tbody_html = (
        "\n".join(table_rows)
        or "<tr><td colspan='13' class='muted' style='text-align:center;padding:20px;'>Nenhuma issue entregue registrada na base.</td></tr>"
    )

    csv_rows_json = json.dumps(
        [
            {
                "iid": r["iid"],
                "title": r["title"],
                "type": r["issue_type"],
                "done_date": r["done_date"],
                "lt_useful_minutes": r["lt_minutes"],
                "lt_wall_minutes": r["lt_wall_minutes"],
                "lt_source": r["lt_source"],
                "sp": r["sp"],
                "business_rules": r["business_rules"],
                "screens": r["screens"],
                "tables": r["tables"],
                "tests_created": r["tests"],
                "deliverables": r["deliverables"],
                "active_hours": r["active_hours"],
                "tokens": r["tokens"],
                "cost_prorated": r["cost_prorated"],
                "cost_usd_ref": r["cost_usd"],
                "source": r["delivery_source"],
            }
            for r in reversed(issues)
        ],
        ensure_ascii=False,
    ).replace("</", "<\\/")

    wl_dates_preview = ", ".join(c["workload_dates"][-10:]) if c["workload_dates"] else "—"
    if len(c["workload_dates"]) > 10:
        wl_dates_preview = f"... ({len(c['workload_dates'])} dias) " + wl_dates_preview

    return f"""
    <section class="stack">
      <div class="card">
        <h2 class="panel-title">Parâmetros &amp; Fórmulas de Cálculo</h2>
        <p class="panel-sub" style="margin-bottom:10px;">Critérios exatos utilizados para apuração dos indicadores da Aba KPIs</p>
        <div class="formula-grid">
          <div class="formula-box">
            <div class="kpi-label">Lead Time Útil (Janelas de Workload)</div>
            <div style="font-size:14px;font-weight:600;margin:6px 0;">{c.get('lt_window_count', 0)}/{c['delivered_issues']} issues em janelas reais</div>
            <div class="kpi-sub">Interseção de [Refin &rarr; Done] com blocos ativos do worklog (corte 15m); fallback corrido sem worklog</div>
          </div>
          <div class="formula-box">
            <div class="kpi-label">Dias com Workload &amp; Capacidade 8h</div>
            <div style="font-size:16px;font-weight:700;margin:4px 0;">{c['workload_days']} dias ativos &middot; {c.get('fte_days', 0.0):.2f} dias eq. (8h)</div>
            <div class="kpi-sub">Ritmo Real = Total &divide; dias ativos ({html.escape(wl_dates_preview)}) &middot; Capacidade = Total &divide; (Active Hours &divide; 8)</div>
          </div>
          <div class="formula-box">
            <div class="kpi-label">Modelo de Custo</div>
            <div style="font-size:14px;font-weight:600;margin:6px 0;">{plan_info}</div>
            <div class="kpi-sub">Custo rateado = Active Hours &times; taxa horária do plano mensal</div>
          </div>
          <div class="formula-box">
            <div class="kpi-label">Origem dos Entregáveis</div>
            <div style="font-size:14px;font-weight:600;margin:6px 0;">{c['confirmed_count']} confirmadas &middot; {c['estimated_count']} estimadas via Git</div>
            <div class="kpi-sub">Total bugs fechados: {c['metrics']['bugs_closed']['total']} &middot; Issues fechadas: {kpis.get('closed_issues', 0)}</div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="v3-chart-header" style="margin-bottom:14px;">
          <div>
            <h2 class="panel-title">Base de Dados por Issue</h2>
            <p class="panel-sub" style="margin-bottom:0;">Registros individuais que alimentam os totais, médias diárias e séries históricas</p>
          </div>
          <div class="v3-controls">
            <input id="v4-db-search" type="search" class="v3-select" placeholder="Filtrar issue ou título..." aria-label="Filtrar issues" />
            <button type="button" class="v3-pill-btn active" data-db-type="all">Todos</button>
            <button type="button" class="v3-pill-btn" data-db-type="feature">Feature</button>
            <button type="button" class="v3-pill-btn" data-db-type="bug">Bug</button>
            <button type="button" class="v3-pill-btn" data-db-type="chore">Chore</button>
            <button type="button" class="v3-pill-btn" id="v4-export-csv">Exportar CSV</button>
          </div>
        </div>
        <div style="overflow-x:auto;">
          <table id="v4-db-table">
            <thead>
              <tr>
                <th>Issue</th>
                <th>Tipo</th>
                <th>Done</th>
                <th class="num">LT Útil (min)</th>
                <th class="num">LT Corrido</th>
                <th class="num">SP</th>
                <th class="num">BR</th>
                <th class="num">Telas</th>
                <th class="num">Tabelas</th>
                <th class="num">Testes</th>
                <th class="num">Entreg.</th>
                <th class="num">Active (h)</th>
                <th class="num">Tokens</th>
                <th class="num">Custo</th>
                <th>Origem</th>
              </tr>
            </thead>
            <tbody>{tbody_html}</tbody>
          </table>
        </div>
      </div>
    </section>

    <script id="v4-db-json" type="application/json">{csv_rows_json}</script>
    <script>
      (function() {{
        let typeFilter = 'all';
        const searchEl = document.getElementById('v4-db-search');
        const rows = Array.from(document.querySelectorAll('#v4-db-table tbody tr[data-type]'));

        function applyFilter() {{
          const q = (searchEl ? searchEl.value : '').trim().toLowerCase();
          rows.forEach((tr) => {{
            const t = tr.getAttribute('data-type') || '';
            const s = tr.getAttribute('data-search') || '';
            const matchType = typeFilter === 'all' || t === typeFilter;
            const matchText = !q || s.includes(q);
            tr.style.display = (matchType && matchText) ? '' : 'none';
          }});
        }}

        document.querySelectorAll('[data-db-type]').forEach((btn) => {{
          btn.addEventListener('click', () => {{
            typeFilter = btn.getAttribute('data-db-type');
            document.querySelectorAll('[data-db-type]').forEach((b) => b.classList.toggle('active', b === btn));
            applyFilter();
          }});
        }});
        if (searchEl) searchEl.addEventListener('input', applyFilter);

        const exportBtn = document.getElementById('v4-export-csv');
        if (exportBtn) {{
          exportBtn.addEventListener('click', () => {{
            const rawEl = document.getElementById('v4-db-json');
            const items = JSON.parse((rawEl && rawEl.textContent) || '[]');
            if (!items.length) return;
            const cols = Object.keys(items[0]);
            const esc = (v) => '"' + String(v ?? '').replace(/"/g, '""') + '"';
            const lines = [cols.join(',')].concat(items.map((r) => cols.map((c) => esc(r[c])).join(',')));
            const blob = new Blob([lines.join('\\n')], {{ type: 'text/csv;charset=utf-8;' }});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'kpi-database.csv';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
          }});
        }}
      }})();
    </script>
    """


def render_readme_kpi_block(
    v3: dict[str, Any],
    kpis: dict[str, Any],
    worklog_summary: dict[str, Any],
    generated_at: datetime,
    title: str = "Kanban KPIs",
    pages_url: str | None = None,
) -> str:
    """Render a compact, marketing-ready Markdown KPI summary block for README.md."""
    c = v3["cumulative"]
    m = c["metrics"]
    wd = c["workload_days"]
    fte_days = c.get("fte_days", 0.0)
    sym = c["prorated_cost_symbol"]
    sub = c.get("subscription")

    if sub:
        cost_total = f"{sym} {sub['prorated_cost']:.2f}"
        cost_real = f"{sym} {sub['per_workload_day']:.2f} / dia" if sub["per_workload_day"] is not None else "—"
        cost_fte = f"{sym} {sub['per_fte_day']:.2f} / dia 8h" if sub.get("per_fte_day") is not None else "—"
    else:
        cost_total = f"${m['cost_usd']['total']:.2f}"
        cost_real = f"${m['cost_usd']['per_workload_day']:.2f} / dia" if m["cost_usd"]["per_workload_day"] is not None else "—"
        cost_fte = f"${m['cost_usd']['per_fte_day']:.2f} / dia 8h" if m["cost_usd"].get("per_fte_day") is not None else "—"

    lt_avg = _fmt_min(c["lt_minutes_avg"])
    lt_p50 = _fmt_min(c["lt_minutes_p50"])
    lt_p85 = _fmt_min(c["lt_minutes_p85"])

    def _f(val: float | None, suffix: str = "", digits: int = 1) -> str:
        if val is None:
            return "—"
        return f"{val:.{digits}f}{suffix}"

    lines = [
        f"## 📊 {title} — Capacidade de Entrega",
        "",
    ]
    if pages_url:
        lines.append(f"> **[📊 Abrir Dashboard Interativo Completo (KPIs · Roadmap · Base de Dados)]({pages_url})**")
        lines.append("")

    start_str = ""
    if c.get("project_start_date"):
        ps = c["project_start_date"]
        start_str = f" · Início: **{ps[8:10]}/{ps[5:7]}/{ps[0:4]}**"

    lines.extend(
        [
            f"Base: **{wd} dias com workload** ({fte_days:.2f} dias eq. 8h){start_str} · Atualizado em `{generated_at.strftime('%Y-%m-%d %H:%M UTC')}`",
            "",
            "| # | Indicador | Total / Destaque | Ritmo Real (`/ dia ativo`) | Capacidade 8h (`/ dia útil`) |",
            "| :-: | :--- | :---: | :---: | :---: |",
            f"| 1 | **Lead Time** *(Média / US)* | **{lt_avg}** | P50: {lt_p50} | P85: {lt_p85} |",
            f"| 2 | **US Entregues** | **{m['issues']['total']}** | {_f(m['issues']['per_workload_day'], ' / dia')} | {_f(m['issues'].get('per_fte_day'), ' / dia 8h')} |",
            f"| 3 | **Story Points (SP)** | **{m['sp']['total']} SP** | {_f(m['sp']['per_workload_day'], ' SP / dia')} | {_f(m['sp'].get('per_fte_day'), ' SP / dia 8h')} |",
            f"| 4 | **BR + Telas + Tabelas + Testes** | **{m['deliverables']['total']}** *({m['business_rules']['total']} BR · {m['screens']['total']} Telas · {m['tables']['total']} Tab · {m['tests']['total']} Testes)* | {_f(m['deliverables']['per_workload_day'], ' itens / dia')} | {_f(m['deliverables'].get('per_fte_day'), ' itens / dia 8h')} |",
            f"| 5 | **Tokens** | **{_fmt_compact(m['tokens']['total'], digits=1)}** | {_fmt_compact(m['tokens']['per_workload_day'], digits=1)} / dia | {_fmt_compact(m['tokens'].get('per_fte_day'), digits=1)} / dia 8h |",
            f"| 6 | **Custo Tokens** | **{cost_total}** | {cost_real} | {cost_fte} |",
            f"| 7 | **Total Hours (Esforço)** | **{m['active_hours']['total']:.2f}h** | {_f(m['active_hours']['per_workload_day'], 'h / dia', 2)} | 8.00h / dia |",
            f"| 8 | **Total Bugs (Fechados)** | **{m['bugs_closed']['total']}** | {_f(m['bugs_closed']['per_workload_day'], ' / dia', 2)} | {_f(m['bugs_closed'].get('per_fte_day'), ' / dia 8h', 2)} |",
        ]
    )
    return "\n".join(lines)


def render_v3_delivery_tab(v3: dict[str, Any]) -> str:
    """Backward-compatible wrapper returning Tab 1 HTML when invoked directly."""
    return render_v4_kpis_tab(v3, {"daily_throughput_30d": [], "bug_ratio_pct": 0.0}, {"by_role_hours": {}, "by_stage_hours": {}, "entries_count": 0})
