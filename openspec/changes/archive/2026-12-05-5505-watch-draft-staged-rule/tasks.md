# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for Staged single-path rule, draft route, cycle cap, dry-run, `[skip ci]`, exit 75, and `docs/ROADMAP_WORKFLOW.md` invariants
  - Verification: `$ uv run pytest tests/invariants/test_roadmap_workflow_doc.py tests/roadmap/test_watch_draft_staged_rule.py -q`
- [x] 1.2 Implement `DueStep.DRAFT`, `WatchRecordKey.CYCLES`, `due_jobs` Staged guard in `watch_row`, retry exit 75 in `ready.py`/CLI, and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run pytest tests/invariants/test_roadmap_workflow_doc.py tests/roadmap/test_watch_draft_staged_rule.py tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/test_roadmap_watch_plan_branch.py tests/roadmap/test_roadmap_watch_scoped.py tests/commands/test_roadmap_step_watch.py tests/commands/test_roadmap_step_ready.py tests/roadmap/test_due_jobs.py tests/roadmap/steps/test_roadmap_step_watch.py tests/roadmap/steps/test_roadmap_step_ready.py -q`

## 2. Documents

- [x] 2.1 Update `docs/ROADMAP_WORKFLOW.md` with the Staged rule, the draft route, `watch.cycles`, and G1 effort limit
  - Verification: `$ uv run devops docs check`
