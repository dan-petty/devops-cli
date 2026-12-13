# Spec Delta

## ADDED Requirements

### Requirement: A reasoning effort setting accepts only a declared level

The `ai.reasoning_effort` setting and each `ai.tasks.<task>.reasoning_effort` setting SHALL accept
only a member of `openai.types.shared.ReasoningEffort` or `None`. A value outside that set SHALL
fail validation, and the error SHALL name the dotted key and list the accepted members.

#### Scenario: Unknown global reasoning effort

- **WHEN** a test builds `Settings` with `ai.reasoning_effort` set to `lwo`
- **THEN** validation fails with an error that names `ai.reasoning_effort` and lists `none`,
  `minimal`, `low`, `medium`, `high`, `xhigh` and `max`

#### Scenario: Unknown task reasoning effort

- **WHEN** a test builds `Settings` with `ai.tasks.refine.reasoning_effort` set to `lwo`
- **THEN** validation fails with an error that names `ai.tasks.refine.reasoning_effort` and lists
  `none`, `minimal`, `low`, `medium`, `high`, `xhigh` and `max`

### Requirement: Generated configuration pages name each accepted reasoning effort

The generated `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` SHALL name each member of
`openai.types.shared.ReasoningEffort`.

#### Scenario: Generated pages name each accepted level

- **WHEN** a test renders `CONFIGURATION.md` and `ENV_VARS.md` with the docs generator
- **THEN** each page names `none`, `minimal`, `low`, `medium`, `high`, `xhigh` and `max`
