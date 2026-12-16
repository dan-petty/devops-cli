## MODIFIED Requirements

### Requirement: A passing proposal clears the job failure
A proposal that passes the form checks with no job failure SHALL clear `refine.tries`, `refine.failed_check`, `refine.failure`, `refine.failure_class` and `refine.judge_findings` from the job record.

#### Scenario: A later proposal passes
- **WHEN** the model returns a whole proposal after a failed try
- **THEN** the item is refined as before, and its record holds no `refine.tries`, `refine.failed_check`, `refine.failure`, `refine.failure_class` or `refine.judge_findings`
