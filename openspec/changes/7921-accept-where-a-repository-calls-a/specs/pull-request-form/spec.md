## ADDED Requirements

### Requirement: A plan body may mark a breaking change
`plan_body_problems` SHALL name no problem for the words `BREAKING CHANGE` in a plan body, and `build_plan_body` SHALL return a body that holds them, because the project marks a breaking change with a `!` or a `BREAKING CHANGE:` footer. No setting of a repository SHALL turn a refusal of the words on.

#### Scenario: A plan text with a breaking change footer
- **WHEN** `build_plan_body` builds a plan body for issue 3215 from a text that holds `BREAKING CHANGE: a caller must pass the new required input.`
- **THEN** it returns a body that holds that text, and `plan_body_problems` finds no problem

#### Scenario: devops pr create with the words
- **WHEN** `uv run devops pr create --dry-run` runs with a plan body that holds `BREAKING CHANGE:`, in a repository that has `openspec/config.yaml`
- **THEN** the command does not exit 1 for the words, and its output names no `BREAKING CHANGE` problem
