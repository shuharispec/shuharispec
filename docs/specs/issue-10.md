# Transient Refinement Spec — Issue #10: Progressive `draft -> baseline` SP Estimation & Portfolio Adapter Sync

- **Issue:** `#10` (`feat(estimates): support progressive draft-to-baseline SP estimation and portfolio adapter sync`)
- **Stage:** `Refin`
- **Profile:** `toolkit`
- **Target Living Feature Specs:** `docs/features/portfolio-hub.md`, `docs/features/requirements-refinement.md` *(consolidated on delivery branch via `/refin sync 10` — never mutated during `Refin`)*
- **needs-prototype:** `false` *(CLI + JSONL + adapter contract; routes directly `Refin -> DevBacklog`)*
- **Dependencies:** Upstream prerequisite for `#11`

---

## 1. Objective & Scope

Enable non-bug Stories to record preliminary **draft** Story Point estimates (`--event draft`) during early discovery/backlog stages (`Open`, `Idea`, `RefinBacklog`, or early `Refin`) without prematurely locking `sp_baseline`, without applying `sp:*` Kanban labels, and without polluting committed delivery budgets (`estimate_sp.py budget`) or `/kpi` (`TCO / SP Done`). Simultaneously upgrade `/portfolio sync` adapters (`local_adapter.py`, `gitlab_adapter.py`, `portfolio.py`) to read `spDraft`, fallback `sp:*` labels, and `type:*` labels (`type:bug` = `0 SP`) into immutable snapshots.

---

## 2. Data & CLI Contracts

### 2.1 Estimation Ledger (`docs/metrics/estimates.jsonl` & `estimate_sp.py`)

#### Entry Schema (`build_entry`)
- When `event == "draft"`:
  - `"sp": <int>` (preserved for backward compatibility)
  - `"sp_draft": <int>` (explicit draft estimate)
  - `"sp_baseline": null`
  - `"sp_revised": null`
- When `event == "baseline"`:
  - `"sp": <int>`
  - `"sp_draft": null`
  - `"sp_baseline": <int>`
  - `"sp_revised": null`
- When `event == "revised"`:
  - `"sp": <int>`
  - `"sp_draft": null`
  - `"sp_baseline": <int>` (resolved strictly from prior `baseline` — never silently inherited from a `draft` entry)
  - `"sp_revised": <int>`

#### `find_baseline_sp(entries, issue_iid)`
- Must return only a committed `sp_baseline` (from `event == "baseline"` or an explicit integer `sp_baseline` field).
- Must **not** fall back to `event == "draft"` when locking a revision.

#### `summarize_audit(entries, issue_iid=None)`
Per issue, aggregate:
- `sp_draft`: latest integer `sp_draft` (or `sp` on legacy `event == "draft"` entries without `sp_draft`)
- `sp_baseline`: locked integer baseline (`None` if only drafted)
- `sp_revised`: latest approved post-Prototype revision (`None` if unrevised)
- `is_committed`: `bool` (`sp_baseline is not None or sp_revised is not None`)
- `effective_sp`: `sp_revised if sp_revised is not None else sp_baseline` (`None` for draft-only issues — **never** falls back to `sp_draft`)
- `draft_to_baseline_delta`: `sp_baseline - sp_draft` when both are non-null, else `None` (Cone of Uncertainty tracking)
- `scope_drift`: `sp_revised - sp_baseline` when both are non-null, else `0`

#### `estimate_sp.py budget` & `compute_budget(...)`
- **Default behavior (`include_drafts=False`):** Excludes issues where `is_committed == False` (draft-only issues contribute `0 SP` and `$0` to dev/refinement totals).
- **Optional flag (`--include-drafts`):** When passed explicitly, includes draft-only issues using `sp_draft` for early Rough Order of Magnitude (ROM) simulations, marking each draft item with `"is_draft": true` and top-level `"includes_drafts": true` in JSON/text output.

---

### 2.2 Portfolio Sync Adapters & Snapshot Schema

#### `local_adapter.py` (`read_estimates_map`)
Returns per `str(issue_iid)`:
```json
{
  "spDraft": 5,
  "spBaseline": 8,
  "spRevised": null
}
```
- Reads `event == "draft"` using `entry.get("sp_draft", entry.get("sp"))` without overwriting `spBaseline` or `spRevised`.
- Preserves `spDraft` even after a later `baseline` or `revised` event is appended (enabling Cone of Uncertainty visibility).

#### `gitlab_adapter.py` (`normalize_gitlab_issue`)
In addition to `stage` and `priority`, extract:
- `spLabel`: integer parsed from first label matching `^sp:(\d+)$` (case-insensitive), else `None`.
- `issueType`: normalized type parsed from first label matching `^type:(feature|bug|chore|docs)$` (`"feature" | "bug" | "chore" | "docs"`), else `None`.

#### `portfolio.py` (`cmd_sync`) Resolution Cascade
For every normalized issue in a satellite snapshot:
1. If `issueType == "bug"`:
   - `spEffective = 0`
   - `spSource = "bug"` *(enforces `0 SP` invariant even if a stray `sp:*` label or draft exists)*
