#!/usr/bin/env python3
"""Idempotent GitLab Kanban repository bootstrapper (Python 3 stdlib only).

Mirrors ShuhariSpec's Git-Driven Kanban CI synchronizer, Conventional Commit hook,
issue templates, and docs/specs layout into a target Git repository without
clobbering existing CI stages or jobs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from gitlab_env import detect_project_from_git, load_gitlab_env


KANBAN_INCLUDE_PATH = "/.gitlab/kanban-sync.yml"


def load_project_config(target_repo: Path) -> dict[str, object]:
    """Load `.agents/project-config.json` from target_repo if present."""
    cfg_path = target_repo / ".agents" / "project-config.json"
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def render_kanban_sync_ci(profile: str = "app", dev_branch: str = "dev") -> str:
    """Render `.gitlab/kanban-sync.yml` parameterized by profile and integration branch."""
    branch_rule = (
        f"    - if: '$CI_COMMIT_BRANCH == \"{dev_branch}\"'\n"
        if dev_branch and dev_branch != "$CI_DEFAULT_BRANCH"
        else ""
    )
    return (
        "# Managed by ShuhariSpec (bootstrap_repo.py)\n"
        "# Uses GitLab's built-in `.pre` stage to avoid conflicting with project `stages:`.\n\n"
        "kanban:sync:\n"
        "  stage: .pre\n"
        "  image: python:3.12-alpine\n"
        "  variables:\n"
        f"    KANBAN_PROFILE: \"{profile}\"\n"
        f"    KANBAN_DEV_BRANCH: \"{dev_branch}\"\n"
        "  rules:\n"
        "    - if: '$CI_PIPELINE_SOURCE == \"merge_request_event\"'\n"
        "    - if: '$CI_COMMIT_TAG =~ /^v\\d+\\.\\d+\\.\\d+(-rc\\.\\d+)?$/'\n"
        "    - if: '$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'\n"
        f"{branch_rule}"
        "    - if: '$CI_COMMIT_BRANCH =~ /^(refin|proto|feature|fix|chore|hotfix)\\/\\d+/'\n"
        "  script:\n"
        "    - python3 scripts/ci/sync_kanban.py\n"
        "  allow_failure: true\n"
    )


KANBAN_SYNC_CI_TEMPLATE = render_kanban_sync_ci()

DOCS_SPECS_README = """# Refinement Specifications (Transient Deltas)

Transient refinement specs for complex issues live in this directory following the Git-Driven Branch-Prefix Lifecycle:

- **Branch:** `refin/<issue-id>-<slug>`
- **Spec File:** `docs/specs/issue-<issue-id>.md`
- **Optional Prototyping Flag:** Include `needs-prototype: true` in the spec if UI/HTML prototyping (`ProtBacklog` -> `Prototype`) is required before `DevBacklog`.
- **Consolidation:** During `Development`, run `/refin sync <issue-id>` to merge the implemented delta into `docs/features/` and remove this transient spec.
"""

DOCS_FEATURES_README = """# Living Feature Specs ("Current Photo")

Canonical current-state documentation of implemented capabilities:

