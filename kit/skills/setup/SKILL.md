---
name: setup
description: Guided, non-destructive ShuhariSpec setup and Gap Analysis for new or legacy repositories.
when_to_use: When onboarding ShuhariSpec into a new or legacy project, auditing missing layers/configs, or generating .agents/project-config.json.
allowed-tools: read_file, write_file, edit_file, run_command, ask_question
version: 1.0.0
---

# /setup - Guided Project Onboarding & Gap Analysis

> **Core Governance:** ShuhariSpec core is **tool-agnostic**. Never hardcode Kanban, Git host, CI, or test tools in core rules — ask/detect them during `/setup` and persist the project's choices in `.agents/project-config.json`.
> **Zero Kit Replication:** Do **not** copy ShuhariSpec's `skills/`, `workflows/`, `agent/`, `rules/`, `scripts/`, or `schemas/` into the target repository. Target projects consume ShuhariSpec via the shared workspace (`kitMode: "workspace"`) or an Antigravity plugin (`kitMode: "plugin"`). `/setup` only writes project-owned files (`.agents/project-config.json`, `.agents/memory/`, `docs/features/`, `docs/meetings/`, `docs/glossary.md`, `docs/metrics/worklog.jsonl`, and `.private/` in `.gitignore`).

---

## Workflow Phases

### 1. Target Discovery & Deterministic Audit (`shuharispec doctor`)
1. Identify the target repository path (supports multi-root workspaces or `--target <path>`, e.g., `../my-app`).
2. Run `shuharispec doctor --target <target-path> --deep --json` (or `node <plugin-root>/bin/cli.js doctor --target <target-path> --deep --json`, where `<plugin-root>` is `~/.gemini/config/plugins/shuharispec` for Antigravity/Gemini CLI, `~/.claude/skills/shuharispec` for Claude Code, or the ShuhariSpec repo root in workspace mode):
   ```bash
   node <plugin-root>/bin/cli.js doctor --target <target-path> --deep --json
   ```
3. Inspect the JSON report (`projectType`, `git`, `detected`, `layers`, `docs.architecture`, `deepInventory`, `gaps`) without modifying any file in the target repository.
   - **Strict Secret Redaction:** `doctor --deep` never reads real `.env` or private key files (only `.env.example`/code/CI env var *names*). Never copy secret values, tokens, or connection strings into `docs/architecture/`.

### 2. Tool Selection Interview (Project-Scoped)
Ask only what could not be auto-detected (or confirm detected defaults):
- **Role:** `standalone` (default single-repo project), `hub` (central portfolio governance repository), or `satellite` (product/content repo governed by a Hub). If the user is managing multiple related repositories and no Hub exists yet, **propose bootstrapping a dedicated Hub repository (local-first)** before/alongside satellites.
- **Profile:** `app` (deployed application with integration/staging branches) vs. `toolkit` (library/CLI/kit)
- **Working Language:** `en` or `pt-BR` (for generated User Stories and feature specs)
- **Kanban Provider:** `gitlab`, `github`, `jira`, `azure`, `linear`, or `none` (+ project slug/URL)
- **Git Branches:** `integration` (e.g. `dev` / `develop` / `main`) and `staging` (e.g. `main` / `master`)
- **CI/CD & Test Runner:** detected `ciProvider` and primary unit/E2E commands

### 3. Gap Analysis & Execution Plan (Approval Gate)
Present a clear table of **Current State vs. Target State** and the exact changes to be applied:
- Whether `.agents/project-config.json` will be created/updated (with `kitMode: "workspace"` or `"plugin"`)
- Whether `.agents/memory/` and `docs/features/` + `docs/metrics/worklog.jsonl` will be bootstrapped
- Confirm **no ShuhariSpec skills/workflows/rules** will be replicated into the target repository
- **Rollback Safety:** Rely on Git when the target working tree is clean; never create `.ag-kit-backups` or `.shuharispec-backups` inside the target repo (use `os.tmpdir()` only for dirty/non-Git targets).

