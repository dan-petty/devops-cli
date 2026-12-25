# Spec delta: roadmap-task-row

## ADDED Requirements

### Requirement: A wait for a full window takes no time from the agent
The time limit of the agent SHALL NOT count the time in which a GitHub request of the step waits for a full shared request window. When a request meets a full window later than `CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS` after the start, the command `devops roadmap step task` SHALL end with exit status 75 and SHALL NOT stop the item. That time SHALL be before the deadline of the Workflow.

#### Scenario: A wait that is longer than the time limit
- **WHEN** the first read of the agent waits 75 seconds for a full window, the time limit is 1 minute, and the work needs less than 1 minute
- **THEN** the run gives an answer

#### Scenario: A window that stays full
- **WHEN** the hourly window stays full for the whole time of the step
- **THEN** the command ends with exit status 75, the store holds no job write, and the item is due

#### Scenario: A limit that work uses
- **WHEN** a request waits 75 seconds, and the agent then works longer than its time limit
- **THEN** the result is `stopped` and the item is not due on the same text
