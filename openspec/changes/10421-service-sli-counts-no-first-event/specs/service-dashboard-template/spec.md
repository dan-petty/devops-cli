# Spec Delta

## ADDED Requirements

### Requirement: Template counter totals count the first event of a new series
Each template-built `increase()` total over a counter selector SHALL count the first value of a series that is present in the window and absent from the preceding window. A series present in the preceding window SHALL contribute its `increase()` only, and a series whose first sample is zero SHALL add zero.

#### Scenario: New series with one failed event
- **WHEN** promtool evaluates the SLI, budget and 1 h burn-rate queries of a spec with `requests` and `errors` on a request series with one sample of 999 and a failed-request series with one sample of 1, both in the 28d window and absent before it
- **THEN** the SLI is 0.999, the budget left is 0.9 and the 1 h burn rate is 0.1

#### Scenario: Zero-start series keep their increase
- **WHEN** promtool evaluates the same queries on a request series that starts at 0 and rises to 998 and a failed-request series that starts at 0 and rises to 2
- **THEN** the SLI is 0.998, the budget left is 0.8 and the 1 h burn rate is 0.2

#### Scenario: An old flat series adds nothing
- **WHEN** promtool evaluates the total-events query on a series present in the preceding window with a constant value
- **THEN** the total is 0 and the value of the series is not added

### Requirement: Recording rules count first events
Each recording rule that the template writes for the requests or the failed requests SHALL use the first-event counter total, for a spec with `variables` and for a spec without `variables`, in each page window and the SLO window.

#### Scenario: Variable recording rule for requests
- **WHEN** a test calls `burn_rate_rules` for a spec with `variables` and a 1h window
- **THEN** the requests and failed-requests rule expressions hold `first_over_time` and `last_over_time` with `offset 1h`

#### Scenario: Promtool rule evaluation of a new series
- **WHEN** promtool evaluates the 1 h recording rules of a spec with `variables` on a request series with one sample of 999 and a failed-request series with one sample of 1
- **THEN** the requests rule is 1000 and the failed-requests rule is 1

#### Scenario: Fixed recording rules of the SLO window
- **WHEN** a test calls `burn_rate_rules` for a spec without `variables` and a 28d SLO window
- **THEN** each burn-rate and budget-left rule expression holds `first_over_time` and `last_over_time` with `offset 28d`

### Requirement: Low-sample guard counts first events
The low-sample guard of the burn-rate alert rules SHALL use the first-event counter total of the requests over its long window.

#### Scenario: Total events over the long window
- **WHEN** a test calls `burn_rate_rules` for a spec with `burn_rate_alerts` true, no `valid_events` and a 6h long window
- **THEN** the guard expression holds `first_over_time` and `last_over_time` with `offset 6h`, and not a plain `sum(increase(<requests>[6h]))`

### Requirement: Custom event expressions stay unchanged
The template SHALL substitute the window in custom `good_events` and `valid_events` expressions and SHALL NOT add a first-event term to them.

#### Scenario: Spec with custom good and valid events
- **WHEN** a test calls the error-ratio query of a spec with `good_events` and `valid_events`
- **THEN** the returned PromQL substitutes the window in both expressions and holds no `first_over_time` or `offset`
