# Spec Delta

## MODIFIED Requirements

### Requirement: The cleanup skips a Valkey key that names no repository
The cleanup of absent repositories SHALL take a key under `roadmap:v1:*` for a repository only when its `owner/name` segment is a GitHub repository name. It SHALL skip each other key: no waiting record, no deletion and no error.

#### Scenario: A shared request window key is present
- **WHEN** the cleanup scans `roadmap:v1:*` and finds the shared request window key `roadmap:v1:limits:LIMITER/abc/core/4000/1/hour`, and a repository that the configuration does not name has a waiting record of 8 days
- **THEN** the cleanup completes with no `ValidationError`, deletes the keys and the clone of that repository, and the shared request window key stays

### Requirement: The near-cap skip reads both hourly windows
`devops roadmap sweep` SHALL skip a low-priority row when less than 15% of the hourly window of `core` is free, or less than 15% of the hourly window of the requests that make content. `RequestWindows.remaining_ratio` SHALL give the smaller one of the two free parts, from 0 to 1.

#### Scenario: A full window of the content requests
- **WHEN** the hourly window of the content requests is full, and the hourly window of `core` has room
- **THEN** `remaining_ratio` gives 0, and the sweep skips the row `redeliver`
