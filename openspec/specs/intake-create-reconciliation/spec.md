# intake-create-reconciliation Specification

## Purpose

Ensure `devops roadmap intake` never loses the issue number created by `create_issue` across create timeouts, concurrent placements by another writer, or post-create read/write failures.

## Requirements

### Requirement: Reconcile timed-out issue creation in GitHubRoadmapStore
When `GitHubRoadmapStore.create_issue` receives exit code 124 (timeout), it SHALL read the first page of `newest_issues_path` once and return the first open non-PR issue with the exact `title` and `source/*` label, sending zero additional create requests. If no open issue matches, it SHALL raise the create timeout error.

#### Scenario: Timed-out create matches newly opened issue
- **WHEN** `gh api -X POST repos/<owner>/<repo>/issues` returns exit code 124 and the newest issues page contains an open issue with the same `title` and `source/*` label
- **THEN** `create_issue` returns that issue with only one create call recorded

### Requirement: Print filed number immediately and count external placements
During `apply_intake` / `intake_cmd`, intake SHALL print `Filed #N.` as soon as `create_issue` returns an issue number and before subsequent writes run. When a subsequent write encounters `RoadmapItemChangedError` and a fresh store read shows a `priority/*` label already set on the issue, intake SHALL count the candidate as placed and preserve its filed number.

#### Scenario: Another writer places the newly created issue first
- **WHEN** `create_issue` returns `#4868` and another writer applies `priority/*` before local `set_field` runs
- **THEN** intake prints `Filed #4868.` and `Intake placed 1 item(s).` and exits 0

### Requirement: Report post-create failure without retry-creation guidance
When a read or write fails after `create_issue` returned `#N`, intake SHALL keep `#N` in `filed`, print `Filed #N.` with the failed step, omit the `"the next run tries them again"` retry prompt, and exit non-zero.

#### Scenario: Read after create times out
- **WHEN** `create_issue` returns `#6443` and a subsequent read of `#6443` exits 124
- **THEN** CLI output includes `Filed #6443.` and the failed step, omits `"the next run tries them again"`, and exits 1
