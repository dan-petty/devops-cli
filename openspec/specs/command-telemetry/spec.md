# command-telemetry Specification

## Purpose
The telemetry that a devops command sends: the command spans with their attributes and events, and the command counter `devops_cli_command_total`.

## Requirements

### Requirement: A usage error records its class and exit code and no message
When a devops command stops on a usage error of Typer, the command span SHALL record the class of the error in `error.type` and the exit code in `cli.exit_code`. No exported span attribute, span event, span status or resource attribute SHALL hold the message of the error.

#### Scenario: An unexpected extra argument
- **WHEN** a person runs `devops config set <key> <value> <extra>`
- **THEN** the command span records the `error.type` `UsageError` and the `cli.exit_code` `2`
- **AND** no exported payload holds `<extra>`

#### Scenario: A command raises a bad parameter
- **WHEN** a person runs `devops ai gateway tune --concurrency <value>` with a value that is not a list of integers
- **THEN** the command span records the `error.type` `BadParameter` and the `cli.exit_code` `2`
- **AND** no exported payload holds `<value>`

### Requirement: A usage error counts with the status usage

`devops_cli_command_total` SHALL count a command that stops on a usage error of Typer one time, with the status `usage`.

#### Scenario: An unexpected extra argument is counted

- **WHEN** a person runs `devops config set <key> <value> <extra>`
- **THEN** `devops_cli_command_total` has one point with the `command` `config` and the `status` `usage`

### Requirement: A usage error shows the error box of Typer
A command that stops on a usage error SHALL show the error box of Typer with the message of the error, and SHALL exit with the exit code of the error.

#### Scenario: The person sees the error
- **WHEN** a person runs `devops config set <key> <value> <extra>`
- **THEN** the output shows the error box of Typer with `Got unexpected extra argument`
- **AND** the command exits with the code `2`

### Requirement: A command span holds no process.command_line
Each command span SHALL hold the name of its command in `cli.command`, and SHALL hold no `process.command_line`. The span of the command that runs SHALL hold its command path in `cli.command_path`.

#### Scenario: A person runs a command of a command group
- **WHEN** a person runs `devops <group> set <key> <value>` with telemetry export on
- **THEN** the span `cli.<group>` holds the `cli.command` `<group>`, and the span `cli.set` holds the `cli.command` `set` and the `cli.command_path` `devops <group> set`
- **AND** neither span holds `process.command_line`

### Requirement: The profile span names the profiled command and holds no argument value
The `telemetry.profile` span of `devops telemetry profile` SHALL hold the command path of the profiled command in `cli.command_path` and the number of its words that are not command names in `cli.args_count`. The span SHALL hold no `command.line` and no argument value, also while `telemetry.capture_command_args` is on. While the setting is on, the subprocess span under the profile span SHALL hold the arguments of the profiled command in `process.command_args`.

#### Scenario: A credential in the profiled command line
- **WHEN** a person runs `devops telemetry profile "devops config set cloudflare.tunnel_token <credential>"` with telemetry export on and the default settings
- **THEN** the `telemetry.profile` span holds `cli.command_path` `devops config set` and `cli.args_count` 2
- **AND** the span holds no `command.line`
- **AND** no exported payload holds the credential

#### Scenario: The person turns on the arguments
- **WHEN** `telemetry.capture_command_args` is true and a person profiles the same command line
- **THEN** the `telemetry.profile` span holds no argument value
- **AND** the subprocess span under the profile span holds the arguments of the profiled command in `process.command_args`

### Requirement: Warning and error logs are exported via OTLP with trace correlation
When telemetry is enabled, log records of level WARNING and above, and the INFO records of the loggers `devops_cli.roadmap.job_result`, `devops_cli.command_result`, `devops_cli.usage` and `devops_cli.k8s.configmap`, SHALL be exported to the collector's `/v1/logs` endpoint carrying the active `trace_id` and `span_id`. The INFO records of each other logger SHALL NOT be exported. No exported log payload SHALL contain prompt or reply text.

#### Scenario: A warning is logged during command execution
- **WHEN** a command executes an active trace span and emits a warning log
- **THEN** the log record is exported to `/v1/logs` with `severityText` `WARN`
- **AND** the log record carries the active `traceId` and `spanId`
- **AND** the payload contains no prompt or reply preview text

#### Scenario: A failed command logs an error with trace context
- **WHEN** a command fails with an unhandled exception
- **THEN** an error log is exported to `/v1/logs` with `severityText` `ERROR`
- **AND** the log record carries the active `traceId` and `spanId`

#### Scenario: The record of a reported failure is exported at INFO
- **WHEN** a delegated command reports its own failure and exits with a non-zero code
- **THEN** its record on the logger `devops_cli.command_result` is exported to `/v1/logs` with `severityText` `INFO`
- **AND** the log record carries the `traceId` of the command span

#### Scenario: A usage error is an INFO event
- **WHEN** a person runs `devops gh prr list` *(example)*
- **THEN** the export holds one `cli_usage_error` record with `severityText` `INFO`

### Requirement: devops-cli dashboard includes an error stream panel
The `k8s/devops/dashboards/devops-cli.json` dashboard SHALL include a logs panel that shows the log records of `devops-cli` in Loki at the levels error, critical and fatal, and no warnings.

#### Scenario: Error stream panel is present in the dashboard
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** one panel of type `logs` has the title "Errors: error logs of devops-cli"
- **AND** the panel targets the `loki` datasource with the query `{service_name="devops-cli"} | detected_level=~"error|critical|fatal"`

### Requirement: A command that reports its own failure counts once and records its exit code

When a delegated devops command reports its own failure and exits with a non-zero code, and the exit is no verdict exit and no usage error, `devops_cli_command_total` SHALL count the command one time with the status `error`. The command span SHALL record that code in `cli.exit_code` and the status `error` in `cli.status`. `devops` SHALL exit with that code and SHALL log one record of level INFO with no traceback for the exit.

#### Scenario: A command prints its error and exits 2

- **WHEN** a delegated command prints its error and exits with the code 2, with no verdict exit
- **THEN** `devops_cli_command_total` has one point with the `command` of the command and the `status` `error`
- **AND** the command span records the `cli.exit_code` `2` and the `cli.status` `error`
- **AND** `devops` exits with the code 2, and logs one INFO record with no traceback for the exit

