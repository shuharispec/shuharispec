---
type: project
created: {{DATE}}
updated: {{DATE}}
---

# Project Conventions

## Tooling & Configuration
- **Project Name:** {{PROJECT_NAME}}
- **Profile:** {{PROFILE}}
- **Working Language:** {{WORKING_LANGUAGE}}
- **Kanban Provider:** {{KANBAN_PROVIDER}}
- **Branches:** integration=`{{INTEGRATION_BRANCH}}`, staging=`{{STAGING_BRANCH}}`
- **CI Provider:** {{CI_PROVIDER}}
- **Test Runner:** {{TEST_RUNNER}}

## Git Workflow
- Always create a dedicated branch for changes (`feature/<id>-<slug>`, `fix/<id>-<slug>`, `chore/<id>-<slug>`).
- Keep Living Feature Specs in `docs/features/` synced on the delivery branch during `/dev finish` via `/refin sync <id>`.
