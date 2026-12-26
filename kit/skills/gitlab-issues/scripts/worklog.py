#!/usr/bin/env python3
"""ShuhariSpec Active Effort & AI Token/Cost Worklog Engine (docs/metrics/worklog.jsonl).

Records active team-member hours, token usage (input, output, cache_read), and
estimated USD cost per canonical role, Kanban stage, and issue from:
  - ShuhariSpec workflow commands (`log`)
  - Google Antigravity local transcripts (`import-transcript`)
  - Gemini CLI local chat/telemetry logs (`import-gemini-cli`)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


CANONICAL_ROLES: tuple[str, ...] = (
    "PO/Refin",
    "UX/Proto",
    "Dev",
    "QA",
    "Release/DevOps",
)

STAGE_TO_ROLE: dict[str, str] = {
    "Open": "PO/Refin",
    "RefinBacklog": "PO/Refin",
    "Refin": "PO/Refin",
    "ProtBacklog": "UX/Proto",
    "Prototype": "UX/Proto",
    "DevBacklog": "Dev",
    "Development": "Dev",
    "QABacklog": "QA",
    "QA": "QA",
    "Done": "QA",
    "StagingBacklog": "Release/DevOps",
    "StagingValidation": "Release/DevOps",
    "StagingValidated": "Release/DevOps",
    "PreProdBacklog": "Release/DevOps",
    "PreProdValidation": "Release/DevOps",
    "PreProdValidated": "Release/DevOps",
    "Closed": "Release/DevOps",
}

COMMAND_STAGE_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"/lean-inception\b", re.IGNORECASE), "PO/Refin", "Inception"),
    (re.compile(r"/refin\b", re.IGNORECASE), "PO/Refin", "Refin"),
    (re.compile(r"/proto\b|/pro\b", re.IGNORECASE), "UX/Proto", "Prototype"),
    (re.compile(r"/dev\b", re.IGNORECASE), "Dev", "Development"),
    (re.compile(r"/qa\b", re.IGNORECASE), "QA", "QA"),
    (re.compile(r"/release\b|/deploy\b", re.IGNORECASE), "Release/DevOps", "StagingValidation"),
]


def resolve_phase(stage: str, explicit_phase: str | None = None) -> str:
    """Resolve worklog phase ('inception' or 'delivery') from explicit flag or stage."""
    if explicit_phase in ("inception", "delivery"):
        return explicit_phase
    return "inception" if stage.strip().lower() == "inception" else "delivery"

DEFAULT_PRICING_PATH: Path = Path(__file__).resolve().parent.parent / "resources" / "model_pricing.json"


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _normalize_model_key(model: str) -> str:
    return re.sub(r"[\s_]+", "-", model.strip().lower())


def load_model_pricing(pricing_path: Path | None = None) -> dict[str, dict[str, float]]:
    """Load per-1M-token USD pricing table from JSON."""
    path = pricing_path or DEFAULT_PRICING_PATH
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        models = raw.get("models") if isinstance(raw, dict) else {}
        if not isinstance(models, dict):
            return {}
        normalized: dict[str, dict[str, float]] = {}
        for name, rates in models.items():
            if not isinstance(rates, dict):
                continue
            normalized[_normalize_model_key(str(name))] = {
                "input": float(rates.get("input", 0.0)),
                "output": float(rates.get("output", 0.0)),
                "cache_read": float(rates.get("cache_read", rates.get("input", 0.0))),
            }
        return normalized
    except (OSError, ValueError, TypeError):
        return {}


def load_subscription_config(pricing_path: Path | None = None) -> dict[str, Any] | None:
    """Load optional flat-rate monthly subscription config from model_pricing.json."""
    path = pricing_path or DEFAULT_PRICING_PATH
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        sub = raw.get("subscription") if isinstance(raw, dict) else None
        if not isinstance(sub, dict):
            return None
        monthly_cost = float(sub.get("monthly_cost", 0.0))
        monthly_hours = float(sub.get("monthly_work_hours", 160.0))
        if monthly_cost <= 0 or monthly_hours <= 0:
            return None
        return {
            "monthly_cost": monthly_cost,
            "currency": str(sub.get("currency") or "USD").upper(),
            "currency_symbol": str(sub.get("currency_symbol") or "$"),
            "usd_to_local_rate": float(sub.get("usd_to_local_rate", 1.0)),
            "monthly_work_hours": monthly_hours,
            "hourly_rate": round(monthly_cost / monthly_hours, 4),
        }
    except (OSError, ValueError, TypeError):
        return None


def compute_token_cost(
    model: str | None,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    pricing: dict[str, dict[str, float]] | None = None,
) -> tuple[float, bool]:
    """Compute USD cost using exact or longest-prefix model match.

    Returns `(cost_usd, is_priced)`. Unknown models return `(0.0, False)`.
    """
    table = pricing if pricing is not None else load_model_pricing()
    if not model or not table:
        return (0.0, False)

    norm = _normalize_model_key(model)
    rates = table.get(norm)
    if rates is None:
        # Longest prefix match (e.g. 'gemini-4-neon-medium' -> 'gemini-4')
        candidates = [k for k in table if norm.startswith(k)]
        if candidates:
            best = max(candidates, key=len)
            rates = table[best]
    if rates is None:
        return (0.0, False)

    cost = (
        max(0, int(input_tokens)) * rates["input"]
        + max(0, int(output_tokens)) * rates["output"]
        + max(0, int(cache_read_tokens)) * rates["cache_read"]
    ) / 1_000_000.0
    return (round(cost, 6), True)


def compute_active_minutes(
    timestamps: list[datetime],
    idle_cutoff_minutes: float = 15.0,
    min_turn_minutes: float = 1.0,
) -> float:
    """Sum active minutes across ordered timestamps, excluding idle gaps > cutoff."""
    if not timestamps:
        return 0.0
    ordered = sorted(timestamps)
    if len(ordered) == 1:
        return round(min_turn_minutes, 2)

    total_seconds = 0.0
    cutoff_seconds = idle_cutoff_minutes * 60.0
    for prev, curr in zip(ordered, ordered[1:]):
        delta = (curr - prev).total_seconds()
        if 0 < delta <= cutoff_seconds:
            total_seconds += delta
        elif delta > cutoff_seconds:
            total_seconds += min_turn_minutes * 60.0

    return round(max(total_seconds / 60.0, min_turn_minutes), 2)


def load_worklog(path: Path) -> list[dict[str, Any]]:
    """Read all valid JSONL worklog entries from disk."""
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                entries.append(obj)
        except json.JSONDecodeError:
            continue
    return entries


def append_worklog_entries(
    path: Path,
    new_entries: list[dict[str, Any]],
    dedupe_by_session: bool = True,
) -> int:
    """Append entries to worklog.jsonl, optionally skipping existing session+role+stage+issue keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = load_worklog(path)
    seen_keys: set[tuple[Any, ...]] = set()
    if dedupe_by_session:
        for e in existing:
            if e.get("session_id"):
                seen_keys.add((e.get("session_id"), e.get("issue_iid"), e.get("role"), e.get("stage")))

    written = 0
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        for entry in new_entries:
            key = (entry.get("session_id"), entry.get("issue_iid"), entry.get("role"), entry.get("stage"))
            if dedupe_by_session and entry.get("session_id") and key in seen_keys:
                continue
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            if entry.get("session_id"):
                seen_keys.add(key)
            written += 1
    return written


