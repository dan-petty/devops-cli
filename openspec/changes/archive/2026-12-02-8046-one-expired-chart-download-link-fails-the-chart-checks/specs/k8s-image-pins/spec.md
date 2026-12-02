## ADDED Requirements

### Requirement: Retry a chart render after a temporary download failure
The chart render SHALL run its `helm template` command again when the process exits non-zero and its error names a temporary download failure.

#### Scenario: The first render fails with 618 and the next render succeeds
- **WHEN** the process fake answers the first `helm template` of a chart source with exit 1 and the error `618 jwt:expired`, and the next with exit 0 and a manifest, and `devops k8s image-pins` runs
- **THEN** the command exits 0 and the process fake recorded two `helm template` calls for that chart source

### Requirement: Bound the number of attempts
The chart render MUST make no more than 3 `helm template` attempts for one chart source.

#### Scenario: Each render fails with 618
- **WHEN** the process fake answers each `helm template` of a chart source with exit 1 and the error `618 jwt:expired`, and `devops k8s image-pins` runs
- **THEN** the process fake recorded exactly 3 `helm template` calls for that chart source and the command exits non-zero

### Requirement: Report the chart and the status when every attempt fails
The command MUST stop with an error that names the chart and the HTTP status when each attempt of the render fails.

#### Scenario: The chart fails each time
- **WHEN** the process fake answers each `helm template` of the chart source `example` with exit 1 and the error `618 jwt:expired`, and `devops k8s image-pins` runs
- **THEN** the command exits non-zero and its error text holds `example` and `618`

### Requirement: Do not retry a permanent failure
The chart render MUST make one attempt when the error of `helm template` does not name a temporary download failure.

#### Scenario: helm reports a chart that is not found
- **WHEN** the process fake answers `helm template` with exit 1 and the error `chart example 1.2.3 not found`, and `devops k8s image-pins` runs
- **THEN** the process fake recorded one `helm template` call for that chart source and the command exits non-zero
