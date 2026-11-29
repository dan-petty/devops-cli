## ADDED Requirements

### Requirement: Zero sample before first increment
A runner Job SHALL emit a zero sample for each known label set before the first increment of that counter.

#### Scenario: Fake exporter sees the zero sample first
- **WHEN** a test starts a runner Job counter with two known label sets and adds the first increment to each
- **THEN** the fake exporter records a zero sample for each label set before its first increment sample

### Requirement: Zero sample carries the first increment attributes
The zero sample MUST carry the same attributes as the first increment of the counter.

#### Scenario: Attributes match between zero and first increment
- **WHEN** a test starts a runner Job counter with a known label set and adds the first increment
- **THEN** the fake exporter records the same attribute set on the zero sample and on the first increment sample

### Requirement: No zero sample for an unused label set
The runner Job MUST NOT emit a zero sample for a label set that it does not use in its run.

#### Scenario: Unused label set stays absent
- **WHEN** a test starts a runner Job with no known label set for a counter
- **THEN** the fake exporter records no zero sample for that counter
