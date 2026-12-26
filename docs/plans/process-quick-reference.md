# Plan: MentorKit Process Quick-Reference Diagram (Single Source of Truth)

## 1. Overview & Goal

Create a unified, zero-drift **Process Quick-Reference Diagram** for MentorKit focused exclusively on the **`app` profile** (`dev` + `main = Staging` + SemVer tags `vX.Y.Z-rc.N` / `vX.Y.Z`), generated deterministically from a single JSON source of truth into both:
1. **Markdown + Mermaid** (`docs/guides/process-quick-reference.md`) for GitLab, IDE, and AI agent consumption.
2. **Interactive Standalone HTML** (`docs/guides/process-map.html`) with 3 synchronized horizontal lanes (Stages & Commands | Artifacts I/O | Git Metro Map) plus a compact 4 Bug & Hotfix Paths reference.

### Core Objectives
1. Visualize all **6 macro-stages** mapped to the **17 Kanban stages**, distinguishing **essential commands** (`start` → `check` → `finish`) from **complementary commands**.
2. Visualize **input artifacts** and **output artifacts** per stage, highlighting the Upstream guardrail (`docs/features/` read-only until `/dev finish` + `/refin sync`).
3. Visualize **Git branches** (`main`, `dev`, `refin/*`, `proto/*`, `feature/*`, `fix/*`, `hotfix/*`) and exact **commit / push / MR (`Refs #<id>`) / merge / tag** points, explicitly marking **`⚡ Auto Local`**, **`🤖 CI sync_kanban.py`**, and **`✋ 1 OK Gate`**.

---

## 2. Project Type & Scope

- **Project Type:** `CLI TOOLING (Python stdlib) + DOCS-AS-CODE + STANDALONE INTERACTIVE HTML`
- **Scope:** `app` profile only (no `toolkit` switcher) + compact summary of the **4 Bug & Hotfix Paths**.
- **Language:** English (per `.agents/memory/project-conventions.md`).
- **Relation to Existing Guides:** Sibling files to `docs/guides/role-command-quick-reference.md`, connected via mutual cross-links.
- **Drift Prevention:** Integrated into `.agents/scripts/validate_kit.py` (`validate_generated_docs`).

---

## 3. Success Criteria

- [ ] `docs/guides/process-map.json` defines all 6 macro-stages, 17 Kanban stages, essential/complementary commands, input/output artifacts, `app` Git branch/automation points, and the 4 Bug & Hotfix paths.
- [ ] `python .agents/scripts/generate_process_map.py` deterministically renders `docs/guides/process-quick-reference.md` and `docs/guides/process-map.html` using Python stdlib only.
- [ ] `python .agents/scripts/generate_process_map.py --check` exits `0` when up to date and non-zero when either output has drifted from `process-map.json`.
- [ ] `docs/guides/process-quick-reference.md` renders valid Mermaid diagrams (Stages/Commands/Artifacts + Git Branch/Automation Topology) plus concise cheat-sheet tables.
- [ ] `docs/guides/process-map.html` opens cleanly with zero external network dependencies, displays the 3 synchronized lanes (Stages & Commands with click-to-copy + role filter, Artifacts I/O, SVG Git Metro Map with automation badges) and the collapsible 4 Bug & Hotfix Paths panel, using a high-contrast slate/blue/emerald/amber palette (zero purple/violet hex codes).
- [ ] `docs/guides/role-command-quick-reference.md` cross-links to both sibling quick-reference files.
- [ ] `python .agents/scripts/validate_kit.py` validates zero drift for `process-quick-reference.md` and `process-map.html` and passes with `0` errors.
- [ ] Unit tests in `.agents/scripts/tests/test_process_map.py` pass with 100% pass rate.

---

## 4. File Structure

```text
docs/
  guides/
    process-map.json                  # Single Source of Truth (app profile)
    process-quick-reference.md        # Generated Markdown + Mermaid guide
    process-map.html                  # Generated standalone interactive HTML map
    role-command-quick-reference.md   # Existing sibling guide (updated with cross-links)
  plans/
    process-quick-reference.md        # This implementation plan
.agents/
  scripts/
    generate_process_map.py           # Pure Python generator (--check, --open)
    validate_kit.py                   # Updated validate_generated_docs() drift check
    tests/
      test_process_map.py             # Unit tests for schema, rendering, and drift check
```

