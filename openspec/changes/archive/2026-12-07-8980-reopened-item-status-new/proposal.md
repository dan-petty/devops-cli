# Proposal: #8980

## Why

When a closed Item reopens, it holds no `status/*` label because `clear_closed_issues` removes `status/*` and `owner/*` on close. Intake only decides open issues with no `priority/*` label, so reopened Items stay invisible to refine, stage, and implement.

## What Changes

- Collect open Items that hold a `priority/*` label, no `status/*` label, and no `owner/*` label on `IntakePlan.reopened`.
- Write `status/new` and the record Status `New` through `write_status(store, item, StatusFacts(needs_refine=True))` in `_run_intake_adapter` (regardless of reopen events) and in `_intake_one` on `reopened` deliveries, making zero model requests.
- Add the reopen state transition row and `closed --> new: Reopen` arrow in `docs/ROADMAP_WORKFLOW.md` and document the rule in `docs/roadmap/intake.md`.

## Capabilities

### Modified Capabilities

- `roadmap-intake-writes`: restore `status/new` through `write_status` for open Items lacking both `status/*` and `owner/*` labels in the intake row.

## Impact

- `src/devops_cli/roadmap/intake/intake.py`
- `src/devops_cli/roadmap/run.py`
- `docs/ROADMAP_WORKFLOW.md`
- `docs/roadmap/intake.md`
- `tests/roadmap/test_roadmap_run_intake_row.py`

## Feasibility

Verified against `status_sync.write_status`, `run._run_intake_adapter`, `run._intake_one`, `docs/ROADMAP_WORKFLOW.md`, and `docs/roadmap/intake.md`.

## Existing Tool Considered

Reused `status_sync.write_status` (`StatusFacts(needs_refine=True)`) and the intake row's listing read (`plan_intake` -> `run.items`) rather than adding a GitHub Actions workflow, which would bypass the job record and require copying across repositories (ADR 0042).
