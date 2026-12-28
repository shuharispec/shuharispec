# Transient Refinement Spec — Issue #8: Hub & Satellite Portfolio Governance (`/portfolio`)

- **Parent / Slice A Issue:** `#8` (`feat(portfolio): add Hub & Satellite multi-project portfolio governance and /portfolio roadmap`)
- **Slice B Child Issue:** `#9` (`feat(portfolio): CPM engine, strategic prioritization, shared-resource alerts and dual-view roadmap (Slice B)`)
- **Target Living Feature Spec:** `docs/features/portfolio-hub.md` *(new; DO NOT edit until `/dev finish` via `/refin sync`)*
- **Impacted Living Feature Specs:** `docs/features/setup-and-onboarding.md`
- **Prototyping Flag:**
  - **Slice A (`#8`):** `needs-prototype: false` (schema, CLI, `/setup`, `/portfolio init|link|sync`)
  - **Slice B (`#9`):** `needs-prototype: true` (interactive Dual-View HTML + SVG Roadmap UI)
- **Status:** Refined (Ready for `/refin check` & `/refin finish`)

---

## 1. Locked Architectural Decisions

| # | Decision Point | Locked Choice |
| :--- | :--- | :--- |
| **1** | **Delivery Slicing** | Split into **2 thin slices (~21 SP each)**: **Slice A (`#8`)** Hub Foundation & On-Demand Sync (`sp:21`), **Slice B (`#9`)** CPM, Strategic Prioritization, Shared-Resource Alerts & Dual-View Roadmap (`sp:21`). |
| **2** | **Schema Shape** | **Flat top-level keys** in `kit/schemas/project-config.schema.json`: `role` (`"standalone" \| "hub" \| "satellite"`, defaults to `"standalone"` when omitted), `hub`, and `portfolio`. Fully backward-compatible. |
| **3** | **CPM Missing Dates** | **Hybrid:** Official source is satellite `due_date` / `milestone.due_date`. If absent and `satellites[].velocitySpPerWeek` is configured, compute projected duration (`SP / velocitySpPerWeek`) and render dashed (`projected`). Otherwise flag as `unscheduled` (shown in dependency graph with warning, excluded from date-based critical path). |
| **4** | **Satellite Sync Source** | **Both (`localPath` + remote Kanban API):** Read `project-config.json`, `docs/metrics/estimates.jsonl`, and `.agents/team-map.json` from `localPath` when available, merged with live open issues/milestones/due dates/assignees from the satellite's configured Kanban provider (`glab` / GitLab API, etc.). Graceful fallback to latest cached snapshot + staleness warning when offline/unreachable. |
| **5** | **Shared-Resource Conflict Rule** | **Hybrid (`assignees`-only scope):** Map satellite issue `assignees` to canonical `.agents/team-map.json` user `id`. Default `wipLimit = 2` concurrent active items across distinct satellites with overlapping date windows (overridable per user in `portfolio.resourceLimits`). Severity **`HIGH`** when `>= 2` overlapping items are on the Critical Path; **`MEDIUM`** when exceeding `wipLimit` off the Critical Path. |
| **6** | **Hub Bootstrap in `/setup`** | **Local-first:** Initialize target Hub directory (`shuharispec init --role hub --target <dir>`) and `docs/portfolio/` scaffolding without copying kit internals; print ready-to-run `git` / `glab repo create` commands behind a `1 OK Gate`. |
| **7** | **Script Path Resolution (`#4`)** | All `/portfolio` scripts resolve paths relative to `__file__` / skill root rather than hardcoding `.agents/skills/`. |

---

## 2. Data Contracts & Schemas

### 2.1 `kit/schemas/project-config.schema.json` Extensions (Slice A)

Add optional top-level properties (preserving 100% backward compatibility with existing `standalone` configs):

