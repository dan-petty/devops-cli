## ADDED Requirements

### Requirement: Pydantic-AI agent builders attach the ASD-STE100 style request
`devops_cli.ai.client.factory.build_agent` and `devops_cli.roadmap.implement.implement_step.build_agent` SHALL include `src/devops_cli/ai/tasks/style_ste100.md` via `with_style_request` in the instructions of every built `Agent`, including `devops ai chat`, `investigate`, and implement-step runs, without duplicating the request when already present.

#### Scenario: Factory, chat, investigate, and implement-step agents carry style instructions
- **WHEN** `factory.build_agent`, `devops ai chat`, `investigate`, or `implement_step.build_agent` constructs an agent and runs a request
- **THEN** the model receives the `style_ste100.md` style request in the agent instructions
