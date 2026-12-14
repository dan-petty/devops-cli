# trivy-config-alerts Specification

## Purpose
How GitHub code scanning tracks open `Trivy-config` alerts after removing `devops scan alerts` *(example)* and its daily workflow, the rule of `SECURITY.md` that names the judge and the time, and the ignore file that the `trivy config` scan reads (#7502).

## Requirements

### Requirement: The policy names the judge and the time
`SECURITY.md` SHALL name who judges a new `Trivy-config` alert, the time in which it happens, the REST call `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}` to dismiss an alert, the reasons and the limits of a dismissal by an agent, and the ignore file with its reason and expiry fields, with no `trivy-config-alerts.yml` workflow reference.

#### Scenario: The Trivy-config rule in the policy
- **WHEN** a test reads the `Trivy-config` rule of `SECURITY.md`
- **THEN** the rule names an agent as the judge of a CRITICAL alert within 24 hours and of each other severity within 14 days, and the owner as the one who accepts the risk of a CRITICAL alert, a `won't fix` dismissal and each risk past 14 days. It allows a dismissal of any severity only as `false positive` with evidence, `used in tests` only for MEDIUM or LOW, a review by a second agent before the dismissal of a HIGH or CRITICAL alert, and at most 10 dismissals in a run. It names `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}`, and `.trivyignore.yaml` with `statement` and `expired_at`, and holds no `trivy-config-alerts.yml`

### Requirement: The IaC scan reads the ignore file with an expiry
The `trivy config` scan SHALL name `.trivyignore.yaml` of its directory with `--ignorefile` when that file exists, and it SHALL name no ignore file when it does not.

#### Scenario: A directory with the file
- **WHEN** the scan starts in a directory that holds `.trivyignore.yaml`
- **THEN** the command holds `--ignorefile` and the path of that file, and Trivy hides a finding of an entry whose `expired_at` is later than today

### Requirement: Trivy config scan skips virtual environments
`TrivyConfigScanner.build_command` SHALL pass `--skip-dirs .venv` and `--skip-dirs **/.venv` so `trivy config` skips root and nested `.venv` directories when scanning a checkout.

#### Scenario: Config scan arguments exclude virtualenv directories
- **WHEN** `TrivyConfigScanner().build_command(target, cwd=target)` builds arguments for a configuration scan
- **THEN** the argument list includes `--skip-dirs` for `.venv` and `**/.venv`, while `TrivyScanner().build_command(target, cwd=target)` adds neither

### Requirement: Trivy config scan skips third-party packages and test fixtures
`build_trivy_scan_cmd` and `TrivyConfigScanner.build_command` SHALL pass `--skip-dirs` once for each of `.venv`, `**/.venv`, `**/node_modules`, and `tests/fixtures` when `scan_type` is `config`, SHALL add no `--skip-dirs` for other scan types, and `.trivyignore.yaml` SHALL hold no entry under `tests/fixtures`.

#### Scenario: Config builders include all skip directories and omit them from fs scans
- **WHEN** `build_trivy_scan_cmd(Path("."), "config")` or `TrivyConfigScanner().build_command(target, cwd=target)` runs
- **THEN** `--skip-dirs` is passed once each for `.venv`, `**/.venv`, `**/node_modules`, and `tests/fixtures`, while `build_trivy_scan_cmd("src", "fs")` adds no `--skip-dirs`

### Requirement: Alert filer module and command removed
The security package and CLI SHALL not provide `devops_cli.security.alert_filer` or `devops scan alerts` *(example)*, and the repository SHALL hold no `.github/workflows/trivy-config-alerts.yml` workflow.

#### Scenario: The filer module and scan alerts command are absent
- **WHEN** code checks `importlib.util.find_spec("devops_cli.security.alert_filer")` or invokes `devops scan alerts` *(example)*
- **THEN** `find_spec` returns `None` and the CLI exits non-zero as an unknown command

### Requirement: The config scan reads the check data of the repository
The root file `trivy.yaml` SHALL give `trivy config` the data directory `.trivy/data` with the key `rego.data`, so that each `trivy config` run from the root reads the same check data. The file `.trivy/data/ksv0125.yaml` SHALL set `ksv0125.trusted_registries` to `ghcr.io`, and `.trivyignore.yaml` SHALL hold no KSV-0125 entry for an image from `ghcr.io`.

#### Scenario: An image from ghcr.io passes KSV-0125
- **WHEN** `trivy config` runs from the root of the repository on a manifest with an image from `ghcr.io`, as in the live check `uv run devops scan report -s trivy-config --format json`
- **THEN** the output holds no KSV-0125 finding for that image

#### Scenario: An image from another registry fails KSV-0125
- **WHEN** `trivy config` runs from the root of the repository on a manifest with an image from `docker.io`
- **THEN** the output holds a KSV-0125 finding for that image

### Requirement: An ignore entry past the agent limit names the owner decision
An entry of `.trivyignore.yaml` whose `expired_at` is past the agent limit of 14 days SHALL name the owner decision in its `statement`, with the date of the decision and the issue that records it. Each `statement` SHALL be a quoted YAML scalar, so that YAML reads its full text.

#### Scenario: Each statement holds the full owner decision
- **WHEN** an agent runs `uv run python -c "import yaml; print(yaml.safe_load(open('.trivyignore.yaml')))"` from the root of the repository
- **THEN** the `statement` of each KSV-0020, KSV-0021, KSV-0048 and KSV-0125 entry ends with `owner decision 2026-12-12 on #9386: renew to 2027-03-12`

### Requirement: The renewed entries end on the owner date
The KSV-0020, KSV-0021 and KSV-0048 entries of the `roadmap-service` manifests and the KSV-0125 entry of `k8s/devops/browser-relay/deployment.yaml` SHALL end on 2027-03-12, the date of the owner decision of 2026-12-12 on #9386.

#### Scenario: The scan hides the renewed findings until the owner date
- **WHEN** an agent runs the live check `uv run devops scan report --scanner trivy --scanner trivy-config --format json` from the root of the repository before 2027-03-09
- **THEN** the command exits 0, its `expiring_ignores` list is empty, and its findings hold no KSV-0020, KSV-0021 or KSV-0048 finding for the 3 files of the `roadmap-service` entries and no KSV-0125 finding for `k8s/devops/browser-relay/deployment.yaml`

#### Scenario: A scan with no ignore file shows the findings
- **WHEN** `trivy config .` runs from the root of the repository with `--ignorefile /dev/null`
- **THEN** the output holds KSV-0020 and KSV-0021 for the 2 `roadmap-service` workloads, KSV-0048 for `k8s/devops/roadmap-service/role.yaml` and KSV-0125 for `k8s/devops/browser-relay/deployment.yaml`
