## ADDED Requirements

### Requirement: The run reads the error of a failed row
The prompt of the run SHALL name the Loki query of the error that `keep_going` writes for a failed row of `roadmap-sweep` or `roadmap-metrics`, because the pod log does not hold it. It SHALL say that the failure class `ci_infra` is the default for an unknown error. It SHALL allow the next step `no_change` for a failed row only when the cause quotes the text of the error.

#### Scenario: The query finds the message
- **WHEN** the messages `run_part_failed` and `run_part_ended_run` are written for a row of a repository
- **THEN** the pattern of the query in the prompt matches each of them
