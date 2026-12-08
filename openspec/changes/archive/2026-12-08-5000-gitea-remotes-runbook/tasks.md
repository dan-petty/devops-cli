# Tasks

## 1. Runbook & Docs Check
- [x] 1.1 Write `docs/repos/gitea-remotes.md` covering all nine live checks, pass criteria, failure notes, and keyring setup
  - Verification: `$ uv run --no-sync devops docs check`
- [x] 1.2 Verify `docs-check` and `rumdl-check` pre-commit hooks pass across all files
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`
