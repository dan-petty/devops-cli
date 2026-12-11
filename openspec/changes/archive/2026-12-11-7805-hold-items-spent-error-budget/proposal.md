# Proposal: Hold items on a spent error budget (#7805)

## Why

Rule SRE8 holds work for a service when an SLO of that service spends its 28-day error budget, letting only a fix of that SLO, a P0 item, or a security fix through. The incident job already implements the 50% budget trigger (`evaluate_slo_budget_triggers`), but `_run_incident_adapter` passes no budget states, so the trigger never fires. The implement row does not ask an error-budget hold before starting a Job.

## What Changes

- Add `src/devops_cli/roadmap/error_budget.py` with one shared 28-day budget read (`read_slo_budgets`) over `evaluate_sre` and `load_slo_specs`, safe catalog loading (`load_service_catalog`) via `find_environment` with an empty-catalog fallback, service matching by `scope/<service>` label or changed path segments, and pure hold evaluation (`evaluate_error_budget_hold`) with exemptions for SLO fixes, `priority/p0-critical`, and `type/security`.
- Make the `incident` row a clone row (`needs_clone=True`) and pass the repository's 28-day `slo_budget_states` from `_run_incident_adapter` into `run_incident_job`, evaluating SLO budget triggers without sending Alertmanager requests.
- Add setting `roadmap.error_budget.mode` (`RowMode`, default `plan`) and check the hold in `_submit_selected_targets` before starting a Job: `off` reads no budget, `plan` logs and starts, and `on` logs and holds.
- Regenerate `docs/ENV_VARS.md` for `DEVOPS_CLI_ROADMAP_ERROR_BUDGET_MODE`.

## Impact

- New module: `src/devops_cli/roadmap/error_budget.py`.
- Updated modules: `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `docs/ENV_VARS.md`.
- Tests: `tests/roadmap/test_roadmap_error_budget.py`.
- Mode stays `plan` after merge until a person confirms the policy and a later PR sets `roadmap.error_budget.mode` to `on` in `k8s/devops/configmap.yaml`.
