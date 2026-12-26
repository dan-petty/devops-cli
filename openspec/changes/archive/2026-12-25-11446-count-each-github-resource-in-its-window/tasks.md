# Tasks

## 1. Each resource has its own window

Kind: behavior. Changes: `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/test_shared_state.py`, `tests/github/test_service_limits.py` and the spies of the gate in the other tests.

- [x] 1.1 Write `test_a_full_window_of_one_resource_holds_no_request_of_another`, `test_a_graphql_write_counts_in_the_windows_of_the_requests_that_make_content`, `test_the_budget_reads_only_the_requests_of_core` and `test_clear_deletes_each_window_of_the_installation_and_no_other` for the windows, and `test_the_gate_counts_a_request_in_the_window_of_its_resource` and `test_a_graphql_request_takes_no_place_that_was_kept_for_a_rest_request` for the gate.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_shared_state.py tests/github/test_service_limits.py` (each new test fails on the base; the gate test ends there with `ServiceStoppingError`, because the REST request waits for the GraphQL request)
- [x] 1.2 Give `RequestGate` and `RequestWindows.admit` the argument `resource`, and make the resource the scope of the hourly window.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_shared_state.py tests/github tests/roadmap/test_roadmap_alternatives_pod.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap src/devops_cli/github src/devops_cli/server`

## 2. The readers of the windows

Kind: behavior. Changes: `src/devops_cli/server/roadmap_reader.py`, `tests/server/test_roadmap_api.py`, `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`.

- [x] 2.1 Give one budget row for each resource in the read API.
  - Verification: `$ uv run pytest -n 4 tests/server/test_roadmap_api.py`
- [x] 2.2 Run the ACL scenario of the window commands with the keys of `core` and `graphql`, and record it again with Valkey 9.2.2.
  - Verification: `$ uv run pytest -n 4 tests/valkey tests/commands/k8s/test_valkey_roadmap_check.py`

## 3. The metrics and the alert

Kind: behavior. Changes: `src/devops_cli/roadmap/shared_state.py`, `tests/roadmap/test_shared_state.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, `k8s/README.md`, `k8s/devops/dashboards/devops-cli.json`, `src/devops_cli/lang/en/messages.py`.

- [x] 3.1 Write `test_a_hold_counts_one_time_when_another_resource_passes`, and keep the names of the held windows in place of one flag.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_shared_state.py`
- [x] 3.2 Add 240 GraphQL requests to the first stage case of the rule tests, and select `resource="core"` in `RoadmapStageGitHubRequestsHigh`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (the case fires before the change)

## 4. The documents

Kind: docs. Changes: `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, `src/devops_cli/config/settings.py`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, ADR 0021 and ADR 0047.

- [x] 4.1 Name one window for each resource in each text, and generate the documents of the setting.
  - Verification: `$ uv run devops docs check && uv run pytest -n 4 tests/invariants/test_adr_records.py`

## Workflow follow-up

- Pending an agent: 24 hours after the release, compare `histogram_sum(sum by (row) (increase(devops_cli_service_budget_wait_seconds[24h])))` with the 24 hours before, and post the result on #11446.
