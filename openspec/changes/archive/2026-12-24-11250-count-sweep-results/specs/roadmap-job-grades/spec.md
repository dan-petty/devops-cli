## MODIFIED Requirements

### Requirement: The report reads the result lines of the Service and the Job pods, in both forms
Each query of `devops roadmap eval grades` SHALL select the containers `service`, `stage`, `prepare`, `publish` and `main` of `devops`, SHALL count only a line that starts with `roadmap job result:` after the parse, and SHALL parse a JSON line by its `message` field and an old plain line as it is. A plain line SHALL NOT make Loki refuse a query. The base of the queries SHALL be one constant that the dashboard and the recording rules use.

#### Scenario: A JSON line of the Service and a JSON line of a Job pod
- **WHEN** Loki holds one JSON line of the Service with `job=implement`, and one JSON line on stderr of a stage Job pod with `job=stage`, both with the result line in `message`
- **THEN** the report gives 1 attempt to each of `implement` and `stage`

#### Scenario: An old plain line of a Job pod
- **WHEN** Loki also holds one plain line on stderr of a stage Job pod with `job=stage`, from before the pod wrote JSON
- **THEN** the report counts it as one more attempt of `stage`

#### Scenario: A line in the log of a runner pod
- **WHEN** Loki also holds a plain result line in the container `runner` or `agent` of a Job pod
- **THEN** the report does not count that line

#### Scenario: A line of a scheduled step
- **WHEN** Loki holds one `failed` line of `grade_check` and one of `pages_health` in the container `main` of an Argo workflow pod
- **THEN** the report gives 1 attempt to each of `grade_check` and `pages_health`

#### Scenario: A line of a row that runs in the process of a sweep
- **WHEN** `devops roadmap sweep` runs the row `retitle`, which reports one result, and Loki holds the stderr of the sweep in the container `main` and the OpenTelemetry copy of the line
- **THEN** the report gives 1 attempt to `retitle`

#### Scenario: The dashboard reads the same lines
- **WHEN** a panel of the row `Roadmap Job Success` reads the result lines
- **THEN** its query starts with the base of the report, and so does each Loki recording rule for the result lines
