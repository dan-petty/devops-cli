# Spec Delta

## MODIFIED Requirements

### Requirement: Closed error class set
The counter SHALL use only the error classes `none`, `refused`, `exit_nonzero`, `timeout`, `output_cap`, `invalid_args`, `model_error`, `cli_usage`, `index_unavailable`, `fetch_failed` and `fetch_limit`.

#### Scenario: Error class values
- **WHEN** A test reads the error class values that the counter accepts
- **THEN** The values are the eleven closed classes and no other value.

## ADDED Requirements

### Requirement: Handled classes are no errors of the rule
The rule `RoadmapToolErrorsRise` SHALL leave out the series with `error_class` `index_unavailable`, `fetch_failed` or `fetch_limit`, which are handled outcomes of normal work.

#### Scenario: A rise of handled fetch and index errors stays quiet
- **WHEN** the promtool case `A rise of handled fetch and index errors stays quiet` holds a rise of these classes
- **THEN** the rule does not fire

### Requirement: Exit 1 of a search or compare command is empty
By exception to the exit code rule of a `shell` call, an `exit_code` of 1 of a command of the class `grep`, `rg`, `test` or `diff` SHALL give `outcome="empty"` and `error_class="none"`, because no match or a difference is an answer. An `exit_code` of 2 or more SHALL stay `error`.

#### Scenario: A search or compare command exits with status 1
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k exit_of_1` runs a `shell` call of `grep`, `rg`, `test` or `diff` with exit code 1
- **THEN** the sample of value 1 holds `outcome="empty"` and `error_class="none"`, and with exit code 2 it holds `outcome="error"` and `error_class="exit_nonzero"`
