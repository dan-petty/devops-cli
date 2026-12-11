# Design: Hold items on a spent error budget (#7805)

## Architecture

### Shared 28-day budget read
`read_slo_budgets(checkout, repo=..., prometheus_url=..., window=..., now=..., slo_dir=...)` calls `load_slo_specs` once on the Sloth spec folder (`checkout / k8s/devops/monitoring/slos` or `slo_dir`) to map `<service>/<name>` to its checkout-relative spec path, and calls `evaluate_sre` once over a 28-day `ReviewWindow`. It returns a tuple of `SloBudgetState` records containing `slo`, `service`, `budget_left`, `budget_used_percent`, `events`, and `spec_path`. When `prometheus_url` is unset, it returns `()`.

### Catalog resolution without `resolve_environment`
`load_service_catalog` accepts an explicit `catalog_path` or calls `find_environment`. When `find_environment` returns `None` or raises `ConfigurationError`, or when `catalog.toml` is absent or invalid, it returns `()` so repositories without an environment tree never fail.

### Service matching and exemptions
`match_item_service` checks `scope/<service>` labels against catalog service names first, then changed path segments against catalog service names and application names. `evaluate_error_budget_hold` holds an item (`action="hold"`, `reason="budget-spent"`) when any SLO for the matched service has `budget_left <= 0.0`, unless the item carries `priority/p0-critical`, carries `type/security`, or changes the `spec_path` of a spent SLO.

### Incident adapter compatibility with #9192
`JobRow(name="incident")` sets `needs_clone=True`. `_run_incident_adapter` calls `read_slo_budgets` on `clone_path` and passes `slo_budget_states` to `run_incident_job` with `include_global_triggers=False` and `include_slo_triggers=True`. `run_incident_job` defaults `include_slo_triggers` to `include_global_triggers` when omitted, keeping Alertmanager isolated in `incident_cluster` and preserving existing #9192 callers.

### Implement row gating
`RoadmapConfig.error_budget.mode` defaults to `"plan"`. In `_submit_selected_targets`, mode `"off"` skips `read_slo_budgets`; mode `"plan"` logs held decisions and starts the Job; mode `"on"` logs held decisions and skips starting the Job.

## Existing Tool Considered
No open, maintained tool maps a spent SLO error budget to a roadmap item hold with exemptions. Pyrra and Sloth generate Prometheus SLO recording rules and burn-rate alerts, and neither reads roadmap items or applies holds. Cost: ~45k tokens to build, ~5k tokens/month to keep.
