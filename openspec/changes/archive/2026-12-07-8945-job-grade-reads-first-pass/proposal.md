# Proposal: #8945

## Why
The result line writer scores every job in `FIRST_PASS` (11 workflows) and logs `first_pass=true|false` on each line, whereas `job_grade_report.py` recomputed first passes from count labels via a stale 5-job `FIRST_PASS_LIMITS` map. Six workflows (`refine`, `refine_judge`, `alternatives`, `intake`, `fix_checks`, `fix_conflict`) therefore received `first_pass=None` in workflow rows and grade checks while model rows already read `first_pass=true` for all 11 workflows.

## What Changes
- Delete `FIRST_PASS_LIMITS` (and remove it from `__all__`) in `src/devops_cli/roadmap/job_result.py`.
- Replace `_FIRST_PASS_COUNTS`, `_first_pass_limits`, and `_is_first_pass` in `src/devops_cli/roadmap/job_grade_report.py` with `first_pass` extraction (`| regexp \` first_pass=(?P<first_pass>\S+) \``) and `first_pass="true"` filtering in `GradeQueryKind.FIRST_PASSES` and `EngineQueryKind.FIRST_PASSES`, plus `first_pass` extraction in `GradeQueryKind.DRAFTED`.
- Score workflow rows, `_first_passes`, `_drafted`, and `_engine_first_passes` directly from `first_pass` restricted to jobs in `FIRST_PASS` via `_has_model_first_pass_rule`, keeping `first_pass=None` for un-ruled jobs such as `retitle`, `review`, and `grade_check`.
- Update `eval_grades` help text (`src/devops_cli/lang/en/help.py`), `docs/roadmap/job-success.md`, generated `docs/commands/roadmap.md`, and OpenSpec deltas (`jev-job-result-line`, `roadmap-job-grades`).
- Update tests, recorded fixtures, and snapshots for the unified `first_pass` source.

## Capabilities
- `jev-job-result-line`: Grade report scores `jev` via `SUCCESS_RESULTS` and the `first_pass` field for jobs in `FIRST_PASS`.
- `roadmap-job-grades`: `DRAFTED` and `FIRST_PASSES` queries retain `first_pass` rather than count-limit labels.

## Impact
- `src/devops_cli/roadmap/job_result.py`
- `src/devops_cli/roadmap/job_grade_report.py`
- `src/devops_cli/lang/en/help.py`
- `docs/roadmap/job-success.md`
- `docs/commands/roadmap.md`
- `openspec/specs/jev-job-result-line/spec.md`
- `openspec/specs/roadmap-job-grades/spec.md`
- `tests/roadmap/test_job_grade_report.py`, `tests/roadmap/test_jev_job_result.py`, `tests/roadmap/test_job_grade_code_review.py`, `tests/roadmap/steps/test_roadmap_step_grade_check.py`, `tests/fixtures/roadmap/job_grades/replies.json`, `tests/roadmap/__snapshots__/test_job_grade_report.ambr`

## Feasibility
Confirmed in `job_result.py:180-227`, `job_grade_report.py:839-967,1103-1895`, and `grade_check.py:467-512`.

## Existing Tool Considered
Loki LogQL `regexp` parser and label filter are already used by `ModelQueryKind.FIRST_PASSES` in the same file; reusing `first_pass` removes duplicated rule evaluation with no new dependencies.
