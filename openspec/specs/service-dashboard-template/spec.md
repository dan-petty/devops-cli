# service-dashboard-template Specification

## Purpose
The SRE template that builds the Grafana dashboard of a Kubernetes service from a spec of the `services.toml` of the environment tree: its layout, units, series, colors and variables, and the build that writes each dashboard next to its spec file.

## Requirements

### Requirement: The template lays out the SLO row, the golden signals and the collapsed rows
`service_dashboard` SHALL build a classic dashboard of schema version 42 from a `ServiceSpec`, in the layout of docs/DESIGN.md: the 4 SLO tiles (`w6 h4`), the burn rate and the budget left (`w12 h8`), the golden signals latency, traffic, errors and saturation (`w12 h8`), then the collapsed rows "Capacity", "Logs" when the spec has logs, and "Profiles" when it has profile types.

#### Scenario: The layout of a fixture spec
- **WHEN** the test builds the dashboard of a spec with logs and one profile type
- **THEN** the top-level panels have the types, title prefixes and grid positions of the layout, and the last three rows are collapsed

#### Scenario: A spec with no logs and no profiles
- **WHEN** the spec has `logs = false` and no profile type
- **THEN** the rows are the SLO row, "Golden signals" and "Capacity"

### Requirement: Each panel has one unit, a sentence-case title and a description
Each panel SHALL have a title "Signal: measure" in sentence case and a description. Each time series and stat SHALL have one unit, and no override SHALL set a second unit.

#### Scenario: The panels of a build
- **WHEN** the test reads each panel of a build, the panels of the collapsed rows included
- **THEN** no panel breaks a rule

#### Scenario: A broken panel
- **WHEN** a panel has a title in title case, no description and an override that sets the unit `s`
- **THEN** the check reports the three problems

### Requirement: A time series draws at most 3 series and Other
Each time series SHALL have at most 3 targets that are not constants, each with a fixed legend name.

#### Scenario: The time series of a build
- **WHEN** the test reads the 8 time series of a build
- **THEN** none has more than 3 data series or a legend with a label template

### Requirement: The burn rate shows each window against its page line
The burn-rate chart SHALL have y min 0 and the unit `x`, the 1 h and 6 h burn rates as series 1 and 2 querying the generated recording rules, and the constant lines of the page lines and the 1x pace. A page line SHALL be `share x window days x 24 / window hours`, with the share 2 % for 1 h and 5 % for 6 h. Each constant line SHALL be `red` or `text` with the line style `dots`, and each time series SHALL have the fill opacity 0.

#### Scenario: An SLO window of 30 days
- **WHEN** the test reads the burn-rate chart of a spec with a window of 30 days
- **THEN** the constant lines are `vector(14.4)` and `vector(6)` in `red` and `vector(1)` in `text`, each dotted

#### Scenario: An SLO of 99 % over 28 days
- **WHEN** the spec has the target 0.99 and a window of 28 days
- **THEN** the page lines are `vector(13.44)` and `vector(5.6)` and the 1 h recording rule expression divides by 0.01

### Requirement: The SLO queries give the SLI, the budget and the burn rate
The SLI SHALL be one minus the share of failed requests in the SLO window, the budget left one minus that share over the budget, and the burn rate of a window that share over the budget. With requests and no failed request, the failed count SHALL be the zero of the requests. With no request, the queries SHALL give no value.

#### Scenario: 1,000 requests with 2 failed and an SLO of 99 %
- **WHEN** promtool evaluates the queries of the build of `tests/fixtures/dashboard_queries/service-template.yaml` on 1,000 requests, 2 of them failed
- **THEN** the SLI is 0.998, the budget left is 0.8 and the burn rate of each window is 0.2

#### Scenario: Requests and no failed request
- **WHEN** the requests have no counter of a failed code
- **THEN** the SLI is 1, the budget left is 1 and the burn rate is 0

### Requirement: The colors are token hex or Grafana color names
Each color of a service dashboard SHALL be the token hex of `color.data.cat.1` or `color.data.cat.2`, which pass 3:1 on the four Grafana backgrounds, or one of the Grafana names `text`, `semi-dark-orange` and `red`. Each color mode SHALL be `fixed`, `thresholds`, `shades` or `continuous-cividis`. The template source SHALL hold no hex color.