def _safe_int(val: Any) -> int:
    try:
        return max(0, int(val or 0))
    except (TypeError, ValueError):
        return 0


def _build_bucket_entry(
    *,
    role: str,
    stage: str,
    timestamps: list[datetime],
    token_stats: dict[str, int],
    model_counts: dict[str, int],
    cost_usd: float,
    unpriced_models: set[str],
    issue_iid: int,
    member: str,
    idle_cutoff_minutes: float,
    source: str,
    session_id: str,
    label: str,
) -> dict[str, Any]:
    ordered = sorted(timestamps)
    active_min = compute_active_minutes(ordered, idle_cutoff_minutes=idle_cutoff_minutes)
    primary_model = max(model_counts.items(), key=lambda kv: kv[1])[0] if model_counts else None
    in_tok = token_stats["input"]
    out_tok = token_stats["output"]
    cache_tok = token_stats["cache_read"]
    total_tok = in_tok + out_tok + cache_tok
    entry: dict[str, Any] = {
        "timestamp": ordered[-1].isoformat().replace("+00:00", "Z"),
        "started_at": ordered[0].isoformat().replace("+00:00", "Z"),
        "ended_at": ordered[-1].isoformat().replace("+00:00", "Z"),
        "issue_iid": issue_iid,
        "role": role,
        "stage": stage,
        "phase": resolve_phase(stage),
        "member": member,
        "active_minutes": active_min,
        "idle_cutoff_minutes": idle_cutoff_minutes,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cache_read_tokens": cache_tok,
        "total_tokens": total_tok,
        "model": primary_model,
        "cost_usd": round(cost_usd, 6),
        "source": source,
        "session_id": session_id,
        "notes": f"Imported from {label} ({len(ordered)} events)",
    }
    if unpriced_models:
        entry["unpriced_models"] = sorted(unpriced_models)
    return entry


