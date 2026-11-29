# Design

## Decisions
- **Extract single-alert reader to `src/devops_cli/security/code_scanning.py`**: `roadmap/refine` reads individual code scanning alerts by number using `CodeScanningAlert` and `read_alert`. Moving those two definitions out of `alert_filer.py` lets `devops_cli.security.alert_filer` be removed completely (`find_spec` returns `None`) without breaking roadmap refinement.
- **Delete the filer, command, workflow, and tests**: Remove `alert_filer.py`, `devops scan alerts`, `plan_scan_alerts`, `.github/workflows/trivy-config-alerts.yml`, alert-filing constants/help/messages, `tests/security/test_alert_filer.py`, and `tests/commands/test_scan_alerts.py`.
- **Replace the workflow section in `SECURITY.md`**: Remove references to `.github/workflows/trivy-config-alerts.yml` and `devops scan alerts`, and state the REST call `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}` (`state`, `dismissed_reason`, `dismissed_comment`) alongside fixing the file or adding a dated `.trivyignore.yaml` entry (`statement`, `expired_at`).

## Rejected alternatives
- **Keep `devops scan alerts` without the cron workflow**: Leaves uncalled issue-filing code in the CLI.
- **Keep `alert_filer.py` only for `read_alert`**: Fails the requirement that `devops_cli.security.alert_filer` is removed.