#### Scenario: The committed dashboards and a fixture build
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs and the dashboard builder renders a fixture build
- **THEN** the check reports no color

#### Scenario: A palette color
- **WHEN** a dashboard holds the mode `palette-classic`, the hex `#73bf69`, the name `green` and the light hex of `color.data.cat.3`
- **THEN** the check reports each of them

### Requirement: A generic spec selects one namespace and one workload
A spec with `variables` SHALL give the dashboard the single-value query variables `namespace` and `workload` on the values of the spec, and its queries SHALL read them. A spec without them SHALL put its namespace and workload in place of the variables.

#### Scenario: Both kinds of spec
- **WHEN** the test builds a spec with variables and one without
- **THEN** the first has the variables `namespace` and `workload` with `multi` and `includeAll` false, and the second has no variable and no `$namespace` or `$workload`

### Requirement: The log row shows the warnings above all lines of the workload pods
The log row of a service dashboard SHALL hold "Logs: warnings and errors" (`h8`) above "Logs: all lines" (`h12`), on the `loki` data source. The query of all lines SHALL be `{namespace="<namespace>"} | pod=~"<matcher>"` with the pod matcher of the kind of the workload, and the warnings query SHALL add `| detected_level=~"(?i)(warn|warning|error|err|critical|fatal|panic)"`.

#### Scenario: The log row of a fixture build
- **WHEN** the test reads the panels of the row "Logs" of the build of the namespace `shop` and the workload `cart`
- **THEN** the two panels have these titles, queries and heights, in this order

### Requirement: The template build writes each dashboard next to its spec file
The `main` of `devops_cli.grafana.service_dashboard` SHALL write `<uid>.json` and `<uid>-rules.yaml` next to the spec file that it gets, for each spec of the file.

#### Scenario: A build into a folder
- **WHEN** `main` runs on a spec file with one spec in an empty folder
- **THEN** the folder holds the spec file, `<uid>.json`, and `<uid>-rules.yaml` holding the 1 h and 6 h burn-rate recording rules

### Requirement: Service dashboard burn-rate rules
The service dashboard generator SHALL write a Prometheus recording rule for each burn-rate window of each spec to `<uid>-rules.yaml` and SHALL query the recording rule in the burn-rate chart.

