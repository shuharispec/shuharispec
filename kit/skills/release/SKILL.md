---
name: release
version: 1.1.0
description: Guided Release Pipeline workflow (staging, rc, prod, hotfix, validate) enforcing selective Feature-Branch Promotion, SemVer tags, mandatory back-merges, and human approval gates.
when_to_use: "When promoting Done branches to Staging, cutting SemVer release candidates for PreProd, executing Staging/PreProd validation, or publishing Production releases (/release)."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /release - Guided Release & Environment Promotion Workflow

$ARGUMENTS

---

## Purpose

Drives the **Release Pipeline** (`Done` -> `StagingBacklog` -> `StagingValidation` -> `StagingValidated` -> `PreProdBacklog` -> `PreProdValidation` -> `PreProdValidated` -> `Closed`) and **Emergency Production Hotfixes**.

**Governance:** Follows `<plugin-root>/rules/kanban-workflow.md`, `<plugin-root>/rules/gitlab-kanban.md`, and `the deployment-procedures companion skill (if installed)`.
**Role-Gated Stage Chaining:** Before running `staging`, `validate`, `rc`, or `prod` on an issue in an earlier stage, run `stage_chain.py --repo . --issue <id> --target-cmd "release <subcmd>" --json`. If `allowed: false`, halt immediately (missing role, missing `.agents/team-map.json`, or unverified intermediate deliverable). If authorized, execute all non-skippable intermediate guards (`/verify`, `/refin sync`, `/qa check`, 5-Phase Safety Check before `prod`), preserve Feature-Branch Promotion (`feature/* -> dev -> main` + `main -> dev` + tags), and bundle KPI anchor stamps (`Refin`, `Done`) + `[Flow/Chain]` note under the `1 OK Gate`.
**Safety Rule (MANDATORY):** Every promotion, selective merge, branch deletion, tag push, or production deploy **MUST** present a pre-flight summary + exact Git/CI/GitLab commands and receive **explicit human confirmation** before executing.

---

## Sub-commands

```
/release staging <id1> [id2...]        - Selectively promote Done branches into main (Staging) + sync main -> dev
/release validate <staging|preprod>    - Guide PO/Business homologation (approve or open fix-forward/revert bug)
/release rc <vX.Y.Z-rc.N>              - Cut Release Candidate tag on main (StagingValidated -> PreProdBacklog)
/release prod <vX.Y.Z>                 - Cut Production SemVer tag on main (PreProdValidated -> Closed) + release notes
/release hotfix <issue-id>             - Express Prod hotfix from latest vX.Y.Z tag + mandatory back-merge to main & dev
```

---

## 1. `/release staging <id1> [id2...]` *(Selective Promotion — 1 Confirmation Gate)*

1. **Eligibility Check:**
   - Query each requested `#<id>` on GitLab (`glab issue view <id>`).
   - **Block immediately** if any issue is NOT in `Done` or carries the `Blocked` label (never merge `dev` blindly into `main`).
   - Verify the corresponding `feature|fix|chore/<id>-*` branch exists.
2. **Pre-Flight Preview:**
   - Preview the exact branches to merge cleanly into `main` (and delete afterward).
   - Preview the expected business-level diff using `/photo --diff prod..staging` (plus the incoming branches).
3. **Wait for Explicit Human OK**, then execute:
   - Merge each approved branch/MR **sequentially** into `main` (never fire parallel merges without re-checking mergeability), verifying `glab mr view <iid> --output json` reports `state == "merged"` (halt immediately if GitLab queued auto-merge or flagged `conflict` / `unmergeable`), and delete the merged delivery branch.
   - Push `main` (triggers `deploy:staging` and `sync_kanban.py` -> `StagingBacklog`).
   - Sync **`main -> dev`** so `dev` stays up to date without stale drift.
   - Post `[Release]` handoff notes on each promoted issue and output the updated `/photo --diff prod..staging` summary for Business/PO homologation.

---

## 2. `/release validate <staging|preprod> <id1> [id2...]`

Guides Business/PO homologation in `Staging` or `PreProd`:
- **Start validation:** Move `StagingBacklog` -> `StagingValidation` (or `PreProdBacklog` -> `PreProdValidation`) and present a concise business checklist from `/photo --env <staging|preprod>`.
- **Verify Deployment & Run Environment-Bound Tests:** Confirm the target environment (`Staging` or `PreProd`) is deployed with the promoted `main` commit or `vX.Y.Z-rc.N` tag, then execute automated E2E and API smoke suites **against that exact environment's URL** (`PLAYWRIGHT_BASE_URL=<staging-url|preprod-url>`) consulting `docs/architecture/06-quality-and-testing.md` and `08-environments-and-deploy.md` (falling back non-blockingly to `.agents/project-config.json` if `open` or missing) before approving.
- **Approve (after 1 OK):** Move to `StagingValidated` (or `PreProdValidated`) with `[Release]` approval note.
- **Reject (defect found in Staging/PreProd, after 1 OK):**
  - Keep `#<id>` in `StagingValidation` / `PreProdValidation` and add `Blocked`.
  - Open a linked `type:bug` in `Development` branching off **`main`** (*fix-forward* — or offer `git revert` if `#<id>` must be held back from the release). If in `PreProd`, remind the team to cut `vX.Y.Z-rc.(N+1)` once fixed.

