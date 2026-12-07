# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for reopened Items with no Status/Owner, rounds without reopen events, and claimed Items skipped.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap -k reopen -q`
- [x] 1.2 Collect `IntakePlan.reopened` in `plan_intake` and call `write_status` with `StatusFacts(needs_refine=True)` in the intake row.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap -k "reopen or intake" -q`

## 2. Documents

- [x] 2.1 Document the reopen transition and `status/*` rule in `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/intake.md`.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