2. Else apply strict precedence:
   - `spRevised is not None` -> `spEffective = spRevised`, `spSource = "revised"`
   - `spBaseline is not None` -> `spEffective = spBaseline`, `spSource = "baseline"`
   - `spDraft is not None` -> `spEffective = spDraft`, `spSource = "draft"`
   - `spLabel is not None` -> `spEffective = spLabel`, `spSource = "label"`
   - Otherwise -> `spEffective = None`, `spSource = "none"`

#### Snapshot Issue Schema Extension (`kit/schemas/portfolio-snapshot.schema.json`)
Add optional backward-compatible properties to `satellites.*.issues[]`:
- `issueType`: `["string", "null"]` (`"feature" | "bug" | "chore" | "docs" | null`)
- `spDraft`: `["integer", "number", "null"]`
- `spLabel`: `["integer", "number", "null"]`
- `spEffective`: `["integer", "number", "null"]`
- `spSource`: `["string", "null"]` (`"revised" | "baseline" | "draft" | "label" | "bug" | "none" | null`)

#### Drift Tracking (`_compute_drift`)
Include `spDraft` and `spEffective` alongside `spBaseline`, `spRevised`, `stage`, `priority`, and `dueDate` when diffing against the previous snapshot.

---

### 2.3 Skill & KPI Governance Alignment
- **`/idea` (`kit/skills/idea/SKILL.md`):** During `/idea capture`, offer an **optional, non-blocking** quick `draft` D1–D4 estimate (`estimate_sp.py score --event draft`). Never apply `sp:*` labels to remote Kanban issues during discovery.
- **`/refin` (`kit/skills/refin/SKILL.md`):** Document optional early `draft` sizing and final `baseline` lock + `sp:<N>` label application on `/refin finish`.
- **`/estimates` (`kit/skills/estimates/SKILL.md`):** Document `sp_draft`, `draft -> baseline` delta in `audit`, and `--include-drafts` in `budget`.
- **`/kpi` (`kanban_kpi.py`):** Confirm structural isolation — `/kpi` reads SP exclusively from committed `sp:*` labels (never `draft` entries in `estimates.jsonl`); add regression test coverage.

---

## 3. Acceptance Criteria (BDD / Gherkin)

### Scenario 1: Progressive draft estimation without locking baseline
- **Given** a non-bug issue in `Open` or `RefinBacklog`
- **When** `estimate_sp.py score --issue 10 --d1 2 --d2 1 --d3 1 --d4 1 --event draft` runs
- **Then** `docs/metrics/estimates.jsonl` appends an entry with `event: "draft"`, `sp: 5`, `sp_draft: 5`, `sp_baseline: null`, `sp_revised: null`, and no `sp:*` label is added to GitLab

### Scenario 2: Final baseline lock preserves Cone of Uncertainty history
- **Given** an issue with an existing `event: "draft"` (`sp_draft: 5`) entry in `estimates.jsonl`
- **When** `estimate_sp.py score --issue 10 ... --event baseline` locks `sp_baseline: 8` at `/refin finish`
- **Then** `estimates.jsonl` retains both events, `audit` reports `sp_draft=5`, `sp_baseline=8`, `draft_to_baseline_delta=+3`, and `effective_sp=8`

### Scenario 3: Budget excludes draft-only items by default
- **Given** `estimates.jsonl` contains issue `#10` (`draft` only, `sp_draft: 5`) and issue `#11` (`baseline`, `sp_baseline: 8`)
- **When** `estimate_sp.py budget` runs without `--include-drafts`
- **Then** `total_sp` equals `8` (excluding `#10`); when `--include-drafts` is explicitly passed, `total_sp` equals `13` with `includes_drafts: true` and `#10` flagged `is_draft: true`

### Scenario 4: Portfolio sync resolution cascade and `type:bug` invariant
- **Given** a satellite containing:
  - issue `#1` with `spRevised=13`, `spBaseline=8`, `spDraft=5`, and label `sp:8`
  - issue `#2` with `spDraft=5` only
  - issue `#3` with remote label `sp:3` and no `estimates.jsonl` entry
  - issue `#4` with label `type:bug` and stray label `sp:5`
- **When** `/portfolio sync` runs
- **Then** the snapshot records:
  - `#1`: `spEffective=13`, `spSource="revised"`, preserving `spDraft=5`, `spBaseline=8`, `spRevised=13`, `spLabel=8`
  - `#2`: `spEffective=5`, `spSource="draft"`
  - `#3`: `spEffective=3`, `spSource="label"`, `spLabel=3`
  - `#4`: `issueType="bug"`, `spEffective=0`, `spSource="bug"`

---

## 4. Test Matrix

| Test Suite | Coverage |
| :--- | :--- |
| `kit/skills/estimates/scripts/test_estimate_sp.py` | `draft` writes `sp_draft` & `sp_baseline: null`; `find_baseline_sp` ignores `draft`; `audit` reports `draft -> baseline` delta; `budget` excludes drafts by default and supports `--include-drafts` |
| `kit/scripts/tests/test_portfolio.py` | `local_adapter` extracts `spDraft`; `gitlab_adapter` parses `sp:<N>` and `type:*`; `cmd_sync` cascade (`revised > baseline > draft > label > none`); `type:bug` forced to `0 SP`; snapshot schema validation & drift diffing |
| `kit/skills/gitlab-issues/scripts/test_kanban_kpi.py` | Regression confirming `draft` entries in `estimates.jsonl` never alter `SP Done` or `TCO / SP` |