#### Scenario: A command ends with a verdict exit

- **WHEN** a delegated command ends with a verdict exit with the code 2
- **THEN** `devops_cli_command_total` has one point with the `command` of the command and the `status` `verdict`
- **AND** the command span records the `cli.exit_code` `2` and the `cli.status` `verdict`
- **AND** `devops` exits with the code 2

### Requirement: The sub-command histogram names the command group and the sub-command

`devops_cli_subcommand_duration_seconds` SHALL hold the command group in the label `command`, the command path below `devops` in the label `sub_command`, `ok`, `verdict`, `usage` or `error` in the label `status`, and the caller in the label `caller`. A command with no command group above it SHALL name itself in `command` and `sub_command`.

#### Scenario: A sub-command of a command group

- **WHEN** a person runs `devops <group> set <key> <value>` with telemetry export on
- **THEN** `devops_cli_subcommand_duration_seconds` has one point with the `command` `<group>`, the `sub_command` `<group> set`, the `status` `ok` and the `caller` `person`

#### Scenario: A command with no group

- **WHEN** a command `alone` runs with no command group above it
- **THEN** `devops_cli_subcommand_duration_seconds` has one point with the `command` `alone` and the `sub_command` `alone`

### Requirement: A span starts without VCS attributes when the working directory is gone
The telemetry client SHALL start a span, with no `vcs.*` attribute and no exception, when the working directory of the process no longer exists. When the working directory exists and lies inside a git repository, the Resource of the span SHALL hold the branch of that repository in `vcs.ref.name` and the revision in `vcs.revision_id`, and the tracer SHALL add no `vcs.ref.name` or `vcs.revision_id` to the span.

#### Scenario: The working directory was removed
- **WHEN** the working directory of the process is removed and a client starts a span
- **THEN** the span starts, and neither the span nor its Resource holds a `vcs.*` attribute

#### Scenario: The working directory is inside a git repository
- **WHEN** the working directory holds a `.git` directory whose `HEAD` names a branch and whose branch file holds a revision, and a client starts a span
- **THEN** the Resource holds that branch in `vcs.ref.name` and that revision in `vcs.revision_id`, and the tracer adds no `vcs.ref.name` or `vcs.revision_id` to the span

### Requirement: The devops-cli dashboard filters by job
The dashboard `k8s/devops/dashboards/devops-cli.json` SHALL have the multi-value query variable `job`, with All, as its first variable. It SHALL read its values with `label_values({__name__=~"devops_cli_command_total|devops_cli_github_requests_total"}, job)`. Each Prometheus query of the dashboard SHALL filter each `devops_cli_*` series with the matcher `job=~"$job"` first in its selector.

#### Scenario: The job variable is a query
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the first variable is `job`, a query variable of the Prometheus datasource with Multi-value and All, and it holds no fixed options

#### Scenario: The job variable reads a series that the Service sends as it works
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` validates the `job` variable
- **THEN** its selector holds `devops_cli_command_total` and `devops_cli_github_requests_total`

#### Scenario: Each query filters by job
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` validates the dashboard queries
- **THEN** each `devops_cli_*` series in the query has a selector that starts with `job=~"$job"`

### Requirement: A devops-cli pod names its cluster and its namespace
Each devops-cli container in the render of `k8s/devops` SHALL set `K8S_CONTEXT` to one cluster name, the same in each container, and `POD_NAMESPACE` to the namespace of its object. The tracer SHALL put the value of `K8S_CONTEXT` in the resource attribute `k8s.cluster.name` and the value of `POD_NAMESPACE` in the span attribute `k8s.namespace.name`.

#### Scenario: The manifests are rendered
- **WHEN** `kubectl kustomize k8s/devops` renders the Deployments, the CronJobs and the WorkflowTemplates
- **THEN** each devops-cli container sets `K8S_CONTEXT` to the same cluster name, and `POD_NAMESPACE` from the Downward API, or as the plain value `devops` in the runner template

#### Scenario: A pod starts a span
- **WHEN** `K8S_CONTEXT` and `POD_NAMESPACE` are set and a span starts
- **THEN** the resource holds `k8s.cluster.name` with the value of `K8S_CONTEXT`, and the span holds `k8s.namespace.name` with the value of `POD_NAMESPACE`

### Requirement: Each usage error leaves one record of its kind and names
The root group of the CLI SHALL record each usage error, also of a help query, a dry run and an MCP tool call, as one line of `usage-errors.jsonl` under the user data root, one `cli_usage_error` log record and one point of `devops_cli_usage_error_total`. The record SHALL hold the kind, the command path below `devops`, the typed name, Click's suggestion, the caller, the agent tool and the version.

#### Scenario: An unknown command word
- **WHEN** a person runs `devops gh prr list` *(example)*
- **THEN** the ledger has one line with the kind `unknown_command`, the command path `gh`, the name `prr` and the suggestion `pr`

#### Scenario: An unknown option
- **WHEN** a person runs `devops pr view 1 --repoo` *(example)*
- **THEN** the ledger has one line with the kind `unknown_option`, the command path `pr view`, the name `--repoo` and the suggestion `--repo`

#### Scenario: A help query and a dry run
- **WHEN** a person runs `devops gh prr --help` *(example)* or `devops --dry-run gh prr list` *(example)*
- **THEN** the ledger has one line with the kind `unknown_command`

#### Scenario: An MCP tool call
- **WHEN** the MCP dispatcher runs `devops gh prr list` *(example)*
- **THEN** the ledger line has the caller `mcp`

### Requirement: A usage-error record holds no argument value
A usage-error record SHALL hold names only. A word that is not in the form of a CLI name SHALL be recorded as `<value>`. No ledger line, log record or counter label SHALL hold the message of the error, an argument value or the command line. The counter SHALL have the labels `kind`, `command_path` and `caller` only.

#### Scenario: A token in the place of a command word
- **WHEN** a person runs `devops gh <token> list`
- **THEN** the ledger line has the name `<value>`
- **AND** no ledger line, log record or counter label holds the token

#### Scenario: A value of an option that is not a number
- **WHEN** a person runs `devops pr list --limit <value>`
- **THEN** the ledger line has the kind `bad_value` and the name `limit`
- **AND** no sink holds `<value>`

