#!/usr/bin/env python3
"""ShuhariSpec Continuous Improvement Queue & Helpdesk Engine (docs/metrics/kaizen-queue.jsonl).

Python 3 stdlib only. Supports:
  - `scan`: Post-session transcript mining for Google Antigravity (`transcript.jsonl`)
    and Gemini CLI chat/telemetry logs to capture non-trivial AI self-corrections.
  - `report`: Structured user bug/improvement/friction intake ("Sistema de Chamados").
  - `triage`: Groups pending/deferred occurrences by shared solution / root cause,
    ranks clusters by resolution priority, and partitions by target project.
  - `resolve`: Marks entries as promoted, deferred, or dismissed; optionally creates
    a GitLab issue in `RefinBacklog` on the target project board (`--create-issue`).
  - `list`: Filtered inspection of queue entries.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Reuse gitlab_env.py from gitlab-issues skill when available
_GITLAB_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "gitlab-issues" / "scripts"
if _GITLAB_SCRIPTS_DIR.is_dir() and str(_GITLAB_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_GITLAB_SCRIPTS_DIR))

try:
    from gitlab_env import detect_project_from_git, load_gitlab_env
except ImportError:  # pragma: no cover - fallback for standalone copies
    def detect_project_from_git(cwd: Path | None = None) -> str | None:
        return None

    def load_gitlab_env(env_path: Path | None = None) -> tuple[dict[str, str], dict[str, str]]:
        return {}, os.environ.copy()


DEFAULT_QUEUE_PATH = Path("docs/metrics/kaizen-queue.jsonl")
LEGACY_QUEUE_PATHS = (
    Path("docs/metrics/retro-queue.jsonl"),
    Path("docs/metrics/learn-queue.jsonl"),
)
LEGACY_QUEUE_PATH = LEGACY_QUEUE_PATHS[0]
DEFAULT_SHUHARISPEC_PROJECT = "shuharispec/shuharispec"

VALID_SOURCES = ("antigravity_transcript", "gemini_cli", "user_ticket")
VALID_KINDS = ("self_correction", "bug", "improvement", "friction")
VALID_CATEGORIES = ("cli", "test", "build", "skill", "rule", "workflow", "domain", "other")
VALID_SEVERITIES = ("high", "medium", "low")
VALID_RESOLUTIONS = ("promoted", "deferred", "dismissed")

SEVERITY_WEIGHTS: dict[str, int] = {"high": 30, "medium": 15, "low": 5}

# Signals indicating a ShuhariSpec-level artifact, rule, skill, or toolkit script
_SHUHARISPEC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:^|[/\\])\.agents[/\\]", re.IGNORECASE),
    re.compile(r"(?:^|[/\\])\.githooks[/\\]", re.IGNORECASE),
    re.compile(r"scripts[/\\]ci[/\\]sync_kanban\.py", re.IGNORECASE),
    re.compile(r"\.gitlab[/\\]kanban-sync\.yml", re.IGNORECASE),
    re.compile(r"\b(?:bootstrap_repo|worklog|kanban_kpi|delivery_metrics|kaizen_queue|retro_queue|learn_queue|sync_kanban)\.py\b", re.IGNORECASE),
    re.compile(r"\bshuharispec\b", re.IGNORECASE),
    re.compile(r"(?:^|\s)/(?:refin|proto|pro|dev|qa|release|kpi|kaizen|retro|suggest|ticket|photo|idea|flow)\b", re.IGNORECASE),
    re.compile(r"\bglab\b.*(?:tls|certificate|sandbox|unlabel|label|issue)", re.IGNORECASE),
)

# Error patterns detected in post-session transcripts (most specific first)
_ERROR_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("cli", re.compile(r"tls:\s*failed to verify certificate|x509:", re.IGNORECASE), "medium"),
    ("cli", re.compile(r"Permission denied|EPERM:\s*operation not permitted|unable to create .*index\.lock|cannot open '\.git/", re.IGNORECASE), "medium"),
    ("cli", re.compile(r"permission denied while trying to connect to the docker|docker_engine", re.IGNORECASE), "medium"),
    ("test", re.compile(r"\b(?:FAILED|AssertionError|FAIL:|Test Run Failed|Playwright.*failed|chromium.*not installed)\b"), "high"),
    ("build", re.compile(r"\b(?:SyntaxError:|TypeError:|ImportError:|ModuleNotFoundError:|Compilation failed|error CS\d+|error TS\d+|Build FAILED|ConvertFrom-Json\s*:|Inlining of fonts failed)\b"), "high"),
    ("workflow", re.compile(r"\b(?:Traceback \(most recent call last\)|FATAL:|ERROR:|fatal:|unknown flag:|accepts \d+ arg|não é reconhecido|is not recognized|is not a git command)", re.IGNORECASE), "medium"),
    ("cli", re.compile(r"Command exited with code [1-9]\d*", re.IGNORECASE), "medium"),
)

_METADATA_SKIP_PREFIXES: tuple[str, ...] = (
    "created at:",
    "updated at:",
    "completed at:",
    "command output:",
    "command exited with code",
    "the tool's output",
    "the following is a <system_message>",
    "<system_message>",
    "<user_request>",
    "[message]",
    "tool is running as a background task",
    '{"step_index":',
    "showing lines ",
    "partial read (lines ",
    "duration:",
)

_BENIGN_OUTPUT_LINE_RE = re.compile(
    r"^(?:"
    r"switched to (?:a new )?branch\b|"
    r"on branch\b|"
    r"saved working directory\b|"
    r"[✔✓]\s|"
    r"\[ok\]|"
    r"showing \d+ |"
    r"wrote |"
    r"warning:\s+in the working copy of .*lf will be replaced by crlf|"
    r"error\s*$|"
    r"fullname\s*$|name\s*$|true\s*$|false\s*$|"
    r"-{3,}\s*$|"
    r"[\{\}\[\]]\s*$|"
    r"team findings:\s*0\b"
    r")",
    re.IGNORECASE,
)

_SELF_SCAN_NOISE_RE = re.compile(
    r"(?:\[DRY-RUN\]\s*)?Scanned \d+/\d+ transcript\(s\)|"
    r"Continuous Improvement Triage Report|"
    r"## Project:\s+`[^`]+`\s*\(\d+ cluster",
    re.IGNORECASE,
)

_PLUGIN_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/\\]{1,2}|[/\\])[^\s'\"`]*?\.gemini[/\\]{1,2}config[/\\]{1,2}plugins[/\\]{1,2}[^\s'\"`]+",
    re.IGNORECASE,
)

_WORKSPACE_REPO_RE = re.compile(
    r"(?:[A-Za-z]:[/\\]{1,2}|[/\\])(?:repos|workspace|projects)[/\\]{1,2}([A-Za-z0-9._-]+)",
    re.IGNORECASE,
)

_READ_FILE_LINE_RE = re.compile(r"^\d+:\s")

# Recovery/success signals in subsequent transcript events
_SUCCESS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"Command exited with code 0\b", re.IGNORECASE),
    re.compile(r"\bOK\b(?:\s*\(|$)", re.MULTILINE),
    re.compile(r"\b(?:passed|succeeded|Build succeeded|All tests passed|✓)\b", re.IGNORECASE),
    re.compile(r"Updated file|Created file|Switched to", re.IGNORECASE),
)

_VOLATILE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE), "<uuid>"),
    (re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"), "<ts>"),
    (re.compile(r"\bno linha:\d+\s+caractere:\d+\b", re.IGNORECASE), "at line:<n> char:<n>"),
    (re.compile(r"\bat line:\d+\s+char:\d+\b", re.IGNORECASE), "at line:<n> char:<n>"),
    (re.compile(r"\.git/refs/heads/[^\s'\"]+"), ".git/refs/heads/<branch>"),
    (re.compile(r"refs/heads/[^\s'\"]+"), "refs/heads/<branch>"),
    (re.compile(r"(o arquivo|the file)\s+[^\s'\"]+", re.IGNORECASE), r"\1 <path>"),
    (re.compile(r"[A-Za-z]:\\[^\s'\"]+"), "<path>"),
    (re.compile(r"/(?:Users|home|tmp|var)/[^\s'\"]+"), "<path>"),
    (re.compile(r"(?:[\w.-]+[/\\])+[\w.-]+\.(?:py|md|ts|tsx|js|jsx|cs|json|yml|yaml|ps1|sh|jsonl|txt)\b"), "<file>"),
    (re.compile(r":\d+:\d+\b"), ":<n>:<n>"),
    (re.compile(r"\bline \d+\b", re.IGNORECASE), "line <n>"),
    (re.compile(r"#\d+\b"), "#<id>"),
    (re.compile(r"\b[0-9a-f]{7,40}\b"), "<hex>"),
    (re.compile(r"\s+"), " "),
)

_FILE_PATH_RE = re.compile(
    r"(?:[\w.-]+[/\\])+[\w.-]+\.(?:py|md|ts|tsx|js|jsx|cs|json|yml|yaml|ps1|sh)\b"
)
_ISSUE_REF_RE = re.compile(r"(?:#|issue[-_/])(\d+)\b", re.IGNORECASE)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_kaizen_config(repo_root: Path | None = None) -> dict[str, Any]:
    """Load optional `.agents/kaizen-config.json` (or legacy `retro-config.json` / `learn-config.json`) from repo root."""
    root = repo_root or Path.cwd()
    for name in ("kaizen-config.json", "retro-config.json", "learn-config.json"):
        cfg_path = root / ".agents" / name
        if cfg_path.is_file():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                return {}
    return {}


load_learn_config = load_kaizen_config


def resolve_shuharispec_project(config: dict[str, Any] | None = None) -> str:
    cfg = config or {}
    return (
        os.environ.get("SHUHARISPEC_PROJECT")
        or str(cfg.get("shuharispec_project") or "").strip()
        or DEFAULT_SHUHARISPEC_PROJECT
    )


def resolve_current_project(repo_root: Path | None = None, config: dict[str, Any] | None = None) -> str:
    cfg = config or {}
    explicit = str(cfg.get("project") or "").strip()
    if explicit:
        return explicit
    detected = detect_project_from_git(repo_root)
    if detected:
        return detected
    return (repo_root or Path.cwd()).resolve().name.lower()


def normalize_for_fingerprint(text: str) -> str:
    """Normalize volatile values so identical root causes hash identically."""
    cleaned = (text or "").strip().lower()
    for pattern, replacement in _VOLATILE_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned[:240].strip()


def compute_fingerprint(category: str, error_signal: str, title: str = "") -> str:
    basis = f"{category.lower()}|{normalize_for_fingerprint(error_signal or title)}"
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]


def make_entry_id(timestamp: str, fingerprint: str, salt: str = "") -> str:
    day = timestamp[:10].replace("-", "")
    suffix = hashlib.sha1(f"{timestamp}|{fingerprint}|{salt}".encode("utf-8")).hexdigest()[:6]
    return f"lrn-{day}-{suffix}"


def infer_target_project(
    text: str,
    files: list[str] | None = None,
    command: str = "",
    current_project: str = "",
    shuharispec_project: str = DEFAULT_SHUHARISPEC_PROJECT,
) -> str:
    """Route kit/rule/skill/script issues to ShuhariSpec; app issues to current project."""
    combined = "\n".join([text or "", command or "", *(files or [])])
    for pattern in _SHUHARISPEC_PATTERNS:
        if pattern.search(combined):
            return shuharispec_project
    return current_project or shuharispec_project


def infer_category(text: str, default: str = "other") -> str:
    low = (text or "").lower()
    if any(tok in low for tok in (".agents/skills", "skill.md", "skill")):
        return "skill"
    if any(tok in low for tok in (".agents/rules", "kanban-workflow", "gitlab-kanban", "rule")):
        return "rule"
    if any(tok in low for tok in (".agents/workflows", "/dev", "/refin", "/qa", "/proto", "/retro", "/suggest", "/ticket")):
        return "workflow"
    if any(tok in low for tok in ("unittest", "pytest", "playwright", "assertionerror", "test")):
        return "test"
    if any(tok in low for tok in ("syntaxerror", "build failed", "error cs", "error ts", "compile", "tsc", "dotnet build")):
        return "build"
    if any(tok in low for tok in ("glab", "git ", "powershell", "sandbox", "exit", "command", "tls")):
        return "cli"
    return default


def infer_proposed_solution(category: str, error_signal: str, resolution_applied: str = "") -> str:
    low = f"{error_signal} {resolution_applied}".lower()
    if "tls:" in low or "certificate" in low or "x509" in low or "bypasssandbox" in low:
        return "Standardize network/sandbox fallback handling for CLI commands (glab / HTTPS)"
    if "docker_engine" in low or "docker api" in low:
        return "Run Docker CLI commands outside sandbox (BypassSandbox) on Windows"
    if (
        "cannot lock ref" in low
        or "index.lock" in low
        or "fetch_head" in low
        or "permission denied" in low
        or "eperm" in low
    ):
        return "Document and guard Windows sandbox git-lock / ref creation / EPERM retry behavior"
    if "select-string" in low and (
        "não pode ser lido" in low or "cannot be read" in low or "recurse" in low
    ):
        return "Use Get-ChildItem -Recurse | Select-String instead of invalid Select-String -Recurse or directory targets"
    if (
        "no linha:" in low
        or "at line:" in low
        or "caractere:" in low
        or "parsererror" in low
        or "unexpected token" in low
        or "token inesperado" in low
        or "de fechamento ausente" in low
        or "scriptblock só deve ser especificado" in low
    ):
        return "Avoid brittle PowerShell inline quoting/parsing; use Python or PowerShell-safe syntax"
    if "syntaxerror" in low or "convertfrom-json" in low or 'file "<string>"' in low:
        return "Prefer Python scripts over complex inline PowerShell quoting/parsing"
    if "chromium" in low or "playwright" in low:
        return "Ensure Playwright browser binaries and dev server readiness before E2E runs"
    if "error cs" in low or "dotnet" in low:
        return "Fix .NET build/compilation errors before running tests"
    if "error ts" in low or "inlining of fonts" in low:
        return "Fix frontend TypeScript/build issues and offline font inlining"
    if "no module named" in low or "modulenotfounderror" in low:
        return "Document/verify Python dependency or stdlib-only requirement"
    if "powershell" in low:
        return "Avoid brittle PowerShell inline parsing; use Python or PowerShell-safe quoting"
    # Group by normalized category + normalized error signature so volatile tokens collapse
    clean_err = _extract_meaningful_error_line(error_signal)
    if clean_err and clean_err != "Command execution failed":
        norm_err = normalize_for_fingerprint(clean_err)
        if norm_err:
            return f"Resolve recurring {category} failure: {norm_err[:95]}"
    return f"Investigate and eliminate recurring {category} command failure"


def read_queue_records(queue_path: Path) -> list[dict[str, Any]]:
    """Read all valid JSONL records from the queue file (with legacy retro/learn-queue.jsonl fallback)."""
    target = queue_path
    if not target.is_file() and target == DEFAULT_QUEUE_PATH:
        for legacy_path in LEGACY_QUEUE_PATHS:
            legacy = target.parent / legacy_path.name
            if legacy.is_file():
                target = legacy
                break
    if not target.is_file():
        return []
    records: list[dict[str, Any]] = []
    for raw_line in target.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                records.append(obj)
        except json.JSONDecodeError:
            continue
    return records


def append_queue_records(queue_path: Path, records: list[dict[str, Any]]) -> None:
    """Append records atomically to the NDJSON queue file."""
    if not records:
        return
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("a", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def replay_queue_state(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replay entry + resolution lines to compute current status for every entry."""
    entries_by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for rec in records:
        rtype = rec.get("record_type", "entry")
        if rtype == "entry" and rec.get("id"):
            eid = str(rec["id"])
            item = dict(rec)
            item["status"] = "pending"
            item["issue_ref"] = None
            item["resolution_note"] = None
            item["solution_group"] = item.get("proposed_solution") or ""
            entries_by_id[eid] = item
            order.append(eid)
        elif rtype == "resolution":
            status = str(rec.get("status") or "").strip().lower()
            if status not in VALID_RESOLUTIONS:
                continue
            target_ids = [str(x) for x in (rec.get("entry_ids") or [])]
            fp = str(rec.get("fingerprint") or "").strip()
            if not target_ids and fp:
                target_ids = [eid for eid, e in entries_by_id.items() if e.get("fingerprint") == fp]
            for eid in target_ids:
                if eid in entries_by_id:
                    entries_by_id[eid]["status"] = status
                    if rec.get("issue_ref"):
                        entries_by_id[eid]["issue_ref"] = str(rec["issue_ref"])
                    if rec.get("note"):
                        entries_by_id[eid]["resolution_note"] = str(rec["note"])
                    if rec.get("solution_group"):
                        entries_by_id[eid]["solution_group"] = str(rec["solution_group"])
                    if rec.get("target_project"):
                        entries_by_id[eid]["target_project"] = str(rec["target_project"])
    return [entries_by_id[eid] for eid in order]


