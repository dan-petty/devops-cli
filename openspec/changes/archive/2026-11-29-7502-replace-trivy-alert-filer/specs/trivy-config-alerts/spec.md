## REMOVED Requirements

### Requirement: The filer lists the open Trivy-config alerts
**Reason**: GitHub code scanning alerts are the tracker; the issue filer was retired (#7502).

### Requirement: The filer groups the alerts by rule and path
**Reason**: GitHub code scanning alerts are the tracker; the issue filer was retired (#7502).

### Requirement: A group that an open issue names gets no new issue
**Reason**: GitHub code scanning alerts are the tracker; the issue filer was retired (#7502).

### Requirement: One run files a bounded number of issues
**Reason**: GitHub code scanning alerts are the tracker; the issue filer was retired (#7502).

### Requirement: The filed issue holds the rule, the path and the severity
**Reason**: GitHub code scanning alerts are the tracker; the issue filer was retired (#7502).

### Requirement: The workflow runs every day with the least permissions
**Reason**: `.github/workflows/trivy-config-alerts.yml` was deleted because `devops scan alerts` no longer files issues for code scanning alerts (#7502).

## MODIFIED Requirements

### Requirement: The policy names the judge and the time
`SECURITY.md` SHALL name who judges a new `Trivy-config` alert, the time in which it happens, the REST call `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}` to dismiss an alert, and the ignore file with its reason and expiry fields, with no `trivy-config-alerts.yml` workflow reference.

#### Scenario: The Trivy-config rule in the policy
- **WHEN** a test reads the `Trivy-config` rule of `SECURITY.md`
- **THEN** the rule names the owner for a CRITICAL alert within 24 hours, an agent for the other severities within 14 days, `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}`, and `.trivyignore.yaml` with `statement` and `expired_at`, and holds no `trivy-config-alerts.yml`

## ADDED Requirements

### Requirement: Alert filer module and command removed
The security package and CLI SHALL not provide `devops_cli.security.alert_filer` or `devops scan alerts`, and the repository SHALL hold no `.github/workflows/trivy-config-alerts.yml` workflow.

#### Scenario: The filer module and scan alerts command are absent
- **WHEN** code checks `importlib.util.find_spec("devops_cli.security.alert_filer")` or invokes `devops scan alerts`
- **THEN** `find_spec` returns `None` and the CLI exits non-zero as an unknown command
