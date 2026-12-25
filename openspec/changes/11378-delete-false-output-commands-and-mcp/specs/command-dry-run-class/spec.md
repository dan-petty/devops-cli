## MODIFIED Requirements

### Requirement: local-ai-tools-no-external-request
The eight local AI inspection commands (`ai`, `ai ast graph`, `ai ast parse`, `ai bundle-models`, `ai config`, `ai pack-context`, `ai read`, and `ai repomap`) SHALL carry the `no-external-request` dry-run class. Under `devops --dry-run`, each command SHALL execute locally without external requests.

#### Scenario: Dry run on ai ast parse
- **WHEN** user executes `devops --dry-run ai ast parse <file>`
- **THEN** the command parses AST symbols locally without echo-only preview

### Requirement: local-ai-controller-harness-no-external-request
The nine local AI controller, harness, and evaluation commands (`ai constellation`, `ai failover`, `ai harness offload`, `ai harness run`, `ai harness status`, `ai quiesce`, `ai resume`, `ai test-gen`, and `ai token-count`) SHALL carry the `no-external-request` dry-run class. Under `devops --dry-run`, each command SHALL execute locally without external requests.

#### Scenario: Dry run on ai quiesce
- **WHEN** user executes `devops --dry-run ai quiesce`
- **THEN** the command reports the quiesce preview without modifying the snapshot file

### Requirement: config-no-external-request
The nine commands `config audit-keys`, `config auth-headless`, `config env`, `config env-vars`, `config get`, `config output`, `config set`, `config show`, and `config unset` SHALL carry the `no-external-request` dry-run class. `config set` SHALL provide a local preview under `--dry-run` without modifying settings or OS keyring.

#### Scenario: Dry run on config set
- **WHEN** user executes `devops config set test.key test-value --dry-run`
- **THEN** a preview line is printed and no configuration or keyring writes occur

#### Scenario: Dry run on config show
- **WHEN** user executes `devops --dry-run config show`
- **THEN** the command executes locally and renders settings without external requests
