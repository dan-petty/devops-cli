# usage-error-ranking Specification

## Purpose

Aggregates, filters, ranks, and classifies recorded CLI usage errors from local ledger backups or Loki into deterministic fix proposal candidates for `devops telemetry usage-errors`.

## Requirements

### Requirement: Usage-error report command surface
The `devops telemetry usage-errors` command SHALL accept `--since` (default `7d`), `--until` (default now), `--caller` (`agent`, `person`, `ci`, `mcp`, `all`; default `all`), `--source` (`ledger`, `loki`; default `ledger`), `--limit` (default `30`), `--dry-run`, and `--format` / `--json`.

#### Scenario: Default options on a ledger
- **WHEN** the operator runs `devops telemetry usage-errors` with no options against a user data root
- **THEN** the command reads records from the last 7 days across all callers and emits up to 30 groups ranked by count descending

### Requirement: Usage-error grouping, fields, and empty output
The command SHALL group records by `(kind, command_path, name)`, sort groups by descending count, and output `count`, `distinct_days`, `callers`, `first_date`, `last_date`, `suggestion`, `proposal_class`, and `is_proposal` for every row. When no records match or the ledger is empty or missing, table mode SHALL print one line and exit 0.

#### Scenario: Missing ledger
- **WHEN** the ledger file does not exist in the user data root
- **THEN** the command prints one informational line and exits with code 0

### Requirement: Deterministic proposal classification and thresholds
Each group SHALL receive one class in priority order `resolved`, `hinted`, `passthrough_candidate`, `alias_candidate`, `flag_candidate`, `feature_candidate`, `help_candidate`. `is_proposal` SHALL be `true` only when the group meets both `telemetry.usage_errors_min_count` (default `5`) and `telemetry.usage_errors_min_days` (default `3`), while groups below the threshold remain in the output.

#### Scenario: Below threshold remains visible
- **WHEN** a group has 4 errors across 4 days or 5 errors across 2 days under default thresholds
- **THEN** `is_proposal` is `false` and the group stays in the ranked output

#### Scenario: Unknown command under a registry group
- **WHEN** `build_usage_error_report` evaluates `unknown_command` records for a group matching a registry devops path (with leading `devops` removed) that is not excluded by `NEVER_WRAPPED`
- **THEN** the group receives `passthrough_candidate` after `hinted` and before `alias_candidate`

#### Scenario: Never-wrapped verb excluded at call time
- **WHEN** the command matches a `NEVER_WRAPPED` verb read from `devops_cli.core.passthrough` at call time or the record kind is `unknown_option`
- **THEN** the group SHALL NOT receive `passthrough_candidate`

### Requirement: Rotated ledger streaming, Loki source, dry run, and registration
The ledger reader SHALL stream `usage-errors.jsonl` and its rotated backups in bounded memory and complete a 4 MiB ledger within 2 seconds. `--source loki` SHALL read `cli_usage_error` records of the window in pages of 5,000 and filter/aggregate locally; `--limit` SHALL set only the printed rows. `--source loki --dry-run` SHALL print one plan and send no request. The command SHALL declare `@dry_run_class("request-plan")`, join `CONST_MCP_EXPOSURE_TABLE` as read-only JSON, and make no model call.

#### Scenario: Loki dry run sends zero requests
- **WHEN** `devops telemetry usage-errors --source loki --dry-run` runs
- **THEN** the command renders one LogQL query plan and makes zero Loki requests

#### Scenario: Fixed ISO window
- **WHEN** a test runs `devops telemetry usage-errors --source loki --since 2026-11-20T00:00:00Z --until 2026-11-28T00:00:00Z` against the fake Loki
- **THEN** the fake records one request with `start` 1795132800000000000, `end` 1795824000000000001 and no `since` parameter

#### Scenario: Duration since anchored to until
- **WHEN** a test runs the read with `--since 7d` and `--until 2026-11-20T00:00:00Z`
- **THEN** the first request holds `start` 1794528000000000000, which is 7 days before `--until`

#### Scenario: A full first page and a short second page
- **WHEN** the fake Loki answers a full first page and a short second page
- **THEN** the fake records two requests, the second `end` is the oldest timestamp of the first page plus 1 ns, and `total_records` counts each entry one time

