## REMOVED Requirements

### Requirement: Fix-plan mode attribute
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Runner Job root span attribute
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: Runner Job root span carries the row

Runner Job CLI entry points for `implement`, `fix_checks`, and `stage` SHALL set `service.row` on their root trace span.

#### Scenario: an implement runner Job and a fix-checks Job

- **WHEN** `cli("roadmap", "implement", ...)` and `cli("roadmap", "step", "fix-checks", ...)` execute over `FakeCollector`
- **THEN** each root span (`parent_span_id is None`) has attribute `service.row` set to `"implement"` and `"fix_checks"` respectively
