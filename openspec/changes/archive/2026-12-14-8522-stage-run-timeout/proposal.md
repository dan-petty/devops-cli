# Proposal

## Why

The stage Coder agent checks its time budget only before each model request through a custom `within_budget` hook, so a running model call continues past the budget. The `fix-checks` agent has no in-process step end time and runs until the Job deadline kills it with exit 75 and no result line. The stage CI job-time read repeats its `check_job_time` call in a 2-attempt loop even though the GitHub session transport already retries failed GETs.

## What Changes

- Replace `within_budget` in `src/devops_cli/roadmap/stage/stage_agent.py` with `Agent.run_sync(..., timeout=...)` in `src/devops_cli/roadmap/stage/stage_job_phases.py` (Coder branch only) and map `RunTimedOut` to `StageEnd.TIMEOUT`. Delete `stage_agent_budget_spent` and stage uses of `RoadmapTimeBudgetError` while keeping `RoadmapTimeBudgetError` and `TimeBudget` for intake and `kill_of`.
- Record `ends` (start of `prepare_round` plus `roadmap.implement.step_time_limit_seconds`) in `AgentInput` (`src/devops_cli/roadmap/steps/fix_checks_phases.py`) and enforce it across `Agent.run_sync(timeout=...)`, hook install, and hook runs in `src/devops_cli/roadmap/phases/agent.py`, ending with `FailureClass.TIMEOUT` when `ends` expires.
- Remove the 2-iteration retry loop in `_time_premise_of` (`src/devops_cli/roadmap/stage/stage.py`) so `check_job_time` runs once through the retrying GitHub session transport.
- Update settings descriptions, margin comments, `docs/CLUSTER.md`, `tests/support/fakes/github.py`, generated docs (`docs/ERRORS.md`, `docs/ENV_VARS.md`, `docs/CONFIGURATION.md`), and OpenSpec specs.

## Capabilities

### Modified Capabilities

- `roadmap-stage/phases`: update the shared time-budget requirement to enforce the end time via `Agent.run_sync(timeout=...)`.
- `roadmap-stage/job`: update the exit-code requirement for a budget that ends during a run.
- `roadmap-fix-checks`: update the limits requirement to note the in-process step end time written by `prepare_round`.

## Impact

- Code: `src/devops_cli/roadmap/stage/stage_agent.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/roadmap/time_budget.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`.
- Tests & docs: stage/phase/fix-checks tests, `docs/CLUSTER.md`, regenerated `docs/ERRORS.md`, `docs/ENV_VARS.md`, `docs/CONFIGURATION.md`.

## Existing Tool Considered

Uses `pydantic-ai`'s built-in `Agent.run_sync(timeout=...)` (`RunTimedOut`) and `gidgethub`'s session transport retry hooks already in `pyproject.toml`, deleting custom timeout hook and retry loop code.
