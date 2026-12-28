## ADDED Requirements

### Requirement: A brain run ends with exit 75 when the cache store is down
`devops roadmap brain daily --all-scopes --confirm` and `devops roadmap brain repair --confirm` SHALL end with exit code 75, the value of `CONST_EXIT_TEMPFAIL`, when the cache store of `valkey.url` refuses the connection or gives no answer before the timeout, and SHALL send no GitHub request in that case.

#### Scenario: Refused connection in the daily command
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` invokes `devops roadmap brain daily --all-scopes --confirm` with a `service.repos` setting and `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the exit code is 75 and no GitHub request is sent

#### Scenario: Timeout in the daily command
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` invokes `devops roadmap brain daily --all-scopes --confirm` with `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyTimeoutError`
- **THEN** the exit code is 75

#### Scenario: Refused connection in the repair command
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` invokes `devops roadmap brain repair --confirm` with a repository in `service.repos` and `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the exit code is 75 and the error output holds the message `Valkey unavailable for brain repair`

### Requirement: A brain run that cannot reach the cache store counts one tempfail
A run of `devops roadmap brain daily --all-scopes --confirm` or `devops roadmap brain repair --confirm` that cannot reach the cache store SHALL add 1 to `devops_cli_brain_task_runs_total{result="tempfail"}` for its task, and SHALL set no value of `devops_cli_brain_task_last_success_timestamp_seconds`.

#### Scenario: Tempfail counter after a refused connection in the daily command
- **WHEN** a test runs `devops roadmap brain daily --all-scopes --confirm` with `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError` and reads the counter through the `otlp` fixture of `tests/support/fakes/otlp.py`
- **THEN** the series `devops_cli_brain_task_runs_total` with the attributes `task=daily` and `result=tempfail` holds 1, and the last success gauge holds no point

#### Scenario: Tempfail counter after a refused connection in the repair command
- **WHEN** a test runs `devops roadmap brain repair --confirm` with `open_brain_tiers` replaced by a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the series `devops_cli_brain_task_runs_total` with the attributes `task=repair` and `result=tempfail` holds 1

### Requirement: Every Valkey handler of the brain modules catches the project error
Each Valkey handler of `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/consolidate.py` and `src/devops_cli/roadmap/phases/brain.py` SHALL catch `devops_cli.exceptions.valkey.ValkeyError`, the class that `_valkey_failures` of `src/devops_cli/valkey/client.py` raises, and no such handler SHALL name `valkey.exceptions.ValkeyError`.

#### Scenario: A store error in the job digest
- **WHEN** a test in `tests/roadmap/test_brain_jobdigest.py` makes the client of `write_job_digest` and of `read_job_digest` raise `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** each call raises `BrainStoreError` with the name of the error, and no Valkey error leaves the call

#### Scenario: A scan that gives no step
- **WHEN** a test in `tests/roadmap/test_brain_upkeep_helpers.py` calls `brain_audit.scan_keys` with a tier whose `scan` returns None
- **THEN** the call raises `devops_cli.exceptions.valkey.ValkeyError`

#### Scenario: An unreachable tier in the upkeep steps
- **WHEN** a test in `tests/roadmap/test_roadmap_brain_daily.py` makes `assert_tier_reachable` raise `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the repair, consolidate, evaluate and daily steps return result `tempfail` with exit code 75

#### Scenario: A consolidate store that raises
- **WHEN** a test in `tests/roadmap/test_roadmap_consolidate.py` reads and keeps a judgement through a tier that raises `devops_cli.exceptions.valkey.ValkeyConnectionError`
- **THEN** the read gives None and the write gives False

#### Scenario: The store errors of the brain phases
- **WHEN** a test in `tests/roadmap/phases/test_roadmap_phase_brain.py` reads `_STORE_ERRORS` of `devops_cli.roadmap.phases.brain`
- **THEN** the tuple holds `devops_cli.exceptions.valkey.ValkeyError` and not `valkey.exceptions.ValkeyError`, and it holds each error that `ValkeyClient` raises