#### Scenario: Generated service dashboard burn rate
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k service_dashboard_burn_rate` runs on a fixture `ServiceSpec`
- **THEN** the test passes, the generated dashboard target uses the recording rule metric, and the generated rules file holds the 1 h and 6 h recording rules

### Requirement: Sloth SLO source
`ServiceSpec` SHALL accept an optional `sloth_spec` path and load `slo_target` and `slo_window_days` from that Sloth spec.

#### Scenario: SLO values come from Sloth
- **WHEN** a `ServiceSpec` sets `sloth_spec` to a Sloth spec file and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** the built dashboard uses the objective and window from that Sloth spec

### Requirement: Duplicate SLO values rejected
A `ServiceSpec` that sets `sloth_spec` MUST NOT also set `slo_target` or `slo_window_days`.

#### Scenario: Duplicate SLO values are rejected
- **WHEN** a `ServiceSpec` sets `sloth_spec` together with `slo_target` or `slo_window_days` and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** validation fails with an error naming the conflicting field

### Requirement: The rules of a spec with variables can be filtered by the selection
For a spec with `variables`, the rules SHALL sum the requests and the failed requests of the 1 h, 6 h and SLO windows by the labels that the variable matchers name, with no Grafana variable, and each SLO chart SHALL compute its ratio from those records with the variable matchers.

#### Scenario: The records of a selected service
- **WHEN** promtool evaluates the rules and the chart queries of `tests/fixtures/dashboard_queries/service-template-variables.yaml` with 2 of 1,000 requests of the selected service failed and an SLO of 99 %
- **THEN** each burn rate is 0.2 and the budget left is 0.8, and the requests of another service are not counted

### Requirement: A spec that the rules cannot sum is refused
A spec with `variables` SHALL be refused when it sets `good_events`, or when the matchers of `requests` or `errors` cannot be read.

#### Scenario: Variables with good events
- **WHEN** a spec sets `variables`, `good_events` and `valid_events`
- **THEN** validation fails with a message that names them

### Requirement: A dashboard draws the syncs of Argo CD as annotations
`service_dashboard` SHALL write the Prometheus annotation query "Deploys" into `annotations.list`, with the expression `sum by (name) (increase(argocd_app_sync_total{phase="Succeeded", name=~"devops|llm"}[2m])) > 0`, the step `60s` and the title format `{{name}} sync`.

#### Scenario: The deploy query of a fixture spec
- **WHEN** the test builds the dashboard of a spec with no variables
- **THEN** `annotations.list` holds "Deploys" with this expression, step and title format, enabled on the data source `prometheus`.

#### Scenario: The deploy query of the dashboard of the devops CLI
- **WHEN** a person runs `jq '[.annotations.list[] | select(.builtIn != 1) | .expr]' k8s/devops/dashboards/devops-cli.json`
- **THEN** the output holds the deploy expression, and `uv run devops grafana dashboards lint k8s/devops/dashboards/` reports no new defect.

### Requirement: A dashboard draws the critical alerts as annotations
`service_dashboard` SHALL write the Prometheus annotation query "Incidents" into `annotations.list`, with the expression `ALERTS{alertstate="firing", severity="critical"}` and the title format `{{alertname}}`.

#### Scenario: The incident query of a fixture spec
- **WHEN** the test builds the dashboard of a spec with no variables
- **THEN** `annotations.list` holds "Incidents" with this expression and title format, enabled on the data source `prometheus`.

#### Scenario: A spec with variables
- **WHEN** the test builds the dashboard of a spec with variables
- **THEN** `annotations.list` holds the same two queries.

### Requirement: The Service jobs table shows the live Jobs of the Service
The dashboard of a spec whose `jobs` field is true SHALL hold the table panel `Service jobs: branch, worktree and state`, whose description names the Service jobs table. The table SHALL show the job name, row, repository, item, branch, worktree, state, start time and duration of each live Job from the `kube_job` series of kube-state-metrics, and SHALL link the item to its issue and the branch to its tree on GitHub.

#### Scenario: The builder returns the table
- **WHEN** A test calls the dashboard builder with a spec whose `jobs` field is true.
- **THEN** The table `Service jobs: branch, worktree and state` holds the columns job from `job_name`, row from `label_app_kubernetes_io_component`, repo from `label_roadmap_devops_cli_repo`, item from `label_roadmap_devops_cli_item`, branch from `annotation_roadmap_devops_cli_branch`, worktree from `annotation_roadmap_devops_cli_worktree`, state, start time and duration, and links the item to `https://github.com/<owner>/<repo>/issues/<item>` and the branch to `https://github.com/<owner>/<repo>/tree/<branch>`.

#### Scenario: The state, the start time and the duration read the status series
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs.
- **THEN** The query of the state column reads `kube_job_status_active`, `kube_job_status_succeeded` and `kube_job_status_failed`, the query of the start time column reads `kube_job_status_start_time`, and the query of the duration column reads `kube_job_status_completion_time` and `kube_job_status_start_time`.

### Requirement: The Work log panel shows the lines of the selected Job
The dashboard of a spec whose `jobs` field is true SHALL hold the logs panel `Work log: lines of the selected job`, whose description names the Work log panel. The panel SHALL query the Loki data source with the stream of the `devops` namespace and the label filter `pod=~"$job.*"`, so the derived trace field of that data source links each line to Tempo.

#### Scenario: The builder returns the Work log query
- **WHEN** A test calls the dashboard builder with a spec whose `jobs` field is true.
- **THEN** The dashboard holds the logs panel `Work log: lines of the selected job` on the `loki` data source whose query is `{namespace="devops"} | pod=~"$job.*"`.

### Requirement: The Job panels filter on the repo, item and job variables
The dashboard of a spec whose `jobs` field is true SHALL offer the variables repo, item and job; the Service jobs table SHALL filter on all three, and the Work log panel SHALL filter on job. The job column of the table SHALL link to the same dashboard with the job variable set to the Job of its row.

