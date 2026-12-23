# Proposal: #11193

## Why
When `collect_infra_apply` calls `apply_saved_plan(record=False)` during the phased `agent` step and the apply is refused or stops mid-change, `apply_saved_plan` skips `record_apply` and raises before `write_output` runs. Because `agent` is an `initContainer`, exiting non-zero prevents `publish` from starting, so no audit record, metric, `infra_apply` result line, PR comment, or failure issue is written.

## What Changes
- Add optional keyword-only `on_failure: Callable[[ApplyReport], None] | None = None` to `apply_saved_plan` in `src/devops_cli/infra/apply.py`, invoking it with the `REFUSED` or `STOPPED` `ApplyReport` in `except BaseException` before re-raising.
- In `collect_infra_apply` (`src/devops_cli/roadmap/steps/infra_apply.py`), pass `on_failure` to capture the failure report, catch `Exception` when a failure report was captured, write `out/infra-apply.json`, and return so `publish` runs, posts the comment, records the audit event, metric, and `infra_apply` line, opens/updates the failure issue, and exits `1`.
- Add `test_phased_apply_records_a_refused_or_stopped_apply_in_publish` in `tests/commands/test_roadmap_step_infra_apply.py` covering both `check_plan` refusal and mid-apply `_apply` failure.

## Capabilities
- Modified: `infra-apply` — ensure a refused or stopped phased apply still writes `out/infra-apply.json` so `publish` records it and exits `1`.

## Impact
- Refused and stopped phased infra applies now produce the same audit record, metric, result line, comment, and failure issue as the one-run form.

## Feasibility
Reproduced in `tests/commands/test_roadmap_step_infra_apply.py::test_phased_apply_records_a_refused_or_stopped_apply_in_publish`, which failed on both `check_plan` (`refused`) and `_apply` (`stopped`) before the fix because `agent` exited `1` without writing `out/infra-apply.json`.

## Existing Tool Considered
Not applicable; small bug fix in the existing `apply_saved_plan` / `collect_infra_apply` handoff.
