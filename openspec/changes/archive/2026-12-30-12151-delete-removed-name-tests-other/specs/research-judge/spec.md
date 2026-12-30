# Spec Delta

## MODIFIED Requirements

### Requirement: Labeled evaluation
On the labeled findings, the judge MUST mark no finding that affects the project as not affecting it, and the run SHALL give the agreement rate.

#### Scenario: Labeled evaluation run
- **WHEN** The evaluation runs the judge over the labeled findings
- **THEN** No finding labeled as affecting the project has affects_us set to no, and the run gives the agreement rate
