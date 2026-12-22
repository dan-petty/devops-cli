# roadmap-service-counters Specification

## Purpose
The label sets of the counters of the roadmap Service, which the Service creates at zero when it starts, the labels that these counters carry, and the alerts that read them.

## Requirements

### Requirement: The Service starts each label set of its counters at zero
The Service SHALL create each bounded label set of its counters at zero when it starts. The bounded label sets are: each failure class for each repository of `service.repos` on `devops_cli_service_implement_failures_total`; each repository, lane, row and result on `devops_cli_service_jobs_total`; each repository and lane on `devops_cli_service_job_seconds_total`; and each provider, declared event or `other`, and outcome on `devops_cli_service_webhook_deliveries_total`.

#### Scenario: The failure counter exists at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the failure counter exists at 0 for each of the 18 failure classes and each of the two repositories

#### Scenario: The label repo holds only configured repositories
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** every value of the label `repo` of the failure counter is `example/app` or `example/tools`

#### Scenario: The webhook counter exists at zero for each declared event
- **WHEN** the Service starts with a provider that declares the events `issues` and `push`
- **THEN** the webhook counter exists at 0 for each of the outcomes with the events `issues`, `push` and `other`

### Requirement: The Service starts the trigger counter at zero
The Service SHALL create each bounded label set of `devops_cli_service_triggers_total` at zero when it starts. The bounded label sets are: each repository of `service.repos` with each source `webhook` or `poll`.

#### Scenario: The trigger and chat counters exist at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the trigger counter exists at 0 for each repository with the sources `webhook` and `poll`

### Requirement: The Service starts the budget hold counter at zero
The Service SHALL create the one series of `devops_cli_service_budget_holds_total` at zero when it starts.

#### Scenario: The budget hold counter exists at zero after start
- **WHEN** the Service starts
- **THEN** the budget hold counter exists at 0 with no label

### Requirement: The job counter carries the row of the job
The Service SHALL add 1 to `devops_cli_service_jobs_total` with the labels `repo`, `lane`, `row` and `result` for each row of a lane that ends in the roadmap run. A scoped update SHALL add 1 with the name of its job as the label `row`. The Service SHALL NOT count a lane batch as one job. The label `result` SHALL be `success`, `error`, `stopped` or `held`. A row or a scoped update that the stop of the Service ends SHALL count under `stopped`, and not under `error`.

#### Scenario: A row that succeeds
- **WHEN** `NO_MODEL_ROWS` runs the row `metrics` for `example/app` and the row succeeds
- **THEN** the job counter for `repo` `example/app`, `lane` `metrics`, `row` `metrics` and `result` `success` grows by 1

#### Scenario: Two rows of one batch
- **WHEN** one round of `NO_MODEL_ROWS` runs the rows `metrics` and `implement`, and both fail
- **THEN** the job counter for each row with `result` `error` grows by 1, and no series counts the batch

#### Scenario: A row that the stop of the Service ends
- **WHEN** the stop of the Service ends the row `implement` of `NO_MODEL_ROWS`
- **THEN** the job counter of that row with `result` `stopped` grows by 1, and the counter with `result` `error` does not change

### Requirement: The job failure alert reads each row
`RoadmapServiceJobsFailing` SHALL group and join on `repo`, `lane` and `row`, so that a success of another row of the lane does not hide a row whose jobs all failed.

#### Scenario: A row fails while another row of its lane succeeds
- **WHEN** `promtool test rules` evaluates a `metrics` lane whose row `implement` fails each round and whose row `metrics` succeeds
- **THEN** `RoadmapServiceJobsFailing` fires with the labels `repo`, `lane` `metrics` and `row` `implement`

### Requirement: A query gives the true total over a pod change
A query of `sum(increase(devops_cli_service_implement_failures_total[1h]))` SHALL give the counts of all pods in the window, including the counts of a pod that started during the window. The only difference from the counts SHALL be the extrapolation of `increase()` to the window edges.

