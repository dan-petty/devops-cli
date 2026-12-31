# Spec Delta

## ADDED Requirements

### Requirement: The premise run asks whether the failure of the issue can occur
The premise run SHALL follow the input of the issue from the start of a real run to the failure. It SHALL have the prompt `roadmap_review_premise.md`, and the read tools and the budget of the search. Only its answer `no` SHALL give the confirm run one claim, which holds the file and line that decides and the reason. A confirmed claim SHALL go into the one repair, and the task of the repair SHALL ask for the premise verdict `false` when the agent agrees.

#### Scenario: No real run reaches the failure
- **WHEN** the premise run answers `no`, the confirm run confirms the claim, and the agent writes `Premise verdict: false` with the reason in the repair
- **THEN** `publish` returns the item to New, the comment holds the reason, and no plan pull request opens

#### Scenario: Another answer
- **WHEN** the premise run answers `yes`, `not_a_failure` or `unknown`, and the search gives no blocking claim
- **THEN** the phase makes no confirm run and the agent gets no second run

#### Scenario: The confirm run finds a real run
- **WHEN** the premise run answers `no` and the confirm run answers false for the claim
- **THEN** the agent gets no second run, and the patch holds the plan

## MODIFIED Requirements

### Requirement: The agent phase checks the plan and repairs it one time
After the stage agent ends, the agent phase SHALL run the premise run, the search and the confirm run of `review_confirm` on a commit of the base with the change folder. When the confirm run confirms a blocking defect, the same agent SHALL get the defects one time, with the messages of its run. No second check SHALL follow. A Kilo run, a plan with a false premise, and a run with less than `CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS` of its budget left SHALL have no check.

#### Scenario: A plan that misses a caller
- **WHEN** the check confirms that a caller gives a wrong result with the plan as written
- **THEN** the agent gets that defect in one more run, and the patch holds the repaired plan

#### Scenario: A sound plan
- **WHEN** the check confirms no blocking defect and `text_findings` gives no finding
- **THEN** the agent gets no second run, and the patch holds the plan as the agent wrote it

#### Scenario: An edit outside the change folder
- **WHEN** the clone holds an edit of the agent outside the change folder and the check reads that file
- **THEN** the check gets the text of the base

#### Scenario: Too little time
- **WHEN** the plan is written and less than the least time of the check is left
- **THEN** the phase makes no check, and the patch holds the plan