def extract_sessions_from_transcript(
    transcript_path: Path,
    issue_iid: int,
    member: str = "team",
    idle_cutoff_minutes: float = 15.0,
    pricing_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Parse an Antigravity transcript.jsonl into role/stage active effort, token & cost entries."""
    if not transcript_path.is_file():
        raise FileNotFoundError(f"Transcript not found: {transcript_path}")

    pricing = load_model_pricing(pricing_path)
    session_id = transcript_path.parent.parent.parent.name
    current_role = "PO/Refin"
    current_stage = "Refin"

    timestamps_by_bucket: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    tokens_by_bucket: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"input": 0, "output": 0, "cache_read": 0}
    )
    models_by_bucket: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    cost_by_bucket: dict[tuple[str, str], float] = defaultdict(float)
    unpriced_by_bucket: dict[tuple[str, str], set[str]] = defaultdict(set)

    for raw_line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue

        ts = (
            parse_iso(event.get("timestamp"))
            or parse_iso(event.get("created_at"))
            or parse_iso(event.get("time"))
        )
        text_blob = json.dumps(event, ensure_ascii=False)
        for pattern, role, stage in COMMAND_STAGE_PATTERNS:
            if pattern.search(text_blob):
                role_field = str(event.get("role") or event.get("type") or "").lower()
                if "user" in role_field or "USER_REQUEST" in text_blob:
                    current_role = role
                    current_stage = stage
                    break

        bucket = (current_role, current_stage)
        if ts is not None:
            timestamps_by_bucket[bucket].append(ts)

        in_tok = _safe_int(event.get("input_tokens"))
        out_tok = _safe_int(event.get("output_tokens"))
        cache_tok = _safe_int(event.get("cache_read_tokens"))
        if in_tok or out_tok or cache_tok:
            tokens_by_bucket[bucket]["input"] += in_tok
            tokens_by_bucket[bucket]["output"] += out_tok
            tokens_by_bucket[bucket]["cache_read"] += cache_tok
            model_name = str(event.get("model") or "").strip() or None
            if model_name:
                models_by_bucket[bucket][model_name] += in_tok + out_tok + cache_tok
            turn_cost, priced = compute_token_cost(model_name, in_tok, out_tok, cache_tok, pricing=pricing)
            cost_by_bucket[bucket] += turn_cost
            if model_name and not priced:
                unpriced_by_bucket[bucket].add(model_name)

    entries: list[dict[str, Any]] = []
    for bucket, timestamps in timestamps_by_bucket.items():
        if not timestamps:
            continue
        role, stage = bucket
        entries.append(
            _build_bucket_entry(
                role=role,
                stage=stage,
                timestamps=timestamps,
                token_stats=tokens_by_bucket[bucket],
                model_counts=models_by_bucket[bucket],
                cost_usd=cost_by_bucket[bucket],
                unpriced_models=unpriced_by_bucket[bucket],
                issue_iid=issue_iid,
                member=member,
                idle_cutoff_minutes=idle_cutoff_minutes,
                source="antigravity_transcript",
                session_id=session_id,
                label="Antigravity transcript",
            )
        )
    return entries


def extract_sessions_from_gemini_cli(
    log_path: Path,
    issue_iid: int,
    member: str = "team",
    idle_cutoff_minutes: float = 15.0,
    pricing_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Parse a Gemini CLI chat JSON or telemetry JSONL file into worklog entries."""
    if not log_path.is_file():
        raise FileNotFoundError(f"Gemini CLI log not found: {log_path}")

    pricing = load_model_pricing(pricing_path)
    raw_text = log_path.read_text(encoding="utf-8", errors="replace").strip()
    if not raw_text:
        return []

    records: list[dict[str, Any]] = []
    session_id = log_path.stem
    try:
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict):
            session_id = str(parsed.get("sessionId") or parsed.get("session_id") or session_id)
            if isinstance(parsed.get("messages"), list):
                records = [m for m in parsed["messages"] if isinstance(m, dict)]
            else:
                records = [parsed]
        elif isinstance(parsed, list):
            records = [r for r in parsed if isinstance(r, dict)]
    except json.JSONDecodeError:
        for line in raw_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    records.append(obj)
            except json.JSONDecodeError:
                continue

    current_role = "Dev"
    current_stage = "Development"
    timestamps_by_bucket: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    tokens_by_bucket: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"input": 0, "output": 0, "cache_read": 0}
    )
    models_by_bucket: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    cost_by_bucket: dict[tuple[str, str], float] = defaultdict(float)
    unpriced_by_bucket: dict[tuple[str, str], set[str]] = defaultdict(set)

    for rec in records:
        ts = (
            parse_iso(rec.get("timestamp"))
            or parse_iso(rec.get("created_at"))
            or parse_iso(rec.get("time"))
            or parse_iso((rec.get("attributes") or {}).get("event.timestamp"))
        )
        content_str = json.dumps(rec.get("content") or rec.get("prompt") or "", ensure_ascii=False)
        rec_type = str(rec.get("type") or rec.get("role") or "").lower()
        if "user" in rec_type:
            for pattern, role, stage in COMMAND_STAGE_PATTERNS:
                if pattern.search(content_str):
                    current_role = role
                    current_stage = stage
                    break

        bucket = (current_role, current_stage)
        if ts is not None:
            timestamps_by_bucket[bucket].append(ts)

        # Support Gemini CLI chat JSON (`tokens: {input, output, cached, thoughts}`)
        # and telemetry JSONL (`attributes` / `usageMetadata` / flat keys)
        tok_obj = rec.get("tokens") or rec.get("usageMetadata") or rec.get("attributes") or rec
        if not isinstance(tok_obj, dict):
            tok_obj = {}

        in_tok = _safe_int(
            tok_obj.get("input")
            or tok_obj.get("input_tokens")
            or tok_obj.get("input_token_count")
            or tok_obj.get("promptTokenCount")
        )
        out_tok = _safe_int(
            tok_obj.get("output")
            or tok_obj.get("output_tokens")
            or tok_obj.get("output_token_count")
            or tok_obj.get("candidatesTokenCount")
        ) + _safe_int(tok_obj.get("thoughts") or tok_obj.get("thoughtsTokenCount"))
        cache_tok = _safe_int(
            tok_obj.get("cached")
            or tok_obj.get("cache_read_tokens")
            or tok_obj.get("cached_content_token_count")
            or tok_obj.get("cachedContentTokenCount")
        )

        if in_tok or out_tok or cache_tok:
            tokens_by_bucket[bucket]["input"] += in_tok
            tokens_by_bucket[bucket]["output"] += out_tok
            tokens_by_bucket[bucket]["cache_read"] += cache_tok
            model_name = str(
                rec.get("model")
                or (rec.get("attributes") or {}).get("model")
                or ""
            ).strip() or None
            if model_name:
                models_by_bucket[bucket][model_name] += in_tok + out_tok + cache_tok
            turn_cost, priced = compute_token_cost(model_name, in_tok, out_tok, cache_tok, pricing=pricing)
            cost_by_bucket[bucket] += turn_cost
            if model_name and not priced:
                unpriced_by_bucket[bucket].add(model_name)

    entries: list[dict[str, Any]] = []
    for bucket, timestamps in timestamps_by_bucket.items():
        if not timestamps:
            continue
        role, stage = bucket
        entries.append(
            _build_bucket_entry(
                role=role,
                stage=stage,
                timestamps=timestamps,
                token_stats=tokens_by_bucket[bucket],
                model_counts=models_by_bucket[bucket],
                cost_usd=cost_by_bucket[bucket],
                unpriced_models=unpriced_by_bucket[bucket],
                issue_iid=issue_iid,
                member=member,
                idle_cutoff_minutes=idle_cutoff_minutes,
                source="gemini_cli",
                session_id=session_id,
                label="Gemini CLI log",
            )
        )
    return entries


