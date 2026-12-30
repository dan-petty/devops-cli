# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Declared instruments`
- TO: `### Requirement: The freshness gauges go through emit`

## MODIFIED Requirements

### Requirement: The freshness gauges go through emit
The four new gauges MUST be sent through the shared `emit` helper.

#### Scenario: Gauges go through emit
- **WHEN** A test runs `devops telemetry freshness` with a recorded report.
- **THEN** The test OTLP sink receives each of the four gauges with its labels and value.
