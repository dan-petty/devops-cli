# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: The reference relevance runs in shadow`
- TO: `### Requirement: The reference relevance is off by default and changes no link in shadow`

## MODIFIED Requirements

### Requirement: The reference relevance is off by default and changes no link in shadow
The step SHALL register the decision point `brain.reference_relevance` with one Jev question. The point SHALL be `off` by default while the step runs in the `publish` phase, because that container holds no model key. In the `shadow` mode its band SHALL change no rank. The settings SHALL refuse the mode `on` of the point while its cuts hold no fit.

#### Scenario: A review band in shadow
- **WHEN** the fake decision model answers `review` for a candidate in shadow mode
- **THEN** the candidate keeps its fallback rank, and the decision counter has a point with the point `brain.reference_relevance` and the band `review`

#### Scenario: The publish phase with the default modes
- **WHEN** the `publish` phase verifies a permalink and no value of `roadmap.decisions` is set
- **THEN** the phase sends no request to the decision model
