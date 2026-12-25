## ADDED Requirements

### Requirement: A child with an interrupt grace gets one interrupt first
`run_subprocess` SHALL accept `interrupt_grace`, a time in seconds. When a Ctrl+C, the timeout, a cancellation probe or `stop_children` stops such a child, the seam SHALL send it one SIGINT and SHALL send no other signal to it or to its descendants until it ends or the time passes. A second Ctrl+C SHALL end that time. Only then does the stop of any other child follow. A captured child with this option SHALL run in a session of its own.

#### Scenario: A Ctrl+C or a timeout
- **WHEN** a child that records its signals and ends 0.5 s after a SIGINT runs with `interrupt_grace=30`, and a Ctrl+C or the timeout stops it
- **THEN** it records one SIGINT and no SIGTERM, its own child still runs when it ends, and the error of the call holds all that it wrote

#### Scenario: A second Ctrl+C
- **WHEN** the child ignores SIGINT and SIGTERM, the grace is 600 s, and a second Ctrl+C comes
- **THEN** the child and its descendants get SIGTERM and then SIGKILL

#### Scenario: A child that does not end
- **WHEN** the child ignores SIGINT and SIGTERM and the grace passes
- **THEN** the child and its descendants get SIGTERM and then SIGKILL

#### Scenario: A SIGTERM to the process
- **WHEN** `stop_children` runs while a child with a grace and a child with none run
- **THEN** the first child gets one SIGINT and ends by itself, and the second one gets SIGTERM

#### Scenario: A SIGTERM in the grace
- **WHEN** `stop_children` runs after a timeout has sent the SIGINT and before the child ends
- **THEN** the child gets no second signal

### Requirement: The output of a child with an interrupt grace needs no reader
A captured child with `interrupt_grace` SHALL write its standard output and its standard error to files with no name, and not to pipes. So a child that nobody reads SHALL go on to the end of its work.

#### Scenario: A SIGTERM while the main thread waits for the child
- **WHEN** the SIGTERM handler runs `stop_children` on the thread that waits for the child, and the child writes 100 000 bytes after its SIGINT
- **THEN** the child ends by itself, and the call returns its exit code and all that it wrote

#### Scenario: The process is gone
- **WHEN** SIGKILL ends the process while the child runs, and the child then writes to its standard output and its standard error
- **THEN** the child goes on to the end of its work
