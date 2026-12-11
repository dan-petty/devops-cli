# Delta for roadmap-project-review-schedule

## ADDED Requirements

### Requirement: Quoted window parameter in project-review when expressions
`k8s/devops/workflowtemplate-project-review.yaml` SHALL quote `{{workflow.parameters.window}}` inside the `when` expressions of `run-due` and `run-version` (`'{{workflow.parameters.window}}' == ''` and `'{{workflow.parameters.window}}' != ''`) so empty-window cron runs resolve without parser errors.

#### Scenario: Empty window parameter evaluates cleanly
- **WHEN** `uv run pytest tests/roadmap/project_review/test_review_due.py` and `uv run pre-commit run argo-lint --hook-stage manual --files k8s/devops/workflowtemplate-project-review.yaml` run
- **THEN** both pass and the `run-due` and `run-version` `when` expressions quote `{{workflow.parameters.window}}`
