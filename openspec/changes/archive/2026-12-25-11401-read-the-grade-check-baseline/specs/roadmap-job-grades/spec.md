# Spec Delta

## MODIFIED Requirements

### Requirement: Cold start fallback
While the recorded baseline is absent or not ready (under 28 days of lines or under 100 attempts), the grade report and `grade-check` SHALL emit no `under its own normal` signal. While the baseline is not ready, they SHALL show the `efficiency` signal when a recorded 7-day median is 25% or more above its recorded 28-day median, and SHALL NOT compare a mean with a median.

#### Scenario: Cold start uses fixed 25% threshold
- **WHEN** a test builds the grade report for a workflow not yet at baseline readiness (`ready=false`) with a 7-day median 25% above the 28-day median
- **THEN** no `under its own normal` signal is shown and the report shows the `efficiency` signal

#### Scenario: A few large attempts raise the mean
- **WHEN** the baseline is not ready, the 7-day mean is 10 times the 28-day median, and the 7-day median equals the 28-day median
- **THEN** the report shows no `efficiency` signal
