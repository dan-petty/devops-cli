## ADDED Requirements

### Requirement: The cleanup skips a Valkey key that names no repository
The cleanup of absent repositories SHALL take a key under `roadmap:v1:*` for a repository only when its `owner/name` segment is a GitHub repository name. It SHALL skip each other key: no waiting record, no deletion and no error.

#### Scenario: A shared request window key is present
- **WHEN** the cleanup scans `roadmap:v1:*` and finds the shared request window key `roadmap:v1:limits:LIMITER/abc/all/4000/1/hour`, and a repository that the configuration does not name has a waiting record of 8 days
- **THEN** the cleanup completes with no `ValidationError`, deletes the keys and the clone of that repository, and the shared request window key stays

### Requirement: A full sweep gives the cleanup the data folder of the clone
`devops roadmap sweep` SHALL give the cleanup of absent repositories the data folder that the clone folder comes from, so that the cleanup deletes the clone of a removed repository after the 7-day wait.

#### Scenario: A removed repository has a clone folder and a waiting record older than 7 days
- **WHEN** `devops roadmap sweep` runs with no `--repo`, a repository that the configuration does not name has a waiting record older than 7 days, and its clone folder `roadmap/<owner>/<name>/clone` exists in the data folder
- **THEN** the command ends with status 0, the clone folder is gone, and the log holds no error of the cleanup
