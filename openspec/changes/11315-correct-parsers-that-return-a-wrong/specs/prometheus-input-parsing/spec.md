# Spec Delta

## Purpose

Keep the checks before a Prometheus request and the CLI time options honest: parse the Prometheus duration grammar, name invalid duration text, and ignore PromQL comments.

## ADDED Requirements

### Requirement: Prometheus duration components and units

`parse_duration` SHALL accept the Prometheus duration grammar: one or more `<number><unit>` components with the units `ms`, `s`, `m`, `h`, `d`, `w` and `y`, and a plain number of seconds. It SHALL return the total in seconds as a float.

#### Scenario: Compound and short-unit durations
- **WHEN** the test calls `parse_duration` with `1h30m`, `500ms` and `1w`
- **THEN** the calls return 5400.0, 0.5 and 604800.0 seconds.

#### Scenario: A plain number of seconds
- **WHEN** the test calls `parse_duration` with `90`
- **THEN** the call returns 90.0 seconds.

### Requirement: Invalid duration text is an error

`parse_duration` SHALL raise a `ValueError` that names the input for a text that the Prometheus duration grammar does not accept, including an empty text and an uppercase unit such as `M`. It SHALL NOT return 0.0 for such a text. A readable duration over 365 days SHALL keep raising `DurationTooLongError`.

#### Scenario: Uppercase M unit
- **WHEN** the test calls `parse_duration` with `1M`
- **THEN** the call raises a `ValueError` that names `1M`, and it does not return 60.0.

#### Scenario: Empty and unreadable text
- **WHEN** the test calls `parse_duration` with an empty text and with `soon`
- **THEN** each call raises a `ValueError` that names its input, and neither returns 0.0.

### Requirement: PromQL comments start with hash

`validate_promql` SHALL ignore a `#` comment to the end of its line when it checks string literals, bracket balance and duration literals. A `#` inside a string literal SHALL stay part of the string.

#### Scenario: Comment with an apostrophe and an open bracket
- **WHEN** the test calls `validate_promql` with `up # it's fine` and `up # (todo`
- **THEN** both calls return a valid result.
