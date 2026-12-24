# Spec Delta

## Purpose

Recognise the panic headers that current Rust runtimes print, and keep recognising the older quoted header, so a Rust panic in sandbox logs becomes a panic incident.

## ADDED Requirements

### Requirement: Rust panic form since 1.73

The sandbox panic detector SHALL recognise the Rust panic header that Rust 1.73 and later print, `thread '<name>' panicked at <file>:<line>:<column>:`, and SHALL keep recognising the older header with a quoted message, `thread '<name>' panicked at '<message>', <file>:<line>:<column>`.

#### Scenario: New and old panic lines
- **WHEN** the test detects panics in a log with `thread 'main' panicked at src/main.rs:2:5:` and in a log with `thread 'main' panicked at 'assertion failed', src/lib.rs:10:5`
- **THEN** both logs give one `RUST_PANIC` incident, and the new header keeps its file and location in the incident.
