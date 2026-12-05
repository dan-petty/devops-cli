## MODIFIED Requirements

### Requirement: Outdated and tracked gauges
The `devops telemetry freshness` command SHALL read a Renovate JSON report and emit `devops_cli_dependencies_outdated` and `devops_cli_dependencies_tracked` for each repository and manager.

#### Scenario: Known dependency counts
- **WHEN** A recorded report holds repository `dan-petty/devops-cli` with manager `pep621` at 3 outdated of 10 dependencies and manager `pip-compile` at 0 outdated of 4 dependencies.
- **THEN** The test OTLP sink receives `devops_cli_dependencies_outdated` with repository `dan-petty/devops-cli`, manager `pep621` and value 3; `devops_cli_dependencies_tracked` with the same labels and value 10; `devops_cli_dependencies_outdated` with manager `pip-compile` and value 0; and `devops_cli_dependencies_tracked` with manager `pip-compile` and value 4.

### Requirement: LibYears gauge
The `devops telemetry freshness` command SHALL emit `devops_cli_dependencies_libyears` for each repository and manager for which the report gives a libYears value, and SHALL sum the package-file values when the report gives one for each package file.

#### Scenario: Known libYears values
- **WHEN** A recorded report gives manager `pep621` 1.5 libYears and manager `pip-compile` 0.25 libYears for repository `dan-petty/devops-cli`.
- **THEN** The test OTLP sink receives `devops_cli_dependencies_libyears` with repository `dan-petty/devops-cli`, manager `pep621` and value 1.5, and the same gauge with manager `pip-compile` and value 0.25.

### Requirement: Oldest pending update age
The `devops telemetry freshness` command SHALL emit `devops_cli_dependency_update_oldest_pending_seconds` for each repository from the oldest pending update that names a `releaseTimestamp`.

#### Scenario: Oldest pending update at a fixed clock
- **WHEN** A recorded report holds repository `dan-petty/devops-cli` with pending updates whose `releaseTimestamp` values are 10 days and 4 days before the fixed run time.
- **THEN** The test OTLP sink receives `devops_cli_dependency_update_oldest_pending_seconds` with repository `dan-petty/devops-cli` and value 864000.

### Requirement: No pending update
The `devops telemetry freshness` command SHALL emit zero for the oldest pending update of a repository with no pending update that names a release timestamp.

#### Scenario: Repository with no pending update
- **WHEN** A recorded report holds repository `dan-petty/devops-cli` with no updates.
- **THEN** The test OTLP sink receives `devops_cli_dependency_update_oldest_pending_seconds` with repository `dan-petty/devops-cli` and value 0.

### Requirement: Pending update without a release timestamp
The `devops telemetry freshness` command SHALL skip a pending update that names no `releaseTimestamp` when it computes the oldest pending update.

#### Scenario: One pending update has no release timestamp
- **WHEN** A recorded report holds repository `dan-petty/devops-cli` with one pending update that names no `releaseTimestamp` and one whose timestamp is 4 days before the fixed run time.
- **THEN** The test OTLP sink receives `devops_cli_dependency_update_oldest_pending_seconds` with repository `dan-petty/devops-cli` and value 345600.

### Requirement: Series budget
The `devops telemetry freshness` command SHALL emit no more than 560 series for 7 repositories with 20 managers each.

#### Scenario: Maximum expected series
- **WHEN** A synthetic report holds 7 repositories and 20 managers for each repository.
- **THEN** The test counts the emitted metric samples and finds 560 or fewer.

### Requirement: Declared instruments
The four new gauges MUST be entries of `INSTRUMENTS` and MUST be sent through the shared `emit` helper, each instrument's description MUST name its labels, and no gauge name SHALL end in `_total`.

#### Scenario: Gauges go through emit
- **WHEN** A test runs `devops telemetry freshness` with a recorded report and records calls to `emit`, and the naming test reads `INSTRUMENTS`.
- **THEN** Each of the four gauge names appears in an `emit` call with its labels and value, `INSTRUMENTS` holds each name with kind `GAUGE`, no name ends in `_total`, and `tests/telemetry/test_telemetry_instruments.py` passes.

### Requirement: Missing or invalid report
The `devops telemetry freshness` command MUST exit non-zero and emit no dependency gauge when the report file is missing or is not a valid Renovate report.

#### Scenario: Missing report
- **WHEN** The command runs with `--report` naming a path that does not exist.
- **THEN** The command exits 1, prints an error that names the path, and the test OTLP sink receives no `devops_cli_dependencies_*` or `devops_cli_dependency_*` gauge.

### Requirement: Grafana panel
The Grafana dashboard `k8s/devops/dashboards/devops-cli.json` MUST hold a panel that reads `devops_cli_dependencies_outdated` through `last_over_time` and groups it by `repository` and `manager`.

#### Scenario: Dashboard validator
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` run after the dashboard change.
- **THEN** Both commands pass, and the rendered `grafana-devops-cli-dashboards` ConfigMap holds a panel whose PromQL query uses `last_over_time(devops_cli_dependencies_outdated` with `{job=~"$job"}` and `by (repository, manager)`.

### Requirement: Telemetry documentation
`docs/TELEMETRY.md` MUST list the four new gauges with their kind, unit and labels, and the hook `docs-check` MUST pass.

#### Scenario: Telemetry document rows
- **WHEN** `uv run devops docs generate` runs and `uv run devops docs check` runs.
- **THEN** The file names each of the four gauges and its labels, and `devops docs check` reports that all documentation files are up to date.

### Requirement: Command reference
The generated `docs/CLI_REFERENCE.md` and `docs/commands/telemetry.md` MUST list `devops telemetry freshness` and its `--report` option.

#### Scenario: Generated command page
- **WHEN** The command is registered and `uv run devops docs generate` runs, then `uv run devops docs check` runs.
- **THEN** `docs/CLI_REFERENCE.md` and `docs/commands/telemetry.md` name `devops telemetry freshness` and `--report`, and `devops docs check` passes.

### Requirement: CI freshness job removed
The CI workflow MUST hold no Dependency Freshness job.

#### Scenario: No freshness job in CI
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the pull request.
- **THEN** The command passes, and the workflow run on the pull request lists no `Dependency Freshness` job and no `dependency-freshness` job id.

### Requirement: Schedule comment and ADR updated
The CI workflow MUST hold no schedule trigger and no schedule comment. ADR 0014 MUST no longer name the removed Dependency Freshness job, and ADR 0014 MUST name the homelab Renovate instance as the source of the freshness metric.

#### Scenario: Schedule comment and ADR after removal
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs, and a test reads ADR 0014.
- **THEN** The command passes, `ci.yml` holds no schedule comment, and ADR 0014 holds no `Dependency Freshness` sentence and names the homelab Renovate instance.

### Requirement: Runs without a checkout
The `devops telemetry freshness` command MUST run in a folder outside any git work tree, because it reads only the report file.

#### Scenario: Report read in a home folder
- **WHEN** The command runs with `--report` naming a valid Renovate report, and the current directory is outside any git work tree.
- **THEN** The command exits 0, prints no message about a git work tree, and the test OTLP sink receives the `devops_cli_dependencies_tracked` gauge of the report.

## REMOVED Requirements

### Requirement: Local outdated command remains
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.
