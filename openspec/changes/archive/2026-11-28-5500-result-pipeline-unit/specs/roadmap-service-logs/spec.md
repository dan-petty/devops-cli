## MODIFIED Requirements

### Requirement: Each roadmap job logs one result line for each attempt
The stage, implement, refine, refine judge, alternatives, intake, fix-plan, fix-checks, retitle, and review jobs SHALL log one `roadmap job result` line for each attempt, including `pipeline=<PIPELINE_VERSION>` and `unit=<unit|->` before `version=<__version__>`. A line SHALL hold numbers and fixed names only, never issue or model text.

#### Scenario: A stage round of three tried items
- **WHEN** a stage round stages one item, stops one on its budget, fails one after a gate return and leaves one out
- **THEN** three lines give `staged success=true first_pass=true`, `needs_split success=false first_pass=false` and `failed class=plan_defect first_pass=false gate_returns=1`

#### Scenario: A killed implement Job
- **WHEN** the implement row reports a Job that the kernel killed for its memory after 1200 seconds
- **THEN** one line gives `result=stopped success=false class=oom infra=true seconds=1200`

#### Scenario: Issue text in a value
- **WHEN** a result or a name holds a space
- **THEN** the line holds `other` in its place

#### Scenario: An attempt context tracking efficiency metrics
- **WHEN** an attempt runs inside an attempt context with model calls, tokens, seconds, cost in micro-dollars and GitHub requests
- **THEN** the result line holds `model_calls`, `tokens`, `seconds`, `cost_usd_micros` and `gh_requests`

#### Scenario: Pipeline version and unit name
- **WHEN** `log_job_result` runs with `unit="stage-123"` or no `unit` across two `__version__` values
- **THEN** every line holds unchanged `pipeline` equal to `PIPELINE_VERSION` and `unit=stage-123` or `unit=-`
