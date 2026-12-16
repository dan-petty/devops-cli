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

### Requirement: The domain hook refuses a staged file
The hook `gitleaks-domain` of the stage `pre-commit` MUST refuse a staged change that names the configured domain in any path, `tests/` included, and MUST show no match of the domain.

#### Scenario: A staged file under tests
- **WHEN** a scratch clone sets `GITLEAKS_DOMAIN_CONFIG` to a gitleaks config whose one rule names `example.com`, stages `tests/a.txt` and `b.txt` that hold `example.com`, and runs `pre-commit run gitleaks-domain`
- **THEN** the hook exits 1, names `tests/a.txt` and `b.txt`, and prints no `example.com`

### Requirement: The domain hook passes a staged file that names no domain
The hook MUST pass a staged change that names no configured domain.

#### Scenario: A clean staged file
- **WHEN** the scratch clone stages `c.txt` that holds `example.org` and runs `pre-commit run gitleaks-domain` with the same config
- **THEN** the hook exits 0

### Requirement: The domain step refuses a pull request range
The step "Run gitleaks on the configured domain in the pull request range" of the job `static` MUST refuse a pull request range of this repository that names the configured domain in any path, `tests/` included, and MUST show no match of the domain.

#### Scenario: A pull request range
- **WHEN** a scratch clone sets `GITLEAKS_CONFIG_TOML` to a gitleaks config whose one rule names `example.com`, commits `tests/a.txt` and `b.txt` that hold `example.com`, and runs `gitleaks git --log-opts="<base>..<head>" --redact --verbose`
- **THEN** the command exits 1, names `tests/a.txt` and `b.txt`, and prints no `example.com`

### Requirement: A missing private config warns
The hook and the step MUST warn when their private config is absent or empty, and MUST NOT pass with no line that names the missing config.

#### Scenario: No config on a fresh clone and on a fork pull request
- **WHEN** a scratch clone runs `pre-commit run gitleaks-domain` with `GITLEAKS_DOMAIN_CONFIG` unset, and runs the command of the step with an empty `GITLEAKS_CONFIG_TOML`
- **THEN** each command exits 0 and prints a warning that names the variable of its config

### Requirement: The repository tracks no private config and no domain
The repository MUST NOT track the private gitleaks config or the configured domain.

#### Scenario: The private config path stays out of git
- **WHEN** the check runs `git check-ignore .data/gitleaks/domain.toml` and `git ls-files .data/gitleaks/`
- **THEN** `git check-ignore` exits 0, and `git ls-files` prints no path

### Requirement: Devcontainer setup writes the gitleaks-domain config or warns when off

When `devops devcontainer post-start` runs and user configuration sets a domain (`k8s.domain`, `cloudflare.domain`, or `domain`), setup SHALL write `.data/gitleaks/domain.toml` with mode `0600` containing one standalone `configured-domain` rule and no `[extend]` or `[allowlist]`, without printing the domain value. When no domain is configured, setup SHALL print one notice stating that the `gitleaks-domain` hook check is off and SHALL not write `.data/gitleaks/domain.toml`.

#### Scenario: Devcontainer setup with a configured domain catches a staged leak
- **WHEN** `k8s.domain` is set to `example.com` and `devops devcontainer post-start` runs on a workspace
- **THEN** `.data/gitleaks/domain.toml` is created with mode `0600` and no `[extend]` section
- **AND** output does not contain `example.com`
- **AND** `gitleaks git --pre-commit --redact --staged --config .data/gitleaks/domain.toml` fails on a staged file under `tests/` containing `example.com` and passes on a staged file containing `example.org`

#### Scenario: Devcontainer setup without a configured domain prints one notice
- **WHEN** no domain is configured and `devops devcontainer post-start` runs on a workspace
- **THEN** output includes a single warning stating that the `gitleaks-domain` hook check is off
- **AND** `.data/gitleaks/domain.toml` is not created

### Requirement: The domain hook finds its config in a linked worktree
When `GITLEAKS_DOMAIN_CONFIG` is unset and the checkout has no non-empty `.data/gitleaks/domain.toml`, the hook `gitleaks-domain` SHALL use `.data/gitleaks/domain.toml` of the main checkout, the parent of the common git directory. The variable and the own file of the checkout SHALL keep their priority. When no file is readable, the hook SHALL print the warning that names the path and the variable, and exit 0.

#### Scenario: A staged file in a linked worktree
- **WHEN** a scratch repository holds the `.pre-commit-config.yaml` of this repository, its main checkout has an ignored `.data/gitleaks/domain.toml` with one rule for `example.org`, a linked worktree of it stages `a.txt` that holds `example.org`, and `pre-commit run gitleaks-domain` runs in the worktree with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook exits 1, names `a.txt` and prints no warning that the config is unreadable
