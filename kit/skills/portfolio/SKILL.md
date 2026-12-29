---
name: portfolio
version: 1.0.0
description: Multi-project Hub & Satellite portfolio governance (init, link, sync) with on-demand immutable snapshots, schedule/SP drift tracking, and satellite autonomy.
when_to_use: "When initializing a portfolio Hub (/portfolio init), linking satellite repositories (/portfolio link), or pulling on-demand satellite snapshots (/portfolio sync)."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /portfolio — Hub & Satellite Portfolio Governance

> **Core Governance:** Satellites retain 100% ownership of their `D1–D4` / Fibonacci SP estimates (`/estimates`) and delivery target dates. The Hub governs Business Objectives, cross-satellite dependencies, and on-demand read-only snapshots.
> **Zero Kit Replication:** Hub repositories consume `/portfolio` via the ShuhariSpec plugin or workspace (`kitMode`), never by copying skill scripts into the Hub repo.

---

## Sub-commands

```text
/portfolio init [--repo <dir>]
  Scaffold docs/portfolio/ (objectives.json, snapshots/, README.md) and set role: "hub" in .agents/project-config.json.

/portfolio link --satellite <id> [--local-path <path>] [--provider <gitlab|none>] [--project <slug>] [--velocity <sp/wk>]
  Idempotently register or update a satellite in Hub .agents/project-config.json (portfolio.satellites[]).

/portfolio sync [--repo <dir>] [--satellite <id>] [--offline] [--mock] [--json]
  Pull open issues, stages, priorities, due dates, milestones, /estimates (sp_baseline / sp_revised), and public team-map.json
  roles from registered satellites into an immutable snapshot in docs/portfolio/snapshots/<UTC>.json with drift diffing.

/portfolio prioritize [--repo <dir>] [--apply --yes] [--mock] [--json]
  Rank items by Objective weight x Critical Path boost, flag shared-assignee conflicts, and preview cross-repo prio:* swaps
  (mutations execute only after 1 OK Gate with --apply --yes).

/portfolio roadmap [--repo <dir>] [--lang <en|pt-BR>] [--mock] [--json]
  Generate standalone Dual-View HTML (reports/portfolio-roadmap.html) with RCPSP capacity leveling, guardrail markers,
  priority-ordered Satellite swimlanes, and interactive What-If simulator, plus deterministic SVG and Markdown exports.
```

---

## Execution (`portfolio.py`)

Resolve the script path relative to this skill's directory (never hardcode `.agents/skills/`):

```bash
python <skill-root>/scripts/portfolio.py init --repo .
python <skill-root>/scripts/portfolio.py link --repo . --satellite content-studio --local-path ../content-studio --provider gitlab --project shuharispec/content-studio --velocity 13
python <skill-root>/scripts/portfolio.py sync --repo .
```

### Offline & Error Resilience
- If a satellite's remote API is unreachable (or `--offline` is passed) and no local issues exist, `/portfolio sync` copies that satellite's latest cached snapshot entry with `status: "cached"` and a clear `staleWarning` instead of aborting the portfolio sync.
- Never reads `.agents/team-contacts.local.json` (zero PII in snapshots).
