# Proposal: #10960

## Why
`devops roadmap stage` emitted `docs(spec): plan #<issue> ...` even in repositories whose `.github/labels.yml` does not declare `scope/spec`. `implement_pull.py` and `pr_verdict.py` expect `docs: plan #<issue> ...` for those repositories, so readiness and merge checks misclassified the plan PR as an implementation PR.

## What Changes
- Add `*, has_spec_scope: bool = True` to `plan_texts` in `src/devops_cli/roadmap/stage/stage_candidate.py` and forward it to `plan_title`.
- Add `_clone_has_spec_scope(source)` in `src/devops_cli/roadmap/stage/stage_job_phases.py` and pass `has_spec_scope` to `plan_texts`.
- Add unit test coverage in `tests/roadmap/stage/test_roadmap_stage_candidate.py`.

## Capabilities
- `roadmap-stage-plan-titles`: Matches plan PR title scope to repository label declarations.

## Impact
Plan PRs in repositories without `scope/spec` (for example `dan-petty/infra`) receive `docs: plan #<issue> ...` titles and pass readiness/merge checks.

## Feasibility
Reproduced on `dan-petty/infra#623` (`#622`). Verified `plan_title` already supports `has_spec_scope`.

## Existing Tool Considered
Reuses existing `declared_label_names` and `plan_title(..., has_spec_scope=...)`.
