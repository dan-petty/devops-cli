## ADDED Requirements

### Requirement: The pod matcher follows the kind of the workload
`ServiceSpec` SHALL take the field `kind`, `Deployment` by default, and each Saturation, Capacity and Logs query SHALL read the pods with the matcher of that kind. A suffix is 5 characters of `bcdfghjklmnpqrstvwxz2456789`.

| Kind | Pod name |
| --- | --- |
| `Deployment` | `<workload>-<hash>-<suffix>` |
| `StatefulSet`, `Cluster` (CloudNativePG) | `<workload>-<number>` |
| `DaemonSet`, `Job` | `<workload>-<suffix>` |
| `CronJob` | `<workload>-<number>-<suffix>` |

#### Scenario: The pods of each kind
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k reads_exactly_the_pods` builds the dashboard of each kind and applies its matcher to a list of pods of one namespace
- **THEN** each dashboard has one matcher, and it matches the pods of its workload and no other pod

#### Scenario: A Deployment next to its database cluster
- **WHEN** the workload is the Deployment `llm-gateway` and the namespace holds the pods `llm-gateway-db-1` and `llm-gateway-db-2`
- **THEN** the matcher reads no database pod

### Requirement: A spec with variables takes only Deployments
A spec with `variables` and another `kind` than `Deployment` SHALL be refused, because its variables list Deployments.

#### Scenario: Variables with a StatefulSet
- **WHEN** a spec sets `variables` and `kind = "StatefulSet"`
- **THEN** validation fails with a message that names `kind`

## MODIFIED Requirements

### Requirement: The log row shows the warnings above all lines of the workload pods
The log row of a service dashboard SHALL hold "Logs: warnings and errors" (`h8`) above "Logs: all lines" (`h12`), on the `loki` data source. The query of all lines SHALL be `{namespace="<namespace>"} | pod=~"<matcher>"` with the pod matcher of the kind of the workload, and the warnings query SHALL add `| detected_level=~"(?i)(warn|warning|error|err|critical|fatal|panic)"`.

#### Scenario: The log row of a fixture build
- **WHEN** the test reads the panels of the row "Logs" of the build of the namespace `shop` and the workload `cart`
- **THEN** the two panels have these titles, queries and heights, in this order
