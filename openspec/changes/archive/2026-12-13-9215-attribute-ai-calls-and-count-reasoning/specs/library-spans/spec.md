## ADDED Requirements

### Requirement: An agent run names its span after the agent

Every pydantic-ai `Agent` that devops-cli builds SHALL have a name, so its run span is `invoke_agent <name>`. `build_agent` SHALL require the `name` keyword argument and SHALL pass it to the `Agent`.

#### Scenario: A named agent in a row span

- **WHEN** a test builds an agent with `name="stage"` and runs it in a `service.job` span
- **THEN** the collector holds a span named `invoke_agent stage` under the span `service.job`

#### Scenario: A build with no name

- **WHEN** a test calls `build_agent` with no `name` argument
- **THEN** the call raises `TypeError`, and `uv run mypy src/devops_cli` reports each call site that omits the name

### Requirement: Each agent of the source has a fixed name

Each `investigate` call in `src/devops_cli` SHALL pass a string literal `name`, and so SHALL each `build_agent` call and each of the three `Agent(...)` calls that `build_agent` does not make, except the `build_agent` call of `investigate`, which SHALL pass its own `name` argument. The refine judge and the refine investigation SHALL pass different names.

#### Scenario: A census of the agent calls of the source

- **WHEN** a test parses each `build_agent` call and each `investigate` call in `src/devops_cli`, and the `Agent(...)` calls of `stage_agent.py`, `phases/agent.py` and `phases/rebase.py`
- **THEN** every call passes `name`, each value is a string literal, and the value of the `build_agent` call in `refine_investigation.py` is the `name` argument of `investigate`

#### Scenario: The judge and the investigation keep separate names

- **WHEN** a test reads the `investigate(...)` call of `src/devops_cli/roadmap/refine/refine_judge.py` and the call of `src/devops_cli/roadmap/refine/refine.py`
- **THEN** the judge passes `name="refine_judge"` and the investigation passes `name="refine_investigation"`

#### Scenario: The investigation gives the name to the agent

- **WHEN** a test replaces `build_agent` in `src/devops_cli/roadmap/refine/refine_investigation.py` with a recorder and calls `investigate(..., name="refine_judge")`
- **THEN** the recorded `build_agent` call has `name="refine_judge"`
