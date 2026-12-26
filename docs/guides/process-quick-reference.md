# ShuhariSpec Process Quick-Reference Map (`app` Profile)

> **App Profile (dev + main = Staging + SemVer Tags) · 17 Kanban Stages · Symmetric AI Loop (start -> check -> finish)**
>
> **Generated file — do not edit manually.** Source of truth: [`docs/guides/process-map.json`](process-map.json).  
> Regenerate via `python .agents/scripts/generate_process_map.py` · Interactive view: [`process-map.html`](process-map.html) · By-role guide: [`role-command-quick-reference.md`](role-command-quick-reference.md).

---

## 1. Automation Markers & Golden Rules

| Marker | Meaning | When It Fires |
| :--- | :--- | :--- |
| ⚡ **`AUTO LOCAL`** | **Automatic Local / Chat** | Runs immediately in chat or local repo (briefing, self-review, local branch cut, board pull). |
| 🤖 **`CI AUTO`** | **Automatic CI (sync_kanban.py)** | Triggered automatically by .gitlab-ci.yml on branch push, MR merge, or SemVer tag push. |
| ✋ **`1 OK GATE`** | **1 Explicit Confirmation Gate** | Previews exact remote Git/GitLab commands (commit, push, MR, merge, tag, note) and waits for 1 explicit user OK. |

### Core Invariants (`app` Profile)

