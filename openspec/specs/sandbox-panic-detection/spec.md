# sandbox-panic-detection Specification

## Purpose

Recognise the panic headers that the current and the older Rust runtimes print, so that a Rust panic in the sandbox logs becomes a panic incident.

## Requirements

### Requirement: Rust panic form since 1.73

The sandbox panic detector SHALL recognise the header `thread '<name>' panicked at <file>:<line>:<column>:` of Rust 1.73 and later, with or without a thread id `(<id>)` after the name, and with a space in `<file>`. It SHALL also recognise the older headers `panicked at '<message>', <location>` and `panicked at <message>, <location>`, and give their message.

#### Scenario: New and old panic lines
- **WHEN** the test detects panics in one log for each of the headers `thread 'main' panicked at src/main.rs:2:5:`, `thread 'main' (12345) panicked at src/main.rs:2:5:`, `thread 'main' panicked at src/my file.rs:2:5:`, `thread 'main' panicked at 'assertion failed', src/lib.rs:10:5` and `thread 'main' panicked at explicit panic, src/main.rs:2:5`
- **THEN** each log gives one `RUST_PANIC` incident that holds its header line, the first three have the header as their message, and the last two have the messages `assertion failed` and `explicit panic`.

#### Scenario: Old header whose message looks like a location
- **WHEN** the test detects panics in a log with the header `thread 'main' panicked at invalid time 12:34:56: bad, src/main.rs:2:5`
- **THEN** the incident has the message `invalid time 12:34:56: bad`.
