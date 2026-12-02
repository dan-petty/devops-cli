## MODIFIED Requirements

### Requirement: A command that needs only product rows needs no environment tree
`devops config set <key> --generate` for a key that a product row generates, and `devops k8s bootstrap-roadmap-key`, SHALL read the product rows only. `--generate` for another key SHALL read the table of the environment tree.

#### Scenario: A product key with no tree
- **WHEN** `devops config set mcp.token --generate` runs with no environment tree
- **THEN** it stores the token

#### Scenario: An environment key with no tree
- **WHEN** `devops config set grafana.password --generate` runs with no environment tree
- **THEN** it exits non-zero, stores nothing and names `--k8s-dir`
