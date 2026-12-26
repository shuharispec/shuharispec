# Living Feature Specs ("Current Photo")

This directory holds the **Living Feature Specs** — the canonical, current-state documentation of implemented functional capabilities, aligned with `.agents/rules/kanban-workflow.md` and the `/refin` skill (`.agents/skills/refin/SKILL.md`).

## Elastic 2-Level Hierarchy

- **Simple domain** (<= ~250 lines and <= 3 capabilities): `docs/features/<domain>.md`
- **Composite domain** (> ~250 lines or > 3 independent capabilities):
  - `docs/features/<domain>/_index.md` (domain overview, shared actors/entities, capabilities map)
  - `docs/features/<domain>/<capability>.md` (detailed current behavior, consolidated BDD scenarios, business rules, interfaces, and `Related Stories`)

## Environment Synchronization (Git-Coupled)

- **Never edit `docs/features/` during `Refin` or `Prototype` on `main`.** Upstream stages express changes only as Deltas in Kanban User Stories (and optional transient `docs/specs/issue-<id>.md`).
- **Update `docs/features/` on the delivery branch (`feature/<id>-<slug>`)** during `/dev finish` (via `/refin sync <id>`) before merging into `dev`/QA. For `fix/*` and `hotfix/*`, only update `docs/features/` if business behavior or contracts change.
- **Change history lives in Git (`git log -p docs/features/<path>`):** avoid inline `Related Stories` footer tables to prevent merge conflicts across parallel branches.
- Because `docs/features/` travels atomically with the code in Git (under the `app` profile):
  - **Local** (`feature/*`) reflects the local work-in-progress photo.
  - **Dev** (`origin/dev`) reflects the exact photo integrated in Dev for QA.
  - **Staging** (`origin/main`) reflects only the features approved in QA and selectively promoted.
  - **PreProd** (`vX.Y.Z-rc.N`) and **Prod** (`vX.Y.Z`) each reflect their exact immutable release photo.

Use `/refin photo --env <local|dev|staging|preprod|prod>` or `/refin photo --diff prod..staging` to inspect or compare environment photos without switching branches.
