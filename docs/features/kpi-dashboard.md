# Living Feature Spec: KPI Dashboard & Delivery Efficiency (v3)

> **Domain:** Project Telemetry, Agile Flow, Economic Pricing & AI Cost Analytics  
> **Canonical Engine:** `.agents/skills/gitlab-issues/scripts/` (`kanban_kpi.py`, `dashboard_v3.py`, `dashboard_v2.py`, `worklog.py`, `delivery_metrics.py`, `gitlab_env.py`)  
> **Last Synced Story:** `#33`

---

## 1. Overview & Purpose

ShuhariSpec provides a zero-dependency, offline-capable HTML Dashboard standard for measuring **tangible engineering delivery volume** alongside **Refin-to-Done Lead Time (in minutes)**, **active team effort**, **AI token/cost efficiency**, and **commercial `TCO / SP Done` economics** powered by gitignored `.env` rates.

Dashboard generation is **strictly on-demand** (via `/kpi` or `kanban_kpi.py`) and never auto-triggered in CI.

---

## 2. Canonical v3 Metrics (8 Indicators)

All throughput rates normalize delivery volume by **Workday (8h = 480 minutes)** by default, with an interactive UI toggle to **Calendar Day (24h = 1,440 minutes)**:

1. **Lead Time (`Refin -> Done`) in minutes:** Measured from the first `Refin` label event (fallback `RefinBacklog`) to the first `Done` label event (fallback `closed_at`), reporting P50, P85, Mean, and Total minutes.
2. **Story Points / LT:** `Σ SP`, `SP / workday`, and `SP / LT min` from mutually exclusive open-ended Fibonacci labels (`sp:1`, `sp:2`, `sp:3`, `sp:5`, `sp:8`, `sp:13`, `sp:21`, `sp:34`, `sp:55`, `sp:89+`).
3. **Screens / LT:** Created + modified UI screens per workday and per LT minute.
4. **Tables / LT:** Created + modified database tables/migrations per workday and per LT minute.
5. **Business Rules / LT:** Added + modified feature topics/scenarios in `docs/features/**/*.md` per workday and per LT minute.
6. **Active Work / LT:** Active effort hours (15-minute idle-gap cutoff) and **Active Effort Efficiency (`% = Active Min / LT Min`)**.
7. **Tokens / LT:** Total AI tokens (`input_tokens + output_tokens + cache_read_tokens`) per workday and per LT minute.
8. **Token Cost / LT:** Estimated USD cost per workday, per LT minute, and `USD / SP`, differentiating uncached input, output, and discounted cache-read pricing via `.agents/skills/gitlab-issues/resources/model_pricing.json`.

---

## 3. Data Sources & Provenance

### 3.1 Unified AI Token & Active Effort Telemetry (`docs/metrics/worklog.jsonl`)
- **Google Antigravity Adapter (`worklog.py import-transcript`):** Parses `transcript.jsonl` native `input_tokens`, `output_tokens`, `cache_read_tokens`, `model`, and timestamps per role/stage, deduplicated by `session_id`.
- **Gemini CLI Adapter (`worklog.py import-gemini-cli`):** Parses Gemini CLI chat JSON (`messages[].tokens`) or telemetry JSONL (`telemetry.outfile`).
- **Role-per-Issue & Phase Isolation (`delivery` vs. `inception`):** `summarize_worklog()` exposes per-issue canonical role minutes (`by_issue_role_minutes`) and isolates `phase: "inception"` entries (auto-detected for `/lean-inception` commands) from delivery `TCO / SP Done`.
- **Unknown Model Fallback:** Models absent from `model_pricing.json` preserve exact token totals, record `cost_usd: 0.0`, and surface a non-blocking warning banner in the dashboard.

### 3.2 Hybrid Delivery Artifact Tracking (`docs/metrics/delivery.jsonl`)
- **Primary (`confirmed`):** Pre-filled via `delivery_metrics.py detect-git` during `/dev finish` and confirmed once by the developer before appending to `docs/metrics/delivery.jsonl`.
- **Fallback (`git_estimated`):** When `--repo` is provided, issues absent from `delivery.jsonl` are estimated automatically from Git commits referencing `#<iid>` using configurable globs (`.agents/metrics-config.json` or stack-agnostic defaults) and badged as `estimated`.

### 3.3 Deterministic SP Estimation Ledger (`docs/metrics/estimates.jsonl`)
- **Source of Truth (`/estimates`):** Records `draft`, `baseline` (`sp_baseline` locked at end of `Refin`), and `revised` (`sp_revised` post-`Prototype` with mandatory reason) events scored on open linear `D1–D4 >= 0` -> infinite Fibonacci (`sp:1..55, 89+`; `type:bug` = `0 SP`).

