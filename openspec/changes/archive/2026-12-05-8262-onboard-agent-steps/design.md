# Design: #8262

## Context
Previously `PersonStep` held every manual action emitted by `baseline.py` and the onboard rows, mixing GitHub/owner-only actions with agent-executable steps.

## Decisions
- Add `AgentStep` (`text`, `command`, `limit`, `review`, `document`, `once_only`) and `Row.agent_steps` / `OnboardReport.agent_steps` alongside `PersonStep`.
- Keep existing `RowState.PERSON` row states so drift/status exit semantics remain unchanged while moving agent-executable instructions out of `person_steps`.
- Render `Agent steps:` before `Person steps:` in `render_report()` (`run.py`) and `## Agent steps` before `## Person steps` in `_render_onboarding_issue()` (`service_onboard.py`).

## Rejected alternatives
- Annotate `PersonStep` items with a prefix: rejected because the report still puts agent actions under `Person steps`.
- Add a dedicated subcommand for each moved step: rejected because `devops pr create`, `devops config set`, `devops k8s`, and the `devtools` image already execute them.
