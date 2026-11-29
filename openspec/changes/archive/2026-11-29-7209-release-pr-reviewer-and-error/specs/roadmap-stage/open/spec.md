## ADDED Requirements

### Requirement: Continue labels and marks when a reviewer request fails
When `_handle_new_pull` catches `(GitHubOperationError, GitHubUnauthenticatedError)` from `client.request_pull_reviewers`, the open step SHALL log a warning and continue applying labels and recording pull request marks.

#### Scenario: GitHub refuses the review request
- **WHEN** `client.request_pull_reviewers` raises `GitHubOperationError` while opening a new pull request
- **THEN** `_handle_new_pull` logs a warning, writes the pull request labels and PR marks, and returns `created`
