# roadmap-release-check Specification

## Purpose

Each release of devops-cli gets one result after it runs live for 30 minutes: what its logs, metrics, sweeps and alerts say.

## Requirements

### Requirement: A release is due 30 minutes after it goes live
The step `devops roadmap step release-check` SHALL read the GitHub deployments of environment `devops` and the tags of the repository that publishes the images. It SHALL check the release whose first 30 minutes ended last, when they ended in the last 60 minutes. Each query SHALL read the end of those 30 minutes. A release that a newer one replaced within its 30 minutes SHALL get the result `replaced` and no write.

#### Scenario: The release that is due
- **WHEN** `uv run pytest tests/roadmap/test_release_check.py -k "due or replaces or deployment or tag"` gives the step a deployment before, inside and after the due time, and a newer one after 20 minutes
- **THEN** only the release inside the due time is due, and the replaced release reads as replaced

#### Scenario: The time of a query
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_release_check.py -k end_of_the_window` runs the step 80 minutes after the deploy
- **THEN** each query names the time 30 minutes after the deploy

### Requirement: The checks read logs, metrics, sweeps and alerts
The step SHALL check the images, the restarts, the scrape, the metrics of the new version, the sweep of each repository of `service.repos`, the new alerts, the log lines of the Service and the error lines. A release SHALL pass only when each check passes. An absent series SHALL give `no_data` and never a pass.

#### Scenario: Each check at its limit
- **WHEN** `uv run pytest tests/roadmap/test_release_check.py -k "check or series or sweep or alert or passes"` gives each check a value at its limit, past it and no series
- **THEN** the check passes, fails and has no data

### Requirement: Mode on writes one result for each release
In mode `on` with `--confirm`, the step SHALL add one line to the GitHub release of a release that passes, and SHALL open one issue in `roadmap.incident.issue_repo` for a release that fails or has no data. The issue SHALL name the release and the result of each check, and SHALL name no repository. A second run SHALL write nothing. Mode `on` with no `roadmap.release_check.max_error_lines` SHALL stop the step with an error. The step SHALL block, revert and deploy nothing.

#### Scenario: Two runs of one release
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_release_check.py -k "one_line or one_issue or no_data"` runs the step two times for a release that passes, that fails and that sends no metrics
- **THEN** GitHub gets one line for the first release and one issue for each of the others

#### Scenario: Mode on with no limit
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_release_check.py -k missing_setting` runs the step in mode `on` with no limit
- **THEN** the step sends no request and exits 1

### Requirement: Mode plan writes nothing
`roadmap.release_check.mode` SHALL default to `plan`. Mode `plan` SHALL print the result as one JSON line and SHALL send no write, also with `--confirm`. Mode `off` and `--dry-run` SHALL send no request.

#### Scenario: A failed release in mode plan
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_release_check.py -k "mode or dry_run"` runs the step in mode `plan` for a failed release, in mode `off`, and with `--dry-run`
- **THEN** no request writes, and the last two send none

### Requirement: A CronJob runs the check outside the Service
CronJob `roadmap-release-check` SHALL run the step with `--confirm` two times each hour, one pod at a time, with no ServiceAccount token and with egress to Loki on TCP 3100 and Prometheus on TCP 9090 next to the default perimeter. A failed read SHALL exit 1, so the Job ends `Failed`.

#### Scenario: The manifests pass the lint
- **WHEN** an agent runs `uv run devops k8s lint k8s/devops`
- **THEN** it exits 0

#### Scenario: A failed read
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_release_check.py -k failed_read` runs the step while Prometheus refuses the query
- **THEN** the step writes nothing and exits 1

### Requirement: Metrics of the new version reads a Service metric

The check "Metrics of the new version" of `live_checks` SHALL query a metric that the Service sends
on its `/metrics` route, and SHALL take the release from the image of its container: it SHALL join
that metric with `kube_pod_container_info` on `namespace`, `pod` and `container` and match
`image_spec` against the tag of the release. The query SHALL NOT read `target_info` and SHALL NOT
read a label that holds the version, because the metric Resource holds no `service.version`.

#### Scenario: The metric name belongs to the Service registry

- **WHEN** `uv run pytest tests/roadmap/test_release_check.py -k "service_metric"` takes the metric
  name that the check "Metrics of the new version" queries and compares it with
  `sent_series()` of `devops_cli.telemetry.instruments`
- **THEN** the check queries a name that the registry of the Service holds, and the test fails for a
  name that the registry does not hold, such as `target_info`

#### Scenario: The query matches the image of the release

- **WHEN** `uv run pytest tests/roadmap/test_release_check.py -k "image_spec"` builds the query of
  the check for release `v1.2.3`
- **THEN** the query matches `image_spec` against the tag of the release, joins
  `kube_pod_container_info` on `namespace`, `pod` and `container`, and holds no `service_version`

#### Scenario: The release sends no series

- **WHEN** `uv run pytest tests/roadmap/test_release_check.py -k "absent_series"` gives the check no
  series, and `uv run pytest tests/commands/test_roadmap_step_release_check.py -k no_data` makes its
  query return an empty vector
- **THEN** the check gives `no_data` and never a pass
