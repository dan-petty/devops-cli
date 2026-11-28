## ADDED Requirements

### Requirement: Each check over the budget is named
The gate SHALL print one over-budget finding that names each check whose duration is more than 300 s and states the 300 s budget.

#### Scenario: A slow typecheck step is named
- **WHEN** the typecheck step takes 320 s and the lint step takes 10 s in one run
- **THEN** the finding names the typecheck step and the 300 s budget, and it does not name the lint step

### Requirement: An over-budget check shows on the check page
The gate MUST print the over-budget finding as a GitHub Actions `::warning::` workflow command.

#### Scenario: A shard over the budget shows a warning
- **WHEN** a test shard takes 393 s and the gate prints its over-budget finding
- **THEN** the output line starts with `::warning::` and holds the check name, its duration and the 300 s budget

### Requirement: The test row asks for the 50 slowest tests
The test row SHALL pass `--durations=50` to pytest.

#### Scenario: The pytest arguments hold fifty durations
- **WHEN** the test row builds its pytest arguments
- **THEN** the arguments hold `--durations=50` and hold no `--durations=10`

### Requirement: A run inside the budget prints no finding
The gate MUST print no over-budget finding when every check takes 300 s or less.

#### Scenario: A run at the budget is quiet
- **WHEN** every check takes 300 s or less
- **THEN** the output holds no over-budget finding
