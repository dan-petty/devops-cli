# Spec Delta

## MODIFIED Requirements

### Requirement: Closed error class set
The counter SHALL use only the error classes `none`, `refused`, `exit_nonzero`, `timeout`, `output_cap`, `invalid_args`, `model_error`, `cli_usage` and `index_unavailable`.

#### Scenario: Error class values
- **WHEN** A test reads the error class values that the counter accepts
- **THEN** The values are the nine closed classes and no other value.

## ADDED Requirements

### Requirement: Research tools need a store
A run SHALL offer `research_lookup` and `research_grep` only when the research store exists. An answer of an unavailable research index SHALL have the error class `index_unavailable`.

#### Scenario: No store
- **WHEN** `_try_build_store()` gives no store
- **THEN** `research_ask` gives no tool set, and the run offers no research tool
