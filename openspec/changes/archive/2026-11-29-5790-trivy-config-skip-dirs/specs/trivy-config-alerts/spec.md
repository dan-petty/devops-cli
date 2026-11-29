# Delta for trivy-config-alerts

## ADDED Requirements

### Requirement: Trivy config scan skips third-party packages and test fixtures
`build_trivy_scan_cmd` and `TrivyConfigScanner.build_command` SHALL pass `--skip-dirs` once for each of `.venv`, `**/.venv`, `**/node_modules`, and `tests/fixtures` when `scan_type` is `config`, SHALL add no `--skip-dirs` for other scan types, and `.trivyignore.yaml` SHALL hold no entry under `tests/fixtures`.

#### Scenario: Config builders include all skip directories and omit them from fs scans
- **WHEN** `build_trivy_scan_cmd(Path("."), "config")` or `TrivyConfigScanner().build_command(target, cwd=target)` runs
- **THEN** `--skip-dirs` is passed once each for `.venv`, `**/.venv`, `**/node_modules`, and `tests/fixtures`, while `build_trivy_scan_cmd("src", "fs")` adds no `--skip-dirs`
