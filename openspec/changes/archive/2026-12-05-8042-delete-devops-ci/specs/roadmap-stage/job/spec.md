## MODIFIED Requirements

### Requirement: Each stage Job carries a distinct plain instance id
`stage_job_env` SHALL set `OTEL_RESOURCE_ATTRIBUTES` to `service.instance.id=<name>` as a plain value without `valueFrom`, so two stage Jobs receive distinct instance ids and pass `roadmap-service-jobs`.

#### Scenario: Two stage Jobs receive distinct plain instance ids
- **WHEN** `build_job` renders two stage Jobs with different names through `stage_job_env`
- **THEN** their `OTEL_RESOURCE_ATTRIBUTES` entries carry different `service.instance.id` values with plain `value` fields and no `valueFrom`

#### Scenario: Admission policy admits plain instance ids and rejects fieldRef
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the stage Job policy
- **THEN** built stage Jobs pass and an env entry using `valueFrom.fieldRef` is refused

### Requirement: Stage dashboards and alerts aggregate concurrent stage pods
Stage queries in `k8s/devops/dashboards/devops-cli.json` SHALL aggregate away `instance` so concurrent stage pods combine into one `roadmap-stage` series, and `RoadmapStageGitHubRequestsHigh` SHALL sum by `instance`.

#### Scenario: Concurrent stage pods show one line in dashboards and alerts evaluate cleanly
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` and `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py tests/prometheus/test_k8s_monitoring_alerting.py` run on the dashboard and alert fixtures
- **THEN** concurrent `roadmap-stage` instances sum into one `job="roadmap-stage"` dashboard series and promtool passes