### Requirement: The record does not change the error that the caller sees
A command that stops on a usage error SHALL show the same error box of Typer and exit with code 2, with no text of the record. When the ledger cannot be written, the command SHALL show one warning and still exit with code 2. The setting `telemetry.usage_ledger` set to false SHALL stop the ledger.

#### Scenario: The error box stays the same
- **WHEN** a person runs `devops gh prr list` *(example)*
- **THEN** the output is the error box of Typer that names `pr`, and the exit code is 2

#### Scenario: The ledger cannot be written
- **WHEN** the user data root is a file and a person runs `devops gh prr list` *(example)*
- **THEN** the output holds one warning about the ledger, and the exit code is 2

### Requirement: The environment names the caller of a usage error
The caller of a usage-error record SHALL be `mcp` for an MCP tool call, else `agent` when `detect_agent` finds an agent marker such as `AI_AGENT`, else `service` when `KUBERNETES_SERVICE_HOST` is set, else `ci` when `CI` or `GITHUB_ACTIONS` is set, else `person`. The agent tool SHALL come from the agent name, and the implement job SHALL set `AI_AGENT=devops-implement`. A child process SHALL record the caller of its parent, because it inherits the environment.

#### Scenario: An agent runs the command
- **WHEN** `AI_AGENT` is `claude-code_2-1-322_agent` and the command stops on a usage error
- **THEN** the ledger line has the caller `agent` and the agent tool `claude_code`

#### Scenario: A pod of the Service runs the command
- **WHEN** The test `test_the_markers_of_the_environment_name_the_caller` in `tests/telemetry/test_usage_errors.py` sets `KUBERNETES_SERVICE_HOST` and the command stops on a usage error
- **THEN** the ledger line has the caller `service`

#### Scenario: A person runs the command
- **WHEN** no agent, cluster, CI or MCP marker is set
- **THEN** the ledger line has the caller `person` and no agent tool

### Requirement: The devops-cli dashboard lists each sub-command of its series in one table
The `command` variable of `k8s/devops/dashboards/devops-cli.json` SHALL read its values with `label_values(devops_cli_command_total{job=~"$job"}, command)`. The multi-value variable `sub_command`, with All, SHALL read its values with `label_values(devops_cli_subcommand_duration_seconds{job=~"$job",command=~"$command"}, sub_command)`. The row "Sub-commands" SHALL hold one table and no panel that repeats.

#### Scenario: The variables are queries
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** `command` and `sub_command` are query variables of the Prometheus datasource with Multi-value and All, and hold no fixed options

#### Scenario: The sub-command row is one table
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the row "Sub-commands" holds one panel of type `table` with no repeat
- **AND** each query of the table is instant and filters `devops_cli_subcommand_duration_seconds` by `$job`, `$command` and `$sub_command`

### Requirement: The metric Resource holds only stable attributes
The metric Resource SHALL hold only service.name, service.namespace, service.instance.id, os.type and the attributes under telemetry.sdk, and SHALL hold no host.name, also when OTEL_RESOURCE_ATTRIBUTES sets other keys.

#### Scenario: Two tracers with one instance send equal metric Resources
- **WHEN** Two tracers start with different platform.node() values, and OTEL_RESOURCE_ATTRIBUTES sets the same service.instance.id and the host.name and k8s.pod.name of each pod.
- **THEN** Their metric Resources are equal, and no key of a metric Resource lies outside the allowed set.

#### Scenario: A span still names its host
- **WHEN** A tracer with a host name starts a span and records a counter.
- **THEN** The span Resource holds host.name, and the metric Resource holds no host.name.

### Requirement: The metric Resource reads the configured instance
The metric Resource SHALL take `service.instance.id` from `OTEL_RESOURCE_ATTRIBUTES` when that variable sets it, and from `<host>-<pid>` (`<platform.node()>-<os.getpid()>`) when it does not.

#### Scenario: A Job pod sets one instance for its workload
- **WHEN** A tracer starts with OTEL_RESOURCE_ATTRIBUTES set to service.instance.id=devops-cli-job.
- **THEN** The metric Resource holds service.instance.id=devops-cli-job.

#### Scenario: A workstation names its host as the instance
- **WHEN** A tracer starts with no OTEL_RESOURCE_ATTRIBUTES on a host with a known name.
- **THEN** The metric Resource equals service.name, service.instance.id set to `<host>-<pid>`, os.type, telemetry.sdk.name and telemetry.sdk.language, and holds no host.name.

#### Scenario: Two CLI processes on one host receive distinct instance IDs
- **WHEN** Two tracers start on the same host with no `OTEL_RESOURCE_ATTRIBUTES` and different process IDs (`os.getpid()`).
- **THEN** Their metric Resources set `service.instance.id` to `<host>-<pid>`, which starts with `<host>-`, differs between the two processes, and holds no `host.name`.

### Requirement: Both CronJob templates name one runner instance
Both CronJob templates SHALL keep `OTEL_RESOURCE_ATTRIBUTES` set to `service.instance.id=devops-cli-job` as a fallback, and every Job created by `RunnerUnit` or `devops k8s run-job` SHALL override `OTEL_RESOURCE_ATTRIBUTES` on every container to `service.instance.id=<job-name>`.

#### Scenario: Each CronJob container names the runner instance
- **WHEN** `uv run pre-commit run kubeconform --all-files --hook-stage manual` runs.
- **THEN** Each container sets OTEL_RESOURCE_ATTRIBUTES to service.instance.id=devops-cli-job.

#### Scenario: Two runner Jobs carry distinct instance IDs across every phase container
- **WHEN** `runner_job` builds two `RunnerUnit` Jobs of the same row from a phased runner template.
- **THEN** Every phase container (`prepare`, `agent`, `publish`) sets `OTEL_RESOURCE_ATTRIBUTES` as a plain env value `service.instance.id=<job-name>`, and the two Jobs carry distinct values.

#### Scenario: Two run-job invocations carry distinct instance IDs
- **WHEN** `devops k8s run-job` creates two Jobs from `DEFAULT_TEMPLATE`.
- **THEN** Each Job's container sets `OTEL_RESOURCE_ATTRIBUTES` as a plain env value `service.instance.id=<job-name>`, and the two Jobs carry distinct values.