---

## 3. `/release rc <vX.Y.Z-rc.N>` *(PreProd Release Candidate — 1 Confirmation Gate)*

1. Verify all issues targeted for PreProd are in `StagingValidated` (none `Blocked`).
2. **Release Ancestry & Open-MR Gate (MANDATORY before tagging):**
   - Run `python <plugin-root>/skills/flow/scripts/trace_issue.py <id> --repo . --verify-merged origin/main` for every candidate issue `#<id>` and verify via `glab mr list --state opened` that **no open MR** exists for any candidate issue.
   - **Block tagging immediately** if any candidate issue's delivery commit is missing from `origin/main` (excluding `chore(release):` metadata commits) or has an unmerged/conflicting MR.
3. **Version Sync Gate (MANDATORY before tagging):**
   - Inspect every repository version manifest (`package.json`, `plugin.json`, `kit/VERSION`, `.csproj`, `pyproject.toml`, `Cargo.toml`, etc.) and compare its base version against `X.Y.Z`.
   - If any manifest differs from `X.Y.Z`, stage a version-bump commit on `main` (`chore(release): bump version to X.Y.Z`, plus `main -> dev` sync in `app` profile) inside this **same `1 OK Gate`** before creating the tag. Never push a tag against an unbumped commit.
4. Run pre-deployment checks (`/deploy check`: build, lint, tests, security/env check).
5. Present the candidate issue list, `/photo --diff prod..staging` summary, any required version-bump commit, and exact `git tag -a <vX.Y.Z-rc.N> -m "..."` + `git push origin <vX.Y.Z-rc.N>` commands.
6. **Wait for Explicit Human OK**, execute the bump (if needed) + tag push (triggers `deploy:preprod` and `sync_kanban.py` -> `PreProdBacklog`).
7. **CI Green Gate (MANDATORY after pushing tag):** Verify the tag pipeline (`validate-tag`, tests, package publish) finishes green before confirming `PreProdBacklog` readiness.

---

## 4. `/release prod <vX.Y.Z>` *(Production Release — 1 Confirmation Gate)*

1. Verify all release issues are in `PreProdValidated` (none `Blocked`), confirm every issue passes the **Release Ancestry & Open-MR Gate** (`trace_issue.py <id> --repo . --verify-merged origin/main` + zero open MRs), and confirm repository version manifests on `main` already match `X.Y.Z` (halt immediately on mismatch).
2. Run the **5-Phase Deployment Safety Check** (`deployment-procedures`), cross-checking `docs/architecture/08-environments-and-deploy.md` and `10-observability-and-operations.md` (Prepare, Backup/RPO-RTO verified, Rollback plan ready using previous `vX.Y.Z` tag, Monitoring/alerts ready; emit a non-blocking informational warning and fall back to `.agents/project-config.json` defaults if those topics are `open` or missing).
3. Generate concise **Release Notes** from `/photo --diff <prev-prod-tag>..main` (excluding pre-release QA bugs).
4. Present exact `git tag -a <vX.Y.Z> -m "..."` + `git push origin <vX.Y.Z>` commands (and if `.agents/team-map.json` exists, run `python <plugin-root>/scripts/generate_team_map.py --handoff "Release Prod"` to include public `@mentions` and optional external release notification drafts) and **wait for Explicit Human OK** (never dispatch external skills without explicit approval; never paste `.team-contacts.local.json` into GitLab notes).
5. After push (`deploy:prod` + `sync_kanban.py` -> `Closed`), **verify the tag CI pipeline finishes green** and prompt post-deploy verification (health checks, logs, key flows).

---

## 5. `/release hotfix <issue-id>` *(Emergency Production Track — 1 Confirmation Gate)*

1. **Branch Origin:** Cut `hotfix/<id>-<slug>` from the **latest stable `vX.Y.Z` tag** (never from `dev` or unverified `main`).
2. **Express Validation & Patch Release:**
   - Once fixed and verified (`/dev check`, conditional `/refin sync` if business behavior changed), bump repository version manifests on `hotfix/<id>-<slug>` to `X.Y.(Z+1)` before cutting patch RC `vX.Y.(Z+1)-rc.1` (mentioning `hotfix/<id>` in tag message so `sync_kanban.py` tracks it) and, upon approval + green tag CI, final patch tag `vX.Y.(Z+1)` (`Closed`).
3. **Mandatory Back-Merge (NEVER SKIP):**
   - Merge `hotfix/<id>-<slug>` back into **`main`** and **`dev`**, delete `hotfix/<id>-<slug>`, and flag any open `feature/*` branches to pull/rebase the hotfix.
