## ADDED Requirements

### Requirement: The status shows the live Qdrant server version

The `devops ai rag status` command SHALL show the live Qdrant server version as the row `Qdrant Version` of the status table. When the server does not answer the version request, the row SHALL show `—` and the command SHALL still exit 0.

#### Scenario: Status output holds the server version

- **WHEN** a test runs the `devops ai rag status` command against a fake Qdrant client that reports version `1.20.0`
- **THEN** the table holds the row `Qdrant Version` with the value `1.20.0`

#### Scenario: The server does not answer

- **WHEN** the fake Qdrant client reports the server as offline
- **THEN** the row `Qdrant Version` holds `—` and the command exits 0