### 3.4 Protected Commercial Pricing (`.env` Only — Zero Git Leak)
- **Configuration Keys (`gitlab_env.load_cost_config`):**
  - `COST_CURRENCY` (default `BRL`), `COST_USD_TO_BRL`, `COST_HOURLY_DEFAULT`, and canonical role overrides (`COST_HOURLY_PO_REFIN`, `COST_HOURLY_UX_PROTO`, `COST_HOURLY_DEV`, `COST_HOURLY_QA`, `COST_HOURLY_RELEASE`).
  - `COST_AI_MODE=api|subscription` (default `api`: API-equivalent `cost_usd × FX`; `subscription`: prorated plan rate from `model_pricing.json`).
  - `COST_OVERHEAD_PCT` applied to the full subtotal: `(Human + AI) × (1 + COST_OVERHEAD_PCT / 100)`.
  - `COST_TARGET_PER_SP` for commercial margin benchmarking.
- **TCO / SP Done Formula & Rework:**
  - **Aggregate Mean `TCO / SP Done`:** Includes full delivery cost (`Refin -> Done`) plus bug rework (`type:bug` = `0 SP` in denominator, full cost in numerator).
  - **Per-Issue `P50` / `P85`:** Computed across SP-bearing `Done` issues (`sp > 0`), reported alongside `Rework % (Bugs)`, `AI Cost / SP`, `Active Hours / SP`, and `Margin vs. COST_TARGET_PER_SP`.
  - **Lean Inception Isolation:** `phase == "inception"` hours, AI cost, and TCO render in a dedicated Lean Inception block and never inflate delivery `TCO / SP Done`.
  - **Non-Linearity Curve & Segmentation:** Inline SVG curve dynamically covers all observed open-ended Fibonacci tiers (`sp:1..89+`), paired with `KANBAN_PROFILE` (`--profile app|toolkit`) and `feature` vs. `chore` vs. `bug` segmentation.
- **Privacy & Redaction Guardrails:**
  - **Private Effort Isolation (`.private/metrics/worklog.jsonl`):** Target/client projects store realized effort (`worklog.jsonl`) inside gitignored `.private/metrics/worklog.jsonl` (auto-detected first by `resolve_worklog_path()`, falling back to `docs/metrics/worklog.jsonl` for legacy repos), while `docs/metrics/estimates.jsonl` and `docs/metrics/delivery.jsonl` remain public in Git.
  - **Standard Unit Cost Fallback (`COST_PER_SP`):** Optional `.env` key providing a fallback unit cost (`SP * COST_PER_SP`) for unlogged issues or pre-dev budgeting (works alongside `COST_HOURLY_*` or standalone).
  - Commercial rates and targets MUST NEVER be persisted to `worklog.jsonl`, `delivery.jsonl`, `estimates.jsonl`, `README.md`, or Git.
  - `--redact-costs` (alias `--public`) omits hourly rates, TCO currency values, and commercial margins from both HTML and `--summary` JSON.
  - `--readme` Markdown output always omits commercial TCO/rates/margins by default.
  - When neither `COST_HOURLY_*` nor `COST_PER_SP` is configured in `.env`, `/kpi` gracefully falls back to operational USD token cost and active hours only.

---

## 4. Dashboard Views (3-Tab Executive Standard v4)

Dynamic title `<Project> KPIs` (e.g. `My App KPIs`, `ShuhariSpec KPIs`, or `--title`):

- **Tab 1 — `KPIs`:**
  1. **7 Capacity KPI Cards** with interactive **`Ritmo Real (/ dia ativo)`** vs. **`Capacidade 8h (/ dia útil)`** toggle:
     - **Lead Time Útil (`Refin -> Done`):** Computed as the exact overlap between `[Refin, Done]` and merged **Active Project Workload Windows** from `worklog.jsonl` (15m idle cutoff; overnight paused sessions split cleanly out of idle gaps; wall-clock preserved as reference).
     - **Story Points (`SP`), Consolidated Deliverables (`BR + Screens + Tables + Tests`), Tokens, Prorated Token Cost (`model_pricing.json`), Total Active Hours, and Total Closed Bugs (`type:bug`).**
  2. **Economic & Pricing Engine (`TCO / SP Done`):** Rendered automatically when `.env` cost keys are present (or replaced by a public privacy notice when `--redact-costs` / `--public` is passed), showing Mean/P50/P85 `TCO / SP Done`, Margin vs. Target, `AI Cost / SP`, `Active Hours / SP`, `Rework % (Bugs)`, Open-Ended Fibonacci Non-Linearity Curve (SVG), `KANBAN_PROFILE` × issue-type segmentation, and isolated Lean Inception block.
  3. **Historical View (Multiselect Small Multiples):** Synchronized inline SVG bar strips (aligned vertically column-by-column to the same daily axis, anchored to `--start-date` or earliest activity) for any combination of the indicators across `10d`, `30d`, or `Weekly (ISO)`.
  4. **Daily Throughput (`/ day`):** Stacked bar chart by issue type (`feature`, `bug`, `chore`, `docs`) vertically aligned to the exact same daily columns with `10d` / `30d` toggle and dashed daily average line.
  5. **Active Hours Breakdown:** Full-width `Active Hours por Etapa do Processo` table.
- **Tab 2 — `Roadmap`:** Planned phases from `PLAN.md` + GitLab Milestones.
- **Tab 3 — `Base de Dados`:** Calculation parameters/formulas, searchable & type-filterable per-issue audit table, and client-side CSV export.
