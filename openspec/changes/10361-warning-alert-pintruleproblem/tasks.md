# Tasks

## 1. Manifests: the 3 remaining SLO SLIs record a zero ratio with no event in the window

- [ ] 1.1 Add a case with no input series to each of `tests/fixtures/prometheus_rules/slo_roadmap_service_rounds_tests.yaml`, `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml` and `tests/fixtures/prometheus_rules/slo_llm_gateway_latency_tests.yaml`, in the shape of the case "no runner Job completed in the window" of `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`: `input_series: []`, one `promql_expr_test` entry for `slo:sli_error:ratio_rate5m{sloth_service="<service>", sloth_slo="<slo>"}` and one for `slo:sli_error:ratio_rate4w{sloth_service="<service>", sloth_slo="<slo>"}`, each at `eval_time: 10m` with one `exp_samples` entry of the value 0 whose labels carry the `sloth_id`, `sloth_service`, `sloth_slo` and `sloth_window` (`5m` and `4w`) of the SLO, and one `alert_rule_test` entry at `10m` for `RoadmapServiceRounds`, `LlmGatewayRequests` and `LlmGatewayLatency` with `exp_alerts: []`. Add above each case the comment that names #10361 and why the recording holds a sample of 0. Keep each case within the rounds bound of the monitoring tests.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 1.2 Append `or vector(0)` to the error query and `or vector(1)` to the total query of the SLI of `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml`, `k8s/devops/monitoring/slos/llm-gateway-requests.yaml` and `k8s/devops/monitoring/slos/llm-gateway-latency.yaml`, keeping the `by (repo, row)` clause of `roadmap-service-rounds` and the `or vector(0)` that the error query of `llm-gateway-requests` already holds. Add to the comment and to the `description` of each of the 3 specs that a window with no request of the gateway, or with no row run, counts one valid event with no error event, so the error ratio reads 0, as `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:33-35` holds since #10049.
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files`
- [ ] 1.3 Check the regenerated groups of `k8s/devops/monitoring/prometheus-rules-values.yaml`: the `slo:sli_error:ratio_rate5m` recording of the 3 SLOs holds the branches, the 3 new promtool cases pass, the cases of the 3 SLOs of today still pass, the dashboard query tests pass, and the rendered product base stays valid. The render gains 21 lines with `or vector(1)` and 14 with `or vector(0)`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
  - Verification: `$ uv run devops kustomize build k8s/devops`
- [ ] 1.4 Run the manual pint hook over the product rule file, which must report the 63 warnings and 38 information findings of today and no new finding.
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --files k8s/devops/monitoring/prometheus-rules-values.yaml`

## 2. Documents: the SLO 1, SLO 3 and SLO 4 text states the zero ratio

- [ ] 2.1 Add to the SLO 1, SLO 3 and SLO 4 rows of the Service levels table of `k8s/README.md` (lines 293, 295 and 296) what the denominator reads when the window holds no event: one valid event for the 3 SLOs, so the error ratio reads 0. Add to the sentence under that table (`k8s/README.md:299`) that a window with no request of the gateway reads an error ratio of 0 for SLO 3 and SLO 4, and a window with no row run reads 0 for SLO 1. Keep each row free of an objective and of a window.
  - Verification: `$ uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md`
- [ ] 2.2 Run the lint target of the repository over the whole tree.
  - Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: after the merge and the sync of the `prometheus` Application, at the earliest one hour and at the latest seven days after that sync, run `uv run devops prometheus query 'pint_problem{severity=~"bug|fatal", name="slo:sli_error:ratio_rate5m"}' --format json` and post in one comment on #10361 the result, which must hold no series.
- Pending an agent: in the same comment, run `kubectl -n monitoring get configmap prometheus-server -o jsonpath='{.data.devops_cli_alerting_rules\.yml}' | grep -c 'or vector(1)'` and post the count, which must be 28.
