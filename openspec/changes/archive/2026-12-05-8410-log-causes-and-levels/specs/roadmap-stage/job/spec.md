## MODIFIED Requirements

### Requirement: The stage Job writes one result line for its attempt after its check-in
`devops roadmap stage --job-item` SHALL write the result line of its attempt as one JSON line to stderr. The Job SHALL write the line after its check-in, when the check-in found the check-out of the Job or no check-out named the Job at its start. An attempt that exits 75 SHALL write its line, when the check-out still names the Job or named none at its start. When the check-in of a Job that the check-out named at its start finds no check-out or fails, the Job SHALL write no result line.

#### Scenario: A normal end
- **WHEN** The Job stages its item and the check-out names the Job.
- **THEN** stderr holds one JSON line whose `message` is `roadmap job result: job=stage` with `result=staged`, written after the check-in.

#### Scenario: The Service ended the attempt
- **WHEN** The check-out names another Job at the end of the Job.
- **THEN** The Job writes no result line.

#### Scenario: A Job that a person starts
- **WHEN** No check-out names the Job at its start, and the Job stages its item or reaches its deadline.
- **THEN** The Job writes one result line for its attempt.

#### Scenario: The check-in fails
- **WHEN** The write of the check-in fails.
- **THEN** The Job writes no result line, and the check-out stays, so the recovery of the Service checks in for the `failed` end and writes its line.

#### Scenario: The provider timeout of an attempt
- **WHEN** The model call of the item fails with an `AIClientError` whose HTTP status is 504, and the check-out names the Job of the pod.
- **THEN** stderr holds one JSON line whose `message` holds `result=failed`, `class=provider` and `infra=true`, and the Job writes no check-in.
