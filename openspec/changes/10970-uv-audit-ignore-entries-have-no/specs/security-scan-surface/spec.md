# Spec Delta

## MODIFIED Requirements

### Requirement: The row reads all ignore sources
`devops scan report` SHALL read `.trivyignore.yaml` for `trivy-config` alone, `osv-scanner.toml` for `osv-scanner`, `<name>-ignore.yaml` for the scanner `<name>`, and the `[[tool.devops.uv-audit-ignore-expiry]]` rows of `pyproject.toml` at the target root in every report, whether or not `uv-audit` runs. It SHALL read no ignore file of a scanner that the report does not run.

#### Scenario: An OSV entry and a second YAML entry end in 2 days
- **WHEN** a test calls `evaluate_ignore_expiry` with the scanner set `osv-scanner` and `secrets` on a directory holding `osv-scanner.toml` (`[[IgnoredVulns]]` with `id = "GHSA-xxxx"`, `effectiveUntil` set to 2 UTC days from today at `T00:00:00Z`, and `reason = "no fix (#1234)"`) and `secrets-ignore.yaml` (`id: SECRET-1`, `expired_at` set to 2 days from today, and `statement: tracked (#5678)`)
- **THEN** the reader returns lines containing `GHSA-xxxx`, that date, `#1234`, and `SECRET-1`, that date, `#5678`, with exit status 0

#### Scenario: A bandit-only report on a tree with two near-expiry entries
- **WHEN** a test runs `scan report --scanner bandit` on a tree whose `.trivyignore.yaml` and `osv-scanner.toml` each hold an entry that ends within 1 UTC day
- **THEN** the command exits 0 and its output names no entry of either file

#### Scenario: A bandit-only report on a tree with a near-expiry uv audit entry
- **WHEN** a test runs `scan report --scanner bandit` on a tree whose `pyproject.toml` holds a `[tool.uv.audit]` `ignore-until-fixed` ID and a matching `[[tool.devops.uv-audit-ignore-expiry]]` row that ends within 1 UTC day
- **THEN** the command exits 1 and its output names the finding ID, the end date and `pyproject.toml`

#### Scenario: A report that skips Trivy on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --sarif <path> --skip bandit,trivy,kubelinter,kubeconform` on a tree whose `.trivyignore.yaml` holds an entry that ends within 1 UTC day
- **THEN** the command exits 1 and its output names the finding ID and the end date of that entry

#### Scenario: A trivy-config report on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --scanner trivy-config` on a tree whose `.trivyignore.yaml` holds an entry with the ID `KSV-9999` that ends within 1 UTC day
- **THEN** the command exits 1 and its output names `KSV-9999` and the end date

#### Scenario: A trivy report on a tree with a near-expiry Trivy entry
- **WHEN** a test runs `scan report --scanner trivy` on a tree whose `.trivyignore.yaml` holds an entry that ends within 1 UTC day
- **THEN** the command exits 0 and its output names no entry of that file

## ADDED Requirements

### Requirement: The row reads the uv audit expiry table
The ignore expiry reader SHALL read each `[[tool.devops.uv-audit-ignore-expiry]]` row of `pyproject.toml` whose `id` is in the `ignore` or `ignore-until-fixed` array of `[tool.uv.audit]`, and SHALL use the row's `id`, `expired_at` and `statement` fields.

#### Scenario: Reader returns a near-expiry uv audit ignore
- **WHEN** a test calls `evaluate_ignore_expiry` with scanners `{"bandit"}` and today `date(2026, 12, 24)` on a temporary directory holding a `pyproject.toml` with `[tool.uv.audit]` `ignore-until-fixed = ["GHSA-rr9w-vmjp-9cg9"]` and a `[[tool.devops.uv-audit-ignore-expiry]]` row with `id = "GHSA-rr9w-vmjp-9cg9"`, `expired_at = "2026-12-25"`, and `statement = "pillow 13.0.0 (#10969)"`
- **THEN** the report holds one entry with finding ID `GHSA-rr9w-vmjp-9cg9`, expiry date `2026-12-25`, issue `#10969`, source `pyproject.toml`, and days left 1