def _existing_session_fingerprints(records: list[dict[str, Any]]) -> set[tuple[str, str]]:
    seen: set[tuple[str, str]] = set()
    for rec in records:
        if rec.get("record_type", "entry") != "entry":
            continue
        ctx = rec.get("context") if isinstance(rec.get("context"), dict) else {}
        sid = str(ctx.get("session_id") or "").strip()
        fp = str(rec.get("fingerprint") or "").strip()
        if sid and fp:
            seen.add((sid, fp))
    return seen


def _extract_text_from_event(event: dict[str, Any]) -> str:
    """Flatten common transcript/chat event fields into searchable text."""
    parts: list[str] = []
    for key in ("content", "text", "output", "stderr", "stdout", "error", "message", "command", "CommandLine"):
        val = event.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    for subkey in ("text", "content", "output", "error"):
                        subval = item.get(subkey)
                        if isinstance(subval, str) and subval.strip():
                            parts.append(subval)
    if not parts:
        parts.append(json.dumps(event, ensure_ascii=False))
    return "\n".join(parts)


def _extract_command_from_event(event: dict[str, Any]) -> str:
    for key in ("command", "CommandLine", "cmd"):
        val = event.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:200]
    args = event.get("args") or event.get("arguments")
    if isinstance(args, dict):
        for key in ("CommandLine", "command", "cmd"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()[:200]
    return ""


def _is_read_file_or_system_noise(text: str) -> bool:
    """Ignore read_file dumps, self-scan reports, and system messages that aren't execution failures."""
    head = text[:300]
    if "Showing lines " in head or "Partial read (lines " in head or "<USER_REQUEST>" in head:
        return True
    if _SELF_SCAN_NOISE_RE.search(text):
        return True
    if text.lstrip().startswith("The following is a <SYSTEM_MESSAGE>"):
        # Only allow system messages that report a real non-zero command exit
        return "Command exited with code 0" in text or not re.search(r"Command exited with code [1-9]\d*", text)
    return False


def _extract_meaningful_error_line(text: str, pattern: re.Pattern[str] | None = None) -> str:
    """Pick the most informative error line, skipping metadata/header/benign-success noise."""
    lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip()
        and not ln.strip().lower().startswith(_METADATA_SKIP_PREFIXES)
        and not _READ_FILE_LINE_RE.match(ln.strip())
        and not _BENIGN_OUTPUT_LINE_RE.match(ln.strip())
    ]
    if pattern is not None:
        for ln in lines:
            if pattern.search(ln):
                return ln[:220]
    for _, err_pat, _ in _ERROR_PATTERNS[:-1]:
        for ln in lines:
            if err_pat.search(ln):
                return ln[:220]
    if lines:
        return lines[0][:220]
    return "Command execution failed"


