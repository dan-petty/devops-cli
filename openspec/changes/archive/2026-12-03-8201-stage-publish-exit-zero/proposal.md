# Proposal: #8201

## Why

In the live stage Job `devops-cli-stage-devops-cli-7971-51fab7` (runner `v0.272.0`), `prepare` ended the run as `skipped` with exit 0, because item #7971 holds a pushed branch. `publish` then logged `exit code 1` and the pod failed. The spec of `roadmap-implement-runner` already says that `publish` exits 0 when the plan leaves the item out. The code broke that rule.

## What Changes

- `publish_stage_job` reads the exit code that `prepare` recorded with `is None`, not with `or`. `StageJobExit.RESULT` is 0, so `or` gave `FAILURE` for each run that `prepare` ended with exit 0.
- A test ends a run in `prepare` with exit 0 and with exit 75, and expects the same code from `publish`.

## Capabilities

### Modified Capabilities

None. The requirement `publish` exits 0 when the plan leaves the item out (`roadmap-implement-runner`) already holds.

## Impact

- A skipped stage Job ends with exit 0 and no longer counts as a failed run.

## Feasibility

- The Job log shows `prepare` with `skipped, exit code 0` and `publish` with `skipped, exit code 1`. The test fails before the change (exit 1 for 0) and passes after it.

## Existing Tool Considered

None needed: the change is one comparison.
