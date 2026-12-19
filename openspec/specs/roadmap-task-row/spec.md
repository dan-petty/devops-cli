# roadmap-task-row Specification

## Purpose

The row `task` of the Service picks one ready `type/task` item for the task job.

## Requirements

### Requirement: The due check takes one free ready task item
The due check SHALL take the open item with the lowest number that has the label `type/task`, has the status `status/ready`, holds no `owner/*` claim and is not stopped, and SHALL take no build item.

#### Scenario: A task item and a build item are ready
- **WHEN** an item with `type/feat` and an item with `type/task` are both ready
- **THEN** the check takes the item with `type/task`

#### Scenario: A held item
- **WHEN** the only ready `type/task` item has the label `owner/human`
- **THEN** the check takes no item

### Requirement: The mode off makes no Job
The row SHALL create no Workflow when `roadmap.task.mode` is `off`, which is the default.

#### Scenario: The default mode
- **WHEN** the row runs with the default settings
- **THEN** no Workflow is created

### Requirement: The step ends planned
The command `devops roadmap step task` SHALL end with the result `planned` and SHALL make no model call and no write.

#### Scenario: A run of the step
- **WHEN** a person runs `devops roadmap step task --repo example-org/example-repo`
- **THEN** the output holds `"result": "planned"` and the store holds no job write