#### Scenario: The builder returns the variables
- **WHEN** A test calls the dashboard builder with a spec whose `jobs` field is true.
- **THEN** The dashboard holds the variables `$repo`, `$item` and `$job`, the Service jobs table query holds all three, and the Work log query holds `$job`.

#### Scenario: A selected row sets the job variable
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs.
- **THEN** One link opens the dashboard of the spec with `var-job=${__value.raw}` and `${__url_time_range}`.

### Requirement: The Job panels read only the Job keys that the Service sets
Each Prometheus query of a Job panel SHALL read only families whose name starts with `kube_job`, and only the `label_` and `annotation_` names of the keys that the Service sets on its Jobs: the labels `roadmap.devops-cli/owner`, `roadmap.devops-cli/repo`, `roadmap.devops-cli/item` and `app.kubernetes.io/component`, and the annotations `roadmap.devops-cli/branch` and `roadmap.devops-cli/worktree`.

#### Scenario: A panel reads a Job annotation that the Service does not set
- **WHEN** A test gives the rule of the dashboard test a copy of the table whose query reads the annotation name of the key `roadmap.devops-cli/secret`, which the Service does not set.
- **THEN** The rule gives one line that names the panel title and that annotation name, and it gives no line for the two Job panels that the builder returns.

### Requirement: Optional latency panel on ServiceSpec
`ServiceSpec` SHALL accept boolean field `latency_panel` with default `true`, and `service_dashboard` SHALL omit the Latency panel and all latency histogram queries when `latency_panel` is `false` while keeping identical output when omitted.

#### Scenario: Latency panel omitted when false
- **WHEN** `service_dashboard` builds a `ServiceSpec` with `latency_panel=False`
- **THEN** the built dashboard contains no latency panel or latency histogram query, keeps Traffic, Errors, and Saturation under Golden signals, and passes `devops grafana dashboards lint`

#### Scenario: Omitting latency_panel keeps identical output
- **WHEN** `service_dashboard` builds a `ServiceSpec` without setting `latency_panel`
- **THEN** the built dashboard matches `latency_panel=True` byte-for-byte and passes `devops grafana dashboards lint`

### Requirement: Optional repository on ServiceSpec
`ServiceSpec` SHALL take the optional field `repo`, a lower-case name of a repository. With `repo`, the dashboard tags SHALL start with the repository and `slo`, and the dashboard SHALL have one link of the type `dashboards` with `tags` of the repository, shown as a dropdown, that keeps the time range and the variables. Without `repo`, the dashboard SHALL have neither.

#### Scenario: A spec with a repository
- **WHEN** `service_dashboard` builds a spec with `repo = "shop"`
- **THEN** the tags are `shop`, `slo`, `sre`, `service` and `generated`, and the dashboard has the one link `shop dashboards` by the tag `shop`

#### Scenario: A spec without a repository is unchanged
- **WHEN** `service_dashboard` builds a spec with no `repo`
- **THEN** the tags are `sre`, `service` and `generated`, and the dashboard has no link

#### Scenario: A repository that is no tag name
- **WHEN** a spec has `repo = "Shop"`
- **THEN** the spec is refused with an error that names `repo`

### Requirement: The stat tiles state their empty case

Generated counter stat tiles SHALL set `noValue`: `No requests in range` on the SLI, error budget, and burn rate tiles, and `No CPU usage in range` on the CPU headroom tile. Each other stat tile (including memory headroom and SLO target) SHALL set `No data in the selected range.`

#### Scenario: A generated dashboard passes the empty-case rule

- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k stat_tiles_state_their_empty_case` lints the dashboard that `service_dashboard()` builds from the test spec with the field `repo` set
- **THEN** the report holds no warning, and each stat tile of the dashboard that reads a counter holds a `noValue` text, the tile `Headroom: CPU under the limit` holds `No CPU usage in range`, and the tile `Headroom: memory under the limit` holds `No data in the selected range.`

### Requirement: Every generated visualisation panel states its empty case

Each visualisation panel that `src/devops_cli/grafana/service_dashboard.py` builds SHALL set a non-empty `fieldConfig.defaults.noValue`. A row panel, which holds no field configuration, is exempt.

#### Scenario: A generated dashboard states the empty case of every panel

- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k test_every_generated_panel_states_its_empty_case` runs `test_every_generated_panel_states_its_empty_case` on the dashboard that `service_dashboard()` builds from the test spec with the field `repo` set
- **THEN** the test passes, the report holds no warning, and each visualisation panel of the dashboard holds a non-empty `fieldConfig.defaults.noValue`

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

