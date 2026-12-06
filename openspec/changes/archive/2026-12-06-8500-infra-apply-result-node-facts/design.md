# Design

## Decisions
- Add `InfraApplyResult` (`applied`, `failed`) alongside `GradeCheckResult` in `src/devops_cli/roadmap/job_result.py` and map `ApplyResult.OK -> applied`, `REFUSED`/`STOPPED -> failed`.
- Carry optional `item: int | None` on `ApplyRequest` so `run_infra_apply` passes `--pull` without breaking test fakes of `apply_runner`.
- Wrap `apply_saved_plan` in `attempt_context()` when none is active so `#5168` attempt metrics join `hosts`, `changed`, and `retries` in `log_job_result`.
- Read all 7 new node fields in `node_state`, map GPU labels via constants (including new `CONST_K8S_GPU_PRODUCT_LABEL`), and render empty mark `""` when missing.

## Rejected alternatives
- Reusing an existing `RoadmapJob` member (mixes infra apply grades with other jobs).
- Routing users to `kubectl get nodes` (loses inventory host correlation).
