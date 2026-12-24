## MODIFIED Requirements

### Requirement: Close a quiet alert issue

The incident step SHALL close an open alert issue as completed when its close query gives no series, `Watchdog` has a series, no open pull request closes it with a closing keyword, and no person reopened it in the last 24 hours. The query SHALL match `alertname`, `alertstate="firing"`, and each `namespace` and `node` that the issue class names; an unsafe class value SHALL close nothing. The comment SHALL name the full query.

#### Scenario: Quiet alert
- **WHEN** the alert has no firing series in 24 hours and `Watchdog` has one
- **THEN** the issue is closed with a comment that names the query

#### Scenario: Alert has only pending samples
- **WHEN** the alert has `pending` samples and no `firing` sample in 24 hours
- **THEN** the close query holds `alertstate="firing"` and the issue closes

#### Scenario: Alert fires in another namespace
- **WHEN** an issue class names namespace `object-store` and the alert fires only in namespace `other`
- **THEN** the close query holds `namespace="object-store"` and the issue closes

#### Scenario: Alert fires in the issue namespace
- **WHEN** an issue class names namespace `object-store` and the alert fires in namespace `object-store`
- **THEN** the issue stays open

#### Scenario: Issue class names a node
- **WHEN** an issue class names node `node-1` and no namespace
- **THEN** the close query holds `node="node-1"` and no `namespace` matcher

#### Scenario: Issue class names no namespace or node
- **WHEN** an issue class names only the alert
- **THEN** the close query holds only the `alertname` and `alertstate="firing"` matchers

#### Scenario: Unsafe class value
- **WHEN** the alert name, namespace or node holds a quote or a backslash
- **THEN** the close check sends no query for the issue and the issue stays open

#### Scenario: A condition fails
- **WHEN** the alert fires, `Watchdog` is absent, the issue has no alert marker, an open pull request closes it, or a person reopened it less than 24 hours ago
- **THEN** the issue stays open
