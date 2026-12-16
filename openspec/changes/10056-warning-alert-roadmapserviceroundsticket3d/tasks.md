# Tasks

## 1. Alert labels and summaries of the SLO specs (manifests)

- [ ] 1.1 In `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml`, `runner-jobs-duration.yaml`, `llm-gateway-requests.yaml` and `llm-gateway-latency.yaml`, give each `alerting` block a `page_alert` with `labels: {severity: critical}` and a `ticket_alert` with `labels: {severity: warning}`. In `roadmap-service-rounds.yaml` only, give both alerts a `summary` annotation that names `{{$labels.repo}}` and `{{$labels.row}}`, such as `'{{$labels.sloth_service}} {{$labels.sloth_slo}} SLO burn rate is over the limit for row {{$labels.row}} of {{$labels.repo}}.'`, and keep the Sloth `title` annotation. Then run the hook `sloth-render`, which writes the 12 groups of `k8s/devops/monitoring/prometheus-rules-values.yaml` between the `# BEGIN slo-rules` and `# END slo-rules` markers; the second run of the hook passes with no change.
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 1.2 In `tests/fixtures/prometheus_rules/slo_roadmap_service_rounds_tests.yaml`, `slo_runner_jobs_duration_tests.yaml`, `slo_llm_gateway_requests_tests.yaml` and `slo_llm_gateway_latency_tests.yaml`, add `severity: critical` to the `exp_labels` of each page alert and `severity: warning` to the `exp_labels` of each ticket alert, and in the rounds file set the `exp_annotations.summary` of each alert to the new summary.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k "promtool or slo"`
  - Verification: `$ make lint`

## 2. Alert labels in the ticket body (behavior)

- [ ] 2.1 In `tests/roadmap/test_roadmap_incident.py`, add `test_rounds_slo_warning_ticket_names_repository_and_row`: `run_incident_job` in mode `on` with one unsilenced alert built by `_alert` of `alertname` `RoadmapServiceRounds`, `severity: warning`, `minutes_ago=249`, `extra_labels` `sloth_id: roadmap-service-rounds`, `sloth_service: roadmap-service`, `sloth_slo: rounds`, `sloth_severity: ticket`, `repo: dan-petty/devops-cli` and `row: refine`, and the alert `annotations` `summary` set to `roadmap-service rounds SLO burn rate is over the limit for row refine of dan-petty/devops-cli.`, files one issue with the labels `type/bug`, `scope/monitoring`, `status/new` and `priority/p2-medium`; the issue body holds that summary and holds `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity` in its Labels line. Watch the test fail before the change of 2.2.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k rounds_slo_warning_ticket`
- [ ] 2.2 In `src/devops_cli/roadmap/incident.py`, add `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity` to `ALLOWED_ALERT_LABELS`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k "rounds_slo or allowlisted or masking"`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`

## 3. Documents (documents)

- [ ] 3.1 In `docs/guidelines/sre.md`, state under "Burn-rate alerts" that each Sloth SLO alert carries `severity` beside `sloth_severity` (`critical` on the page alert and `warning` on the ticket alert), and that the summary of the rounds SLO alert names the repository and the row.
  - Verification: `$ uv run devops docs check`
- [ ] 3.2 In the Alerting table of `k8s/README.md`, give the Severity cell of each of the 8 Sloth SLO alert rows `critical` for the page alert and `warning` for the ticket alert, and state in the `RoadmapServiceRounds` ticket row that its summary names the repository and the row.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k alerting_table`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10056-warning-alert-roadmapserviceroundsticket3d`.
- A follow-up issue is needed for the low-sample guard of the Sloth SLO alerts, which #10066 removed: a row that runs rarely fires a page alert on one failed run (see `design.md`, Open Questions). File it with `devops roadmap intake` and name it on the issue.
- Pending an agent: after the release that carries this change is deployed, run `uv run devops prometheus alerts list --state all` and `uv run devops prometheus query 'max by (repo, row) (slo:sli_error:ratio_rate6h{sloth_service="roadmap-service", sloth_slo="rounds"})' --format json`, and post in one comment on #10056 the repository and the row with the largest 6-hour error ratio and whether `RoadmapServiceRounds` is active.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
