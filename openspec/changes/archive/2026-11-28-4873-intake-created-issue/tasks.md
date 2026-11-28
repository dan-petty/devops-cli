# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for timed-out `create_issue` reconciliation (match and no-match), immediate `Filed #N.` output before follow-up writes, external `priority/*` placement counted via `RoadmapItemChangedError` fallback, and post-create read/write failure reporting without next-run retry text
  - Verification: `$ uv run pytest -n 0 tests/roadmap/intake/test_roadmap_intake_write_failures.py tests/roadmap/intake/test_roadmap_intake_command.py`
- [x] 1.2 Implement timed-out create lookup in `src/devops_cli/roadmap/stores/github_store.py`, immediate `on_filed` reporting, external placement counting, and post-create failure reporting in `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/commands/roadmap_jobs.py`, and `src/devops_cli/lang/en/messages.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/intake/`

## 2. Documents

- [x] 2.1 Validate OpenSpec and pass static CI gates
  - Verification: `$ uv run devops ci --check --only format,lint,typecheck,docs,openspec,test-tree,startup-imports,security,swallowed-failures,constructs,domain,deps`
