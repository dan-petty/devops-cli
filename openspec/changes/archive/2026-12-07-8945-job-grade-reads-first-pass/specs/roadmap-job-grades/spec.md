## MODIFIED Requirements

### Requirement: Drafted query label set
The `DRAFTED` grade query SHALL keep `roadmap_job`, `result`, and `infra` filters and include a `keep` stage whose labels equal `repo, item, pull, first_pass`.

#### Scenario: Seven-day drafted query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds the `DRAFTED` query
- **THEN** the expression keeps the implement drafted and infra filters and includes `| keep repo, item, pull, first_pass [7d]`

### Requirement: First-passes query label set
The `FIRST_PASSES` grade query SHALL keep `success="true"`, `infra="false"`, and `first_pass="true"` filters and include a `keep` stage retaining `roadmap_job, repo, first_pass`.

#### Scenario: Seven-day first-passes query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds the `FIRST_PASSES` query
- **THEN** the expression keeps `success="true"`, `infra="false"`, and `first_pass="true"` filters and includes `| keep roadmap_job, repo, first_pass [7d]`
