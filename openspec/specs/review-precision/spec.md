# review-precision Specification

## Purpose

Measures the verdict-based precision and 95% Wilson score confidence interval of the review unit across decided review findings and reports the result line in `devops review stats` (#5522).

## Requirements

### Requirement: Precision over decided findings
The review precision function SHALL count verified and mitigated findings as correct, count invalidated findings as incorrect, and exclude unverified findings from the denominator.

#### Scenario: Mitigated and unverified verdicts
- **WHEN** A test calls `review_precision` in `src/devops_cli/review/precision.py` with 4 verified, 2 mitigated, 2 invalidated and 2 unverified findings.
- **THEN** The test asserts n=8, precision=0.75, unverified=2 and the Wilson interval 0.409 to 0.929.

### Requirement: Wilson interval
The review precision function SHALL compute the 95% Wilson score interval with `statsmodels.stats.proportion.proportion_confint`.

#### Scenario: Fixed verdicts give the expected interval
- **WHEN** A test calls `review_precision` with 8 verified and 2 invalidated findings.
- **THEN** The test asserts n=10, precision=0.8 and the interval 0.490 to 0.943.

### Requirement: No decided findings
The review precision function MUST report no precision and no interval when no finding has a decided verdict.

#### Scenario: No decided verdicts
- **WHEN** A test calls `review_precision` with 5 unverified findings.
- **THEN** The test asserts n=0, precision is none, interval is none and unverified=5.

### Requirement: Statsmodels call
The review precision function SHALL call `statsmodels.stats.proportion.proportion_confint` with `method='wilson'` and `alpha=0.05`.

#### Scenario: Statsmodels computes the interval
- **WHEN** A test replaces `proportion_confint` with a spy and calls `review_precision` with 8 verified and 2 invalidated findings.
- **THEN** The spy records one call with `method='wilson'` and `alpha=0.05`.

### Requirement: Precision result line
The `devops review stats` command SHALL print one precision result line with the decided finding count, the precision and its Wilson interval, in addition to its existing report.

#### Scenario: Fixed review sessions print the precision line
- **WHEN** A test runs `devops review stats` on fixed review sessions that hold 24 verified and 6 invalidated findings.
- **THEN** The command exits 0 and prints `review_precision n=30 precision=0.800 ci_low=0.627 ci_high=0.905`.
