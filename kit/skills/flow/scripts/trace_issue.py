#!/usr/bin/env python3
"""Trace an issue ID (e.g. 46, #46, HU80, GF-123) across Git branches and environments.

Determines with 100% Git ancestry fidelity (`git merge-base --is-ancestor`) which
ShuhariSpec environments (Local, Dev, Staging, PreProd, Prod) already contain the
commits associated with a given issue or story identifier.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def run_git(repo: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout.strip()


def ref_exists(repo: Path, ref: str) -> bool:
    code, _ = run_git(repo, ["rev-parse", "--verify", "--quiet", ref])
    return code == 0


def load_branch_config(repo: Path) -> tuple[str, str]:
    cfg_path = repo / ".agents" / "project-config.json"
    integration, staging = "dev", "main"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            branches = data.get("git", {}).get("branches", {})
            integration = branches.get("integration") or integration
            staging = branches.get("staging") or staging
        except (OSError, json.JSONDecodeError):
            pass
    return integration, staging


def resolve_environment_refs(repo: Path) -> dict[str, str | None]:
    integration, staging = load_branch_config(repo)

    def pick_branch(name: str) -> str | None:
        if ref_exists(repo, f"origin/{name}"):
            return f"origin/{name}"
        if ref_exists(repo, name):
            return name
        return None

    _, rc_out = run_git(repo, ["tag", "--list", "v*-rc.*", "--sort=-v:refname"])
    rc_tags = [t.strip() for t in rc_out.splitlines() if t.strip()]

    _, all_tags_out = run_git(repo, ["tag", "--list", "v*", "--sort=-v:refname"])
    prod_tags = [
        t.strip()
        for t in all_tags_out.splitlines()
        if t.strip() and "-rc." not in t
    ]

    return {
        "Local": "HEAD" if ref_exists(repo, "HEAD") else None,
        "Dev": pick_branch(integration),
        "Staging": pick_branch(staging),
        "PreProd": rc_tags[0] if rc_tags else None,
        "Prod": prod_tags[0] if prod_tags else None,
    }


def build_query_regex(query: str) -> re.Pattern[str]:
    cleaned = query.strip().lstrip("#")
    if cleaned.isdigit():
        return re.compile(
            rf"(?:#{re.escape(cleaned)}\b|(?:feature|fix|chore|hotfix|refin|proto)/{re.escape(cleaned)}(?:-|\b))",
            re.IGNORECASE,
        )
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(cleaned)}(?![A-Za-z0-9])", re.IGNORECASE)


def find_matching_commits(repo: Path, query: str) -> list[dict[str, str]]:
    pattern = build_query_regex(query)
    code, out = run_git(
        repo,
        ["log", "--all", "--format=%H\t%h\t%ad\t%an\t%s", "--date=short"],
    )
    if code != 0 or not out:
        return []
    matches: list[dict[str, str]] = []
    for line in out.splitlines():
        parts = line.split("\t", 4)
        if len(parts) < 5:
            continue
        full_sha, short_sha, date, author, subject = parts
        if pattern.search(subject):
            matches.append(
                {
                    "sha": full_sha,
                    "shortSha": short_sha,
                    "date": date,
                    "author": author,
                    "subject": subject,
                }
            )
    return matches


def find_matching_branches(repo: Path, query: str) -> list[str]:
    pattern = build_query_regex(query)
    code, out = run_git(repo, ["branch", "-a", "--format=%(refname:short)"])
    if code != 0 or not out:
        return []
    return sorted({b.strip() for b in out.splitlines() if b.strip() and pattern.search(b)})


def is_ancestor(repo: Path, commit_sha: str, target_ref: str) -> bool:
    code, _ = run_git(repo, ["merge-base", "--is-ancestor", commit_sha, target_ref])
    return code == 0


def trace_issue(repo: Path, query: str) -> dict[str, object]:
    repo = repo.resolve()
    env_refs = resolve_environment_refs(repo)
    commits = find_matching_commits(repo, query)
    branches = find_matching_branches(repo, query)

    env_status: dict[str, dict[str, object]] = {}
    for env_name, ref in env_refs.items():
        if not ref:
            env_status[env_name] = {"ref": None, "present": False, "matchedCommits": 0}
            continue
        matched = [c["shortSha"] for c in commits if is_ancestor(repo, c["sha"], ref)]
        env_status[env_name] = {
            "ref": ref,
            "present": len(matched) > 0,
            "matchedCommits": len(matched),
            "commits": matched,
        }

    return {
        "query": query,
        "repo": str(repo),
        "branches": branches,
        "commits": commits,
        "environments": env_status,
    }


def format_report(data: dict[str, object]) -> str:
    lines = [
        f"Git Trace: {data['query']} ({data['repo']})",
        "",
        "Environment Matrix:",
    ]
    envs: dict[str, dict[str, object]] = data["environments"]  # type: ignore[assignment]
    for env_name in ("Local", "Dev", "Staging", "PreProd", "Prod"):
        info = envs[env_name]
        ref = info["ref"] or "(not configured)"
        status = "YES" if info["present"] else "NO"
        lines.append(
            f"  - {env_name:<8} | {status:<3} | ref: {ref} ({info['matchedCommits']} commit(s))"
        )

    branches: list[str] = data["branches"]  # type: ignore[assignment]
    lines.append("")
    lines.append(f"Matching Branches ({len(branches)}): {', '.join(branches) if branches else 'none'}")

    commits: list[dict[str, str]] = data["commits"]  # type: ignore[assignment]
    lines.append(f"Matching Commits ({len(commits)}):")
    for c in commits[:15]:
        lines.append(f"  - {c['shortSha']} ({c['date']}) {c['subject']}")
    if len(commits) > 15:
        lines.append(f"  ... (+{len(commits) - 15} more)")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Trace an issue ID across Git environments")
    parser.add_argument("query", help="Issue ID or story key (e.g. 46, #46, HU80)")
    parser.add_argument("--repo", default=".", help="Path to target Git repository")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")
    args = parser.parse_args()

    result = trace_issue(Path(args.repo), args.query)
    if args.as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(format_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
