## MODIFIED Requirements

### Requirement: Time budget of one issue
The `total_timeout_s` budget of `GatewayIntakeModel` SHALL bound one candidate's proposal calls: it SHALL start in `propose` and again after each `propose`, so a slow embed spends none of it and a later candidate of the same round gets its own budget.

#### Scenario: Each issue of a round gets its own budget
- **WHEN** one `GatewayIntakeModel` serves five proposals that each take 60 s with `total_timeout_s` 120
- **THEN** all five proposals return and no `RoadmapTimeBudgetError` is raised

#### Scenario: A slow embed spends no proposal budget
- **WHEN** `embed` takes 200 s with `total_timeout_s` 120 and the proposal client answers at once
- **THEN** `propose` calls the proposal client and returns its proposal with no error
