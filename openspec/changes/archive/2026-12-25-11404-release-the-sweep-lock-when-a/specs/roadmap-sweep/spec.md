# Spec Delta

## ADDED Requirements

### Requirement: A SIGTERM while the sweep holds the lock releases the sweep lock
When a sweep holds the Valkey sweep lock of a repository and gets SIGTERM, `devops roadmap sweep`
SHALL release that lock before the process ends, as it does when the locked block ends for another
reason. The lock SHALL be released one time, and the key
`roadmap:v1:lock:sweep:<owner>/<name>` SHALL be gone when the command ends.

#### Scenario: A SIGTERM during a locked row
- **WHEN** a sweep of `example/repository` holds the sweep lock on the in-memory Valkey server, a due row gets SIGTERM in the main thread, and the SIGTERM handler of the sweep is in place
- **THEN** `devops roadmap sweep` releases the lock one time, the server holds no `roadmap:v1:lock:sweep:example/repository` key, and the command ends with status 143

#### Scenario: A SIGTERM while the lock context holds the lock
- **WHEN** `acquire_sweep_lock` yields `True` on a test Valkey client, and SIGTERM arrives in the main thread inside the block
- **THEN** `lock.release` runs one time and `AttemptKilled` leaves the block with the exit status 143

#### Scenario: The locked block ends for another reason
- **WHEN** the block of `acquire_sweep_lock` ends with no error, and when it ends with an error other than `AttemptKilled`
- **THEN** `lock.release` runs one time in each case

### Requirement: A sweep that SIGTERM stops ends with a nonzero status
`devops roadmap sweep` SHALL end with the exit status of `AttemptKilled` when SIGTERM stops it
while it holds the sweep lock, and SHALL NOT name a failed part for that stop.

#### Scenario: A row of a sweep gets SIGTERM
- **WHEN** a due row of a sweep of `example/repository` gets SIGTERM while the sweep holds the lock
- **THEN** the command ends with status 143, and no log line names a failed part of the sweep

### Requirement: The sweep handles SIGTERM through the stage Job helper
`acquire_sweep_lock` SHALL take its SIGTERM handler from `devops_cli.roadmap.attempt_kill.sigterm_raises`.
The sweep path SHALL hold no SIGTERM handler of its own.

#### Scenario: One SIGTERM helper in the sweep path
- **WHEN** a source test reads `src/devops_cli/roadmap/sweep.py` and `src/devops_cli/commands/roadmap_jobs.py`
- **THEN** `sweep.py` imports `sigterm_raises`, and neither file calls `signal.signal`
