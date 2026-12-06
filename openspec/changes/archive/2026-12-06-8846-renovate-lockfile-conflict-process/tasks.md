# Tasks

## 1. Documentation

Kind: other (documents). Reads: `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`, `.github/renovate.json`. Changes: `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`.

- [x] 1.1 Document the Renovate lockfile conflict resolution workflow in `docs/ROUTINE_TASKS.md` and link it from `docs/SDLC.md`.
  - Verification: `$ uv run devops docs check`
- [x] 1.2 Verify Markdown links and anchors in the changed documents.
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/ROUTINE_TASKS.md docs/SDLC.md`