def build_active_windows(
    entries: list[dict[str, Any]],
    gap_minutes: float = 15.0,
) -> list[tuple[datetime, datetime]]:
    """Build merged active project time windows from worklog entries.

    If a session's outer span `(ended_at - started_at)` exceeds `active_minutes + gap_minutes`
    (e.g., an overnight/paused session), splits the active duration cleanly across the start
    and end bursts so overnight idle holes are never counted as active pipeline time.
    """
    raw_intervals: list[tuple[datetime, datetime]] = []
    for entry in entries:
        mins = float(entry.get("active_minutes") or 0.0)
        if mins <= 0:
            continue
        start_dt = parse_iso(entry.get("started_at"))
        end_dt = parse_iso(entry.get("ended_at") or entry.get("timestamp"))
        if start_dt and end_dt and end_dt > start_dt:
            span_min = (end_dt - start_dt).total_seconds() / 60.0
            if span_min <= mins + gap_minutes:
                raw_intervals.append((start_dt, end_dt))
            else:
                half = timedelta(minutes=mins / 2.0)
                raw_intervals.append((start_dt, start_dt + half))
                raw_intervals.append((end_dt - half, end_dt))
        elif end_dt:
            raw_intervals.append((end_dt - timedelta(minutes=mins), end_dt))
        elif start_dt:
            raw_intervals.append((start_dt, start_dt + timedelta(minutes=mins)))

    if not raw_intervals:
        return []

    raw_intervals.sort(key=lambda iv: iv[0])
    merged: list[tuple[datetime, datetime]] = [raw_intervals[0]]
    gap_delta = timedelta(minutes=gap_minutes)
    for s, e in raw_intervals[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e + gap_delta:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))
    return merged


