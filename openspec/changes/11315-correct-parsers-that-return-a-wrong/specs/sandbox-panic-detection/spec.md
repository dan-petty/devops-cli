# Spec Delta

## Purpose

Recognise the panic headers that current Rust runtimes print, and keep recognising the older quoted header, so a Rust panic in sandbox logs becomes a panic incident.

## ADDED Requirements

### Requirement: Rust panic form since 1.73

The sandbox panic detector SHALL recognise the Rust panic header that Rust 1.73 and later print, `thread '<name>' panicked at <file>:<line>:<column>:`, and SHALL keep recognising the older header with a quoted message, `thread '<name>' panicked at '<message>', <file>:<line>:<column>`. The `<file>` part SHALL accept spaces.

#### Scenario: New and old panic lines
- **WHEN** the test detects panics in logs with `thread 'main' panicked at src/main.rs:2:5:`, with `thread 'main' panicked at src/my file.rs:2:5:` and with `thread 'main' panicked at 'assertion failed', src/lib.rs:10:5`
- **THEN** all logs give one `RUST_PANIC` incident, each new header keeps its file and location, including the path with a space, in the incident, and the old quoted header gives `assertion failed` as its message and keeps `src/lib.rs:10:5` in the incident.
