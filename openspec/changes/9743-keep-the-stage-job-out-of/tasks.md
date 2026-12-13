# Tasks

## 1. The stage Job leaves the ratio (behavior)

- [ ] 1.1 In `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml` add one case after the case "A roadmap-refine row pod feeds repo_lane_row:devops_cli_service_jobs_total:increase1h": name it "A stage Job budget does not change the Service budget ratio", give it `interval: 1m`, the input series `devops_cli_service_budget_spent_requests{job="roadmap-service"}` at `250x61`, `devops_cli_service_budget_limit_requests{job="roadmap-service"}` at `500x61`, `devops_cli_service_budget_spent_requests{job="roadmap-stage"}` at `100x61` and `devops_cli_service_budget_limit_requests{job="roadmap-stage"}` at `100x61`, and one `promql_expr_test` of `service:devops_cli_service_budget_requests_per_limit:ratio` at `eval_time: 60m` with the expected sample `value: 0.5`. Change the comment at lines 5-6 so it says that the budget used ratio also matches `job!="roadmap-stage"`. Run the test before the rule changes: the new case fails with `got: {__name__="service:devops_cli_service_budget_requests_per_limit:ratio"} 5.833333333333334E-01`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 1.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml` add `, job!="roadmap-stage"` to the two selectors of the rule `service:devops_cli_service_budget_requests_per_limit:ratio`, the `sum(devops_cli_service_budget_spent_requests{job=~"roadmap-service|roadmap-.+"})` of line 47 and the `sum(devops_cli_service_budget_limit_requests{job=~"roadmap-service|roadmap-.+"})` of line 49, and to no other selector of the file. Add one line to the group comment at lines 23-24: `The budget used ratio leaves out the budget of the stage Job (job roadmap-stage, #4559).`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. The documents that state the selector (documents)

- [ ] 2.1 In the Alerts section of `docs/CLUSTER.md` (line 144), after the sentence that names `job=~"roadmap-service|roadmap-.+"` as the matcher of each rule of the group, add one sentence: `The budget used ratio also matches job!="roadmap-stage", so the ratio holds the budget of the Service and of its row pods and not the budget of the stage Job.` Leave the row of `RoadmapServiceGitHubRequestsHigh` (line 161) as it is: it states no selector, and the sentence that the requests of the stage Jobs do not count becomes true with task 1.2.
  - Verification: `$ uv run devops docs check`
- [ ] 2.2 In the Alerting section of `k8s/README.md` (line 235), after the sentence that names `job=~"roadmap-service|roadmap-.+"` as the matcher of each rule of the group, add one sentence: `The budget used ratio rule also matches job!="roadmap-stage", because the stage Job keeps a budget of its own that RoadmapStageGitHubRequestsHigh watches.`
  - Verification: `$ uv run devops docs check`
- [ ] 2.3 Validate the change and every specification, and confirm that the three MODIFIED requirements of the deltas hold the new text, because the archive writes them to `openspec/specs/` as the last commit of the pull request.
  - Verification: `$ uv run devops openspec validate --all --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 9743-keep-the-stage-job-out-of`.
- Pending an agent: after the merge, run `git grep -n -F 'job!="roadmap-stage"' -- k8s/devops/monitoring/prometheus-rules-values.yaml openspec/specs docs/CLUSTER.md k8s/README.md` on `origin/main` and post the output in one comment; it must print 7 lines in 6 files, the 2 selectors of the rule, the requirement of `openspec/specs/product-monitoring-content/spec.md`, the scenario of `openspec/specs/roadmap-service-alerts/spec.md`, the requirement of `openspec/specs/roadmap-service-telemetry-dashboard/spec.md`, the line of `docs/CLUSTER.md` and the line of `k8s/README.md`, and each line must also hold `job=~"roadmap-service|roadmap-.+"`.
- Pending an agent: after the merge, at the earliest on the day after it and at the latest 7 days after the merge, run `uv run devops k8s deploy-stack --stack devops` and then `kubectl get configmaps -A --field-selector metadata.name=prometheus-server -o yaml | grep -c 'job!="roadmap-stage"'` and post the count in one comment; it must print 2, one for each selector of the ratio rule.
