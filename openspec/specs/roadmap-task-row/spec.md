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

### Requirement: The step ends planned unless the mode is on
The command `devops roadmap step task` SHALL end with the result `planned`, and SHALL make no model call and no write, when `roadmap.task.mode` is `off` or `plan`.

#### Scenario: A run of the step
- **WHEN** a person runs `devops roadmap step task --repo example-org/example-repo` in the mode `plan`
- **THEN** the output holds `"result": "planned"` and the store holds no job write

### Requirement: The agent has read tools only
In the mode `on`, the command SHALL run one agent whose tools are the read tools of the investigation, and SHALL give it no write tool and no shell. The agent SHALL return a result with a finding, a verdict, sources and actions, and each action SHALL be a `comment`, a `file_issue` or an `update_issue` with the fields that it needs.

#### Scenario: The tool set
- **WHEN** the agent is built
- **THEN** no tool name is a write tool

#### Scenario: An invalid action
- **WHEN** the model returns an `update_issue` action with no issue number
- **THEN** the reply is refused and the model gets one retry

### Requirement: A stop proposes no action
A stop by `roadmap.task.token_budget`, by `roadmap.task.time_limit_minutes` or by a reply that never validates SHALL end the run with the result `stopped` and no reply.

#### Scenario: The token budget is spent
- **WHEN** the run uses more tokens than the budget
- **THEN** the result is `stopped` and no action is proposed

### Requirement: Code publishes the reply
In the mode `on`, code SHALL make every write of a reply, with the token of the permission set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`, after it masks the finding, the sources and each action text. It SHALL write one evidence comment with the job marker, then each action up to `roadmap.task.max_actions`, then close the item when the verdict is `answered` or return it to New when the verdict is `partly` or `cannot_answer`. A stop SHALL write nothing.

#### Scenario: An answered reply
- **WHEN** the reply has the verdict `answered`
- **THEN** the item holds one evidence comment and is closed as completed

#### Scenario: A partly answered reply
- **WHEN** the reply has the verdict `partly`
- **THEN** the item holds one evidence comment, is open and has the Status New

#### Scenario: A rerun after a partial write
- **WHEN** the step runs again after the comment and the actions were written
- **THEN** it adds no second comment and files no second issue

#### Scenario: A large report
- **WHEN** the text is over the comment limit
- **THEN** the full text goes to `publish_artifact` and the comment holds the key, or the comment says that the text is cut while artifacts are off

### Requirement: An update_issue action keeps the old body
When the publish step applies an `update_issue` action to an issue, it SHALL keep the existing body text and SHALL write the action text in a marked section after it, between one start marker and one end marker.

#### Scenario: An issue has a body and the action has new text
- **WHEN** the publish step applies an `update_issue` action with the body `new text` to an issue whose body is `old body`
- **THEN** the issue body holds `old body` before the start marker and the text `new text` between the start marker and the end marker

### Requirement: A rerun adds no second section
When the publish step applies the same `update_issue` action again, it SHALL replace the text between the start marker and the end marker in place and SHALL NOT add a second section.

#### Scenario: The same action runs two times
- **WHEN** the publish step applies the same `update_issue` action two times to the same issue
- **THEN** the issue body holds one start marker and one end marker, and the body after the second run equals the body after the first run

### Requirement: Changed text replaces only the marked section
When an `update_issue` action writes new text to an issue that already holds a marked section, the publish step SHALL replace only the text between the start marker and the end marker.

#### Scenario: A rerun has different action text
- **WHEN** the publish step applies an `update_issue` action with new text to an issue that already holds a marked section
- **THEN** the old body and the text outside the markers stay the same, and the text between the markers is only the new text
