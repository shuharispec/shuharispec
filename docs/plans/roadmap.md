# MentorKit Roadmap & Governance Plan

> **Canonical roadmap and skill-training governance guide for MentorKit (AG Kit).**
> Supported AI platforms: **Gemini CLI** and **Google Antigravity** only.

---

## 1. Vision & Scope

MentorKit is the centralized toolkit of custom **agents**, **skills**, **rules**, and **automation scripts** shared across local projects via multi-root workspaces or global plugin distribution.

- **Board:** [`wladimir_l_com/mentorkit`](https://gitlab.com/wladimir_l_com/mentorkit/-/boards) (17-stage GitLab Free Kanban)
- **Process Rules:** [`.agents/rules/gitlab-kanban.md`](.agents/rules/gitlab-kanban.md)
- **Refinement Specs:** [`docs/specs/`](docs/specs/README.md)
- **Implementation Plans:** [`docs/plans/`](docs/plans/gitlab-kanban-kpi.md)
- **Live KPI Dashboard:** [`reports/mentorkit-kpi.html`](reports/mentorkit-kpi.html)

---

## 2. Roadmap Phases

### Phase 1 — GitLab Kanban & Governance Foundation (Done)
- [x] Bootstrap 17-stage GitLab Free Kanban board (`bootstrap_board.py`) and standalone HTML KPI engine (`kanban_kpi.py`).
- [x] Automate Git-driven Kanban transitions via `.gitlab-ci.yml` + `scripts/ci/sync_kanban.py` and `KANBAN_BOT_TOKEN`.
- [x] Enforce Conventional Commits locally via `.githooks/commit-msg`.
- [x] Define MentorKit Toolkit Fast-Track Profile & repo hygiene ([#1](https://gitlab.com/wladimir_l_com/mentorkit/-/work_items/1)).
- [x] Build reusable `bootstrap_repo.py` to mirror CI, hooks, and issue templates into target repos ([#2](https://gitlab.com/wladimir_l_com/mentorkit/-/work_items/2)).

### Phase 2 — Skill Training & Multi-Repo Automation (Active)
- [x] Establish root `PLAN.md` roadmap and skill training governance checklist ([#3](https://gitlab.com/wladimir_l_com/mentorkit/-/work_items/3)).
- [ ] Standardize skill unit tests and dry-run verification across core automation skills.
- [ ] Periodically review KPI flow metrics (`reports/mentorkit-kpi.html`) to remove bottlenecks and refine agent/skill instructions.

### Phase 3 — Toolkit CalVer Release & Plugin Distribution (Planned)
- [ ] Run end-to-end `-rc.N` release candidate verification across downstream repositories (e.g., downstream `app` repositories).
- [ ] Publish tagged CalVer toolkit releases and sync global Antigravity plugin builds (`mentorkit publish-plugin`).

---

## 3. Skill Training Governance Checklist

Every new skill, rule change, or agent improvement follows the Git-Driven Branch-Prefix Lifecycle:

| Stage | Trigger / Action | Artifact / Gate |
| :--- | :--- | :--- |
| **`RefinBacklog`** | Open GitLab issue with `type:*` + `prio:*` labels | Problem statement & initial acceptance criteria |
| **`Refin`** | Push `refin/<id>-<slug>` | Lock spec in `docs/specs/issue-<id>.md` (`needs-prototype: true/false`); post `[Refin]` note |
| **`DevBacklog`** | Merge `refin/<id>-<slug>` → `main` | Spec approved and merged |
| **`Development`** | Push `feature\|fix\|chore/<id>-<slug>` | Implement skill/rule/script + unit tests using Conventional Commits (`feat(#<id>): ...`) |
| **`QABacklog`** | Open non-Draft MR (`Closes #<id>`) | All unit tests & `--dry-run` checks passing; post `[Dev]` note |
| **`QA` → `Done`** | Verify acceptance criteria & regression suite | Post `[QA]` handoff note; swap `QABacklog → QA → Done` |
| **`Release` / `Closed`** | Merge MR into `main` | Small chores/docs close immediately via `Closes #<id>`; major kit milestones batch into `StagingBacklog` → `vX.Y.Z-rc.N` → `vX.Y.Z` |

---

## 4. Versioning & Release Cadence

- **Component Metadata (SemVer):** Individual skills, agents, and scripts use Semantic Versioning (`MAJOR.MINOR.PATCH`) in their frontmatter or manifests.
- **Toolkit Releases (CalVer):** Full MentorKit releases follow Calendar Versioning, validated via Release Candidate tags (`-rc.N`) before final release tags.
- **Documentation Language:** All roadmap docs, ADRs, specs, templates, and GitLab issues are written in **English**.
