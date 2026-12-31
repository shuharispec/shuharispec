---
name: photo
version: 1.0.0
description: Short alias for /refin photo to inspect or diff Living Feature Specs (docs/features/) across environments without switching Git branches.
when_to_use: "When inspecting the current Living Feature Spec photo of any environment (local, dev, staging, preprod, prod) or diffing two environments (/photo, alias for /refin photo)."
allowed-tools: read_file, run_command
---

# /photo - Environment Functional Photo Inspector (Alias for `/refin photo`)

$ARGUMENTS

---

## Purpose

Fast read-only support command to inspect what a domain currently does in any environment (`local`, `dev`, `staging`, `preprod`, `prod`, or any Git ref) or compare functional changes between two environments — without switching Git branches.

Delegates directly to **`/refin photo`** in `<plugin-root>/skills/refin/SKILL.md`.

---

## Usage Examples

```
/photo                                        - List all living feature domains in local workspace
/photo campaigns --env dev                    - Inspect campaigns feature photo running in Dev (origin/dev)
/photo --env staging                          - Inspect Staging feature photo (origin/main)
/photo --diff prod..staging                   - Summarize business-level Added/Modified/Removed going to Prod
/photo --scope arch --env dev                 - Inspect Living Platform Architecture (docs/architecture/) in Dev
/photo --arch --diff prod..staging            - Summarize architectural changes going to Prod
/photo --scope all --diff staging..dev        - Inspect both docs/features/ and docs/architecture/ diffs
```

---

## Environment Ref Map (`app` Profile Default)

| Environment | Git Ref |
| :--- | :--- |
| `local` | Active working tree (`docs/features/`) |
| `dev` | `origin/dev` *(fallback `origin/main` in `toolkit` profile)* |
| `staging` | `origin/main` |
| `preprod` | Latest `v*-rc.*` tag |
| `prod` | Latest stable `v*.*.*` tag |
