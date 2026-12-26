#!/usr/bin/env python3
"""Minimal stdlib .env loader & Git-remote project detector for GitLab CLI (`glab`).

Reads GITLAB_HOST and GITLAB_TOKEN from the workspace `.env` without requiring
python-dotenv and without ever printing secret values. Auto-detects the target
GitLab project from the current repository's `origin` remote URL.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any


_GIT_HTTPS_RE = re.compile(r"^https?://[^/]+/(?P<path>.+?)(?:\.git)?/?$")
_GIT_SSH_RE = re.compile(r"^(?:ssh://)?git@[^:/]+[:/](?P<path>.+?)(?:\.git)?/?$")


def find_dotenv(start: Path | None = None) -> Path | None:
    """Locate `.env` by walking upward from `start` (defaults to cwd)."""
    candidates = [start or Path.cwd(), Path(__file__).resolve().parents[4]]
    seen: set[Path] = set()
    for base in candidates:
        cur = base.resolve()
        for parent in (cur, *cur.parents):
            if parent in seen:
                continue
            seen.add(parent)
            env_file = parent / ".env"
            if env_file.is_file():
                return env_file
    return None


def parse_dotenv(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE pairs from a .env file."""
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def parse_gitlab_remote_url(remote_url: str) -> str | None:
    """Extract `group/project` path from an HTTPS or SSH GitLab remote URL."""
    url = (remote_url or "").strip()
    if not url:
        return None
    for pattern in (_GIT_HTTPS_RE, _GIT_SSH_RE):
        match = pattern.match(url)
        if match:
            return match.group("path").strip("/")
    return None


def detect_project_from_git(cwd: Path | None = None) -> str | None:
    """Detect `group/project` from `git remote get-url origin` in `cwd`."""
    try:
        proc = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=str(cwd or Path.cwd()),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=5,
        )
        if proc.returncode != 0:
            return None
        return parse_gitlab_remote_url(proc.stdout.strip())
    except Exception:
        return None


def load_gitlab_env(env_path: Path | None = None) -> tuple[dict[str, str], dict[str, str]]:
    """Return (dotenv_values, subprocess_env) configured for `glab`.

    Existing OS environment variables take precedence over `.env`.
    Normalizes `GITLAB_HOST` by stripping `https://` or `http://` for `glab`.
    """
    target = env_path or find_dotenv()
    dotenv_vals = parse_dotenv(target) if target and target.is_file() else {}

    proc_env = os.environ.copy()
    for key, val in dotenv_vals.items():
        if key not in proc_env or not proc_env[key]:
            proc_env[key] = val

    host = proc_env.get("GITLAB_HOST", "").strip()
    if host.startswith("https://"):
        proc_env["GITLAB_HOST"] = host[len("https://") :].rstrip("/")
    elif host.startswith("http://"):
        proc_env["GITLAB_HOST"] = host[len("http://") :].rstrip("/")

    return dotenv_vals, proc_env


def default_project_id(dotenv_vals: dict[str, str], proc_env: dict[str, str]) -> str | None:
    """Return GITLAB_PROJECT_ID from environment or .env if set."""
    return (proc_env.get("GITLAB_PROJECT_ID") or dotenv_vals.get("GITLAB_PROJECT_ID") or "").strip() or None


def resolve_default_project(
    explicit_project: str | None,
    dotenv_vals: dict[str, str],
    proc_env: dict[str, str],
    cwd: Path | None = None,
) -> str | None:
    """Resolve target GitLab project: CLI flag > git origin remote > .env fallback."""
    if explicit_project:
        return explicit_project
    detected = detect_project_from_git(cwd=cwd)
    if detected:
        return detected
    return default_project_id(dotenv_vals, proc_env)


_COST_ROLE_ENV_MAP: tuple[tuple[str, str], ...] = (
    ("COST_HOURLY_PO_REFIN", "PO/Refin"),
    ("COST_HOURLY_UX_PROTO", "UX/Proto"),
    ("COST_HOURLY_DEV", "Dev"),
    ("COST_HOURLY_QA", "QA"),
    ("COST_HOURLY_RELEASE", "Release/DevOps"),
)

_CURRENCY_SYMBOLS: dict[str, str] = {
    "BRL": "R$",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}


def _parse_optional_float(raw: str | None) -> float | None:
    if raw is None or not str(raw).strip():
        return None
    try:
        return float(str(raw).strip().replace(",", "."))
    except ValueError:
        return None


def _merged_env(
    env_path: Path | None = None,
    environ: dict[str, str] | None = None,
) -> dict[str, str]:
    target = env_path if env_path is not None else find_dotenv()
    dotenv_vals = parse_dotenv(target) if target and target.is_file() else {}
    source_env = environ if environ is not None else os.environ
    merged = dict(dotenv_vals)
    for k, v in source_env.items():
        if v is not None and str(v).strip() != "":
            merged[k] = str(v)
    return merged