---

## 5. Task Breakdown

| ID | Task | Agent / Skills | Dependencies | INPUT → OUTPUT → VERIFY |
| :-: | :--- | :--- | :-: | :--- |
| **T1** | Create GitLab User Story (`wladimir_l_com/mentorkit`) and cut `feature/<id>-process-quick-reference` branch from `main` | `project-planner` (`@gitlab-issues`) | User OK | Drafted US → Open GitLab issue + active `Development` branch → `glab issue view <id>` & `git branch --show-current` |
| **T2** | Author `docs/guides/process-map.json` capturing all 6 stages, 17 Kanban states, essential/complementary commands, I/O artifacts, `app` Git/CI/1-OK automation points, and 4 Bug/Hotfix paths | `documentation-writer` (`@documentation-templates`) | T1 | Workflow `.md` files & rules → `docs/guides/process-map.json` → Valid JSON matching all workflow commands & branch rules |
| **T3** | Build `.agents/scripts/generate_process_map.py` (stdlib only, `--check`, `--open`) rendering Markdown/Mermaid and Standalone HTML | `backend-specialist` + `frontend-specialist` (`@clean-code`, `@frontend-design`) | T2 | `process-map.json` → `generate_process_map.py` → Script runs cleanly with exit code `0` and deterministic output |
| **T4** | Generate `docs/guides/process-quick-reference.md` and `docs/guides/process-map.html` | `documentation-writer` | T3 | `generate_process_map.py` → `.md` + `.html` outputs → Both files exist, `--check` passes, zero purple hex codes |
| **T5** | Add cross-links in `docs/guides/role-command-quick-reference.md` and integrate drift check into `.agents/scripts/validate_kit.py` | `backend-specialist` (`@clean-code`) | T4 | Existing guide & `validate_kit.py` → Cross-linked guide + drift validation → `python .agents/scripts/validate_kit.py` passes `0` errors |
| **T6** | Write unit tests in `.agents/scripts/tests/test_process_map.py` (schema completeness, deterministic Markdown/HTML output, `--check` failure on stale output, `validate_kit.py` integration) | `test-engineer` (`@testing-patterns`) | T5 | Generator + spec → `test_process_map.py` → `python -m unittest discover -s .agents/scripts/tests` passes 100% |
| **T7** | Phase X Verification: run all checks, visually inspect `process-map.html` in browser, and prepare `/dev finish` handoff | `qa-automation-engineer` (`@verify-changes`) | T6 | All deliverables → Verified outputs + browser screenshot check → All Phase X checks green |

---

## 6. Phase X: Verification Checklist

- [x] `python .agents/scripts/generate_process_map.py --check` returns exit code `0`.
- [x] `python -m unittest discover -s .agents/scripts/tests -p test_process_map.py -v` passes 100% (7/7 tests).
- [x] `python .agents/scripts/validate_kit.py` reports `0` `process_map.*` / `python.syntax` errors on all new/modified files *(pre-existing unrelated legacy frontmatter/count findings on `main` untouched)*.
- [x] Visual inspection of `docs/guides/process-map.html` in Chrome confirms legible 3-lane alignment, crisp SVG Git Metro Map spacing (zero overlaps/clipping), WCAG-AA Dark & Light Mode contrast, working role filter, complementary toggle, 4 Bug & Hotfix panel, and zero purple/violet hex codes.
- [x] Mermaid diagrams in `docs/guides/process-quick-reference.md` follow strict syntax rules (quoted labels, escaped table pipes, supported diagram types only).
- [x] `git status` confirms `.agents/skills/plan-writing/my-app-workspace.code-workspace` was left untouched.

## ✅ PHASE X COMPLETE
- Process Map Drift Check: ✅ Pass (`generate_process_map.py --check` exit 0)
- Unit Tests: ✅ Pass (7/7 in `test_process_map.py`)
- Browser Visual QA (Dark + Light Mode): ✅ Pass (0 console errors)
- Date: 2026-12-09
