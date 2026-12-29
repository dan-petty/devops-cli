## ADDED Requirements

### Requirement: The agent phase checks the plan and repairs it one time
After the stage agent ends, the agent phase SHALL run the search and the confirm run of `review_confirm` on a commit of the base with the change folder. When the confirm run confirms a blocking defect, the same agent SHALL get the defects one time, with the messages of its run. No second check SHALL follow. A Kilo run, a plan with a false premise, and a run with less than `CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS` of its budget left SHALL have no check.

#### Scenario: A plan that misses a caller
- **WHEN** the check confirms that a caller gives a wrong result with the plan as written
- **THEN** the agent gets that defect in one more run, and the patch holds the repaired plan

#### Scenario: A sound plan
- **WHEN** the check confirms no blocking defect
- **THEN** the agent gets no second run, and the patch holds the plan as the agent wrote it

#### Scenario: An edit outside the change folder
- **WHEN** the clone holds an edit of the agent outside the change folder and the check reads that file
- **THEN** the check gets the text of the base

#### Scenario: Too little time
- **WHEN** the plan is written and less than the least time of the check is left
- **THEN** the phase makes no check, and the patch holds the plan

### Requirement: A failed plan check holds no plan back
A check that raises SHALL leave the end of the phase as it is, and the patch SHALL hold the plan. When the repair stops, or ends with no check of its edits, the patch SHALL hold the plan that the check read. The phase SHALL write one log line with the result, the count of the defects, the model calls and the cost of the check, and with no text of the model. The outcome SHALL count the stage agent alone.

#### Scenario: The model refuses the check
- **WHEN** a model call of the check fails
- **THEN** the outcome holds the end `ended`, the patch holds the plan, and the log line names the type of the error

#### Scenario: The repair stops
- **WHEN** the repair changes the plan and then a model call fails
- **THEN** the patch holds the plan that the check read

#### Scenario: The repair changes nothing
- **WHEN** the agent ends the repair with no edit
- **THEN** the patch holds the plan, the end of the phase is the one of the first run, and the log line says `kept`
