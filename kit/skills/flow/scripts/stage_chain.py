#!/usr/bin/env python3
"""Role-gated direct stage chaining planner and gatekeeper (Python 3 stdlib only).

Determines whether the acting user may invoke a downstream ShuhariSpec stage command
directly from an earlier Kanban stage, validating:
1. Fail-closed actor & role resolution via public `.agents/team-map.json` (zero PII).
2. Canonical Stage -> Responsible Roles ownership across all intermediate stages.
3. Conditional Prototype bypass (`needs-prototype: false` omits ProtBacklog/Prototype).
4. Chain-Safe deliverable checks (refuses to skip missing code or missing prototypes).
5. Non-skippable guardrails (`/estimates`, `/verify`, `/refin sync`, KPI anchor stamps,
   5-Phase Prod Safety Check, and consolidated `1 OK Gate`).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


STAGES: list[str] = [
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
]

STAGE_INDEX: dict[str, int] = {name: idx for idx, name in enumerate(STAGES)}

STAGE_REQUIRED_ROLES: dict[str, list[str]] = {
    "Open": ["Business", "PO"],
    "RefinBacklog": ["Business", "PO"],
    "Refin": ["PO", "TechLead"],
    "ProtBacklog": ["UX"],
    "Prototype": ["UX"],
    "DevBacklog": ["Dev"],
    "Development": ["Dev"],
    "QABacklog": ["QA"],
    "QA": ["QA"],
    "Done": ["QA"],
    "StagingBacklog": ["DevOps"],
    "StagingValidation": ["PO", "Business"],
    "StagingValidated": ["PO", "Business"],
    "PreProdBacklog": ["DevOps"],
    "PreProdValidation": ["PO", "Business"],
    "PreProdValidated": ["PO", "Business"],
    "Closed": ["DevOps"],
}

COMMAND_TO_STAGE: dict[str, str] = {
    "idea": "Open",
    "idea start": "Open",
    "idea capture": "RefinBacklog",
    "refin": "Refin",
    "refin start": "Refin",
    "proto": "Prototype",
    "proto start": "Prototype",
    "proto build": "Prototype",
    "dev": "Development",
    "dev start": "Development",
    "qa": "QA",
    "qa start": "QA",
    "release staging": "StagingBacklog",
    "release validate staging": "StagingValidation",
    "release rc": "PreProdBacklog",
    "release validate preprod": "PreProdValidation",
    "release prod": "Closed",
}

KPI_ANCHOR_STAGES = {"Refin", "Done"}

NEEDS_PROTO_LINE_RE = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?needs[- ]prototype\s*:?(?:\*\*)?\s*:?\s*`?(true|false)`?\b"
)


def parse_needs_prototype_from_markdown(text: str) -> bool | None:
    """Parse explicit line-level `Needs Prototype: true|false` metadata, ignoring inline prose."""
    match = NEEDS_PROTO_LINE_RE.search(text or "")
    if not match:
        return None
    return match.group(1).lower() == "true"


def _load_team_map_module(repo_root: Path):
    candidates = [
        repo_root / "kit" / "scripts" / "generate_team_map.py",
        repo_root / ".agents" / "scripts" / "generate_team_map.py",
        Path(__file__).resolve().parents[3] / "scripts" / "generate_team_map.py",
    ]
    for path in candidates:
        if path.is_file():
            spec = importlib.util.spec_from_file_location("shuharispec_team_map", path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    return None


def _detect_origin_host_fallback(repo_root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    m = re.search(r"(?:https?://|ssh://[^@]+@|[^@]+@)([^/:]+)", proc.stdout.strip())
    return m.group(1).lower() if m else None


def _detect_glab_handle_fallback(repo_root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["glab", "auth", "status"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = f"{proc.stdout}\n{proc.stderr}"
    matches = re.findall(r"Logged in to\s+([^\s]+)\s+as\s+([^\s(]+)", output, flags=re.IGNORECASE)
    if not matches:
        return None
    origin_host = _detect_origin_host_fallback(repo_root)
    if origin_host:
        for host, username in matches:
            if host.lower() == origin_host:
                return username
    return matches[0][1]


def _detect_git_user_name_fallback(repo_root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "config", "user.name"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    val = proc.stdout.strip()
    return val if proc.returncode == 0 and val else None


def _load_public_team_map(repo_root: Path, gtm: Any | None) -> dict[str, Any]:
    if gtm is not None:
        return gtm.load_team_map(repo_root, include_local=False)
    map_path = repo_root / ".agents" / "team-map.json"
    return json.loads(map_path.read_text(encoding="utf-8"))


def _resolve_actor_safe(
    repo_root: Path,
    gtm: Any | None,
    *,
    user_override: str | None = None,
    glab_handle: str | None = None,
    git_user_name: str | None = None,
) -> dict[str, Any]:
    if gtm is not None:
        return gtm.resolve_actor(
            repo_root,
            user_override=user_override,
            glab_handle=glab_handle,
            git_user_name=git_user_name,
        )

    map_path = repo_root / ".agents" / "team-map.json"
    if not map_path.is_file():
        return {
            "found": False,
            "resolved": False,
            "source": None,
            "actor": None,
            "error": "Missing .agents/team-map.json. Run `/team init` to configure team roles before using stage chaining.",
        }

    try:
        public_data = json.loads(map_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "found": False,
            "resolved": False,
            "source": None,
            "actor": None,
            "error": f"Invalid .agents/team-map.json: {exc}",
        }

    active_users = [u for u in (public_data.get("users") or []) if u.get("active", True)]

    def _public_actor(user: dict[str, Any], source: str) -> dict[str, Any]:
        return {
            "found": True,
            "resolved": True,
            "source": source,
            "actor": {
                "id": user["id"],
                "name": user["name"],
                "kind": user.get("kind", "internal"),
                "roles": list(user.get("roles") or []),
                "handles": dict(user.get("handles") or {}),
            },
            "error": None,
        }

    if user_override:
        needle = user_override.strip().lstrip("@").lower()
        for u in active_users:
            gh = str((u.get("handles") or {}).get("gitlab") or "").strip().lstrip("@").lower()
            if u["id"].lower() == needle or u["name"].lower() == needle or (gh and gh == needle):
                return _public_actor(u, "override")
        return {
            "found": True,
            "resolved": False,
            "source": "override",
            "actor": None,
            "error": f"User '{user_override}' not found among active users in .agents/team-map.json.",
        }

    handle = (glab_handle if glab_handle is not None else _detect_glab_handle_fallback(repo_root)) or ""
    handle_norm = handle.strip().lstrip("@").lower()
    if handle_norm:
        for u in active_users:
            gh = str((u.get("handles") or {}).get("gitlab") or "").strip().lstrip("@").lower()
            if gh and gh == handle_norm:
                return _public_actor(u, "glab")

    git_name = (git_user_name if git_user_name is not None else _detect_git_user_name_fallback(repo_root)) or ""
    git_norm = git_name.strip().lower()
    if git_norm:
        for u in active_users:
            if u["name"].strip().lower() == git_norm or u["id"].strip().lower() == git_norm:
                return _public_actor(u, "git")

    return {
        "found": True,
        "resolved": False,
        "source": None,
        "actor": None,
        "error": (
            f"Could not match current user (glab='{handle_norm or 'unknown'}', "
            f"git='{git_name or 'unknown'}') to any active user in .agents/team-map.json. "
            "Pass --user <id> or register the handle in .agents/team-map.json."
        ),
    }


def resolve_target_stage(target_cmd: str) -> str:
    raw = (target_cmd or "").strip()
    if raw in STAGE_INDEX:
        return raw
    norm = re.sub(r"\s+", " ", raw.lstrip("/").lower()).strip()
    if norm in COMMAND_TO_STAGE:
        return COMMAND_TO_STAGE[norm]
    for stage in STAGES:
        if stage.lower() == norm:
            return stage
    raise ValueError(
        f"Unknown target stage or command {target_cmd!r}. "
        f"Expected a stage name or command such as 'dev start', 'qa start', 'proto build', or 'release staging'."
    )


def detect_profile(repo_root: Path, profile_override: str | None = None) -> str:
    if profile_override in ("app", "toolkit"):
        return profile_override
    cfg_path = repo_root / ".agents" / "project-config.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            prof = str(data.get("profile") or "").strip().lower()
            if prof in ("app", "toolkit"):
                return prof
        except (OSError, json.JSONDecodeError):
            pass
    return "app"


def detect_needs_prototype(repo_root: Path, issue_id: int | None) -> bool:
    if not issue_id:
        return False
    spec_path = repo_root / "docs" / "specs" / f"issue-{issue_id}.md"
    if not spec_path.is_file():
        return False
    text = spec_path.read_text(encoding="utf-8", errors="ignore")
    return parse_needs_prototype_from_markdown(text) is True


def detect_has_prototype(repo_root: Path, issue_id: int | None) -> bool:
    if not issue_id:
        return False
    proto_dir = repo_root / "docs" / "prototypes" / f"issue-{issue_id}"
    return proto_dir.is_dir() and any(proto_dir.iterdir())


def detect_has_branch_commits(repo_root: Path, issue_id: int | None) -> bool:
    if not issue_id:
        return False
    try:
        proc = subprocess.run(
            ["git", "branch", "-a", "--list", f"*{issue_id}*"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                name = line.strip().lstrip("* ").replace("remotes/origin/", "")
                if re.match(rf"^(?:feature|fix|chore|hotfix)/{issue_id}(?:-|$)", name):
                    return True
        log_proc = subprocess.run(
            ["git", "log", "--all", "--oneline", "--grep", f"#{issue_id}", "-n", "1"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        return log_proc.returncode == 0 and bool(log_proc.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return False


def detect_merged_into_staging(repo_root: Path, issue_id: int | None) -> bool | None:
    """Return True if a delivery commit for issue_id is in main/origin/main, False if not, None if not a Git repo."""
    if not issue_id or not (repo_root / ".git").exists():
        return None
    staging_ref = None
    for candidate in ("origin/main", "main"):
        try:
            chk = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", candidate],
                cwd=repo_root,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if chk.returncode == 0:
                staging_ref = candidate
                break
        except (OSError, subprocess.SubprocessError):
            return None
    if not staging_ref:
        return None

    issue_re = re.compile(
        rf"(?:#{issue_id}\b|(?:feature|fix|chore|hotfix)/{issue_id}(?:-|\b))",
        re.IGNORECASE,
    )
    release_meta_re = re.compile(r"^(?:chore\(release\)\s*:|release\s+v\d+\.\d+\.\d+)", re.IGNORECASE)
    try:
        proc = subprocess.run(
            ["git", "log", staging_ref, "--format=%s"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if proc.returncode != 0:
            return None
        for subject in proc.stdout.splitlines():
            s = subject.strip()
            if release_meta_re.match(s):
                continue
            if issue_re.search(s):
                return True
        return False
    except (OSError, subprocess.SubprocessError):
        return None


def _parse_bool_flag(value: str | None) -> bool | None:
    if value is None:
        return None
    val = value.strip().lower()
    if val in ("true", "1", "yes"):
        return True
    if val in ("false", "0", "no"):
        return False
    raise ValueError(f"Invalid boolean flag value {value!r}; expected true|false.")


def _fetch_issue_from_glab(repo_root: Path, issue_id: int) -> tuple[str | None, bool | None]:
    try:
        proc = subprocess.run(
            ["glab", "issue", "view", str(issue_id), "--output", "json"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if proc.returncode != 0:
            return None, None
        data = json.loads(proc.stdout)
        labels = [str(l) for l in (data.get("labels") or [])]
        stage = next((s for s in STAGES if s in labels), None)
        if stage is None and data.get("state") == "closed":
            stage = "Closed"
        desc = str(data.get("description") or "")
        needs_proto = parse_needs_prototype_from_markdown(desc)
        return stage, needs_proto
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None, None


def evaluate_chain(
    repo_root: Path,
    target_cmd: str,
    *,
    issue_id: int | None = None,
    current_stage: str | None = None,
    user_override: str | None = None,
    profile_override: str | None = None,
    needs_prototype: bool | None = None,
    has_prototype: bool | None = None,
    has_branch_commits: bool | None = None,
    tests_passed: bool | None = None,
    qa_approved: bool | None = None,
    staging_validated: bool | None = None,
    preprod_validated: bool | None = None,
    merged_into_main: bool | None = None,
    glab_handle: str | None = None,
    git_user_name: str | None = None,
) -> dict[str, Any]:
    """Evaluate role ownership, Chain-Safe deliverables, and execution plan for stage chaining."""
    target_stage = resolve_target_stage(target_cmd)
    profile = detect_profile(repo_root, profile_override)

    glab_stage: str | None = None
    glab_needs_proto: bool | None = None
    if issue_id and (current_stage is None or needs_prototype is None):
        glab_stage, glab_needs_proto = _fetch_issue_from_glab(repo_root, issue_id)

    cur_stage = current_stage or glab_stage
    if not cur_stage or cur_stage not in STAGE_INDEX:
        raise ValueError(
            f"Valid --current-stage is required (got {cur_stage!r}). "
            f"Must be one of: {', '.join(STAGES)}."
        )

    cur_idx = STAGE_INDEX[cur_stage]
    tgt_idx = STAGE_INDEX[target_stage]

    if cur_idx > tgt_idx:
        return {
            "allowed": False,
            "chainingNeeded": False,
            "reason": "backward_transition_blocked",
            "profile": profile,
            "currentStage": cur_stage,
            "targetStage": target_stage,
            "actor": None,
            "intermediateStages": [],
            "missingRoles": [],
            "responsibleContacts": {},
            "pauseStage": None,
            "blockers": [
                f"Direct stage chaining is forward-only (`{cur_stage}` -> `{target_stage}` is backward). "
                "Use `/qa reject` or `/release validate` for backward defect flows."
            ],
            "requiredGuards": [],
            "kpiAnchorStamps": [],
            "upstreamCollapsed": False,
            "chainPlan": [],
            "auditNoteDraft": "",
        }

    if cur_idx == tgt_idx:
        return {
            "allowed": True,
            "chainingNeeded": False,
            "reason": "already_at_target_stage",
            "profile": profile,
            "currentStage": cur_stage,
            "targetStage": target_stage,
            "actor": None,
            "intermediateStages": [],
            "missingRoles": [],
            "responsibleContacts": {},
            "pauseStage": None,
            "blockers": [],
            "requiredGuards": [],
            "kpiAnchorStamps": [target_stage] if target_stage != "Closed" else [],
            "upstreamCollapsed": False,
            "chainPlan": [],
            "auditNoteDraft": "",
        }

    # Resolve team-map & acting user (fail-closed if .agents/team-map.json is missing)
    gtm = _load_team_map_module(repo_root)
    actor_res = _resolve_actor_safe(
        repo_root,
        gtm,
        user_override=user_override,
        glab_handle=glab_handle,
        git_user_name=git_user_name,
    )
    if not actor_res["found"] or not actor_res["resolved"]:
        return {
            "allowed": False,
            "chainingNeeded": True,
            "reason": "team_map_missing" if not actor_res["found"] else "actor_unresolved",
            "profile": profile,
            "currentStage": cur_stage,
            "targetStage": target_stage,
            "actor": None,
            "intermediateStages": [],
            "missingRoles": [],
            "responsibleContacts": {},
            "pauseStage": None,
            "blockers": [actor_res["error"]],
            "requiredGuards": [],
            "kpiAnchorStamps": [],
            "upstreamCollapsed": False,
            "chainPlan": [],
            "auditNoteDraft": "",
        }

    actor = actor_res["actor"]
    actor_roles = set(actor.get("roles") or [])
    public_team = _load_public_team_map(repo_root, gtm)
    active_users = [u for u in public_team.get("users", []) if u.get("active", True)]

    use_proto = (
        needs_prototype
        if needs_prototype is not None
        else (glab_needs_proto if glab_needs_proto is not None else detect_needs_prototype(repo_root, issue_id))
    )
    proto_ready = has_prototype if has_prototype is not None else detect_has_prototype(repo_root, issue_id)
    commits_ready = (
        has_branch_commits if has_branch_commits is not None else detect_has_branch_commits(repo_root, issue_id)
    )

    raw_path = STAGES[cur_idx : tgt_idx + 1]
    effective_stages: list[str] = []
    skipped_stages: list[str] = []
    for st in raw_path:
        if st in ("ProtBacklog", "Prototype") and not use_proto and target_stage not in ("ProtBacklog", "Prototype"):
            skipped_stages.append(st)
            continue
        effective_stages.append(st)

    # Stages whose ownership is checked: current stage through target stage
    stage_ownership: list[dict[str, Any]] = []
    missing_roles_ordered: list[str] = []
    responsible_contacts: dict[str, list[dict[str, Any]]] = {}

    for st in effective_stages:
        req_roles = STAGE_REQUIRED_ROLES[st]
        satisfied = bool(actor_roles.intersection(req_roles))
        stage_ownership.append(
            {
                "stage": st,
                "requiredRoles": req_roles,
                "satisfied": satisfied,
            }
        )
        if not satisfied:
            missing_label = " or ".join(req_roles)
            if missing_label not in missing_roles_ordered:
                missing_roles_ordered.append(missing_label)
            for role_name in req_roles:
                if role_name not in responsible_contacts:
                    responsible_contacts[role_name] = [
                        {
                            "id": u["id"],
                            "name": u["name"],
                            "roles": list(u.get("roles") or []),
                            "handles": dict(u.get("handles") or {}),
                        }
                        for u in active_users
                        if role_name in (u.get("roles") or [])
                    ]

    if missing_roles_ordered:
        return {
            "allowed": False,
            "chainingNeeded": True,
            "reason": "missing_role_ownership",
            "profile": profile,
            "currentStage": cur_stage,
            "targetStage": target_stage,
            "actor": actor,
            "actorSource": actor_res["source"],
            "intermediateStages": effective_stages,
            "skippedStages": skipped_stages,
            "stageOwnership": stage_ownership,
            "missingRoles": missing_roles_ordered,
            "responsibleContacts": responsible_contacts,
            "pauseStage": None,
            "blockers": [
                f"Actor `{actor['id']}` (roles: {sorted(actor_roles)}) lacks required role(s) "
                f"{missing_roles_ordered} to chain `{cur_stage}` -> `{target_stage}`."
            ],
            "requiredGuards": [],
            "kpiAnchorStamps": [],
            "upstreamCollapsed": False,
            "chainPlan": [],
            "auditNoteDraft": "",
        }

    # Chain-Safe deliverable checks
    blockers: list[str] = []
    pause_stage: str | None = None

    def crossed(stage_name: str) -> bool:
        return stage_name in effective_stages and stage_name != target_stage

    if use_proto and not proto_ready and cur_idx <= STAGE_INDEX["Prototype"] < tgt_idx:
        pause_stage = "Prototype"
        blockers.append(
            "Issue declares `needs-prototype: true` and no validated prototype was found. "
            "Pause at `Prototype` and run `/proto build` (or flip `needs-prototype: false` with UX confirmation)."
        )

    if (crossed("Development") or crossed("QABacklog")) and not commits_ready:
        pause_stage = pause_stage or "Development"
        blockers.append(
            "No delivery branch (`feature|fix|chore/<id>-*`) or issue commits found yet. "
            "Chain-Safe paused at `Development`: run `/dev start` to implement before entering QA."
        )

    if tests_passed is False and (crossed("Development") or tgt_idx >= STAGE_INDEX["QABacklog"]):
        pause_stage = pause_stage or "Development"
        blockers.append("`/verify` (build/tests) failed in Local. Fix failures before promoting out of `Development`.")

    if qa_approved is False and tgt_idx > STAGE_INDEX["Done"]:
        pause_stage = pause_stage or "QA"
        blockers.append("QA validation in `Dev` has not passed (`qa_approved=false`). Complete `/qa check` first.")

    if staging_validated is False and tgt_idx > STAGE_INDEX["StagingValidated"]:
        pause_stage = pause_stage or "StagingValidation"
        blockers.append("Staging homologation has not passed (`staging_validated=false`).")

    if preprod_validated is False and tgt_idx > STAGE_INDEX["PreProdValidated"]:
        pause_stage = pause_stage or "PreProdValidation"
        blockers.append("PreProd homologation has not passed (`preprod_validated=false`).")

    if tgt_idx > STAGE_INDEX["StagingBacklog"]:
        is_merged = (
            merged_into_main
            if merged_into_main is not None
            else detect_merged_into_staging(repo_root, issue_id)
        )
        if is_merged is False:
            pause_stage = pause_stage or "StagingBacklog"
            blockers.append(
                f"No merged delivery commit for #{issue_id or '<id>'} found in staging (`main`/`origin/main`, "
                "excluding `chore(release):` commits). Verify MR reached `state == 'merged'` before releasing."
            )

    # Required non-skippable guardrails & ordered chain plan
    required_guards: list[str] = []
    chain_plan: list[dict[str, str]] = []
    upstream_collapsed = cur_idx <= STAGE_INDEX["Refin"] and tgt_idx >= STAGE_INDEX["ProtBacklog"]

    if cur_idx <= STAGE_INDEX["Refin"] and tgt_idx > STAGE_INDEX["Refin"]:
        required_guards.append("/refin check + /estimates baseline lock (sp_baseline in docs/metrics/estimates.jsonl)")
        chain_plan.append(
            {
                "step": "refin",
                "action": "Run `/refin check` and lock `sp_baseline` via `estimate_sp.py score --event baseline`."
                + (" Smart Upstream Collapse: skip ephemeral `refin/*` MR." if upstream_collapsed else ""),
            }
        )

    if "Prototype" in effective_stages and cur_idx < STAGE_INDEX["Prototype"]:
        chain_plan.append(
            {
                "step": "proto",
                "action": "Cut `proto/<id>-*` from clean `main`, validate 4-state prototype, and run `/proto check`.",
            }
        )

    if "Development" in effective_stages:
        if cur_idx < STAGE_INDEX["Development"]:
            chain_plan.append(
                {
                    "step": "dev_start",
                    "action": "Cut `feature/<id>-*` from clean `main` (carrying `estimates.jsonl` if collapsed) and move to `Development`.",
                }
            )
        if crossed("Development"):
            required_guards.extend(
                [
                    "/dev check (/verify build/lint/tests + prototype mock hygiene)",
                    "/refin sync <id> (update docs/features/ on delivery branch)",
                    "Feature-Branch Promotion MR -> " + ("dev (keep feature/* alive)" if profile == "app" else "main"),
                ]
            )
            chain_plan.append(
                {
                    "step": "dev_finish",
                    "action": "Execute `/dev check`, `/refin sync`, push `feature/<id>-*`, and open MR (`Refs #<id>`).",
                }
            )

    if "QA" in effective_stages:
        if cur_idx < STAGE_INDEX["QA"]:
            chain_plan.append(
                {
                    "step": "qa_start",
                    "action": "Generate BDD test script from Dev/MR photo and move to `QA`.",
                }
            )
        if crossed("QA"):
            env_target = "Dev (origin/dev)" if profile == "app" else "CI / MR"
            required_guards.append(f"/qa check (environment-bound tests against {env_target})")
            chain_plan.append(
                {
                    "step": "qa_finish",
                    "action": "Verify BDD scenarios in `Dev` and approve `QA -> Done`.",
                }
            )

    if tgt_idx >= STAGE_INDEX["StagingBacklog"]:
        if cur_idx < STAGE_INDEX["StagingBacklog"]:
            chain_plan.append(
                {
                    "step": "release_staging",
                    "action": (
                        "Selectively merge `Done` `feature/<id>-*` -> `main`, delete merged branch, and sync `main -> dev`."
                        if profile == "app"
                        else "Merge ready `feature/<id>-*` -> `main` (`StagingBacklog`)."
                    ),
                }
            )
    if tgt_idx >= STAGE_INDEX["PreProdBacklog"]:
        required_guards.append(
            "Release Ancestry & Open-MR Gate (`trace_issue.py --verify-merged origin/main` + zero open MRs) + `/release rc` (tag vX.Y.Z-rc.N on main)"
        )
    if target_stage == "Closed":
        required_guards.append("5-Phase Deployment Safety Check + Release Notes + tag vX.Y.Z on main")

    # KPI anchor stamping sequence (preserves Refin -> Done Lead Time)
    kpi_stamps: list[str] = []
    for st in effective_stages:
        if st == cur_stage:
            continue
        if st in KPI_ANCHOR_STAGES or st == target_stage:
            if st != "Closed":
                kpi_stamps.append(st)

    issue_label = f"#{issue_id}" if issue_id else "#<id>"
    gitlab_handle = (actor.get("handles") or {}).get("gitlab") or actor["id"]
    audit_note = (
        f"[Flow/Chain] {issue_label} chained `{cur_stage}` -> `{target_stage}` by {actor['name']} ({gitlab_handle}) "
        f"| Roles validated: {', '.join(sorted(actor_roles))} "
        f"| Stages: {' -> '.join(effective_stages)}"
        + (f" | Collapsed upstream (no refin/* MR)" if upstream_collapsed else "")
        + (f" | Guards: {'; '.join(required_guards)}" if required_guards else "")
    )

    if blockers:
        return {
            "allowed": False,
            "chainingNeeded": True,
            "reason": "chain_safe_pause",
            "profile": profile,
            "currentStage": cur_stage,
            "targetStage": target_stage,
            "actor": actor,
            "actorSource": actor_res["source"],
            "intermediateStages": effective_stages,
            "skippedStages": skipped_stages,
            "stageOwnership": stage_ownership,
            "missingRoles": [],
            "responsibleContacts": {},
            "pauseStage": pause_stage,
            "blockers": blockers,
            "requiredGuards": required_guards,
            "kpiAnchorStamps": kpi_stamps,
            "upstreamCollapsed": upstream_collapsed,
            "chainPlan": chain_plan,
            "auditNoteDraft": audit_note,
        }

    return {
        "allowed": True,
        "chainingNeeded": True,
        "reason": "authorized",
        "profile": profile,
        "currentStage": cur_stage,
        "targetStage": target_stage,
        "actor": actor,
        "actorSource": actor_res["source"],
        "intermediateStages": effective_stages,
        "skippedStages": skipped_stages,
        "stageOwnership": stage_ownership,
        "missingRoles": [],
        "responsibleContacts": {},
        "pauseStage": None,
        "blockers": [],
        "requiredGuards": required_guards,
        "kpiAnchorStamps": kpi_stamps,
        "upstreamCollapsed": upstream_collapsed,
        "chainPlan": chain_plan,
        "auditNoteDraft": audit_note,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec Role-Gated Direct Stage Chaining Evaluator")
    parser.add_argument("--repo", default=".", help="Target repository root (default: .)")
    parser.add_argument("--issue", type=int, help="Issue numeric IID (e.g. 36)")
    parser.add_argument("--target-cmd", required=True, help="Target command or stage (e.g. 'dev start', 'qa start', 'release staging')")
    parser.add_argument("--current-stage", help="Current Kanban stage (auto-fetched from glab if omitted)")
    parser.add_argument("--user", help="Explicit actor override (id, name, or @gitlab handle)")
    parser.add_argument("--profile", choices=["app", "toolkit"], help="Override KANBAN_PROFILE")
    parser.add_argument("--needs-prototype", help="true|false override")
    parser.add_argument("--has-prototype", help="true|false override")
    parser.add_argument("--has-branch-commits", help="true|false override")
    parser.add_argument("--tests-passed", help="true|false override for /verify result")
    parser.add_argument("--qa-approved", help="true|false override for QA approval")
    parser.add_argument("--staging-validated", help="true|false override for Staging homologation")
    parser.add_argument("--preprod-validated", help="true|false override for PreProd homologation")
    parser.add_argument("--merged-into-main", help="true|false override verifying delivery commits are merged in main")
    parser.add_argument("--json", action="store_true", help="Output JSON (default: formatted JSON)")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo).resolve()
    try:
        result = evaluate_chain(
            repo_root,
            args.target_cmd,
            issue_id=args.issue,
            current_stage=args.current_stage,
            user_override=args.user,
            profile_override=args.profile,
            needs_prototype=_parse_bool_flag(args.needs_prototype),
            has_prototype=_parse_bool_flag(args.has_prototype),
            has_branch_commits=_parse_bool_flag(args.has_branch_commits),
            tests_passed=_parse_bool_flag(args.tests_passed),
            qa_approved=_parse_bool_flag(args.qa_approved),
            staging_validated=_parse_bool_flag(args.staging_validated),
            preprod_validated=_parse_bool_flag(args.preprod_validated),
            merged_into_main=_parse_bool_flag(args.merged_into_main),
        )
    except ValueError as exc:
        print(json.dumps({"allowed": False, "reason": "invalid_input", "blockers": [str(exc)]}, indent=2))
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
