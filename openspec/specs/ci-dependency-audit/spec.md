# ci-dependency-audit Specification

## Purpose
What the hooks `uv-audit` and `osv-scanner` pass and fail: the findings of `uv audit` and of `osv-scanner` on the root `package-lock.json`, and the time-limited entries of `osv-scanner.toml` for an advisory that no released version fixes.

## Requirements

### Requirement: An ignore entry expires on its day
An ignore entry SHALL apply before its expiry day and SHALL NOT apply on that day or later.

#### Scenario: The expiry day comes
- **WHEN** the audit runs on the `expired_at` day of the only entry that covers its finding
- **THEN** the audit fails and says that the entry expired

#### Scenario: An osv-scanner ignore entry reaches its expiry
- **WHEN** an entry in `osv-scanner.toml` reaches its `effectiveUntil` date
- **THEN** `osv-scanner` reports the vulnerability and exits 1

### Requirement: An ignore entry is narrow and tracked
An entry in `osv-scanner.toml` SHALL name one advisory, an `effectiveUntil` date, and a `reason` with the tracking issue as `#N`. Pre-commit schema validation SHALL refuse an entry with a wildcard in its ID, with no expiry, or with no tracking issue.

#### Scenario: A wildcard entry
- **WHEN** an entry has the ID `GHSA-*`
- **THEN** reading the file fails

#### Scenario: Missing reason or wildcard in native config is refused
- **WHEN** `check-jsonschema` validates an `osv-scanner.toml` with a wildcard id or missing reason
- **THEN** pre-commit validation fails

### Requirement: The root npm lockfile holds a fixed cross-spawn
`package-lock.json` SHALL resolve `cross-spawn` to a release that the advisory GHSA-ghv9-86vm-4v8m does not cover.

#### Scenario: The audit of the lockfile
- **WHEN** `uv run pre-commit run uv-audit --hook-stage manual --all-files && uv run pre-commit run osv-scanner --hook-stage manual --all-files` runs
- **THEN** it reports no finding for `cross-spawn`

### Requirement: The root npm lockfile holds a fixed tar
`package-lock.json` SHALL resolve `tar` to a release that the advisory GHSA-25mm-r35j-6hgm does not cover.

#### Scenario: The audit of the lockfile
- **WHEN** `uv run pre-commit run uv-audit --hook-stage manual --all-files && uv run pre-commit run osv-scanner --hook-stage manual --all-files` runs
- **THEN** it reports no finding for `tar`

### Requirement: The osv-scanner hook honors the ignore file
The hook `osv-scanner` SHALL read `osv-scanner.toml`. An `osv-scanner` finding SHALL pass when an active `[[IgnoredVulns]]` entry names its advisory ID until a later day.

#### Scenario: Native ignore config filters findings
- **WHEN** `osv-scanner` audits the root lockfile and `osv-scanner.toml` holds an active ignore entry for a finding
- **THEN** `osv-scanner` exits 0

#### Scenario: One advisory has no entry
- **WHEN** the report holds an advisory that no active entry for its lockfile names
- **THEN** `osv-scanner` exits 1 and names the advisory

### Requirement: The audit hooks read the lockfiles
The hook `osv-scanner` SHALL run `osv-scanner scan source --lockfile package-lock.json` over the `package-lock.json` at the root, which pins OpenSpec and the packages of the UI bundle. The hook `uv-audit` SHALL run `uv audit` over the Python lockfile.

#### Scenario: The hook names the root lockfile
- **WHEN** `uv run pre-commit run osv-scanner --all-files --hook-stage manual` runs
- **THEN** it holds `osv-scanner scan source --lockfile package-lock.json`

#### Scenario: The hook runs only for a change of the lockfile
- **WHEN** `uv run pre-commit run osv-scanner --hook-stage manual --files package-lock.json` runs
- **THEN** it takes no file name, runs in the stage `manual` and matches `package-lock.json`
