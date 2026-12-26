---
name: flow
version: 1.1.0
description: Flow governance workflow for SM / Delivery Lead (board, block, unblock, trace, kpi) to monitor WIP, impediments, aging, Git environment traceability, and on-demand Kanban KPIs.
when_to_use: "When monitoring Kanban WIP/blockers (/flow board, block, unblock), tracing where an issue/commit is deployed across environments (/flow trace <id>), or refreshing KPIs (/flow kpi)."
allowed-tools: read_file, run_command
---

# /flow - Kanban Flow & Delivery Governance Workflow

$ARGUMENTS

---

## Purpose

Gives Scrum Masters, Delivery Leads, POs, and Tech Leads instant visibility into the 17-stage Kanban board, WIP bottlenecks, `Blocked` items, and on-demand Flow Metrics (`/kpi`).

**Governance:** Follows `.agents/rules/kanban-workflow.md` and `.agents/rules/gitlab-kanban.md`.
**Autonomy (Hybrid):** `board` and `kpi` are read-only and run automatically; `block` and `unblock` present the exact label + note update and wait for **1 explicit confirmation**.

---

## Sub-commands

```
/flow board                      - Summarize live open issues grouped by Kanban stage, WIP, and Blocked flags
/flow block <issue-id> <reason>  - Flag issue as Blocked with an [SM] impediment note (1 OK)
/flow unblock <issue-id> [note]  - Clear Blocked label with an [SM] resolution note (1 OK)
/flow chain <issue-id> <cmd>     - Evaluate role-gated direct stage chaining eligibility (read-only gatekeeper)
/flow trace <issue-id> [--repo]  - Trace exact Git commits/branches of an issue across Local, Dev, Staging, PreProd, and Prod
/flow kpi [target] [flags]       - Refresh on-demand HTML KPI dashboard (delegates to /kpi)
```

---

## 1. `/flow board` *(Automatic)*

1. Query open issues (`glab issue list --output json` for the active repo).
2. Group counts and issue links by the 3 Kanban zones:
   - **Upstream:** `Open`, `RefinBacklog`, `Refin`, `ProtBacklog`, `Prototype`
   - **Downstream:** `DevBacklog`, `Development`, `QABacklog`, `QA`, `Done`
   - **Release Pipeline:** `StagingBacklog`, `StagingValidation`, `StagingValidated`, `PreProdBacklog`, `PreProdValidation`, `PreProdValidated`
3. Highlight:
   - All currently **`Blocked`** items (and what blocks them).
   - Ready **`Done`** items waiting for `/release staging <ids>`.
   - Potential WIP bottlenecks (columns with aging or clustered items).

---

## 2. `/flow block <issue-id> <reason>` & `/flow unblock <issue-id> [note]` *(1 Confirmation Gate)*

- **`block`:** Prepare `glab issue update <id> --label "Blocked"` + `glab issue note <id> -m "[SM] Blocked: <reason>"`. If `.agents/team-map.json` exists, run `python .agents/scripts/generate_team_map.py --handoff "Blocked" --issue <id>` to populate public `@mentions` and display optional external alert drafts at the `1 OK Gate` (never dispatch external skills without explicit approval; never paste `.team-contacts.local.json` into GitLab notes).
- **`unblock`:** Prepare `glab issue update <id> --unlabel "Blocked"` + `glab issue note <id> -m "[SM] Unblocked: <note>"`.
- Show exact commands, wait for **1 explicit OK**, then execute.

---

## 3. `/flow trace <issue-id> [--repo <path>]` *(Automatic — Git Ancestry Trace)*

Whenever the user asks *"Where is issue #X?"*, *"Is #X already in Dev / Staging / Prod?"*, or runs `/flow trace <id>`:
1. Never guess by reading files manually — execute the deterministic Git ancestry tracer:
   ```bash
   python kit/skills/flow/scripts/trace_issue.py <issue-id> --repo <path>
   ```
   *(Or from an installed plugin: `python ~/.gemini/config/plugins/shuharispec/skills/flow/scripts/trace_issue.py <issue-id> --repo .`)*
2. Present the exact environment matrix (`Local`, `Dev`, `Staging`, `PreProd`, `Prod`), matching branches, and commits directly from the script output.

---

## 4. `/flow kpi [target] [flags]` *(Automatic — Strictly On-Demand)*

Delegates directly to **`/kpi`** to refresh the standalone HTML KPI dashboard(s) and print the executive metrics summary (Lead Time, Delivery Cycle, Flow Efficiency, Weekly Throughput, Top Bottleneck).

---

## 5. Role-Gated Direct Stage Chaining (`stage_chain.py`)

When a stage command (`/proto start|build`, `/dev start`, `/qa start`, `/release ...`) is invoked on an issue at an earlier stage, run the deterministic gatekeeper:
```bash
python kit/skills/flow/scripts/stage_chain.py --repo . --issue <id> --target-cmd "<cmd>" --json
```
*(Or from an installed plugin: `python ~/.gemini/config/plugins/shuharispec/skills/flow/scripts/stage_chain.py ...`)*

- **Authorized (`allowed: true`):** Execute non-skippable intermediate guards (`/estimates`, `/dev check` + `/refin sync`, `/qa check`), bundle remote Git/GitLab writes + KPI anchor stamps + `[Flow/Chain]` note into **one consolidated `1 OK Gate`**.
- **Blocked (`allowed: false`):** Stop with zero remote mutations and show `missingRoles` + public `responsibleContacts` (or `pauseStage` if deliverables are missing, or `/team init` if `.agents/team-map.json` is absent).