def _detect_error_signal(text: str, event: dict[str, Any]) -> tuple[str, str, str] | None:
    """Return (category, severity, snippet) if event represents a real tool/command error."""
    # Never treat user prompts or planner tool-call requests as execution failures
    ev_type = str(event.get("type") or "").upper()
    if ev_type in ("USER_INPUT", "PLANNER_RESPONSE", "THOUGHT", "ASSISTANT_MESSAGE"):
        return None
    if event.get("role") in ("user", "assistant", "system") and "exit_code" not in event and "error" not in event:
        return None

    # Strictly ignore successful command outputs (exit_code == 0 or explicit code 0 banner)
    exit_code = event.get("exit_code")
    if isinstance(exit_code, int) and exit_code == 0:
        return None
    if re.search(r"Command exited with code 0\b", text):
        return None

    if _is_read_file_or_system_noise(text):
        return None

    is_cmd_failure = (isinstance(exit_code, int) and exit_code != 0) or bool(
        re.search(r"Command exited with code [1-9]\d*", text)
    )
    if is_cmd_failure:
        snippet = _extract_meaningful_error_line(text)
        cat = infer_category(f"{text}\n{snippet}", default="cli")
        return cat, "high" if cat in ("test", "build") else "medium", snippet

    # Without an explicit non-zero exit code, only match verified error patterns on actual error lines
    for category, pattern, severity in _ERROR_PATTERNS[:-1]:
        match = pattern.search(text)
        if match:
            snippet = _extract_meaningful_error_line(text, pattern)
            if snippet == "Command execution failed" or not pattern.search(snippet):
                continue
            return infer_category(f"{text}\n{snippet}", default=category), severity, snippet
    return None