def compute_overlap_minutes(
    window_start: datetime,
    window_end: datetime,
    active_windows: list[tuple[datetime, datetime]],
) -> float:
    """Compute total overlapping minutes between [window_start, window_end] and merged active windows."""
    if window_end <= window_start or not active_windows:
        return 0.0
    total_sec = 0.0
    for s, e in active_windows:
        if e <= window_start:
            continue
        if s >= window_end:
            break
        ov_s = max(window_start, s)
        ov_e = min(window_end, e)
        if ov_e > ov_s:
            total_sec += (ov_e - ov_s).total_seconds()
    return round(total_sec / 60.0, 2)


def summarize_worklog(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate active hours, tokens, and USD cost by role, stage, issue, member, and model."""
    by_role: dict[str, float] = {r: 0.0 for r in CANONICAL_ROLES}
    by_stage: dict[str, float] = defaultdict(float)
    by_issue: dict[int, float] = defaultdict(float)
    by_member: dict[str, float] = defaultdict(float)
    total_minutes = 0.0

    total_input_tokens = 0
    total_output_tokens = 0
    total_cache_read_tokens = 0
    total_tokens = 0
    total_cost_usd = 0.0

    by_issue_tokens: dict[int, int] = defaultdict(int)
    by_issue_cost_usd: dict[int, float] = defaultdict(float)
    by_issue_role_minutes: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_issue_delivery_minutes: dict[int, float] = defaultdict(float)
    by_issue_delivery_cost_usd: dict[int, float] = defaultdict(float)
    by_role_tokens: dict[str, int] = {r: 0 for r in CANONICAL_ROLES}
    by_role_cost_usd: dict[str, float] = {r: 0.0 for r in CANONICAL_ROLES}
    by_model_tokens: dict[str, int] = defaultdict(int)
    by_model_cost_usd: dict[str, float] = defaultdict(float)
    unpriced_models: set[str] = set()
    workload_dates: set[str] = set()
    by_date_minutes: dict[str, float] = defaultdict(float)
    by_date_tokens: dict[str, int] = defaultdict(int)
    by_date_cost_usd: dict[str, float] = defaultdict(float)

    inception_entries_count = 0
    inception_minutes = 0.0
    inception_by_role: dict[str, float] = {r: 0.0 for r in CANONICAL_ROLES}
    inception_tokens = 0
    inception_cost_usd = 0.0

    for entry in entries:
        mins = float(entry.get("active_minutes") or 0.0)
        role = str(entry.get("role") or STAGE_TO_ROLE.get(str(entry.get("stage") or ""), "Dev"))
        stage = str(entry.get("stage") or "Development")
        phase = resolve_phase(stage, entry.get("phase"))
        member = str(entry.get("member") or "team")

        if mins > 0:
            total_minutes += mins
            by_role[role] = round(by_role.get(role, 0.0) + mins, 2)
            by_stage[stage] = round(by_stage[stage] + mins, 2)
            by_member[member] = round(by_member[member] + mins, 2)

        in_tok = _safe_int(entry.get("input_tokens"))
        out_tok = _safe_int(entry.get("output_tokens"))
        cache_tok = _safe_int(entry.get("cache_read_tokens"))
        ent_total_tok = _safe_int(entry.get("total_tokens")) or (in_tok + out_tok + cache_tok)
        ent_cost = float(entry.get("cost_usd") or 0.0)

        if phase == "inception":
            inception_entries_count += 1
            if mins > 0:
                inception_minutes += mins
                inception_by_role[role] = round(inception_by_role.get(role, 0.0) + mins, 2)
            inception_tokens += ent_total_tok
            inception_cost_usd += ent_cost

        total_input_tokens += in_tok
        total_output_tokens += out_tok
        total_cache_read_tokens += cache_tok
        total_tokens += ent_total_tok
        total_cost_usd += ent_cost

        by_role_tokens[role] = by_role_tokens.get(role, 0) + ent_total_tok
        by_role_cost_usd[role] = round(by_role_cost_usd.get(role, 0.0) + ent_cost, 6)

        model = str(entry.get("model") or "").strip()
        if model and ent_total_tok > 0:
            by_model_tokens[model] += ent_total_tok
            by_model_cost_usd[model] = round(by_model_cost_usd[model] + ent_cost, 6)

        for um in entry.get("unpriced_models") or []:
            if um:
                unpriced_models.add(str(um))

        ts_dt = parse_iso(entry.get("timestamp") or entry.get("ended_at") or entry.get("started_at"))
        if ts_dt and (mins > 0 or ent_total_tok > 0):
            d_key = ts_dt.strftime("%Y-%m-%d")
            workload_dates.add(d_key)
            if mins > 0:
                by_date_minutes[d_key] = round(by_date_minutes[d_key] + mins, 2)
            if ent_total_tok > 0:
                by_date_tokens[d_key] += ent_total_tok
            if ent_cost > 0:
                by_date_cost_usd[d_key] = round(by_date_cost_usd[d_key] + ent_cost, 6)

        issue_iid = entry.get("issue_iid")
        if issue_iid is not None:
            try:
                iid = int(issue_iid)
                if mins > 0:
                    by_issue[iid] = round(by_issue[iid] + mins, 2)
                if ent_total_tok > 0:
                    by_issue_tokens[iid] += ent_total_tok
                if ent_cost > 0:
                    by_issue_cost_usd[iid] = round(by_issue_cost_usd[iid] + ent_cost, 6)
                if phase == "delivery":
                    if mins > 0:
                        by_issue_delivery_minutes[iid] = round(by_issue_delivery_minutes[iid] + mins, 2)
                        by_issue_role_minutes[iid][role] = round(by_issue_role_minutes[iid][role] + mins, 2)
                    if ent_cost > 0:
                        by_issue_delivery_cost_usd[iid] = round(by_issue_delivery_cost_usd[iid] + ent_cost, 6)
            except (TypeError, ValueError):
                pass

    return {
        "entries_count": len(entries),
        "total_minutes": round(total_minutes, 2),
        "total_hours": round(total_minutes / 60.0, 2),
        "by_role_hours": {k: round(v / 60.0, 2) for k, v in by_role.items()},
        "by_stage_hours": {k: round(v / 60.0, 2) for k, v in sorted(by_stage.items())},
        "by_issue_hours": {str(k): round(v / 60.0, 2) for k, v in sorted(by_issue.items())},
        "by_issue_minutes": {str(k): round(v, 2) for k, v in sorted(by_issue.items())},
        "by_issue_delivery_minutes": {str(k): round(v, 2) for k, v in sorted(by_issue_delivery_minutes.items())},
        "by_issue_delivery_cost_usd": {str(k): round(v, 6) for k, v in sorted(by_issue_delivery_cost_usd.items())},
        "by_issue_role_minutes": {
            str(k): {r: round(m, 2) for r, m in sorted(roles.items())}
            for k, roles in sorted(by_issue_role_minutes.items())
        },
        "by_member_hours": {k: round(v / 60.0, 2) for k, v in sorted(by_member.items())},
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_cache_read_tokens": total_cache_read_tokens,
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost_usd, 4),
        "by_issue_tokens": {str(k): v for k, v in sorted(by_issue_tokens.items())},
        "by_issue_cost_usd": {str(k): round(v, 4) for k, v in sorted(by_issue_cost_usd.items())},
        "by_role_tokens": by_role_tokens,
        "by_role_cost_usd": {k: round(v, 4) for k, v in by_role_cost_usd.items()},
        "by_model_tokens": dict(sorted(by_model_tokens.items())),
        "by_model_cost_usd": {k: round(v, 4) for k, v in sorted(by_model_cost_usd.items())},
        "unpriced_models": sorted(unpriced_models),
        "workload_dates": sorted(workload_dates),
        "workload_days_count": len(workload_dates),
        "by_date_minutes": {k: round(v, 2) for k, v in sorted(by_date_minutes.items())},
        "by_date_hours": {k: round(v / 60.0, 2) for k, v in sorted(by_date_minutes.items())},
        "by_date_tokens": dict(sorted(by_date_tokens.items())),
        "by_date_cost_usd": {k: round(v, 4) for k, v in sorted(by_date_cost_usd.items())},
        "inception": {
            "entries_count": inception_entries_count,
            "total_minutes": round(inception_minutes, 2),
            "total_hours": round(inception_minutes / 60.0, 2),
            "by_role_minutes": {k: round(v, 2) for k, v in inception_by_role.items()},
            "by_role_hours": {k: round(v / 60.0, 2) for k, v in inception_by_role.items()},
            "total_tokens": inception_tokens,
            "total_cost_usd": round(inception_cost_usd, 4),
        },
        "active_windows": [
            (s.isoformat(), e.isoformat())
            for s, e in build_active_windows(entries, gap_minutes=15.0)
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec Active Effort & Token/Cost Worklog CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_log = sub.add_parser("log", help="Append an active effort & token entry to worklog.jsonl")
    p_log.add_argument("--file", required=True, help="Path to worklog.jsonl")
    p_log.add_argument("--issue", type=int, required=True, help="GitLab issue IID")
    p_log.add_argument("--role", choices=CANONICAL_ROLES, required=True, help="Canonical role")
    p_log.add_argument("--stage", required=True, help="Kanban stage (e.g. Inception, Refin, Prototype, Development, QA)")
    p_log.add_argument("--phase", choices=["delivery", "inception"], default=None, help="Worklog phase (auto-detects inception when stage=Inception)")
    p_log.add_argument("--minutes", type=float, required=True, help="Active effort minutes")
    p_log.add_argument("--member", default="wladimir_l_com", help="Team member handle/name")
    p_log.add_argument("--source", default="workflow", help="Entry source (workflow|manual|antigravity_transcript|gemini_cli)")
    p_log.add_argument("--session-id", default=None, help="Optional session ID for deduplication")
    p_log.add_argument("--input-tokens", type=int, default=0, help="Uncached input tokens")
    p_log.add_argument("--output-tokens", type=int, default=0, help="Output tokens")
    p_log.add_argument("--cache-tokens", type=int, default=0, help="Cache read tokens")
    p_log.add_argument("--model", default=None, help="Model ID for automatic cost estimation")
    p_log.add_argument("--cost-usd", type=float, default=None, help="Explicit USD cost override")
    p_log.add_argument("--pricing", default=None, help="Optional path to model_pricing.json")
    p_log.add_argument("--notes", default="", help="Optional short note")

    p_imp = sub.add_parser("import-transcript", help="Import active hours, tokens & cost from Antigravity transcript.jsonl")
    p_imp.add_argument("--transcript", required=True, help="Path to transcript.jsonl")
    p_imp.add_argument("--file", required=True, help="Target worklog.jsonl")
    p_imp.add_argument("--issue", type=int, required=True, help="GitLab issue IID")
    p_imp.add_argument("--member", default="wladimir_l_com", help="Team member handle/name")
    p_imp.add_argument("--idle-minutes", type=float, default=15.0, help="Idle-gap cutoff in minutes (default: 15)")
    p_imp.add_argument("--pricing", default=None, help="Optional path to model_pricing.json")

    p_gem = sub.add_parser("import-gemini-cli", help="Import active hours, tokens & cost from Gemini CLI chat/telemetry log")
    p_gem.add_argument("--path", required=True, help="Path to Gemini CLI chat JSON or telemetry JSONL")
    p_gem.add_argument("--file", required=True, help="Target worklog.jsonl")
    p_gem.add_argument("--issue", type=int, required=True, help="GitLab issue IID")
    p_gem.add_argument("--member", default="wladimir_l_com", help="Team member handle/name")
    p_gem.add_argument("--idle-minutes", type=float, default=15.0, help="Idle-gap cutoff in minutes (default: 15)")
    p_gem.add_argument("--pricing", default=None, help="Optional path to model_pricing.json")

    p_sum = sub.add_parser("summary", help="Print JSON summary of a worklog.jsonl file")
    p_sum.add_argument("--file", required=True, help="Path to worklog.jsonl")

    args = parser.parse_args(argv)

    if args.command == "log":
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        in_tok = _safe_int(args.input_tokens)
        out_tok = _safe_int(args.output_tokens)
        cache_tok = _safe_int(args.cache_tokens)
        total_tok = in_tok + out_tok + cache_tok
        unpriced: list[str] = []
        if args.cost_usd is not None:
            cost_usd = round(float(args.cost_usd), 6)
        elif total_tok > 0 and args.model:
            pricing = load_model_pricing(Path(args.pricing) if args.pricing else None)
            cost_usd, priced = compute_token_cost(args.model, in_tok, out_tok, cache_tok, pricing=pricing)
            if not priced:
                unpriced.append(args.model)
        else:
            cost_usd = 0.0

        entry: dict[str, Any] = {
            "timestamp": now_iso,
            "issue_iid": args.issue,
            "role": args.role,
            "stage": args.stage,
            "phase": resolve_phase(args.stage, args.phase),
            "member": args.member,
            "active_minutes": round(args.minutes, 2),
            "idle_cutoff_minutes": 15.0,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "cache_read_tokens": cache_tok,
            "total_tokens": total_tok,
            "model": args.model,
            "cost_usd": cost_usd,
            "source": args.source,
            "session_id": args.session_id,
            "notes": args.notes,
        }
        if unpriced:
            entry["unpriced_models"] = unpriced
        written = append_worklog_entries(Path(args.file), [entry], dedupe_by_session=bool(args.session_id))
        print(json.dumps({"written": written, "entry": entry}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "import-transcript":
        entries = extract_sessions_from_transcript(
            Path(args.transcript),
            issue_iid=args.issue,
            member=args.member,
            idle_cutoff_minutes=args.idle_minutes,
            pricing_path=Path(args.pricing) if args.pricing else None,
        )
        written = append_worklog_entries(Path(args.file), entries, dedupe_by_session=True)
        print(json.dumps({"written": written, "entries": entries}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "import-gemini-cli":
        entries = extract_sessions_from_gemini_cli(
            Path(args.path),
            issue_iid=args.issue,
            member=args.member,
            idle_cutoff_minutes=args.idle_minutes,
            pricing_path=Path(args.pricing) if args.pricing else None,
        )
        written = append_worklog_entries(Path(args.file), entries, dedupe_by_session=True)
        print(json.dumps({"written": written, "entries": entries}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "summary":
        entries = load_worklog(Path(args.file))
        print(json.dumps(summarize_worklog(entries), indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
