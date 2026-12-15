# roadmap-service-loops Specification

## Purpose

The two loops of the roadmap Service on the event loop, the poll loop and the task that holds the rows Lease, and the error path that logs an error of a loop at ERROR with its trace and keeps the loop running.

## Requirements

### Requirement: A poll that raises an error does not end the poll loop

The poll loop SHALL poll once, and then after `service.poll_interval_seconds` until the stop event is set. An `Exception` that the poll raises SHALL NOT end the loop: the Service SHALL log it at ERROR with its trace and its kind, and SHALL run the next poll after the poll interval, as the probe loop of the Job creates does.

#### Scenario: A fake poll raises KeyError once

- **WHEN** a test runs the poll loop with a fake poll that raises `KeyError` on its first call and sets the stop event on its second call
- **THEN** the log of `devops_cli.server.service` holds one ERROR record with `exc_info` set and `KeyError` in its message, the fake poll was called twice, and the loop ended at the stop event

### Requirement: A stop ends the poll loop with no poll and no error record

The poll loop SHALL read the stop event before it polls, so a loop that starts with the stop event set SHALL call no poll and SHALL write no ERROR record.

#### Scenario: The stop event is already set

- **WHEN** a test starts the poll loop with the stop event already set and a fake poll that records its calls
- **THEN** the fake poll is called no time, the loop ends, and the log holds no ERROR record

### Requirement: The read of the rows state retries an unexpected error

An `Exception` that the read of the state raises, other than a `DevOpsCLIError`, SHALL NOT end the Lease task. The Service SHALL log it at ERROR with its trace and its kind, SHALL read the state again after `lease.timing.retry`, and SHALL start no row until a read returns.

#### Scenario: A fake read raises RuntimeError once

- **WHEN** a test runs the Lease task with a fake lease and a fake read of the state that raises `RuntimeError` on its first call, and sets the stop event and returns on its second call
- **THEN** the log of `devops_cli.server.service` holds one ERROR record with `exc_info` set, the fake read was called twice, no row started, and the task ended at the stop event

### Requirement: The Lease is renewed while the read of the rows state runs

The Lease task SHALL renew the Lease from the time that the pod takes it, so the Lease stays renewed while the read of the state runs and while it is tried again.

#### Scenario: The fake read fails and the fake keep runs

- **WHEN** the fake read raises on its first call and the fake `keep` of the lease records that it started
- **THEN** the fake `keep` has started when the second read runs, and it is not done until the task ends

### Requirement: A loss of the Lease during the read starts no row

When the Lease is lost while the read of the state runs or is tried again, the Lease task SHALL start no row, SHALL log the loss of the Lease, and SHALL end, so `/healthz` reports unhealthy until the container starts again.

#### Scenario: The fake keep returns while the read fails

- **WHEN** the fake `keep` returns at once, and the fake read raises on every call
- **THEN** no row started, the log holds the record of the loss of the Lease, the Lease task ended, and `/healthz` reports unhealthy

### Requirement: A DevOpsCLIError of the read is not retried

A `DevOpsCLIError` that the read of the state raises SHALL NOT be retried. The Service SHALL write one ERROR record of `rows_start_failed` with its trace, and SHALL start no row.

#### Scenario: A DevOpsCLIError of the read

- **WHEN** the fake read raises a `DevOpsCLIError`
- **THEN** the log holds one ERROR record of `rows_start_failed` with `exc_info` set, the fake read was called once, and no row started
