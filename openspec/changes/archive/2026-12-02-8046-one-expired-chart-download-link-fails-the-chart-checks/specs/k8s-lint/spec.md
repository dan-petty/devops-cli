## ADDED Requirements

### Requirement: Retry the chart render of the lint path
The chart render that the security audit path runs SHALL use the same bounded retry of `helm template`.

#### Scenario: The lint render fails once with 618
- **WHEN** the process fake answers the first `helm template` of a chart source with exit 1 and the error `618 jwt:expired`, and the next with exit 0 and a manifest, and `devops k8s lint` runs
- **THEN** the command exits 0 and the process fake recorded two `helm template` calls for that chart source
