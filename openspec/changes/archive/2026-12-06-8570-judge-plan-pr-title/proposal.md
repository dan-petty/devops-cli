# Proposal: #8570

## Why
`kind_of` in `src/devops_cli/roadmap/implement/implement_pull.py` classifies an open pull request as `DraftKind.STAGE_PLAN` only when `stage.pr` matches the pull request number (or collides with `implement.pr`). When an implement run wrote `implement.pr` onto an open stage-plan pull request (or `stage.pr` was absent/cleared while `implement.pr` remained), the judge treated the pull request as `DraftKind.IMPLEMENT`, causing `draft_readiness` and merge readiness checks to apply delivery rules to a stage-plan PR.

## What Changes
- Update `kind_of` so any pull request matched by `implement.pr` whose title carries a stage-plan prefix (`docs(spec): plan`, `docs: plan` when `scope/spec` is absent, or legacy `docs(openspec): plan`) resolves to `DraftKind.STAGE_PLAN` even when `stage.pr` does not match.
- Add `is_stage_plan_pull` in `implement_pull.py` and use it in `prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted` so `implement.pr` is never written while the open pull request still carries a stage-plan title (until delivery metadata or draft creation transitions the title to a delivery title).

## Capabilities
- `pr-merge-readiness`: Classify `implement.pr` references to stage-plan PRs as `DraftKind.STAGE_PLAN` and keep `implement.pr` unset on stage-plan pulls during `prepare` and `publish`.

## Impact
- `src/devops_cli/roadmap/implement/implement_pull.py`
- `src/devops_cli/roadmap/implement/implement_report.py`
- `src/devops_cli/roadmap/implement/implement_phases.py`
- `tests/roadmap/test_roadmap_draft_readiness.py`
- `tests/roadmap/implement/test_roadmap_implement_phases.py`

## Feasibility
Confirmed against `implement_pull.py`, `implement_report.py`, `implement_phases.py`, and existing readiness tests on `origin/main` commit `78bb16ddd`.

## Existing Tool Considered
Reused existing `kind_of`, `is_plan_title_prefix`, `store_has_spec_scope`, and `get_pull_status` helpers in `devops_cli.roadmap.implement.implement_pull`; no external tool or library is needed.
