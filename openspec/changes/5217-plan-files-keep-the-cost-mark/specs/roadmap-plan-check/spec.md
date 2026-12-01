## MODIFIED Requirements

### Requirement: Write, then read, keeps each fact of the files
For each valid proposal `p` whose texts hold no mark of the reader, `read_change(render_change(p))` SHALL equal `file_facts(p)`, and a read plan SHALL read back to itself. `FIELDS_NOT_IN_FILES` SHALL name the fields that no file holds: `summary`, `pull_request_body` and `weakened_checks`. A changed reference is no fact of the files, because the writer writes only the unchanged references.

#### Scenario: A changed reference is no fact of the files
- **WHEN** `render_change` writes a proposal with one changed and one unchanged reference
- **THEN** the reader gives only the unchanged reference, and `file_facts` gives the same

#### Scenario: Each kind reads back
- **WHEN** `render_change` writes a proposal with one `behavior`, `manifest` or `other` group
- **THEN** the reader gives the group with the same kind

#### Scenario: The cost mark and the line estimate read back
- **WHEN** `render_change` writes a proposal whose `builds_own` is true and whose group creates a path with an estimate of 40 lines
- **THEN** the reader gives `builds_own` true and the value 40 for that path, and `file_facts` gives the same

### Requirement: Plan-check measures each task group
`devops roadmap plan-check` SHALL measure each task group of the plan with `measure_groups`, the function of the stage job, on the tracked files of the pull request head, with the body of the issue as the store reads it for the stage job, with no record block. The measure SHALL count the line estimate that the reader gives each created path, so its figure equals the figure of the stage job for the same group.

#### Scenario: The figure equals the figure of the stage job
- **WHEN** a plan has a group that estimates one line for each file that it creates, and the budget is one token below the figure that `measure_groups` gives the stage job for that group
- **THEN** the `group-over-budget` problem holds that figure

#### Scenario: The record block of the issue is not in the figure
- **WHEN** the body of the issue ends with the record block of the jobs, and the budget is one token below the figure that the stage job gives for the same text with no block
- **THEN** the `group-over-budget` problem holds the figure of the stage job, and a budget equal to that figure gives no problem
