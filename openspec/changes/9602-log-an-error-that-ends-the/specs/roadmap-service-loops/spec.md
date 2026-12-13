# Spec Delta

## Purpose

The two loops of the roadmap Service on the event loop, the poll loop and the task that holds the rows Lease, and the error path that logs an error of a loop at ERROR with its trace and keeps the loop running.

## ADDED Requirements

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

An `Exception` that the read of the state raises, other than a `DevOpsCLIError`, SHALL NOT end the Lease task at once. The Service SHALL log it at ERROR with its trace and its kind, SHALL read the state again after `lease.timing.retry`, and SHALL start no row until a read returns.

#### Scenario: A fake read raises RuntimeError once

- **WHEN** a test runs the Lease task with a fake lease and a fake read of the state that raises `RuntimeError` on its first call, and sets the stop event and returns on its second call
- **THEN** the log of `devops_cli.server.service` holds one ERROR record with `exc_info` set, the fake read was called twice, no row started, and the task ended at the stop event

### Requirement: The read of the rows state ends the rows when its window passes

A read that still fails when `lease.timing.renew_deadline` has passed since the first read started SHALL start no row, SHALL end the Lease task, and SHALL leave `/healthz` unhealthy until the container starts again. The last record of that read SHALL name that outcome.

#### Scenario: The read keeps failing

- **WHEN** the fake read raises on every call, the fake clock moves by the seconds of each wait, and the `LeaseTiming` of the fake lease has a `renew_deadline` that the second wait reaches
- **THEN** each failed read writes one ERROR record with `exc_info` set, the last record names that the rows do not start, the fake read was called twice, the Lease task ended, and `/healthz` reports unhealthy

### Requirement: A DevOpsCLIError of the read is not retried

A `DevOpsCLIError` that the read of the state raises SHALL NOT be retried. The Service SHALL write one ERROR record of `rows_start_failed` with its trace, and SHALL start no row.

#### Scenario: A DevOpsCLIError of the read

- **WHEN** the fake read raises a `DevOpsCLIError`
- **THEN** the log holds one ERROR record of `rows_start_failed` with `exc_info` set, the fake read was called once, and no row started
