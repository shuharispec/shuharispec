# Canonical Estimation Rubric (`D1`–`D4`, Open Linear Scale)

Score each dimension by **counting concrete artifacts, rules, risks, and validation targets** in the Story Delta (`>= 0`, no upper cap). Because there is no ceiling, the raw sum scales linearly with the number of manipulated artifacts.

---

## Open Linear Counting Rules

| Dimension | Counting Formula (`0..∞`) |
| :--- | :--- |
| **D1. Artifacts Manipulated** | `+1.0` per primary screen, route, DB table, or core module created/refactored; `+0.5` per UI component, API endpoint, CLI script, migration, or catalog file *(count `0` for platform artifacts already scored in a prerequisite `FT<Slug>` story)* |
| **D2. Business Rules & Logic** | `+0.5` per new/modified business rule, calculation, state transition, or validation (`+0.25` per batched/repetitive rule, e.g., i18n keys or FluentValidation codes) |
| **D3. Integrations & Risk** | `+0` isolated; `+1` internal service reuse; `+2` new internal contract, schema migration, or CI pipeline; `+3` per external API, critical auth/security, or high-concurrency risk *(count `0` if already scored in prerequisite `FT<Slug>`)* |
| **D4. Validation & Acceptance** | `+0.5` per BDD scenario, unit test suite, or E2E spec created/updated |

---

## Infinite Fibonacci Mapping

Sum the 4 dimensions (`Total = D1 + D2 + D3 + D4`) and map deterministically to the **nearest Fibonacci number** (`1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, ...`; midpoint ties round up):

| Linear Sum | `< 1.5` | `1.5–2.49` | `2.5–3.99` | `4.0–6.49` | `6.5–10.49` | `10.5–16.99` | `17.0–27.49` | `27.5–44.49` | `44.5–71.99` | `>= 72.0` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Fibonacci** | `sp:1` | `sp:2` | `sp:3` | `sp:5` | `sp:8` | `sp:13` | `sp:21` | `sp:34` | `sp:55` | `sp:89+` *(unbounded)* |

---

## Refinement & Consulting Hours Rubric (Option A — Parametric by SP)

Every non-bug Story also derives a deterministic **Refinement & Consulting Hours (`refin_hours`)** estimate from its Fibonacci `SP`, calibrated on a reference 4-stage cohort (`3.35 min/SP` solo `Refin + Proto`):

```text
refin_hours = round((SP * 3.35 * tier_factor) / 60, 2)
```

| Tier (`--refin-tier`) | Factor | Effective Rate | When to Use |
| :--- | :---: | :---: | :--- |
| `infra` | `1.0×` | `3.35 min/SP` | Infrastructure, CI/CD, scaffolding, technical enablers (minimal PO meetings) |
| `business` *(default)* | `1.5×` | `5.03 min/SP` | Standard functional stories with PO alignment & prototype review |
| `regulatory` | `2.0×` | `6.70 min/SP` | Tax, legal, compliance, or prudential stories (e.g., Lei 15.270/2025, CVM/BACEN) |

### Commercial Budget Formula (`.env` Only — Never Persisted to Git/JSONL)

`estimate_sp.py budget` reads `COST_PER_SP` and `COST_HOURLY_CONSULTING` (falling back to `COST_HOURLY_PO_REFIN`) from gitignored `.env` in memory:

```text
Total Cost = (SP * COST_PER_SP) + ((refin_hours + meetings_hours) * COST_HOURLY_CONSULTING)
```

---

## Mandatory Calculation Memory Format

Always attach the deterministic breakdown to the issue / `[Refin]` or `[Proto]` handoff note:

```text
Estimate: D1=<n>, D2=<n>, D3=<n>, D4=<n> -> Sum <total> -> sp:<F> | Refin: <h>h (<tier>) (Anchor: #<id>)
```
