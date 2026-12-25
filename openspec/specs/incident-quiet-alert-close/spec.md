# incident-quiet-alert-close Specification

## Purpose

The incident step closes an alert issue whose alert did not fire for 24 hours.

## Requirements

### Requirement: Close a quiet alert issue
The incident step SHALL close an open alert issue as completed when the quiet query of the issue gives no series, `Watchdog` has a series, no open pull request closes the issue with a closing keyword, and no person reopened the issue in the last 24 hours. The comment SHALL name the full quiet query.

#### Scenario: Quiet alert
- **WHEN** the quiet query gives no series and `Watchdog` has one
- **THEN** the issue is closed with a comment that names the full quiet query

#### Scenario: A condition fails
- **WHEN** the quiet query gives a series, `Watchdog` is absent, the issue has no alert marker, an open pull request closes it, or a person reopened it less than 24 hours ago
- **THEN** the issue stays open

### Requirement: The quiet query matches the class of the alert issue
The quiet query SHALL read `ALERTS` of the last 24 hours and SHALL match `alertname` and `alertstate="firing"`. For a class `warning:`, it SHALL also match the `namespace` and the `node` that the class names, and SHALL leave out a value that holds the mask `<masked-host>`. For each other class, such as the class `alert:` of a critical alert, it SHALL match no other label.

#### Scenario: Only pending samples
- **WHEN** the alert of the issue has only `pending` series in 24 hours
- **THEN** the issue closes

#### Scenario: The alert fires in another namespace
- **WHEN** the class names namespace `object-store` and the alert fires only in namespace `other`
- **THEN** the query holds `namespace="object-store"` and the issue closes

#### Scenario: The alert fires in the namespace of the issue
- **WHEN** the class names namespace `object-store` and the alert fires in namespace `object-store`
- **THEN** the issue stays open

#### Scenario: A node with a port
- **WHEN** the class is `warning:TargetDown:node=metrics.example.com:8080`
- **THEN** the query holds `node="metrics.example.com:8080"` and no matcher `namespace`

#### Scenario: A node with a URL
- **WHEN** the class is `warning:TargetDown:ns=monitoring:node=https://grafana.example.com/`
- **THEN** the query holds `namespace="monitoring"` and `node="https://grafana.example.com/"`

#### Scenario: A masked node
- **WHEN** the class is `warning:TargetDown:ns=web:node=<masked-host>:8443`
- **THEN** the query holds `namespace="web"` and no matcher `node`

#### Scenario: A masked namespace
- **WHEN** the class is `warning:TargetDown:ns=<masked-host>:node=node-1`
- **THEN** the query holds `node="node-1"` and no matcher `namespace`

#### Scenario: A class with only the alert name
- **WHEN** the class is `warning:KubePodNotReady`
- **THEN** the query holds only the matchers `alertname` and `alertstate="firing"`

#### Scenario: A critical alert
- **WHEN** the class is `alert:NodeNotReady:node-1`
- **THEN** the query holds only the matchers `alertname` and `alertstate="firing"`

### Requirement: An unsafe class value closes nothing
The incident step SHALL send no quiet query and SHALL keep the issue open when the body has no alert name, or when the alert name, the `ns=` value or the `node=` value is unsafe. An alert name SHALL be safe with only letters, digits and `_`. A namespace SHALL also be safe with `.`, `-` and the mask `<masked-host>`. A node SHALL be unsafe only when it holds a double quote, a backslash or white space.

#### Scenario: A double quote, a backslash or white space
- **WHEN** the alert name, the namespace or the node holds a double quote, a backslash or white space
- **THEN** the step sends no quiet query for the issue and the issue stays open

#### Scenario: The body has no alert name
- **WHEN** the class is `warning:Alert` and the labels in the body have no `alertname`
- **THEN** the step sends no quiet query for the issue and the issue stays open
