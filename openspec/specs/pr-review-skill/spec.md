# pr-review-skill Specification

## Purpose

Agents review and merge a pull request with one skill.

## Requirements

### Requirement: The skill names the review and merge commands
The skill `devops-pr-review` SHALL name the valid lenses, `devops pr review-record` with `--head`, `devops pr merge-check` and `devops pr merge` with `--match-head-commit` and `--review`, and SHALL forbid the raw merge API and writes to the keyring or `config.yaml`.

#### Scenario: An agent records a review
- **WHEN** an agent reads the skill
- **THEN** it uses one of `devsecops`, `architect`, `pm`, `auditor`, `qa` or `challenger` as the lens
