# Spec Delta

## MODIFIED Requirements

### Requirement: Immediate stateless router shutdown
`ServiceManager.drain_and_stop` SHALL close the shared request windows and cancel the background tasks, and SHALL wait for no row, because the router runs none. `CONST_SERVICE_STOP_GRACE_SECONDS` SHALL cover the preStop sleep, the exit and `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS`, and `terminationGracePeriodSeconds` of `deployment/roadmap-service` SHALL be the same value. So Kubernetes kills no pod before the last scrape.

#### Scenario: Stop the router
- **WHEN** a test starts a `ServiceManager` with shared request windows and calls `drain_and_stop`
- **THEN** the windows are closed, and a request that would wait for room raises the stop error

#### Scenario: The last scrape of a stopped pod
- **WHEN** a pod of the router stops, sleeps 10 s in its preStop hook, exits in 15 s and waits `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` for the last scrape
- **THEN** the grace `CONST_SERVICE_STOP_GRACE_SECONDS` does not end before that wait

#### Scenario: Two router instances share one Valkey store
- **WHEN** two router instances sharing one Valkey store receive the same signed GitHub webhook delivery
- **THEN** both answer with a 2xx status code and the consumer executes exactly once
