# Feature: Hub & Satellite Multi-Project Portfolio Governance (`/portfolio`)

- **Domain:** `portfolio-hub`
- **Status:** Active
- **Last Synced Story:** `#8`

---

## 1. Purpose & Actors
Provides multi-repository portfolio governance using a **Hub & Satellite** architecture while preserving full satellite autonomy over `D1–D4` / Fibonacci SP estimates (`/estimates`) and delivery target dates.

- **Actors:** Portfolio Owner / Delivery Lead, Satellite Maintainer, AI Agent (`orchestrator`).

---

## 2. Consolidated Behaviors & Contracts

### 2.1 Hub & Satellite Configuration (`project-config.schema.json`)
- Top-level `role` (`"standalone" | "hub" | "satellite"`, defaults to `"standalone"` when omitted for full backward compatibility).
- `hub`: `{ id, localPath, kanban }` used by satellite repositories.
- `portfolio`: `{ satellites[], resourceLimits: { defaultWipLimit, perUser } }` used by Hub repositories.
- Schemas: `kit/schemas/project-config.schema.json`, `kit/schemas/portfolio-objectives.schema.json`, `kit/schemas/portfolio-snapshot.schema.json`.

### 2.2 `/portfolio` CLI (`init`, `link`, `sync`)
- **Zero Kit Replication:** Hub repositories consume `/portfolio` via the ShuhariSpec plugin or workspace (`kitMode`) without copying skill scripts into the Hub repo.
- **`/portfolio init`:** Scaffolds `docs/portfolio/objectives.json`, `docs/portfolio/snapshots/.gitkeep`, and `docs/portfolio/README.md`, and sets `role: "hub"` in `.agents/project-config.json`.
- **`/portfolio link`:** Idempotently registers or updates a satellite in `portfolio.satellites[]` (`id`, `name`, `localPath`, `kanban`, `velocitySpPerWeek`).
- **`/portfolio sync`:** Read-only on-demand pull merging local satellite data (`docs/metrics/estimates.jsonl` for `spBaseline`/`spRevised`, public `.agents/team-map.json` only — never `.agents/team-contacts.local.json`) with remote Kanban issues (`gitlab` adapter via `glab api`).
  - Writes immutable timestamped snapshots (`docs/portfolio/snapshots/YYYY-MM-DDTHH-MM-SSZ.json`) and computes baseline-vs-current drift (`spBaseline`, `spRevised`, `stage`, `priority`, `dueDate` + `deltaDays`).
  - **Offline / Unreachable Fallback:** Falls back to the satellite's latest cached snapshot entry with `status: "cached"` and a `staleWarning` instead of aborting.
  - Supports `--mock` fixture mode and `--offline` mode.
