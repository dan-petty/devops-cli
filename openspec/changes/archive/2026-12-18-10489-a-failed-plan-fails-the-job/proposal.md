# Proposal: #10489

## Why

An `infra-plan` Job ends in state Failed when the plan has a failed host, although the publish phase posted the comment. Each such Job fires `KubeJobFailed` until its 24-hour `ttlSecondsAfterFinished` ends. The result line also writes `class=infra_plan_publish`, which names the publish phase and not the plan (#10489). The issue reports 15 failed `devops-cli-infra-plan-homelab-*` Jobs and 12 `failed class=infra_plan_publish` result lines since 2026-12-16T18:00Z.

## What Changes

- The `publish` phase of `devops roadmap step infra-plan` exits 0 after it posts the comment for a plan with status `failed`. It exits non-zero only when it cannot post the comment.
- The one-run form of `devops roadmap step infra-plan` exits 0 after it posts the comment for a plan with status `failed`.
- The result line of a posted plan with status `failed` keeps `result=failed` and `success=false`, and writes `class=infra_plan`. A publish failure with a typed error keeps the class of the error, such as `ci_infra`. A publish failure with no typed error writes `class=infra_plan_publish`.
- Add the failure class `infra_plan` with the default action `wait` to `FailureClass` and `ACTION_BY_CLASS`.
- Update the `infra-plan` and `roadmap-failure-taxonomy` specs and the failure class table in `docs/ROADMAP_WORKFLOW.md`.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `infra-plan`: the exit code and the result class of the publish phase and the one-run form after they post a failed plan.
- `roadmap-failure-taxonomy`: the class list and the default action table add `infra_plan`.

## Impact

- Changed source: `src/devops_cli/roadmap/steps/infra_plan.py`, `src/devops_cli/commands/roadmap_step_infra_plan.py`, `src/devops_cli/roadmap/failure.py`.
- Changed tests: `tests/commands/test_roadmap_step_infra_plan.py`, `tests/roadmap/steps/test_roadmap_step_infra_plan.py`, `tests/roadmap/test_roadmap_failure.py`.
- Changed documents: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/job-success.md`.
- No new dependency, setting, manifest or Secret key.

## Feasibility

**Premise verdict:** holds

- `publish_infra_plan` returns `1` when `output.plan.status is PlanStatus.FAILED` (`src/devops_cli/roadmap/steps/infra_plan.py:237`), and `run_infra_plan` returns `1` for the same status (`src/devops_cli/roadmap/steps/infra_plan.py:268`).
- `_run_with_result_line` writes `result=failed` with `FailureClass.INFRA_PLAN_PUBLISH` for each non-zero return (`src/devops_cli/commands/roadmap_step_infra_plan.py:100-103`), and `openspec/specs/infra-plan/spec.md:352-398` records this behavior.
- `FailureClass` holds `INFRA_PLAN_PUBLISH` and `ACTION_BY_CLASS` maps it to `wait` (`src/devops_cli/roadmap/failure.py:111`, `:181`).
- `openspec/changes/` holds no active change that modifies the `infra-plan` or `roadmap-failure-taxonomy` specs.
- The issue #10489 is open in the read-only snapshot and has `status/ready`.

## Existing Tool Considered

The alternatives check of 2026-12-17 in #10489 records verdict `none` and no tool: the work is an internal change to the exit code and result class of the `infra-plan` publish phase. Written cost of the build: about 10,000 tokens and 30 minutes, as the issue gives. Internal code deleted: the `return 1 if ... PlanStatus.FAILED else 0` branches in `publish_infra_plan` and `run_infra_plan`, and the non-zero return branch of `_run_with_result_line`.
