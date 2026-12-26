<p align="center">
  <img src="docs/assets/social-preview.png" alt="ShuhariSpec — Open-Source AI Engineering Governance & Living Feature Specs" width="680" />
</p>

# ShuhariSpec

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Platforms](https://img.shields.io/badge/Platforms-Google%20Antigravity%20%7C%20Gemini%20CLI%20%7C%20Claude%20Code-DC2626.svg)](#supported-platforms)
[![Node](https://img.shields.io/badge/Node-%3E%3D18.0.0-339933.svg)](package.json)
[![Python](https://img.shields.io/badge/Python-3.x%20stdlib-3776AB.svg)](#running-tests)

**ShuhariSpec** is an open-source (`Apache-2.0`) AI engineering governance and **Living Feature Specs** toolkit built for **Google Antigravity**, **Gemini CLI**, and **Claude Code**.

> **Website:** [shuharispec.com](https://shuharispec.com) · **Real-World Showcase:** [PartnerShip](https://github.com/shuharispec/partnership) · **Enterprise & Squads:** [ShuhariSpec Labs](https://labs.shuharispec.com)

---

## Why ShuhariSpec?

Software engineering methodologies have always faced a paradox: **too little structure** leads to chaos and rework (especially with AI coding agents), while **too much rigidity** slows experienced teams down.

In 2001, Agile Manifesto co-author **Alistair Cockburn** (*Agile Software Development: The Cooperative Game*) introduced the Japanese martial arts concept of **Shu-Ha-Ri (守破離)** (*Three Levels of Listening / Learning*) to software engineering—later popularized by **Martin Fowler** ([*ShuHaRi*](https://martinfowler.com/bliki/ShuHaRi.html), 2014)—to explain how individuals and teams absorb a software methodology across three stages:

- **Level 1 — 守 Shu (*Follow*):** Those starting out want one concrete, step-by-step recipe that works. Abstract debates about "principles" or five competing alternatives only create confusion at this stage. Focus: *"tell me exactly what to do so I don't break anything."* In **ShuhariSpec**, teams start on day one with proven guardrails, Living Feature Specs, and repeatable stage workflows (`/refin` → `/proto` → `/dev` → `/qa` → `/release`).
- **Level 2 — 破 Ha (*Detach / Adapt*):** After practicing the method repeatedly, practitioners discover where the single recipe stops fitting. They start asking *why*, study other techniques, and adapt the rules to their real project context. Focus: *"now I understand the limits of the rule and know when to break it."* In **ShuhariSpec**, teams tailor skills, rules, and architecture standards to their own stack—capturing real lessons automatically via `/kaizen`.
- **Level 3 — 離 Ri (*Fluency / Transcend*):** The rules are fully internalized. Practitioners no longer need to consult the manual—they respond naturally to novel situations and invent tailored practices, often finding it hard even to explain in simple steps to someone at the *Shu* level. In **ShuhariSpec**, humans and AI agents operate as a cohesive engineering squad sustaining production systems with measurable clarity and zero bureaucratic drag.

**ShuhariSpec** brings *Shu-Ha-Ri* to the era of AI-assisted engineering: **Living Feature Specs** as the single source of truth, paired with an **evolvable governance kit** that grows with your team.

---

## Core Capabilities

- **17 Guided Skills** (`kit/skills/`): symmetric `start` → `check` → `finish` stage commands:
  - `/idea` & `/refin` — Living Feature Specs (`docs/features/`), Delta-based INVEST/BDD User Stories, `/refin sync`, and `/refin photo`
  - `/meeting` — Structured meeting ingestion (`docs/meetings/` + `docs/glossary.md`) with decision tracking (`DEC-*`)
  - `/estimates` — Deterministic `D1–D4` Story Point engine (open linear → infinite Fibonacci `sp:1..sp:89+`) & lifecycle lock
  - `/proto` — UI-first Prototyping & Design System engine (`DESIGN.md`, `COMPONENTS.md`, state-driven mocks)
  - `/lean-inception` & `/miro` — 9-activity Lean Inception facilitation and Miro whiteboard extraction/diagramming
  - `/dev`, `/qa`, `/release`, `/flow`, `/photo` — Feature-Branch Promotion, environment-bound testing, and role-gated stage chaining
  - `/gitlab-issues` & `/kpi` — 17-stage GitLab Free Kanban automation (`glab` CLI, CI sync, repo bootstrapper, HTML KPI v3 dashboard)
  - `/kaizen` — Post-session AI self-correction mining, user helpdesk (`/kaizen add`, `/kaizen report`), and solution-based triage
  - `/team` & `/setup` — PII-safe Team & Communication Map (`.agents/team-map.json`) and non-destructive onboarding (`shuharispec doctor`)
- **Governance Rules** (`kit/rules/`): `kanban-workflow.md` and `gitlab-kanban.md`.

---

## Supported Platforms

- **Google Antigravity** (Global Plugin or Multi-Root Workspace)
- **Gemini CLI**
- **Claude Code**

---

## Quick Start

### Option 1: Global CLI & Plugin (`npm` — Recommended)

```bash
npm install -g shuharispec

# Non-destructive Gap Analysis on a target repository
shuharispec doctor --target ../my-app

# Project-only onboarding (creates .agents/project-config.json & starter docs/metrics/)
shuharispec init --target ../my-app --tool antigravity,claude

# Publish ShuhariSpec globally (Antigravity & Claude Code)
shuharispec publish-plugin --tool antigravity,claude

# Switch active channel (staging | preprod | prod | local | auto) & check updates
shuharispec use local --tool antigravity,claude
shuharispec update --check

# Validate any environment in an isolated local sandbox
shuharispec test-env local --tool antigravity,claude
```

### Option 2: Multi-Root Workspace in Google Antigravity

Keep target repositories clean without copying kit files:

1. Open your target project in Google Antigravity.
2. Add your local `shuharispec` clone to the same workspace (`File > Add Folder to Workspace...`).
3. Run `/setup` in chat to analyze the target repository and configure `.agents/project-config.json`.

*(Optionally copy `.env.example` to `.env` if you use live GitLab CLI / `/kpi` scripts.)*

---

## Real-World Showcase

See ShuhariSpec running end-to-end in **[`shuharispec/partnership`](https://github.com/shuharispec/partnership)**:
`41` user stories (`307 SP`) · `40` screens · `21` database tables · `119` business rules · `4` Docker/CI environments + Playwright E2E — delivered in **`5` business days**.

---

## Running Tests

```bash
node --test bin/cli.test.js
python -m unittest discover -s scripts/ci -p "test_*.py"
python -m unittest discover -s kit/skills/gitlab-issues/scripts -p "test_*.py"
python -m unittest discover -s kit/skills/estimates/scripts -p "test_*.py"
python -m unittest discover -s kit/skills/kaizen/scripts -p "test_*.py"
python -m unittest discover -s kit/scripts/tests -p "test_*.py"
```

---

## Governance & Documentation

- **Living Feature Specs ("Current Photo"):** [`docs/features/`](docs/features/README.md)
- **Transient Refinement Deltas:** [`docs/specs/`](docs/specs/README.md)
- **Roadmap & Governance Plan:** [`docs/plans/roadmap.md`](docs/plans/roadmap.md)
- **Kanban Workflow Standard:** [`kit/rules/kanban-workflow.md`](kit/rules/kanban-workflow.md)
- **GitLab Free Adapter:** [`.agents/rules/gitlab-kanban.md`](.agents/rules/gitlab-kanban.md)
- **Contributing Guide:** [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **Security Policy:** [`SECURITY.md`](SECURITY.md)
- **Trademark Policy:** [`TRADEMARK.md`](TRADEMARK.md)

---

## Enterprise & Engineering Squads

Need turnkey deployment into your real GitLab/GitHub repositories, Kanban, and CI/CD?  
Visit **[ShuhariSpec Labs](https://labs.shuharispec.com)** or reach out at **`labs@shuharispec.com`**.

---

## License

Code is licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE), [`NOTICE`](NOTICE), and [`TRADEMARK.md`](TRADEMARK.md) for details.
