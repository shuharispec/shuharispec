# Feature: Role-Gated Direct Stage Chaining

- **Domain:** `stage-chaining`
- **Capability:** `overview`
- **Status:** `Active`
- **Last Synced Story:** `#36`

---

## 1. Purpose & Scope
Allows multi-role practitioners to invoke a downstream ShuhariSpec stage command directly (`/proto start`, `/proto build`, `/dev start`, `/qa start`, `/release staging|validate|rc|prod`) from an earlier Kanban stage when they hold all responsible roles for the intermediate stages in `.agents/team-map.json`.

- **In Scope:** Deterministic actor and role-ownership validation (`kit/skills/flow/scripts/stage_chain.py`), public acting-user resolution (`resolve_actor` in `kit/scripts/generate_team_map.py`), Smart Upstream Collapse, Chain-Safe deliverable checks, non-skippable guardrails, KPI anchor label stamping (`Refin`, `Done`), and consolidated `[Flow/Chain]` audit notes under a single `1 OK Gate`.
- **Out of Scope / Boundaries:** Autonomous code generation without commits ("zero-to-prod" autopilot), standalone `/goto` or `/dev build` commands, bypassing `1 OK Gate` on remote writes or Production `vX.Y.Z` safety checks, and external directory sync (LDAP/AD).

## 2. Actors & Permissions
| Actor / Role | Allowed Actions | Restrictions / Guardrails |
| :--- | :--- | :--- |
| **Multi-Role Practitioner** | Invoke downstream stage commands directly across stages where they hold at least one required role | Forward-only (`current_idx < target_idx`); fail-closed if `.agents/team-map.json` is absent or actor is unresolved |
| **Stage Owners (`Business`, `PO`, `UX`, `TechLead`, `Dev`, `QA`, `DevOps`)** | Own their canonical Kanban stages and appear in public denial notices when missing | Never expose `.agents/team-contacts.local.json` PII in `stage_chain.py` output or GitLab notes |

## 3. Current Behavior (Consolidated BDD / Gherkin)

### Behavior 1: Authorized Upstream Jump with Smart Upstream Collapse
- **Given** an issue is in `Refin` (or earlier) with `needs-prototype: false` and the acting user holds `["PO", "TechLead", "Dev"]`
- **When** `/dev start <id>` runs
- **Then** `stage_chain.py` omits `ProtBacklog`/`Prototype`, runs `/refin check` + `/estimates` (`sp_baseline`), skips ephemeral `refin/*` MRs, cuts `feature/<id>-*` from clean `main`, and bundles KPI anchor stamping + `[Flow/Chain]` note into one consolidated `1 OK Gate`

### Behavior 2: Authorized Downstream Chaining Enforces Technical Gates
- **Given** an issue is in `Development` with commits on `feature/<id>-*` and the acting user holds `["Dev", "QA"]`
- **When** `/qa start <id>` runs
- **Then** `/dev check` (`/verify` + mock hygiene) and `/refin sync <id>` execute first; if checks fail, execution halts at `Development` with zero remote mutations, otherwise `/dev finish` and `/qa start` bundle under one `1 OK Gate`

### Behavior 3: Role Ownership Denial & Fail-Closed Team Map Check
- **Given** `.agents/team-map.json` is missing, or the acting user lacks a required intermediate role
- **When** a downstream stage command is invoked ahead of the issue's current stage
- **Then** `stage_chain.py` returns `allowed: false` with actionable guidance (`/team init` or `missingRoles` + public `responsibleContacts`) and aborts before any Git or GitLab write

### Behavior 4: Chain-Safe Pause on Missing Deliverables
- **Given** an issue lacks required intermediate deliverables (e.g., no `feature/<id>-*` branch/commits before `QA`, or `needs-prototype: true` without a validated prototype)
- **When** a downstream command skips past that stage
- **Then** `stage_chain.py` returns `allowed: false` with `pauseStage` set to the incomplete stage so coding or prototyping is never bypassed

## 4. Business Rules & Invariants
- **BR-01 (Forward-Only):** Direct stage chaining allows forward progression only; backward defect flows use `/qa reject` or `/release validate`.
- **BR-02 (Multi-Holder Role Eligibility):** An actor satisfies a stage if they hold at least one role mapped to that stage in `STAGE_REQUIRED_ROLES`, regardless of whether other team members share that role.
- **BR-03 (Conditional Prototype Bypass):** `ProtBacklog` and `Prototype` are omitted when `needs-prototype: false` (unless targeting `Prototype` directly); `needs-prototype: true` without a prototype pauses at `Prototype`.
- **BR-04 (Profile Awareness):** Respects `.agents/project-config.json` `profile` (`app` vs. `toolkit`) for downstream MR targets and promotion rules.
- **BR-05 (KPI Anchor Integrity):** Crossing `Refin` or `Done` records those anchor stage labels sequentially before landing on the target stage so `/kpi` Lead Time (`Refin -> Done`) remains intact.
- **BR-06 (No PII Leak):** Actor resolution (`glab auth status` -> `git config user.name` -> `--user`) and `responsibleContacts` strictly read public `.agents/team-map.json` (`include_local=False`).

## 5. Interfaces, Data & UI References
- **Gatekeeper CLI:** `kit/skills/flow/scripts/stage_chain.py` (`--repo`, `--issue`, `--target-cmd`, `--current-stage`, `--user`, `--profile`, `--json`)
- **Actor Resolver:** `resolve_actor()` in `kit/scripts/generate_team_map.py` (`--resolve-actor`, `--user`)
- **Governance & Skills:** `kit/rules/kanban-workflow.md`, `kit/rules/gitlab-kanban.md`, `kit/skills/{flow,proto,dev,qa,release}/SKILL.md`
- **Process Guides:** `docs/guides/process-map.json`, `docs/guides/role-command-quick-reference.md`
