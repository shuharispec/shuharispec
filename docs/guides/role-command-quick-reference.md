# Role Command Quick-Reference Guide (Kanban × DevOps × AI)

> **1-page cheat sheet** for teams running ShuhariSpec's 17-stage Kanban, Feature-Branch Promotion (`dev` + `main = Staging` + SemVer tags), Living Feature Specs (`docs/features/`), and symmetric AI-assisted workflows (`start` -> `check` -> `finish`).
>
> **Visual Process Diagrams (`app` profile):** [Process Quick-Reference (Markdown / Mermaid)](process-quick-reference.md) · [Interactive Process Map (Standalone HTML)](process-map.html)

---

## 1. The Universal 3-Step AI Loop (Hybrid Autonomy)

Every stage workflow follows the same predictable cadence:

| Step | Autonomy | What Happens |
| :--- | :--- | :--- |
| **`/<stage> start <id>`** | Automatic | Reads Issue (Delta) + `docs/features/` (Photo) + open concurrent issues, creates the right branch, moves card to active stage, and presents **Briefing + Pre-Analysis + Open Questions** in chat. |
| **`/<stage> check`** | Automatic | Runs **oriented self-review** in chat (acceptance criteria vs. diff/evidence, quality gates, `/verify`, mock hygiene, `/refin sync` readiness). |
| **`/<stage> finish <id>`** | **1 OK Gate** | Consolidates artifacts, displays the exact remote actions (`commit`, `push`, MR with `Refs #<id>`, `merge`, `tag`, `[Role]` note), and executes only after **1 explicit confirmation**. |

> **Role-Gated Direct Stage Chaining (`stage_chain.py`):** If you hold all responsible roles for intermediate stages in `.agents/team-map.json` (fail-closed if missing), you can invoke a downstream command directly (e.g., `/dev start <id>` from `Refin`, or `/qa start <id>` from `Development`). ShuhariSpec automatically validates role ownership and deliverable readiness (*Chain-Safe*), collapses ephemeral `refin/*` MRs in upstream, enforces `/estimates`, `/verify`, `/refin sync`, and KPI anchor stamps (`Refin`, `Done`), and bundles remote writes + a `[Flow/Chain]` note into **1 OK Gate**. Use `/flow chain <id> <cmd>` to dry-run eligibility anytime.

---

## 2. Cheat Sheet by Team Role (8 Roles)

| Role | Primary Kanban Stages | Stage Commands (Happy Path) | Typical Support Commands |
| :--- | :--- | :--- | :--- |
| **Business / Stakeholder** | `Open`, `Prototype`, `StagingValidation`, `PreProdValidation` | `/idea start` -> `/release validate staging` / `preprod` | `/photo --env prod`, `/photo --diff prod..staging`, `/brainstorm` |
| **Product Owner (PO)** | `Open` -> `RefinBacklog` -> `Refin`, `Staging/PreProd` | `/idea capture` -> `/refin start <id>` -> `/refin plan` -> `/refin check` -> `/refin finish <id>` | `/photo`, `/brainstorm`, `/flow board` |
| **UX / Product Designer** | `ProtBacklog` -> `Prototype` -> `DevBacklog` | `/proto init` -> `/proto start <id>` -> `/proto build` -> `/proto check` -> `/proto finish <id>` | `/preview`, `/pro open`, `/pro simplex`, `/pro navegacao` |
| **Tech Lead / Architect** | `Refin` (contracts), `Development` (MR review) | `/refin start <id>` -> `/dev check` | `/brainstorm`, `/orchestrate`, `/coordinate`, `/remember` |
| **Developer (Front/Back/Full)** | `DevBacklog` -> `Development` -> `QABacklog` | `/dev start <id>` -> *(code)* -> `/dev check` -> `/dev finish <id>` | `/create`, `/enhance`, `/debug`, `/test`, `/verify`, `/preview`, `/remember` |
| **QA (Manual + Automation)** | `QABacklog` -> `QA` -> `Done` | `/qa start <id>` -> `/qa check` -> `/qa finish <id>` *(or `/qa reject <id>`)* | `/photo --env dev`, `/test`, `/debug`, `/verify` |
| **SM / Delivery Lead** | Transversal (`Blocked`, WIP, metrics) | `/flow board` -> `/flow block <id>` / `unblock <id>` -> `/flow kpi` | `/kpi --open`, `/status` |
| **DevOps / Release Manager** | `Done` -> `Staging` -> `PreProd` -> `Closed` | `/release staging <ids>` -> `/release rc <vX.Y.Z-rc.N>` -> `/release prod <vX.Y.Z>` *(or `/release hotfix <id>`)* | `/deploy check`, `/deploy rollback`, `/photo --diff prod..staging` |

---

## 3. Environment & Living Photo Map (`app` Profile)

| Environment | Git Ref | Branch Lifecycle | Inspect Photo |
| :--- | :--- | :--- | :--- |
| **Local** | Working tree (`feature/<id>-*`) | Cut from clean **`main`** (never `dev`) | `/photo` |
| **Dev (QA)** | `origin/dev` | Merge `feature/* -> dev` (**keep branch alive!**) | `/photo --env dev` |
| **Staging** | `origin/main` | `/release staging <ids>` merges only `Done` branches -> **delete branch** + sync `main -> dev` | `/photo --env staging` |
| **PreProd** | Tag `vX.Y.Z-rc.N` | Cut on `main` from `StagingValidated` | `/photo --env preprod` |
| **Prod** | Tag `vX.Y.Z` | Cut on `main` from `PreProdValidated` (`Closed`) | `/photo --env prod` |

---

## 4. The 4 Bug & Hotfix Paths (At a Glance)

1. **QA Pre-Release Bug (`Dev`):** `/qa reject <parent>` opens `type:bug` in `Development` + adds `Blocked` to parent (`QA`). Dev runs `/dev start <bug>` (cuts `fix/<bug>` from **`feature/<parent>`**), merges into `feature/<parent>` -> `dev` (`Refs #<bug>`). On retest, `/qa finish <bug>` **closes directly** (excluded from release notes) and clears `Blocked` on parent.
2. **Staging / PreProd Bug:** Parent stays in `StagingValidation`/`PreProdValidation` + `Blocked`; `fix/<bug>` cuts from `main` (*fix-forward* or `git revert`); if `PreProd`, cut `vX.Y.Z-rc.(N+1)`.
3. **Normal Production Bug:** Independent `type:bug` cutting from `main`, traversing full flow (`Development` -> `Dev/QA` -> `Done` -> `Staging` -> `PreProd` -> `Closed`), included in release notes.
4. **Emergency Production Hotfix:** `/release hotfix <id>` cuts `hotfix/<id>` from latest stable **`vX.Y.Z`** tag -> patch tags `vX.Y.(Z+1)-rc.1` -> `vX.Y.(Z+1)` (`Closed`) -> **mandatory back-merge to `main` and `dev`**.
