# Spec Delta

## MODIFIED Requirements

### Requirement: Intake call and run time limits
`RoadmapIntakeConfig` (`roadmap.intake`) SHALL default `call_timeout_s` to 110, `max_attempts` to 2, `backoff_s` to 2, and `total_timeout_s` to 120, each strictly positive. `GatewayIntakeModel.propose` SHALL pass `timeout=call_timeout_s` to `chat_structured` and stop with `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and the phase before starting a model call once `total_timeout_s` elapses.

#### Scenario: Proposal call carries timeout and obeys total budget
- **WHEN** `GatewayIntakeModel` runs with default config or elapsed clock equal to `total_timeout_s`
- **THEN** `chat_structured` receives `timeout=call_timeout_s` and an exhausted budget raises `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and `propose`
