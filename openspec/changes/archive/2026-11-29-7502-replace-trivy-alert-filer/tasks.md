# Tasks

## 1. Behavior

- [x] 1.1 Add failing contract tests verifying `devops_cli.security.alert_filer` and `devops scan alerts` are absent
  - Verification: `$ uv run pytest tests/commands/test_scan.py`
- [x] 1.2 Extract `CodeScanningAlert` and `read_alert` to `security/code_scanning.py` and delete `alert_filer.py`, `scan alerts`, `.github/workflows/trivy-config-alerts.yml`, and their tests
  - Verification: `$ uv run pytest tests/commands/test_scan.py tests/roadmap/refine/test_roadmap_refine_alert.py tests/security/test_code_scanning.py tests/commands/test_scan_dry_run.py`

## 2. Documents

- [x] 2.1 Update `SECURITY.md`, regenerate CLI docs, and update `trivy-config-alerts` spec
  - Verification: `$ uv run devops docs check && uv run devops openspec check`
