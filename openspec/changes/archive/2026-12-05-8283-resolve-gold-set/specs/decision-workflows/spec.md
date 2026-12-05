## ADDED Requirements

### Requirement: resolve.question_class registered point
`resolve.question_class` SHALL be registered in `REGISTRY` and `POINT_CUTS`, have a committed cuts file containing thresholds for `{K_TOOL, K_REC, K_DOC, K_BP, P_STEP, OWNER}`, and have a registered catalogue entry in `docs/roadmap/decision-points.md`.

#### Scenario: Registry and settings validate resolve.question_class
- **WHEN** registry and decision-table invariant tests run
- **THEN** `resolve.question_class` loads its cuts file, accepts `shadow` and `on` settings, and keeps total registered series within `CONST_ROADMAP_DECISION_POINT_MAX_SERIES`
