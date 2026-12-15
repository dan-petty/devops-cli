## Context

`is_service_poll_paused()` reads the existing `roadmap:pause` key in `valkey-roadmap`. `implement_submit.py`, `fix_checks_row.py`, and `job_launcher.py` already gate submission on `is_service_poll_paused()`. `stage_submit.py` and `alternatives_submit.py` did not.

## Goals / Non-Goals

- **Goals:**
  - Stop `run_stage_round`, `_submit`, and `run_alternatives_round` from claiming items or calling `api.create_workflow` when `is_service_poll_paused()` is true.
  - Resume normal submission once `is_service_poll_paused()` returns false.
- **Non-Goals:**
  - Changing manual `devops argo workflows submit` or adding a new pause key.

## Decisions

- **Reuse `is_service_poll_paused()` from `job_launcher`:** Keeps all Service Workflow submitters aligned on the exact same pause state with zero new Valkey keys.
- **Check in both `run_stage_round` and `_submit`:** Avoids claiming items or deleting prior Workflows during a pause, while still guarding direct `_submit` calls.

## Risks / Trade-offs

- None: read-only planning, coverage metrics, and brain sync continue during a pause without launching new Workflows.
