# security-scan-surface Specification

## Purpose

Defines the `devops scan` command and module surface after removing the redundant policy suppression engine (`suppression.py`) and dependency remediation planner (`devops scan fix` *(example)*) in favor of `.trivyignore.yaml` and Renovate (#7505).

## Requirements

### Requirement: Suppression module removed
The `devops_cli.security` package SHALL not provide the `suppression` module.

#### Scenario: Suppression module import fails
- **WHEN** A test imports `devops_cli.security.suppression` with `importlib.import_module`
- **THEN** The import raises `ModuleNotFoundError`

### Requirement: Suppress option removed
The `devops scan` commands SHALL reject the `--suppress` option.

#### Scenario: Suppress option is unknown
- **WHEN** A test invokes `devops scan report --suppress policy.yaml` *(example)* through the CLI runner
- **THEN** The CLI exits non-zero and reports that `--suppress` is not a valid option

### Requirement: Dependency remediator module removed
The `devops_cli.security` package SHALL not provide the `dependency_remediator` module.

#### Scenario: Dependency remediator import fails
- **WHEN** A test imports `devops_cli.security.dependency_remediator` with `importlib.import_module`
- **THEN** The import raises `ModuleNotFoundError`

### Requirement: Scan fix command removed
The `devops scan` group SHALL not provide the `fix` command.

#### Scenario: Scan fix command is absent
- **WHEN** A test invokes `devops scan fix` *(example)* through the CLI runner
- **THEN** The CLI exits non-zero and reports that the command does not exist

### Requirement: Scan report keeps findings without a policy
The `devops scan report` command SHALL report the same findings when no suppression policy exists.

#### Scenario: Report with no suppression policy
- **WHEN** A test imports `devops_cli.security.pipeline` and runs the report path with a stub scanner that returns one finding and no policy file
- **THEN** The import succeeds and the report output contains that finding

### Requirement: Documentation drops removed scan features
The user documentation and the CLI reference SHALL not name `devops scan fix` *(example)* or `--suppress`.

#### Scenario: Documentation scan finds no removed feature
- **WHEN** Generated CLI and MCP reference docs are built and checked outside `docs/adr/`
- **THEN** Neither `devops scan fix` *(example)* nor `--suppress` appears

### Requirement: Warning row lists an entry that ends in 3 days
`devops scan report` SHALL list each ignore entry that ends within 3 days or has ended, with its finding ID, end date and tracking issue.

#### Scenario: An entry ends in 3 days and a second entry ends in 4 days
- **WHEN** a test calls the ignore-entry reader with a temporary directory holding `.trivyignore.yaml` with `id: KSV-0013`, `expired_at` set to the UTC date 3 days from today and `statement: Untagged image (#7778)`, plus an entry ending 4 days from today
- **THEN** the reader returns one line with `KSV-0013`, the date 3 days from today and `#7778`, and returns no line for the entry ending 4 days from today

### Requirement: Exit 1 for an entry that ends within 1 day
`devops scan report` SHALL exit 1 when an ignore entry of a scanner in the set that the report runs ends within 1 day and has not ended.

#### Scenario: An entry ends tomorrow
- **WHEN** a test calls `evaluate_ignore_expiry` with the scanner set `trivy-config` and a temporary directory holding `.trivyignore.yaml` with `expired_at` set to the UTC date 1 day from today
- **THEN** `evaluate_ignore_expiry` returns exit status 1 and a line with the finding ID and the end date

### Requirement: The row reads all ignore sources
`devops scan report` SHALL read `.trivyignore.yaml` for `trivy-config` alone, `osv-scanner.toml` for `osv-scanner` and `<name>-ignore.yaml` for the scanner `<name>`, and SHALL read no ignore file of a scanner that the report does not run.

#### Scenario: An OSV entry and a second YAML entry end in 2 days
- **WHEN** a test calls `evaluate_ignore_expiry` with the scanner set `osv-scanner` and `secrets` on a directory holding `osv-scanner.toml` (`[[IgnoredVulns]]` with `id = "GHSA-xxxx"`, `effectiveUntil` set to 2 UTC days from today at `T00:00:00Z`, and `reason = "no fix (#1234)"`) and `secrets-ignore.yaml` (`id: SECRET-1`, `expired_at` set to 2 days from today, and `statement: tracked (#5678)`)
- **THEN** the reader returns lines containing `GHSA-xxxx`, that date, `#1234`, and `SECRET-1`, that date, `#5678`, with exit status 0

#### Scenario: A bandit-only report on a tree with two near-expiry entries
- **WHEN** a test runs `scan report --scanner bandit` on a tree whose `.trivyignore.yaml` and `osv-scanner.toml` each hold an entry that ends within 1 UTC day
- **THEN** the command exits 0 and its output names no entry of either file

#### Scenario: A report that skips Trivy on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --sarif <path> --skip bandit,trivy,kubelinter,kubeconform` on a tree whose `.trivyignore.yaml` holds an entry that ends within 1 UTC day
- **THEN** the command exits 1 and its output names the finding ID and the end date of that entry

#### Scenario: A trivy-config report on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --scanner trivy-config` on a tree whose `.trivyignore.yaml` holds an entry with the ID `KSV-9999` that ends within 1 UTC day
- **THEN** the command exits 1 and its output names `KSV-9999` and the end date

#### Scenario: A trivy report on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --scanner trivy` on a tree whose `.trivyignore.yaml` holds an entry that ends within 1 UTC day
- **THEN** the command exits 0 and its output names no entry of that file

### Requirement: The row reads both YAML sections
`devops scan report` SHALL read each entry under `misconfigurations` and `vulnerabilities` in `.trivyignore.yaml`.

#### Scenario: A vulnerability entry ends in 2 days
- **WHEN** a test calls `evaluate_ignore_expiry` on a directory holding `.trivyignore.yaml` with a `vulnerabilities` entry `id: CVE-2026-1`, `expired_at` set to 2 UTC days from today, and `statement: tracked (#1234)`
- **THEN** the reader returns a line with `CVE-2026-1`, that date and `#1234`

### Requirement: The row changes no ignore file
`devops scan report` SHALL open each ignore file read-only and change no entry.

#### Scenario: The ignore files are read-only
- **WHEN** a test sets the mode of `.trivyignore.yaml` and `osv-scanner.toml` to `0444` and calls `evaluate_ignore_expiry`
- **THEN** the reader returns the entry with exit status 0 and no write occurs

### Requirement: The documents name the command
`SECURITY.md` and `docs/ROUTINE_TASKS.md` SHALL name `devops scan report` in place of the manual `git grep` and `effectiveUntil` search.

#### Scenario: The documentation check finds the command and no manual search
- **WHEN** checks search `SECURITY.md` and `docs/ROUTINE_TASKS.md` for `devops scan report`, `expired_at:`, and `effectiveUntil`
- **THEN** `devops scan report` matches in both files, and neither `expired_at:` nor `effectiveUntil` matches in either file

### Requirement: Ended entry is listed with a failing status
`devops scan report` SHALL list any active scanner ignore entry whose expiry date has passed (`days_left < 0`) or falls within 1 UTC day and SHALL exit `1`, while entries 2 or more UTC days away SHALL exit `0`.

#### Scenario: An entry ended yesterday exits 1
- **WHEN** `evaluate_ignore_expiry` runs with scanner `trivy-config` on a directory holding `.trivyignore.yaml` with `expired_at` set to 1 UTC day before today
- **THEN** `evaluate_ignore_expiry` returns a line with the finding ID and end date and exit status `1`

#### Scenario: An entry ending in 2 days exits 0
- **WHEN** `evaluate_ignore_expiry` runs with `expired_at` set to 2 UTC days from today
- **THEN** `evaluate_ignore_expiry` lists the entry and returns exit status `0`
