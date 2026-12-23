# Spec Delta

## ADDED Requirements

### Requirement: A Job pod writes the decision records
`job_lines_to_stderr` SHALL write each decision record and each outcome record of a decision point to stderr as one JSON line, on the logger `devops_cli.roadmap.decision_point`. The `agent` phase of a `devops roadmap alternatives --job-item` run SHALL write its lines inside `job_lines_to_stderr`.

#### Scenario: The agent phase asks a decision point
- **WHEN** the `agent` phase of a `--job-item` run asks `alternatives.adr_conflict_asked` and the model answers
- **THEN** stderr holds one JSON line whose `message` starts with the word `decision` and holds the point, the item and the probability
