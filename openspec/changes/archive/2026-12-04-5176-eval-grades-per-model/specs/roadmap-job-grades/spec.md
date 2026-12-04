## ADDED Requirements

### Requirement: Model name on the result line
The result line SHALL write the served model name in `model=` and the gateway route name in `route=` when they hold `:` or `/`, up to 128 characters without spaces or `=`.

#### Scenario: A served model name with a colon
- **WHEN** an attempt records the served model `qwen3.8:27b` on the gateway route `local/qwen3.8:27b`
- **THEN** the line holds `model=qwen3.8:27b` and `route=local/qwen3.8:27b`, not `model=other`

### Requirement: Model and input-token counts of an attempt
The attempt context SHALL record the input tokens of each model request and the number of different served models that answered, and the implement runner SHALL report each model request rather than one total for the Job.

#### Scenario: Three requests from two models
- **WHEN** an implement attempt makes three model requests with 1,000, 3,000 and 8,000 input tokens from two models
- **THEN** the result line holds `models=2`, `input_tokens_p50=3000` and `input_tokens_max=8000`

### Requirement: The per-model grade row
`devops roadmap eval grades --by-model` SHALL give one row for each workflow, model, and route with the attempt count `n`, the success ratio `p`, the Wilson 95% interval, and the first-pass ratio.

#### Scenario: A report with two models
- **WHEN** `devops roadmap eval grades --by-model` reads lines of one workflow that name two models
- **THEN** the report holds one row for each model with its count, ratio, interval and first-pass ratio

### Requirement: The token and cost columns of a row
Each per-model row SHALL give the median and p90 of `input_tokens_max`, and the seconds and cost of each success.

#### Scenario: A row with five attempts
- **WHEN** a workflow and model has five attempts with input-token maxima of 2,000, 2,000, 4,000, 6,000 and 8,000
- **THEN** the row holds a median of 4,000, a p90 of 8,000, and the seconds and cost of each success

### Requirement: The hosted flag and the context window
Each per-model row SHALL take its `hosted` flag from the route name and its `context_window` from `ai.for_task(task).context_window`.

#### Scenario: A local route with a task window
- **WHEN** a line holds `route=local/qwen3.8:27b` and the task of the workflow sets `context_window` 32768
- **THEN** the row is local and its window is 32768 tokens

### Requirement: The local candidate rule
A per-model row SHALL be recommended as `local candidate` when the grade is `90` or `100`, `n >= 30`, the route is hosted, and the p90 of `input_tokens_max` is at most half of the workflow task `context_window`.

#### Scenario: Intake at grade 100 with a 32K task window
- **WHEN** 37 intake attempts are all first pass at 3,200 input tokens, the route is hosted, and the task sets `context_window` 32768
- **THEN** the row is a local candidate with `n=37`, the Wilson interval and the 32768-token window

### Requirement: The frontier candidate rule
A per-model row SHALL be recommended as `frontier candidate` when the grade is under `80`, `n >= 30`, and half or more of its failures with `infra=false` belong to capability classes (`plan_defect`, `test`, `lint`, `types`, `no_change_in_fix`, `tests_lost`, `outside_plan`, `parser`).

#### Scenario: Stage failures from the plan
- **WHEN** 40 stage attempts at 0.55 have 70% `plan_defect` failures and 30% `ci_infra` failures
- **THEN** the row is a frontier candidate

### Requirement: No frontier candidate from the infrastructure
A per-model row MUST NOT be recommended as a frontier candidate when fewer than half of its failures with `infra=false` belong to capability classes.

#### Scenario: Stage failures from the infrastructure
- **WHEN** 40 stage attempts at 0.55 have 70% `ci_infra` failures
- **THEN** the row has no recommendation

### Requirement: The recommendation in the JSON output
The report SHALL write each recommendation and its evidence (`attempts`, Wilson interval `lower`/`upper`, `top_classes`, `context_window`) in its `--format json` output.

#### Scenario: The JSON output
- **WHEN** `devops roadmap eval grades --by-model --format json` runs
- **THEN** each row holds its recommendation with `n`, the Wilson interval, the top classes and the context size

### Requirement: The owner hold on Sonnet
The report SHALL show `frontier candidate, held by the owner` when a frontier candidate names `claude-sonnet-5-5` as its model or route, and start no trial.

#### Scenario: A frontier candidate on a held model
- **WHEN** a frontier candidate names the route or model `claude-sonnet-5-5`
- **THEN** the report shows `frontier candidate, held by the owner` and starts no trial
