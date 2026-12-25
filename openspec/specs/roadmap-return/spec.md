# roadmap-return Specification

## Purpose

Returning an unbuildable leaf roadmap item to New with evidence while rejecting trackers (`type/epic` or sub-issues) with actionable open sub-issue and related-issue guidance.

## Requirements

### Requirement: Return refuses trackers and names actionable sub-issues and related issues
`plan_return` and `devops roadmap return` SHALL refuse any item for which `item.is_tracker` is true (`sub_issues > 0` or label `type/epic`) with `DevOpsCLIError` without writing comments or changing labels. When open sub-issues or open related `#<number>` references in person-written body text exist, the error message SHALL name them; otherwise it SHALL advise closing the delivered tracker or filing sub-issues. Non-tracker items SHALL remain returnable with the same reads and writes.

#### Scenario: Return refuses a tracker with open sub-issues and related links
- **WHEN** `plan_return` or `devops roadmap return` is invoked on a tracker that has open sub-issue `#12` and open related issue `#15` referenced in its body
- **THEN** the call fails with exit code 1 (`DevOpsCLIError`), writes no comment or label change, and names `#12` and `#15` in the error message

#### Scenario: Return refuses an epic tracker with no open sub-issues
- **WHEN** `plan_return` or `devops roadmap return` is invoked on a `type/epic` item that has zero open sub-issues and no open related issues
- **THEN** the call fails with `DevOpsCLIError`, writes nothing, and tells the caller to close the tracker if delivered or file sub-issues instead

### Requirement: Return clears implement run keys
`apply_return` (used by `devops roadmap return`) SHALL clear implement run keys (`implement.job`, `implement.job_state`, `implement.stopped`, `implement.failure`, `implement.left_action`, `implement.check`, `implement.branch`, `implement.pr`, `implement.cancel_try`, and related run delivery keys) by default when returning an item to `New`. With `clear_implement` false it SHALL clear only the keys that its caller names.

#### Scenario: Manual return clears the implement record
- **WHEN** an item holds `implement.job`, `implement.stopped`, `implement.failure`, `implement.branch`, and `implement.pr` and `apply_return` runs from `plan_return`
- **THEN** those implement keys are cleared from the returned item's job record

#### Scenario: A returned item holds no cancel try
- **WHEN** an item holds `implement.cancel_try` and `apply_return` runs from `plan_return` with the default `clear_implement`
- **THEN** `implement.cancel_try` is cleared from the returned item's job record

### Requirement: Refused comment login names its fix
`GitHubRoadmapStore.comment` and `devops roadmap return` SHALL report an HTTP 401 comment refusal with `GitHubUnauthenticatedError` naming `401`, `gh auth login`, and `GH_TOKEN` and exiting `1`.

#### Scenario: The session login is refused
- **WHEN** the `gh api` comment write exits nonzero with `HTTP 401` on stderr
- **THEN** the error and CLI output hold `401`, `gh auth login`, and `GH_TOKEN`, and exit code is `1`

### Requirement: Refused App comment names issues write
`GitHubRoadmapStore.comment` SHALL report an HTTP 403 `Resource not accessible by integration` refusal by raising `GitHubScopeError` whose message holds `issues: write` and `HTTP 403`.

#### Scenario: The token has no issues write
- **WHEN** the `gh api` comment write exits nonzero with `gh: Resource not accessible by integration (HTTP 403)`
- **THEN** the store raises `GitHubScopeError` naming `issues: write` and `HTTP 403`

### Requirement: Refused comment leaves Status unchanged
`apply_return` and `devops roadmap return` MUST NOT write the Status label when posting the evidence comment raises `GitHubScopeError`.

#### Scenario: Comment write is refused before Status write
- **WHEN** posting the evidence comment fails with `GitHubScopeError`
- **THEN** no PATCH or Status label write is sent and `devops roadmap return` exits `1`