- **Simple domain:** `docs/features/<domain>.md`
- **Composite domain** (> ~250 lines or > 3 capabilities): `docs/features/<domain>/_index.md` + `docs/features/<domain>/<capability>.md`
- **Environment Sync:** Never edit `docs/features/` during `Refin` or `Prototype` on `main`. Update it on the delivery branch (`feature/<id>-<slug>` or `fix/<id>-<slug>`) via `/refin sync <id>` so `Local`, `Dev`, `Staging`, `PreProd`, and `Prod` each reflect their exact deployed photo.
"""

MANAGED_COPIES: tuple[tuple[str, bool], ...] = (
    ("scripts/ci/sync_kanban.py", False),
    (".githooks/commit-msg", True),
    (".gitlab/issue_templates/Feature.md", False),
    (".gitlab/issue_templates/Bug.md", False),
    (".gitlab/issue_templates/Chore.md", False),
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n")


def inject_gitlab_ci_include(
    existing_content: str | None,
    include_path: str = KANBAN_INCLUDE_PATH,
) -> tuple[str, bool]:
    """Ensure `.gitlab-ci.yml` includes `include_path` without disturbing existing config.

    Returns `(updated_content, changed)`.
    """
    entry_line = f"  - local: '{include_path}'"
    if existing_content is None or not existing_content.strip():
        return f"include:\n{entry_line}\n", True

    normalized = _normalize_newlines(existing_content)
    bare_path = include_path.lstrip("/")
    if re.search(rf"['\"]?/?{re.escape(bare_path)}['\"]?", normalized):
        return existing_content, False

    lines = normalized.splitlines()
    include_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^include\s*:", line):
            include_idx = idx
            break

    if include_idx is None:
        prefix = f"include:\n{entry_line}\n\n"
        result = prefix + normalized
        if not result.endswith("\n"):
            result += "\n"
        return result, True

    header = lines[include_idx]
    inline_val = header.split(":", 1)[1].strip()
    if inline_val:
        # Single-line scalar `include: '/ci/base.yml'` -> convert to list
        replacement = ["include:", f"  - {inline_val}", entry_line]
        new_lines = lines[:include_idx] + replacement + lines[include_idx + 1 :]
    else:
        # Inspect indented block under `include:`
        block_end = include_idx + 1
        first_non_empty: str | None = None
        while block_end < len(lines):
            nxt = lines[block_end]
            if nxt.strip() == "" or nxt.lstrip().startswith("#"):
                block_end += 1
                continue
            if nxt[0] in (" ", "\t"):
                if first_non_empty is None:
                    first_non_empty = nxt
                block_end += 1
            else:
                break

        if first_non_empty is not None and not first_non_empty.lstrip().startswith("-"):
            # Block mapping (e.g. `  local: '/ci/base.yml'`) -> convert first key to list item
            block_lines = lines[include_idx + 1 : block_end]
            converted: list[str] = []
            converted_first = False
            for bl in block_lines:
                if not converted_first and bl.strip() and not bl.lstrip().startswith("#"):
                    indent = len(bl) - len(bl.lstrip(" "))
                    converted.append(" " * indent + "- " + bl.lstrip(" "))
                    converted_first = True
                elif converted_first and bl.strip() and not bl.lstrip().startswith("#"):
                    converted.append("  " + bl)
                else:
                    converted.append(bl)
            converted.append(entry_line)
            new_lines = lines[: include_idx + 1] + converted + lines[block_end:]
        else:
            # Already a list (or empty include block) -> insert entry right after `include:`
            new_lines = lines[: include_idx + 1] + [entry_line] + lines[include_idx + 1 :]

    result = "\n".join(new_lines) + "\n"
    return result, True


def _write_managed_bytes(
    dest: Path,
    content: bytes,
    *,
    dry_run: bool,
    force: bool,
    executable: bool = False,
) -> str:
    if not dest.exists():
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            if executable and os.name != "nt":
                dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return "CREATE"

    existing_bytes = dest.read_bytes()
    if _sha256_bytes(existing_bytes) == _sha256_bytes(content):
        return "SKIP"

    if not force:
        return "CONFLICT (pass --force to overwrite)"

    if not dry_run:
        dest.write_bytes(content)
        if executable and os.name != "nt":
            dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return "UPDATE"


def sync_managed_files(
    source_root: Path,
    target_repo: Path,
    *,
    dry_run: bool = False,
    force: bool = False,
    force_provider: bool = False,
) -> list[tuple[str, str]]:
    """Sync all Kanban governance files from `source_root` into `target_repo`."""
    if not target_repo.is_dir():
        raise FileNotFoundError(f"Target repository path does not exist: {target_repo}")
    if not (target_repo / ".git").exists():
        raise ValueError(f"Target path is not a Git repository (missing .git): {target_repo}")

    project_cfg = load_project_config(target_repo)
    kanban_cfg = project_cfg.get("kanban") if isinstance(project_cfg.get("kanban"), dict) else {}
    provider = str(kanban_cfg.get("provider", "gitlab")).lower() if kanban_cfg else "gitlab"
    if provider != "gitlab" and not force_provider:
        return [("kanban.provider", f"SKIP (provider={provider})")]

    profile = str(project_cfg.get("profile") or "app")
    git_cfg = project_cfg.get("git") if isinstance(project_cfg.get("git"), dict) else {}
    branches_cfg = git_cfg.get("branches") if isinstance(git_cfg.get("branches"), dict) else {}
    dev_branch = str(branches_cfg.get("integration") or "dev")

    results: list[tuple[str, str]] = []

    for rel_path, is_exec in MANAGED_COPIES:
        src = source_root / rel_path
        if not src.is_file():
            raise FileNotFoundError(f"Missing ShuhariSpec source template: {src}")
        dest = target_repo / rel_path
        status = _write_managed_bytes(
            dest,
            src.read_bytes(),
            dry_run=dry_run,
            force=force,
            executable=is_exec,
        )
        results.append((rel_path, status))

    # Write managed `.gitlab/kanban-sync.yml` parameterized from project-config.json
    kanban_ci_rel = ".gitlab/kanban-sync.yml"
    kanban_ci_content = render_kanban_sync_ci(profile=profile, dev_branch=dev_branch)
    kanban_ci_status = _write_managed_bytes(
        target_repo / kanban_ci_rel,
        kanban_ci_content.encode("utf-8"),
        dry_run=dry_run,
        force=force,
    )
    results.append((kanban_ci_rel, kanban_ci_status))

    # Inject include into `.gitlab-ci.yml`
    ci_path = target_repo / ".gitlab-ci.yml"
    existing_ci = ci_path.read_text(encoding="utf-8") if ci_path.is_file() else None
    updated_ci, ci_changed = inject_gitlab_ci_include(existing_ci, KANBAN_INCLUDE_PATH)
    if not ci_changed:
        results.append((".gitlab-ci.yml", "SKIP"))
    else:
        action = "CREATE" if existing_ci is None else "UPDATE (inject include)"
        if not dry_run:
            ci_path.write_text(updated_ci, encoding="utf-8")
        results.append((".gitlab-ci.yml", action))

    # Create `docs/specs/README.md` only if missing
    specs_readme = target_repo / "docs/specs/README.md"
    if specs_readme.exists():
        results.append(("docs/specs/README.md", "SKIP"))
    else:
        if not dry_run:
            specs_readme.parent.mkdir(parents=True, exist_ok=True)
            specs_readme.write_text(DOCS_SPECS_README, encoding="utf-8")
        results.append(("docs/specs/README.md", "CREATE"))

    # Create `docs/features/README.md` only if missing
    features_readme = target_repo / "docs/features/README.md"
    if features_readme.exists():
        results.append(("docs/features/README.md", "SKIP"))
    else:
        if not dry_run:
            features_readme.parent.mkdir(parents=True, exist_ok=True)
            features_readme.write_text(DOCS_FEATURES_README, encoding="utf-8")
        results.append(("docs/features/README.md", "CREATE"))

    # Create `.agents/kaizen-config.json` (JSONL continuous improvement adapter) only if missing
    kaizen_cfg = target_repo / ".agents/kaizen-config.json"
    if kaizen_cfg.exists():
        results.append((".agents/kaizen-config.json", "SKIP"))
    else:
        if not dry_run:
            detected_project = detect_project_from_git(target_repo) or target_repo.resolve().name.lower()
            payload = {
                "adapter": "jsonl",
                "queue_path": "docs/metrics/kaizen-queue.jsonl",
                "project": detected_project,
                "shuharispec_project": "shuharispec/shuharispec",
            }
            kaizen_cfg.parent.mkdir(parents=True, exist_ok=True)
            kaizen_cfg.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        results.append((".agents/kaizen-config.json", "CREATE"))

    return results


def activate_git_hooks(target_repo: Path, *, dry_run: bool = False) -> str:
    if dry_run:
        return "[dry-run] Would run: git config core.hooksPath .githooks"
    proc = subprocess.run(
        ["git", "-C", str(target_repo), "config", "core.hooksPath", ".githooks"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git config failed: {proc.stderr.strip()}")
    return "Activated core.hooksPath = .githooks"


def resolve_source_root(script_path: Path | None = None) -> Path:
    """Resolve the ShuhariSpec root containing GitLab repo templates in both repo and plugin layouts."""
    resolved = (script_path or Path(__file__)).resolve()
    for parent in resolved.parents:
        if (parent / "scripts" / "ci" / "sync_kanban.py").is_file():
            return parent
    return resolved.parents[4] if len(resolved.parents) > 4 else resolved.parent


def setup_gitlab_board(source_root: Path, target_repo: Path, *, dry_run: bool = False) -> str:
    board_script = Path(__file__).resolve().parent / "bootstrap_board.py"
    cmd = [sys.executable, str(board_script)]
    if dry_run:
        cmd.append("--dry-run")
    proc = subprocess.run(cmd, cwd=str(target_repo), capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"bootstrap_board.py failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout.strip() or "Board bootstrap completed"


def sync_kanban_token(target_repo: Path, *, dry_run: bool = False) -> str:
    dotenv_vals, proc_env = load_gitlab_env()
    token = (proc_env.get("GITLAB_TOKEN") or dotenv_vals.get("GITLAB_TOKEN") or "").strip()
    project = detect_project_from_git(cwd=target_repo)
    if not project:
        raise RuntimeError(f"Could not detect GitLab project from origin remote in {target_repo}")
    if dry_run:
        return f"[dry-run] Would set KANBAN_BOT_TOKEN (masked, raw, unprotected) on {project}"
    if not token:
        raise RuntimeError("GITLAB_TOKEN not found in environment or .env")

    proc = subprocess.run(
        [
            "glab",
            "variable",
            "set",
            "KANBAN_BOT_TOKEN",
            "--masked",
            "--raw",
            "-R",
            project,
            "-d",
            "Bot token for automated Kanban board sync",
        ],
        input=token,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=proc_env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"glab variable set failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return f"Configured KANBAN_BOT_TOKEN on {project} (masked=true, protected=false, raw=true)"


def audit_repo(source_root: Path, target_repo: Path) -> dict[str, object]:
    """Perform a read-only audit of GitLab Kanban repo artifacts and hook state."""
    project_cfg = load_project_config(target_repo)
    kanban_cfg = project_cfg.get("kanban") if isinstance(project_cfg.get("kanban"), dict) else {}
    provider = str(kanban_cfg.get("provider", "gitlab")).lower() if kanban_cfg else "gitlab"

    results = sync_managed_files(source_root, target_repo, dry_run=True, force=False)
    hooks_proc = subprocess.run(
        ["git", "-C", str(target_repo), "config", "--get", "core.hooksPath"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    hooks_path = hooks_proc.stdout.strip() if hooks_proc.returncode == 0 else ""

    pending = [
        {"path": rel, "status": status}
        for rel, status in results
        if not status.startswith("SKIP")
    ]
    return {
        "targetRepo": str(target_repo),
        "provider": provider,
        "skipped": provider != "gitlab",
        "hooksPath": hooks_path or None,
        "hooksActivated": hooks_path == ".githooks",
        "files": [{"path": rel, "status": status} for rel, status in results],
        "pendingCount": len(pending),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mirror ShuhariSpec's GitLab Kanban CI, hooks, and issue templates into a target repo."
    )
    parser.add_argument("target_repo", type=Path, help="Path to the target Git repository root.")
    parser.add_argument("--audit", action="store_true", help="Read-only audit of repo adapter gaps.")
    parser.add_argument("--json", action="store_true", help="Output audit result as JSON.")
    parser.add_argument("--dry-run", action="store_true", help="Preview planned operations without writing.")
    parser.add_argument("--force", action="store_true", help="Overwrite managed files that differ locally.")
    parser.add_argument("--activate-hooks", action="store_true", help="Set git core.hooksPath to .githooks.")
    parser.add_argument("--setup-board", action="store_true", help="Run bootstrap_board.py for the target repo.")
    parser.add_argument("--sync-token", action="store_true", help="Set KANBAN_BOT_TOKEN on target GitLab project.")
    args = parser.parse_args(argv)

    source_root = resolve_source_root()
    target_repo = args.target_repo.resolve()

    if args.audit:
        try:
            report = audit_repo(source_root, target_repo)
        except (FileNotFoundError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(f"[audit] GitLab Kanban adapter -> {target_repo} (provider={report['provider']})")
            print(f"  Hooks: core.hooksPath={report['hooksPath'] or 'unset'}")
            for entry in report["files"]:
                print(f"  [{entry['status']}] {entry['path']}")
        return 0

    try:
        results = sync_managed_files(source_root, target_repo, dry_run=args.dry_run, force=args.force)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    mode_prefix = "[dry-run] " if args.dry_run else ""
    print(f"{mode_prefix}Kanban repo bootstrap -> {target_repo}")
    for rel_path, status in results:
        print(f"  [{status}] {rel_path}")

    if args.activate_hooks:
        print(f"  [HOOKS] {activate_git_hooks(target_repo, dry_run=args.dry_run)}")
    if args.setup_board:
        print(f"  [BOARD] {setup_gitlab_board(source_root, target_repo, dry_run=args.dry_run)}")
    if args.sync_token:
        print(f"  [TOKEN] {sync_kanban_token(target_repo, dry_run=args.dry_run)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