### Requirement: A group body sends the sub-command histogram point

A command group that runs its own body with no sub-command SHALL send one point to `devops_cli_subcommand_duration_seconds`, with the group in `command` and in `sub_command` and `ok`, `verdict`, `usage` or `error` in `status`. A run with a sub-command SHALL send one point from that sub-command, and the group body SHALL send none.

#### Scenario: A group with no sub-command

- **WHEN** `devops gh` runs its body
- **THEN** the histogram has one point with `command` `gh`, `sub_command` `gh` and `status` `ok`

#### Scenario: A group with a sub-command

- **WHEN** `devops gh api user` runs
- **THEN** the histogram has one point with `command` `gh` and `sub_command` `gh api`

#### Scenario: A group body that fails

- **WHEN** the body of `devops gh` exits 1
- **THEN** its point holds `status` `error`

### Requirement: Option errors omit help options, list small option sets, and show missing-option help
An unknown-option error SHALL exclude `--help` and `-h` from `Possible options`. When no close match remains after exclusion and the command defines at most 6 non-help options, Click's error line SHALL list every non-help option of that command. A `Missing option` error SHALL include the option's help string on the error line.

#### Scenario: Unknown option omits --help and lists small command option sets
- **WHEN** a user runs `devops gh issue view 1 --hel` *(example)* or `devops gh issue view 1 --bogus` *(example)*
- **THEN** `--help` and `-h` are absent from `Possible options`
- **AND** `--repo` appears in `Possible options` because `gh issue view` defines at most 6 options

#### Scenario: Missing option includes its help text
- **WHEN** a user runs `devops pr describe 1` *(example)* without `--summary`
- **THEN** Click's `Missing option` error line includes the help string of `--summary`

### Requirement: Usage error telemetry records whether a hint was shown
`UsageErrorRecord`, the usage ledger JSONL entry, and the `cli_usage_error` log record (`usage.hinted`) SHALL include a boolean `hinted` field that is `true` when an extra hint line matched and `false` otherwise.

#### Scenario: Telemetry records hinted status accurately
- **WHEN** `devops roadmap show 1` *(example)* fails with a hint and `devops gh prr list` *(example)* fails without an extra hint
- **THEN** the ledger record and `usage.hinted` log attribute are `true` for `roadmap show` and `false` for `gh prr`

### Requirement: Usage errors flush metric exports before exit code 2
When `record_usage_error` records a usage error to `devops_cli_usage_error_total`, the CLI SHALL flush the active tracer metrics (`flush_tracer()`) before returning control so that root-level and subcommand usage errors export `devops_cli_usage_error_total` with labels `kind`, `command_path`, and `caller` prior to exiting with code 2, without shutting down the `MeterProvider`.

#### Scenario: Root unknown command exports counter before exit without test-triggered flush
- **WHEN** the CLI executes an unknown root command (`devops prr list` *(example)*) against an OTLP fake collector
- **THEN** the command exits with code 2 and `otlp.received(OtlpSignal.METRICS)` already contains 1 point for `devops_cli_usage_error_total` with `kind="unknown_command"`, `command_path=""`, and `caller="person"` before any external `flush()` call

#### Scenario: Subsequent metrics still record after a usage error
- **WHEN** `record_usage_error` runs inside a process that subsequently emits another metric
- **THEN** the active `MeterProvider` remains open and exports the later metric normally

### Requirement: Zero sample before first increment
A devops process in a cluster pod SHALL emit a zero sample of `devops_cli_command_total` for each label set before the first count of that label set, and `prime_counter` SHALL emit a zero sample for each label set that its caller gives it before the first increment of that label set.

#### Scenario: A cluster pod counts its first command
- **WHEN** a test sets `KUBERNETES_SERVICE_HOST`, counts the command `roadmap` with the status `ok` through the command-count helper of `src/devops_cli/main.py`, and reads the points of a fake collector
- **THEN** the points of `devops_cli_command_total` hold the value 0 for the labels `command="roadmap"` and `status="ok"` before the value 1 of those labels

#### Scenario: A second used label set gets its zero sample
- **WHEN** a test sets `KUBERNETES_SERVICE_HOST`, counts the command `roadmap` with the status `ok` through the helper, then counts the command `roadmap` with the status `error` through the helper, and reads the points of the fake collector
- **THEN** the points of `devops_cli_command_total` hold four points: one value 0 before one value 1 for each of the two label sets

#### Scenario: Fake exporter sees the zero sample first
- **WHEN** a test starts a runner Job counter with two known label sets and adds the first increment to each
- **THEN** the fake exporter records a zero sample for each label set before its first increment sample

### Requirement: Zero sample carries the first increment attributes
The zero sample MUST carry the same attributes as the first increment of the counter.

#### Scenario: Attributes match between zero and first increment
- **WHEN** a test starts a runner Job counter with a known label set and adds the first increment
- **THEN** the fake exporter records the same attribute set on the zero sample and on the first increment sample

### Requirement: No zero sample for an unused label set
A devops process MUST NOT emit a zero sample of `devops_cli_command_total` for a label set that it does not count, and MUST NOT emit one outside a cluster pod.

#### Scenario: Unused label set stays absent
- **WHEN** a test starts a runner Job with no known label set for a counter
- **THEN** the fake exporter records no zero sample for that counter

#### Scenario: A command on a workstation writes no zero sample
- **WHEN** a test removes `KUBERNETES_SERVICE_HOST`, counts the command `roadmap` with the status `ok` through the helper, and reads the points of a fake collector
- **THEN** the points of `devops_cli_command_total` hold one point, with the value 1 for the labels `command="roadmap"` and `status="ok"`, and no point with the value 0

### Requirement: Cache-read counter series
The `devops_cli_ai_tokens_total` metric SHALL emit a `type="cache_read"` series from `cache_read_tokens` with the request's `row` label without modifying ledger columns.

#### Scenario: Request with cache-read input
- **WHEN** `SpendLedger.record_request` runs with `cache_read_tokens=40` for row `stage`
- **THEN** `devops_cli_ai_tokens_total` emits `40` with `type="cache_read"` and `row="stage"`, and the SQLite ledger columns stay unchanged

