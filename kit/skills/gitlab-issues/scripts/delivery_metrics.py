#!/usr/bin/env python3
"""ShuhariSpec Hybrid Delivery Artifact Metrics Engine (docs/metrics/delivery.jsonl).

Tracks tangible engineering outputs per GitLab issue:
  - Screens (created / modified)
  - Database Tables (created / modified)
  - Business Rules / Feature Topics (added / modified in docs/features/**/*.md)

Supports:
  1. Confirmed recording during `/dev finish` (`docs/metrics/delivery.jsonl`, source="confirmed").
  2. Automatic Git-diff detection (`detect-git`) and historical fallback (`source="git_estimated"`).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_METRICS_CONFIG: dict[str, Any] = {
    "screen_globs": [
        "*/pages/*",
        "*/views/*",
        "*/screens/*",
        "*/*.page.*",
        "*/*Page.*",
        "*/*View.*",
        "*/*Screen.*",
        "*/app/*/page.*",
        "*/features/*/*.component.html",
    ],
    "screen_exclude_globs": [
        "*.spec.*",
        "*.test.*",
        "*.stories.*",
        "*.css",
        "*.scss",
    ],
    "table_globs": [
        "*/migrations/*",
        "*/Migrations/*",
        "*/entities/*",
        "*/Entities/*",
        "*/models/*",
        "*schema.prisma",
        "*Configuration.cs",
        "*.sql",
    ],
    "table_exclude_globs": [
        "*.Designer.cs",
        "*ModelSnapshot.cs",
        "*.spec.*",
        "*.test.*",
    ],
    "feature_spec_globs": [
        "docs/features/*.md",
        "docs/features/*/*.md",
    ],
    "test_globs": [
        "*.spec.*",
        "*.test.*",
        "*Tests.cs",
        "*Test.cs",
        "*Spec.cs",
        "*/test_*.py",
        "*_test.py",
        "test_*.py",
    ],
}

DDL_CREATE_RE = re.compile(
    r"(?:CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"'\[]?(\w+)|"
    r"CreateTable\s*\(\s*(?:name:\s*)?[\"'](\w+)[\"']|"
    r"^\+\s*model\s+(\w+)\s*\{)",
    re.IGNORECASE | re.MULTILINE,
)
DDL_ALTER_RE = re.compile(
    r"(?:ALTER\s+TABLE\s+[`\"'\[]?(\w+)|"
    r"AlterTable\s*\(\s*(?:name:\s*)?[\"'](\w+)[\"']|"
    r"AddColumn\s*\([^)]*table:\s*[\"'](\w+)[\"'])",
    re.IGNORECASE,
)
RULE_LINE_RE = re.compile(
    r"^\+(?!\+\+)\s*(?:#{2,4}\s+|(?:Scenario(?:\s+Outline)?\s*:)|(?:-\s*\*\*(?:BR|RN|Rule)[^*]*\*\*)|(?:-\s*(?:BR|RN)-\d+))",
    re.IGNORECASE,
)
REMOVED_RULE_LINE_RE = re.compile(
    r"^-(?!--)\s*(?:#{2,4}\s+|(?:Scenario(?:\s+Outline)?\s*:)|(?:-\s*\*\*(?:BR|RN|Rule)[^*]*\*\*)|(?:-\s*(?:BR|RN)-\d+))",
    re.IGNORECASE,
)
TEST_CASE_LINE_RE = re.compile(
    r"^\+(?!\+\+)\s*(?:(?:it|test)\s*(?:\.(?:only|skip))?\s*\(|\[(?:Fact|Theory|Test|TestMethod)\b|def\s+test_\w+\s*\()",
    re.IGNORECASE,
)


def load_metrics_config(repo_path: Path | None = None) -> dict[str, Any]:
    """Load optional `.agents/metrics-config.json` merged over defaults."""
    cfg = dict(DEFAULT_METRICS_CONFIG)
    if repo_path:
        cfg_file = repo_path / ".agents" / "metrics-config.json"
        if cfg_file.is_file():
            try:
                user_cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
                if isinstance(user_cfg, dict):
                    cfg.update(user_cfg)
            except (OSError, ValueError):
                pass
    return cfg


def _matches_any(path_str: str, patterns: list[str]) -> bool:
    norm = path_str.replace("\\", "/")
    padded = f"/{norm}" if not norm.startswith("/") else norm
    return any(fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(padded, pat) for pat in patterns)


def classify_git_diff(
    name_status_lines: list[str],
    unified_diff_text: str = "",
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify screens, tables, and business rules from Git name-status & unified diff."""
    cfg = config or DEFAULT_METRICS_CONFIG
    screen_globs = cfg.get("screen_globs", DEFAULT_METRICS_CONFIG["screen_globs"])
    screen_excludes = cfg.get("screen_exclude_globs", DEFAULT_METRICS_CONFIG["screen_exclude_globs"])
    table_globs = cfg.get("table_globs", DEFAULT_METRICS_CONFIG["table_globs"])
    table_excludes = cfg.get("table_exclude_globs", DEFAULT_METRICS_CONFIG["table_exclude_globs"])
    spec_globs = cfg.get("feature_spec_globs", DEFAULT_METRICS_CONFIG["feature_spec_globs"])
    test_globs = cfg.get("test_globs", DEFAULT_METRICS_CONFIG["test_globs"])

    screens_created: set[str] = set()
    screens_modified: set[str] = set()
    tables_created: set[str] = set()
    tables_modified: set[str] = set()
    spec_files: set[str] = set()
    test_files_created: set[str] = set()
    test_files_touched: set[str] = set()

    for raw in name_status_lines:
        line = raw.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0].upper()
        filepath = parts[-1].replace("\\", "/")

        if _matches_any(filepath, screen_globs) and not _matches_any(filepath, screen_excludes):
            if status.startswith("A"):
                screens_created.add(filepath)
            elif status.startswith(("M", "R")):
                screens_modified.add(filepath)

        if _matches_any(filepath, table_globs) and not _matches_any(filepath, table_excludes):
            if status.startswith("A"):
                tables_created.add(filepath)
            elif status.startswith(("M", "R")):
                tables_modified.add(filepath)

        if _matches_any(filepath, spec_globs) and not filepath.endswith("README.md"):
            spec_files.add(filepath)

        if _matches_any(filepath, test_globs):
            test_files_touched.add(filepath)
            if status.startswith("A"):
                test_files_created.add(filepath)

    # Parse unified diff for DDL table names, business rule topics, and automated test cases
    current_file = ""
    ddl_created: set[str] = set()
    ddl_altered: set[str] = set()
    rules_added = 0
    rules_removed = 0
    test_cases_added = 0

    for line in unified_diff_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip().replace("\\", "/")
            continue
        if not current_file:
            continue

        if _matches_any(current_file, table_globs) and not _matches_any(current_file, table_excludes):
            if line.startswith("+") and not line.startswith("+++"):
                for m in DDL_CREATE_RE.finditer(line):
                    name = next((g for g in m.groups() if g), None)
                    if name:
                        ddl_created.add(name.lower())
                for m in DDL_ALTER_RE.finditer(line):
                    name = next((g for g in m.groups() if g), None)
                    if name:
                        ddl_altered.add(name.lower())

        if current_file in spec_files or (
            _matches_any(current_file, spec_globs) and not current_file.endswith("README.md")
        ):
            if RULE_LINE_RE.match(line):
                rules_added += 1
            elif REMOVED_RULE_LINE_RE.match(line):
                rules_removed += 1

        if current_file in test_files_touched or _matches_any(current_file, test_globs):
            if TEST_CASE_LINE_RE.match(line):
                test_cases_added += 1

    # Prefer explicit DDL table counts when present, otherwise file-level table counts
    t_created_count = len(ddl_created) if ddl_created else len(tables_created)
    t_modified_count = len(ddl_altered - ddl_created) if (ddl_altered or ddl_created) else len(tables_modified)

    # Pairs of removed+added rule lines represent modified rules; net additions are added rules
    rules_modified = min(rules_added, rules_removed)
    rules_net_added = max(0, rules_added - rules_modified)
    if rules_net_added == 0 and rules_modified == 0 and spec_files:
        # Spec file changed without matching heading regex -> count at least 1 modified rule per spec file
        rules_modified = len(spec_files)

    tests_created_count = test_cases_added if test_cases_added > 0 else len(test_files_created)

    return {
        "screens_created": len(screens_created),
        "screens_modified": len(screens_modified),
        "screens_total": len(screens_created) + len(screens_modified),
        "tables_created": t_created_count,
        "tables_modified": t_modified_count,
        "tables_total": t_created_count + t_modified_count,
        "business_rules_added": rules_net_added,
        "business_rules_modified": rules_modified,
        "business_rules_total": rules_net_added + rules_modified,
        "tests_created": tests_created_count,
        "tests_total": tests_created_count,
        "matched_screens": sorted(screens_created | screens_modified),
        "matched_tables": sorted(ddl_created | ddl_altered) if (ddl_created or ddl_altered) else sorted(tables_created | tables_modified),
        "matched_feature_specs": sorted(spec_files),
        "matched_tests": sorted(test_files_touched),
    }


