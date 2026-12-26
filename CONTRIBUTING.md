# Contributing to ShuhariSpec

Thank you for your interest in contributing to **ShuhariSpec**!

## Supported Platforms

ShuhariSpec targets **Google Antigravity**, **Gemini CLI**, and **Claude Code**. All documentation, skills, templates, and commit messages should be written in **English**.

## Development Setup

```bash
git clone https://gitlab.com/shuharispec/shuharispec.git
cd shuharispec
cp .env.example .env   # Optional: only needed for live GitLab CLI / KPI scripts
```

## Running Tests

Run both the Node.js CLI tests and the Python skill/automation test suites before opening a Merge Request:

```bash
node --test bin/cli.test.js
python -m unittest discover -s .agents/skills/gitlab-issues/scripts -p "test_*.py"
python -m unittest discover -s .agents/skills/estimates/scripts -p "test_*.py"
python -m unittest discover -s kit/skills/kaizen/scripts -p "test_*.py"
python -m unittest discover -s .agents/scripts -p "test_*.py"
```

## Branch & Merge Request Workflow

1. Check existing open issues at `https://gitlab.com/shuharispec/shuharispec/-/issues` before starting new work.
2. Create a dedicated branch from `main` using Conventional prefixes:
   - `feature/<id>-<slug>` for new capabilities
   - `fix/<id>-<slug>` for bug fixes
   - `chore/<id>-<slug>` for maintenance, docs, or tooling
3. Follow **Conventional Commits** referencing the issue ID (e.g., `feat(#12): add ...`, `fix(#18): handle ...`).
4. Keep `docs/features/` synchronized with implemented changes via `/refin sync <id>` (never modify `docs/features/` for unbuilt upstream work).
5. Open a Merge Request targeting `main` using `Refs #<id>` (avoid `Closes #<id>` so issues flow through verification cleanly).

## Code & Skill Guidelines

- Keep Python scripts compatible with Python 3 standard library only (zero external pip dependencies).
- Keep Node.js CLI scripts compatible with Node.js `>=18.0.0` with zero external npm dependencies.
- Never commit `.env`, `.private/`, `reports/`, or `.agents/team-contacts.local.json`.
- By contributing, you agree that your contributions will be licensed under the **Apache-2.0** license.
