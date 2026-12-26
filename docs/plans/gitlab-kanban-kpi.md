# Plan: GitLab Kanban Process & Standalone KPI Dashboard

## 1. Overview

Implement a continuous **Kanban workflow** on GitLab Free (`gitlab.com/wladimir_l_com/mentorkit`) enforced automatically by AG Kit workspace rules, simulating a real cross-functional engineering team (Discovery → Delivery → Release) and generating a **standalone HTML KPI dashboard** directly from GitLab API data (`glab api`).

### Goals
1. **Always-On Tracking:** Every planning, refinement, prototyping, development, QA, and release activity is tracked as a GitLab Issue moving across 17 explicit Kanban stages.
2. **Real Team Simulation:** Role-based handoffs (`[PO]`, `[Refin]`, `[Proto]`, `[Dev]`, `[QA]`, `[Release]`), standardized Issue Templates, branch-per-issue + MR workflow, and WIP guardrails.
3. **Actionable Engineering KPIs:** Deterministic extraction of System Lead Time, Discovery Time, Delivery Cycle Time, Release Time, Weekly Throughput, WIP & Aging, Flow Efficiency (Active vs. Queue time), Bottleneck Heatmap, Bug/Rework Ratio, and MR Merge Time into a self-contained HTML report.

---

## 2. Project Type

**BACKEND / CLI TOOLING + STANDALONE HTML REPORT**
- Primary Agents: `backend-specialist` (Python CLI & GitLab API integration), `frontend-specialist` (standalone HTML KPI dashboard UI), `devops-engineer` (GitLab board bootstrap & templates), `test-engineer` (unit tests for KPI calculations).
- Target Platform: Windows (PowerShell 5.1) + GitLab Free (`glab` CLI).

---

## 3. Success Criteria

- [ ] All 15 Kanban column labels + 8 segmentation/impediment labels exist on `gitlab.com/wladimir_l_com/mentorkit` with consistent color coding.
- [ ] The GitLab Free Issue Board displays all 17 stages in exact order (`Open` → 15 label columns → `Closed`).
- [ ] Workspace rule `.agents/rules/gitlab-kanban.md` and `.agents/memory/MEMORY.md` enforce automatic board tracking and mutually exclusive label transitions (`--unlabel` + `--label`) across all future sessions.
- [ ] `.gitlab/issue_templates/` provides `Feature.md`, `Bug.md`, and `Chore.md` with Acceptance Criteria and Definition of Done.
- [ ] `python .agents/skills/gitlab-issues/scripts/kanban_kpi.py` fetches live data via `glab api` (with `--mock` fallback for offline testing) and generates a valid, self-contained `reports/kanban-kpi.html`.
- [ ] Unit tests verify Lead Time, Cycle Time, Percentiles (50th/85th), Flow Efficiency, Throughput, and Aging WIP math with 100% pass rate.

---

## 4. Tech Stack & Rationale

| Component | Technology | Rationale |
| :--- | :--- | :--- |
| **GitLab Integration** | Native `glab` CLI (`glab issue`, `glab api`) | Already installed; respects `@gitlab-issues` native CLI principle; handles auth & pagination cleanly. |
| **Bootstrap & KPI Engine** | Python 3 (standard library only: `subprocess`, `json`, `datetime`, `statistics`, `pathlib`) | Zero external pip dependencies; portable on Windows; fast JSON parsing of `resource_label_events`. |
| **Standalone HTML Report** | Single-file HTML5 + CSS3 + Inline SVG / Chart.js (with zero-network fallback) | Opens directly in any browser without a server; clean dark/light executive layout; follows design rules. |
| **Process Governance** | AG Kit Rule (`.agents/rules/gitlab-kanban.md`) + `MEMORY.md` | Always-active enforcement across every conversation. |

---

## 5. Kanban Board Specification (GitLab Free)

### 5.1 Board Columns (17 Stages in Order)

| # | Column / Label | Stage Group | Classification | Color | Description |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | `Open` *(built-in)* | Upstream | Queue | — | Brainstorm de ideias |
| 2 | `RefinBacklog` | Upstream | Queue | `#64748B` | Histórias planejadas e priorizadas para refinamento |
| 3 | `Refin` | Upstream | **Active** | `#0EA5E9` | Refinamento da história |
| 4 | `ProtBacklog` | Upstream | Queue | `#64748B` | Backlog de histórias a serem prototipadas |
| 5 | `Prototype` | Upstream | **Active** | `#0284C7` | Prototipação da história |
| 6 | `DevBacklog` | Downstream | Queue | `#475569` | Backlog de histórias a serem desenvolvidas |
| 7 | `Development` | Downstream | **Active** | `#2563EB` | Desenvolvimento da história |
| 8 | `QABacklog` | Downstream | Queue | `#475569` | Backlog de histórias a serem testadas |
| 9 | `QA` | Downstream | **Active** | `#D97706` | Execução dos testes e correções |
| 10 | `Done` | Downstream | Queue/Handoff | `#16A34A` | Desenvolvimento + QA concluídos |
| 11 | `StagingBacklog` | Release | Queue | `#64748B` | Aguardando validação em Staging |
| 12 | `StagingValidation` | Release | **Active** | `#0D9488` | Em validação em Staging |
| 13 | `StagingValidated` | Release | Queue/Handoff | `#059669` | Validado em Staging |
| 14 | `PreProdBacklog` | Release | Queue | `#64748B` | Aguardando validação em PreProd |
| 15 | `PreProdValidation` | Release | **Active** | `#0891B2` | Em validação em PreProd |
| 16 | `PreProdValidated` | Release | Queue/Handoff | `#15803D` | Validado em PreProd (pronto para Prod) |
| 17 | `Closed` *(built-in)* | Release | **Completed** | — | Entregue em Produção / Encerrada |