def _run_git(repo_path: Path, args: list[str]) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return ""
    return proc.stdout


def detect_from_git_range(
    repo_path: Path,
    base_ref: str = "main",
    head_ref: str = "HEAD",
) -> dict[str, Any]:
    """Detect delivery artifacts changed between `base_ref...head_ref`."""
    cfg = load_metrics_config(repo_path)
    name_status = _run_git(repo_path, ["diff", "--name-status", f"{base_ref}...{head_ref}"]).splitlines()
    unified = _run_git(repo_path, ["diff", "--unified=0", f"{base_ref}...{head_ref}"])
    return classify_git_diff(name_status, unified, config=cfg)


def estimate_issue_from_git_history(
    repo_path: Path,
    issue_iid: int,
    config: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Fallback heuristic: aggregate diffs of commits referencing `#<issue_iid>`."""
    if not (repo_path / ".git").exists():
        return None
    shas = [
        s.strip()
        for s in _run_git(
            repo_path,
            ["log", "--all", "--format=%H", f"--grep=#{issue_iid}\\b", "--extended-regexp"],
        ).splitlines()
        if s.strip()
    ]
    if not shas:
        return None

    cfg = config or load_metrics_config(repo_path)
    name_status_lines: list[str] = []
    unified_chunks: list[str] = []
    for sha in shas[:20]:
        name_status_lines.extend(_run_git(repo_path, ["show", "--name-status", "--format=", sha]).splitlines())
        unified_chunks.append(_run_git(repo_path, ["show", "--unified=0", "--format=", sha]))

    result = classify_git_diff(name_status_lines, "\n".join(unified_chunks), config=cfg)
    result["issue_iid"] = issue_iid
    result["source"] = "git_estimated"
    result["commits_analyzed"] = len(shas)
    return result


def load_delivery_metrics(path: Path | None) -> dict[int, dict[str, Any]]:
    """Read `docs/metrics/delivery.jsonl` into a dict keyed by `issue_iid`."""
    if not path or not path.is_file():
        return {}
    by_iid: dict[int, dict[str, Any]] = {}
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or obj.get("issue_iid") is None:
            continue
        try:
            iid = int(obj["issue_iid"])
        except (TypeError, ValueError):
            continue

        sc = max(0, int(obj.get("screens_created") or 0))
        sm = max(0, int(obj.get("screens_modified") or 0))
        tc = max(0, int(obj.get("tables_created") or 0))
        tm = max(0, int(obj.get("tables_modified") or 0))
        ba = max(0, int(obj.get("business_rules_added") or 0))
        bm = max(0, int(obj.get("business_rules_modified") or 0))
        has_tests_field = "tests_created" in obj or "tests_total" in obj
        tc_tests = max(0, int(obj.get("tests_created") or obj.get("tests_total") or 0))
        normalized = {
            **obj,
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
            "_has_tests_field": has_tests_field,
            "source": str(obj.get("source") or "confirmed"),
        }
        prev = by_iid.get(iid)
        # Confirmed entries take precedence over git_estimated; newer confirmed overwrites older
        if prev is None or normalized["source"] == "confirmed" or prev.get("source") != "confirmed":
            by_iid[iid] = normalized
    return by_iid


def record_delivery_metric(path: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """Append a structured delivery metric record to `docs/metrics/delivery.jsonl`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": entry.get("timestamp") or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "issue_iid": int(entry["issue_iid"]),
        "screens_created": max(0, int(entry.get("screens_created") or 0)),
        "screens_modified": max(0, int(entry.get("screens_modified") or 0)),
        "tables_created": max(0, int(entry.get("tables_created") or 0)),
        "tables_modified": max(0, int(entry.get("tables_modified") or 0)),
        "business_rules_added": max(0, int(entry.get("business_rules_added") or 0)),
        "business_rules_modified": max(0, int(entry.get("business_rules_modified") or 0)),
        "tests_created": max(0, int(entry.get("tests_created") or 0)),
        "source": str(entry.get("source") or "confirmed"),
        "notes": str(entry.get("notes") or ""),
    }
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def resolve_delivery_metrics_for_issues(
    issue_iids: list[int],
    delivery_path: Path | None = None,
    repo_path: Path | None = None,
) -> dict[int, dict[str, Any]]:
    """Resolve delivery metrics per issue: `delivery.jsonl` first, then Git-history fallback."""
    resolved = load_delivery_metrics(delivery_path)
    if repo_path and (repo_path / ".git").exists():
        cfg = load_metrics_config(repo_path)
        for iid in issue_iids:
            if iid not in resolved:
                est = estimate_issue_from_git_history(repo_path, iid, config=cfg)
                if est is not None:
                    resolved[iid] = est
            elif not resolved[iid].get("_has_tests_field"):
                est = estimate_issue_from_git_history(repo_path, iid, config=cfg)
                if est is not None:
                    resolved[iid]["tests_created"] = est.get("tests_created", 0)
                    resolved[iid]["tests_total"] = est.get("tests_total", 0)
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec Delivery Artifact Metrics CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_rec = sub.add_parser("record", help="Record confirmed screens/tables/business-rules for an issue")
    p_rec.add_argument("--file", required=True, help="Path to docs/metrics/delivery.jsonl")
    p_rec.add_argument("--issue", type=int, required=True, help="GitLab issue IID")
    p_rec.add_argument("--screens-created", type=int, default=0)
    p_rec.add_argument("--screens-modified", type=int, default=0)
    p_rec.add_argument("--tables-created", type=int, default=0)
    p_rec.add_argument("--tables-modified", type=int, default=0)
    p_rec.add_argument("--rules-added", type=int, default=0)
    p_rec.add_argument("--rules-modified", type=int, default=0)
    p_rec.add_argument("--source", default="confirmed", choices=("confirmed", "git_estimated"))
    p_rec.add_argument("--notes", default="")

    p_det = sub.add_parser("detect-git", help="Auto-detect screens/tables/business-rules from a Git range")
    p_det.add_argument("--repo", default=".", help="Path to Git repository")
    p_det.add_argument("--base", default="main", help="Base ref (default: main)")
    p_det.add_argument("--head", default="HEAD", help="Head ref (default: HEAD)")

    p_sum = sub.add_parser("summary", help="Print JSON summary of delivery.jsonl")
    p_sum.add_argument("--file", required=True, help="Path to docs/metrics/delivery.jsonl")

    args = parser.parse_args(argv)

    if args.command == "record":
        rec = record_delivery_metric(
            Path(args.file),
            {
                "issue_iid": args.issue,
                "screens_created": args.screens_created,
                "screens_modified": args.screens_modified,
                "tables_created": args.tables_created,
                "tables_modified": args.tables_modified,
                "business_rules_added": args.rules_added,
                "business_rules_modified": args.rules_modified,
                "source": args.source,
                "notes": args.notes,
            },
        )
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0

    if args.command == "detect-git":
        res = detect_from_git_range(Path(args.repo), base_ref=args.base, head_ref=args.head)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "summary":
        by_iid = load_delivery_metrics(Path(args.file))
        totals = {
            "issues_tracked": len(by_iid),
            "screens_total": sum(v["screens_total"] for v in by_iid.values()),
            "tables_total": sum(v["tables_total"] for v in by_iid.values()),
            "business_rules_total": sum(v["business_rules_total"] for v in by_iid.values()),
            "by_issue": {str(k): v for k, v in sorted(by_iid.items())},
        }
        print(json.dumps(totals, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
