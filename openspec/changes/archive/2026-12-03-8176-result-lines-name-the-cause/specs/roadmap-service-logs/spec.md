## ADDED Requirements

### Requirement: A failed implement Job with no result logs the class of its end
The implement report SHALL give a Job that has the condition Failed and left no `implement.result` the failure class of its pod end and its log on the result line, also when it stops nothing because the item is closed, claimed, or in a Status that is no stop. It SHALL write no stop and no comment for such an item. A stop on record SHALL keep its class.

#### Scenario: A killed Job of an item that closed during the run
- **WHEN** the pull request of an item merged during the run, the container `agent` of its Job ended with exit status 137 and the reason `OOMKilled`, and the Job left no result
- **THEN** the result line holds `result=stopped`, `class=oom` and `infra=true`, and the record of the item holds no `implement.stopped`

### Requirement: The implement line holds the counts of its own Job only
The write that records a new Job on its item SHALL clear `implement.tools` and `implement.repair_rounds`. The implement result line SHALL then hold `repair_rounds`, `tool_calls`, `tool_errors`, `tool_error_top` and `tool_error_class` only from the record that the runner of that Job wrote.

#### Scenario: A Job that left no result after an earlier Job
- **WHEN** the record of an item holds the tool counts and 2 repair rounds of an earlier Job, and the next Job of the item fails with no result
- **THEN** the result line of that Job holds `repair_rounds=0` and no `tool_calls`, `tool_errors`, `tool_error_top` or `tool_error_class`

#### Scenario: A Job that ended at the draft
- **WHEN** the runner of a Job recorded the result `drafted` with 37 tool calls and 2 tool errors
- **THEN** the result line holds `tool_calls=37` and `tool_errors=2`

### Requirement: The refine line names each failed check of a job failure
A refine attempt whose job failed SHALL write each failed check as a name `failed_<n>` of its result line: each failed part of a form check first, then the value of each other check of `JobCheck`. A line whose failure holds no form check SHALL keep `class=none`.

#### Scenario: A check that is no form check
- **WHEN** a refine round fails with the check `missing_source`, `unanswered_question`, `investigation_stopped` or `judge_refused`
- **THEN** the result line holds `class=none` and the name of the check in a name `failed_<n>`, such as `failed_1=missing_source`

#### Scenario: A form check beside another check
- **WHEN** a refine round fails with an empty `then` of the first criterion and a fact that no source answers
- **THEN** the result line holds `class=form_check`, `failed_1=acceptance_criteria.0.then` and `failed_2=missing_source`

### Requirement: A dry run of a fix Job logs no result line
The watch row SHALL write no `roadmap job result:` line for a fix-checks or fix-conflict Job that ended with the result `planned`, and SHALL still write the outcome in the Job annotation `roadmap.devops-cli/outcome`.

#### Scenario: A fix-conflict Job of mode plan
- **WHEN** a fix-conflict Job of mode `plan` ends with the result line `planned`
- **THEN** the round reports the outcome `planned`, writes the annotation, and writes no `roadmap job result:` line

#### Scenario: A fix-conflict Job with another result
- **WHEN** a fix-conflict Job ends with the result line `stopped`
- **THEN** the round writes one result line with `job=fix_conflict` and `result=stopped`
