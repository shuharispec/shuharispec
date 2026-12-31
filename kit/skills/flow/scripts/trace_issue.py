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


RELEASE_METADATA_RE = re.compile(
    r"^(?:chore\(release\)\s*:|release\s+v\d+\.\d+\.\d+)",
    re.IGNORECASE,
)


def is_release_metadata_commit(subject: str) -> bool:
    """Return True for release version-bump / tag metadata commits that only reference issues."""
    return bool(RELEASE_METADATA_RE.match((subject or "").strip()))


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
    delivery_commits = [c for c in commits if not is_release_metadata_commit(c["subject"])]
    metadata_commits = [c for c in commits if is_release_metadata_commit(c["subject"])]
    branches = find_matching_branches(repo, query)

    env_status: dict[str, dict[str, object]] = {}
    for env_name, ref in env_refs.items():
        if not ref:
            env_status[env_name] = {"ref": None, "present": False, "matchedCommits": 0}
            continue
        matched = [c["shortSha"] for c in delivery_commits if is_ancestor(repo, c["sha"], ref)]
        env_status[env_name] = {
            "ref": ref,
            "present": len(matched) > 0,
            "matchedCommits": len(matched),
            "commits": matched,
        }

    staging_ref = env_refs.get("Staging")
    unmerged_delivery = (
        [c["shortSha"] for c in delivery_commits if not is_ancestor(repo, c["sha"], staging_ref)]
        if staging_ref
        else []
    )

    return {
        "query": query,
        "repo": str(repo),
        "branches": branches,
        "commits": commits,
        "deliveryCommits": delivery_commits,
        "metadataCommits": metadata_commits,
        "unmergedDeliveryCommits": unmerged_delivery,
        "environments": env_status,
    }


def verify_merged_into(repo: Path, query: str, target_ref: str) -> dict[str, object]:
    """Verify that delivery commits for `query` exist and are all ancestors of `target_ref`."""
    repo = repo.resolve()
    if not ref_exists(repo, target_ref):
        return {
            "ok": False,
            "query": query,
            "targetRef": target_ref,
            "mergedCommits": [],
            "unmergedCommits": [],
            "metadataCommits": [],
            "reason": f"Target Git ref '{target_ref}' does not exist in {repo}.",
        }

    commits = find_matching_commits(repo, query)
    delivery_commits = [c for c in commits if not is_release_metadata_commit(c["subject"])]
    metadata_commits = [c["shortSha"] for c in commits if is_release_metadata_commit(c["subject"])]

    if not delivery_commits:
        return {
            "ok": False,
            "query": query,
            "targetRef": target_ref,
            "mergedCommits": [],
            "unmergedCommits": [],
            "metadataCommits": metadata_commits,
            "reason": (
                f"No delivery commits found for '{query}' (excluding {len(metadata_commits)} "
                f"release metadata commit(s))."
            ),
        }

    merged = [c["shortSha"] for c in delivery_commits if is_ancestor(repo, c["sha"], target_ref)]
    unmerged = [c["shortSha"] for c in delivery_commits if not is_ancestor(repo, c["sha"], target_ref)]
    ok = len(merged) > 0 and len(unmerged) == 0
    if ok:
        reason = f"All {len(merged)} delivery commit(s) for '{query}' are ancestors of '{target_ref}'."
    elif len(merged) == 0:
        reason = (
            f"None of the {len(delivery_commits)} delivery commit(s) for '{query}' "
            f"are merged into '{target_ref}' (unmerged: {', '.join(unmerged)})."
        )
    else:
        reason = (
            f"{len(unmerged)} delivery commit(s) for '{query}' are still NOT merged into "
            f"'{target_ref}': {', '.join(unmerged)}."
        )

    return {
        "ok": ok,
        "query": query,
        "targetRef": target_ref,
        "mergedCommits": merged,
        "unmergedCommits": unmerged,
        "metadataCommits": metadata_commits,
        "reason": reason,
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

    delivery_commits: list[dict[str, str]] = data.get("deliveryCommits", data["commits"])  # type: ignore[assignment]
    metadata_commits: list[dict[str, str]] = data.get("metadataCommits", [])  # type: ignore[assignment]
    unmerged: list[str] = data.get("unmergedDeliveryCommits", [])  # type: ignore[assignment]
    lines.append(f"Delivery Commits ({len(delivery_commits)}):")
    for c in delivery_commits[:15]:
        lines.append(f"  - {c['shortSha']} ({c['date']}) {c['subject']}")
    if len(delivery_commits) > 15:
        lines.append(f"  ... (+{len(delivery_commits) - 15} more)")
    if unmerged:
        lines.append(f"WARNING — Unmerged Delivery Commits (not in Staging): {', '.join(unmerged)}")
    if metadata_commits:
        lines.append(f"Excluded Release Metadata Commits ({len(metadata_commits)}):")
        for c in metadata_commits[:10]:
            lines.append(f"  - {c['shortSha']} ({c['date']}) {c['subject']}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Trace an issue ID across Git environments")
    parser.add_argument("query", help="Issue ID or story key (e.g. 46, #46, HU80)")
    parser.add_argument("--repo", default=".", help="Path to target Git repository")
    parser.add_argument(
        "--verify-merged",
        metavar="REF",
        help="Exit non-zero unless delivery commits for query exist and are all ancestors of REF (e.g. origin/main).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")
    args = parser.parse_args()

    if args.verify_merged:
        res = verify_merged_into(Path(args.repo), args.query, args.verify_merged)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            prefix = "PASS" if res["ok"] else "FAIL"
            print(f"[{prefix}] {res['reason']}")
        return 0 if res["ok"] else 1

    result = trace_issue(Path(args.repo), args.query)
    if args.as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(format_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
