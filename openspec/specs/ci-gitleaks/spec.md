# ci-gitleaks Specification

## Purpose

Scans staged commits and pull request ranges with gitleaks to block secret leaks before commit and merge while allowlisting test fixtures.

## Requirements

### Requirement: Gitleaks hook on commit
The repository MUST run the gitleaks scanner at the pre-commit stage of each commit.

#### Scenario: A staged test token stops the commit
- **WHEN** a file holding a synthetic secret outside allowlisted paths is staged and `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` runs
- **THEN** the command exits 1 and prints the gitleaks rule ID of the match

### Requirement: Gitleaks configuration accepts the test fixtures
The repository SHALL hold a `.gitleaks.toml` that extends the default rules and allowlists the paths of the test fixtures.

#### Scenario: A staged fake GitHub token in a test passes the hook
- **WHEN** a line holding a synthetic GitHub token is staged in `tests/security/test_security_gitleaks.py` and the hook runs with `--config .gitleaks.toml`
- **THEN** the hook exits 0 and reports `no leaks found`

### Requirement: Gitleaks scans the pull request range in CI
The `Static Analysis` job MUST install gitleaks and run it on the commits of the pull request range, and MUST fail on a finding.

#### Scenario: The workflow checks pass
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and reports no finding

### Requirement: Report scan runs Gitleaks from tree root with tree config
Non-isolated directory scans in `GitleaksScanner` (as invoked by `devops scan report`) SHALL pass `.` as the target path from the scanned tree root as `cwd`, and SHALL pass `--config <tree>/.gitleaks.toml` when that file exists and omit `--config` when it does not. Isolated review scans MUST continue using `CONST_REVIEW_SCAN_GITLEAKS_CONFIG` and an empty `--gitleaks-ignore-path`.

#### Scenario: Directory report scan with and without tree config
- **WHEN** `devops scan report --sarif` runs `gitleaks` on a tree with `.gitleaks.toml`, on a tree without `.gitleaks.toml`, and when an untrusted review runs in isolated mode
- **THEN** the tree with `.gitleaks.toml` invokes `gitleaks` with `cwd` at tree root, target `.`, and `--config <tree>/.gitleaks.toml`; the tree without `.gitleaks.toml` invokes `gitleaks` with `cwd` at tree root, target `.`, and no `--config`; and the isolated review keeps `CONST_REVIEW_SCAN_GITLEAKS_CONFIG`

### Requirement: Refuse .local hosts and device paths in commits
`.gitleaks.toml` SHALL define `local-network-name`, `local-network-name-python`, and `device-path` so `gitleaks` refuses staged or PR-range `.local` hosts and hardware device paths with redacted output while allowlisting `cluster.local`, Python `.local` attributes, Linux pseudo-devices, Bash socket prefixes, `CHANGELOG.md`, `tests/`, and `.gitleaks.toml`.

#### Scenario: Staged synthetic .local and hardware paths fail with redacted values
- **WHEN** a scratch clone stages a Markdown `.local` URL, a Python quoted `.local` host, a Python `.local` URL, or a hardware block device path under `/dev/` and runs `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml`
- **THEN** each scan exits 1, names its rule ID, and redacts the matched value

#### Scenario: Allowlisted constructs and paths pass
- **WHEN** a scratch clone stages Python attribute accesses and enum members ending in `local`, a cluster DNS name under `cluster.local`, pseudo-devices, Bash socket paths, `CHANGELOG.md`, a file under `tests/`, or the updated `.gitleaks.toml`
- **THEN** `gitleaks` exits 0 with no findings

#### Scenario: Rule 8 in SECURITY.md names the gitleaks rules
- **WHEN** `SECURITY.md` is searched for `local-network-name` and `device-path`
- **THEN** both rule names appear in rule 8 and the old unqualified person-review phrase is absent