```json
{
  "role": "hub",
  "hub": {
    "id": "brand-and-ops",
    "localPath": "../brand-and-ops",
    "kanban": { "provider": "gitlab", "project": "shuharispec/brand-and-ops" }
  },
  "portfolio": {
    "satellites": [
      {
        "id": "content-studio",
        "name": "Content Studio",
        "localPath": "../content-studio",
        "kanban": { "provider": "gitlab", "project": "shuharispec/content-studio" },
        "velocitySpPerWeek": 13
      }
    ],
    "resourceLimits": {
      "defaultWipLimit": 2,
      "perUser": {
        "wladimir": { "wipLimit": 3 }
      }
    }
  }
}
```

- `role`: enum `["standalone", "hub", "satellite"]` (default `"standalone"`).
- `hub`: used when `role == "satellite"`.
- `portfolio`: used when `role == "hub"`.

### 2.2 `docs/portfolio/objectives.json` (Hub Source of Truth — Slice A)

Validated by `kit/schemas/portfolio-objectives.schema.json`:

```json
{
  "schemaVersion": 1,
  "objectives": [
    {
      "id": "OBJ-1",
      "title": "Launch ShuhariSpec Ecosystem",
      "weight": 100,
      "targetDate": "2027-03-31",
      "items": [
        { "satellite": "content-studio", "issueId": 15, "kind": "epic" }
      ]
    }
  ],
  "dependencies": [
    {
      "from": { "satellite": "brand-and-ops", "issueId": 12 },
      "to": { "satellite": "content-studio", "issueId": 15 },
      "type": "blocks",
      "note": "Brand guide must be locked before landing page assets"
    }
  ]
}
```

### 2.3 Immutable Snapshots (`docs/portfolio/snapshots/YYYY-MM-DDTHH-MM-SSZ.json`) (Slice A)

Validated by `kit/schemas/portfolio-snapshot.schema.json`:

```json
{
  "schemaVersion": 1,
  "capturedAt": "2026-12-28T20:00:00Z",
  "hub": "brand-and-ops",
  "satellites": {
    "content-studio": {
      "status": "live",
      "staleWarning": null,
      "sources": { "local": true, "remote": true },
      "velocitySpPerWeek": 13,
      "team": [
        { "id": "wladimir", "name": "Wladimir", "handles": { "gitlab": "wladimir_l_com" } }
      ],
      "issues": [
        {
          "id": 15,
          "title": "Landing page launch",
          "state": "opened",
          "stage": "Development",
          "priority": "prio:high",
          "spBaseline": 8,
          "spRevised": null,
          "dueDate": "2027-01-15",
          "milestone": { "title": "v1.0", "dueDate": "2027-01-20" },
          "assignees": ["wladimir_l_com"],
          "canonicalAssignees": ["wladimir"]
        }
      ]
    }
  },
  "drift": {
    "comparedTo": "2026-12-21T20:00:00Z",
    "changes": [
      { "satellite": "content-studio", "issueId": 15, "field": "dueDate", "baseline": "2027-01-10", "current": "2027-01-15", "deltaDays": 5 }
    ]
  }
}
```

- **Offline / Unreachable Fallback:** If remote API fails and `localPath` is unavailable (or partially unavailable), copy the satellite entry from the latest snapshot with `"status": "cached"` and `"staleWarning": "Satellite unreachable at <timestamp>; using cached snapshot from <prevTimestamp>"`.
- **Autonomy Invariant:** `/portfolio sync` is strictly read-only on satellites.

---

## 3. Slice Breakdown & Responsibilities

### Slice A (`#8`) — Hub Foundation & On-Demand Sync (`sp:21`, `needs-prototype: false`)
1. **Schema & CLI:**
   - Extend `kit/schemas/project-config.schema.json` with `role`, `hub`, `portfolio`.
   - Add `kit/schemas/portfolio-objectives.schema.json` and `kit/schemas/portfolio-snapshot.schema.json`.
   - Register `portfolio` in `PLUGIN_SKILLS` (`bin/adapters/`) and add `--role hub|satellite|standalone` support in `bin/cli.js` (`init`, `doctor`).
