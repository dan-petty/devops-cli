## MODIFIED Requirements

### Requirement: A point has its bar before it is built
The record of a decision point SHALL give, before the point is built, its question set, its evidence fields, its baseline rule, its label source and its success bar. The bar SHALL be checked against the oracle of the labelled data, and a bar above the oracle SHALL NOT be set.

#### Scenario: The catalogue is complete
- **WHEN** a reviewer reads the catalogue in `docs/roadmap/decision-points.md`
- **THEN** each point that is built or planned has the five items above
