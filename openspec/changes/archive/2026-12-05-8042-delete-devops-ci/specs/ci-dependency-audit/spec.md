## ADDED Requirements

### Requirement: The osv-scanner hook honors the ignore file
The hook `osv-scanner` SHALL read `osv-scanner.toml`. An `osv-scanner` finding SHALL pass when an active `[[IgnoredVulns]]` entry names its advisory ID until a later day.

#### Scenario: Native ignore config filters findings
- **WHEN** `osv-scanner` audits the root lockfile and `osv-scanner.toml` holds an active ignore entry for a finding
- **THEN** `osv-scanner` exits 0

#### Scenario: One advisory has no entry
- **WHEN** the report holds an advisory that no active entry for its lockfile names
- **THEN** `osv-scanner` exits 1 and names the advisory

### Requirement: The audit hooks read the lockfiles
The hook `osv-scanner` SHALL run `osv-scanner scan source --lockfile package-lock.json` over the `package-lock.json` at the root, which pins OpenSpec and Style Dictionary. The hook `uv-audit` SHALL run `uv audit` over the Python lockfile.

#### Scenario: The hook names the root lockfile
- **WHEN** a test reads the `entry` of the hook `osv-scanner` in `.pre-commit-config.yaml`
- **THEN** it holds `osv-scanner scan source --lockfile package-lock.json`

#### Scenario: The hook runs only for a change of the lockfile
- **WHEN** a test reads the hook `osv-scanner`
- **THEN** it takes no file name, runs in the stage `manual` and matches `package-lock.json`

## MODIFIED Requirements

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

## REMOVED Requirements

### Requirement: An npm audit finding with an active ignore entry passes
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "The osv-scanner hook honors the ignore file".

### Requirement: Audit reads the root npm lockfile
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "The audit hooks read the lockfiles".
