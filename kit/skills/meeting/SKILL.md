---
name: meeting
version: 1.0.0
description: Ingests meeting transcripts (.vtt/.txt/notes) into structured, human-reviewable Markdown records in docs/meetings/ using docs/glossary.md as domain reference, keeping raw recordings in gitignored .private/transcripts/ and maintaining docs/meetings/README.md as the project Decision & Alignment Source of Truth.
when_to_use: "When registering a Microsoft Teams/Meet/Zoom meeting transcript in docs/meetings/, generating a reviewable meeting record with decisions and action items, approving a draft meeting into the project Source of Truth, or listing past meeting decisions."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /meeting — Meeting Record & Decision Source of Truth Engine

> **Core Governance:** Complements `<plugin-root>/rules/kanban-workflow.md` and `/refin`.
> **Language Policy:** Skill instructions and canonical templates remain in **English**. Generated meeting records in a target project follow that project's configured `workingLanguage` (e.g., `pt-BR` or `en` in `.agents/project-config.json` or `.agents/memory/project-conventions.md`).

---

## 1. Source of Truth Separation

ShuhariSpec separates project truth into three non-overlapping layers:

| Layer | Directory | What It Owns | Mutated When |
| :--- | :--- | :--- | :--- |
| **Decisions & Alignments** | `docs/meetings/` (`status: approved`) | **Why & What Was Agreed** — governance, scope decisions (`DEC-XX`), action items, open questions | Reviewed & approved via `/meeting approve` |
| **Living Platform Architecture** | `docs/architecture/` & `adr/` | **Platform & Infra Truth** — stack, data, APIs, security, testing, cloud/IaC, ops, ADRs | `/setup` baseline, `/meeting approve` (`ADR-NNN` `proposed` only), or `/dev finish` |
| **Living Functional Photo** | `docs/features/` | **What Is Currently Built** — implemented behavior per Git environment | Consolidated on delivery branch via `/refin sync` during `/dev finish` |
| **Deltas in Flight** | Kanban + `docs/specs/` | **What Is Being Changed Now** — User Stories, contracts, transient specs | During `Refin` / `Prototype` / `Development` |

---

## 2. Non-Negotiable Guardrails

1. **Raw Transcripts Live ONLY in `.private/transcripts/` (Gitignored):**
   - Never commit raw `.vtt`, `.srt`, or unedited transcript dumps into `docs/meetings/` or Git (prevents repository bloat and excludes informal corridor banter/PII).
   - Before saving a raw transcript, verify `.private/` is listed in the target project's `.gitignore`; add `.private/` if missing.
2. **Glossary-First Domain Normalization (`docs/glossary.md`):**
   - Before analyzing any transcript, check for the project glossary (`docs/glossary.md`, fallback `docs/glossario.md` or `docs/Glossario.md`).
   - Use the glossary to fix ASR/speech-to-text errors on acronyms, product names, legal norms, and team roles.
   - If the meeting introduces new domain terms, acronyms, or canonical definitions, list them under **Glossary Updates** (and create/update `docs/glossary.md` when confirmed or requested).
3. **Human Review Lifecycle (`draft` → `approved`):**
   - Every newly generated meeting file starts with `status: draft` in YAML front-matter.
   - Only after a human reviews/edits the record and runs `/meeting approve <file>` does its status become `approved` and its decisions (`DEC-XX`) enter `docs/meetings/README.md` as official project Source of Truth.
4. **Clean, Professional Sanitization:**
   - Filter out small talk, jokes, off-topic chatter, profanity, and microphone/screen-share troubleshooting while faithfully preserving every business decision, rationale, discarded alternative, risk, and action item.
5. **Deterministic Full-Transcript Reading:**
   - For `.vtt` files, run `<plugin-root>/skills/meeting/.scripts/parse_vtt.py <vtt-path>` first to collapse fragmented cues by speaker with `[HH:MM:SS]` anchors and unescape HTML entities so the full meeting is read accurately without truncation.

---

## 3. Available Commands

*(Aliases: `/ata` and `/gerarata` delegate directly to `/meeting ingest`.)*

