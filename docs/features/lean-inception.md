# Living Feature Spec: Lean Inception Skill (`/lean-inception`)

> **Domain:** Discovery & Visual Workshop Facilitation (`ShuhariSpec` Toolkit)  
> **Primary Entrypoint:** `.agents/skills/lean-inception/SKILL.md`

---

## 1. Current State Overview

The `/lean-inception` skill standardizes end-to-end **Lean Inception** workshops (Paulo Caroli's 9-activity framework) on Miro via `/miro` MCP, bridging upstream discovery directly into `/refin` User Stories and Kanban tracking while protecting team creativity from AI anchoring bias.

### Core Capabilities

1. **Miro Board Provisioning (`/lean-inception setup`):**
   - Creates a clean, unlocked **Project Hub** board (`Miro Free`-friendly) containing **Stage 0 (Intro, Briefing & Pocket Playbooks with clickable deep-links)**, **Sticky Stacks Palette**, **Day 1–5 Timeline**, **Support Column (Agenda, Parking Lot, Domain Glossary)**, all **9 Caroli Activities** (standardizing Technical Features `FT<Slug>` in *Wave 0 — Foundation Gate* alongside Business Features `F<Slug>`), **Hub Zones 2 & 3 (Architecture/Compliance aligned with `docs/architecture/` `01–11` topic map + Story Map `/refin`)**, and a high-visibility grouped **"WE ARE HERE" Teleport Beacon** placed outside frames with a fixed deep-link URL.
   - Adapts copy and labels to the target project's working language (`en` or `pt-BR`) and optionally embeds the project's registered brand logo (`docs/brand/`).
   - Enforces **1 explicit confirmation gate** before executing Miro MCP write tools.
2. **Secret AI Hints Bank (`/lean-inception hints`):**
   - Generates a local, zero-spoiler hints file (`docs/discovery/lean-inception-ai-hints.md`) outside Miro by cross-referencing project context, legacy specs, and regulatory/compliance docs (`docs/compliance/`), pre-mapped to each Miro frame's `data-miro-id`.
3. **Option C — Just-in-Time Blind-Spot Injection (`/lean-inception inject <1..9>`):**
   - Reads the live Miro activity frame via `canvas_read_as_svg`, filters out items the team already covered, previews only net-new blind spots in chat, and (after **1 explicit confirmation**) injects them as `violet` stickies prefixed with `[AI]` / `[IA]`.
4. **Schedule & Invites (`/lean-inception schedule`):**
   - Calculates workshop duration (`7h–9h40` across Stage 0 + 9 activities) with 2-, 3-, and 5-day splits and generates copy-paste-ready messages for chat/WhatsApp including the board URL and fixed Beacon teleport URL.
5. **Backlog Handoff (`/lean-inception extract`):**
   - Delegates completed Sequencer and MVP Canvas outputs to `/miro extract --to-refin` and `/miro sync-gitlab miro-to-gitlab` without mutating `docs/features/` on `main`.

---

## 2. Key Invariants & Business Rules

- **BR-01 (Zero-Spoiler Default):** AI hypotheses must never be pasted into activity frames during `setup`; they remain in `docs/discovery/lean-inception-ai-hints.md` until explicitly injected per activity after team divergence.
- **BR-02 (Lock & Beacon Fidelity):** Never author `data-locked` via SVG. Keep the Teleport Beacon outside frames and preserve its `data-miro-id` across moves so the shared teleport link remains permanently valid.
- **BR-03 (Confirmation Gate):** All remote Miro writes and GitLab issue creations require explicit user confirmation after a chat preview.
- **BR-04 (Living Spec Guardrail):** Discovery outputs never mutate `docs/features/` on `main`; living specs are synced only on delivery branches via `/refin sync`.
