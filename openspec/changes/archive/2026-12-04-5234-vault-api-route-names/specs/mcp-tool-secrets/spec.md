## MODIFIED Requirements

### Requirement: No MCP tool publishes a parameter that takes a secret value
No registered MCP tool SHALL publish a text parameter whose name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS`, unless `CONST_MCP_SECRET_PARAMETER_ALLOWLIST` names the tool and the parameter with a reason. A parameter that cannot hold text (a flag, a number, a fixed choice) SHALL NOT need an entry. The tool `vault_write` SHALL NOT exist. The tool `vault_read` SHALL publish `path`, `key` and `dry_run`, and no other parameter.

#### Scenario: The published schemas
- **WHEN** a test reads the JSON Schema of every registered tool
- **THEN** each text parameter with a secret word in its name is on the allow-list
- **AND** each allow-list entry names a live parameter and a reason of at least 30 characters

#### Scenario: The secret-storing tool
- **WHEN** an MCP client lists the tools of the vault domain
- **THEN** `vault_read`, `vault_health` and `vault_sync` are listed and `vault_write` is not

#### Scenario: The vault reading tool shows no value
- **WHEN** an MCP client reads the schema of `vault_read`
- **THEN** its parameters are `path`, `key` and `dry_run`
