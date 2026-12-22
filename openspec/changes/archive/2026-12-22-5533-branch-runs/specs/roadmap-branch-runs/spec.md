## ADDED Requirements

### Requirement: Branch-run setting and orchestration
The roadmap settings model SHALL accept `roadmap.<job>.branch_runs` from 1 to 4 with default 1, and `src/devops_cli/roadmap/branch_runs.py` SHALL plan single-unit or parallel fan-out plus checks-first judge Workflows on `<branch>-<i>`, reclaim stale branch-run pods, preserve branch-run branches until the judge ends, sum full-attempt cost fields, and group grades by `branch_runs`.

#### Scenario: Two branch runs fan out and judge
- **WHEN** `plan_branch_run_workflow` runs with `branch_runs=2`.
- **THEN** It plans two parallel steps on `<branch>-1` and `<branch>-2` holding semaphore `agent` and a `judge` step that runs after both.
