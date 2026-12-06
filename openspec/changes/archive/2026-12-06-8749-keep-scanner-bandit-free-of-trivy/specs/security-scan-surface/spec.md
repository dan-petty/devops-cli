## MODIFIED Requirements

### Requirement: Exit 1 for an entry that ends within 1 day
`devops scan report` SHALL exit 1 when an ignore entry of a scanner in the set that the report runs ends within 1 day and has not ended.

#### Scenario: An entry ends tomorrow
- **WHEN** a test calls `evaluate_ignore_expiry` with the scanner set `trivy` and a temporary directory holding `.trivyignore.yaml` with `expired_at` set to the UTC date 1 day from today
- **THEN** `evaluate_ignore_expiry` returns exit status 1 and a line with the finding ID and the end date

### Requirement: The row reads all ignore sources
`devops scan report` SHALL read `.trivyignore.yaml` for `trivy`, `osv-scanner.toml` for `osv-scanner` and `<name>-ignore.yaml` for the scanner `<name>`, and SHALL read no ignore file of a scanner that the report does not run.

#### Scenario: An OSV entry and a second YAML entry end in 2 days
- **WHEN** a test calls `evaluate_ignore_expiry` with the scanner set `osv-scanner` and `secrets` on a directory holding `osv-scanner.toml` (`[[IgnoredVulns]]` with `id = "GHSA-xxxx"`, `effectiveUntil` set to 2 UTC days from today at `T00:00:00Z`, and `reason = "no fix (#1234)"`) and `secrets-ignore.yaml` (`id: SECRET-1`, `expired_at` set to 2 days from today, and `statement: tracked (#5678)`)
- **THEN** the reader returns lines containing `GHSA-xxxx`, that date, `#1234`, and `SECRET-1`, that date, `#5678`, with exit status 0

#### Scenario: A bandit-only report on a tree with two near-expiry entries
- **WHEN** a test runs `scan report --scanner bandit` on a tree whose `.trivyignore.yaml` and `osv-scanner.toml` each hold an entry that ends within 1 UTC day
- **THEN** the command exits 0 and its output names no entry of either file

#### Scenario: A report that skips Trivy on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --sarif <path> --skip bandit,trivy,kubelinter,kubeconform` on a tree whose `.trivyignore.yaml` holds an entry that ends within 1 UTC day
- **THEN** the command exits 0 and its output names no entry of that file
