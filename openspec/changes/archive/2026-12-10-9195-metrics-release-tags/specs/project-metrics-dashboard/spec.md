## ADDED Requirements

### Requirement: A metrics round reads git in bounded calls
`get_release_cadence_metrics` SHALL read git only for the newest `limit` tags, and `get_item_releases` SHALL read the history with one `git log`. `collect_project_metrics_report` SHALL list the tags once for both. A tag that the history does not carry SHALL release no issue.

#### Scenario: Thirty tags with a limit of ten
- **WHEN** `get_release_cadence_metrics` runs on 30 tags with `limit=10`
- **THEN** it makes at most 21 git calls and returns the 10 newest releases with the dates, intervals and counts of a walk over every tag

#### Scenario: One pass over the history
- **WHEN** `get_item_releases` runs on a history with 2 tags and 3 closing commits
- **THEN** it makes one `git log` call, and each issue gets the first tag that holds its commit

#### Scenario: A tag outside the history
- **WHEN** a `v*` tag is in the tag list and no commit of the history carries it
- **THEN** the tag releases no issue and no error is raised

#### Scenario: One report
- **WHEN** `collect_project_metrics_report` runs on a repository with tags
- **THEN** the report lists the tags once
