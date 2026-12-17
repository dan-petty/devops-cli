# Tasks

## 1. Behavior

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_step_infra_plan.py`, `src/devops_cli/roadmap/steps/infra_plan.py`, `src/devops_cli/roadmap/failure.py`. Changes: `tests/commands/test_roadmap_step_infra_plan.py`, `tests/roadmap/steps/test_roadmap_step_infra_plan.py`, `tests/roadmap/test_roadmap_failure.py`.

- [ ] 1.1 Write the failing tests. In `tests/commands/test_roadmap_step_infra_plan.py`, change the failed-plan publish test to expect exit 0, the posted comment, and a result line with `result=failed`, `success=false` and `class=infra_plan`; add a test that the one-run form exits 0 for a plan with status `failed` and writes `class=infra_plan`; add a test that a publish failure with no typed class exits non-zero and writes `class=infra_plan_publish`. In `tests/roadmap/steps/test_roadmap_step_infra_plan.py`, update the direct `run_infra_plan` tests for the result return value. In `tests/roadmap/test_roadmap_failure.py`, add `FailureClass.INFRA_PLAN` to `TYPED_BY_SITE` and assert its action is `wait`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_infra_plan.py tests/roadmap/steps/test_roadmap_step_infra_plan.py tests/roadmap/test_roadmap_failure.py` fails on the new cases before the code changes.

- [ ] 1.2 Add `FailureClass.INFRA_PLAN = "infra_plan"` and its `FailureAction.WAIT` entry in `src/devops_cli/roadmap/failure.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py`

- [ ] 1.3 Change `publish_infra_plan` and `run_infra_plan` in `src/devops_cli/roadmap/steps/infra_plan.py` to return `InfraPlanResult` after posting the comment, and change `_run` and `_run_with_result_line` in `src/devops_cli/commands/roadmap_step_infra_plan.py` to exit 0 for a posted plan, write `result=failed` with `class=infra_plan` for a failed plan, and keep the typed error class or `infra_plan_publish` for an exception. Delete the non-zero return branch and the obsolete exit-1 assertions.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_infra_plan.py tests/roadmap/steps/test_roadmap_step_infra_plan.py`

## 2. Documents

Kind: documents. Changes: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/job-success.md`.

- [ ] 2.1 Add the `infra_plan` row with action `wait` to the failure class table in `docs/ROADMAP_WORKFLOW.md`, correct the `infra_plan_publish` row to name a failure to post the comment with no typed error, and update the infra-plan sentence in `docs/roadmap/job-success.md` to say that the result line carries a class on a failed plan also when the publish exits 0.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, run `kubectl -n devops get job <job> -o jsonpath='{.status.succeeded}'` and `kubectl -n devops logs <pod> -c publish` for the next `infra-plan` Job of dan-petty/homelab, or the Loki query `{namespace="devops"} |= "roadmap job result: job=infra_plan"` when the pod is gone, from the first `infra-plan` Job after the release until 24 hours after the release. The check passes when `status.succeeded` is `1` and the log holds one line with `job=infra_plan repo=dan-petty/homelab` and `success=false` with `class=infra_plan` when the plan failed, or `success=true` when the plan passed. Post the result in one comment on #10489 with the marker `<!-- devops-roadmap-agent-result -->`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
