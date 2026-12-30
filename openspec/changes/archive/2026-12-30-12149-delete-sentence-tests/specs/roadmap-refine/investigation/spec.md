# Spec Delta

## MODIFIED Requirements

### Requirement: The search_code description identifies archive files as past plans
The `search_code` tool description in `src/devops_cli/roadmap/refine/refine_investigation.py` SHALL state that `openspec/changes/archive/` holds past plans and not the current state.

#### Scenario: Search description notes archive state
- **WHEN** the model of the investigation reads the description of `search_code` and searches `openspec/changes/archive/`
- **THEN** the model uses each match as a fact about a past plan, and not as a fact about the current state
