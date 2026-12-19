# Tasks

## 1. Publish the ledger series when the Service loads the ledger

Kind: behavior. Reads: `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/service.py`, `src/devops_cli/telemetry/metrics.py`, `src/devops_cli/valkey/client.py`, `tests/server/test_service_state_unkept.py`, `tests/support/fakes/valkey.py`. Changes: `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/service.py`, `tests/server/test_service_state_unkept.py`.

- [ ] 1.1 Write the failing test first in `tests/server/test_service_state_unkept.py`. Add one test parametrized over a Valkey client and no client: make a `FailureLedger` with no record path, with `client=ValkeyClient(valkey_endpoint("valkey://example.com"))` (`tests/support/fakes/valkey.py`, which opens no connection at construction, `src/devops_cli/valkey/client.py:163-171`) for the Valkey case, call `keep_in` with a record path under `tmp_path` that no write has created, and assert that `_series()` equals `{"ledger": 0.0}`. Read the sample through `GLOBAL_METRICS.registry.get_sample_value`, as `_series()` does (`tests/server/test_service_state_unkept.py:45-51`), and not through `GLOBAL_METRICS.get_gauge_value`, which returns `0.0` when the series does not exist (`src/devops_cli/telemetry/metrics.py:37-39`). On the base the gauge has no series in either case, so the test fails. Keep `test_a_ledger_write_error_sets_the_gauge_for_the_ledger_record` (`tests/server/test_service_state_unkept.py:92-107`) and `test_a_record_that_cannot_be_read_still_raises_and_sets_no_gauge` (`:140-149`) unchanged: they guard the write error and the unreadable record, and they pass before and after this change.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_state_unkept.py` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/server/service.py`, add `state_record_kept(kind: StateRecord) -> None`, which sets `CONST_SERVICE_METRIC_STATE_UNKEPT` to 0 with the label `record` set to `kind`, and call it from the write that works in `keep_state_record` (`service.py:249-250`). In `FailureLedger.keep_in` (`src/devops_cli/roadmap/run.py:1973-1992`), call `state_record_kept(StateRecord.LEDGER)` in the Valkey path before the early return and in the file path after `read_state_record` returns and before the entries load, so a record that cannot be read still raises with no series. Add the import of `state_record_kept` to the `devops_cli.server.service` import block of `src/devops_cli/roadmap/run.py:190-197`. Update the docstrings of `keep_in` and of `keep_state_record` to say that the `ledger` series is at 0 from the load of the ledger. Do not change the alert rule, `.pint.hcl`, the ledger record format or the write path.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_state_unkept.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/run.py src/devops_cli/server/service.py tests/server/test_service_state_unkept.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/run.py src/devops_cli/server/service.py`

## 2. Describe the ledger series in the metric list

Kind: documents. Reads: `docs/CLUSTER.md`. Changes: `docs/CLUSTER.md`.

- [ ] 2.1 In `docs/CLUSTER.md:55`, add to the entry of `devops_cli_service_state_unkept` that the Service sets the `ledger` series to 0 when it loads the failure ledger, before the first write, so the series exists before a write fails. Write the prose in ASD-STE100. Do not change the alert table at `docs/CLUSTER.md:167` or `k8s/devops/monitoring/prometheus-rules-values.yaml`.
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10668-warning-alert-pintruleproblem/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run the targeted tests, the repository lint target, and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_state_unkept.py tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10668-warning-alert-pintruleproblem --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10668-warning-alert-pintruleproblem` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, at the earliest 1 hour after the new Service pod runs and at the latest 7 days after the release, run `uv run devops prometheus query 'pint_problem{name="RoadmapServiceStateUnkept"}'` and `uv run devops prometheus query 'ALERTS{alertname="PintRuleProblem",alertstate="firing"}'` and post in one comment on #10668 that the first command returned no problem of severity `bug` or `fatal` for the rule and that the second returned no series for the rule.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