### 5.2 Auxiliary Labels (Non-Column, Used for KPIs)
- **Impediment:** `Blocked` (`#DC2626`) — pauses active flow time for Flow Efficiency calculation.
- **Type:** `type:feature` (`#2563EB`), `type:bug` (`#DC2626`), `type:chore` (`#64748B`), `type:docs` (`#0D9488`).
- **Priority:** `prio:high` (`#EA580C`), `prio:medium` (`#CA8A04`), `prio:low` (`#64748B`).

### 5.3 KPI Definitions
- **System Lead Time:** `issue.created_at` → `issue.closed_at` (Median & P85).
- **Discovery Time (Upstream):** First `RefinBacklog` → First `DevBacklog`.
- **Delivery Cycle Time (Downstream):** First `Development` → First `Done` (or `closed_at`).
- **Release Time:** First `Done` → `closed_at`.
- **Flow Efficiency (%):** `Active Time ÷ (Active Time + Queue Time + Blocked Time) × 100`.
- **Weekly Throughput:** Count of closed issues per ISO week, stacked by `type:*`.
- **WIP & Aging WIP:** Open issues in active columns, flagging items exceeding P85 Cycle Time.
- **Bottleneck Heatmap:** Mean & median dwell time per column across all 15 label stages.
- **Bug / Rework Ratio (%):** Closed `type:bug` ÷ Total closed issues.
- **MR Merge Time:** Median `mr.created_at` → `mr.merged_at`.

---

## 6. File Structure

```text
.\
├── gitlab-kanban-kpi.md                                   # This plan
├── .gitlab/
│   └── issue_templates/
│       ├── Feature.md                                     # User Story / Feature template
│       ├── Bug.md                                         # Bug report template
│       └── Chore.md                                       # Tech debt / Chore template
├── .agents/
│   ├── rules/
│   │   └── gitlab-kanban.md                               # Always-active Kanban & team simulation rule
│   ├── memory/
│   │   ├── MEMORY.md                                      # Add Kanban tracking convention index entry
│   │   └── project-conventions.md                         # Document GitLab Kanban workflow
│   └── skills/
│       └── gitlab-issues/
│           ├── SKILL.md                                   # Extended with 17-stage Kanban & KPI commands
│           └── scripts/
│               ├── bootstrap_board.py                     # Idempotent script: creates labels & board columns via glab api
│               ├── kanban_kpi.py                          # Fetches GitLab API data, computes KPIs, renders HTML
│               └── test_kanban_kpi.py                     # Unit tests for KPI math & HTML generation
└── reports/
    └── kanban-kpi.html                                    # Generated standalone KPI dashboard (gitignored or versioned)
```

---

## 7. Task Breakdown

### T1 — Setup Branch & Verify GitLab Authentication
- **Agent:** `devops-engineer` | **Skills:** `git`, `gitlab-issues`
- **Priority:** P0 | **Dependencies:** None
- **INPUT:** Current workspace (`.`) and `glab` CLI.
- **OUTPUT:** New branch `feat/gitlab-kanban-kpi` created (per `MEMORY.md` convention); `glab auth status` verified against `gitlab.com`.
- **VERIFY:** `git branch --show-current` returns `feat/gitlab-kanban-kpi` and `glab api user` returns authenticated user JSON.

### T2 — Create GitLab Board Bootstrap Script & Configure Board
- **Agent:** `backend-specialist` | **Skills:** `python-patterns`, `gitlab-issues`, `clean-code`
- **Priority:** P0 | **Dependencies:** T1
- **INPUT:** 15 column labels + 8 auxiliary labels specification (Section 5).
- **OUTPUT:** `.agents/skills/gitlab-issues/scripts/bootstrap_board.py` (idempotent: creates missing labels with colors/descriptions and appends all 15 lists to the default GitLab board in exact order).
- **VERIFY:** Run `python .agents/skills/gitlab-issues/scripts/bootstrap_board.py --dry-run` and then live run; `glab api projects/:id/boards` confirms all 15 lists in exact order.

