# Complete Scope Estimate — `<project-name>` (`<source-baseline>` + `/estimates`)

> **Localization Rule:** This canonical template is written in English (ShuhariSpec core). When generating a project report, translate headings, labels, and prose into the project's configured `workingLanguage` (e.g., `pt-BR` in `.agents/team-map.json` or `.agents/memory/project-conventions.md`).
> **Pricing & Privacy Rule:** Load commercial rates (`COST_PER_SP`, `COST_HOURLY_CONSULTING`) and optional market benchmark parameters (`MARKET_HOURLY_RATE`, `MARKET_SQUAD_HOURS_PER_DAY`) exclusively from gitignored `.env` at report generation time. Never hardcode vendor rates inside shared ShuhariSpec templates or `estimates.jsonl`.

---

## Header Block (Required)

```markdown
# Complete Scope Estimate — `<project-name>` (`<source-baseline>` + `/estimates`)

> **Methodology:** Deterministic estimate via `/estimates` (`profile: app`, `event: "draft"` pre-Refin), with artifacts counted in **`New+Modified`** (`N+M`) format.
> **Refinement & Cost Premises (Option A — `.env`):** **`Refin (h)`** computed by `/estimates` on the empirical baseline (`3.35 min/SP` × tier: `infra = 1.0×`, `business = 1.5×`, `regulatory = 2.0×`); **`Dev Cost`** = `SP × COST_PER_SP` + **`Refin Cost*`** = `Refin (h) × COST_HOURLY_CONSULTING` → **`Total Cost = Dev Cost + Refin Cost*`**.
> **\* Refin Cost (Optional):** optional charge applied exclusively when participation in refinement, consulting, or alignment sessions is required.
> **Analyzed Sources:** `<list of discovery docs, specs, compliance docs, telemetry>`
> **Governance Status:** Preliminary estimate (`draft`). `sp_baseline` locks only at the end of `Refin` for each story.
```

---

## 1. Executive Summary by Wave

| Wave | Scope Focus | USs | Screens / UI | Backend / Infra | Tables | Rules | Tests | Refin (h) | **SP** | Dev Cost | Refin Cost* | **Total Cost** |
| :--- | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | --: | --: | --: |
| **Wave 0** | `<Technical foundation, security, design system, CI/CD>` | `<n>` | `<N+M>` | `<N+M>` | `<N+M>` | `<N+M>` | `<n>` | `<h>` | **`<SP>`** | `<cur>` | `<cur>` | **`<cur>`** |
| **Wave 1** | `<Core operational domain>` | `<n>` | `<N+M>` | `<N+M>` | `<N+M>` | `<N+M>` | `<n>` | `<h>` | **`<SP>`** | `<cur>` | `<cur>` | **`<cur>`** |
| **Total** | **`<Complete Product Scope>`** | **`<n>`** | **`<N+M>`** | **`<N+M>`** | **`<N+M>`** | **`<N+M>`** | **`<n>`** | **`<h>`** | **`<SP>`** | **`<cur>`** | **`<cur>`** | **`<cur>`** |

### Strategic Budget Cuts

| Cut / Package | Composition | USs | Refin (h) | Total SP | Dev Cost | Refin Cost* | **Total Cost** |
| :--- | :--- | :-: | :-: | :-: | --: | --: | --: |
| **MVP + Core** | `Waves 0 + 1` | `<n>` | `<h>` | **`<SP>`** | `<cur>` | `<cur>` | **`<cur>`** |
| **Complete Product** | `Waves 0–N` | `<n>` | `<h>` | **`<SP>`** | `<cur>` | `<cur>` | **`<cur>`** |
| **Optional / Pluggable Add-on** | `Wave K (isolated)` | `<n>` | `<h>` | **`+<SP>`** | `+<cur>` | `+<cur>` | **`+<cur>`** |

### Cost & Timeline Benchmark — ShuhariSpec vs. Market *(Optional — include when commercial comparison is requested)*

> **Benchmark Formula (`.env` rates):** Compare **ShuhariSpec (`Total Cost` + schedule business days from Section 2)** against a dedicated market squad (`MARKET_HOURLY_RATE`, `MARKET_SQUAD_HOURS_PER_DAY`, default `4` people = `32 h/business day` / `160 h/week`) at:
> - **Market +60% Efficient (`1.6×`):** `hours = SP × (10 / 3)` (`3.33 h/SP`) · `days = round(hours / squad_h_day)`
> - **Traditional Market (`1.0×`):** `hours = SP × (16 / 3)` (`5.33 h/SP`) · `days = round(hours / squad_h_day)`