def _is_recovery_event(text: str, event: dict[str, Any]) -> bool:
    exit_code = event.get("exit_code")
    if isinstance(exit_code, int) and exit_code == 0:
        return True
    if _detect_error_signal(text, event) is not None:
        return False
    return any(p.search(text) for p in _SUCCESS_PATTERNS)


def _scan_event_stream(
    events: list[dict[str, Any]],
    *,
    session_id: str,
    source: str,
    current_project: str,
    shuharispec_project: str,
    existing_keys: set[tuple[str, str]],
    issue_iid: int | None = None,
    lookahead: int = 6,
) -> list[dict[str, Any]]:
    """Detect error -> self-correction pairs in a normalized event stream."""
    new_entries: list[dict[str, Any]] = []
    seen_in_run: set[tuple[str, str]] = set()
    detected_issue = issue_iid

    # Pre-scan for issue reference if not provided
    if detected_issue is None:
        for ev in events[:20]:
            m = _ISSUE_REF_RE.search(_extract_text_from_event(ev))
            if m:
                detected_issue = int(m.group(1))
                break

    for idx, event in enumerate(events):
        text = _extract_text_from_event(event)
        err = _detect_error_signal(text, event)
        if err is None:
            continue

        # Look ahead for a self-correction / recovery event
        recovery_summary = ""
        for nxt in events[idx + 1 : idx + 1 + lookahead]:
            nxt_text = _extract_text_from_event(nxt)
            if _is_recovery_event(nxt_text, nxt):
                nxt_cmd = _extract_command_from_event(nxt)
                clean_line = next(
                    (
                        ln.strip()
                        for ln in nxt_text.splitlines()
                        if ln.strip()
                        and not ln.strip().lower().startswith(_METADATA_SKIP_PREFIXES)
                        and not _READ_FILE_LINE_RE.match(ln.strip())
                    ),
                    "",
                )
                recovery_summary = (nxt_cmd or clean_line or "Recovered on subsequent step")[:180]
                break

        if not recovery_summary:
            continue

        category, severity, error_signal = err
        command = _extract_command_from_event(event)
        files = sorted(set(_FILE_PATH_RE.findall(text)))[:5]
        fp = compute_fingerprint(category, error_signal)
        dedup_key = (session_id, fp)
        if dedup_key in existing_keys or dedup_key in seen_in_run:
            continue
        seen_in_run.add(dedup_key)

        ts = str(
            event.get("timestamp")
            or event.get("created_at")
            or event.get("time")
            or utc_now_iso()
        )
        target_project = infer_target_project(
            text=f"{error_signal}\n{recovery_summary}",
            files=files,
            command=command,
            current_project=current_project,
            shuharispec_project=shuharispec_project,
        )
        title = f"[{category}] {error_signal}"[:120]
        proposed_solution = infer_proposed_solution(category, error_signal, recovery_summary)

        new_entries.append(
            {
                "record_type": "entry",
                "id": make_entry_id(ts, fp, f"{session_id}:{idx}"),
                "timestamp": ts,
                "source": source,
                "kind": "self_correction",
                "category": category,
                "severity": severity,
                "target_project": target_project,
                "source_repo": current_project,
                "fingerprint": fp,
                "title": title,
                "error_signal": error_signal,
                "resolution_applied": recovery_summary,
                "proposed_solution": proposed_solution,
                "context": {
                    "session_id": session_id,
                    "issue_iid": detected_issue,
                    "files": files,
                    "command": command,
                },
                "reporter": "ai-scanner",
            }
        )
    return new_entries


def scan_antigravity_transcript(
    transcript_path: Path,
    *,
    current_project: str,
    shuharispec_project: str = DEFAULT_SHUHARISPEC_PROJECT,
    existing_keys: set[tuple[str, str]] | None = None,
    issue_iid: int | None = None,
) -> list[dict[str, Any]]:
    if not transcript_path.is_file():
        raise FileNotFoundError(f"Transcript not found: {transcript_path}")

    session_id = transcript_path.parent.parent.parent.name or transcript_path.stem
    events: list[dict[str, Any]] = []
    for raw_line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue

    return _scan_event_stream(
        events,
        session_id=session_id,
        source="antigravity_transcript",
        current_project=current_project,
        shuharispec_project=shuharispec_project,
        existing_keys=existing_keys or set(),
        issue_iid=issue_iid,
    )


def scan_gemini_cli_log(
    log_path: Path,
    *,
    current_project: str,
    shuharispec_project: str = DEFAULT_SHUHARISPEC_PROJECT,
    existing_keys: set[tuple[str, str]] | None = None,
    issue_iid: int | None = None,
) -> list[dict[str, Any]]:
    if not log_path.is_file():
        raise FileNotFoundError(f"Gemini CLI log not found: {log_path}")

    raw_text = log_path.read_text(encoding="utf-8", errors="replace").strip()
    if not raw_text:
        return []

    session_id = log_path.stem
    events: list[dict[str, Any]] = []
    try:
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict):
            session_id = str(parsed.get("sessionId") or parsed.get("session_id") or session_id)
            if isinstance(parsed.get("messages"), list):
                events = [m for m in parsed["messages"] if isinstance(m, dict)]
            else:
                events = [parsed]
        elif isinstance(parsed, list):
            events = [r for r in parsed if isinstance(r, dict)]
    except json.JSONDecodeError:
        for line in raw_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    events.append(obj)
            except json.JSONDecodeError:
                continue

    return _scan_event_stream(
        events,
        session_id=session_id,
        source="gemini_cli",
        current_project=current_project,
        shuharispec_project=shuharispec_project,
        existing_keys=existing_keys or set(),
        issue_iid=issue_iid,
    )


