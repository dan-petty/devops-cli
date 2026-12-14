# Spec Delta

## ADDED Requirements

### Requirement: A test that records a JUnit property passes in the replay

The replay SHALL write its JUnit report in a family that holds the property of a test, so a test
that calls `record_property` passes in the replay when it passes in a normal run. The suite turns
every warning into an error, and pytest warns that `record_property` records into no `xunit2`
report, which the default family writes.

#### Scenario: A test records a property

- **WHEN** the replay runs a test that calls `record_property` in a project whose `filterwarnings`
  turns a warning into an error
- **THEN** the JUnit report of the replay gives the test as passed and holds its property
