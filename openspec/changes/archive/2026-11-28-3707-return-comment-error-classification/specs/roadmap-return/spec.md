## ADDED Requirements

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
