# Spec Delta

## MODIFIED Requirements

### Requirement: A write tool takes the schema and the private mark of a record
`brain_add`, `brain_update` and `brain_feedback` SHALL take `schema` and `private_source`. A schema above the highest that the server reads SHALL get `refused:schema` with `max_schema` in the text, because an error of a tool carries no field. With `private_source`, the gate SHALL get the text as one of a private source, and the pending record SHALL hold `gate_private` true.

#### Scenario: Highest schema of the server
- **WHEN** a test runs each write command with the highest schema of the release and with the one above it
- **THEN** the first proposal is written, and the second exits 1 with `refused:schema` and that highest schema as `max_schema`, and writes nothing

#### Scenario: Private source
- **WHEN** a test runs each write command with and without `--private-source`
- **THEN** only the first pending record has `gate_private` true

## ADDED Requirements

### Requirement: The tool brain_add takes the fields of a note
`brain_add` SHALL take `origin_key`, `owner_scope`, `harness`, `adapter`, `valid_from`, `review_by` and `security`. `harness` SHALL be `claude-code` or `kilo`, and `adapter` SHALL be `memory`. A date that is no ISO 8601 value SHALL exit with code 2 before a request. No argument SHALL name a client.

#### Scenario: A text in the place of a date
- **WHEN** a test runs `brain add` with `--valid-from Alpha`
- **THEN** it exits 2, and the endpoint gets no request