### T3 — Create GitLab Issue Templates
- **Agent:** `project-planner` | **Skills:** `documentation-templates`
- **Priority:** P1 | **Dependencies:** T1
- **INPUT:** Real-team process requirements (PO/Refin/Dev/QA/Release checklists).
- **OUTPUT:** `.gitlab/issue_templates/Feature.md`, `Bug.md`, `Chore.md`.
- **VERIFY:** All 3 files exist with valid Markdown checklists and default `/label` quick actions (`RefinBacklog`, `type:*`).

### T4 — Create Workspace Rule & Update Memory + `@gitlab-issues` Skill
- **Agent:** `project-planner` | **Skills:** `gitlab-issues`, `memory-system`
- **Priority:** P1 | **Dependencies:** T2
- **INPUT:** 17-stage column list, mutual-exclusivity transition rule (`--unlabel` + `--label`), role-handoff comment format (`[PO]`, `[Refin]`, `[Proto]`, `[Dev]`, `[QA]`, `[Release]`), and branch/MR linking convention.
- **OUTPUT:**
  - `.agents/rules/gitlab-kanban.md` (always-active workflow rule)
  - Updated `.agents/skills/gitlab-issues/SKILL.md` (Kanban transition guide + KPI generation command)
  - Updated `.agents/memory/MEMORY.md` and `.agents/memory/project-conventions.md`
- **VERIFY:** Read back all updated files; confirm all 15 label names match Section 5.1 exactly (zero typos).

### T5 — Build Standalone HTML KPI Engine (`kanban_kpi.py`)
- **Agent:** `backend-specialist` + `frontend-specialist` | **Skills:** `python-patterns`, `clean-code`, `frontend-design`
- **Priority:** P1 | **Dependencies:** T2
- **INPUT:** GitLab REST API endpoints (`issues`, `resource_label_events`, `merge_requests`) + KPI formulas (Section 5.3).
- **OUTPUT:** `.agents/skills/gitlab-issues/scripts/kanban_kpi.py` supporting:
  - Live mode (`glab api` with automatic pagination)
  - `--mock` mode (generates realistic synthetic dataset for instant preview & testing)
  - `--output reports/kanban-kpi.html` (self-contained standalone HTML with Executive KPI cards, Cycle Time Scatterplot with P50/P85, Weekly Throughput stacked chart, Stage Bottleneck Heatmap, Flow Efficiency gauge, and Aging WIP table; strictly zero purple/violet hex codes).
- **VERIFY:** Run `python .agents/skills/gitlab-issues/scripts/kanban_kpi.py --mock` and live mode; verify `reports/kanban-kpi.html` is generated, non-empty, and valid HTML.

### T6 — Write Unit Tests for KPI Math & Parser
- **Agent:** `test-engineer` | **Skills:** `testing-patterns`, `verify-changes`
- **Priority:** P2 | **Dependencies:** T5
- **INPUT:** `kanban_kpi.py` metric functions (Lead Time, Cycle Time, Discovery/Release splits, Flow Efficiency with `Blocked` intervals, P50/P85 percentiles, Throughput grouping).
- **OUTPUT:** `.agents/skills/gitlab-issues/scripts/test_kanban_kpi.py` using Python `unittest`.
- **VERIFY:** `python -m unittest .agents/skills/gitlab-issues/scripts/test_kanban_kpi.py` passes with 0 failures.

---

## 8. Phase X: Final Verification Checklist

- [x] **Unit Tests:** `python .agents/skills/gitlab-issues/scripts/test_kanban_kpi.py -v` — 4/4 Pass.
- [x] **Bootstrap Dry-Run:** `python .agents/skills/gitlab-issues/scripts/bootstrap_board.py --dry-run` — 23 labels + 15 columns verified in exact order.
- [x] **Dashboard Verification:** `python .agents/skills/gitlab-issues/scripts/kanban_kpi.py --mock --output reports/kanban-kpi.html` — Generated cleanly (24 mock issues, zero purple/violet hex codes, self-contained inline SVG).
- [x] **Rule Consistency:** All 15 label names match across `gitlab-kanban.md`, `SKILL.md`, `bootstrap_board.py`, and `kanban_kpi.py` (covered by `test_stage_order_matches_bootstrap_columns`).
- [ ] **Live GitLab Sync (Pending User Auth):** Run `glab auth login --hostname gitlab.com`, then `python .agents/skills/gitlab-issues/scripts/bootstrap_board.py` and `python .agents/skills/gitlab-issues/scripts/kanban_kpi.py`.

## ✅ PHASE X COMPLETE (Local Implementation & Verification)
- Unit Tests: ✅ 4/4 Pass
- Bootstrap Dry-Run: ✅ Pass
- Standalone HTML Dashboard (`--mock`): ✅ Generated at `reports/kanban-kpi.html`
- Date: 2026-12-02
