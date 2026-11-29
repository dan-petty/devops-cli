## ADDED Requirements

### Requirement: Remove the declared-versus-state compare
The drift report SHALL take its drifted addresses from `resource_drift` in `tofu show -json` output and SHALL NOT compare declared HCL resources with recorded state.

#### Scenario: A resource_drift entry is reported
- **WHEN** a test passes a `tofu show -json` fixture with one `resource_drift` entry to `detect_drift` and searches `src/devops_cli/tf/analysis.py` for `missing_from_state` and `orphaned_in_state`
- **THEN** the report lists the drifted address and the file holds neither field
