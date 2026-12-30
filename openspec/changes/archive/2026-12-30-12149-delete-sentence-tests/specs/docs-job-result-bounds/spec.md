# Spec Delta

## MODIFIED Requirements

### Requirement: Nested settings and schema bounds in CONFIGURATION.md
`DocGenerator.generate_configuration_docs()` SHALL render individual dotted rows for nested `BaseModel` settings with type, default, and bounds from `model_json_schema()` (`minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`).

#### Scenario: Nested bounded setting appears with upper bound
- **WHEN** `DocGenerator.generate_configuration_docs()` renders `RoadmapConfig`
- **THEN** nested settings such as `implement.deadline_ceiling_seconds` and `stage.plan_defect_limit` appear on their own rows with defaults and schema bounds
