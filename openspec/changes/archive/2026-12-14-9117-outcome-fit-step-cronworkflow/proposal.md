## Why

`run_weekly_outcome_fit` (`src/devops_cli/roadmap/outcome_fit.py`) had no CLI step or scheduled CronWorkflow caller, and its one-window `is_job_held` gate could hold a job after a single good day instead of requiring 3 consecutive daily checks at >= 0.80 with >= 30 attempts (`evaluate_held_grade`).

## What Changes

- Replace `is_job_held` in `src/devops_cli/roadmap/outcome_fit.py` with `held_grade_for_job`, delegating to `evaluate_held_grade` over `JobOutcomeData.daily_snapshots`, and extract `fetch_daily_snapshots` in `src/devops_cli/roadmap/steps/grade_check.py`.
- Add `src/devops_cli/roadmap/steps/outcome_fit.py` (`fetch_outcome_fit_jobs`, `dry_run_outcome_fit`, `run_outcome_fit`) and `src/devops_cli/commands/roadmap_step_outcome_fit.py` registered as `devops roadmap step outcome-fit` (`--repo`, `--all`, `--loki-url`, `--confirm`, `--dry-run`, `--skip-if-paused`).
- Add `k8s/devops/cronworkflow-outcome-fit.yaml` (`30 6 * * 1`), `k8s/devops/workflowtemplate-outcome-fit.yaml`, and `k8s/devops/networkpolicy-outcome-fit.yaml`, and list them in `k8s/devops/kustomization.yaml`.
- Update `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, and generated CLI docs; add unit and stack manifest tests.

## Capabilities

### Modified Capabilities

- `roadmap-outcome-monitoring`: Add `devops roadmap step outcome-fit`, the 3-day `evaluate_held_grade` fit gate, and the weekly `outcome-fit` Argo CronWorkflow, WorkflowTemplate, and NetworkPolicy.

## Impact

- Closes #9117.
- Namespace `logging` ingress rule for `outcome-fit` pods is tracked separately in `dan-petty/homelab#1478`.
