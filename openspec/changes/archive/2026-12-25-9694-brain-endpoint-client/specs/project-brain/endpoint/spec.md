## MODIFIED Requirements

### Requirement: Each answer carries the contract and the highest record schema
Each JSON answer of the brain role SHALL hold an integer `contract` and an integer `max_schema`. The server SHALL accept the current and the previous contract and SHALL refuse an older contract with an upgrade message. A brain tool SHALL declare no output schema, because its answer is the JSON of its command.

#### Scenario: Previous contract
- **WHEN** A test calls a tool with the current contract, with the previous contract, and with a contract two below the current one.
- **THEN** The first two calls answer with `contract` and `max_schema`, and the third gives the upgrade message.

#### Scenario: An MCP client that checks the answer
- **WHEN** a FastMCP client calls `brain_search` of the brain role server
- **THEN** the client gives the structured answer with `records` and `contract` and raises no error
