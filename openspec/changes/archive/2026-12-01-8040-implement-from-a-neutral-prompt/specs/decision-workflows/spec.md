## MODIFIED Requirements

### Requirement: The registry bounds the series of its catalogue
The registry SHALL refuse a catalogue of points whose label sets of `devops_cli_decision_point_total` are more than the bound that `CONST_ROADMAP_DECISION_POINT_MAX_SERIES` holds. A point SHALL list the label sets that it can write across its supported modes.

#### Scenario: Too many points
- **WHEN** a test builds a catalogue whose label sets are more than the constant
- **THEN** the registry raises an error that names the bound that the constant holds

#### Scenario: The catalogue at the bound
- **WHEN** a test builds a registry whose label sets are at the bound
- **THEN** the registry loads and its series count does not exceed the constant

### Requirement: Fit bar gates mode on
Before a fit-bar-gated point (such as `brain.reference_relevance`) can run in mode `on`, its cuts file SHALL satisfy the fit bar: at least `30` labelled outcomes, at least `10` cases per label, and a passing halves evaluation (`report` with passing halves metrics). No default constant cut SHALL substitute for fitted cuts. Both `check_modes` at settings load and `ResolverChain` at runtime SHALL refuse or block `on` activation without fitted cuts meeting the fit bar.

#### Scenario: Unfitted or undersized cuts fail the fit bar for mode on
- **WHEN** `check_modes` checks `{"brain.reference_relevance": "on"}` with a missing file, fewer than `30` cases, fewer than `10` per label, or a failed halves report
- **THEN** `check_modes` refuses the configuration with an error naming the point

#### Scenario: Fitted cuts meeting the fit bar pass
- **WHEN** a cuts file has at least `30` cases, at least `10` per label, and passing halves evaluation in `report`
- **THEN** `Thresholds.fit_bar_problems()` returns `[]`

## REMOVED Requirements

### Requirement: Implement extension is registered as a soft-cap decision point
**Reason**: The usage limits of the run replace the token budgets, the time limits and the extension (#8040).
**Migration**: None.
