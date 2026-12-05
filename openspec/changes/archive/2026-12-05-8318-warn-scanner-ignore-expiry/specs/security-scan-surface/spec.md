## ADDED Requirements

### Requirement: Warning row lists an entry that ends in 3 days
`devops scan report` SHALL list each ignore entry that ends within 3 days or has ended, with its finding ID, end date and tracking issue.

#### Scenario: An entry ends in 3 days and a second entry ends in 4 days
- **WHEN** a test calls the ignore-entry reader with a temporary directory holding `.trivyignore.yaml` with `id: KSV-0013`, `expired_at` set to the UTC date 3 days from today and `statement: Untagged image (#7778)`, plus an entry ending 4 days from today
- **THEN** the reader returns one line with `KSV-0013`, the date 3 days from today and `#7778`, and returns no line for the entry ending 4 days from today

### Requirement: Exit 1 for an entry that ends within 1 day
`devops scan report` SHALL exit 1 when an ignore entry ends within 1 day and has not ended.

#### Scenario: An entry ends tomorrow
- **WHEN** a test calls `evaluate_ignore_expiry` with a temporary directory holding `.trivyignore.yaml` with `expired_at` set to the UTC date 1 day from today
- **THEN** `evaluate_ignore_expiry` returns exit status 1 and a line with the finding ID and the end date

### Requirement: Ended entry is listed without a failing status
`devops scan report` SHALL list an ignore entry that has ended and SHALL exit 0 when no entry ends within 1 day.

#### Scenario: An entry ended yesterday
- **WHEN** a test calls `evaluate_ignore_expiry` with a temporary directory holding `.trivyignore.yaml` with `expired_at` set to the UTC date 1 day before today
- **THEN** `evaluate_ignore_expiry` returns a line with the finding ID and the end date, and exit status 0

### Requirement: The row reads all ignore sources
`devops scan report` SHALL read `.trivyignore.yaml`, each `*-ignore.yaml` file and `osv-scanner.toml`.

#### Scenario: An OSV entry and a second YAML entry end in 2 days
- **WHEN** a test calls `evaluate_ignore_expiry` on a directory holding `osv-scanner.toml` (`[[IgnoredVulns]]` with `id = "GHSA-xxxx"`, `effectiveUntil` set to 2 UTC days from today at `T00:00:00Z`, and `reason = "no fix (#1234)"`) and `secrets-ignore.yaml` (`id: SECRET-1`, `expired_at` set to 2 days from today, and `statement: tracked (#5678)`)
- **THEN** the reader returns lines containing `GHSA-xxxx`, that date, `#1234`, and `SECRET-1`, that date, `#5678`, with exit status 0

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
