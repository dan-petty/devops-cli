## MODIFIED Requirements

### Requirement: tf-no-external-request
Five local OpenTofu commands SHALL carry the `no-external-request` dry-run class: `tf drift`, `tf fmt`, `tf graph`, `tf status`, and `tf validate`.
Under `devops --dry-run`, each command SHALL execute locally without external requests.
Echo-only previews and explicit `--dry-run` options SHALL be removed from read-only commands without a shim.

#### Scenario: Dry run on tf status
- **WHEN** user executes `devops --dry-run tf status`
- **THEN** the command renders local status information without external requests

#### Scenario: Dry run on tf graph
- **WHEN** user executes `devops --dry-run tf graph`
- **THEN** the command renders local dependency graph data without echo-only preview
