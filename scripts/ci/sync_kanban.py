#!/usr/bin/env python3
"""GitLab CI event-driven Kanban board synchronizer (Python 3 stdlib only).

Supports two profiles via `KANBAN_PROFILE` (default: `app`):

1. `KANBAN_PROFILE=app` (deployed apps — Feature-Branch Promotion, `dev` + `main = Staging`):
   - Push `refin/<id>-*`                          -> Refin
   - Merge `refin/<id>-*` into `main`             -> ProtBacklog (if needs-prototype) else DevBacklog
   - Push `proto/<id>-*`                          -> Prototype
   - Merge `proto/<id>-*` into `main`             -> DevBacklog
   - Push `feature|fix|chore|hotfix/<id>-*`       -> Development
   - Merge `feature|fix|chore/<id>-*` into `dev`  -> QABacklog (+ any `Refs #<bug>` in commit msg)
   - Merge `feature|fix|chore/<id>-*` into `main` -> StagingBacklog (selective promotion from Done)
   - Tag `v*-rc*`                                 -> PreProdBacklog (promotes StagingValidated + hotfix refs)
   - Tag `v*` (final SemVer)                      -> Closed (promotes PreProdValidated + hotfix refs)

2. `KANBAN_PROFILE=toolkit` (single-branch `main` repos like ShuhariSpec):
   - Ready MR on `feature|fix|chore|hotfix/*`     -> QABacklog
   - Merge `feature|fix|chore/*` into `main`      -> StagingBacklog
   - Upstream (`refin/*`, `proto/*`) and release tags follow the same rules as `app`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


STAGE_ORDER: list[str] = [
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
]

STAGE_INDEX: dict[str, int] = {name: idx for idx, name in enumerate(STAGE_ORDER)}

BRANCH_PATTERN = re.compile(
    r"^(?P<prefix>refin|proto|feature|fix|chore|hotfix)/(?P<id>\d+)(?:-[a-zA-Z0-9._-]+)?$"
)
MERGE_BRANCH_PATTERN = re.compile(
    r"(?P<prefix>refin|proto|feature|fix|chore|hotfix)/(?P<id>\d+)(?:-[a-zA-Z0-9._-]+)?"
)
REFS_ISSUE_PATTERN = re.compile(r"(?i)\brefs\s+#(?P<id>\d+)\b")
HOTFIX_REF_PATTERN = re.compile(r"(?i)\bhotfix/(?P<id>\d+)(?:-[a-zA-Z0-9._-]+)?\b")
SEMVER_RC_PATTERN = re.compile(r"^v\d+\.\d+\.\d+-rc\.\d+$")
SEMVER_FINAL_PATTERN = re.compile(r"^v\d+\.\d+\.\d+$")


def parse_branch(branch: str) -> tuple[str, int] | None:
    """Extract (prefix, issue_iid) from a standardized branch name."""
    match = BRANCH_PATTERN.match((branch or "").strip())
    if not match:
        return None
    return match.group("prefix"), int(match.group("id"))


def extract_merged_branch(commit_message: str) -> tuple[str, int] | None:
    """Extract (prefix, issue_iid) from a GitLab merge commit message."""
    match = MERGE_BRANCH_PATTERN.search(commit_message or "")
    if not match:
        return None
    return match.group("prefix"), int(match.group("id"))


def extract_referenced_issues(commit_message: str) -> list[int]:
    """Extract unique issue IDs referenced via `Refs #<id>` in a commit message."""
    seen: list[int] = []
    for match in REFS_ISSUE_PATTERN.finditer(commit_message or ""):
        iid = int(match.group("id"))
        if iid not in seen:
            seen.append(iid)
    return seen


def extract_hotfix_issues(commit_message: str) -> list[int]:
    """Extract unique hotfix issue IDs referenced via `hotfix/<id>` in tag/commit messages."""
    seen: list[int] = []
    for match in HOTFIX_REF_PATTERN.finditer(commit_message or ""):
        iid = int(match.group("id"))
        if iid not in seen:
            seen.append(iid)
    return seen


def spec_needs_prototype(issue_id: int, repo_root: Path | None = None) -> bool:
    """Check if docs/specs/issue-<id>.md explicitly declares `needs-prototype: true`."""
    root = repo_root or Path.cwd()
    spec_file = root / "docs" / "specs" / f"issue-{issue_id}.md"
    if not spec_file.is_file():
        return False
    text = spec_file.read_text(encoding="utf-8", errors="ignore")
    return bool(re.search(r"(?im)^\s*needs-prototype\s*:\s*true\s*$", text))


def decide_actions(env: dict[str, str], repo_root: Path | None = None) -> list[dict[str, Any]]:
    """Determine one or more Kanban transitions from GitLab CI environment variables."""
    profile = (env.get("KANBAN_PROFILE") or "app").strip().lower()
    if profile not in ("app", "toolkit"):
        profile = "app"

    pipeline_source = env.get("CI_PIPELINE_SOURCE", "")
    commit_tag = (env.get("CI_COMMIT_TAG") or "").strip()
    commit_branch = (env.get("CI_COMMIT_BRANCH") or "").strip()
    default_branch = (env.get("CI_DEFAULT_BRANCH") or "main").strip()
    dev_branch = (env.get("KANBAN_DEV_BRANCH") or "dev").strip()
    mr_source_branch = (env.get("CI_MERGE_REQUEST_SOURCE_BRANCH_NAME") or "").strip()
    mr_title = (env.get("CI_MERGE_REQUEST_TITLE") or "").strip()
    commit_msg = (env.get("CI_COMMIT_MESSAGE") or "").strip()

    # 1. Tag events (PreProd / Prod release)
    if commit_tag:
        actions: list[dict[str, Any]] = []
        if SEMVER_RC_PATTERN.match(commit_tag):
            actions.append(
                {
                    "mode": "promote_stage",
                    "from_stage": "StagingValidated",
                    "target_stage": "PreProdBacklog",
                    "close": False,
                    "reason": f"Release candidate tag `{commit_tag}` pushed.",
                }
            )
            for hotfix_id in extract_hotfix_issues(commit_msg):
                actions.append(
                    {
                        "mode": "issue",
                        "issue_id": hotfix_id,
                        "target_stage": "PreProdBacklog",
                        "close": False,
                        "reason": f"Hotfix release candidate tag `{commit_tag}` pushed.",
                    }
                )
            return actions
        if SEMVER_FINAL_PATTERN.match(commit_tag):
            actions.append(
                {
                    "mode": "promote_stage",
                    "from_stage": "PreProdValidated",
                    "target_stage": "Closed",
                    "close": True,
                    "reason": f"Production release tag `{commit_tag}` published.",
                }
            )
            for hotfix_id in extract_hotfix_issues(commit_msg):
                actions.append(
                    {
                        "mode": "issue",
                        "issue_id": hotfix_id,
                        "target_stage": "Closed",
                        "close": True,
                        "reason": f"Hotfix production release tag `{commit_tag}` published.",
                    }
                )
            return actions
        return []

    # 2. Merge Request pipeline (only transitions in `toolkit` single-branch profile)
    if pipeline_source == "merge_request_event" and mr_source_branch:
        if profile != "toolkit":
            return []
        parsed = parse_branch(mr_source_branch)
        if not parsed:
            return []
        prefix, issue_id = parsed
        is_draft = mr_title.lower().startswith(("draft:", "wip:"))
        if prefix in ("feature", "fix", "chore", "hotfix") and not is_draft:
            return [
                {
                    "mode": "issue",
                    "issue_id": issue_id,
                    "target_stage": "QABacklog",
                    "close": False,
                    "reason": f"Ready MR opened from `{mr_source_branch}` (toolkit profile).",
                }
            ]
        return []

    # 3. Merge into `dev` integration branch (`app` profile -> QABacklog)
    if profile == "app" and commit_branch == dev_branch:
        merged = extract_merged_branch(commit_msg)
        actions = []
        handled_ids: set[int] = set()
        if merged:
            prefix, issue_id = merged
            if prefix in ("feature", "fix", "chore"):
                handled_ids.add(issue_id)
                actions.append(
                    {
                        "mode": "issue",
                        "issue_id": issue_id,
                        "target_stage": "QABacklog",
                        "close": False,
                        "reason": f"Branch `{prefix}/{issue_id}` integrated into `{dev_branch}` for QA.",
                    }
                )
        for ref_id in extract_referenced_issues(commit_msg):
            if ref_id not in handled_ids:
                handled_ids.add(ref_id)
                actions.append(
                    {
                        "mode": "issue",
                        "issue_id": ref_id,
                        "target_stage": "QABacklog",
                        "close": False,
                        "reason": f"Referenced issue `#{ref_id}` integrated into `{dev_branch}` for QA retest.",
                    }
                )
        return actions

    # 4. Merge into default branch (`main`)
    if commit_branch == default_branch:
        merged = extract_merged_branch(commit_msg)
        if not merged:
            return []
        prefix, issue_id = merged
        if prefix == "refin":
            next_stage = "ProtBacklog" if spec_needs_prototype(issue_id, repo_root) else "DevBacklog"
            return [
                {
                    "mode": "issue",
                    "issue_id": issue_id,
                    "target_stage": next_stage,
                    "close": False,
                    "reason": f"Refinement branch `refin/{issue_id}` merged into `{default_branch}`.",
                }
            ]
        if prefix == "proto":
            return [
                {
                    "mode": "issue",
                    "issue_id": issue_id,
                    "target_stage": "DevBacklog",
                    "close": False,
                    "reason": f"Prototype branch `proto/{issue_id}` merged into `{default_branch}`.",
                }
            ]
        if prefix in ("feature", "fix", "chore"):
            return [
                {
                    "mode": "issue",
                    "issue_id": issue_id,
                    "target_stage": "StagingBacklog",
                    "close": False,
                    "reason": f"Implementation branch `{prefix}/{issue_id}` promoted into `{default_branch}`.",
                }
            ]
        return []

    # 5. Feature / Refin / Proto / Hotfix branch push
    if commit_branch:
        parsed = parse_branch(commit_branch)
        if not parsed:
            return []
        prefix, issue_id = parsed
        stage_by_prefix = {
            "refin": "Refin",
            "proto": "Prototype",
            "feature": "Development",
            "fix": "Development",
            "chore": "Development",
            "hotfix": "Development",
        }
        return [
            {
                "mode": "issue",
                "issue_id": issue_id,
                "target_stage": stage_by_prefix[prefix],
                "close": False,
                "reason": f"Branch `{commit_branch}` pushed.",
            }
        ]

    return []


def decide_action(env: dict[str, str], repo_root: Path | None = None) -> dict[str, Any] | None:
    """Backward-compatible wrapper returning the first matched action or None."""
    actions = decide_actions(env, repo_root=repo_root)
    return actions[0] if actions else None


def api_request(
    api_base: str,
    token: str,
    path: str,
    method: str = "GET",
    data: dict[str, Any] | None = None,
) -> Any:
    url = f"{api_base.rstrip('/')}/{path.lstrip('/')}"
    encoded = urlencode(data).encode("utf-8") if data else None
    req = Request(url, data=encoded, method=method)
    req.add_header("PRIVATE-TOKEN", token)
    if encoded is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"GitLab API {method} {path} failed ({exc.code}): {body}") from exc


def compute_next_labels(current_labels: list[str], target_stage: str, close: bool = False) -> list[str] | None:
    """Return updated label list enforcing monotonic forward progression, or None if no change."""
    current_stages = [lbl for lbl in current_labels if lbl in STAGE_INDEX]
    current_idx = max((STAGE_INDEX[s] for s in current_stages), default=-1)

    if not close:
        target_idx = STAGE_INDEX[target_stage]
        if current_idx >= target_idx:
            return None
        kept = [lbl for lbl in current_labels if lbl not in STAGE_INDEX]
        kept.append(target_stage)
        return kept

    # Closing: strip all stage labels
    return [lbl for lbl in current_labels if lbl not in STAGE_INDEX]


def fetch_open_merge_requests(
    api_base: str,
    project_id: str,
    token: str,
    issue_iid: int,
) -> list[dict[str, Any]]:
    """Return any currently opened Merge Requests linked to `issue_iid`."""
    try:
        mrs = (
            api_request(
                api_base,
                token,
                f"projects/{project_id}/issues/{issue_iid}/related_merge_requests",
            )
            or []
        )
    except RuntimeError as exc:
        print(f"  [warn] Could not check related MRs for #{issue_iid}: {exc}", file=sys.stderr)
        return []
    return [mr for mr in mrs if mr.get("state") == "opened"]


def filter_promotable_issues(
    issues: list[dict[str, Any]],
    open_mrs_by_iid: dict[int, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], list[dict[str, Any]]]]]:
    """Split candidate release issues into promotable vs blocked by open/unmerged MRs."""
    promotable: list[dict[str, Any]] = []
    blocked: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for issue in issues:
        iid = issue["iid"]
        open_mrs = [mr for mr in open_mrs_by_iid.get(iid, []) if mr.get("state") == "opened"]
        if open_mrs:
            blocked.append((issue, open_mrs))
        else:
            promotable.append(issue)
    return promotable, blocked


def apply_transition(
    api_base: str,
    project_id: str,
    token: str,
    issue: dict[str, Any],
    target_stage: str,
    reason: str,
    close: bool = False,
    dry_run: bool = False,
) -> bool:
    iid = issue["iid"]
    new_labels = compute_next_labels(issue.get("labels") or [], target_stage, close=close)
    if new_labels is None:
        print(f"  [skip] #{iid} is already at or past '{target_stage}'.")
        return False

    if dry_run:
        print(f"  [dry-run] Would move #{iid} -> '{target_stage}' (close={close}) | {reason}")
        return True

    payload: dict[str, Any] = {"labels": ",".join(new_labels)}
    if close:
        payload["state_event"] = "close"

    api_request(api_base, token, f"projects/{project_id}/issues/{iid}", method="PUT", data=payload)
    api_request(
        api_base,
        token,
        f"projects/{project_id}/issues/{iid}/notes",
        method="POST",
        data={"body": f"[CI] Moved to `{target_stage}`. {reason}"},
    )
    print(f"  [ok] Moved #{iid} -> '{target_stage}' (close={close})")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync GitLab Kanban board from Git/CI events.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned actions without calling GitLab API.")
    args = parser.parse_args()

    actions = decide_actions(dict(os.environ))
    if not actions:
        print("No Kanban transition matched this Git/CI event.")
        return 0

    api_base = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    project_id = os.environ.get("CI_PROJECT_ID") or os.environ.get("GITLAB_PROJECT_ID")
    token = os.environ.get("KANBAN_BOT_TOKEN") or os.environ.get("GITLAB_TOKEN")

    if args.dry_run:
        print(f"[dry-run] Planned actions: {json.dumps(actions)}")
        return 0

    if not project_id or not token:
        print("ERROR: CI_PROJECT_ID and KANBAN_BOT_TOKEN (or GITLAB_TOKEN) must be configured.", file=sys.stderr)
        return 1

    for action in actions:
        if action["mode"] == "issue":
            issue = api_request(api_base, token, f"projects/{project_id}/issues/{action['issue_id']}")
            if issue.get("state") == "closed":
                print(f"  [skip] #{action['issue_id']} is already closed.")
                continue
            apply_transition(
                api_base,
                project_id,
                token,
                issue,
                action["target_stage"],
                action["reason"],
                close=bool(action.get("close", False)),
            )
        elif action["mode"] == "promote_stage":
            issues = (
                api_request(
                    api_base,
                    token,
                    f"projects/{project_id}/issues?state=opened&labels={action['from_stage']}&per_page=100",
                )
                or []
            )
            open_mrs_by_iid = {
                issue["iid"]: fetch_open_merge_requests(api_base, project_id, token, issue["iid"])
                for issue in issues
            }
            promotable, blocked = filter_promotable_issues(issues, open_mrs_by_iid)
            for issue, open_mrs in blocked:
                mr_refs = ", ".join(f"!{mr.get('iid')}" for mr in open_mrs)
                print(
                    f"  [skip/guard] #{issue['iid']} still has open MR(s) ({mr_refs}) — "
                    f"refusing to promote to '{action['target_stage']}' (close={bool(action.get('close', False))})."
                )
            for issue in promotable:
                apply_transition(
                    api_base,
                    project_id,
                    token,
                    issue,
                    action["target_stage"],
                    action["reason"],
                    close=bool(action.get("close", False)),
                )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
