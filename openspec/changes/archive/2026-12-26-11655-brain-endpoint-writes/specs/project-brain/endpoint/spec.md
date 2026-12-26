## ADDED Requirements

### Requirement: A write tool takes the schema and the private mark of a record
`brain_add`, `brain_update` and `brain_feedback` SHALL take `schema` and `private_source`. A schema above the highest that the server reads SHALL get `refused:schema` with `max_schema` in the text, because an error of a tool carries no field. With `private_source`, the gate SHALL get the text as one of a private source, and the pending record SHALL hold `gate_private` true.

#### Scenario: Highest schema of the server
- **WHEN** a test runs each write command with the highest schema of the release and with the one above it
- **THEN** the first proposal is written, and the second exits 1 with `refused:schema (max_schema 1)` and writes nothing

#### Scenario: Private source
- **WHEN** a test runs each write command with and without `--private-source`
- **THEN** only the first pending record has `gate_private` true