### Requirement: Job result line carries per-run tool counts
`log_job_result` SHALL serialize non-empty per-run tool call counts (`tool_calls={...}`) keyed by run index and tool name without tool arguments.

#### Scenario: Job result line with per-run tool counts
- **WHEN** `fix-checks`, `refine`, or `alternatives` logs a result line with tool counts across multiple runs
- **THEN** the logged result line holds compact JSON counts keyed by run index and tool name and no tool arguments

### Requirement: Agent group help is plain and complete
An agent caller SHALL get plain help from a group command with the full first paragraph of each command description and no width cut.

#### Scenario: Roadmap group help for an agent
- **WHEN** `devops roadmap -h` runs with an agent marker and no user-set `TYPER_USE_RICH`
- **THEN** the output holds no Rich box character, no command entry ends with `...`, and each command holds its full first paragraph

### Requirement: Person help stays Rich
A person caller SHALL get the Rich help form when `TYPER_USE_RICH` is unset.

#### Scenario: Roadmap group help for a person
- **WHEN** `devops roadmap -h` runs with no agent marker and no user-set `TYPER_USE_RICH`
- **THEN** the output holds a Rich box character

### Requirement: User Rich setting wins
A user-set `TYPER_USE_RICH` value MUST override the agent default.

#### Scenario: Agent caller sets Rich on
- **WHEN** `devops roadmap -h` runs with an agent marker and `TYPER_USE_RICH=1`
- **THEN** the output holds a Rich box character

