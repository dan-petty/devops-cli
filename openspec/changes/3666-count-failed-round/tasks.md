# Tasks

## 1. The round failure counter and its zero series

Kind: behavior. Reads: `src/devops_cli/server/counter_series.py`, `src/devops_cli/telemetry/instruments.py`, `tests/telemetry/test_service_counter_series.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/server/counter_series.py`, `src/devops_cli/telemetry/instruments.py`, `tests/telemetry/test_service_counter_series.py`.

- [x] 1.1 Add a test to `tests/telemetry/test_service_counter_series.py` that primes the Service counters for two repositories and asserts that the round failure counter exists at 0 for each repository and each lane of `service.lanes`
  - Verification: `$ uv run devops ci test tests/telemetry/test_service_counter_series.py` fails on the base
- [x] 1.2 Add `CONST_SERVICE_METRIC_ROUND_FAILURES` to `src/devops_cli/config/constants.py`, prime it in `prime_service_counters` in `src/devops_cli/server/counter_series.py`, and add it to `SERVICE_SERIES_NAMES` in `src/devops_cli/telemetry/instruments.py`
  - Verification: `$ uv run devops ci test tests/telemetry/test_service_counter_series.py tests/telemetry/test_telemetry_instruments.py` passes

## 2. The worker counts a failed round

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `tests/server/test_server_service.py`. Changes: `tests/server/test_server_service.py`, `src/devops_cli/server/service.py`.

- [x] 2.1 Add tests to `tests/server/test_server_service.py`: a batch round whose job function raises an error adds 1 to the round failure counter with `repo` and `lane`; a round whose job function raises the stop of the Service adds nothing; a scoped round that raises adds 1
  - Verification: `$ uv run devops ci test tests/server/test_server_service.py` fails on the base
- [x] 2.2 Increment the counter with `self._labels` in the error branch of `_execute_batch_round` and `_execute_scoped_round` in `src/devops_cli/server/service.py`, and only when the error is not the stop
  - Verification: `$ uv run devops ci test tests/server/test_server_service.py tests/telemetry/test_service_counter_series.py` passes

## 3. The rounds failing alert

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`. Changes: `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [x] 3.1 Add the promtool cases to `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`: one fires `RoadmapServiceRoundsFailing` with rounds failing and no job, and one stays quiet when a row of the lane succeeds
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_runs_each_roadmap` fails on the base
- [x] 3.2 Add the alert `RoadmapServiceRoundsFailing` to the group `roadmap-service` of `k8s/devops/monitoring/prometheus-rules-values.yaml`, as design.md gives it
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_runs_each_roadmap` passes
- [x] 3.3 Add the live test `test_promtool_runs_each_roadmap_service_case_file` to `tests/prometheus/test_k8s_monitoring_alerting.py`, which runs `promtool test rules` on each case file of the roadmap Service groups, so no gate ran those files before (#3666)
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_runs_each_roadmap` passes

## 4. Documents

Kind: documents. Changes: `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `src/devops_cli/docs/generator.py`.

- [x] 4.1 State the counter, its labels and the alert in `docs/TELEMETRY.md` and in the alert table of `docs/CLUSTER.md`, and name the counter in the text of `src/devops_cli/docs/generator.py` that lists the labels of the job counter
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- None.
