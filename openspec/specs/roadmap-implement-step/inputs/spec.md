# roadmap-implement-step/inputs Specification

## Purpose
The inputs of an implement step: the context window, the fixed inputs, the tasks file and its groups, the routes to documents, the test form of a task, and the rules of the prompt.

## Requirements

### Requirement: A group is a heading at the top level of the file
`parse_task_groups` SHALL take a `## <n>. <title>` heading as the start of a group only when the heading is at the top level of `tasks.md`. A heading inside a list item or a quote SHALL be text of that item.

#### Scenario: A heading in a list item
- **WHEN** `tasks.md` holds the group 1 and, after it, a list item `- ## 2. Extra` with a task under it
- **THEN** the parsed groups are the group 1 only

#### Scenario: A heading in a quote
- **WHEN** `tasks.md` holds a quote `> ## 2. Extra` after the group 1
- **THEN** the parsed groups are the group 1 only

### Requirement: A task group exposes the identifiers that it adds
`TaskGroup.added_names` of `src/devops_cli/roadmap/step_files.py` SHALL give the identifiers of the `Adds:` line of the group, each once, in file order, and SHALL give no name for a group with no such line.

#### Scenario: A task group with two added identifiers
- **WHEN** a group holds `Adds:` with `_delivery_title` and `_publish` in code spans
- **THEN** `TaskGroup.added_names` gives the two names in that order