### Requirement: Help requests are counted
A help request of a leaf command SHALL increment `devops_cli_help_requests_total` by 1 with `command_path` and `caller` labels. The help of a group, also a group with no command, SHALL NOT increment it, so that group help starts with no telemetry (#5450).

#### Scenario: Leaf help request from an agent
- **WHEN** `devops pr create -h` runs with an agent marker
- **THEN** `devops_cli_help_requests_total` increases by 1 with `command_path` `pr create` and `caller` `agent`

#### Scenario: Group help from an agent
- **WHEN** `devops gh -h` runs with an agent marker
- **THEN** `devops_cli_help_requests_total` has no new point

### Requirement: Plain usage-error parsers accept plain text
Parsers of Click/Typer error output SHALL extract trailing hints from plain Click error text without a Rich box.

#### Scenario: Usage hint test helper parses a plain error
- **WHEN** `_hint_after_box` receives plain Click error output from `devops roadmap list` *(example)*
- **THEN** it returns the `Did you mean:` hint text without a Rich box present

### Requirement: A failed command leaves one record that names its command path
When a delegated devops command ends with a non-zero exit code, `devops` SHALL log one record on the logger `devops_cli.command_result`. The record SHALL hold the command group in `cli.command`, the Click command path of the last command that started in `cli.command_path` (`devops <group>` when none started), the exit code in `cli.exit_code` and `error.type`. It SHALL carry the trace id of the command span and SHALL hold no argument value.

#### Scenario: A pass-through of gh fails
- **WHEN** `devops gh issue view 999999999` runs and `gh` exits with the code 1
- **THEN** one INFO record holds the `cli.command` `gh`, the `cli.command_path` `devops gh issue view`, the `cli.exit_code` `1` and the `error.type` `_OTHER`
- **AND** the record carries the `traceId` of the span `cli.gh`
- **AND** no exported record holds `999999999`

#### Scenario: A command succeeds or stops on a usage error
- **WHEN** a command ends with the exit code 0, or stops on a usage error with the exit code 2
- **THEN** no record on the logger `devops_cli.command_result` is exported

### Requirement: The record of a failed command names the class of its error
`error.type` of the record of a failed command SHALL be the class name of the error that ended the command. For an exit that the command raised from an error or while it handled an error, it SHALL be the class name of that error. For an exit with no such error, it SHALL be `_OTHER`.

#### Scenario: A domain error ends a command
- **WHEN** a command raises a `DevOpsCLIError` subclass with the exit code 7
- **THEN** one INFO record holds the `cli.exit_code` `7` and the name of that subclass in `error.type`
- **AND** no exported record holds the value of the argument of the command

#### Scenario: A command exits after it handles an error
- **WHEN** a command of a nested group handles a `TimeoutError` and raises `typer.Exit(3)` from it
- **THEN** one INFO record holds the command path with the group, the nested group and the command, the `cli.exit_code` `3` and the `error.type` `TimeoutError`

#### Scenario: A command calls sys.exit after it handles an error
- **WHEN** a command handles a `ValueError` and calls `sys.exit(4)`
- **THEN** one INFO record holds the `cli.exit_code` `4` and the `error.type` `ValueError`

#### Scenario: An interrupt ends a command
- **WHEN** a `KeyboardInterrupt` (Ctrl-C) ends a command
- **THEN** one INFO record holds the `cli.exit_code` `130` and the `error.type` `KeyboardInterrupt`

### Requirement: The level of the record of a failed command shows who must act
The record of a failed command SHALL have the level INFO when the command reported its own failure, because its caller has the error and the exit code. It SHALL have the level ERROR, with the traceback of the error, when an exception that no command handled ended the command.

#### Scenario: An exception that no command handles
- **WHEN** a command raises a `ValueError` that no code handles
- **THEN** one ERROR record holds the `cli.exit_code` `1`, the `error.type` `ValueError` and the traceback of the error

### Requirement: A pool worker and a helper thread keep the trace context
A span that a pool worker or a helper thread of `src/devops_cli` opens SHALL be a child of the span that was current on the thread that started the work. A pool SHALL be a `ContextPropagatingThreadPoolExecutor`, and a thread SHALL pass `context=`. A plain `ThreadPoolExecutor` SHALL fail the Ruff rule `TID251`, unless its line carries `# noqa: TID251`.

#### Scenario: A fleet sync target under the fleet span
- **WHEN** `sync_fleet` syncs two clusters in its pool
- **THEN** each `argo.fleet.sync_target` span has the span id and the trace id of the `argo.fleet.sync` span as parent

#### Scenario: A domain lookup in a batch
- **WHEN** `CloudflareRadarClient.check_domains_batch` looks up an uncached domain in a pool worker
- **THEN** the `threat_intel.lookup.cloudflare` span is a child of the `threat_intel.lookup.cloudflare_batch` span

#### Scenario: The Ollama prewarm thread
- **WHEN** a span opens in the `on_complete` callback of a non-blocking prewarm that a span started
- **THEN** the span is a child of the span that started the prewarm

#### Scenario: The log stream reader
- **WHEN** the source of `LogPane.start_stream` opens a span on the reader thread
- **THEN** the span has no parent, even when a span called `start_stream`, so each poll is its own trace

#### Scenario: A thread with no context argument
- **WHEN** a thread that has no `context=` argument opens a span on this build
- **THEN** the span has no parent, because `sys.flags.thread_inherit_context` is 0

### Requirement: A span holds no Resource value
A span of `trace_span` SHALL hold no attribute that the Resource holds with the same value, such as `process.pid`, `k8s.cluster.name`, `vcs.ref.name` and `vcs.revision_id`.

#### Scenario: A span starts in a pod with Resource values
- **WHEN** `K8S_CONTEXT` and `POD_NAMESPACE` are set, the working directory is inside a git repository, and `trace_span` exports one span to the `FakeCollector`
- **THEN** no span attribute has the key and the value of a Resource attribute
- **AND** the span holds no `vcs.branch`, `vcs.commit`, `k8s.context` or `k8s.namespace`, and holds `k8s.namespace.name` with the value of `POD_NAMESPACE`

### Requirement: A span holds one name for each value
A span SHALL hold each value under its OpenTelemetry semantic convention name only. The tracer SHALL move a legacy name in the attributes that a span starts with, such as `vcs.branch`, `git.branch`, `k8s.context` or `k8s.namespace`, to that name, and SHALL keep a value that the caller gives under that name.

#### Scenario: A caller gives legacy names
- **WHEN** a span starts with the attributes `git.branch`, `k8s.pod` and `argo.app`
- **THEN** the exported span holds the values in `vcs.ref.name`, `k8s.pod.name` and `argo.application.name`, and holds no legacy name

### Requirement: Code gives the semantic convention name to a span that started
A caller of `SpanHandle.set_attribute` or `SpanHandle.set_attributes` SHALL give the semantic convention name, because the tracer cannot remove a name from a span that started.

#### Scenario: The span of a request to the REST app
- **WHEN** the app of `create_app` in `devops_cli.server.app` answers `GET /health` and its span goes to the `FakeCollector`
- **THEN** the span `HTTP GET /health` holds `http.response.status_code` 200 and no `http.status_code`

### Requirement: The span of a failed command names the error that its exit wraps
When a command ends with an exit (`typer.Exit` or `SystemExit`) that it raised from an error or while it handled an error, the span of the command SHALL hold the class of that error in `error.type` and its masked message in `error.message`. The span of its command group SHALL hold the same `error.type`. No exported span SHALL hold a token of the message.

#### Scenario: An exit from an error whose message holds a token
- **WHEN** a command of the group `stub` raises `typer.Exit(1)` from a `ValueError` whose message holds a GitHub token
- **THEN** the span `cli.leak` holds the `error.type` `ValueError`, and the message with the masked token in `error.message` and the status description
- **AND** the attributes of the span `cli.leak` hold no `cli.error`
- **AND** the span `cli.stub` holds the `error.type` `ValueError`, and no exported span holds the token

### Requirement: The span of an exit with no error holds no message
When a command ends with an exit that wraps no error, the spans of the command and of its command group SHALL hold the `error.type` `_OTHER`, and no `error.message` or `cli.error`.

#### Scenario: An exit with no error
- **WHEN** a command of the group `stub` prints its cause and raises `typer.Exit(1)` with no error
- **THEN** the spans `cli.bare` and `cli.stub` hold the `error.type` `_OTHER`, and no `error.message` or `cli.error`

### Requirement: Deleted roadmap plan commands print a by-design hint
`src/devops_cli/core/usage_hints.yaml` SHALL hold a `by_design` row on `command_path: roadmap` for each of `typed: plan-check`, `typed: plan-recheck` and `typed: check-plan`. Each row SHALL say that the command was removed (#8364) and that a plan passes when `devops openspec validate <change> --strict` passes.

#### Scenario: Each deleted roadmap plan command prints its hint
- **WHEN** a test runs `devops roadmap plan-check` *(example)*, `devops roadmap plan-recheck` *(example)* and `devops roadmap check-plan` *(example)*
- **THEN** each run exits 2 and prints the hint that names `devops openspec validate <change> --strict`

### Requirement: Prometheus output flags print an other-name hint
`src/devops_cli/core/usage_hints.yaml` SHALL hold an `other_name` row on `command_path: prometheus query` and on `command_path: prometheus query-range` for each of `typed: -o` and `typed: --output`. Each row SHALL name `-f json` or `--json`.

#### Scenario: Each Prometheus output flag prints its hint
- **WHEN** a test runs `devops prometheus query up -o json` *(example)* and `devops prometheus query-range up --output json` *(example)*
- **THEN** each run exits 2 and prints the hint that names `-f json` or `--json`

### Requirement: A SIGTERM that ends the process counts the command in flight once

When SIGTERM ends the process with the default action and a command is in flight, the CLI SHALL export one `devops_cli_command_total` point and one `devops_cli_command_duration_seconds` point for that command. The CLI SHALL export both before the process stops. When the handler counts the exit, the total point SHALL have `status="terminated"`.

A command whose exit that handler recorded, or that counted its own exit before that handler ran, SHALL add no second count.

#### Scenario: The streamable HTTP MCP server

- **WHEN** a `devops mcp serve --transport streamable-http` process that is not PID 1 answers `/healthz` and then receives SIGTERM
- **THEN** the collector that the process exports to holds `devops_cli_command_total` with `command="mcp"` and `status="terminated"`, and one `devops_cli_command_duration_seconds` point for `mcp`

#### Scenario: The Service serve path

- **WHEN** the `UvicornStarter` path of `devops serve` runs in a process that is not PID 1, answers `/healthz` and then receives SIGTERM
- **THEN** the collector holds `devops_cli_command_total` with `command="serve"` and `status="terminated"`

#### Scenario: The stdio MCP server that uvicorn does not run

- **WHEN** SIGTERM ends a `devops mcp serve --transport stdio` process
- **THEN** the collector holds exactly one `devops_cli_command_total` point, with `command="mcp"` and `status="terminated"`

#### Scenario: The handler takes the record before the command returns

- **WHEN** the handler runs with the default action while a command is in flight, and that command then returns 0
- **THEN** the collector holds exactly one `devops_cli_command_total` point for that command, with `status="terminated"`
- **AND** the collector holds no point for that command with `status="ok"`

#### Scenario: The command counted its exit before the handler runs

- **WHEN** a command counts its own exit, and the handler then runs with the default action before the command clears its record
- **THEN** the collector holds exactly one `devops_cli_command_total` point for that command, with the status of that exit, and one `devops_cli_command_duration_seconds` observation for it
- **AND** the collector holds the span `cli.<command>` with `cli.status` set to `terminated`

### Requirement: A handler that is not the default action records no terminated exit

Where the handler before SIGTERM is a Python callable or `SIG_IGN`, the CLI SHALL export no `status="terminated"` point. The command then returns to the code that records its own exit.

#### Scenario: A Python handler before the CLI handler

- **WHEN** SIGTERM arrives with the default action replaced by a Python callable while a command is in flight
- **THEN** the collector holds no `devops_cli_command_total` point with `status="terminated"`

#### Scenario: SIG_IGN before the CLI handler

- **WHEN** SIGTERM arrives with `SIG_IGN` as the handler before the CLI handler while a command is in flight
- **THEN** the collector holds no `devops_cli_command_total` point with `status="terminated"`

### Requirement: No command in flight records no command exit

A SIGTERM that ends the process SHALL export no `devops_cli_command_total` point when no command is in flight. An example is a process that answers a help query or a version.

#### Scenario: SIGTERM with the default action and no command in flight

- **WHEN** SIGTERM arrives with the default action and no command in flight
- **THEN** the collector holds no `devops_cli_command_total` point with any status

### Requirement: The command span ends with the status terminated

On the SIGTERM that ends the process, the CLI SHALL set `cli.status` to `terminated` on the open `cli.<command>` span and SHALL end that span. Then the span reaches the trace backend with the other spans of the process.

#### Scenario: The handler ends the open command span

- **WHEN** the handler runs with the default action while a `cli.<command>` span is open
- **THEN** the collector holds one ended span named `cli.<command>` whose `cli.status` is `terminated`

### Requirement: The telemetry page names the terminated status

The telemetry page `docs/TELEMETRY.md` SHALL name `terminated` among the status values of `devops_cli_command_total`. Its SIGTERM sentence SHALL say that the command in flight is counted with that status and that its span ends.

#### Scenario: The page is generated from its prose and its instrument descriptions

- **WHEN** `uv run devops docs generate` runs on the tree of the change
- **THEN** `git diff --exit-code docs/TELEMETRY.md` exits 0
- **AND** `grep -q terminated docs/TELEMETRY.md` exits 0

### Requirement: A verdict exit records the status verdict

A command that ends with a verdict exit SHALL record `status="verdict"` on `devops_cli_command_total` and on `devops_cli_subcommand_duration_seconds`, and `verdict` in `cli.status` of the command span. A verdict exit is the exit of a command that reports a check result, such as a blocker, a pending check, a draft or a timeout, and it is not a command error.

#### Scenario: A command raises a verdict exit

- **WHEN** a test runs a command that raises a verdict exit with code 2
- **THEN** `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` each hold one point with the `status` `verdict`

### Requirement: A plain non-zero exit records the status error

A command that ends with a non-zero exit that is not a verdict exit and not a usage error of Typer SHALL record `status="error"` on both command instruments.

#### Scenario: A command exits 1 with no verdict and no usage error

- **WHEN** a test runs a command that exits 1 with no verdict exit and no usage error
- **THEN** `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` each hold one point with the `status` `error`

### Requirement: Both command instruments carry the caller label

`devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` SHALL carry the label `caller` with the value of `usage_caller()`: `person`, `agent`, `ci` or `mcp`. The value SHALL be read once for each process.

#### Scenario: Two processes share one instance and name two callers

- **WHEN** two processes with the same `service.instance.id` record a command, one as `agent` and one as `person`
- **THEN** the two points lie in two series that differ in `caller`

### Requirement: The command total carries the version label

`devops_cli_command_total` SHALL carry the label `version` with the release of the running build. The metric Resource SHALL NOT hold `service.version`.

#### Scenario: A build of a shared instance names its version

- **WHEN** a process with `service.instance.id=devops-cli-job` records a command
- **THEN** its `devops_cli_command_total` point holds a non-empty `version`, and the metric Resource holds no `service.version`

### Requirement: The command instrument descriptions name the status values

The descriptions of `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` SHALL name `ok`, `verdict`, `usage` and `error`, and the command total SHALL also name `terminated`. `uv run devops docs generate` SHALL write those descriptions to `docs/TELEMETRY.md`.

#### Scenario: The generated page names each status

- **WHEN** `uv run devops docs generate` runs
- **THEN** `docs/TELEMETRY.md` names each status in the description of each instrument, and `git diff --exit-code docs/` exits 0

### Requirement: A SIGTERM after the claim defers the count

When SIGTERM arrives with the default action after `main.py` claims the exit of the command in flight and before both command metric points are emitted, the SIGTERM handler SHALL defer its work. `main.py` SHALL run the deferred handler after both points are emitted.

#### Scenario: The signal comes after the claim

- **WHEN** a command in flight claims its exit and SIGTERM arrives with the default action before the command emits both points
- **THEN** the collector holds exactly one `devops_cli_command_total` point with the status of the command's own exit and one `devops_cli_command_duration_seconds` observation for it
- **AND** the collector holds the span `cli.<command>` with `cli.status` set to `terminated`
- **AND** the handler stops the process after both points are exported

### Requirement: SIGTERM between the two emits waits for the second emit

When SIGTERM arrives with the default action after the first of the two command metric points is emitted and before the second, the SIGTERM handler SHALL defer its work until both points are emitted.

#### Scenario: The signal comes between the two emits

- **WHEN** SIGTERM arrives with the default action after the first command metric point is emitted and before the second
- **THEN** the collector holds exactly one `devops_cli_command_total` point and one `devops_cli_command_duration_seconds` observation for the command
- **AND** the handler stops the process only after the second point

### Requirement: SIGTERM before the claim counts the terminated command

A SIGTERM that arrives before `main.py` claims the exit of the command in flight SHALL count the command once with the status `terminated` and SHALL add one `devops_cli_command_duration_seconds` observation. The later claim SHALL add no point.

#### Scenario: The signal comes before the claim

- **WHEN** SIGTERM arrives with the default action while a command is in flight and before the command claims its exit
- **THEN** the collector holds exactly one `devops_cli_command_total` point with `status="terminated"` and one `devops_cli_command_duration_seconds` observation for the command
- **AND** the later claim adds no point

### Requirement: The deferred handler ends before a later signal

The deferral SHALL end before the deferred handler runs, so a later SIGTERM takes the normal stop path and adds no second count.

#### Scenario: The signal comes after the deferred handler

- **WHEN** SIGTERM arrives with the default action after the deferred handler ran and before `_delegate` clears the command in flight
- **THEN** the collector holds no second `devops_cli_command_total` point and no second `devops_cli_command_duration_seconds` observation for the command
- **AND** the handler takes the normal stop path

### Requirement: Check verdicts of gh pr checks pass-through and pr check-readiness exit as verdict
The pass-through path of `devops pr checks` (`--json`, `-q`, `-t`) SHALL raise `VerdictExit` with `gh`'s exit code when `gh` exits 8, exits 1 with at least one check row on stdout, or exits 1 with `no checks reported` on stderr, keeping `typer.Exit` for read failures. `devops pr check-readiness` SHALL raise `VerdictExit(1)` when any blocker is outside `READ_FAILURE_KINDS` (`CHECKS_UNREAD`, `THREADS_UNREAD`, `READINESS_UNREAD`), keeping `typer.Exit(1)` otherwise.

#### Scenario: Verdicts record status verdict and read errors stay status error
- **WHEN** `uv run pytest -n 4 tests/commands/test_pr_verdict_exits.py` runs
- **THEN** pending/failed/no-checks-reported pass-through runs and non-read-failure readiness blockers record `status="verdict"` on `devops_cli_command_total`, while auth/read failures record `status="error"`

### Requirement: A usage error prints one hint line for a known wrong command or option
When a CLI command fails with a Click usage error that matches an entry in `usage_hints.yaml`, or matches another command path by exact word or hyphen/underscore split across the command tree, the CLI SHALL print one hint line after Click's error box, run no command, and still exit with code 2.

#### Scenario: Known command synonyms suggest the real command
- **WHEN** a user runs `devops roadmap show 1` *(example)* or `devops pr show 1` *(example)*
- **THEN** the CLI exits with code 2 and prints a hint naming `devops roadmap explain <n>` or `devops pr view <n>` respectively

#### Scenario: External tool commands point to both tools
- **WHEN** a user runs `devops openspec validate` or `devops openspec list`
- **THEN** the CLI exits with code 2 and prints a hint naming the OpenSpec CLI command

#### Scenario: Interim gh flags point to devops gh api endpoints
- **WHEN** a user runs `devops gh issue view 1 --json number` or `devops pr comment 1`
- **THEN** the CLI exits with code 2 and prints the corresponding `devops gh api` command hint

#### Scenario: Cross-group lookup resolves split words without prefix matching
- **WHEN** a user runs `devops ai cost-report` *(example)*
- **THEN** the CLI prints `Did you mean: devops ai cost report` and exits with code 2
- **AND** a partial prefix such as `devops ai repo` *(example)* does not emit a cross-group hint

### Requirement: OTelTelemetryClient.flush enforces one shared monotonic deadline

`OTelTelemetryClient.flush(timeout)` SHALL measure one monotonic deadline of `timeout` seconds from its call and SHALL apply the remaining time to `_flush_lock` acquisition, library span flush, tracer provider `force_flush`, logger provider `force_flush`, and pending export future waits. When a provider `force_flush` ignores its `timeout_millis` argument, `flush(timeout)` SHALL still return at its deadline and SHALL skip later waits whose remaining budget is zero or less.

#### Scenario: Another thread holds the flush lock past timeout
- **WHEN** another thread holds `_flush_lock` for longer than `timeout` and a caller invokes `client.flush(timeout)`
- **THEN** `client.flush(timeout)` returns once the `timeout` deadline elapses without blocking unbounded on `_flush_lock`

#### Scenario: A provider force_flush ignores timeout_millis
- **WHEN** a tracer provider's `force_flush` blocks past `timeout` without honoring `timeout_millis`
- **THEN** `client.flush(timeout)` returns at its deadline
- **AND** it does not start the subsequent logger provider `force_flush` after the deadline expires

#### Scenario: Sequential flush steps share the remaining budget
- **WHEN** the tracer provider `force_flush` consumes part of `timeout` before pending export futures are awaited
- **THEN** `wait_futures` receives only the remaining monotonic budget rather than the full `timeout`

### Requirement: A counted run carries its severity
The three counters `devops_cli_command_total`, `devops_cli_roadmap_tool_calls_total` and `devops_cli_service_jobs_total` SHALL carry the label `severity`: `ok`, `warning`, `handled_error` or `unhandled_error`. The labels `status`, `outcome` and `result` SHALL NOT change. A run that logs a WARNING and does not fail SHALL be `warning`; a `DevOpsCLIError` or usage error `handled_error`; any other uncaught exception `unhandled_error`. A tool call has no `warning`.

#### Scenario: Command that logs a warning
- **WHEN** The test `test_each_command_path_records_its_severity` in `tests/telemetry/test_run_severity.py` runs a command that logs a record at WARNING and exits 0
- **THEN** the status is `ok` and the severity is `warning`

#### Scenario: Command that raises an uncaught exception
- **WHEN** The same test runs a command that raises a `RuntimeError`
- **THEN** the status is `error` and the severity is `unhandled_error`

#### Scenario: Service job that fails
- **WHEN** The test `test_a_row_counts_its_severity_beside_its_result` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `SharedStateUnavailableError`, and a row that raises a `RuntimeError`
- **THEN** the first job counts `handled_error` and the second counts `unhandled_error`, both under the result `error`
