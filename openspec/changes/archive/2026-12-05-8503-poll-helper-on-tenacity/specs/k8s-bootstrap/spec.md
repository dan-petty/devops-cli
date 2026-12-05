## MODIFIED Requirements

### Requirement: Docker daemon poll uses the clock seam
`_wait_for_docker_daemon` SHALL poll through `poll` of `devops_cli.core.polling` with an interval of 2 seconds, and SHALL keep its default timeout of 45 seconds. It SHALL check the deadline after a ping, so it pings at least once.

#### Scenario: Unreachable Docker engine
- **WHEN** the Docker engine is unreachable and the poll runs with the default timeout under the fake clock
- **THEN** the function returns False, the clock records 23 waits of 2 seconds and the engine is asked 24 times

#### Scenario: A timeout of 0
- **WHEN** the Docker engine is unreachable and the poll runs with a timeout of 0
- **THEN** the function returns False after one ping and records no wait
