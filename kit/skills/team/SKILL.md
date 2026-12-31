---
name: team
version: 1.0.0
description: Manage each project's Users x Roles x Communication Tools & Plan Map (.agents/team-map.json + gitignored .agents/team-contacts.local.json), cross-project user import, PII validation, and Markdown/HTML guide generation.
when_to_use: When initializing, validating, importing users, rendering, or querying a project's team, roles, and communication plan map.
allowed-tools: read_file, write_file, edit_file, run_command, ask_question
---

# /team - Team, Roles & Communication Plan Map

Manages the self-contained project team and communication plan map powered by `<plugin-root>/scripts/generate_team_map.py`.

## Files & Privacy Model
- **Public / Structural (Git-tracked):** `.agents/team-map.json` — stores canonical `user.id`, display `name`, `kind` (`internal` | `external`), `roles[]` (multi-role supported), public `@handles`, `channels[]`, and `communicationPlan[]` (Kanban handoffs, ceremonies, alerts, cadence/SLA).
- **Private Contacts Overlay (Gitignored):** `.agents/team-contacts.local.json` — stores phone numbers, personal emails, and private webhook URLs, merged in memory at read time and never written to Git or generated guides.
- **Generated Guides:** `docs/guides/team-communication-map.md` and `docs/guides/team-communication-map.html` (localized via `workingLanguage`).

## Sub-commands

```text
/team init [--with-local]                          - Initialize .agents/team-map.json and .gitignore rule
/team validate                                     - Run schema, referential, .gitignore, and PII guardrails
/team import-user <source> --id <id> --roles ..    - Import canonical user profile from another project
/team render                                       - Regenerate docs/guides/team-communication-map.md & .html
/team show [--role <r> | --id <u> | --trigger <t>] - Inspect resolved team/plan view (with local contacts)
```

## CLI Commands

```bash
# Initialize .agents/team-map.json and ensure .gitignore protects .agents/team-contacts.local.json
python <plugin-root>/scripts/generate_team_map.py --init --with-local-template

# Validate schema, channel references, .gitignore coverage, and PII guardrails
python <plugin-root>/scripts/generate_team_map.py --validate

# Import a user from another ShuhariSpec repository preserving canonical id & public handles
python <plugin-root>/scripts/generate_team_map.py --import-user ../other-repo --id <user-id> --roles PO,TechLead

# Generate Markdown + interactive HTML guides
python <plugin-root>/scripts/generate_team_map.py --render

# Query resolved team/channels/plan (includes local contacts in memory)
python <plugin-root>/scripts/generate_team_map.py --show --role QA

# Resolve GitLab @mentions and 1 OK Gate external notification drafts for a handoff trigger
python <plugin-root>/scripts/generate_team_map.py --handoff "Development -> QABacklog" --issue 24 --url <mr-url>
```