#### Scenario: A new pod adds its counts
- **WHEN** `promtool test rules` evaluates the failure counter of a pod that counted 3 and of a new pod that counted 2 after a zero sample at its start
- **THEN** the sum of `increase()` over the window is the 5 counts plus the extrapolation to the window edges, about 5.03

### Requirement: The devops-cli dashboard charts the series of the Service
The dashboard `k8s/devops/dashboards/devops-cli.json` SHALL have the row "Roadmap Service". The panels of the row SHALL read each `devops_cli_service_*` series that `src/devops_cli/config/constants.py` names.

#### Scenario: Each series has a panel
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** each `CONST_SERVICE_METRIC_*` series is in a query of the row

#### Scenario: The budget panel shows the spend beside the limit
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` validates panel "Service GitHub Budget"
- **THEN** it has one query for `devops_cli_service_budget_spent_requests` and one for `devops_cli_service_budget_limit_requests`

### Requirement: A status read fails its own row
The `NO_MODEL_ROWS` due-table group SHALL read the GitHub status page in the row `github_status` and the Cloudflare status page in the row `cloudflare_status`. The row `metrics` SHALL read the project metrics only. A row SHALL catch no error of its read, and each row SHALL have its own entry in `schedule.json`, in the record of failed rounds and in the label `row`. A failed read SHALL NOT change the result, the stamp or the suspension of another row.

#### Scenario: One status read fails
- **WHEN** the GitHub status page does not answer and the Cloudflare status page answers in the same round
- **THEN** the job counter of the row `github_status` with `result` `error` grows by 1, the rows `metrics` and `cloudflare_status` count `success` and write their stamp to `schedule.json`, and `github_status` writes none

#### Scenario: A status page answers with text that is no status
- **WHEN** the Cloudflare status page answers with a body that is no JSON
- **THEN** the row `cloudflare_status` ends with a `ServiceStatusError` and no other row fails

#### Scenario: A status read fails the limit of rounds
- **WHEN** the Cloudflare status page does not answer in `service.max_failed_rounds` rounds in a row on the same input
- **THEN** the record of failed rounds holds one entry, for `cloudflare_status`, the gauge `devops_cli_service_job_suspended` is 1 for that row only, and a restart loads the entry

#### Scenario: The metrics row fails to collect
- **WHEN** the collection of the project metrics raises
- **THEN** the row `metrics` ends with that error and reads no status page

### Requirement: Count a closed roadmap item
The webhook router SHALL add 1 to `devops_cli_service_roadmap_items_closed_total` with the labels `repo` and `reason` for an `issues` `closed` delivery of an issue that holds a `priority/*` label.

#### Scenario: A roadmap item closes as completed
- **WHEN** a signed `issues` `closed` delivery carries an issue with the label `priority/p1-high` and `state_reason` `completed`
- **THEN** the counter has the value 1 with the `repo` of that repository and the `reason` `completed`

### Requirement: Skip a closed candidate
The router MUST NOT count a closed issue that holds no `priority/*` label.

#### Scenario: A candidate closes
- **WHEN** a signed `issues` `closed` delivery carries an issue whose labels hold no `priority/` prefix
- **THEN** no sample of `devops_cli_service_roadmap_items_closed_total` changes

### Requirement: Prime the counter at zero
The router SHALL create `devops_cli_service_roadmap_items_closed_total` at 0 for each managed repository and each reason when it builds its routes.

#### Scenario: The router starts for two repositories
- **WHEN** the webhook router is created for the managed repositories `o/a` and `o/b`
- **THEN** the counter has a 0 sample for each of `completed`, `not_planned`, `duplicate` and `unknown` on each repository

### Requirement: Count a delivery once
The router MUST count each delivery id at most once in its process.

#### Scenario: A delivery repeats
- **WHEN** the same `issues` `closed` delivery id reaches the router twice
- **THEN** the counter with that repository and reason is 1

### Requirement: Count a close with no reason
The router SHALL use the reason `unknown` when a closed roadmap item carries no `state_reason` or a value other than `completed`, `not_planned` or `duplicate`.

#### Scenario: A roadmap item closes with a null reason
- **WHEN** a signed `issues` `closed` delivery carries an issue with the label `priority/p1-high` and `state_reason` null
- **THEN** the counter has the value 1 with the `repo` of that repository and the `reason` `unknown`

### Requirement: Count a close by the App bot
The router SHALL count a closed roadmap item whose `sender.login` is the App bot.

#### Scenario: The jobs close a roadmap item
- **WHEN** a signed `issues` `closed` delivery carries a `priority/p1-high` issue and `sender.login` equal to the App bot
- **THEN** the counter has the value 1 with the `repo` of that repository and the reason of the issue

### Requirement: Panel for closed items
The dashboard `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL chart `devops_cli_service_roadmap_items_closed_total` by `repo` and `reason` in the row "Roadmap Service".

#### Scenario: The dashboard row queries the counter
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-service-telemetry.json` runs
- **THEN** the row "Roadmap Service" includes a `short` panel querying `devops_cli_service_roadmap_items_closed_total` with `job=~"$job"`, grouped by `repo` and `reason`, with zero lint errors

### Requirement: The Service starts the implement Job counters at zero
The Service SHALL create each bounded label set of its implement pipeline counters at zero when it starts. The bounded label sets are: each repository, item class and result on `devops_cli_service_implement_jobs_total`; each repository and item class on `devops_cli_service_implement_repair_rounds_total` and `devops_cli_service_implement_tokens_total`.

#### Scenario: A new Service exposes zero counter series
- **WHEN** A Service starts with repository `owner/repo` and item classes `feat` and `fix`.
- **THEN** Each new counter exposes a zero series for each known label set before any runner Job is reported.

### Requirement: The round failure counter counts a round that fails before its rows
The Service SHALL add 1 to `devops_cli_service_round_failures_total` with the labels `repo` and `lane` each time a round of a lane or a scoped update ends with an error that is not the stop of the Service. The Service SHALL create each `repo` and `lane` label set of the counter at zero when it starts. The Service SHALL NOT count a round that the stop of the Service ends.

#### Scenario: A round that fails before its first row
- **WHEN** `NO_MODEL_ROWS` runs a round for `example/app` and the job of the round raises an error before any row runs
- **THEN** the round failure counter with `repo` `example/app` and `lane` `metrics` grows by 1, and no series of the job counter grows for that round

#### Scenario: The counter exists at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the round failure counter exists at 0 for each repository and each lane of `service.lanes`

#### Scenario: A round that the stop of the Service ends
- **WHEN** the stop of the Service ends a round of `NO_MODEL_ROWS`
- **THEN** the round failure counter does not change

### Requirement: The rounds failing alert fires when a lane fails before any row runs
`RoadmapServiceRoundsFailing` SHALL fire when a repository and a lane have round failures in the last hour, and no job of that lane and repository counted in the same hour. Its `for` SHALL be 30 minutes.

#### Scenario: Rounds fail and no row of the lane runs
- **WHEN** `promtool test rules` evaluates a lane of `example/app` whose round failure counter grows and whose job counter does not grow
- **THEN** `RoadmapServiceRoundsFailing` fires with the labels `repo` `example/app` and `lane` `metrics`

#### Scenario: A row of the lane runs while the rounds fail
- **WHEN** `promtool test rules` evaluates a lane whose round failure counter grows and whose row `metrics` succeeds in the same hour
- **THEN** `RoadmapServiceRoundsFailing` does not fire

### Requirement: The Service serves its counters on a port of its own
`devops serve --service` SHALL serve the registry of `GLOBAL_METRICS` from a prometheus-client server on its `--host` and `CONST_SERVICE_METRICS_PORT`, which runs until the process exits, with the process, garbage collector and platform series of prometheus-client. `create_service_app` with no metrics port SHALL start no metrics server.

#### Scenario: The metrics server starts with the Service
- **WHEN** a test enters the lifespan of `create_service_app(metrics_host="127.0.0.1", metrics_port=8001)` with an in-memory `start_metrics`
- **THEN** the fake records host `127.0.0.1`, port 8001 and the registry of `GLOBAL_METRICS`

#### Scenario: No metrics server by default
- **WHEN** a test enters the lifespan of `create_service_app()` with an in-memory `start_metrics`
- **THEN** the fake records no call

#### Scenario: The serve command passes the metrics port
- **WHEN** `devops serve --service --host ::1` runs with a fake server starter
- **THEN** the factory of the Service gets `metrics_host` `::1` and `metrics_port` `CONST_SERVICE_METRICS_PORT`, and the dry run lists the bind of that port

#### Scenario: The real start serves the registry
- **WHEN** `start_metrics_server` serves `GLOBAL_METRICS` on a loopback port that the test process binds
- **THEN** a GET of `/metrics` on that port answers 200 with the counters of the registry

#### Scenario: The real start serves the process, garbage collector and platform series
- **WHEN** `start_metrics_server` serves a registry on a loopback port that the test process binds
- **THEN** a GET of `/metrics` on that port holds `process_open_fds`, `python_gc_collections_total` and `python_info`

### Requirement: The Service waits one scrape interval after the drain
With a metrics port, the stop of the Service SHALL wait `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after the drain and before the process exits, and SHALL NOT stop the metrics server. With no metrics port, the stop SHALL NOT wait.

#### Scenario: The stop waits one scrape interval
- **WHEN** a Service with a metrics port stops and its drain ends at once
- **THEN** its sleep records `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after each worker thread ended, and the metrics server is not stopped before or after the wait

#### Scenario: No wait with no metrics port
- **WHEN** a Service with no metrics port stops
- **THEN** its sleep records no wait

#### Scenario: A rollout during a round
- **WHEN** a rollout of the Service starts while a round of the `implement` row runs, and a person compares the reports of that round in Loki with `sum by (pod) (devops_cli_service_implement_jobs_total)` of the old pod
- **THEN** the counter of the old pod counts each report of that round

### Requirement: Prometheus scrapes the Service on its metrics port
The Service pod SHALL carry the annotation `prometheus.io/port` with the value of `CONST_SERVICE_METRICS_PORT` and a container port `metrics` on that port. The NetworkPolicy of the pod SHALL admit that port, and not port 8000, from namespace `monitoring`.

#### Scenario: The manifests of the scrape
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the check passes with the annotation `prometheus.io/port: "8001"`, the container port `metrics` and the ingress rule for TCP 8001 from `monitoring`

### Requirement: The Service starts the identity refusal counter at zero
The Service SHALL create the child of `devops_cli_service_identity_refused_total` at zero for the identity of its configured GitHub App when it starts.

#### Scenario: The identity refusal counter exists at zero after start
- **WHEN** the Service starts with the App identity `bot-account[bot]`
- **THEN** `devops_cli_service_identity_refused_total` exists at 0 with the label `identity="bot-account[bot]"`

### Requirement: The job counter carries the failure class of an error
The counter `devops_cli_service_jobs_total` SHALL carry the label `class`. A job that ended in error SHALL count the value of its failure class, as `CLASS_BY_EXCEPTION` gives it for a `DevOpsCLIError`, and `ci_infra` for any other exception. A success, a stop and a hold SHALL count `none`. The Service SHALL start each label set that these rules give at zero.

#### Scenario: Network failure of a row
- **WHEN** The test `test_a_row_counts_its_severity_beside_its_result` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `GitNetworkError`
- **THEN** the row counts one job with result `error`, severity `handled_error` and class `network`

#### Scenario: Seeded label sets
- **WHEN** The test `test_jobs_total_carries_row_label` in `tests/telemetry/test_service_counter_series.py` reads the series at start
- **THEN** each label set holds `class`, and a success holds `none`

### Requirement: The self-deliveries alert reads a counter that starts at zero with increase
The alert `RoadmapServiceSelfDeliveriesHigh` SHALL read its counter with `increase()` and no `offset` term, because the Service starts each label set at zero.

#### Scenario: A self-delivery burst on a new pod
- **WHEN** `promtool test rules` evaluates the self-delivery series of a pod that starts at 0 with 5 self deliveries for each write for 120 minutes
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires after 30 minutes