def load_cost_config(
    env_path: Path | None = None,
    environ: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Load protected commercial cost/pricing configuration from `.env` or environment.

    Returns `None` when neither a positive `COST_HOURLY_*` rate nor `COST_PER_SP` is
    configured so `/kpi` gracefully falls back to operational USD token cost and active hours only.
    Commercial rates loaded here MUST NEVER be persisted to Git or JSONL ledgers.
    """
    merged = _merged_env(env_path=env_path, environ=environ)

    default_rate = _parse_optional_float(merged.get("COST_HOURLY_DEFAULT"))
    if default_rate is not None and default_rate <= 0:
        default_rate = None

    role_overrides: dict[str, float] = {}
    for env_key, role_name in _COST_ROLE_ENV_MAP:
        val = _parse_optional_float(merged.get(env_key))
        if val is not None and val > 0:
            role_overrides[role_name] = round(val, 4)

    cost_per_sp_raw = _parse_optional_float(merged.get("COST_PER_SP"))
    cost_per_sp = round(cost_per_sp_raw, 4) if (cost_per_sp_raw is not None and cost_per_sp_raw > 0) else None

    consulting_raw = _parse_optional_float(merged.get("COST_HOURLY_CONSULTING"))
    if consulting_raw is not None and consulting_raw > 0:
        hourly_consulting: float | None = round(consulting_raw, 4)
    elif "PO/Refin" in role_overrides:
        hourly_consulting = role_overrides["PO/Refin"]
    else:
        hourly_consulting = None

    if default_rate is None and not role_overrides and cost_per_sp is None and hourly_consulting is None:
        return None

    if default_rate is not None:
        fallback_rate = round(default_rate, 4)
    elif role_overrides:
        fallback_rate = round(sum(role_overrides.values()) / len(role_overrides), 4)
    else:
        fallback_rate = 0.0
    role_rates: dict[str, float] = {
        role_name: role_overrides.get(role_name, fallback_rate)
        for _, role_name in _COST_ROLE_ENV_MAP
    }

    currency = (merged.get("COST_CURRENCY") or "BRL").strip().upper() or "BRL"
    currency_symbol = _CURRENCY_SYMBOLS.get(currency, f"{currency} ")

    fx_raw = _parse_optional_float(merged.get("COST_USD_TO_BRL"))
    if fx_raw is not None and fx_raw > 0:
        usd_to_local = round(fx_raw, 4)
    else:
        usd_to_local = 1.0 if currency == "USD" else 5.80

    ai_mode_raw = (merged.get("COST_AI_MODE") or "api").strip().lower()
    ai_mode = ai_mode_raw if ai_mode_raw in ("api", "subscription") else "api"

    overhead_raw = _parse_optional_float(merged.get("COST_OVERHEAD_PCT"))
    overhead_pct = round(max(0.0, overhead_raw), 4) if overhead_raw is not None else 0.0

    target_raw = _parse_optional_float(merged.get("COST_TARGET_PER_SP"))
    target_per_sp = round(target_raw, 4) if (target_raw is not None and target_raw > 0) else None

    return {
        "currency": currency,
        "currency_symbol": currency_symbol,
        "usd_to_local": usd_to_local,
        "hourly_default": fallback_rate,
        "role_rates": role_rates,
        "ai_mode": ai_mode,
        "overhead_pct": overhead_pct,
        "cost_per_sp": cost_per_sp,
        "hourly_consulting": hourly_consulting,
        "target_per_sp": target_per_sp,
    }


def resolve_worklog_path(
    explicit_path: Path | None = None,
    repo_path: Path | None = None,
) -> Path | None:
    """Resolve worklog.jsonl preferring private gitignored storage.

    Order: explicit `--worklog` > `<base>/.private/metrics/worklog.jsonl` > `<base>/docs/metrics/worklog.jsonl`.
    """
    if explicit_path is not None:
        return explicit_path
    base = (repo_path or Path.cwd()).resolve()
    private_candidate = base / ".private" / "metrics" / "worklog.jsonl"
    if private_candidate.is_file():
        return private_candidate
    legacy_candidate = base / "docs" / "metrics" / "worklog.jsonl"
    if legacy_candidate.is_file():
        return legacy_candidate
    return None


def resolve_kanban_profile(
    explicit_profile: str | None = None,
    project_name: str | None = None,
    env_path: Path | None = None,
    environ: dict[str, str] | None = None,
) -> str:
    """Resolve `app` vs. `toolkit` profile: CLI flag > KANBAN_PROFILE env/.env > project heuristic."""
    if explicit_profile and explicit_profile.strip().lower() in ("app", "toolkit"):
        return explicit_profile.strip().lower()
    merged = _merged_env(env_path=env_path, environ=environ)
    env_prof = (merged.get("KANBAN_PROFILE") or "").strip().lower()
    if env_prof in ("app", "toolkit"):
        return env_prof
    if project_name and "shuharispec" in project_name.lower():
        return "toolkit"
    return "app"
