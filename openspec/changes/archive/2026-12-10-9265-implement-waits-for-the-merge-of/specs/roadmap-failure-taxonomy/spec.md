## ADDED Requirements

### Requirement: A refused workflow file is a plan defect
`classify_failure` SHALL give the class `plan_defect` to a text that holds the refusal "is a workflow file that the plan does not name" of `publish`. Its default action SHALL be `amend`, and the class SHALL NOT be in the infra classes.

#### Scenario: The stop of #7654
- **WHEN** the text is "PublishRefusedError: The patch is refused: `.github/workflows/image-scan-pr.yml` is a workflow file that the plan does not name"
- **THEN** the class is `plan_defect`, the action left is not `retry`, and `plan_defect` is not in `INFRA_CLASSES`
