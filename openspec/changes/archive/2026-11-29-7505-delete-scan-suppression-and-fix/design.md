# Design

## Decisions
- **Remove both redundant security modules and their full surface**: Delete `src/devops_cli/security/suppression.py` and `src/devops_cli/security/dependency_remediator.py` along with `scan_fix`, `plan_scan_fix`, `VulnerabilityFixAction`, `VulnerabilityRemediationResult`, `--suppress`, `--show-suppressed`, help strings, MCP path confinements (`scan_fix` and `scan_injection.suppress`), and MCP `scan_injection` allowlist entries for `suppress` and `show_suppressed`.
- **Keep `ScanReport`, `build_report`, and `report_from_findings` intact without policy state**: `build_report` and `report_from_findings` stop accepting `policy` and `ScanReport` drops `suppressed` and `expired_suppressions` while preserving `findings`, `clusters`, `counts`, `total`, `duplicates_removed`, `outcomes`, `dry_run`, and `requests`.
- **Regenerate docs and MCP snapshot**: Run `uv run devops docs generate` (or update `docs/CLI_REFERENCE.md`, `docs/commands/scan.md`, `docs/MCP_TOOLS.md`) and update the MCP listing snapshot so generated artifacts reflect the smaller command and tool surface.

## Rejected alternatives
- **Deprecate `--suppress` or `devops scan fix` with no-op shims**: Keeps dead code, unused models, and confusing options that duplicate `.trivyignore.yaml` and Renovate.
- **Keep `VulnerabilityRemediationResult` in `models/vulnerability.py`**: Leaves dead Pydantic models with no remaining caller in `src/`.
