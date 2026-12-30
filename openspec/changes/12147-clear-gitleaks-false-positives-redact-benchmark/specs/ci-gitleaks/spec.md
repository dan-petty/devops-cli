## MODIFIED Requirements

### Requirement: Refuse .local hosts and device paths in commits

`.gitleaks.toml` SHALL define `local-network-name`, `local-network-name-python`, and `device-path` so `gitleaks` refuses staged or PR-range `.local` hosts and hardware device paths with redacted output while allowlisting `cluster.local`, Python `.local` attributes, Linux pseudo-devices, Bash socket prefixes, `CHANGELOG.md`, `tests/`, `.gitleaks.toml`, and for `local-network-name` the packaged copy of Chart.js.

#### Scenario: Staged synthetic .local and hardware paths fail with redacted values

- **WHEN** a scratch clone stages a Markdown `.local` URL, a Python quoted `.local` host, a Python `.local` URL, or a hardware block device path under `/dev/` and runs `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml`
- **THEN** each scan exits 1, names its rule ID, and redacts the matched value

#### Scenario: Allowlisted constructs and paths pass

- **WHEN** a scratch clone stages Python attribute accesses and enum members ending in `local`, a cluster DNS name under `cluster.local`, pseudo-devices, Bash socket paths, `CHANGELOG.md`, a file under `tests/`, or the updated `.gitleaks.toml`
- **THEN** `gitleaks` exits 0 with no findings

#### Scenario: Rule 8 in SECURITY.md names the gitleaks rules

- **WHEN** `SECURITY.md` is searched for `local-network-name` and `device-path`
- **THEN** both rule names appear in rule 8 and the old unqualified person-review phrase is absent

#### Scenario: Only the copy of Chart.js may call a method named local

- **WHEN** a scratch clone stages a call of the method `local` of the object `e` in `assets/vendor/chart.umd.min.js` of `src/devops_cli/roadmap/project_review/`, then the same text in `assets/ui/devops-ui.iife.js`, then a synthetic GitHub token in the copy of Chart.js
- **THEN** the first scan exits 0, the second exits 1 with the rule `local-network-name`, and the third exits 1 with the rule `github-pat`

#### Scenario: A bytecode cache path is skipped

- **WHEN** a scratch folder holds the `.gitleaks.toml` of the repository, a file under a `__pycache__/` folder, and a loose file that ends in `.pyc` whose bytes hold a synthetic GitHub token, and `gitleaks dir . --config .gitleaks.toml --redact` runs there
- **THEN** the command exits 0 and reports no finding at a path ending in `.pyc` or under a `__pycache__/` folder

#### Scenario: The three narrow identifier locations pass

- **WHEN** `gitleaks dir . --config .gitleaks.toml --redact` runs on the repository
- **THEN** the command reports no finding in the web-search capability spec under `openspec/specs/`, in `src/devops_cli/config/constants.py`, or in `src/devops_cli/k8s/app_sources.py`

#### Scenario: Another name with the same dotted suffix stays refused

- **WHEN** a scratch clone stages a Markdown file and a Python file that each name a different host name ending in the same dotted suffix as the allowlisted identifiers, and `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` runs
- **THEN** each scan exits 1 and names the rule of its file type

#### Scenario: The calibration record names no device path

- **WHEN** `gitleaks dir . --config .gitleaks.toml --redact` runs on the repository
- **THEN** the command reports no finding in `docs/agent/archive/calibration-records.md`