### Requirement: The latency panel shows seconds for a histogram of another unit
`ServiceSpec` SHALL take the field `latency_unit` with the values `s` (default), `ms` and `us`, the unit of the buckets of `latency`. Each latency query SHALL divide its quantile into seconds, and the latency panel SHALL keep the unit `s`.

#### Scenario: A histogram of microseconds
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k histogram_of_another_unit` builds a spec with `latency_unit = "us"`
- **THEN** each latency query divides its quantile by 1000000 and the panel has the unit `s`

### Requirement: A table of another repository reads a Sloth spec of the product
The package of devops-cli SHALL ship the Sloth specs of `k8s/devops/monitoring/slos`. A relative `sloth_spec` under that folder that neither the folder of the spec file nor the current folder holds SHALL read the spec that the running release ships.

#### Scenario: A table of an infra repository
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k sloth_spec_of_the_product` loads a table with `sloth_spec = "k8s/devops/monitoring/slos/llm-gateway-requests.yaml"` from a folder that holds no such file
- **THEN** the spec has the objective of the shipped Sloth spec

#### Scenario: A path that no folder holds
- **WHEN** `sloth_spec` names a file that the running release does not ship, or a file outside `k8s/devops/monitoring/slos`, and no folder holds it
- **THEN** validation fails with `sloth_spec file not found`

### Requirement: A table can name its pods
`ServiceSpec` SHALL take the optional field `pods`, a pattern of pod names. Each saturation,
capacity and log query SHALL read the pods with this pattern in place of the pattern of `kind`. A
pattern with a quote, a backslash or a newline, or with `variables`, SHALL be refused.

#### Scenario: A table of runner Jobs
- **WHEN** a spec sets `pods`
- **THEN** each query that selects pods uses that pattern

### Requirement: A table can show the mean latency
`ServiceSpec` SHALL take the boolean field `latency_mean`, `false` by default. With `true`, the
latency panel SHALL show the mean, the rate of the `_sum` over the rate of the `_count` of the
histogram that `latency` names. A `latency` that names no `_bucket` series SHALL then be refused.

#### Scenario: A sparse histogram
- **WHEN** a spec sets `latency_mean` with a histogram in microseconds
- **THEN** the latency panel has one query, the sum over the count in seconds

### Requirement: A latency that holds failed requests says so
`ServiceSpec` SHALL take the boolean field `latency_holds_failed`, `false` by default. With `true`, the title and the description of the latency panel SHALL NOT say that the requests succeeded, and the description SHALL say that failed requests are included.

#### Scenario: A histogram of each command
- **WHEN** a spec sets `latency_holds_failed`
- **THEN** the latency panel title holds no "successful"

### Requirement: Template counter totals count the first event of a new series
Each template-built `increase()` total over a counter selector SHALL count the first value of a series that is present in the window and absent from the preceding window. A series present in the preceding window SHALL contribute its `increase()` only, and a series whose first sample is zero SHALL add zero.

#### Scenario: New series with one failed event
- **WHEN** promtool evaluates the SLI, budget and 1 h burn-rate queries of a spec with `requests` and `errors` on a request series with one sample of 999 and a failed-request series with one sample of 1, both in the 28d window and absent before it
- **THEN** the SLI is 0.999, the budget left is 0.9 and the 1 h burn rate is 0.1

#### Scenario: Zero-start series keep their increase
- **WHEN** promtool evaluates the same queries on a request series that starts at 0 and rises to 998 and a failed-request series that starts at 0 and rises to 2
- **THEN** the SLI is 0.998, the budget left is 0.8 and the 1 h burn rate is 0.2

#### Scenario: An old flat series adds nothing
- **WHEN** promtool evaluates the total-events query on a series present in the preceding window with a constant value
- **THEN** the total is 0 and the value of the series is not added

### Requirement: Recording rules count first events
Each recording rule that the template writes for the requests or the failed requests SHALL use the first-event counter total, for a spec with `variables` and for a spec without `variables`, in each page window and the SLO window.