Wait for explicit user confirmation before writing.

### 4. Apply & Progressive Memory Bootstrap
1. Run `node <plugin-root>/bin/cli.js init --target <target-path> [--role standalone|hub|satellite] [--with-arch --lang <en|pt-BR> --profile <app|toolkit>]` (or `shuharispec init ...`; project-only mode: creates only `.agents/memory/`, `docs/` scaffolding, optional `docs/architecture/`, and `docs/portfolio/` when `--role hub`, without copying kit skills).
2. Write `.agents/project-config.json` conforming to `<plugin-root>/schemas/project-config.schema.json` (including `role`, and `hub` / `portfolio` when applicable).
3. **2-Phase Deep Architecture Reverse-Engineering (`docs/architecture/` + `.agents/memory/`):**
   - Using the `deepInventory` from Phase 1, inspect key manifests, routes, schemas/migrations, CI, IaC, and test configs pillar-by-pillar to populate **verified facts** into `docs/architecture/` (`architecture.md` + `11` topics for `app`, or lean 5-file subset for `toolkit`/`hub`) in the project's `workingLanguage` (keeping canonical English filenames).
   - Mark verified topics `status: accepted`, partially known topics `status: partial`, and undefined points `status: open` (listed in `architecture.md` under `Open Questions / TBD` — never guess). Optionally propose retroactive `ADR-NNN` (`status: accepted`) for major observed legacy choices.
   - **Diff-First Idempotency on Re-Run:** Preserve existing `accepted` / manually edited sections, propose updates only for `open`/`partial` topics or detected code drift, and apply after **1 explicit OK**.
   - Leave deep reverse-engineering of business features (`docs/features/`) on-demand via `/refin photo`.
3. **Local-First Hub Bootstrap (when `role == "hub"` or user accepts Hub proposal):**
   - Initialize the Hub directory locally (`shuharispec init --role hub --target <hub-path>` or `/portfolio init --repo <hub-path>`) with **zero kit replication**.
   - If the Hub repository does not yet exist on the remote Git host, print ready-to-run `git init` / `glab repo create` commands and wait for **1 explicit confirmation** before executing any remote repo creation.
   - Link satellites via `/portfolio link --satellite <id> [--local-path <path>] [--provider <provider>] [--project <slug>]`.
4. Update `.agents/memory/MEMORY.md` and `.agents/memory/project-conventions.md` with the detected stack, build/test commands, and chosen tools.
5. Leave deep reverse-engineering of legacy features on-demand via `/refin photo` (do not block setup by scanning every legacy file).
6. **Optional Team & Communication Map (`/team`):** Offer to initialize `.agents/team-map.json` (and ensure `.gitignore` ignores `.agents/team-contacts.local.json`) via `python <plugin-root>/scripts/generate_team_map.py --repo <target-path> --init` or import existing team members from another ShuhariSpec repo via `--import-user <source> --id <user-id>`.

### 5. Modular Adapters (Opt-In, Driven by `project-config.json`)
Only run adapters for tools enabled in `.agents/project-config.json` (skip cleanly when `kanban.provider` is `"none"` or another provider):
- **GitLab Kanban Adapter (`kanban.provider == "gitlab"`):**
  1. Audit first (read-only):
     - `python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_repo.py <target-path> --audit --json`
     - `python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_board.py --target <target-path> --audit --json`
  2. Present adapter gaps (templates, parameterized `.gitlab/kanban-sync.yml`, `.githooks/commit-msg`, missing labels/columns) and wait for explicit approval before applying (`bootstrap_repo.py <target-path> [--activate-hooks] [--setup-board]`).
  3. Never modify `.gitlab-ci.yml` or activate `.githooks/` without explicit user confirmation. If `glab` is offline/unauthenticated, print the exact commands and finish local setup cleanly.
