## ADDED Requirements

### Requirement: The search_code description identifies archive files as past plans
The `search_code` tool description in `src/devops_cli/roadmap/refine/refine_investigation.py` SHALL state that `openspec/changes/archive/` holds past plans and not the current state.

#### Scenario: Search description notes archive state
- **WHEN** a test inspects the `search_code` tool definition from `InvestigationTools`
- **THEN** its description states that `openspec/changes/archive/` holds past plans and not the current state
