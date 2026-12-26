# Canonical Project Anchors

Reference stories calibrate borderline `D1–D4` decisions so different AI models and sessions converge on the same Story Point tier.

---

## ShuhariSpec (`toolkit` profile)

| Fibonacci | Anchor Issue | Score Breakdown (`D1, D2, D3, D4 -> Sum`) | Why it belongs here |
| :---: | :---: | :--- | :--- |
| `sp:1` | `#3` (Roadmap/governance doc) | `D1=0, D2=0, D3=0, D4=1 -> 1` | Pure documentation/checklist update, zero code logic |
| `sp:2` | `#4` (On-demand `/kpi` CLI flags) | `D1=1, D2=1, D3=0, D4=1 -> 3` | Single workflow/CLI flag extension with direct tests |
| `sp:3` | `#31` (Workflow handoff team-map) | `D1=2, D2=1, D3=1, D4=1 -> 5` | Touches multiple workflow docs + helper script integration |
| `sp:5` | `#5` (Living Feature Specs `/refin`) | `D1=2, D2=2, D3=1, D4=2 -> 7` | Cross-workflow rules, skill templates, and BDD scenarios |
| `sp:8` | `#14` (KPI Dashboard v3 UI + spec) | `D1=3, D2=2, D3=1, D4=2 -> 8` | New dashboard module, SVG charts, data parsing, and unit tests |
| `sp:13` | *Reserved* | `Sum 10–11` | Full multi-subsystem engine + external MCP/API + full E2E suite |
| `sp:21` | *Reserved* | `Sum 12–13` | Large multi-module architectural initiative |
| `sp:34` | *Reserved* | `Sum 14–15` | Cross-system / full-module delivery with multiple external APIs |
| `sp:55` | *Reserved* | `Sum 16` | Maximum-scale platform epic across all 4 dimensions |

---

## App Profile Template (e.g., example-org/my-app)

> Projects using the `app` profile should copy this table into `docs/metrics/anchors.md` and populate 1 real completed issue per tier as they close features.
