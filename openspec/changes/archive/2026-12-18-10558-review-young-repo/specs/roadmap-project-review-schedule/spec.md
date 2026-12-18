## ADDED Requirements

### Requirement: A week before the repository existed is not due
The due selector SHALL NOT select a week that starts before the time GitHub made the repository, because the repository has no commit at the start of that week and its review ends with an error on each run. `collect_due_reviews` SHALL read the creation time with the read of the visibility of the repository, in one request.

#### Scenario: A repository made inside a week
- **WHEN** a test gives a repository made on a Friday of `2026-W48` and no window index entry, with `now` in `2026-W50`
- **THEN** the selector returns `2026-W49` and `2026-W50` only, not `2026-W48`

#### Scenario: One read for the visibility and the creation time
- **WHEN** a test collects the due reviews of two repositories
- **THEN** each repository gets one `GET /repos/{owner}/{name}` and its creation time is the one of that answer