def build_user_ticket_entry(
    *,
    title: str,
    details: str,
    kind: str = "bug",
    severity: str = "medium",
    category: str | None = None,
    proposed_solution: str = "",
    target_project: str | None = None,
    current_project: str = "",
    shuharispec_project: str = DEFAULT_SHUHARISPEC_PROJECT,
    reporter: str = "user",
    files: list[str] | None = None,
    issue_iid: int | None = None,
) -> dict[str, Any]:
    if kind not in ("bug", "improvement", "friction"):
        raise ValueError(f"Invalid ticket kind: {kind}")
    if severity not in VALID_SEVERITIES:
        raise ValueError(f"Invalid severity: {severity}")

    resolved_cat = category or infer_category(f"{title}\n{details}", default="domain")
    resolved_target = target_project or infer_target_project(
        text=f"{title}\n{details}\n{proposed_solution}",
        files=files,
        current_project=current_project,
        shuharispec_project=shuharispec_project,
    )
    ts = utc_now_iso()
    fp = compute_fingerprint(resolved_cat, title, details)
    return {
        "record_type": "entry",
        "id": make_entry_id(ts, fp, f"{reporter}:{title}"),
        "timestamp": ts,
        "source": "user_ticket",
        "kind": kind,
        "category": resolved_cat,
        "severity": severity,
        "target_project": resolved_target,
        "source_repo": current_project,
        "fingerprint": fp,
        "title": title.strip()[:120],
        "error_signal": details.strip()[:500],
        "resolution_applied": "",
        "proposed_solution": proposed_solution.strip()[:240] or f"Address user {kind}: {title.strip()[:100]}",
        "context": {
            "session_id": None,
            "issue_iid": issue_iid,
            "files": files or [],
            "command": "",
        },
        "reporter": reporter.strip() or "user",
    }


def compute_cluster_priority(entries: list[dict[str, Any]]) -> tuple[int, str]:
    """Compute deterministic resolution priority score and Kanban priority label."""
    max_sev = max(SEVERITY_WEIGHTS.get(str(e.get("severity", "low")), 5) for e in entries)
    freq_score = min(len(entries), 10) * 8
    has_user_ticket = any(e.get("source") == "user_ticket" for e in entries)
    has_user_bug = any(e.get("source") == "user_ticket" and e.get("kind") == "bug" for e in entries)
    score = max_sev + freq_score + (15 if has_user_ticket else 0) + (10 if has_user_bug else 0)
    if score >= 40:
        return score, "prio:high"
    if score >= 20:
        return score, "prio:medium"
    return score, "prio:low"


def build_triage_report(
    records: list[dict[str, Any]],
    *,
    include_deferred: bool = True,
    target_project_filter: str | None = None,
) -> dict[str, Any]:
    """Cluster active entries by shared solution / root cause and rank by priority."""
    replayed = replay_queue_state(records)
    allowed_statuses = {"pending", "deferred"} if include_deferred else {"pending"}
    active = [
        e for e in replayed
        if e["status"] in allowed_statuses
        and (not target_project_filter or e.get("target_project") == target_project_filter)
    ]

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for entry in active:
        target = str(entry.get("target_project") or DEFAULT_SHUHARISPEC_PROJECT)
        sol_norm = normalize_for_fingerprint(
            str(entry.get("solution_group") or entry.get("proposed_solution") or "")
        )
        cluster_key = sol_norm if len(sol_norm) >= 12 else str(entry.get("fingerprint") or entry["id"])
        grouped[(target, cluster_key)].append(entry)

    clusters_by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (target, _key), items in grouped.items():
        score, prio_label = compute_cluster_priority(items)
        kinds = sorted({str(i.get("kind") or "other") for i in items})
        sources = sorted({str(i.get("source") or "unknown") for i in items})
        categories = sorted({str(i.get("category") or "other") for i in items})
        fingerprints = sorted({str(i.get("fingerprint") or "") for i in items if i.get("fingerprint")})
        solution = next(
            (str(i.get("solution_group") or i.get("proposed_solution")) for i in items if i.get("proposed_solution")),
            items[0].get("title", ""),
        )
        issue_type = "type:bug" if "bug" in kinds else ("type:feature" if "improvement" in kinds else "type:chore")

        clusters_by_project[target].append(
            {
                "target_project": target,
                "solution_group": solution,
                "priority_score": score,
                "priority_label": prio_label,
                "recommended_type": issue_type,
                "occurrences": len(items),
                "kinds": kinds,
                "sources": sources,
                "categories": categories,
                "fingerprints": fingerprints,
                "entry_ids": [i["id"] for i in items],
                "statuses": sorted({i["status"] for i in items}),
                "sample_titles": [i.get("title", "") for i in items[:3]],
                "latest_timestamp": max(str(i.get("timestamp") or "") for i in items),
            }
        )

    for target in clusters_by_project:
        clusters_by_project[target].sort(
            key=lambda c: (-c["priority_score"], -c["occurrences"], c["solution_group"])
        )

    return {
        "total_records": len(replayed),
        "active_entries": len(active),
        "cluster_count": sum(len(v) for v in clusters_by_project.values()),
        "projects": dict(clusters_by_project),
    }


def format_triage_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# `/kaizen triage` — Continuous Improvement Queue",
        "",
        f"- **Active Entries:** {report['active_entries']} (out of {report['total_records']} total)",
        f"- **Solution Clusters:** {report['cluster_count']}",
        "",
    ]
    if not report["projects"]:
        lines.append("_No pending or deferred entries in the queue._")
        return "\n".join(lines)

    for project, clusters in report["projects"].items():
        lines.append(f"## Target Backlog: `{project}`")
        lines.append("")
        lines.append("| # | Priority | Score | Occurrences | Type | Solution / Root Cause | Entry IDs |")
        lines.append("| :-: | :--- | :-: | :-: | :--- | :--- | :--- |")
        for idx, c in enumerate(clusters, start=1):
            ids_str = ", ".join(c["entry_ids"][:3]) + (" ..." if len(c["entry_ids"]) > 3 else "")
            lines.append(
                f"| {idx} | `{c['priority_label']}` | {c['priority_score']} | {c['occurrences']} | "
                f"`{c['recommended_type']}` | {c['solution_group']} | `{ids_str}` |"
            )
        lines.append("")
    return "\n".join(lines)


def build_gitlab_issue_payload(
    *,
    title: str,
    target_project: str,
    issue_type: str,
    priority: str,
    solution_group: str,
    entries: list[dict[str, Any]],
) -> tuple[list[str], str]:
    """Return (glab_command_argv, markdown_description) for promoting a cluster."""
    labels = f"RefinBacklog,{issue_type},{priority}"
    evidence_lines = [
        f"- `{e['id']}` ({e.get('source')}/{e.get('kind')}, {e.get('timestamp')}): {e.get('title')}"
        for e in entries[:10]
    ]
    if len(entries) > 10:
        evidence_lines.append(f"- _...and {len(entries) - 10} more occurrences_")

    body = "\n".join(
        [
            "## Objective",
            solution_group or title,
            "",
            "## Motivation / Impact",
            f"Promoted from `/kaizen triage` ({len(entries)} occurrence(s) grouped by shared root cause / solution).",
            "",
            "## Evidence & Occurrences",
            *evidence_lines,
            "",
            "## Definition of Done",
            "- [ ] Root cause / improvement implemented on dedicated branch",
            "- [ ] Tests or verification passing",
            "- [ ] Living Feature Spec synced via `/refin sync <id>` (if behavior changed)",
        ]
    )
    cmd = [
        "glab",
        "issue",
        "create",
        "--repo",
        target_project,
        "--title",
        title,
        "--label",
        labels,
        "--description",
        body,
    ]
    return cmd, body


