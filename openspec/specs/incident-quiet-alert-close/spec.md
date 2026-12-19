# incident-quiet-alert-close Specification

## Purpose

The incident step closes an alert issue whose alert did not fire for 24 hours.

## Requirements

### Requirement: Close a quiet alert issue
The incident step SHALL close an open alert issue as completed when the alert has no series in the last 24 hours, `Watchdog` has a series, no open pull request closes the issue with a closing keyword, and no person reopened the issue in the last 24 hours. The comment SHALL name the query.

#### Scenario: Quiet alert
- **WHEN** the alert has no series in 24 hours and `Watchdog` has one
- **THEN** the issue is closed with a comment that names the query

#### Scenario: A condition fails
- **WHEN** the alert fires, `Watchdog` is absent, the issue has no alert marker, an open pull request closes it, or a person reopened it less than 24 hours ago
- **THEN** the issue stays open
