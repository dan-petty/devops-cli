## ADDED Requirements

### Requirement: A plan request ends the repair rounds of a verification command
Where a turn of a group step leaves a verification command failing and ends with a plan request, the step SHALL run no further turn, although a repair round is left. It SHALL stop with the failure, so that the job judges the request. A fix step, whose requests the job does not judge, SHALL keep its rounds.

#### Scenario: A refused request in a repair turn
- **WHEN** a verification command exits 1, `repair_rounds` is 3, and the first extra turn ends with a `plan-request` block that the job refuses
- **THEN** the model gets no second extra turn, and the item stops with `plan_defect` and the action left `wait`

#### Scenario: An allowed request in a repair turn
- **WHEN** the first extra turn ends with a `plan-request` block that replaces the command with an allowed one
- **THEN** the job commits the amendment and runs the group again

#### Scenario: A request in a fix step
- **WHEN** a turn of a fix step leaves a verification command failing and ends with a `plan-request` block
- **THEN** the fix step runs its next repair turn
