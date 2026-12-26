---
name: documentation-language
version: 1.0.0
priority: P0
trigger: always_on
description: Enforces English-first project documentation while matching the user's language in chat.
---

# Documentation Language Rule

> Always-active workspace rule.

## Policy
- **All project documentation MUST be written preferably in English** — including `README.md`, architecture documents, ADRs, issue templates, GitLab User Stories/Issues, commit messages, PR/MR descriptions, and technical guides.
- Conversational replies in chat continue to match the user's prompt language (per `universal-rules.md`), while persisted project documentation artifacts default to English unless the user explicitly requests another language for a specific document.