2. **`/setup` Hub Proposal (Local-First):**
   - Update `kit/skills/setup/SKILL.md` interview to ask/detect project role (`standalone`, `hub`, `satellite`).
   - When `hub` or multi-repo ecosystem is selected without a Hub, propose initializing a dedicated Hub folder locally (`docs/portfolio/objectives.json`, `docs/portfolio/snapshots/`, `.agents/project-config.json` with `role: "hub"`, zero kit replication) and print `git`/`glab repo create` commands behind `1 OK Gate`.
3. **`/portfolio` Core Commands (`init`, `link`, `sync`):**
   - `portfolio.py init`: Scaffolds `docs/portfolio/` (`objectives.json`, `snapshots/.gitkeep`, `README.md`) and validates `role: "hub"`.
   - `portfolio.py link --satellite <id> [--local-path <path>] [--provider gitlab] [--project <slug>] [--velocity <sp/wk>]`: Registers satellite in Hub `.agents/project-config.json` (and optionally links `hub` in satellite's config when `--local-path` is present).
   - `portfolio.py sync [--satellite <id>] [--offline]`: Runs hybrid local + remote adapters (`local_adapter.py`, `gitlab_adapter.py`), writes immutable snapshot, and computes baseline-vs-current SP & due-date drift.

### Slice B (`#9`) — CPM Engine, Prioritization, Conflict Alerts & Dual-View Roadmap (`sp:21`, `needs-prototype: true`)
1. **CPM Engine (`cpm_engine.py`):**
   - Builds DAG from `objectives.json` (`dependencies`: `blocks` / `depends_on`) + latest snapshot issues.
   - Detects cycles (fails fast with actionable cycle path).
   - Resolves node dates via **Hybrid Rule**: `dueDate` / `milestone.dueDate` → `projected` (`SP / velocitySpPerWeek`) → `unscheduled` (warning, excluded from date-based critical path).
   - Computes Early Start/Finish, Late Start/Finish, Slack, and `isCriticalPath`.
2. **Strategic Prioritization & `1 OK Gate` (`prioritize.py`):**
   - Ranks satellite items by Business Objective weight × Critical Path boost.
   - Dry-run outputs ranked table + exact remote Kanban mutation commands (`glab issue update <id> --unlabel ... --label prio:*` + `[Hub]` handoff note).
   - `--apply` executes cross-repo mutations only after **1 explicit confirmation**.
3. **Shared-Resource Conflict Detector (`resource_conflicts.py`):**
   - Maps issue `assignees` to canonical `.agents/team-map.json` `id`.
   - Flags overlapping date windows across distinct satellites:
     - `HIGH`: `>= 2` overlapping Critical Path items for the same user `id`.
     - `MEDIUM`: overlapping active items `> wipLimit` (default `2`, overridable in `portfolio.resourceLimits.perUser.<id>.wipLimit`).
4. **Dual-View Graphical Roadmap (`roadmap_html.py`, `roadmap_svg.py`, `roadmap_md.py`):**
   - Standalone zero-dependency interactive HTML (`reports/portfolio-roadmap.html`):
     - **Macro View:** Multi-satellite swimlane timeline, solid (`dated`) vs. dashed (`projected`) bars, cross-repo dependency arrows, highlighted Critical Path, staleness & conflict banners.
     - **Detailed View:** Interactive drill-down filterable by Business Objective, Satellite, Owner, Critical Path, and Schedule/SP Drift.
   - Deterministic static vector SVG (`docs/portfolio/roadmap.svg`) + Markdown summary (`docs/portfolio/ROADMAP.md`).
   - Supports `--mock` fixture mode and `en` / `pt-BR` localization.

---

## 4. Estimation Summary (`/estimates` D1–D4)

- **Slice A (`#8`):** `D1=8.5, D2=4.5, D3=5.0, D4=4.5 -> Sum 22.5 -> sp:21` (Anchor: `#37`, tier: `business`)
- **Slice B (`#9`):** `D1=9.0, D2=5.5, D3=4.0, D4=4.5 -> Sum 23.0 -> sp:21` (Anchor: `#37`, tier: `business`)
