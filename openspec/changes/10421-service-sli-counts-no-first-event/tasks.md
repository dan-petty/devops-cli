# Tasks

## 1. Count the first event in the template counter queries

Kind: behavior. Reads: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`, `tests/fixtures/dashboard_queries/service-template.yaml`, `tests/fixtures/dashboard_queries/service-template-variables.yaml`. Changes: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`, `tests/fixtures/dashboard_queries/service-template.yaml`, `tests/fixtures/dashboard_queries/service-template-variables.yaml`.

- [ ] 1.1 Write the failing tests in `tests/grafana/test_service_dashboard.py`. Add tests that the SLI, budget, burn-rate and fixed recording-rule queries of a spec with `requests` and `errors` hold `first_over_time` and `last_over_time` with `offset 28d`, that `total_events` holds the first-event total with `offset 6h`, that the variable rules hold the first-event total with the page and SLO windows, and that the error-ratio query of a spec with `good_events` and `valid_events` substitutes the window and holds no `first_over_time` or `offset`. Change the expected expression of `test_the_rules_of_a_spec_with_variables_sum_the_requests_by_the_selected_labels` (line 710-729) to the expression of decision 1 of `design.md`. On the base, the tests fail because the template sends plain `increase()`.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py` (fails before 1.2, passes after)
- [ ] 1.2 Add `_counter_increase(selector, window)` to `src/devops_cli/grafana/service_dashboard.py` with the expression of decision 1 of `design.md`. Use it in `_Queries._sum` when `function == "increase"`, keep the plain `sum(<function>(<selector>[<window>]))` for `rate`, and use it in `_variable_rules` in place of `increase(...)`. Leave the annotation query at line 219 and the custom `good_events` and `valid_events` path unchanged.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run ruff check src/devops_cli/grafana/service_dashboard.py tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run mypy src/devops_cli/grafana/service_dashboard.py`
- [ ] 1.3 Update `tests/fixtures/dashboard_queries/service-template.yaml` so each SLI, budget and burn-rate tile case has the new query text. Add a `sparse_counter` case with a request series `code="200"` of `_ 999` and a failed series `code="500"` of `_ 1` at the 1 m interval, with cases for the SLI, budget left and 1 h burn rate that expect `0.999`, `0.9` and `0.1`. Update `tests/fixtures/dashboard_queries/service-template-variables.yaml` with a `sparse_counter` case on a new series that starts at its first sample, with cases for the 1 h burn rate and the 28d budget left that expect `0.1` and `0.9`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py`
- [ ] 1.4 Check that the corrected query of each rule and alert parses with `promtool` in the version of the cluster.
  - Verification: `$ uv run python -c "import yaml; from devops_cli.grafana.service_dashboard import ServiceSpec, burn_rate_rules; spec = ServiceSpec.model_validate({'uid': 'probe', 'title': 'Probe', 'description': 'Probe.', 'namespace': 'shop', 'workload': 'cart', 'burn_rate_alerts': True}); open('/tmp/probe-10421.yaml', 'w').write(yaml.safe_dump(burn_rate_rules(spec)))" && promtool check rules /tmp/probe-10421.yaml`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/10421-service-sli-counts-no-first-event/tasks.md`. Changes: none.

- [ ] 2.1 Run the targeted tests and the lint target of the repository.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/prometheus/test_dashboard_queries.py`
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10421-service-sli-counts-no-first-event` after every task is ticked and the checks pass.
- Pending an agent: run `uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/prometheus/test_dashboard_queries.py` and post the passing result in one comment on #10421.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
