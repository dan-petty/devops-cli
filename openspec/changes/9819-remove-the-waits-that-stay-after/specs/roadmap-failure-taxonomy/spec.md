## ADDED Requirements

### Requirement: An urgent item has a short wait
The module `failure.py` SHALL hold `URGENT_RETRY_CLASSES`, the classes `provider`, `ci_infra` and `spend_limit`, and `URGENT_RETRY_AFTER`, 5 minutes. `retry_after` SHALL take the Priority of the item and SHALL return `URGENT_RETRY_AFTER` for a class of `URGENT_RETRY_CLASSES` when that Priority is in `CONST_ROADMAP_URGENT_PRIORITIES`, and the value of `RETRY_AFTER` otherwise.

#### Scenario: The three classes of an urgent item
- **WHEN** a test calls `retry_after("provider", priority="P0")`, `retry_after("ci_infra", priority="P1-High")` and `retry_after("spend_limit", priority="P1-High")`
- **THEN** each call returns 5 minutes

#### Scenario: The other classes of an urgent item
- **WHEN** a test calls `retry_after("parser", priority="P0")` and `retry_after("plan_defect", priority="P0")`
- **THEN** the calls return 6 hours and 1 hour

#### Scenario: An item that is no urgent item
- **WHEN** a test calls `retry_after("provider")`, `retry_after("provider", priority=None)` and `retry_after("provider", priority="P2-Medium")`
- **THEN** each call returns 1 hour

#### Scenario: A record with no class
- **WHEN** a test calls `retry_after(None, priority="P0")`
- **THEN** the call returns 5 minutes, because the record waits as `ci_infra`
