---
name: estimates
version: 1.0.0
description: Tool-agnostic rational Story Point estimation engine using a deterministic 4-dimension scope rubric (D1-D4), canonical project anchors, lifecycle locking (sp_baseline / sp_revised), and append-only ledger (docs/metrics/estimates.jsonl).
when_to_use: "When scoring Story Points with the D1-D4 rubric, locking sp_baseline or sp_revised, or running /estimates budget."
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# /estimates — Rational Story Point Estimation Engine

> **Core Governance:** Follows `<plugin-root>/rules/kanban-workflow.md`.
> **Privacy & Decoupling:** `estimates.jsonl` persists **scope size (`sp`) and refinement hours (`refin_hours`) only** — commercial pricing (`COST_PER_SP`, `COST_HOURLY_CONSULTING`) lives exclusively in gitignored `.env` and is loaded in memory by `estimate_sp.py budget` (never committed to Git or JSONL).

---

## 1. Deterministic Scope Rubric (`D1`–`D4`, Open Linear -> Infinite Fibonacci)

Every non-bug Story is scored by **counting manipulated artifacts, rules, risks, and validation targets** (`D1..D4 >= 0`, unbounded). See [resources/rubric.md](./resources/rubric.md) for counting weights and [resources/anchors.md](./resources/anchors.md) for canonical project anchors.

- `Total = D1 + D2 + D3 + D4` -> mapped deterministically via `nearest_fibonacci(Total)` onto the **infinite Fibonacci sequence** (`sp:1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, ...`).
- No upper cap and no mandatory `> 13` split block: large initiatives scale proportionally to the number of artifacts manipulated.

---

## 2. Lifecycle Rules (Pricing-Grade Stability)

1. **Pre-Refin / Lean Inception (`event: "draft"`):** Preliminary sizing (`--event draft` writes `sp_draft` with `sp_baseline: null` and **no** `sp:*` Kanban label). Draft-only items are excluded from `budget` (unless `--include-drafts` is passed) and `TCO / SP Done`, while remaining visible to `/portfolio sync` for Cone of Uncertainty forecasting. Lean Inception sessions log `phase: "inception"` in `worklog.jsonl`, excluded from delivery `TCO / SP Done`.
2. **End of `Refin` (`event: "baseline"`):** Locks `sp_baseline` in `docs/metrics/estimates.jsonl` and records calculation memory (`D1..D4` + anchor) in the `[Refin]` handoff note.
3. **Post-`Prototype` (`event: "revised"`, optional):** Allowed **only** for approved scope changes (`--reason` required), preserving `sp_baseline` and recording `sp_revised` + scope drift.
4. **`Dev` / `QA` / `Release` / `Done`:** SP is **frozen**. Technical difficulty or AI retries never increase SP.
5. **`type:bug` (`0 SP`):** Bugs carry **no `sp:*` label** (automatically treated as `0 SP`; rework cost adds to the numerator).
6. **No `FT*` / `F*` Double-Counting:** Platform/foundation artifacts already scored in a Technical Feature (`FT<Slug>`, e.g., auth/IAM, multi-tenancy, CI/CD, Design System shell) count **`0`** in `D1` and `D3` for dependent Business Features (`F<Slug>`); score only the net-new business delta.

---

## 3. Sub-commands & CLI Engine (`estimate_sp.py`)

```text
/estimates score <issue-id>    - Count D1..D4 (>= 0), map to nearest infinite Fibonacci + refin_hours (--event draft|baseline)
/estimates revise <issue-id>   - Revise SP post-Prototype for approved scope changes (preserves sp_baseline)
/estimates audit [<issue-id>]  - Inspect estimates.jsonl history, draft -> baseline delta, and Prototype scope drift
/estimates budget [<issue-id>] - Compute Dev (SP) + Refinement/Consulting (hours) budget using .env rates (excludes drafts unless --include-drafts)
/estimates report [<target>]   - Generate full 5-section executive scope, cost benchmark & schedule report + vector SVG Gantt
```

```bash
# Record preliminary draft sizing during Open / Idea / RefinBacklog (no sp:* label, no baseline lock)
python <plugin-root>/skills/estimates/scripts/estimate_sp.py score --issue 32 --d1 2 --d2 1.5 --d3 1 --d4 1.5 --event draft --reason "Initial discovery draft"

# Lock baseline at end of Refin (with refinement tier: infra=1.0x, business=1.5x, regulatory=2.0x)
python <plugin-root>/skills/estimates/scripts/estimate_sp.py score --issue 32 --d1 3 --d2 2 --d3 1 --d4 2 --event baseline --profile app --refin-tier business --anchor "#14" --reason "Initial Refin baseline lock"

# Revise post-Prototype (approved scope change only)
python <plugin-root>/skills/estimates/scripts/estimate_sp.py revise --issue 32 --d1 3 --d2 3 --d3 1 --d4 2 --refin-tier business --reason "Approved extra modal state"

# Audit ledger & scope drift
python <plugin-root>/skills/estimates/scripts/estimate_sp.py audit

# Compute Dev (SP) + Refinement/Consulting (hours) budget using .env rates (COST_PER_SP & COST_HOURLY_CONSULTING)
python <plugin-root>/skills/estimates/scripts/estimate_sp.py budget --meetings-hours 4

# Simulate delivery schedule and render executive vector Gantt SVG (for /estimates report)
python <plugin-root>/skills/estimates/scripts/render_timeline_svg.py --plan <plan.json> --out docs/metrics/<project>-timeline.svg --lang en --print-summary
```

---

## 4. Executive Scope & Schedule Report (`/estimates report`)

When generating a full project or initiative estimate report (e.g., `docs/metrics/<project>-estimates.md`):

1. **Follow the Canonical Template:** Load [resources/estimate-report-template.md](./resources/estimate-report-template.md) with all 5 sections:
   - **1. Executive Summary by Wave** + **Strategic Budget Cuts** + optional **ShuhariSpec vs. Market Benchmark** (`1.6×` & `1.0×`, rates from `.env`).
   - **2. Execution Schedule & Capacity Allocation** (cadence, participant capacity, Wave schedule, **embedded vector SVG Gantt**, strategic cut deadlines, and external preconditions).
   - **3. Consolidated User Stories & Artifacts Tables (`N+M`)**.
   - **4. Detailed User Story Breakdown**.
   - **5. Coverage Matrix**.
2. **Generate the Vector Timeline Deterministically:** Always run `scripts/render_timeline_svg.py --plan <plan.json> --out <svg> --lang <en|pt-BR> --print-summary` instead of hand-drawing ASCII or manual SVGs, and embed the generated SVG in Section 2.
3. **Localization & `.env` Privacy:** Render headings and prose in the target project's `workingLanguage` (default English); read `COST_PER_SP`, `COST_HOURLY_CONSULTING`, and optional `MARKET_HOURLY_RATE` strictly from gitignored `.env`.
