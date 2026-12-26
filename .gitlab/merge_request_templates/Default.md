## Summary
<!-- Briefly describe what this Merge Request changes and why. -->

Refs #<issue-id>

## Checklist
- [ ] Branch follows Conventional naming (`feature/<id>-*`, `fix/<id>-*`, `chore/<id>-*`)
- [ ] Commits follow Conventional Commits (`feat(#<id>): ...`, `fix(#<id>): ...`, `chore(#<id>): ...`)
- [ ] `node --test bin/cli.test.js` passes
- [ ] `python -m unittest` suites pass
- [ ] `docs/features/` updated via `/refin sync <id>` (if business behavior or contracts changed)
- [ ] No secrets, `.env`, `.private/`, or local workstation paths included
