# Spec Delta

## ADDED Requirements

### Requirement: Explain names the entries and the origin of each filter
`devops roadmap explain <issue>` SHALL print one line with the entries of the stage filter, the entries of the implement filter and the origin of the filter: `process settings` with no `--filter` option, else `--filter`. An entry SHALL read `family=value`, in the order of the families with the values of one family sorted; an empty filter SHALL read `none`.

#### Scenario: The filter of the process settings
- **WHEN** `explain_item` runs for an open item with no `--filter` option, with `roadmap.stage.filter` equal to `status=ready` and `roadmap.implement.filter` equal to `status=ready`, `status=planned`
- **THEN** the report holds the line `Filters (process settings): stage status=ready; implement status=planned, status=ready.`

#### Scenario: The filter of the command-line option
- **WHEN** `devops roadmap explain 5332 --filter status=ready --filter type=bug` runs for a Ready item with the labels `type/chore` and `status/ready`
- **THEN** the report holds the line `Filters (--filter): stage status=ready, type=bug; implement status=ready, type=bug.`, and the stage line reads `Stage job: no. The filter takes type bug. The item has type chore.`

#### Scenario: An item that is no item of the roadmap
- **WHEN** `devops roadmap explain <issue> --filter status=ready` runs for a closed issue or for a number that is no item
- **THEN** the report holds the line `Filters (--filter): stage status=ready; implement status=ready.` and the three jobs are `no`

### Requirement: The filter line holds the implement entries before the effort set
The implement entries of the `Filters` line SHALL be the entries of the filter that the implement job received, before the effort set of the job applies.

#### Scenario: An implement filter with no effort entry
- **WHEN** `devops roadmap explain` runs with `roadmap.implement.filter` equal to `status=ready`, `status=planned` and `roadmap.implement.effort` equal to `low`, `medium`
- **THEN** the implement entries of the line are `status=planned, status=ready` and name no effort entry, and the effort line names `low,medium`

### Requirement: The report line keeps the order of the other lines
The `Filters` line SHALL sit in the header block of the report, before the job verdicts, and SHALL NOT move the effort line or the follow line.

#### Scenario: The effort line stays second to last
- **WHEN** `render_explanation` renders an explanation of an item whose stage filter and implement filter are not empty
- **THEN** the `Filters` line is above the blank line and the job lines, and the effort line is the second-to-last line of the report

### Requirement: The workflow document and the help name the origin of the filter
`docs/ROADMAP_WORKFLOW.md` SHALL state that `devops roadmap explain` uses the filter settings of the process that runs it, and SHALL name `--filter` for the check of an Item against the filter of the Service. `HELP.roadmap.explain` SHALL name the `Filters` line and `--filter`, and SHALL NOT say that the command uses the filter of the Service.

#### Scenario: The workflow document and the command help are valid
- **WHEN** `docs/ROADMAP_WORKFLOW.md` and the help text of `devops roadmap explain` are updated in the pull request
- **THEN** `uv run pre-commit run rumdl-check --all-files` and `uv run devops docs check` pass, the document states that `explain` uses the filter settings of its process and names `--filter` for the filter of the Service, and `docs/CLI_REFERENCE.md` holds the same statement from the help text
