## ADDED Requirements

### Requirement: Signed pull request deliveries cache state under a separate key namespace
The webhook route MUST write the pull request state (`number`, `title`, `state`, `draft`, `head_ref`, `head_sha`, `labels`, `updated_at`) of a signed `pull_request` delivery under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>` before waking lanes, MUST NOT replace an entry when the delivery's `updated_at` is not newer, and MUST write nothing for a private or unknown repository.

#### Scenario: Signed pull request delivery writes before wake and respects newest-wins
- **WHEN** a signed `pull_request` delivery arrives for a public repository, followed by a delivery with an older `updated_at`
- **THEN** the brain holds the pull request entry before the lane wakes, under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>`, and the older delivery leaves the stored entry unchanged

### Requirement: Pull title reads use fresh cached pull request entries
`GitHubRoadmapStore.pull_title` SHALL return the cached title with zero GitHub requests when a fresh pull request entry exists, SHALL read GitHub and populate the entry on a miss or stale entry for public repositories, SHALL count hits and misses on `devops_cli_brain_cache_total`, SHALL fall back to GitHub when Valkey is offline, and SHALL leave `GitHubRoadmapStore.issue` returning `None` for pull requests.

#### Scenario: Fresh hit, miss, stale refresh, offline fallback, and private removal
- **WHEN** `pull_title` runs against a fresh entry, a miss, an expired entry, an offline Valkey tier, and a repository that turns private
- **THEN** fresh entries send zero GitHub requests and increment `hit`, misses/stale/offline read GitHub and increment `miss`, private repositories write no entry, and turning private removes existing pull request keys
