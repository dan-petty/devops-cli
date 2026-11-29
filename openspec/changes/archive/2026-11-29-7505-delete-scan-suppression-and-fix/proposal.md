# Proposal: #7505

## Why
Two security modules in `src/devops_cli/security/` duplicate open tools that already run in this repository with no workflow caller:
- `src/devops_cli/security/suppression.py` holds a YAML suppression policy loader (`--suppress` / `--show-suppressed`), while Trivy native ignore files (`.trivyignore.yaml` with `expired_at`) already track time-bounded accepted findings.
- `src/devops_cli/security/dependency_remediator.py` and `devops scan fix` wrap `uv lock --upgrade-package` and `npm update` with OSV queries, while Renovate already opens dependency upgrade pull requests.

## What Changes
- Remove `src/devops_cli/security/suppression.py`, `--suppress` and `--show-suppressed` on `devops scan injection`, `devops scan report`, and `devops scan sarif`, suppression fields/helpers in `src/devops_cli/security/pipeline.py` and `src/devops_cli/commands/scan.py`, and suppression-policy tests.
- Remove `src/devops_cli/security/dependency_remediator.py`, `devops scan fix`, `plan_scan_fix` in `src/devops_cli/security/scan_plans.py`, `VulnerabilityFixAction` and `VulnerabilityRemediationResult` in `src/devops_cli/models/vulnerability.py`, and dependency-remediator tests.
- Remove removed options and tools from MCP exposure (`path_confinement.py`, `generator.py`), help strings, snapshots, dry-run specs/tests, `tests/fixtures/swallowed_failures_ceilings.json`, `tests/module_durations.json`, and regenerated CLI and MCP documentation.

## Capabilities
- Removes `devops_cli.security.suppression`, `devops_cli.security.dependency_remediator`, `devops scan fix`, `--suppress`, and `--show-suppressed` from the CLI, MCP server schema, dry-run spec (`command-dry-run-class`), and generated docs (`security-scan-surface`).

## Impact
- `devops scan report`, `devops scan sarif`, and `devops scan injection` continue to run and report findings with no `--suppress` policy file.
- Renovate handles dependency upgrades and `.trivyignore.yaml` with `expired_at` handles time-limited Trivy ignores.

## Feasibility
Verified against the codebase on `origin/main`: `suppression.py`, `dependency_remediator.py`, `plan_scan_fix`, `scan_fix`, `--suppress`, and their tests and docs still exist and have no CI workflow caller.

## Existing Tool Considered
Trivy `.trivyignore.yaml` with `expired_at` (already used) covers accepted findings with an expiry. Renovate (already used) covers dependency upgrades and opens upgrade pull requests.
