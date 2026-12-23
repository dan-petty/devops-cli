## MODIFIED Requirements

### Requirement: A candidate with a recorded failure waits
A round of the Service, and a scoped intake pass of one issue, SHALL leave a candidate out until `failed_at` plus the wait of its class, before the model is asked. The round SHALL make no triage call and no embedding call for it, SHALL list its number in `IntakePlan.held`, and SHALL not make intake due for it. `devops roadmap intake` keeps no record and waits for nothing.

#### Scenario: The wait has not passed
- **WHEN** a round runs 30 minutes after the failure of a candidate
- **THEN** the model is not asked about it, the candidate is not placed and its entry stays

#### Scenario: The wait has passed
- **WHEN** a round runs 2 hours after the failure
- **THEN** intake decides the candidate and places it, and the entry is removed

#### Scenario: A delivery inside the wait
- **WHEN** a webhook delivery names the candidate 30 minutes after the failure
- **THEN** the scoped intake pass makes no model call
