# Spec Delta

## ADDED Requirements

### Requirement: One lookup for each job record key
A read of a job record, from the snapshot or from an issue body, SHALL find the enum of each key with one lookup, whatever the number of enums is. It SHALL NOT call an enum that does not hold the key. No two enums SHALL hold the same key text. The JSON of a record SHALL give the same record when it is read again.

#### Scenario: A full record is read
- **WHEN** a record that holds each known key is read from JSON and made into an item
- **THEN** no enum gets a key that it does not hold, and each key is the member of its own enum

#### Scenario: Two enums hold the same key text
- **WHEN** a second enum gets a key text that another enum holds
- **THEN** the unit test of the record keys fails and names the key
