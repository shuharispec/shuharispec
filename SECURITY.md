# Security Policy

## Supported Versions

ShuhariSpec is actively maintained on the `main` branch and published via SemVer releases (`vX.Y.Z`).

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitLab or GitHub issues.**

Instead, report suspected vulnerabilities privately by emailing **`contato@shuharispec.com`** or opening a **Confidential Issue** on GitLab:

1. Go to `https://gitlab.com/shuharispec/shuharispec/-/issues/new`
2. Check **"This issue is confidential and should only be visible to team members with at least Reporter access."**
3. Include:
   - Affected file, skill, or CLI command
   - Steps to reproduce or proof of concept
   - Potential impact and suggested mitigation (if any)

You can expect an acknowledgment within **72 hours** and a remediation plan once the issue is confirmed.

## Secret Hygiene

- Never commit `.env`, API tokens (`GITLAB_TOKEN`, `KANBAN_BOT_TOKEN`), or `.agents/team-contacts.local.json`.
- Commercial rates (`COST_PER_SP`, `COST_HOURLY_CONSULTING`) must remain in `.env` and never be written to `docs/metrics/*.jsonl`.