#### Scenario: Variable recording rule for requests
- **WHEN** a test calls `burn_rate_rules` for a spec with `variables` and a 1h window
- **THEN** the requests and failed-requests rule expressions hold `first_over_time` and `last_over_time` with `offset 1h`

#### Scenario: Promtool rule evaluation of a new series
- **WHEN** promtool evaluates the 1 h recording rules of a spec with `variables` on a request series with one sample of 999 and a failed-request series with one sample of 1
- **THEN** the requests rule is 1000 and the failed-requests rule is 1

#### Scenario: Fixed recording rules of the SLO window
- **WHEN** a test calls `burn_rate_rules` for a spec without `variables` and a 28d SLO window
- **THEN** each burn-rate and budget-left rule expression holds `first_over_time` and `last_over_time` with `offset 28d`

### Requirement: Low-sample guard counts first events
The low-sample guard of the burn-rate alert rules SHALL use the first-event counter total of the requests over its long window.

#### Scenario: Total events over the long window
- **WHEN** a test calls `burn_rate_rules` for a spec with `burn_rate_alerts` true, no `valid_events` and a 6h long window
- **THEN** the guard expression holds `first_over_time` and `last_over_time` with `offset 6h`, and not a plain `sum(increase(<requests>[6h]))`

### Requirement: Custom event expressions stay unchanged
The template SHALL substitute the window in custom `good_events` and `valid_events` expressions and SHALL NOT add a first-event term to them.

#### Scenario: Spec with custom good and valid events
- **WHEN** a test calls the error-ratio query of a spec with `good_events` and `valid_events`
- **THEN** the returned PromQL substitutes the window in both expressions and holds no `first_over_time` or `offset`

### Requirement: A request and a limit query reads the init containers of the workload
Each request and limit query of a service dashboard SHALL read the series `kube_pod_container_resource_<kind>` and the series `kube_pod_init_container_resource_<kind>` of the resource, each with the pod matcher of the spec, combined with `or`.

#### Scenario: A table of a Job reads both families
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k running_containers` builds the dashboard of a spec of kind `Job` and reads each request and each limit query
- **THEN** each query holds `kube_pod_container_resource_<kind>` and `kube_pod_init_container_resource_<kind>` with the pod matcher of the spec, combined with `or`

### Requirement: A resource query counts only the containers that run
Each request, limit and saturation query SHALL keep only the series of a container that runs. The regular families SHALL join `kube_pod_container_status_running == 1` and the init families SHALL join `kube_pod_init_container_status_running == 1`, matched on `namespace`, `pod` and `container`.

#### Scenario: Each family joins the running state of its own container
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k running_containers` reads each request, limit and saturation query of a spec of kind `Job`
- **THEN** each `kube_pod_container_resource_<kind>` series is followed by `and on (namespace, pod, container) (kube_pod_container_status_running == 1)`, and each `kube_pod_init_container_resource_<kind>` series is followed by `and on (namespace, pod, container) (kube_pod_init_container_status_running == 1)`

### Requirement: Saturation, limit and headroom count the limits of the running containers
The saturation of each resource SHALL divide the use of each container by the limit of that container, taken from the containers that run, regular and init. The Limit line and the headroom tile of that resource SHALL read that same sum of the limits of the running containers.

#### Scenario: A runner Job pod that runs and a pod of an ended Job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -k service-template-job` evaluates the memory saturation, the memory limit and the memory headroom query of a table of runner Jobs on a running pod with init container `agent` (23 GiB limit) and container `publish` (2 GiB limit), and on the pod of an ended Job (`publish`, 2 GiB limit, not running)
- **THEN** the saturation is 0.6956521739130435 on container `agent`, the limit is 26843545600 (25 GiB), and the headroom is 8589934592 (8 GiB)

### Requirement: A generated file is identified by its dashboard tag or rule-file suffix

A dashboard JSON file in the folder of the spec file SHALL be generated when its `tags` list includes `generated`. A rule file SHALL be generated when its name ends with `-rules.yaml`. A file that is not valid JSON, is not a JSON object, or has no `tags` list SHALL NOT be a generated dashboard.

#### Scenario: The outputs of a spec table identify themselves as generated