### 3.1 `/meeting ingest <vtt-or-notes> [--type governance|inception|refinement|architecture|review|weekly] [--date YYYY-MM-DD]`
**Goal:** Turn a raw transcript or meeting notes into a reviewable `status: draft` record in `docs/meetings/`.

1. **Protect Raw File:** Ensure `.private/` is in `.gitignore` and archive the raw `.vtt`/transcript into `.private/transcripts/YYYY-MM-DD-<slug>.vtt` (never inside `docs/meetings/`).
2. **Load Context:**
   - Read `docs/glossary.md` (or `docs/glossario.md`) for domain vocabulary.
   - Read `.agents/team-map.json` (if present) to map participant names/roles accurately.
   - Read `docs/meetings/README.md` (if present) to continue numbering or resolve previously open action items / parking lot items.
3. **Parse Full Transcript:**
   - If input is `.vtt`, run `python <plugin-root>/skills/meeting/.scripts/parse_vtt.py "<vtt-path>" --out "<scratch-or-private-clean-txt>"` and read the full collapsed dialogue in sequential chunks.
4. **Generate Reviewable Draft (`docs/meetings/YYYY-MM-DD-<slug>.md`):**
   - Follow [resources/meeting-record.md](./resources/meeting-record.md) (localized to the project's `workingLanguage`).
   - Set `status: draft` in front-matter and reference `raw_transcript: .private/transcripts/<file>` (local-only reference).
   - Assign sequential decision IDs (`DEC-YYYYMMDD-01`, `DEC-YYYYMMDD-02`, ...), capture discarded options and rationale, map owners/deadlines on action items, and explicitly list **Impacted Project Artifacts** (`docs/features/`, `docs/glossary.md`, `.agents/team-map.json`, Kanban, `docs/compliance/`).
5. **Update Index (`docs/meetings/README.md`):**
   - Create or update `docs/meetings/README.md` following [resources/meetings-index.md](./resources/meetings-index.md), marking the new entry as `draft` (pending human review).
6. **Review Handoff:** Present a concise review checklist in chat highlighting any ambiguous ASR passages, proposed glossary additions, and pending decisions so the user can review and approve.

### 3.2 `/meeting approve <meeting-file>` *(1 Confirmation Gate for Downstream Writes)*
**Goal:** Promote a reviewed meeting record into the project's official Decision Source of Truth.

1. Re-read `docs/meetings/<file>` to capture any manual edits the user made during review.
2. Update front-matter `status: draft` → `status: approved` and add `approved_at: YYYY-MM-DD`.
3. Update `docs/meetings/README.md` moving its decisions into the **Approved Decisions Log** and syncing open action items.
4. Propose concrete downstream propagations (e.g., update `docs/glossary.md`, update `.agents/team-map.json`, update `.agents/memory/`, promote technical `DEC-*` decisions into new `docs/architecture/adr/ADR-NNN-<slug>.md` files with `status: proposed` + update `docs/architecture/adr/README.md`, or run `/refin summary <meeting-file>` to derive Kanban stories) and wait for **1 explicit OK** before applying external/downstream changes. (**Upstream Guardrail:** never mutate `docs/architecture/01-*`..`11-*` topic files on `main` during `/meeting approve`.)

### 3.3 `/meeting list [--status draft|approved|all]`
**Goal:** Display the chronological index of meetings, approved decisions (`DEC-*`), and pending action items from `docs/meetings/README.md`.

---

## 4. Resources & Scripts

| File | Purpose |
| :--- | :--- |
| [resources/meeting-record.md](./resources/meeting-record.md) | Canonical YAML front-matter & Markdown template for `docs/meetings/YYYY-MM-DD-<slug>.md` |
| [resources/meetings-index.md](./resources/meetings-index.md) | Canonical index template for `docs/meetings/README.md` (Meetings + Decision Log) |
| `.scripts/parse_vtt.py` | Zero-dependency WebVTT parser that unescapes HTML, collapses consecutive speaker turns, and outputs compact `[HH:MM:SS]` dialogue for full-context LLM review |
