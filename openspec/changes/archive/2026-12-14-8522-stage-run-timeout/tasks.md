# Tasks

## 1. Stage run timeout and single job-time read

- [x] 1.1 Remove `within_budget`, `deadline` on `build_stage_agent`, `stage_agent_budget_spent`, and stage uses of `RoadmapTimeBudgetError`; pass `timeout=` to `Agent.run_sync` in `stage_job_phases.py` and map `RunTimedOut` to `StageEnd.TIMEOUT`.
- [x] 1.2 Replace the 2-attempt loop in `_time_premise_of` (`stage.py`) with a single `check_job_time` call.

## 2. Fix-checks step end time

- [x] 2.1 Write `ends` from `prepare_round` into `AgentInput`, pass it via `AgentRequest`, and enforce `ends` across `pre_commit`, hook install, hook runs, and `_Conversation.turn` in `phases/agent.py` with `FailureClass.TIMEOUT`.

## 3. Docs, tests, and OpenSpec

- [x] 3.1 Add tests for hanging stage/fix-checks turns, expired `ends`, hook install/run timeout capping, and 404/502 job-time reads.
- [x] 3.2 Update margin descriptions, `docs/CLUSTER.md`, `tests/support/fakes/github.py`, regenerate docs, and archive this change.