- **Upstream Read-Only Photo:** Never edit docs/features/ in Discovery, Refinement, or Prototype. Write Deltas only; consolidate on the delivery branch via /refin sync during /dev finish.
- **Clean Branch Origin:** Always cut feature/*, fix/*, and chore/* from clean main (never from dev). Pre-release QA bugs cut from feature/<parent>; emergency hotfixes cut from latest vX.Y.Z tag.
- **Keep feature/* Alive in QA:** Merging feature/* -> dev deploys to Dev/QA while keeping feature/* alive so /release staging selectively promotes only Done branches to main.
- **Refs #<id> (Never Closes):** Always reference issues with Refs #<id> in MRs so GitLab never closes cards prematurely before the Production SemVer tag (vX.Y.Z).
- **Role-Gated Direct Stage Chaining:** Invoking a downstream command (/proto start, /dev start, /qa start, /release ...) automatically chains intermediate stages via stage_chain.py only if you hold all intermediate roles in .agents/team-map.json, keeping /estimates, /verify, /refin sync, KPI anchors, and 1 OK Gate intact.

---

## 2. Process Stages, Commands & Artifacts (Input -> Output)

```mermaid
flowchart LR
    subgraph Z1["Upstream"]
        direction LR
        S1["1. Discovery\n[Open - RefinBacklog]\nCmd: /idea start, /idea capture\nIN: Business Idea / Stakeholder Need\nOUT: Discovery Briefing (Chat)"]
        S2["2. Refinement\n[Refin - ProtBacklog]\nCmd: /refin start, /refin plan, /refin check\nIN: GitLab Issue (RefinBacklog)\nOUT: INVEST/BDD User Story (Delta)"]
        S3["3. Prototyping\n[Prototype - DevBacklog]\nCmd: /proto init, /proto start, /proto build\nIN: Refined Story (needs-prototype: true)\nOUT: docs/prototypes/issue-id/ & Mock UI"]
    end
    subgraph Z2["Downstream"]
        direction LR
        S4["4. Development\n[Development - QABacklog]\nCmd: /dev start, /dev check, /dev finish\nIN: Ready User Story (DevBacklog)\nOUT: Real API & UI Code + Tests (Mocks Stripped)"]
        S5["5. QA Validation (Dev)\n[QA - Done]\nCmd: /qa start, /qa check, /qa finish\nIN: Deployed Dev Environment (origin/dev)\nOUT: BDD Test Script & Evidence Matrix"]
    end
    subgraph Z3["Release Pipeline"]
        direction LR
        S6["6. Release Pipeline\n[StagingBacklog - StagingValidation - StagingValidated - PreProdBacklog - PreProdValidation - PreProdValidated - Closed]\nCmd: /release staging, /release validate, /release rc\nIN: Approved Done Branches (feature/*)\nOUT: Staging Build (main) + Synced dev"]
    end
    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> S5
    S5 --> S6
```

---

## 3. Git Branch Topology & Auto Commit / Merge / CI Points (`app` Profile)

```mermaid
flowchart LR
    subgraph MAIN["main (Staging & Release Tags)"]
        M0["Clean main baseline"]
        M1["Merge refin/* -> main (CI: ProtBacklog/DevBacklog)"]
        M2["Merge proto/* -> main (CI: DevBacklog)"]
        M3["Selective Merge Done feature/* -> main (1 OK + CI: StagingBacklog)"]
        M4["Tag vX.Y.Z-rc.N (1 OK + CI: PreProdBacklog)"]
        M5["Tag vX.Y.Z (1 OK + CI: Closed)"]
        M0 --> M1 --> M2 --> M3 --> M4 --> M5
    end
    subgraph UP["Upstream Branches (Deleted on Merge)"]
        U1["refin/id-slug (Auto cut + CI push + 1 OK MR)"]
        U2["proto/id-slug (Auto cut + CI push + 1 OK MR)"]
    end
    subgraph FEAT["Delivery Branch (Kept Alive in QA)"]
        F1["feature/id-slug (Auto cut from main)"]
        F2["/refin sync + Commit + MR -> dev (1 OK, Refs #id)"]
        F3["QA Approved: feature/id-slug stays alive for Staging"]
        F1 --> F2 --> F3
    end
    subgraph DEV["dev (QA Integration Environment)"]
        D1["Merge feature/* -> dev (CI deploy:dev -> QABacklog)"]
        D2["QA Validation in Dev (/qa start -> check -> finish)"]
        D3["Sync main -> dev after Staging promotion"]
        D1 --> D2 --> D3
    end
    M0 -.-> U1
    U1 --> M1
    M1 -.-> U2
    U2 --> M2
    M2 -.-> F1
    F2 --> D1
    D2 -.-> F3
    F3 --> M3
    M3 -.-> D3
```

---

## 4. Stage-by-Stage Quick-Reference Matrix

| # | Stage & Kanban States | Essential Commands | Complementary Commands | Input -> Output Artifacts | Branch & Auto Commit / Merge Points |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | **Discovery**<br>`Open` → `RefinBacklog`<br>_Business, PO_ | `/idea start <topic>` (⚡ `AUTO LOCAL`)<br>`/idea capture` (✋ `1 OK GATE`) | `/brainstorm <topic>`<br>`/photo --env prod`<br>`/flow board` | **IN:** Business Idea / Stakeholder Need; docs/features/ (Read-Only Photo); Open GitLab Board Items<br>**OUT:** Discovery Briefing (Chat); GitLab Issue (Open or RefinBacklog); [PO] Prioritization Note | **Branch:** `None (board only)` (`—` → `—`)<br>✋ Create issue (glab issue create) → Publishes card in Open or RefinBacklog with type:* and prio:* |
| 2 | **Refinement**<br>`Refin` → `ProtBacklog`<br>_PO, Tech Lead_ | `/refin start <id>` (⚡ `AUTO LOCAL`)<br>`/refin plan` (⚡ `AUTO LOCAL`)<br>`/refin check` (⚡ `AUTO LOCAL`)<br>`/refin finish <id>` (✋ `1 OK GATE`) | `/photo [domain]`<br>`/brainstorm`<br>`/flow board` | **IN:** GitLab Issue (RefinBacklog); docs/features/ (Read-Only Photo); Open Concurrent Domain Issues<br>**OUT:** INVEST/BDD User Story (Delta); docs/specs/issue-<id>.md (Optional); [Refin] Scope-Locked Note | **Branch:** `refin/<id>-<slug>` (`main` → `main (+ sync dev)`)<br>⚡ Cut refin/<id>-* from main → Swaps card RefinBacklog -> Refin<br>🤖 Push refin/<id>-* → sync_kanban.py ensures Refin stage<br>✋ Commit, push & MR -> main (Refs #<id>) → Publishes transient spec & locks scope<br>🤖 Merge refin/* -> main (+ sync dev) → Moves Refin -> ProtBacklog (UI) or DevBacklog; deletes branch |
| 3 | **Prototyping**<br>`Prototype` → `DevBacklog`<br>_UX, PO, Dev_ | `/proto init` (⚡ `AUTO LOCAL`)<br>`/proto start <id>` (⚡ `AUTO LOCAL`)<br>`/proto build <target>` (⚡ `AUTO LOCAL`)<br>`/proto check` (⚡ `AUTO LOCAL`)<br>`/proto finish <id>` (✋ `1 OK GATE`) | `/preview`<br>`/pro open`<br>`/pro simplex`<br>`/pro navegacao` | **IN:** Refined Story (needs-prototype: true); docs/specs/issue-<id>.md; DESIGN.md & COMPONENTS.md<br>**OUT:** docs/prototypes/issue-<id>/ & Mock UI; Updated COMPONENTS.md & Showcase; [Proto] Validated UX & Contract Note | **Branch:** `proto/<id>-<slug>` (`main` → `main (+ sync dev)`)<br>⚡ Cut proto/<id>-* from main → Swaps card ProtBacklog -> Prototype<br>🤖 Push proto/<id>-* → sync_kanban.py ensures Prototype stage<br>✋ Commit, push & MR -> main (Refs #<id>) → Validates UI fields, states & contracts before backend API<br>🤖 Merge proto/* -> main (+ sync dev) → Moves Prototype -> DevBacklog; deletes branch |
| 4 | **Development**<br>`Development` → `QABacklog`<br>_Dev, Tech Lead_ | `/dev start <id>` (⚡ `AUTO LOCAL`)<br>`/dev check` (⚡ `AUTO LOCAL`)<br>`/dev finish <id>` (✋ `1 OK GATE`) | `/refin sync <id>`<br>`/verify`<br>`/test`<br>`/debug`<br>`/create / /enhance`<br>`/remember` | **IN:** Ready User Story (DevBacklog); docs/features/ (Current Photo); Transient Spec & Prototype Artifacts<br>**OUT:** Real API & UI Code + Tests (Mocks Stripped); Synced docs/features/ (Living Photo Updated); MR -> dev (Refs #<id>) + [Dev] Note | **Branch:** `feature/<id>-<slug>` (`main (NEVER dev)` → `dev (KEEP feature/* alive)`)<br>⚡ Cut feature/<id>-* from clean main → Swaps card DevBacklog -> Development<br>🤖 Push feature/<id>-* → sync_kanban.py ensures Development stage<br>✋ /refin sync, commit, push & MR -> dev (Refs #<id>) → Bundles code + updated docs/features/ atomically for review<br>🤖 Merge feature/* -> dev (deploy:dev) → Moves Development -> QABacklog; KEEPS feature/* branch alive |
| 5 | **QA Validation (Dev)**<br>`QA` → `Done`<br>_QA, SM_ | `/qa start <id>` (⚡ `AUTO LOCAL`)<br>`/qa check` (⚡ `AUTO LOCAL`)<br>`/qa finish <id>` (✋ `1 OK GATE`)<br>`/qa reject <id>` (✋ `1 OK GATE`) | `/photo --env dev`<br>`/test`<br>`/flow block / unblock`<br>`/kpi --open` | **IN:** Deployed Dev Environment (origin/dev); Dev Living Photo (/photo --env dev); Story BDD Criteria + [Dev] Handoff Note<br>**OUT:** BDD Test Script & Evidence Matrix; Approved Card (Done) + [QA] Note; Or Linked type:bug + Parent Blocked | **Branch:** `origin/dev (validated)` (`feature/<id>-* (alive)` → `Awaiting /release staging`)<br>⚡ Pull QABacklog -> QA → Starts Dev validation against origin/dev<br>✋ Approve QA -> Done (or Reject -> type:bug) → Marks feature/<id>-* eligible for selective promotion to main |
| 6 | **Release Pipeline**<br>`StagingBacklog` → `StagingValidation` → `StagingValidated` → `PreProdBacklog` → `PreProdValidation` → `PreProdValidated` → `Closed`<br>_DevOps, PO, Business, SM_ | `/release staging <ids>` (✋ `1 OK GATE`)<br>`/release validate staging\|preprod` (✋ `1 OK GATE`)<br>`/release rc <vX.Y.Z-rc.N>` (✋ `1 OK GATE`)<br>`/release prod <vX.Y.Z>` (✋ `1 OK GATE`) | `/release hotfix <id>`<br>`/photo --diff prod..staging`<br>`/deploy check / rollback`<br>`/flow kpi` | **IN:** Approved Done Branches (feature/*); Functional Diff (/photo --diff prod..staging); Homologation Sign-Off (PO / Business)<br>**OUT:** Staging Build (main) + Synced dev; Immutable SemVer Tags (rc.N -> vX.Y.Z); Release Notes + Closed Issues | **Branch:** `main + SemVer tags` (`Done feature/* -> main` → `vX.Y.Z-rc.N -> vX.Y.Z`)<br>✋ Selective merge Done feature/* -> main + sync main -> dev → Deletes feature/* and prevents unapproved dev work from leaking to Staging<br>🤖 Push main (deploy:staging) → sync_kanban.py moves Done -> StagingBacklog<br>🤖 Push tag vX.Y.Z-rc.N (deploy:preprod) → After 1 OK tag push, sync_kanban.py moves StagingValidated -> PreProdBacklog<br>🤖 Push tag vX.Y.Z (deploy:prod) → After 1 OK tag push, sync_kanban.py closes PreProdValidated -> Closed |

---

## 5. The 4 Bug & Hotfix Paths (`app` Profile)

| # | Path | Trigger | Branch Origin | Branch & Merge Flow | Kanban Outcome |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | **QA Pre-Release Bug (Dev)** | `/qa reject <parent>` | `feature/<parent>-*` | `fix/<bug>-<slug>` · fix/<bug> -> feature/<parent> -> dev (Refs #<bug>) | Parent stays QA + Blocked; on approved retest, /qa finish <bug> closes bug directly (Closed, excluded from release notes) and unblocks parent. |
| 2 | **Staging / PreProd Bug** | `/release validate staging\|preprod` | `main` | `fix/<bug>-<slug>` · Fix-forward -> main (+ sync dev), or git revert to hold feature; cut vX.Y.Z-rc.(N+1) if in PreProd | Parent stays StagingValidation / PreProdValidation + Blocked until fix validates. |
| 3 | **Normal Production Bug** | `/dev start <bug>` | `main` | `fix/<bug>-<slug>` · Full app flow: dev (QA) -> main (Staging) -> vX.Y.Z-rc.N -> vX.Y.Z | Independent type:bug traversing Development -> QABacklog -> QA -> Done -> Staging -> PreProd -> Closed; included in release notes. |
| 4 | **Emergency Production Hotfix** | `/release hotfix <id>` | `Latest stable tag vX.Y.Z` | `hotfix/<id>-<slug>` · Patch tags vX.Y.(Z+1)-rc.1 -> vX.Y.(Z+1) + MANDATORY back-merge to main and dev | Express track (Development -> PreProdBacklog -> Closed); delete hotfix/* after back-merge and notify open feature/* branches. |
