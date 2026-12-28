#!/usr/bin/env python3
"""ShuhariSpec Deterministic Story Point Estimation Engine (docs/metrics/estimates.jsonl).

Computes Fibonacci Story Points deterministically from 4 unbounded, artifact-proportional
scope dimensions (D1-D4 >= 0), mapping the linear sum to an infinite Fibonacci scale
(1, 2, 3, 5, 8, 13, 21, 34, 55, 89, ...), preserving sp_baseline at Refin and
tracking approved post-Prototype revisions (sp_revised).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


VALID_EVENTS: tuple[str, ...] = ("draft", "baseline", "revised")
DEFAULT_LEDGER = Path("docs/metrics/estimates.jsonl")

# Option A empirical refinement hours rubric (derived from reference 4-stage cohort: 3.35 min/SP solo)
REFIN_BASE_MIN_PER_SP: float = 3.35
REFIN_TIER_FACTORS: dict[str, float] = {
    "infra": 1.0,
    "business": 1.5,
    "regulatory": 2.0,
}


def estimate_refin_hours(
    sp: int,
    refin_tier: str = "business",
    *,
    base_min_per_sp: float = REFIN_BASE_MIN_PER_SP,
    factor_override: float | None = None,
) -> float:
    """Deterministically estimate refinement/consulting hours from Fibonacci SP and tier."""
    if sp < 0:
        raise ValueError(f"SP must be >= 0, got {sp}.")
    if refin_tier not in REFIN_TIER_FACTORS:
        raise ValueError(f"Invalid refin_tier {refin_tier!r}; expected one of {tuple(REFIN_TIER_FACTORS)}.")
    factor = float(factor_override) if factor_override is not None else REFIN_TIER_FACTORS[refin_tier]
    if factor < 0:
        raise ValueError(f"Refinement factor must be >= 0, got {factor}.")
    return round((sp * base_min_per_sp * factor) / 60.0, 2)


def _load_cost_config_safe(env_path: Path | None = None) -> dict[str, Any] | None:
    """Import gitlab_env.load_cost_config without hard coupling or persisting rates."""
    gitlab_scripts = Path(__file__).resolve().parents[2] / "gitlab-issues" / "scripts"
    if str(gitlab_scripts) not in sys.path:
        sys.path.insert(0, str(gitlab_scripts))
    try:
        import gitlab_env  # type: ignore[import-not-found]
        return gitlab_env.load_cost_config(env_path=env_path)
    except Exception:
        return None


def _fmt_num(val: float) -> str:
    """Format a numeric score cleanly (e.g., 2.0 -> '2', 2.5 -> '2.5')."""
    rounded = round(float(val), 2)
    return str(int(rounded)) if rounded.is_integer() else f"{rounded:g}"


def nearest_fibonacci(total: float) -> int:
    """Deterministically map any non-negative linear sum to the infinite Fibonacci scale.

    Midpoint ties round up to the higher Fibonacci tier for conservative budgeting.
    """
    if total < 0:
        raise ValueError(f"Score sum must be non-negative, got {total}.")
    if total < 1.5:
        return 1

    low, high = 1, 2
    while high < total:
        low, high = high, low + high

    dist_low = abs(total - low)
    dist_high = abs(high - total)
    return high if dist_high <= dist_low else low


def validate_scores(d1: float, d2: float, d3: float, d4: float) -> tuple[dict[str, float], float, int]:
    """Validate D1..D4 >= 0 and return (scores_dict, linear_sum, nearest_fibonacci_sp)."""
    dims = {"d1": float(d1), "d2": float(d2), "d3": float(d3), "d4": float(d4)}
    for name, val in dims.items():
        if val < 0:
            raise ValueError(f"{name.upper()} must be >= 0, got {val!r}.")
    total = round(d1 + d2 + d3 + d4, 4)
    return dims, total, nearest_fibonacci(total)


def load_estimates(path: Path) -> list[dict[str, Any]]:
    """Read all JSONL entries from estimates.jsonl."""
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                entries.append(obj)
        except json.JSONDecodeError:
            continue
    return entries


def find_baseline_sp(entries: list[dict[str, Any]], issue_iid: int) -> int | None:
    """Return the latest committed sp_baseline recorded for issue_iid (never falls back to draft)."""
    baseline: int | None = None
    for e in entries:
        if e.get("issue_iid") != issue_iid:
            continue
        if e.get("event") == "baseline" and isinstance(e.get("sp_baseline"), int):
            baseline = e["sp_baseline"]
        elif e.get("sp_baseline") is not None and isinstance(e.get("sp_baseline"), int):
            baseline = e["sp_baseline"]
    return baseline


def append_entry(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_entry(
    *,
    issue_iid: int,
    event: str,
    stage: str,
    profile: str,
    d1: float,
    d2: float,
    d3: float,
    d4: float,
    anchor_ref: str = "",
    reason: str = "",
    sp_baseline_override: int | None = None,
    refin_tier: str = "business",
    refin_factor: float | None = None,
) -> dict[str, Any]:
    if event not in VALID_EVENTS:
        raise ValueError(f"Invalid event {event!r}; expected one of {VALID_EVENTS}.")
    scores, total, sp = validate_scores(d1, d2, d3, d4)
    if event == "revised" and not reason.strip():
        raise ValueError("A non-empty --reason is required when revising an estimate.")

    sp_draft: int | None = None
    sp_baseline: int | None = None
    sp_revised: int | None = None
    if event == "draft":
        sp_draft = sp
    elif event == "baseline":
        sp_baseline = sp
    elif event == "revised":
        sp_baseline = sp_baseline_override if sp_baseline_override is not None else sp
        sp_revised = sp

    refin_hours = estimate_refin_hours(sp, refin_tier=refin_tier, factor_override=refin_factor)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "issue_iid": issue_iid,
        "event": event,
        "stage": stage,
        "profile": profile,
        "scores": scores,
        "sum": total,
        "sp": sp,
        "sp_draft": sp_draft,
        "sp_baseline": sp_baseline,
        "sp_revised": sp_revised,
        "refin_tier": refin_tier,
        "refin_hours": refin_hours,
        "anchor_ref": anchor_ref,
        "reason": reason.strip(),
    }


def format_note(entry: dict[str, Any]) -> str:
    s = entry["scores"]
    anchor = f" | Anchor: {entry['anchor_ref']}" if entry.get("anchor_ref") else ""
    refin_part = ""
    if entry.get("refin_hours") is not None:
        tier = entry.get("refin_tier") or "business"
        refin_part = f" | Refin: {_fmt_num(entry['refin_hours'])}h ({tier})"
    base = (
        f"D1={_fmt_num(s['d1'])}, D2={_fmt_num(s['d2'])}, D3={_fmt_num(s['d3'])}, D4={_fmt_num(s['d4'])} "
        f"-> Sum {_fmt_num(entry['sum'])} -> `sp:{entry['sp']}`{refin_part}{anchor}"
    )
    if entry["event"] == "revised":
        return f"{base} (`sp_baseline:{entry['sp_baseline']}` -> `sp_revised:{entry['sp_revised']}`; {entry['reason']})"
    if entry["event"] == "baseline":
        return f"{base} (`sp_baseline:{entry['sp_baseline']}` locked)"
    return f"{base} (draft)"


def summarize_audit(entries: list[dict[str, Any]], issue_iid: int | None = None) -> list[dict[str, Any]]:
    by_issue: dict[int, dict[str, Any]] = {}
    for e in entries:
        iid = e.get("issue_iid")
        if not isinstance(iid, int):
            continue
        if issue_iid is not None and iid != issue_iid:
            continue
        rec = by_issue.setdefault(
            iid,
            {
                "issue_iid": iid,
                "events": 0,
                "sp_draft": None,
                "sp_baseline": None,
                "sp_revised": None,
                "effective_sp": None,
                "is_committed": False,
                "draft_to_baseline_delta": None,
                "scope_drift": 0,
                "refin_tier": "business",
                "refin_hours": 0.0,
                "latest_event": None,
                "latest_reason": "",
            },
        )
        rec["events"] += 1
        rec["latest_event"] = e.get("event")
        rec["latest_reason"] = e.get("reason", "")
        if e.get("event") == "draft":
            draft_val = e.get("sp_draft") if isinstance(e.get("sp_draft"), int) else e.get("sp")
            if isinstance(draft_val, int):
                rec["sp_draft"] = draft_val
        elif isinstance(e.get("sp_draft"), int):
            rec["sp_draft"] = e["sp_draft"]
        if isinstance(e.get("sp_baseline"), int):
            rec["sp_baseline"] = e["sp_baseline"]
        if isinstance(e.get("sp_revised"), int):
            rec["sp_revised"] = e["sp_revised"]

        committed_sp = rec["sp_revised"] if rec["sp_revised"] is not None else rec["sp_baseline"]
        rec["is_committed"] = committed_sp is not None
        rec["effective_sp"] = committed_sp
        if rec["sp_draft"] is not None and rec["sp_baseline"] is not None:
            rec["draft_to_baseline_delta"] = rec["sp_baseline"] - rec["sp_draft"]
        if isinstance(e.get("refin_tier"), str) and e["refin_tier"] in REFIN_TIER_FACTORS:
            rec["refin_tier"] = e["refin_tier"]
        if committed_sp is not None:
            if isinstance(e.get("refin_hours"), (int, float)) and e.get("event") != "draft":
                rec["refin_hours"] = round(float(e["refin_hours"]), 2)
            else:
                rec["refin_hours"] = estimate_refin_hours(committed_sp, refin_tier=rec["refin_tier"])
        elif isinstance(rec["sp_draft"], int):
            rec["refin_hours"] = estimate_refin_hours(rec["sp_draft"], refin_tier=rec["refin_tier"])
        if rec["sp_baseline"] is not None and rec["sp_revised"] is not None:
            rec["scope_drift"] = rec["sp_revised"] - rec["sp_baseline"]
    return [by_issue[k] for k in sorted(by_issue)]


def compute_budget(
    rows: list[dict[str, Any]],
    *,
    cost_per_sp: float = 0.0,
    hourly_consulting: float = 0.0,
    meetings_hours: float = 0.0,
    currency: str = "BRL",
    currency_symbol: str = "R$",
    include_drafts: bool = False,
) -> dict[str, Any]:
    """Compute Dev (SP) + Refinement/Consulting (hours) + Project Meetings budget in memory.

    Draft-only entries are excluded by default so preliminary sizing never inflates committed budgets.
    """
    if cost_per_sp < 0 or hourly_consulting < 0 or meetings_hours < 0:
        raise ValueError("Rates and meetings_hours must be >= 0.")
    items: list[dict[str, Any]] = []
    total_sp = 0
    total_refin_h = 0.0
    total_dev_cost = 0.0
    total_refin_cost = 0.0
    excluded_drafts = 0
    for r in rows:
        committed = r.get("effective_sp")
        is_draft_only = committed is None
        if is_draft_only and not include_drafts:
            if r.get("sp_draft") is not None:
                excluded_drafts += 1
            continue
        sp = int(committed if committed is not None else (r.get("sp_draft") or 0))
        refin_h = round(float(r.get("refin_hours") or 0.0), 2)
        dev_cost = round(sp * cost_per_sp, 2)
        refin_cost = round(refin_h * hourly_consulting, 2)
        total_sp += sp
        total_refin_h = round(total_refin_h + refin_h, 2)
        total_dev_cost = round(total_dev_cost + dev_cost, 2)
        total_refin_cost = round(total_refin_cost + refin_cost, 2)
        items.append({
            "issue_iid": r["issue_iid"],
            "effective_sp": sp,
            "is_draft": is_draft_only,
            "refin_tier": r.get("refin_tier", "business"),
            "refin_hours": refin_h,
            "dev_cost": dev_cost,
            "refin_cost": refin_cost,
            "total_cost": round(dev_cost + refin_cost, 2),
        })
    meetings_cost = round(meetings_hours * hourly_consulting, 2)
    grand_total = round(total_dev_cost + total_refin_cost + meetings_cost, 2)
    return {
        "currency": currency,
        "currency_symbol": currency_symbol,
        "includes_drafts": bool(include_drafts),
        "excluded_drafts": excluded_drafts,
        "rates": {"cost_per_sp": cost_per_sp, "hourly_consulting": hourly_consulting},
        "total_sp": total_sp,
        "total_refin_hours": total_refin_h,
        "meetings_hours": round(meetings_hours, 2),
        "dev_cost": total_dev_cost,
        "refin_cost": total_refin_cost,
        "meetings_cost": meetings_cost,
        "grand_total": grand_total,
        "items": items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec Deterministic SP Estimation CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_score_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--issue", type=int, required=True, help="Kanban issue IID")
        p.add_argument("--d1", type=float, required=True, help="D1 Artifacts Manipulated (>= 0)")
        p.add_argument("--d2", type=float, required=True, help="D2 Rules & Logic (>= 0)")
        p.add_argument("--d3", type=float, required=True, help="D3 Integrations & Risk (>= 0)")
        p.add_argument("--d4", type=float, required=True, help="D4 Validation & Tests (>= 0)")
        p.add_argument("--profile", default="toolkit", choices=["toolkit", "app"])
        p.add_argument("--refin-tier", default="business", choices=list(REFIN_TIER_FACTORS), help="Refinement complexity tier (infra=1.0x, business=1.5x, regulatory=2.0x)")
        p.add_argument("--refin-factor", type=float, default=None, help="Optional custom refinement multiplier override")
        p.add_argument("--anchor", default="", help="Canonical anchor issue ref (e.g. #14)")
        p.add_argument("--file", type=Path, default=DEFAULT_LEDGER)
        p.add_argument("--dry-run", action="store_true")

    p_score = sub.add_parser("score", help="Score a story (draft or baseline)")
    add_score_args(p_score)
    p_score.add_argument("--event", default="baseline", choices=["draft", "baseline"])
    p_score.add_argument("--stage", default="Refin")
    p_score.add_argument("--reason", default="Initial Refin baseline lock")

    p_rev = sub.add_parser("revise", help="Revise SP post-Prototype preserving sp_baseline")
    add_score_args(p_rev)
    p_rev.add_argument("--stage", default="Prototype")
    p_rev.add_argument("--reason", required=True, help="Approved scope-change reason")

    p_audit = sub.add_parser("audit", help="Audit estimates ledger and scope drift")
    p_audit.add_argument("--issue", type=int, default=None)
    p_audit.add_argument("--file", type=Path, default=DEFAULT_LEDGER)
    p_audit.add_argument("--json", action="store_true")

    p_budget = sub.add_parser("budget", help="Compute Dev (SP) + Consulting/Refinement (hours) budget using .env rates")
    p_budget.add_argument("--issue", type=int, default=None)
    p_budget.add_argument("--file", type=Path, default=DEFAULT_LEDGER)
    p_budget.add_argument("--env", type=Path, default=None, help="Optional .env path for COST_PER_SP & COST_HOURLY_CONSULTING")
    p_budget.add_argument("--cost-per-sp", type=float, default=None, help="Override COST_PER_SP")
    p_budget.add_argument("--hourly-consulting", type=float, default=None, help="Override COST_HOURLY_CONSULTING")
    p_budget.add_argument("--meetings-hours", type=float, default=0.0, help="Additional project meeting/consulting hours")
    p_budget.add_argument("--include-drafts", action="store_true", help="Include uncommitted draft-only issues in ROM budget")
    p_budget.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    try:
        if args.cmd == "score":
            entry = build_entry(
                issue_iid=args.issue,
                event=args.event,
                stage=args.stage,
                profile=args.profile,
                d1=args.d1,
                d2=args.d2,
                d3=args.d3,
                d4=args.d4,
                anchor_ref=args.anchor,
                reason=args.reason,
                refin_tier=args.refin_tier,
                refin_factor=args.refin_factor,
            )
            if not args.dry_run:
                append_entry(args.file, entry)
            print(format_note(entry))
            return 0

        if args.cmd == "revise":
            existing = load_estimates(args.file)
            baseline = find_baseline_sp(existing, args.issue)
            entry = build_entry(
                issue_iid=args.issue,
                event="revised",
                stage=args.stage,
                profile=args.profile,
                d1=args.d1,
                d2=args.d2,
                d3=args.d3,
                d4=args.d4,
                anchor_ref=args.anchor,
                reason=args.reason,
                sp_baseline_override=baseline,
                refin_tier=args.refin_tier,
                refin_factor=args.refin_factor,
            )
            if not args.dry_run:
                append_entry(args.file, entry)
            print(format_note(entry))
            return 0

        if args.cmd == "audit":
            rows = summarize_audit(load_estimates(args.file), issue_iid=args.issue)
            if args.json:
                print(json.dumps(rows, indent=2, ensure_ascii=False))
            elif not rows:
                print("No estimates recorded yet.")
            else:
                for r in rows:
                    eff_label = f"sp:{r['effective_sp']}" if r["effective_sp"] is not None else f"draft-only(sp:{r['sp_draft']})"
                    draft_delta = f", draft->base={r['draft_to_baseline_delta']:+d}" if r["draft_to_baseline_delta"] is not None else ""
                    print(
                        f"#{r['issue_iid']}: effective={eff_label} "
                        f"(draft={r['sp_draft']}, baseline={r['sp_baseline']}, revised={r['sp_revised']}, "
                        f"drift={r['scope_drift']:+d}{draft_delta}, refin={_fmt_num(r['refin_hours'])}h [{r['refin_tier']}], events={r['events']})"
                    )
            return 0

        if args.cmd == "budget":
            rows = summarize_audit(load_estimates(args.file), issue_iid=args.issue)
            cfg = _load_cost_config_safe(env_path=args.env) or {}
            cost_per_sp = args.cost_per_sp if args.cost_per_sp is not None else float(cfg.get("cost_per_sp") or 0.0)
            hourly_consulting = (
                args.hourly_consulting
                if args.hourly_consulting is not None
                else float(cfg.get("hourly_consulting") or 0.0)
            )
            currency = str(cfg.get("currency") or "BRL")
            symbol = str(cfg.get("currency_symbol") or "R$")
            summary = compute_budget(
                rows,
                cost_per_sp=cost_per_sp,
                hourly_consulting=hourly_consulting,
                meetings_hours=args.meetings_hours,
                currency=currency,
                currency_symbol=symbol,
                include_drafts=args.include_drafts,
            )
            if args.json:
                print(json.dumps(summary, indent=2, ensure_ascii=False))
            else:
                for it in summary["items"]:
                    draft_tag = " [draft]" if it.get("is_draft") else ""
                    print(
                        f"#{it['issue_iid']}: sp:{it['effective_sp']}{draft_tag} ({symbol} {it['dev_cost']:.2f}) "
                        f"+ refin:{_fmt_num(it['refin_hours'])}h [{it['refin_tier']}] ({symbol} {it['refin_cost']:.2f}) "
                        f"= {symbol} {it['total_cost']:.2f}"
                    )
                if summary["meetings_hours"] > 0:
                    print(
                        f"Meetings: {_fmt_num(summary['meetings_hours'])}h "
                        f"({symbol} {summary['meetings_cost']:.2f})"
                    )
                print(
                    f"TOTAL: {summary['total_sp']} SP ({symbol} {summary['dev_cost']:.2f}) "
                    f"+ {_fmt_num(summary['total_refin_hours'] + summary['meetings_hours'])}h "
                    f"({symbol} {summary['refin_cost'] + summary['meetings_cost']:.2f}) "
                    f"= {symbol} {summary['grand_total']:.2f}"
                )
            return 0
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
