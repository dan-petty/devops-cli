# Proposal: #7502

## Why
In #7502, `src/devops_cli/security/alert_filer.py` and `.github/workflows/trivy-config-alerts.yml` copy open `Trivy-config` code scanning alerts into GitHub issues (`devops scan alerts`), creating a second tracker alongside each code scanning alert that drifts out of sync. Over 30 days, agents filed 85 triage issues and closed 40 as not planned. GitHub code scanning alerts already hold the state, rule, file, history, and dismissal workflow.

## What Changes
- Move `CodeScanningAlert` and `read_alert` (used by `roadmap/refine`) into `src/devops_cli/security/code_scanning.py` and delete `src/devops_cli/security/alert_filer.py`.
- Remove `.github/workflows/trivy-config-alerts.yml`, the `devops scan alerts` command, `plan_scan_alerts`, unused alert-filer constants/help/messages, `tests/security/test_alert_filer.py`, and `tests/commands/test_scan_alerts.py`.
- Update `SECURITY.md` (`Judging a Trivy-config Alert`) to document fixing the file, dismissing the alert via `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}` with `state`, `dismissed_reason`, and `dismissed_comment`, or adding a time-limited `.trivyignore.yaml` entry with `expired_at`.
- Regenerate CLI documentation so `devops scan alerts` is removed from `docs/CLI_REFERENCE.md` and `docs/commands/scan.md`.

## Capabilities
- Updates `trivy-config-alerts` in `openspec/specs/trivy-config-alerts/spec.md` to retire the issue filer and workflow while keeping `.trivyignore.yaml`, `trivy config` ignore rules, and the updated code-scanning alert guidance in `SECURITY.md`.

## Impact
- Code scanning alerts on GitHub serve as the single tracker for `Trivy-config` findings; `devops roadmap refine` retains single-alert lookup via `devops_cli.security.code_scanning`.
- Open `fix(security): judge Trivy-config ...` issues can be closed as not planned by a person after merge with links to their code scanning alerts.

## Feasibility
Verified against the codebase on `origin/main`: `alert_filer.py`, `scan_alerts`, `plan_scan_alerts`, `.github/workflows/trivy-config-alerts.yml`, `SECURITY.md`, and their tests all exist. Fits in one pull request.

## Existing Tool Considered
GitHub code scanning alerts (already populated by the Trivy SARIF upload in CI) track alert state, rule, file, and dismissal with reason; `.trivyignore.yaml` with `expired_at` covers time-bounded ignores.
