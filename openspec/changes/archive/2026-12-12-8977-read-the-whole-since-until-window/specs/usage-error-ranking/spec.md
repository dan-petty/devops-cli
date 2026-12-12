## MODIFIED Requirements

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