#### Scenario: Reader matches an ID in the ignore array
- **WHEN** a test calls `evaluate_ignore_expiry` with scanners `{"bandit"}` and today `date(2026, 12, 24)` on a temporary directory holding a `pyproject.toml` with `[tool.uv.audit]` `ignore = ["GHSA-aaaa-bbbb-cccc"]` and a `[[tool.devops.uv-audit-ignore-expiry]]` row with `id = "GHSA-aaaa-bbbb-cccc"`, `expired_at = "2026-12-25"`, and `statement = "package 1.0.0 (#10969)"`
- **THEN** the report holds one entry with finding ID `GHSA-aaaa-bbbb-cccc`, expiry date `2026-12-25`, issue `#10969`, source `pyproject.toml`, and days left 1

#### Scenario: Stale expiry row
- **WHEN** a test writes a temporary `pyproject.toml` with `[tool.uv.audit]` `ignore-until-fixed = ["GHSA-other-0000-0000"]` and a `[[tool.devops.uv-audit-ignore-expiry]]` row for `GHSA-rr9w-vmjp-9cg9` with `expired_at` 1 UTC day after today, then calls `evaluate_ignore_expiry`
- **THEN** the report holds no entry for `GHSA-rr9w-vmjp-9cg9` and returns exit status 0

### Requirement: The row lists a uv audit ignore ending within 3 UTC days
`devops scan report` SHALL list a `uv audit` ignore entry whose expiry date is 3 UTC days after today and SHALL exit 0.

#### Scenario: Entry ends in 3 UTC days
- **WHEN** a test sets the `[[tool.devops.uv-audit-ignore-expiry]]` row `expired_at` to the UTC date 3 days after `today` and calls `evaluate_ignore_expiry`
- **THEN** the report lists `GHSA-rr9w-vmjp-9cg9` with that date and returns exit status 0

### Requirement: The row exits 1 for a uv audit ignore that has ended
`devops scan report` SHALL list a `uv audit` ignore entry whose expiry date is 1 UTC day before today and SHALL exit 1.

#### Scenario: Entry has ended
- **WHEN** a test sets the `[[tool.devops.uv-audit-ignore-expiry]]` row `expired_at` to the UTC date 1 day before `today` and calls `evaluate_ignore_expiry`
- **THEN** the report lists `GHSA-rr9w-vmjp-9cg9` with that date and returns exit status 1

### Requirement: The row skips a uv audit ignore past 3 UTC days
`devops scan report` SHALL list no `uv audit` ignore entry whose expiry date is 4 or more UTC days after today.

#### Scenario: Entry ends in 4 UTC days
- **WHEN** a test sets the `[[tool.devops.uv-audit-ignore-expiry]]` row `expired_at` to the UTC date 4 days after `today` and calls `evaluate_ignore_expiry`
- **THEN** the report holds no entry for `GHSA-rr9w-vmjp-9cg9` and returns exit status 0

### Requirement: SECURITY.md names the uv audit expiry table
`SECURITY.md` SHALL state that the expiry date of each `uv audit` ignore entry is read from `[[tool.devops.uv-audit-ignore-expiry]]` in `pyproject.toml`, with `expired_at` as a `YYYY-MM-DD` UTC date, and that `uv run devops scan report` lists the entry when it ends within 3 UTC days or has ended.

#### Scenario: Documentation names the table and the report
- **WHEN** `git grep -n "tool.devops.uv-audit-ignore-expiry" -- SECURITY.md`, `git grep -n "expired_at" -- SECURITY.md`, `git grep -n "YYYY-MM-DD" -- SECURITY.md` and `git grep -n "uv run devops scan report" -- SECURITY.md` run
- **THEN** each command exits 0 and `SECURITY.md` names the table, the date field, the date format and the report command
