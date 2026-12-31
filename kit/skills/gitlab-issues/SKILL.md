---
name: gitlab-issues
version: 1.0.0
description: GitLab Project Management, Kanban Board Tracking, and Standalone KPI Reporting using the native glab CLI.
when_to_use: "When managing GitLab issues, transitioning Kanban stage labels, bootstrapping boards, or generating KPI dashboards."
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# GitLab Issues & Kanban Skill

This skill provides instructions on using the native GitLab CLI (`glab`) to manage issues, enforce the 17-stage Kanban workflow on GitLab Free, and generate standalone HTML KPI dashboards.

## Core Principles

1. **Native CLI First**: Always use `glab issue` and `glab api` commands for GitLab operations.
2. **Credentials via `.env`**: Keep `GITLAB_HOST`, `GITLAB_TOKEN`, and `GITLAB_PROJECT_ID` in the workspace `.env` (gitignored). The Python scripts load `.env` automatically; for direct PowerShell `glab` commands, load `.env` into `$env:GITLAB_TOKEN` / `$env:GITLAB_HOST` first.
3. **JSON Parsing**: Use `glab issue list --output json` to read structured backlog and board state.
4. **Mutually Exclusive Kanban Transitions (GitLab Free)**: Always remove the previous stage label when adding the next stage label (`--unlabel` + `--label`) so KPI timestamps stay accurate.

## Reading Issues

### List Open Issues
```bash
glab issue list --output json
```

### Read Specific Issue
```bash
glab issue view <issue-id>
```

### Issues by Label / Stage
```bash
glab issue list --label "Development" --output json
```

## Updating Issues & Kanban Transitions

### Move Issue Between Kanban Stages (Atomic)
```bash
glab issue update <issue-id> --unlabel "DevBacklog" --label "Development"
```

### Add a Role-Handoff Comment
```bash
glab issue note <issue-id> -m "[Dev] Implemented feature on branch feature/<id>-<slug>. Ready for QA."
```

### Flag / Clear Impediment
```bash
glab issue update <issue-id> --label "Blocked"
glab issue update <issue-id> --unlabel "Blocked"
```

### Close an Issue (Delivered to Production)
```bash
glab issue update <issue-id> --unlabel "PreProdValidated"
glab issue close <issue-id>
```

### Assign an Issue
```bash
glab issue update <issue-id> --assignee <username>
```

## 17-Stage Kanban Flow Reference

1. `Open` (Brainstorm)
2. `RefinBacklog` -> 3. `Refin`
4. `ProtBacklog` -> 5. `Prototype`
6. `DevBacklog` -> 7. `Development`
8. `QABacklog` -> 9. `QA` -> 10. `Done`
11. `StagingBacklog` -> 12. `StagingValidation` -> 13. `StagingValidated`
14. `PreProdBacklog` -> 15. `PreProdValidation` -> 16. `PreProdValidated`
17. `Closed`

Auxiliary labels: `Blocked`, `type:feature`, `type:bug`, `type:chore`, `type:docs`, `prio:high`, `prio:medium`, `prio:low`.

## Automation Scripts

### 1. Bootstrap Labels & Board Columns (Idempotent)
Creates all 15 Kanban column labels, 8 auxiliary KPI labels, and adds the 15 lists in exact order to the default GitLab Issue Board:
```bash
python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_board.py --dry-run
python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_board.py
```

### 2. Generate Standalone HTML KPI Dashboard (ShuhariSpec Standard v3 — On-Demand Only)
Computes the 8 canonical **v3 Delivery & AI Cost** indicators (**Cumulative View** + **Historical View**):
1. `Refin -> Done` Lead Time in **minutes** (P50 / P85 / Mean)
2. `Story Points / LT` (`/ workday` & `/ LT`)
3. `Screens (created/modified) / LT`
4. `Tables (created/modified) / LT`
5. `Business Rules (docs/features topics) / LT`
6. `Active Work Hours / LT` (`%` active effort efficiency)
7. `Tokens / LT` (Antigravity `transcript.jsonl` + Gemini CLI logs)
8. `Token Cost (USD) / LT` (via `<plugin-root>/skills/gitlab-issues/resources/model_pricing.json`)

Alongside Flow Efficiency, Weekly Throughput, Bottleneck Heatmap, Aging WIP, Fibonacci Velocity, Planned Roadmap, and the 17-Stage Flow diagram.

KPI generation is **strictly on-demand** (never auto-triggered in CI or scheduled jobs). Prefer the `/kpi` slash command, or invoke the scripts directly:
```bash
# On-demand live GitLab data with v3 worklog, delivery ledger & Git fallback
python <plugin-root>/skills/gitlab-issues/scripts/kanban_kpi.py --project shuharispec/shuharispec --output reports/shuharispec-kpi.html --worklog docs/metrics/worklog.jsonl --delivery docs/metrics/delivery.jsonl --repo . --summary

# Import Antigravity or Gemini CLI tokens/cost + active hours into worklog.jsonl
python <plugin-root>/skills/gitlab-issues/scripts/worklog.py import-transcript --transcript <path/to/transcript.jsonl> --file docs/metrics/worklog.jsonl --issue <iid>
python <plugin-root>/skills/gitlab-issues/scripts/worklog.py import-gemini-cli --path <path/to/chat.json> --file docs/metrics/worklog.jsonl --issue <iid>

# Auto-detect and record screens, tables, and business rules during /dev finish
python <plugin-root>/skills/gitlab-issues/scripts/delivery_metrics.py detect-git --repo . --base main --head HEAD
python <plugin-root>/skills/gitlab-issues/scripts/delivery_metrics.py record --file docs/metrics/delivery.jsonl --issue <iid> --screens-created 1 --tables-modified 1 --rules-added 3

# Offline preview with synthetic v3 dataset
python <plugin-root>/skills/gitlab-issues/scripts/kanban_kpi.py --mock --summary --output reports/kanban-kpi.html
```

### 3. Bootstrap a Target Repository (Mirror CI, Hooks & Templates)
Idempotently mirrors `scripts/ci/sync_kanban.py`, `.githooks/commit-msg`, `.gitlab/issue_templates/*`, `.gitlab/kanban-sync.yml` (`stage: .pre`), and injects `include: local: '/.gitlab/kanban-sync.yml'` into `<target_repo>/.gitlab-ci.yml` without clobbering existing CI stages or jobs:
```bash
# Preview changes (no writes)
python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_repo.py <path-to-target-repo> --dry-run

# Sync files only
python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_repo.py <path-to-target-repo>

# Full setup (files + activate git hooks + bootstrap 17-stage board + set KANBAN_BOT_TOKEN)
python <plugin-root>/skills/gitlab-issues/scripts/bootstrap_repo.py <path-to-target-repo> --activate-hooks --setup-board --sync-token
```

## Integration with Project Planner & Refinement

When acting as `project-planner` or running `/refin`:
1. Always pull the latest issues using `glab issue list --output json` before creating or updating local plans.
2. Use `.gitlab/issue_templates/Feature.md` (Connextra + BDD Gherkin) for **functional/business stories** and `.gitlab/issue_templates/Chore.md` for **technical stories**.
3. Ensure every planned story exists on the board (`RefinBacklog` -> `Refin` -> `DevBacklog`) with `type:*` and `prio:*` labels.
4. Follow `<plugin-root>/rules/kanban-workflow.md` (agnostic standards) and `<plugin-root>/rules/gitlab-kanban.md` (GitLab project binding) for all stage transitions and role handoffs.