| Strategic Cut | **ShuhariSpec (Dev + Refin\*)** | Market +60% Efficient *(`1.6×`)* | Traditional Market *(`1.0×`)* | Savings vs. `1.6×` | Savings vs. `1.0×` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **MVP + Core (`<SP>`)** | **`<cost>`** · `<d> b.d.` | `<cost>` · `<h>` · `<d> b.d.` | `<cost>` · `<h>` · `<d> b.d.` | **`<diff>`** *(`-<pct>%`)* | **`<diff>`** *(`-<pct>%`)* |
| **Complete (`<SP>`)** | **`<cost>`** · `<d> b.d.` | `<cost>` · `<h>` · `<d> b.d.` | `<cost>` · `<h>` · `<d> b.d.` | **`<diff>`** *(`-<pct>%`)* | **`<diff>`** *(`-<pct>%`)* |

---

## 2. Execution Schedule & Capacity Allocation (Business Days)

> **Cadence Model:** State the chosen cadence (recommended default: **Alternating Weekly `30% Refin / 70% Dev`** — `Mon/Wed/Fri 2h Refin + 2h Dev/UAT` and `Tue/Thu 4h Deep Work Dev`) and construction velocity buffer (e.g., `10 min/SP` covering external integrations + UAT rework).
> **Deterministic Generation:** Generate the schedule numbers and vector Gantt SVG using:
> ```bash
> python .agents/skills/estimates/scripts/render_timeline_svg.py --plan <plan.json> --out <docs/metrics/timeline.svg> --lang <en|pt-BR> --print-summary
> ```

### Participant Capacity Allocation (`<total_days>` Business Days)

| Participant / Role | Daily Capacity | Refin Days (`Mon/Wed/Fri`) | Deep Work / Full UAT (`Tue/Thu`) | Cycle Total | Allocation Breakdown |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **Tech Lead / Dev** | **`<h>/day`** | `<refin_h>` Refin + `<dev_h>` Dev/UAT | `<cap_h>` Deep Work Dev | **`<tot>h`** | `<refin_tot>h` Refin + `<dev_tot>h` Build + UAT buffer |
| **Business / UAT Stakeholder(s)** | **`<h>/day`** | `<refin_h>` Refin + `<uat_h>` UAT | `<cap_h>` Full UAT | **`<tot>h`** | `~<refin_tot>h` Refin + **`~<uat_free>h` free** for UAT |

### Consolidated Wave Schedule (`D+1` to `D+<N>`)

| Wave | Scope Focus | USs / SP | Refin (h) | Build (h)* | Refinement | Construction | UAT / Homologation | Approved Milestone |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Wave 0** | `<Focus>` | `<n>` / **`<SP>`** | `<h>` | `<h>` | `D+<a>` → `D+<b>` | `D+<a>` → `D+<b>` | `D+<a>` → `D+<b>` | **`D+<m>`** *(`<w>` wk)* |

### Visual Timeline (`W1` to `W<K>`)

```markdown
![Executive Timeline — <project-name> (D+1 to D+<N>)](./<project>-timeline.svg)
```

### Deadlines by Strategic Cut

| Strategic Cut | Composition | Scope | Production End | **UAT-Approved Delivery** | Weeks Equivalent |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **MVP + Core** | `Waves 0 + 1` | `<n>` USs · **`<SP>`** | `D+<p>` | **`<m> business days`** | `~<w> weeks` |

> **Schedule Preconditions:** List external sandbox/credential lead times, continuous UAT cadence, and note that business days (`D+1`..`D+N`) shift linearly for local/national holidays once kick-off is anchored.

---

## 3. Consolidated User Stories & Artifacts Tables

For each Wave, include a table with the exact canonical columns:

| ID | Domain | Story Title | Screens / UI | Backend / Infra | Tables | Rules | Integrations / Risk | Tests | Refin (h) | **SP** | Dev Cost | Refin Cost* | **Total** |
| :-: | :--- | :--- | :-: | :-: | :-: | :-: | :--- | :-: | :-: | :-: | --: | --: | --: |
| `US-01` | `<Domain>` | `<Title>` | `<N+M>` | `<N+M>` | `<N+M>` | `<N+M>` | `<Risk summary>` | `<n>` | `<h>` | **`<SP>`** | `<cur>` | `<cur>` | **`<cur>`** |
| **Subtotal** | — | **`<Wave Name>`** | **`<N+M>`** | **`<N+M>`** | **`<N+M>`** | **`<N+M>`** | — | **`<n>`** | **`<h>`** | **`<SP>`** | **`<cur>`** | **`<cur>`** | **`<cur>`** |

---

## 4. Detailed User Story Breakdown

For each Wave, list every story concisely with its scope and counted artifacts:

- **`US-XX` — `<Title>`** (**`<SP> SP`** · `<refin_h>h` Refin `[<tier>]` · Dev `<cur>` + Refin `<cur>` = **`<cur>`**)
  - **Scope:** `<Connextra or concise capability summary>`
  - **Counted Artifacts:** `<exact breakdown matching N+M counts in Section 3>`

---

## 5. Coverage Matrix

Map every input baseline (legacy screens, MER/entities, personas, regulatory/compliance rules) to the owning `US-XX` and explicitly document intentional out-of-scope boundaries.
