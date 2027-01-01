## ADDED Requirements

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
