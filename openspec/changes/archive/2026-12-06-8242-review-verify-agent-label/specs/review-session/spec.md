## ADDED Requirements

### Requirement: Agent caller records an agent verdict
`devops review verify` SHALL record `verified_by` as `CONST_VERIFIED_BY_AGENT` for any non-reset verdict when `is_agent_caller()` is true, and SHALL record `CONST_VERIFIED_BY_HUMAN` when `is_agent_caller()` is false.

#### Scenario: Agent and person callers record distinct verified_by labels
- **WHEN** `devops review verify` records a non-reset verdict as an agent caller (`is_agent_caller()` true) and as a person caller (`is_agent_caller()` false)
- **THEN** the agent verdict saves `verified_by` equal to `CONST_VERIFIED_BY_AGENT` and the person verdict saves `verified_by` equal to `CONST_VERIFIED_BY_HUMAN`
