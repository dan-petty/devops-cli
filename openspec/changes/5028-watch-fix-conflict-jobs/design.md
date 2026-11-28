## Context

The Service watch row (`watch_row.py`) evaluates open pull requests via `due_steps(state)` (`steps/watch.py`) and delegates `fix-checks` Job scheduling to `fix_checks_row.py` + `job_launcher.py`. The `fix-conflict` step (`commands/roadmap_step_fix_conflict.py`, `#5019`) runs `devops roadmap step fix-conflict --repo <repo> --pull N --head <head> [--confirm]` on the three-container `devops-cli-runner` template.

## Goals / Non-Goals

- Goals:
  - Trigger one `fix-conflict` runner Job from `due_steps` when `verdict == CONFLICT` on an unclaimed, unstopped bot pull request (`DueStep.FIX_CONFLICT`), with no due mark.
  - Reuse `job_launcher.py` (`RunnerUnit`, `launch`, `model_slots`, `runner_job`), `build_job`, `RUNNER_TEMPLATE`, and `RUNNER_SIZES[0]`.
  - Use unit key `<pr>:<base>:<head>` with `RepoRef.unit_name(ServiceRow.FIX_CONFLICT, ...)` so duplicate creates return `409` (`ClusterJobExistsError`).
  - Default `roadmap.fix_conflict.mode` to `"plan"` (zero GitHub writes, no `--confirm`); `"off"` stops launching; `"on"` passes `--confirm` and records `fix_conflict.units`.
- Non-Goals:
  - Tier 2 model conflict resolution (`#6640`).
  - Argo WorkflowTemplates migration (`#5014`).

## Decisions

- **Reuse `fix_checks_row` launcher mechanics**: Parameterize shared unit queue, reporting, and expiration helpers in `fix_checks_row.py` rather than duplicating `_Queue`, `_starts`, `_report`, and `_expire`.
- **Use `RUNNER_SIZES[0]`**: Matches `admissionpolicy.yaml` (`1 CPU / 5Gi`) while remaining the small runner size row of `implement_size.py`.
- **Preserve `#6559` delivery draft stop behavior when not in `on` mode**: A delivery draft with `CONFLICT` takes `DueStep.FIX_CONFLICT` when `fix_conflict.mode == "on"` and no unit for `<pr>:<base>:<head>` has ended without resolution; otherwise it keeps `DueStep.STOP`. Non-delivery unclaimed bot pull requests route to `DueStep.FIX_CONFLICT`.
