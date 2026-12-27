## MODIFIED Requirements

### Requirement: A dashboard reads each series through the function of its kind
Each query of the project dashboard (`k8s/devops/dashboards/project-metrics.json`) SHALL read a gauge through `last_over_time(`, a counter through `rate(` or `increase(`, and a histogram through one of these.

#### Scenario: A gauge read with no range
- **WHEN** a panel of the project dashboard reads a gauge as a plain selector, or through `max(` or `sum(` with no range function
- **THEN** `jq -r '.. | .expr? // empty' k8s/devops/dashboards/project-metrics.json | grep -oE '(last_over_time\()?devops_cli_[a-z_]+'` prints the gauge with no `last_over_time(` before it

### Requirement: A gauge reaches Prometheus through one path
Each gauge that devops-cli sends SHALL reach Prometheus through one path: through OTLP export, or through a Prometheus scrape endpoint, and never through both. No gauge sent over OTLP SHALL be registered or recorded in an in-memory Prometheus metrics registry or exposed by a Prometheus scrape endpoint.

#### Scenario: Two paths send the same gauge name
- **WHEN** an instrument sent over OTLP as a gauge has the same name as a gauge recorded in an in-memory Prometheus registry or exposed by a Prometheus scrape endpoint
- **THEN** the answer of `/metrics` has a line `# TYPE <name> gauge` with a name that `INSTRUMENTS` holds as a gauge

### Requirement: The panels that read the items gauge group them by release
The panels "Items by release" and "Items by state" SHALL group `devops_cli_project_items` only by labels that the gauge sends, with the `job`, `repo` and (for releases) `release` filters over `[1h]`. The description of each panel and of the instrument SHALL name the labels.

#### Scenario: A panel groups by a label that the gauge does not send
- **WHEN** a query of the project dashboard groups `devops_cli_project_items` by a label that the gauge does not send, such as `assignee`
- **THEN** the result of Prometheus has no such label, so the panel does not tell the groups apart

#### Scenario: The items of each release
- **WHEN** the panel "Items by release" reads the items gauge
- **THEN** its query is `sum by (release, state) (last_over_time(devops_cli_project_items{job="$job",repo="$repo",release=~"$release"}[1h])) and on (release) topk(10, sum by (release) (last_over_time(devops_cli_project_commits{job="$job",repo="$repo",release=~"$release"}[1h])))`

#### Scenario: The items of each state
- **WHEN** the panel "Items by state" reads the items gauge
- **THEN** its queries read `sum by (state) (last_over_time(devops_cli_project_items{job="$job",repo="$repo"}[1h]))`
