# Spec Delta: roadmap-self-improvement

## ADDED Requirements

### Requirement: Record self-improvement interventions that were not read
The project review SHALL record `SelfImprovementReview.interventions_not_read` as true when
`evaluate_self_improvement` has no listing snapshot, and as false when it has one.

#### Scenario: No listing snapshot
- **WHEN** `evaluate_self_improvement` runs with `snapshot=None`
- **THEN** the review has `interventions_not_read` equal to true

#### Scenario: A listing snapshot is present
- **WHEN** `evaluate_self_improvement` runs with a listing snapshot
- **THEN** the review has `interventions_not_read` equal to false

### Requirement: Show unread self-improvement interventions as Not known
The line "Evals & quality" of the review page SHALL have the state "Not known" when the self
improvement data has `interventions_not_read` true and no quality item is failed or warned, and it
SHALL say that the interventions were not read. It SHALL keep a failed or warned state when one also
exists, and it SHALL still say that the interventions were not read.

#### Scenario: A quality grade with unread interventions
- **WHEN** a review has a workflow grade of 90, no quality item fails or warns, and
  `interventions_not_read` is true
- **THEN** the line "Evals & quality" has the state "Not known" and says that the interventions were
  not read

#### Scenario: A failed grade with unread interventions
- **WHEN** a review has a workflow grade of 50 and `interventions_not_read` is true
- **THEN** the line "Evals & quality" has the state "Warn" and says that the interventions were not
  read

#### Scenario: Failed tool calls with no grade and unread interventions
- **WHEN** a review has no workflow grade, `interventions_not_read` is true, and less than 90 % of the
  agentic tool calls succeeded
- **THEN** the line "Evals & quality" has the state "Warn", gives the share of the tool calls that
  succeeded, and says that the interventions were not read

### Requirement: A stored review without the unread field loads
Stored self-improvement data with no `interventions_not_read` field SHALL load with
`interventions_not_read` equal to false, and the line "Evals & quality" SHALL render without an
error.

#### Scenario: Old stored self-improvement data
- **WHEN** `devops roadmap review rebuild` loads a stored `data.json` whose `self_improvement`
  object has no `interventions_not_read` field
- **THEN** the review has `self_improvement.interventions_not_read` equal to false, and the page
  renders with no error
