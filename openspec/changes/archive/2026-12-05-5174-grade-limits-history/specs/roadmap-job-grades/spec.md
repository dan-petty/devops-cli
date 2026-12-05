## ADDED Requirements

### Requirement: Baseline success ratio and cold start gate
The `roadmap-job-grades` monitoring group SHALL record the 28-day non-infrastructure attempts, successes, and success ratio `p̄` for each workflow and repository, and record baseline readiness `1` only when at least 100 attempts exist across at least 28 days of lines.

#### Scenario: 28-day ratio and cold start gate from a fixture
- **WHEN** `promtool test rules` runs a fixture with 28 days and 100 or more attempts for one workflow and repository, plus a cold-start fixture under 28 days or under 100 attempts
- **THEN** the command exits 0, the 28-day success ratio equals the expected proportion, readiness is `1` for the full baseline, and readiness is `0` on cold start

### Requirement: Binomial lower limit
The `roadmap-job-grades` monitoring group SHALL record the binomial lower limit `p̄ − 3·√(p̄(1 − p̄)/n)` for the 7-day attempt count `n` when the baseline is ready, and record whether the 7-day ratio sits below that limit.

#### Scenario: Lower limit at p̄ 0.95 and n 40
- **WHEN** `promtool test rules` runs a fixture with a ready 28-day `p̄` of 0.95 and a 7-day `n` of 40
- **THEN** the command exits 0 and the recorded lower limit is 0.85 within 0.01 of the formula result

### Requirement: Efficiency targets and signal
The `roadmap-job-grades` monitoring group SHALL record the 28-day median and p90 of tokens, seconds, and cost per success alongside each 7-day median, and record each efficiency signal as `1` when the baseline is ready and the 7-day median exceeds the 28-day p90.

#### Scenario: 7-day median over 28-day p90
- **WHEN** `promtool test rules` runs a fixture whose 7-day median tokens exceed its 28-day p90 tokens with a ready baseline
- **THEN** the command exits 0 and the recorded token efficiency signal is `1`

### Requirement: Under its own normal and efficiency signals in the grade report
The grade report SHALL show `under its own normal` when the recorded baseline is ready and the 7-day ratio is below the recorded lower limit, SHALL show the `efficiency` signal when the baseline is ready and a 7-day median exceeds its 28-day p90, and SHALL keep the owner floor grade unchanged.

#### Scenario: 0.82 on a 0.95 baseline and elevated token median
- **WHEN** a test builds the grade report with a ready 28-day `p̄` of 0.95, 7-day `n` of 40, 7-day `p` of 0.82, 28-day p90 tokens of 1000, and 7-day median tokens of 1200
- **THEN** the report includes `under its own normal` and `efficiency` (`tokens`) signals while the owner floor grade stays unchanged

### Requirement: Cold start fallback
While the recorded baseline is absent or not ready (under 28 days of lines or under 100 attempts), the grade report and `grade-check` SHALL emit no `under its own normal` signal and SHALL use the fixed 25% efficiency rise threshold.

#### Scenario: Cold start uses fixed 25% threshold
- **WHEN** a test builds the grade report for a workflow not yet at baseline readiness (`ready=false`)
- **THEN** no `under its own normal` signal is shown and efficiency detection uses the fixed 25% threshold

### Requirement: Grade-check reads recorded signals from Prometheus
`devops roadmap step grade-check` SHALL read the recorded lower limit and efficiency signals from Prometheus and MUST NOT run its own 4-week Loki baseline queries.

#### Scenario: Grade-check reads recorded limit and efficiency
- **WHEN** `grade-check` runs with a configured Prometheus URL returning recorded lower limit and efficiency series
- **THEN** the step reports the `under its own normal` and efficiency signals from Prometheus and sends no 4-week Loki baseline queries
