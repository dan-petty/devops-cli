## MODIFIED Requirements

### Requirement: The implement line holds the counts of its own Job only
The write that records a new Job on its item SHALL clear `implement.tools`, `implement.brain` and `implement.repair_rounds`. The implement result line SHALL then hold `repair_rounds`, `tool_calls`, `tool_errors`, `tool_error_top`, `tool_error_class` and the `brain_*` fields only from the record that the runner of that Job wrote.

#### Scenario: A Job that left no result after an earlier Job
- **WHEN** the record of an item holds the tool counts and 2 repair rounds of an earlier Job, and the next Job of the item fails with no result
- **THEN** the result line of that Job holds `repair_rounds=0` and no `tool_calls`, `tool_errors`, `tool_error_top`, `tool_error_class` or `brain_*` field

#### Scenario: A Job that ended at the draft
- **WHEN** the runner of a Job recorded the result `drafted` with 37 tool calls and 2 tool errors
- **THEN** the result line holds `tool_calls=37` and `tool_errors=2`
