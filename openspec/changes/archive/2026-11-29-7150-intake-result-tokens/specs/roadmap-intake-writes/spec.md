# Delta for roadmap-intake-writes

## ADDED Requirements

### Requirement: Intake result line carries candidate tokens
`IntakeDecision` SHALL hold `tokens` (default `0`) for its candidate's triage call tokens plus an equal share of the shared `_embed` batch tokens (with any remainder assigned to the first checked candidate), and `apply_intake` SHALL pass `tokens` to `log_job_result` on every candidate result line so `devops roadmap eval grades` reports intake efficiency.

#### Scenario: Triage and shared embedding batch tokens reach intake result lines
- **WHEN** `plan_intake` runs with triage tokens or shared embedding batch tokens and `apply_intake` logs each candidate
- **THEN** each `IntakeDecision.tokens` and logged `tokens=` field equals the triage tokens plus its batch share (remainder on the first checked candidate), and `grade_report` reports non-null `efficiency.tokens_p50` for `intake`
