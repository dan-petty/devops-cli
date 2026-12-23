## ADDED Requirements

### Requirement: The step repairs the findings of the reviews
With the check `roadmap review` on a green head whose reviews ask for a fix, the step SHALL give the agent the newest review of each reviewer that the session login posted on that head, and push the repair as for a failed check. The caps of rounds and heads of the failed checks SHALL not stop this round, and neither the round nor its head SHALL count for them. The step SHALL give the agent no review of another login and no review of another head.

#### Scenario: The agent gets the findings
- **WHEN** a green head has a review of the session login, a review of another login with the same marker, and a review of an earlier head
- **THEN** the task of the agent holds the text of the first review only, and the step pushes one commit

#### Scenario: A repair that changes nothing
- **WHEN** the agent adds no commit for the findings
- **THEN** the step returns `failed`, pushes nothing, and the fix unit of the head is ended

### Requirement: The ready path of the step waits for the reviews
In mode `on` of `roadmap.review.mode`, the step SHALL mark no draft ready whose head has not passed its reviews.

#### Scenario: Green checks and no review
- **WHEN** a repaired draft has green checks and no review judged its head
- **THEN** the step returns `skipped` and sends no ready mark
