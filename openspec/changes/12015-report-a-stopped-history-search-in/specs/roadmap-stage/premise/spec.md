# Spec Delta

## ADDED Requirements

### Requirement: A stopped name history search says so
When the `git log -n1` command of a missing identifier exits with a code other than 0, the stage probe SHALL write a line that says that the history search did not finish, and SHALL write `MESSAGES.roadmap.stage_probe_name_never` only when the command exits with code 0 and finds no commit.

#### Scenario: The text search of a name times out
- **WHEN** the probe of an issue that cites a name with no definition at the staging commit runs `git log -n1 -S<name>` and `git_result` returns `(124, "git command timed out after 15 seconds")`
- **THEN** the probe line holds the text of `MESSAGES.roadmap.stage_probe_name_search_failed` and holds no text of `MESSAGES.roadmap.stage_probe_name_never`

#### Scenario: The text search of a name fails with another code
- **WHEN** the probe runs `git log -n1 -S<name>` and `git_result` returns `(1, "fatal: bad revision")`
- **THEN** the probe line holds the text of `MESSAGES.roadmap.stage_probe_name_search_failed` and holds no text of `MESSAGES.roadmap.stage_probe_name_never`

### Requirement: A stopped path history search says so
When the `git log -n1` command of a missing path exits with a code other than 0, the stage probe SHALL write a line that says that the history search did not finish, and SHALL write `MESSAGES.roadmap.stage_probe_path_never` only when the command exits with code 0 and finds no commit.

#### Scenario: The removal search of a path times out
- **WHEN** the probe of an issue that cites a path that the staging commit lacks runs `git log -n1 --diff-filter=DR` for that path and `git_result` returns `(124, "git command timed out after 15 seconds")`
- **THEN** the probe line holds the text of `MESSAGES.roadmap.stage_probe_path_search_failed` and holds no text of `MESSAGES.roadmap.stage_probe_path_never`

### Requirement: A completed history search with no commit keeps its text
When the `git log -n1` command exits with code 0 and finds no commit, the stage probe SHALL write `MESSAGES.roadmap.stage_probe_name_never` for a name and `MESSAGES.roadmap.stage_probe_path_never` for a path, and SHALL write neither text of a stopped search.

#### Scenario: The command exits with code 0 and empty output
- **WHEN** the probe cites a name with no definition and a path that the staging commit lacks, and `git_result` returns `(0, "")` for each `git log -n1` command
- **THEN** the identifier line holds the text of `MESSAGES.roadmap.stage_probe_name_never` and the missing path line holds the text of `MESSAGES.roadmap.stage_probe_path_never`

### Requirement: The probe tells a stopped search from a search with no result
`_Run.newest_commit` SHALL return `None` when the `git log` command exits with a code other than 0, and SHALL return an empty text when the command exits with code 0 and finds no commit.

#### Scenario: A direct call with the two results
- **WHEN** a test calls `_Run.newest_commit` with a `git_result` double that returns `(1, "fatal: bad revision")`, and then with a double that returns `(0, "")`
- **THEN** the first call returns `None` and the second call returns `""`
