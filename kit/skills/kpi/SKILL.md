---
name: kpi
version: 1.0.0
description: On-demand Kanban KPI dashboard refresh for ShuhariSpec or any configured GitLab project (update-only by default, never automatic).
when_to_use: "When refreshing or inspecting the on-demand Kanban Executive KPI Dashboard (Lead Time, Cycle Time, Flow Efficiency, TCO / SP Done) (/kpi)."
allowed-tools: read_file, run_command
---

# /kpi - On-Demand Kanban KPI Refresh

$ARGUMENTS

---

## Policy

- **Strictly On-Demand:** Never schedule, auto-run in CI, or trigger on commits/MRs. Only refresh when explicitly invoked via `/kpi`.
- **Update-Only by Default:** Regenerate the HTML dashboard file(s) and print a concise KPI summary in chat. Do **not** open the browser unless `--open` is explicitly passed.
- **Target Resolution:** Bare `/kpi` refreshes the active project configured in `.agents/project-config.json` (defaulting to `shuharispec/shuharispec` inside this repo). Pass `--project <group/repo>` or a target path to refresh another project.

---

## Arguments

| Invocation | Target Repo(s) | Output File(s) |
| :--- | :--- | :--- |
| `/kpi` or `/kpi shuharispec` | `shuharispec/shuharispec` (or `.agents/project-config.json`) | `reports/shuharispec-kpi.html` |
| `/kpi --project <group/repo>` | Specified GitLab project | `reports/<repo>-kpi.html` |
| `--mock` | Offline synthetic dataset (no GitLab API calls) | Same target output path(s) |
| `--open` | Opens generated HTML report(s) in default browser | Appended to `kanban_kpi.py` |

---

## Execution Steps

1. Parse `$ARGUMENTS` for target project (from `.agents/project-config.json` or `--project`) and optional flags (`--mock`, `--open`).
2. Run `kanban_kpi.py` with `--summary` (and `--worklog` / `--delivery` when present):

   ```powershell
   # ShuhariSpec / Active Repository (v3 Standard: Refin->Done LT in min + Delivery Volume + AI Token/Cost)
   python <plugin-root>/skills/gitlab-issues/scripts/kanban_kpi.py --project shuharispec/shuharispec --output reports/shuharispec-kpi.html --worklog docs/metrics/worklog.jsonl --delivery docs/metrics/delivery.jsonl --repo . --summary

   # Downstream App Repository Example (with optional Pages URL & README block)
   python <plugin-root>/skills/gitlab-issues/scripts/kanban_kpi.py --project example-org/my-app --output ../my-app/reports/my-app-kpi.html --delivery ../my-app/docs/metrics/delivery.jsonl --repo ../my-app --readme ../my-app/README.md --summary
   ```

3. Parse the JSON stdout returned by `--summary` and present a concise executive summary table in chat:
   - **Repo** (with clickable `file://` link to the updated HTML report)
   - **Lead Time (`Refin -> Done`)** (`P50` / `P85` in **minutes**)
   - **v3 Volume / Workday (8h = 480m):** `SP / day`, `Screens / day`, `Tables / day`, `Rules / day`, `Active Work / LT (%)`, `Tokens / day`, `Cost (USD) / day`
   - **Issues** (`total`, `open`, `closed`, `WIP`, `blocked`, `aging risk`)
   - **Fibonacci SP** (`completed`, `open`) & **Active Effort** (`total hours`, `hours/SP`)
   - **Roadmap Progress** (`%` from `Milestones`)
   - **Flow Efficiency** (`%`), **Weekly Throughput** (`issues/wk`), and **Top Bottleneck** (`stage` + avg hours)
4. **Error / Offline Fallback:** If `glab` cannot reach GitLab (network/TLS/token error), do not fail silently—report the error clearly and print the exact PowerShell command(s) for the user to run locally (or suggest `/kpi --mock` for an offline preview).
