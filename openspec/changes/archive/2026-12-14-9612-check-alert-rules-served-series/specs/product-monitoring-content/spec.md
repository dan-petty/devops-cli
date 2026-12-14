## ADDED Requirements

### Requirement: Every product rule expression names only served series
The monitoring tests SHALL run `_unserved` over each expression of each group of each product rule file.

#### Scenario: The product rules on main
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_each_product_rule_expression_names_only_served_series` runs over the product rule files of main
- **THEN** the command exits 0 and no expression of a product rule group selects a series that `SERVED_SERIES` does not hold.

### Requirement: The check reports a rule that selects an unlisted series
The check SHALL report each expression that selects a series which `SERVED_SERIES` does not hold.

#### Scenario: A rule names a series that nothing serves
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_the_rule_check_reports_an_unlisted_series` runs with one group whose rule has an expression selecting an unlisted series
- **THEN** the command exits 0 and `_unserved_in_rules` returns one entry that names the expression and the unlisted series.

### Requirement: Each recorded product series is served
The monitoring tests SHALL hold in `SERVED_SERIES` each `record` name of every group of each product rule file.

#### Scenario: The recorded series of the product groups
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_each_recorded_product_series_is_served` runs over the product rule files of main
- **THEN** the command exits 0 and every `record` name in the product rule files is present in `SERVED_SERIES`.