- **WHEN** `write_dashboards` writes `<uid>.json` and `<uid>-rules.yaml` for a table
- **THEN** the dashboard JSON file has `generated` in its `tags` list and the rule file name ends with `-rules.yaml`

#### Scenario: A hand-kept dashboard has no generated mark

- **WHEN** a dashboard JSON file in the same folder has a `tags` list without `generated`
- **THEN** that file is not a generated file

### Requirement: The check returns each orphan generated file

`check_dashboards` SHALL return each generated file in the folder of the spec file that no `[[service]]` table of the spec file produces, together with the expected files that are missing or differ from generated output.

#### Scenario: A table leaves the spec file

- **WHEN** a test builds a folder from a spec file with 2 `[[service]]` tables, writes their generated files, removes one table from the spec file, and calls `check_dashboards` on the spec file
- **THEN** `check_dashboards` returns the `<uid>.json` and `<uid>-rules.yaml` files of the removed table

#### Scenario: The folder holds only expected and hand-kept files

- **WHEN** the folder holds the expected output of each `[[service]]` table and a hand-kept dashboard JSON file with no `generated` tag
- **THEN** `check_dashboards` returns no orphan generated file

### Requirement: The check command fails on an orphan generated file

`devops grafana dashboards generate --check <spec_file>` SHALL exit 1 and name each orphan generated file in its output, and SHALL exit 0 when the folder holds no orphan generated file.

#### Scenario: The command runs with and without orphan files

- **WHEN** a test runs `devops grafana dashboards generate --check <spec_file>` on the folder with the 2 orphan files of a removed table, then removes both files and runs the command again
- **THEN** the first run exits 1 and prints both orphan paths, and the second run exits 0

### Requirement: The check ignores a hand-kept dashboard

`check_dashboards` SHALL NOT return a dashboard JSON file in the folder of the spec file that has no `generated` value in its `tags`.

#### Scenario: A hand-kept dashboard shares the folder

- **WHEN** a hand-kept dashboard JSON file in the folder of the spec file has a `tags` list without `generated`
- **THEN** `check_dashboards` does not return that file

### Requirement: The command help states the generated-file rule

The help text of `devops grafana dashboards generate` SHALL state that a dashboard file is generated when its `tags` include `generated` and a rule file is generated when its name ends with `-rules.yaml`.

#### Scenario: The help text is read

- **WHEN** a test runs `devops grafana dashboards generate --help`
- **THEN** the output states that a dashboard file is generated when its `tags` include `generated` and a rule file is generated when its name ends with `-rules.yaml`

### Requirement: Good and valid events in place of requests
`ServiceSpec` SHALL accept optional `good_events` and `valid_events` PromQL expressions and use `1 - good_events / valid_events` for the error ratio and SLI queries without emitting agentgateway request queries.

#### Scenario: Good and valid events replace the requests of the Gateway
- **WHEN** a `ServiceSpec` sets `good_events` and `valid_events` and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** the built dashboard uses `good_events` and `valid_events` in the SLI, budget, and burn-rate queries and uses no agentgateway request query

### Requirement: Gateway default
A `ServiceSpec` that sets none of `requests`, `errors`, `latency`, `good_events` and `valid_events` SHALL read `agentgateway_requests_total` and `agentgateway_request_duration_seconds_bucket` of the backend `<workload>.<namespace>.svc.cluster.local`, and a request with a 5xx `status` SHALL be a failure.

#### Scenario: A table with no series
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` builds the spec of workload `cart` in namespace `shop` with no series, and promtool evaluates 998 requests with status 200 and 2 with status 500
- **THEN** the SLI is 0.998, and the requests of the backend `search.shop.svc.cluster.local:8080` do not count

### Requirement: The roadmap Service cases read the route of the webhooks
The cases of `src/devops_cli/k8s/dashboard_queries/devops-roadmap-service.yaml` SHALL hold the queries that the template builds for `agentgateway_requests_total{route="devops/roadmap-service"}`.

#### Scenario: Two failed webhook requests
- **WHEN** promtool evaluates 9,998 requests with status 202 and 2 with status 502 on the route `devops/roadmap-service`
- **THEN** the SLI is 0.9998, and 80 % of the error budget is left