#### Scenario: A row limit over the page size
- **WHEN** a test runs the read with `--limit 6000`
- **THEN** each recorded Loki request holds a `limit` of 5000

#### Scenario: The plan of a past window
- **WHEN** `devops telemetry usage-errors --source loki --since 7d --until 2026-11-20T00:00:00Z --dry-run` runs with the Loki address `http://192.0.2.10:3100`
- **THEN** the output holds `2026-11-13T00:00:00` and `2026-11-20T00:00:00`, and holds no `since=7d`

### Requirement: The command takes the Loki address
`devops telemetry usage-errors` SHALL accept `--loki-url` and use it, in the report and in the dry-run plan, in place of the setting `loki.url`.

#### Scenario: Dry run uses `--loki-url` when `loki.url` is empty
- **WHEN** `devops telemetry usage-errors --source loki --loki-url http://192.0.2.10:3100 --dry-run` runs with `loki.url` empty
- **THEN** the command exits 0, prints a planned `GET http://192.0.2.10:3100/loki/api/v1/query_range` request, and sends zero HTTP requests

#### Scenario: Report query uses `--loki-url` in place of `loki.url`
- **WHEN** `devops telemetry usage-errors --source loki --loki-url http://192.0.2.10:3100 --format json` runs with `loki.url` empty or set to another address
- **THEN** the command exits 0 and queries `http://192.0.2.10:3100/loki/api/v1/query_range`

### Requirement: Pass-through proposals for mapped tool groups
`build_usage_error_report` SHALL read `GROUP_TOOLS` from `devops_cli.core.passthrough` at call time with no second list, classify an `unknown_command` group matching a `GROUP_TOOLS` prefix (and not excluded by `NEVER_WRAPPED`) as `passthrough_candidate`, set `suggestion` to the mapped tool name, set `is_proposal` from the configured count and day thresholds, and emit no pass-through proposal for groups outside `REGISTRY` and `GROUP_TOOLS`.

#### Scenario: Mapped group meets or falls below thresholds
- **WHEN** `build_usage_error_report` replays `unknown_command` records under each group in `GROUP_TOOLS` at 5 errors across 3 days and at 4 errors across 3 days
- **THEN** both rows receive `passthrough_candidate` and the mapped tool name in `suggestion`, with `is_proposal` `true` at 5/3 and `false` at 4/3 while remaining in ranked output

#### Scenario: Runtime mutation of `GROUP_TOOLS` updates suggestion
- **WHEN** a test sets `devops_cli.core.passthrough.GROUP_TOOLS["k8s"]` to a sentinel name and replays `unknown_command` records under `k8s` at 5 errors across 3 days
- **THEN** the row receives `passthrough_candidate`, `is_proposal` `true`, and the sentinel name in `suggestion`

#### Scenario: Unmapped group receives no pass-through proposal
- **WHEN** `build_usage_error_report` replays `unknown_command` records under `tui` at 5 errors across 3 days
- **THEN** the row does not receive `passthrough_candidate` and keeps its existing class with no tool suggestion

### Requirement: Unknown-option proposals name API route fields
`build_usage_error_report` SHALL attach the route field sentence from `api_field_hint` to `UsageErrorRow.suggestion` for `unknown_option` records of covered API commands, without including any argument value.

#### Scenario: Replayed API unknown option names the route field
- **WHEN** `build_usage_error_report` replays a `UsageErrorRecord` with `kind="unknown_option"`, `command_path="prometheus targets list"`, and `name="--stat"`
- **THEN** the resulting report row holds `The option sets the query field state of the route GET /api/v1/targets.`

### Requirement: Loki reader accepts OTLP underscore-normalized usage labels
`_field` in `src/devops_cli/telemetry/usage_error_report.py` SHALL read `usage_<name>` stream labels in addition to `usage.<name>` and bare `<name>` fields so OTLP-ingested `cli_usage_error` records in Loki are aggregated and ranked.

#### Scenario: OTLP underscore stream labels in Loki response
- **WHEN** `devops telemetry usage-errors --source loki --format json` reads a Loki stream carrying `usage_kind`, `usage_caller`, `usage_command_path`, `usage_name`, `usage_suggestion`, and `usage_hinted` labels with line `cli_usage_error`
- **THEN** the command ranks the record and outputs the matching group row
