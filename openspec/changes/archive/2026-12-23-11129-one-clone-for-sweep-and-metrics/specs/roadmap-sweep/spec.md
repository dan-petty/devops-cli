## ADDED Requirements

### Requirement: One clone of a repository serves the sweep, the metrics job and the cleanup
`ensure_checkout`, `devops roadmap metrics` and `cleanup_absent_repositories` SHALL get the clone folder of a repository from `repo_clone_path`: `roadmap/<owner>/<name>/clone` in the data folder, with the owner and the name in lower case.

#### Scenario: The metrics after a sweep
- **WHEN** a sweep clones `Example/Roadmap`, which has two release tags, and `devops roadmap metrics` then runs on the same data folder
- **THEN** `devops_cli_project_commits` has one point for each of the two tags

#### Scenario: The cleanup after a sweep
- **WHEN** a sweep cloned `Example/Roadmap`, and `cleanup_absent_repositories` finds that repository absent for 8 days
- **THEN** it deletes the clone that the sweep made, and keeps the clone of each other repository

### Requirement: The metrics job writes no ref of the shared clone
`devops roadmap metrics` SHALL run no `git fetch` in the clone of a repository, because a sweep can fetch in that clone at the same time. The check for items that wait behind the stage or implement limit SHALL read the branches that the last fetch left in the clone.

#### Scenario: The branches moved since the sweep
- **WHEN** a Staged item and a Ready item are due, `main` and the staged branch moved on `origin` since the sweep, and `devops roadmap metrics` runs
- **THEN** `devops_cli_roadmap_stalled_items` has its points, and each ref of the clone is as the sweep left it

### Requirement: Metrics with no clone fail
The metrics of a repository SHALL fail with an error that names the repository and the folder when the folder holds no clone. They SHALL send no gauge for that repository.

#### Scenario: No sweep made a clone
- **WHEN** `devops roadmap metrics` runs on a data folder with no clone
- **THEN** the log names the repository and the folder, no `devops_cli_project_stars` point arrives, and the command ends with status 1

### Requirement: The cleanup needs a repository list
`cleanup_absent_repositories` SHALL change no key and no clone when its list of configured repositories is empty or holds a name that is no repository.

#### Scenario: An empty list
- **WHEN** `cleanup_absent_repositories` gets an empty list, and a repository has a waiting key of 8 days
- **THEN** each key and the clone of that repository stay