def _extract_workspace_repos_from_events(events: list[dict[str, Any]], limit: int = 30) -> list[str]:
    """Extract workspace repository folder names from explicit repo/workspace/projects paths."""
    counts: dict[str, int] = defaultdict(int)
    for ev in events[:limit]:
        raw = json.dumps(ev, ensure_ascii=False)
        # Strip global plugin paths so loading ShuhariSpec plugin never masquerades as the active repo
        cleaned = _PLUGIN_PATH_RE.sub("", raw)
        for m in _WORKSPACE_REPO_RE.finditer(cleaned):
            repo_name = m.group(1).strip().strip("'\"`.,;:)").lower()
            if repo_name and repo_name not in ("tmp", "temp", "brain", "plugins", "skills"):
                counts[repo_name] += 1
    return [name for name, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def infer_session_repo(
    events: list[dict[str, Any]],
    *,
    default_project: str | None = DEFAULT_SHUHARISPEC_PROJECT,
    repo_map: dict[str, str] | None = None,
    only_known_repos: bool = True,
) -> str | None:
    """Detect which workspace repository a transcript session belonged to using explicit paths."""
    mapping = {k.lower(): v for k, v in (repo_map or {"shuharispec": DEFAULT_SHUHARISPEC_PROJECT}).items()}
    detected_repos = _extract_workspace_repos_from_events(events)

    if detected_repos:
        primary = detected_repos[0]
        if primary in mapping:
            return mapping[primary]
        # Match against the repo basename of any mapped slug (e.g., "shuharispec/shuharispec" -> "shuharispec")
        for slug in mapping.values():
            if slug.rsplit("/", 1)[-1].lower() == primary:
                return slug
        return None if only_known_repos else primary

    # Fallback: check explicit project slugs (e.g., "shuharispec/shuharispec") outside plugin paths
    sample = "\n".join(_extract_text_from_event(ev) for ev in events[:15]).lower()
    sample = _PLUGIN_PATH_RE.sub("", sample)
    for slug in mapping.values():
        if "/" in slug and slug.lower() in sample:
            return slug
    return default_project


def _normalize_repo_filter(repo_arg: str | None, repo_root: Path, config: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Resolve `--repo` (either a local path or a project slug) into (target_slug, repo_map)."""
    shuharispec_slug = resolve_shuharispec_project(config)
    repo_map: dict[str, str] = {"shuharispec": shuharispec_slug}

    if repo_arg and not Path(repo_arg).exists():
        slug = repo_arg.strip()
        short = slug.rsplit("/", 1)[-1].lower()
        repo_map[short] = slug
        return slug, repo_map

    root = Path(repo_arg).resolve() if repo_arg else repo_root
    current_slug = resolve_current_project(root, config)
    repo_map[root.name.lower()] = current_slug
    if "/" in current_slug:
        repo_map[current_slug.rsplit("/", 1)[-1].lower()] = current_slug
    return current_slug, repo_map


def scan_brain_directory(
    brain_dir: Path,
    *,
    shuharispec_project: str = DEFAULT_SHUHARISPEC_PROJECT,
    existing_keys: set[tuple[str, str]] | None = None,
    since_date: str | None = None,
    repo_map: dict[str, str] | None = None,
    only_known_repos: bool = True,
    target_repo: str | None = None,
    all_repos: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Batch-scan all Antigravity `transcript.jsonl` files under `brain_dir`."""
    if not brain_dir.is_dir():
        raise FileNotFoundError(f"Brain directory not found: {brain_dir}")

    transcripts = sorted(brain_dir.rglob("transcript.jsonl"))
    seen_keys = set(existing_keys or set())
    all_found: list[dict[str, Any]] = []
    stats = {
        "transcripts_found": len(transcripts),
        "transcripts_scanned": 0,
        "skipped_since": 0,
        "skipped_other_repo": 0,
    }
    effective_only_known = False if all_repos else only_known_repos
    target_norm = target_repo.strip().lower() if target_repo else None
    target_short = target_norm.rsplit("/", 1)[-1] if target_norm else None

    for tpath in transcripts:
        if since_date:
            mtime = datetime.fromtimestamp(tpath.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d")
            if mtime < since_date:
                stats["skipped_since"] += 1
                continue

        events: list[dict[str, Any]] = []
        for raw_line in tpath.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    events.append(obj)
            except json.JSONDecodeError:
                continue

        if not events:
            continue

        session_repo = infer_session_repo(
            events,
            default_project=None if (effective_only_known or target_norm) else shuharispec_project,
            repo_map=repo_map,
            only_known_repos=effective_only_known,
        )
        if session_repo is None:
            stats["skipped_other_repo"] += 1
            continue

        if not all_repos and target_norm:
            sess_low = session_repo.lower()
            sess_short = sess_low.rsplit("/", 1)[-1]
            if sess_low != target_norm and sess_short != target_short:
                stats["skipped_other_repo"] += 1
                continue

        stats["transcripts_scanned"] += 1
        session_id = tpath.parent.parent.parent.name or tpath.stem
        found = _scan_event_stream(
            events,
            session_id=session_id,
            source="antigravity_transcript",
            current_project=session_repo,
            shuharispec_project=shuharispec_project,
            existing_keys=seen_keys,
        )
        for entry in found:
            fp = str(entry.get("fingerprint") or "")
            seen_keys.add((session_id, fp))
        all_found.extend(found)

    return all_found, stats


def _cmd_scan_all(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo).resolve() if Path(args.repo).exists() else Path.cwd().resolve()
    config = load_kaizen_config(repo_root)
    shuharispec_project = args.shuharispec_project or resolve_shuharispec_project(config)
    target_repo, repo_map = _normalize_repo_filter(args.repo, repo_root, config)
    brain_dir = Path(args.brain_dir).expanduser()

    # Load existing keys from target files so repeated runs are idempotent
    existing_keys: set[tuple[str, str]] = set()
    route_files: dict[str, Path] = {}
    if args.file:
        default_queue = Path(args.file)
        existing_keys.update(_existing_session_fingerprints(read_queue_records(default_queue)))
    else:
        default_queue = DEFAULT_QUEUE_PATH

    for item in args.route_file or []:
        if "=" in item:
            proj, fpath = item.split("=", 1)
            p = Path(fpath.strip())
            route_files[proj.strip()] = p
            existing_keys.update(_existing_session_fingerprints(read_queue_records(p)))

    found, stats = scan_brain_directory(
        brain_dir,
        shuharispec_project=shuharispec_project,
        existing_keys=existing_keys,
        since_date=args.since,
        repo_map=repo_map,
        target_repo=None if args.all_repos else target_repo,
        all_repos=bool(args.all_repos),
    )

    if not args.dry_run and found:
        if route_files:
            by_dest: dict[Path, list[dict[str, Any]]] = defaultdict(list)
            for entry in found:
                dest = route_files.get(str(entry.get("target_project")), default_queue)
                by_dest[dest].append(entry)
            for dest, items in by_dest.items():
                append_queue_records(dest, items)
        else:
            append_queue_records(default_queue, found)

    triage_report = build_triage_report(found)
    if args.json:
        print(
            json.dumps(
                {"dry_run": args.dry_run, "stats": stats, "found": len(found), "triage": triage_report},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        mode = "[DRY-RUN] " if args.dry_run else ""
        scope = "all repos" if args.all_repos else f"repo={target_repo}"
        print(
            f"{mode}Scanned {stats['transcripts_scanned']}/{stats['transcripts_found']} transcript(s) "
            f"({scope}; skipped --since: {stats['skipped_since']}, skipped other repo: {stats['skipped_other_repo']}) "
            f"-> {len(found)} self-correction event(s)\n"
        )
        print(format_triage_markdown(triage_report))
    return 0


def _cmd_scan(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo).resolve()
    config = load_kaizen_config(repo_root)
    queue_path = Path(args.file)
    current_project = args.source_repo or resolve_current_project(repo_root, config)
    shuharispec_project = args.shuharispec_project or resolve_shuharispec_project(config)
    existing_records = read_queue_records(queue_path)
    existing_keys = _existing_session_fingerprints(existing_records)

    found: list[dict[str, Any]] = []
    if args.transcript:
        found.extend(
            scan_antigravity_transcript(
                Path(args.transcript),
                current_project=current_project,
                shuharispec_project=shuharispec_project,
                existing_keys=existing_keys,
                issue_iid=args.issue,
            )
        )
    if args.gemini_cli:
        found.extend(
            scan_gemini_cli_log(
                Path(args.gemini_cli),
                current_project=current_project,
                shuharispec_project=shuharispec_project,
                existing_keys=existing_keys,
                issue_iid=args.issue,
            )
        )

    if not args.dry_run and found:
        append_queue_records(queue_path, found)

    if args.json:
        print(json.dumps({"dry_run": args.dry_run, "added": len(found), "entries": found}, indent=2, ensure_ascii=False))
    else:
        mode = "[DRY-RUN] " if args.dry_run else ""
        print(f"{mode}Scanned and found {len(found)} new self-correction event(s) -> {queue_path}")
        for e in found:
            print(f"  - {e['id']} [{e['target_project']}] ({e['category']}/{e['severity']}): {e['title']}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo).resolve()
    config = load_kaizen_config(repo_root)
    queue_path = Path(args.file)
    current_project = args.source_repo or resolve_current_project(repo_root, config)
    shuharispec_project = args.shuharispec_project or resolve_shuharispec_project(config)

    entry = build_user_ticket_entry(
        title=args.title,
        details=args.details or args.title,
        kind=args.kind,
        severity=args.severity,
        category=args.category,
        proposed_solution=args.solution or "",
        target_project=args.target_project,
        current_project=current_project,
        shuharispec_project=shuharispec_project,
        reporter=args.reporter,
        files=args.files or [],
        issue_iid=args.issue,
    )
    if not args.dry_run:
        append_queue_records(queue_path, [entry])

    if args.json:
        print(json.dumps({"dry_run": args.dry_run, "entry": entry}, indent=2, ensure_ascii=False))
    else:
        mode = "[DRY-RUN] " if args.dry_run else ""
        print(f"{mode}Recorded ticket {entry['id']} -> {entry['target_project']} ({entry['kind']}/{entry['severity']})")
    return 0


def _cmd_triage(args: argparse.Namespace) -> int:
    queue_path = Path(args.file)
    records = read_queue_records(queue_path)
    report = build_triage_report(
        records,
        include_deferred=not args.pending_only,
        target_project_filter=args.target_project,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_triage_markdown(report))
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    queue_path = Path(args.file)
    replayed = replay_queue_state(read_queue_records(queue_path))
    filtered = [
        e for e in replayed
        if (args.status == "all" or e["status"] == args.status)
        and (not args.target_project or e.get("target_project") == args.target_project)
    ]
    if args.json:
        print(json.dumps(filtered, indent=2, ensure_ascii=False))
    else:
        print(f"Queue entries ({len(filtered)} matching status={args.status}):")
        for e in filtered:
            ref = f" -> {e['issue_ref']}" if e.get("issue_ref") else ""
            print(
                f"  - {e['id']} [{e['status']}] [{e['target_project']}] "
                f"({e['source']}/{e['kind']}/{e['severity']}): {e['title']}{ref}"
            )
    return 0


def _cmd_resolve(args: argparse.Namespace) -> int:
    queue_path = Path(args.file)
    records = read_queue_records(queue_path)
    replayed = replay_queue_state(records)
    by_id = {e["id"]: e for e in replayed}

    entry_ids = [eid.strip() for eid in (args.entry_ids or []) if eid.strip()]
    if args.fingerprint and not entry_ids:
        entry_ids = [e["id"] for e in replayed if e.get("fingerprint") == args.fingerprint and e["status"] in ("pending", "deferred")]

    matched = [by_id[eid] for eid in entry_ids if eid in by_id]
    if not matched:
        print("No matching queue entries found for resolution.", file=sys.stderr)
        return 1

    target_project = args.target_project or str(matched[0].get("target_project") or DEFAULT_SHUHARISPEC_PROJECT)
    solution_group = args.solution_group or str(matched[0].get("proposed_solution") or matched[0].get("title"))
    _score, default_prio = compute_cluster_priority(matched)
    priority = args.priority or default_prio
    issue_type = args.issue_type or ("type:bug" if any(e.get("kind") == "bug" for e in matched) else "type:chore")
    issue_ref = args.issue_ref

    glab_cmd: list[str] | None = None
    if args.status == "promoted" and args.create_issue:
        issue_title = args.issue_title or f"{'fix' if issue_type == 'type:bug' else 'chore'}(retro): {solution_group[:90]}"
        glab_cmd, _body = build_gitlab_issue_payload(
            title=issue_title,
            target_project=target_project,
            issue_type=issue_type,
            priority=priority,
            solution_group=solution_group,
            entries=matched,
        )
        if not args.dry_run:
            _dotenv, proc_env = load_gitlab_env()
            proc = subprocess.run(glab_cmd, env=proc_env, capture_output=True, text=True, encoding="utf-8", timeout=30)
            if proc.returncode != 0:
                print(f"glab issue create failed:\n{proc.stderr or proc.stdout}", file=sys.stderr)
                return proc.returncode
            out = (proc.stdout or "").strip()
            m = re.search(r"/issues/(\d+)|/work_items/(\d+)", out)
            if m:
                iid = m.group(1) or m.group(2)
                issue_ref = f"{target_project}#{iid}"
            else:
                issue_ref = out.splitlines()[-1] if out else target_project

    resolution_rec = {
        "record_type": "resolution",
        "timestamp": utc_now_iso(),
        "entry_ids": [e["id"] for e in matched],
        "fingerprint": matched[0].get("fingerprint"),
        "status": args.status,
        "target_project": target_project,
        "priority": priority,
        "issue_ref": issue_ref,
        "solution_group": solution_group,
        "note": args.note or f"Marked as {args.status} via /kaizen triage",
    }
    if not args.dry_run:
        append_queue_records(queue_path, [resolution_rec])

    if args.json:
        print(
            json.dumps(
                {"dry_run": args.dry_run, "resolution": resolution_rec, "glab_command": glab_cmd},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        mode = "[DRY-RUN] " if args.dry_run else ""
        print(f"{mode}Resolved {len(matched)} entry(ies) as {args.status} -> {target_project} ({issue_ref or 'no-issue'})")
        if glab_cmd and args.dry_run:
            print("  Planned command:", " ".join(glab_cmd[:10]), "...")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ShuhariSpec Continuous Improvement Queue & Helpdesk Engine")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Mine Antigravity or Gemini CLI logs for self-corrections")
    p_scan.add_argument("--transcript", help="Path to Antigravity transcript.jsonl")
    p_scan.add_argument("--gemini-cli", help="Path to Gemini CLI JSON/JSONL chat log")
    p_scan.add_argument("--file", default=str(DEFAULT_QUEUE_PATH), help="Queue JSONL path")
    p_scan.add_argument("--repo", default=".", help="Repository root for git remote/config detection")
    p_scan.add_argument("--source-repo", help="Override source repo slug")
    p_scan.add_argument("--shuharispec-project", help="Override ShuhariSpec GitLab project slug")
    p_scan.add_argument("--issue", type=int, help="Optional GitLab issue IID context")
    p_scan.add_argument("--dry-run", action="store_true", help="Preview without writing")
    p_scan.add_argument("--json", action="store_true", help="Emit JSON output")
    p_scan.set_defaults(func=_cmd_scan)

    p_scan_all = sub.add_parser("scan-all", help="Batch-scan all Antigravity transcripts under a brain directory")
    p_scan_all.add_argument("--brain-dir", required=True, help="Root Antigravity brain directory")
    p_scan_all.add_argument("--file", default=str(DEFAULT_QUEUE_PATH), help="Default queue JSONL path")
    p_scan_all.add_argument(
        "--route-file",
        action="append",
        default=[],
        help="Optional per-project queue routing: <project>=<path/to/kaizen-queue.jsonl> (repeatable)",
    )
    p_scan_all.add_argument("--since", default=None, help="Only scan transcripts modified on/after YYYY-MM-DD")
    p_scan_all.add_argument(
        "--repo",
        default=".",
        help="Repository root path or project slug to filter sessions (defaults to current repo)",
    )
    p_scan_all.add_argument(
        "--all-repos",
        action="store_true",
        help="Scan transcripts across all detected workspace repositories instead of filtering to --repo",
    )
    p_scan_all.add_argument("--shuharispec-project", help="Override ShuhariSpec GitLab project slug")
    p_scan_all.add_argument("--dry-run", action="store_true", help="Preview grouped triage report without writing")
    p_scan_all.add_argument("--json", action="store_true", help="Emit JSON output")
    p_scan_all.set_defaults(func=_cmd_scan_all)

    p_rep = sub.add_parser("report", aliases=["add"], help="Record a user bug, improvement, or friction ticket")
    p_rep.add_argument("--title", required=True, help="Short ticket title")
    p_rep.add_argument("--details", default="", help="Detailed description / repro steps")
    p_rep.add_argument("--kind", choices=("bug", "improvement", "friction"), default="bug")
    p_rep.add_argument("--severity", choices=VALID_SEVERITIES, default="medium")
    p_rep.add_argument("--category", choices=VALID_CATEGORIES, default=None)
    p_rep.add_argument("--solution", default="", help="Optional proposed solution")
    p_rep.add_argument("--target-project", default=None, help="Override destination backlog project")
    p_rep.add_argument("--reporter", default="user", help="Reporter name or handle")
    p_rep.add_argument("--files", nargs="*", default=[], help="Related file paths")
    p_rep.add_argument("--issue", type=int, default=None, help="Optional related issue IID")
    p_rep.add_argument("--file", default=str(DEFAULT_QUEUE_PATH), help="Queue JSONL path")
    p_rep.add_argument("--repo", default=".", help="Repository root")
    p_rep.add_argument("--source-repo", help="Override source repo slug")
    p_rep.add_argument("--shuharispec-project", help="Override ShuhariSpec GitLab project slug")
    p_rep.add_argument("--dry-run", action="store_true")
    p_rep.add_argument("--json", action="store_true")
    p_rep.set_defaults(func=_cmd_report)

    p_tri = sub.add_parser("triage", help="Cluster and prioritize pending/deferred entries by target project")
    p_tri.add_argument("--file", default=str(DEFAULT_QUEUE_PATH), help="Queue JSONL path")
    p_tri.add_argument("--target-project", default=None, help="Filter by destination project")
    p_tri.add_argument("--pending-only", action="store_true", help="Exclude deferred items")
    p_tri.add_argument("--json", action="store_true")
    p_tri.set_defaults(func=_cmd_triage)

    p_list = sub.add_parser("list", help="List queue entries")
    p_list.add_argument("--file", default=str(DEFAULT_QUEUE_PATH), help="Queue JSONL path")
    p_list.add_argument("--status", choices=("pending", "deferred", "promoted", "dismissed", "all"), default="pending")
    p_list.add_argument("--target-project", default=None)
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=_cmd_list)

    p_res = sub.add_parser("resolve", help="Resolve queue entries (promoted, deferred, dismissed)")
    p_res.add_argument("--file", default=str(DEFAULT_QUEUE_PATH), help="Queue JSONL path")
    p_res.add_argument("--entry-ids", nargs="*", default=[], help="Entry IDs to resolve")
    p_res.add_argument("--fingerprint", default=None, help="Resolve all active entries matching fingerprint")
    p_res.add_argument("--status", choices=VALID_RESOLUTIONS, required=True)
    p_res.add_argument("--target-project", default=None, help="Destination GitLab project")
    p_res.add_argument("--priority", choices=("prio:high", "prio:medium", "prio:low"), default=None)
    p_res.add_argument("--issue-type", choices=("type:feature", "type:bug", "type:chore", "type:docs"), default=None)
    p_res.add_argument("--solution-group", default=None, help="Consolidated solution description")
    p_res.add_argument("--issue-title", default=None, help="Custom GitLab issue title when creating issue")
    p_res.add_argument("--issue-ref", default=None, help="Existing GitLab issue ref (e.g. project#22)")
    p_res.add_argument("--create-issue", action="store_true", help="Create GitLab issue in RefinBacklog via glab")
    p_res.add_argument("--note", default="", help="Resolution audit note")
    p_res.add_argument("--dry-run", action="store_true")
    p_res.add_argument("--json", action="store_true")
    p_res.set_defaults(func=_cmd_resolve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
