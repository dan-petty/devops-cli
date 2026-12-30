# Spec Delta

## MODIFIED Requirements

### Requirement: Each project series carries the repository of its snapshot
Each point of a `devops_cli_project_*` instrument SHALL carry the label `repo`, the casefolded `owner/name` of the report that holds the value, so the snapshots of two repositories never share a series.

#### Scenario: Two repositories in one process
- **WHEN** a test emits the report of `Example/One` with 2 stars and then the report of `Example/Two` with 7 stars, in one process
- **THEN** each `devops_cli_project_*` instrument has points with `repo=example/one` and points with `repo=example/two`, and the stars points are 2 for `example/one` and 7 for `example/two`

#### Scenario: A reader of the instruments
- **WHEN** a reader opens the description of `devops_cli_project_items` in `docs/TELEMETRY.md`
- **THEN** it names `repo` and each label of `PROJECT_ITEM_LABELS`, which are the labels that `devops gh metrics` sends
