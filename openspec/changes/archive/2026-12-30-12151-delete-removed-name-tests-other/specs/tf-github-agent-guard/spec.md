# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Docs name the new step`
- TO: `### Requirement: The help of the converge command names the ruleset snapshot step`

## MODIFIED Requirements

### Requirement: The help of the converge command names the ruleset snapshot step

The help of `devops tf converge` SHALL name the ruleset snapshot step.

#### Scenario: The help text names the step

- **WHEN** a test invokes `devops tf converge --help`, and `uv run devops docs check` runs
- **THEN** the help names the ruleset snapshot step, and `docs/commands/tf.md` holds the same help text
